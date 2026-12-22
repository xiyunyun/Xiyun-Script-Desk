"""OpenAI-compatible SSE streaming client & profile models using pure Python stdlib.

Supports DeepSeek (including reasoning_content), OpenAI-compatible gateways, and
local runtimes such as Ollama / LM Studio (including inline <think>...</think> tags).
"""

from __future__ import annotations

import json
import re
import socket
import ssl
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import QObject, Signal

from core.i18n import tr
from core.version import APP_VERSION

_USER_AGENT = f"XiyunScriptDesk/{APP_VERSION} (Windows)"
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "0.0.0.0"}
_VERSION_SUFFIX_RE = re.compile(r"/v\d+$", re.IGNORECASE)


@dataclass
class AIProfile:
    id: str
    name: str
    base_url: str
    api_key: str = ""
    model: str = ""
    supports_vision: bool = False
    temperature: float = 0.7
    context_length: int = 16384
    max_tokens: int = 0
    top_p: float = 1.0
    history_turns: int = 8
    timeout_sec: int = 120
    system_prompt_extra: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AIProfile":
        def _clamp_float(val: Any, lo: float, hi: float, default: float) -> float:
            try:
                f = float(val) if not isinstance(val, bool) else default
            except (TypeError, ValueError):
                f = default
            return round(max(lo, min(hi, f)), 2)

        def _clamp_int(val: Any, lo: int, hi: int, default: int, allow_zero: bool = False) -> int:
            try:
                n = int(round(float(val))) if not isinstance(val, bool) else default
            except (TypeError, ValueError):
                n = default
            if allow_zero and n <= 0:
                return 0
            return max(lo, min(hi, n))

        pid = str(data.get("id", "") or "").strip() or "custom"
        return cls(
            id=pid,
            name=str(data.get("name", pid) or pid).strip(),
            base_url=str(data.get("base_url", "") or "").strip(),
            api_key=str(data.get("api_key", "") or "").strip(),
            model=str(data.get("model", "") or "").strip(),
            supports_vision=bool(data.get("supports_vision", False)),
            temperature=_clamp_float(data.get("temperature", 0.7), 0.0, 2.0, 0.7),
            context_length=_clamp_int(data.get("context_length", 16384), 1024, 262144, 16384, allow_zero=True),
            max_tokens=_clamp_int(data.get("max_tokens", 0), 64, 65536, 0, allow_zero=True),
            top_p=_clamp_float(data.get("top_p", 1.0), 0.05, 1.0, 1.0),
            history_turns=_clamp_int(data.get("history_turns", 8), 0, 40, 8),
            timeout_sec=_clamp_int(data.get("timeout_sec", 120), 15, 600, 120),
            system_prompt_extra=str(data.get("system_prompt_extra", "") or "").strip(),
        )

    def clone(self) -> "AIProfile":
        return AIProfile(**asdict(self))


def default_ai_profiles() -> List[AIProfile]:
    """Return 4 ready-to-use presets for DeepSeek and local models."""
    return [
        AIProfile(
            id="deepseek_chat",
            name="DeepSeek Chat",
            base_url="https://api.deepseek.com/v1",
            api_key="",
            model="deepseek-chat",
            supports_vision=False,
            temperature=0.7,
            context_length=65536,
            timeout_sec=120,
        ),
        AIProfile(
            id="deepseek_reasoner",
            name="DeepSeek Reasoner (R1)",
            base_url="https://api.deepseek.com/v1",
            api_key="",
            model="deepseek-reasoner",
            supports_vision=False,
            temperature=0.6,
            context_length=65536,
            timeout_sec=120,
        ),
        AIProfile(
            id="ollama_local",
            name="Ollama 本地模型",
            base_url="http://127.0.0.1:11434/v1",
            api_key="",
            model="qwen2.5vl:7b",
            supports_vision=True,
            temperature=0.7,
            context_length=16384,
            timeout_sec=120,
        ),
        AIProfile(
            id="lmstudio_local",
            name="LM Studio 本地模型",
            base_url="http://127.0.0.1:1234/v1",
            api_key="",
            model="local-model",
            supports_vision=True,
            temperature=0.7,
            context_length=16384,
            timeout_sec=120,
        ),
    ]


