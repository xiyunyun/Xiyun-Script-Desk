"""Windows DPAPI encryption helpers for local API keys (zero external dependencies)."""

from __future__ import annotations

import base64
import ctypes
import sys
from ctypes import wintypes

DPAPI_PREFIX = "dpapi:"
_CRYPTPROTECT_UI_FORBIDDEN = 0x01


def is_encrypted_secret(value: str) -> bool:
    """Return True if *value* already carries the DPAPI ciphertext prefix."""
    return isinstance(value, str) and value.startswith(DPAPI_PREFIX)


if sys.platform == "win32":

    class _DATA_BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_byte)),
        ]

    _crypt32 = ctypes.windll.crypt32
    _kernel32 = ctypes.windll.kernel32
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p


def _bytes_to_blob(data: bytes) -> tuple:
    if not data:
        return (_DATA_BLOB(0, None), None)
    buf = (ctypes.c_byte * len(data)).from_buffer_copy(data)
    blob = _DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
    return (blob, buf)


def protect_secret(plaintext: str) -> str:
    """Encrypt a secret using current-user Windows DPAPI; graceful fallback if unavailable."""
    raw = str(plaintext or "")
    if not raw or is_encrypted_secret(raw):
        return raw
    if sys.platform != "win32":
        return raw
    try:
        data = raw.encode("utf-8")
        in_blob, _keepalive = _bytes_to_blob(data)
        out_blob = _DATA_BLOB()
        ok = _crypt32.CryptProtectData(
            ctypes.byref(in_blob),
            None,
            None,
            None,
            None,
            _CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(out_blob),
        )
        if not ok or not out_blob.pbData or out_blob.cbData <= 0:
            return raw
        try:
            cipher = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        finally:
            _kernel32.LocalFree(out_blob.pbData)
        return DPAPI_PREFIX + base64.b64encode(cipher).decode("ascii")
    except (OSError, ValueError, AttributeError):
        return raw


def unprotect_secret(stored: str) -> str:
    """Decrypt a DPAPI-protected secret; returns legacy plaintext unchanged."""
    raw = str(stored or "")
    if not raw or not is_encrypted_secret(raw):
        return raw
    if sys.platform != "win32":
        return ""
    payload_b64 = raw[len(DPAPI_PREFIX):]
    if not payload_b64:
        return ""
    try:
        cipher = base64.b64decode(payload_b64.encode("ascii"), validate=True)
        if not cipher:
            return ""
        in_blob, _keepalive = _bytes_to_blob(cipher)
        out_blob = _DATA_BLOB()
        ok = _crypt32.CryptUnprotectData(
            ctypes.byref(in_blob),
            None,
            None,
            None,
            None,
            _CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(out_blob),
        )
        if not ok or not out_blob.pbData:
            return ""
        try:
            plain = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        finally:
            _kernel32.LocalFree(out_blob.pbData)
        return plain.decode("utf-8")
    except (OSError, ValueError, UnicodeDecodeError, AttributeError):
        return ""
