"""Single-instance application guard with native Win32 Mutex + Named Pipe activation.

Design goals:
- Zero dependency on PySide6.QtNetwork (pruned in XiyunScriptDesk.spec).
- Atomic OS-level mutual exclusion with zero stale locks on crash.
- Scoped by (runtime_mode, resolved_storage_dir) so that:
  * Packaged release builds ("prod") and local source runs ("dev") always coexist.
  * Two separate installations with independent ScriptData directories coexist.
  * Launching a second instance targeting the same mode & storage directory activates
    the already-running window (including from system tray or minimized state) and exits.
"""

from __future__ import annotations

import ctypes
import hashlib
import os
import sys
import threading
import time
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, Signal

_ACTIVATE_PAYLOAD = b"ACTIVATE"
_SHUTDOWN_PAYLOAD = b"SHUTDOWN"
_ACK_PAYLOAD = b"OK"


def build_instance_key(storage_dir: Path, *, is_frozen: Optional[bool] = None) -> str:
    """Build a stable, OS-safe instance key scoped by runtime mode and storage directory."""
    frozen = bool(getattr(sys, "frozen", False)) if is_frozen is None else bool(is_frozen)
    mode = "prod" if frozen else "dev"
    try:
        resolved = str(Path(storage_dir).resolve())
    except OSError:
        resolved = str(storage_dir)
    norm = resolved.lower() if sys.platform == "win32" else resolved
    digest = hashlib.sha256(f"{mode}|{norm}".encode("utf-8")).hexdigest()[:16]
    return f"XiyunScriptDesk_{mode}_{digest}"


def allow_multi_instance_override() -> bool:
    """Allow explicit opt-out for automated multi-process tests."""
    return os.environ.get("XIYUN_ALLOW_MULTI_INSTANCE", "").strip() == "1"


if sys.platform == "win32":
    from ctypes import wintypes

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _user32 = ctypes.WinDLL("user32", use_last_error=True)

    _ERROR_ALREADY_EXISTS = 183
    _ERROR_PIPE_CONNECTED = 535
    _INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
    _PIPE_ACCESS_DUPLEX = 0x00000003
    _PIPE_TYPE_MESSAGE = 0x00000004
    _PIPE_READMODE_MESSAGE = 0x00000002
    _PIPE_WAIT = 0x00000000
    _ASFW_ANY = 0xFFFFFFFF

    _kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    _kernel32.CreateMutexW.restype = wintypes.HANDLE

    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL

    _kernel32.CreateNamedPipeW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
    ]
    _kernel32.CreateNamedPipeW.restype = wintypes.HANDLE

    _kernel32.ConnectNamedPipe.argtypes = [wintypes.HANDLE, wintypes.LPVOID]
    _kernel32.ConnectNamedPipe.restype = wintypes.BOOL

    _kernel32.DisconnectNamedPipe.argtypes = [wintypes.HANDLE]
    _kernel32.DisconnectNamedPipe.restype = wintypes.BOOL

    _kernel32.ReadFile.argtypes = [
        wintypes.HANDLE,
        wintypes.LPVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.LPVOID,
    ]
    _kernel32.ReadFile.restype = wintypes.BOOL

    _kernel32.WriteFile.argtypes = [
        wintypes.HANDLE,
        wintypes.LPCVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.LPVOID,
    ]
    _kernel32.WriteFile.restype = wintypes.BOOL

    _kernel32.FlushFileBuffers.argtypes = [wintypes.HANDLE]
    _kernel32.FlushFileBuffers.restype = wintypes.BOOL

    _kernel32.CallNamedPipeW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.DWORD,
    ]
    _kernel32.CallNamedPipeW.restype = wintypes.BOOL

    _user32.AllowSetForegroundWindow.argtypes = [wintypes.DWORD]
    _user32.AllowSetForegroundWindow.restype = wintypes.BOOL


def _call_named_pipe(pipe_name: str, payload: bytes, timeout_ms: int = 800) -> Optional[bytes]:
    if sys.platform != "win32":
        return None
    in_buf = ctypes.create_string_buffer(payload, len(payload))
    out_buf = ctypes.create_string_buffer(64)
    bytes_read = wintypes.DWORD(0)
    ok = _kernel32.CallNamedPipeW(
        pipe_name,
        in_buf,
        len(payload),
        out_buf,
        64,
        ctypes.byref(bytes_read),
        int(timeout_ms),
    )
    if not ok:
        return None
    return out_buf.raw[: bytes_read.value]