def normalize_base_url(url: str) -> str:
    """Normalize an OpenAI-compatible API base URL so it cleanly ends with /v1 (or /vN)."""
    cleaned = (url or "").strip().rstrip("/")
    if not cleaned:
        return ""
    if not re.match(r"^https?://", cleaned, re.IGNORECASE):
        cleaned = f"http://{cleaned}"
    if cleaned.lower().endswith("/chat/completions"):
        cleaned = cleaned[: -len("/chat/completions")].rstrip("/")
    elif cleaned.lower().endswith("/models"):
        cleaned = cleaned[: -len("/models")].rstrip("/")
    parsed = urllib.parse.urlparse(cleaned)
    path = parsed.path.rstrip("/")
    if not _VERSION_SUFFIX_RE.search(path):
        # Append /v1 only when user passed root or non-versioned endpoint
        path = f"{path}/v1" if path else "/v1"
        cleaned = urllib.parse.urlunparse(parsed._replace(path=path, query="", fragment=""))
    return cleaned.rstrip("/")


def is_local_url(url: str) -> bool:
    """Return True if the URL points to loopback / localhost."""
    raw = (url or "").strip()
    if not raw:
        return False
    if not re.match(r"^https?://", raw, re.IGNORECASE):
        raw = f"http://{raw}"
    try:
        host = (urllib.parse.urlparse(raw).hostname or "").lower()
    except ValueError:
        return False
    return host in _LOCAL_HOSTS


class _ThinkTagSplitter:
    """Incrementally separates inline <think>...</think> tags from regular content."""

    def __init__(self) -> None:
        self._in_think = False
        self._buf = ""

    def feed(self, chunk: str) -> Tuple[str, str]:
        """Return (reasoning_delta, content_delta)."""
        self._buf += chunk
        reasoning_parts: List[str] = []
        content_parts: List[str] = []
        open_tag = "<think>"
        close_tag = "</think>"

        while self._buf:
            if self._in_think:
                idx = self._buf.find(close_tag)
                if idx >= 0:
                    if idx > 0:
                        reasoning_parts.append(self._buf[:idx])
                    self._buf = self._buf[idx + len(close_tag) :]
                    self._in_think = False
                    continue
                # Hold back partial suffix that could start </think>
                keep = self._partial_suffix_len(self._buf, close_tag)
                if keep > 0:
                    emit = self._buf[:-keep]
                    self._buf = self._buf[-keep:]
                else:
                    emit = self._buf
                    self._buf = ""
                if emit:
                    reasoning_parts.append(emit)
                break
            else:
                idx = self._buf.find(open_tag)
                if idx >= 0:
                    if idx > 0:
                        content_parts.append(self._buf[:idx])
                    self._buf = self._buf[idx + len(open_tag) :]
                    self._in_think = True
                    continue
                keep = self._partial_suffix_len(self._buf, open_tag)
                if keep > 0:
                    emit = self._buf[:-keep]
                    self._buf = self._buf[-keep:]
                else:
                    emit = self._buf
                    self._buf = ""
                if emit:
                    content_parts.append(emit)
                break

        return ("".join(reasoning_parts), "".join(content_parts))

    def flush(self) -> Tuple[str, str]:
        if not self._buf:
            return ("", "")
        leftover = self._buf
        self._buf = ""
        return (leftover, "") if self._in_think else ("", leftover)

    @staticmethod
    def _partial_suffix_len(text: str, tag: str) -> int:
        max_len = min(len(text), len(tag) - 1)
        for length in range(max_len, 0, -1):
            if text.endswith(tag[:length]):
                return length
        return 0


def _build_ssl_context(base_url: str) -> Optional[ssl.SSLContext]:
    if base_url.lower().startswith("https://"):
        return ssl.create_default_context()
    return None


def _friendly_http_error(code: int, body_text: str, base_url: str) -> str:
    detail = ""
    if body_text:
        try:
            parsed = json.loads(body_text)
            err = parsed.get("error")
            if isinstance(err, dict):
                detail = str(err.get("message") or err.get("type") or "")
            elif isinstance(err, str):
                detail = err
        except json.JSONDecodeError:
            detail = body_text.strip()[:180]
    detail_low = detail.lower()
    if any(k in detail_low for k in ("image", "vision", "multimodal", "content type")):
        if code in (400, 415, 422):
            return tr("ai.err_vision_unsupported", detail=detail or f"HTTP {code}")
    if code in (401, 403):
        return tr("ai.err_auth", code=code, detail=detail or "-")
    if code == 404:
        return tr("ai.err_not_found", url=base_url)
    if code == 429:
        return tr("ai.err_rate_limit", detail=detail or "-")
    return tr("ai.err_http", code=code, detail=detail or "-")


