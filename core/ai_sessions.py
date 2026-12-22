"""Per-project persistent AI chat session history store (ai_sessions.json)."""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List

from core.config import atomic_write_json
from core.storage import StorageManager


@dataclass
class ChatMessage:
    role: str  # "user" | "assistant"
    content: str
    reasoning: str = ""
    scope_label: str = ""
    skill_names: List[str] = field(default_factory=list)
    image_count: int = 0
    image_labels: List[str] = field(default_factory=list)
    scene_hint: str = ""
    error_text: str = ""
    script_edit: bool = False
    quoted_text: str = ""
    timestamp: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ChatMessage":
        skills_raw = data.get("skill_names", [])
        skills = [str(s) for s in skills_raw if s] if isinstance(skills_raw, list) else []
        img_labels_raw = data.get("image_labels", [])
        img_labels = [str(s) for s in img_labels_raw if s] if isinstance(img_labels_raw, list) else []
        role = str(data.get("role", "user"))
        if role not in ("user", "assistant"):
            role = "user"
        return cls(
            role=role,
            content=str(data.get("content", "") or ""),
            reasoning=str(data.get("reasoning", "") or ""),
            scope_label=str(data.get("scope_label", "") or ""),
            skill_names=skills,
            image_count=int(data.get("image_count", 0) or 0),
            image_labels=img_labels,
            scene_hint=str(data.get("scene_hint", "") or ""),
            error_text=str(data.get("error_text", "") or ""),
            script_edit=bool(data.get("script_edit", False)),
            quoted_text=str(data.get("quoted_text", "") or ""),
            timestamp=float(data.get("timestamp", 0.0) or 0.0),
        )


@dataclass
class ChatSession:
    id: str
    title: str
    created_at: float = 0.0
    updated_at: float = 0.0
    messages: List[ChatMessage] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "created_at": float(self.created_at),
            "updated_at": float(self.updated_at),
            "messages": [m.to_dict() for m in self.messages],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ChatSession":
        raw_msgs = data.get("messages", [])
        msgs = [ChatMessage.from_dict(m) for m in raw_msgs if isinstance(m, dict)]
        now = time.time()
        return cls(
            id=str(data.get("id", "") or f"sess_{uuid.uuid4().hex[:8]}"),
            title=str(data.get("title", "") or "").strip() or "新对话",
            created_at=float(data.get("created_at", now) or now),
            updated_at=float(data.get("updated_at", now) or now),
            messages=msgs,
        )


def create_session(title: str = "新对话") -> ChatSession:
    now = time.time()
    return ChatSession(
        id=f"sess_{uuid.uuid4().hex[:10]}",
        title=(title or "新对话").strip() or "新对话",
        created_at=now,
        updated_at=now,
        messages=[],
    )


def derive_session_title(first_user_text: str, max_len: int = 18) -> str:
    cleaned = " ".join((first_user_text or "").strip().splitlines()).strip()
    if not cleaned:
        return "新对话"
    return (cleaned[:max_len] + "…") if len(cleaned) > max_len else cleaned


class AISessionStore:
    """Reads and atomically persists chat sessions inside each project's local folder."""

    FILENAME = "ai_sessions.json"

    def _sessions_file(self, storage: StorageManager, project_id: str) -> Path:
        return storage.project_dir(project_id) / self.FILENAME

    def load_sessions(self, storage: StorageManager, project_id: str) -> List[ChatSession]:
        if not project_id:
            return []
        path = self._sessions_file(storage, project_id)
        if not path.is_file():
            return []
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        items = raw.get("sessions", []) if isinstance(raw, dict) else []
        if not isinstance(items, list):
            return []
        return [ChatSession.from_dict(s) for s in items if isinstance(s, dict)]

    def save_sessions(
        self,
        storage: StorageManager,
        project_id: str,
        sessions: List[ChatSession],
    ) -> bool:
        if not project_id:
            return False
        proj_folder = storage.project_dir(project_id)
        if not proj_folder.is_dir():
            return False
        path = proj_folder / self.FILENAME
        payload = {
            "version": 1,
            "sessions": [s.to_dict() for s in sessions if s.messages],
        }
        try:
            atomic_write_json(path, payload)
            return True
        except OSError:
            return False