class SingleInstanceGuard(QObject):
    """Ensures only one instance runs per scope key and relays wake-up signals."""

    activate_requested = Signal()

    def __init__(self, instance_key: str, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.instance_key = instance_key
        self._mutex_handle: Optional[int] = None
        self._lock_file = None
        self._acquired = False
        self._stopping = False
        self._listener_thread: Optional[threading.Thread] = None
        self._pipe_name = f"\\\\.\\pipe\\{instance_key}"
        self._mutex_name = f"Local\\{instance_key}_Mutex"
        self._pending_activate = False

    @property
    def is_primary(self) -> bool:
        return self._acquired

    def consume_pending_activate(self) -> bool:
        pending = self._pending_activate
        self._pending_activate = False
        return pending

    def acquire(self) -> bool:
        """Attempt to acquire the single-instance lock. Returns True if primary."""
        if self._acquired:
            return True
        if allow_multi_instance_override():
            self._acquired = True
            return True

        if sys.platform == "win32":
            handle = _kernel32.CreateMutexW(None, False, self._mutex_name)
            err = ctypes.get_last_error()
            if not handle:
                # Unexpected kernel failure: fail open so user isn't permanently locked out
                self._acquired = True
                return True
            if err == _ERROR_ALREADY_EXISTS:
                _kernel32.CloseHandle(handle)
                return False
            self._mutex_handle = int(handle)
            self._acquired = True
            self._start_pipe_listener()
            return True

        # POSIX fallback (best-effort lock file via fcntl)
        try:
            import fcntl
            import tempfile

            lock_path = Path(tempfile.gettempdir()) / f"{self.instance_key}.lock"
            fh = open(lock_path, "w", encoding="utf-8")
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                fh.close()
                return False
            fh.write(str(os.getpid()))
            fh.flush()
            self._lock_file = fh
            self._acquired = True
            return True
        except Exception:
            self._acquired = True
            return True

    def notify_existing(self, timeout_sec: float = 2.5) -> bool:
        """Ask the already-running primary instance to restore and focus its window."""
        if sys.platform != "win32":
            return False
        try:
            _user32.AllowSetForegroundWindow(_ASFW_ANY)
        except Exception:
            pass
        deadline = time.monotonic() + max(0.2, float(timeout_sec))
        while time.monotonic() < deadline:
            resp = _call_named_pipe(self._pipe_name, _ACTIVATE_PAYLOAD, timeout_ms=400)
            if resp == _ACK_PAYLOAD:
                return True
            time.sleep(0.08)
        return False

    def _start_pipe_listener(self) -> None:
        if sys.platform != "win32":
            return
        self._stopping = False
        t = threading.Thread(
            target=self._pipe_server_loop,
            name=f"SingleInstancePipe-{self.instance_key[-6:]}",
            daemon=True,
        )
        self._listener_thread = t
        t.start()

    def _pipe_server_loop(self) -> None:
        while not self._stopping:
            pipe = _kernel32.CreateNamedPipeW(
                self._pipe_name,
                _PIPE_ACCESS_DUPLEX,
                _PIPE_TYPE_MESSAGE | _PIPE_READMODE_MESSAGE | _PIPE_WAIT,
                4,
                256,
                256,
                0,
                None,
            )
            if not pipe or int(pipe) == _INVALID_HANDLE_VALUE:
                if self._stopping:
                    break
                time.sleep(0.15)
                continue
            try:
                connected = bool(_kernel32.ConnectNamedPipe(pipe, None))
                if not connected:
                    err = ctypes.get_last_error()
                    if err != _ERROR_PIPE_CONNECTED:
                        continue
                buf = ctypes.create_string_buffer(256)
                bytes_read = wintypes.DWORD(0)
                if _kernel32.ReadFile(pipe, buf, 256, ctypes.byref(bytes_read), None):
                    msg = buf.raw[: bytes_read.value].strip()
                    written = wintypes.DWORD(0)
                    _kernel32.WriteFile(
                        pipe, _ACK_PAYLOAD, len(_ACK_PAYLOAD), ctypes.byref(written), None
                    )
                    _kernel32.FlushFileBuffers(pipe)
                    if msg == _SHUTDOWN_PAYLOAD or self._stopping:
                        _kernel32.DisconnectNamedPipe(pipe)
                        break
                    if msg == _ACTIVATE_PAYLOAD:
                        self._pending_activate = True
                        self.activate_requested.emit()
                _kernel32.DisconnectNamedPipe(pipe)
            except Exception:
                pass
            finally:
                _kernel32.CloseHandle(pipe)

    def release(self) -> None:
        """Stop the IPC listener and release the single-instance lock."""
        self._stopping = True
        if sys.platform == "win32":
            if self._listener_thread is not None and self._listener_thread.is_alive():
                try:
                    _call_named_pipe(self._pipe_name, _SHUTDOWN_PAYLOAD, timeout_ms=200)
                except Exception:
                    pass
                self._listener_thread.join(timeout=0.5)
            self._listener_thread = None
            if self._mutex_handle is not None:
                try:
                    _kernel32.CloseHandle(self._mutex_handle)
                except Exception:
                    pass
                self._mutex_handle = None
        if self._lock_file is not None:
            try:
                self._lock_file.close()
            except Exception:
                pass
            self._lock_file = None
        self._acquired = False