def _friendly_net_error(exc: Exception, base_url: str) -> str:
    msg = str(exc)
    if isinstance(exc, urllib.error.URLError):
        reason = exc.reason
        msg = str(reason)
        if isinstance(reason, ConnectionRefusedError) or "10061" in msg or "refused" in msg.lower():
            if is_local_url(base_url):
                return tr("ai.err_local_refused", url=base_url)
            return tr("ai.err_network", detail=msg)
        if isinstance(reason, socket.timeout) or "timed out" in msg.lower():
            return tr("ai.err_timeout")
    if isinstance(exc, socket.timeout) or "timed out" in msg.lower():
        return tr("ai.err_timeout")
    return tr("ai.err_network", detail=msg[:200])


def _is_reasoning_model(model_name: str) -> bool:
    low = (model_name or "").lower()
    return any(tok in low for tok in ("reasoner", "deepseek-r1", "qwq", "o1", "o3"))


class AIClientService(QObject):
    """Background OpenAI-compatible SSE chat streaming & connection test service."""

    stream_started = Signal(str)               # message_id
    reasoning_delta = Signal(str, str)         # (message_id, delta_text)
    content_delta = Signal(str, str)           # (message_id, delta_text)
    stream_finished = Signal(str, str, str)    # (message_id, full_reasoning, full_content)
    stream_failed = Signal(str, str)           # (message_id, error_text)
    test_connection_finished = Signal(bool, str)  # (ok, status_message)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._cancel_event = threading.Event()
        self._active_lock = threading.Lock()
        self._active_response: Any = None
        self._active_message_id: Optional[str] = None
        self._is_streaming = False

    @property
    def is_streaming(self) -> bool:
        return self._is_streaming

    def cancel_stream(self) -> None:
        """Signal the active streaming thread to abort and close its socket."""
        self._cancel_event.set()
        with self._active_lock:
            resp = self._active_response
            self._active_response = None
        if resp is not None:
            try:
                resp.close()
            except Exception:
                pass

    def start_chat_stream(
        self,
        message_id: str,
        profile: AIProfile,
        messages: List[Dict[str, Any]],
    ) -> None:
        """Start streaming chat completion in a daemon thread."""
        self.cancel_stream()
        self._cancel_event = threading.Event()
        self._active_message_id = message_id
        self._is_streaming = True

        prof = profile.clone()
        cancel_ev = self._cancel_event
        thread = threading.Thread(
            target=self._run_stream,
            args=(message_id, prof, list(messages), cancel_ev),
            daemon=True,
        )
        thread.start()

    def _run_stream(
        self,
        message_id: str,
        profile: AIProfile,
        messages: List[Dict[str, Any]],
        cancel_ev: threading.Event,
    ) -> None:
        self.stream_started.emit(message_id)
        base_url = normalize_base_url(profile.base_url)
        if not base_url:
            self._finish_error(message_id, tr("ai.err_empty_url"))
            return
        if not profile.model.strip():
            self._finish_error(message_id, tr("ai.err_empty_model"))
            return
        if not profile.api_key.strip() and not is_local_url(base_url):
            self._finish_error(message_id, tr("ai.err_missing_key", name=profile.name))
            return

        endpoint = f"{base_url}/chat/completions"
        payload: Dict[str, Any] = {
            "model": profile.model.strip(),
            "messages": messages,
            "stream": True,
        }
        if int(profile.max_tokens) > 0:
            payload["max_tokens"] = int(profile.max_tokens)
        # DeepSeek Reasoner rejects custom temperature/top_p in some API revisions; skip if R1-class
        if not _is_reasoning_model(profile.model):
            payload["temperature"] = float(profile.temperature)
            if float(profile.top_p) < 1.0:
                payload["top_p"] = float(profile.top_p)
        if int(profile.context_length) > 0 and (
            "11434" in base_url
            or "ollama" in base_url.lower()
            or "ollama" in profile.name.lower()
        ):
            payload["options"] = {"num_ctx": int(profile.context_length)}

        headers: Dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream, application/json",
            "User-Agent": _USER_AGENT,
        }
        if profile.api_key.strip():
            headers["Authorization"] = f"Bearer {profile.api_key.strip()}"

        data_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(endpoint, data=data_bytes, headers=headers, method="POST")
        ssl_ctx = _build_ssl_context(base_url)

        full_reasoning: List[str] = []
        full_content: List[str] = []
        splitter = _ThinkTagSplitter()
        resp = None

        try:
            resp = urllib.request.urlopen(req, timeout=max(15, int(profile.timeout_sec)), context=ssl_ctx)
            with self._active_lock:
                if cancel_ev.is_set():
                    try:
                        resp.close()
                    except Exception:
                        pass
                    self._finish_cancelled(message_id, full_reasoning, full_content)
                    return
                self._active_response = resp

            content_type = str(resp.headers.get("Content-Type", "") or "").lower()
            if "text/event-stream" not in content_type and "application/json" in content_type:
                raw_json = resp.read().decode("utf-8", errors="replace")
                self._consume_non_stream_json(message_id, raw_json, splitter, full_reasoning, full_content)
            else:
                while not cancel_ev.is_set():
                    raw_line = resp.readline()
                    if not raw_line:
                        break
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line or line.startswith(":"):
                        continue
                    if not line.startswith("data:"):
                        # Handle servers that return plain JSON without SSE framing
                        if line.startswith("{"):
                            extra = resp.read().decode("utf-8", errors="replace")
                            self._consume_non_stream_json(
                                message_id, line + extra, splitter, full_reasoning, full_content
                            )
                            break
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        obj = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(obj, dict) and obj.get("error"):
                        err_val = obj["error"]
                        err_msg = err_val.get("message", str(err_val)) if isinstance(err_val, dict) else str(err_val)
                        raise RuntimeError(err_msg)
                    choices = obj.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    r_chunk = delta.get("reasoning_content")
                    if isinstance(r_chunk, str) and r_chunk:
                        full_reasoning.append(r_chunk)
                        self.reasoning_delta.emit(message_id, r_chunk)
                    c_chunk = delta.get("content")
                    if isinstance(c_chunk, str) and c_chunk:
                        split_r, split_c = splitter.feed(c_chunk)
                        if split_r:
                            full_reasoning.append(split_r)
                            self.reasoning_delta.emit(message_id, split_r)
                        if split_c:
                            full_content.append(split_c)
                            self.content_delta.emit(message_id, split_c)

            rem_r, rem_c = splitter.flush()
            if rem_r:
                full_reasoning.append(rem_r)
                self.reasoning_delta.emit(message_id, rem_r)
            if rem_c:
                full_content.append(rem_c)
                self.content_delta.emit(message_id, rem_c)

            if self._active_message_id == message_id:
                self._is_streaming = False
            self.stream_finished.emit(message_id, "".join(full_reasoning), "".join(full_content))
        except urllib.error.HTTPError as exc:
            if cancel_ev.is_set():
                self._finish_cancelled(message_id, full_reasoning, full_content)
                return
            try:
                body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                body = ""
            self._finish_error(message_id, _friendly_http_error(exc.code, body, base_url))
        except Exception as exc:
            if cancel_ev.is_set():
                self._finish_cancelled(message_id, full_reasoning, full_content)
                return
            self._finish_error(message_id, _friendly_net_error(exc, base_url))
        finally:
            with self._active_lock:
                if self._active_response is resp:
                    self._active_response = None
            if resp is not None:
                try:
                    resp.close()
                except Exception:
                    pass

    def _consume_non_stream_json(
        self,
        message_id: str,
        raw_json: str,
        splitter: _ThinkTagSplitter,
        full_reasoning: List[str],
        full_content: List[str],
    ) -> None:
        obj = json.loads(raw_json)
        choices = obj.get("choices") or []
        if not choices:
            return
        msg = choices[0].get("message") or {}
        r_text = msg.get("reasoning_content")
        if isinstance(r_text, str) and r_text:
            full_reasoning.append(r_text)
            self.reasoning_delta.emit(message_id, r_text)
        c_text = msg.get("content")
        if isinstance(c_text, str) and c_text:
            split_r, split_c = splitter.feed(c_text)
            if split_r:
                full_reasoning.append(split_r)
                self.reasoning_delta.emit(message_id, split_r)
            if split_c:
                full_content.append(split_c)
                self.content_delta.emit(message_id, split_c)

    def _finish_cancelled(
        self,
        message_id: str,
        full_reasoning: List[str],
        full_content: List[str],
    ) -> None:
        if self._active_message_id == message_id:
            self._is_streaming = False
        self.stream_finished.emit(message_id, "".join(full_reasoning), "".join(full_content))

    def _finish_error(self, message_id: str, error_text: str) -> None:
        if self._active_message_id == message_id:
            self._is_streaming = False
        self.stream_failed.emit(message_id, error_text)

    def test_connection_async(self, profile: AIProfile) -> None:
        """Probe GET <base_url>/models (with minimal POST fallback on 404/405)."""
        prof = profile.clone()
        thread = threading.Thread(target=self._run_test_connection, args=(prof,), daemon=True)
        thread.start()

    def _run_test_connection(self, profile: AIProfile) -> None:
        base_url = normalize_base_url(profile.base_url)
        if not base_url:
            self.test_connection_finished.emit(False, tr("ai.err_empty_url"))
            return
        if not profile.api_key.strip() and not is_local_url(base_url):
            self.test_connection_finished.emit(
                False, tr("ai.err_missing_key", name=profile.name)
            )
            return

        headers: Dict[str, str] = {"User-Agent": _USER_AGENT}
        if profile.api_key.strip():
            headers["Authorization"] = f"Bearer {profile.api_key.strip()}"
        ssl_ctx = _build_ssl_context(base_url)

        req = urllib.request.Request(f"{base_url}/models", headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=6, context=ssl_ctx) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            obj = json.loads(raw)
            data_list = obj.get("data") if isinstance(obj, dict) else None
            model_ids: List[str] = []
            if isinstance(data_list, list):
                for item in data_list:
                    if isinstance(item, dict) and item.get("id"):
                        model_ids.append(str(item["id"]))
            target = profile.model.strip()
            if model_ids:
                if target and target in model_ids:
                    self.test_connection_finished.emit(
                        True, tr("ai.test_ok_model_found", count=len(model_ids), model=target)
                    )
                elif target:
                    self.test_connection_finished.emit(
                        True, tr("ai.test_ok_model_missing", count=len(model_ids), model=target)
                    )
                else:
                    self.test_connection_finished.emit(
                        True, tr("ai.test_ok_count", count=len(model_ids))
                    )
            else:
                self.test_connection_finished.emit(True, tr("ai.test_ok_simple"))
            return
        except urllib.error.HTTPError as exc:
            if exc.code in (404, 405) and profile.model.strip():
                self._run_minimal_chat_probe(base_url, profile, headers, ssl_ctx)
                return
            try:
                body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                body = ""
            self.test_connection_finished.emit(False, _friendly_http_error(exc.code, body, base_url))
        except Exception as exc:
            self.test_connection_finished.emit(False, _friendly_net_error(exc, base_url))

    def _run_minimal_chat_probe(
        self,
        base_url: str,
        profile: AIProfile,
        headers: Dict[str, str],
        ssl_ctx: Optional[ssl.SSLContext],
    ) -> None:
        probe_headers = dict(headers)
        probe_headers["Content-Type"] = "application/json"
        body_bytes = json.dumps(
            {
                "model": profile.model.strip(),
                "messages": [{"role": "user", "content": "hi"}],
                "max_tokens": 1,
                "stream": False,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=body_bytes,
            headers=probe_headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=8, context=ssl_ctx) as resp:
                if 200 <= resp.status < 300:
                    self.test_connection_finished.emit(True, tr("ai.test_ok_simple"))
                    return
            self.test_connection_finished.emit(False, tr("ai.err_http", code=0, detail=""))
        except urllib.error.HTTPError as exc:
            try:
                body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                body = ""
            self.test_connection_finished.emit(False, _friendly_http_error(exc.code, body, base_url))
        except Exception as exc:
            self.test_connection_finished.emit(False, _friendly_net_error(exc, base_url))
