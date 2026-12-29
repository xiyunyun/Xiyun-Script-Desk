"""Local custom composition/stage presets store shared across all script projects."""

from __future__ import annotations

import copy
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from core.composition import normalize_spec
from core.config import atomic_write_json
from core.paths import get_default_storage_dir


@dataclass
class CustomCompositionPreset:
    """One saved custom stage/camera preset with cast bindings stripped for cross-project reuse."""

    id: str
    name: str
    spec: Dict[str, Any]
    created_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "spec": self.spec,
            "created_at": self.created_at,
        }


def sanitize_preset_spec(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize a deep copy of spec and strip project-specific character_id bindings."""
    cleaned = normalize_spec(copy.deepcopy(spec))
    cleaned["backdrop_char_id"] = ""
    for actor in cleaned.get("actors", []):
        if isinstance(actor, dict):
            actor["character_id"] = ""
    return cleaned


def apply_preset_preserving_cast(
    preset_spec: Dict[str, Any],
    current_spec: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Apply a saved preset spec while keeping current shot's character_id slots where possible."""
    applied = normalize_spec(copy.deepcopy(preset_spec))
    if not isinstance(current_spec, dict):
        return applied
    applied["backdrop_char_id"] = str(current_spec.get("backdrop_char_id") or "")
    applied["backdrop_opacity"] = current_spec.get("backdrop_opacity", 0.45)
    cur_actors = current_spec.get("actors") or []
    for idx, actor in enumerate(applied.get("actors", [])):
        if idx < len(cur_actors) and isinstance(cur_actors[idx], dict):
            cid = str(cur_actors[idx].get("character_id") or "").strip()
            actor["character_id"] = cid
        else:
            actor["character_id"] = ""
    return applied


class CompositionPresetStore:
    """Atomic JSON persistence for user-saved Composition Desk stage & camera presets."""

    def __init__(self, path_provider: Optional[Callable[[], Path]] = None) -> None:
        self._path_provider = path_provider or (
            lambda: get_default_storage_dir() / "comp_presets.json"
        )

    @property
    def store_path(self) -> Path:
        return Path(self._path_provider())

    def _load_raw(self) -> List[CustomCompositionPreset]:
        path = self.store_path
        if not path.is_file():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        if isinstance(data, dict):
            items = data.get("presets", [])
        elif isinstance(data, list):
            items = data
        else:
            return []
        if not isinstance(items, list):
            return []
        presets: List[CustomCompositionPreset] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            pid = str(item.get("id") or "").strip()
            name = str(item.get("name") or "").strip()
            raw_spec = item.get("spec")
            if not pid or not name or not isinstance(raw_spec, dict):
                continue
            presets.append(
                CustomCompositionPreset(
                    id=pid,
                    name=name,
                    spec=sanitize_preset_spec(raw_spec),
                    created_at=str(item.get("created_at") or ""),
                )
            )
        return presets

    def _save_raw(self, presets: List[CustomCompositionPreset]) -> None:
        payload = {
            "version": 1,
            "presets": [p.to_dict() for p in presets],
        }
        atomic_write_json(self.store_path, payload)

    def list_presets(self) -> List[CustomCompositionPreset]:
        return self._load_raw()

    def get_preset(self, preset_id: str) -> Optional[CustomCompositionPreset]:
        return next((p for p in self._load_raw() if p.id == preset_id), None)

    def save_preset(self, name: str, spec: Dict[str, Any]) -> CustomCompositionPreset:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Preset name cannot be empty.")
        presets = self._load_raw()
        preset = CustomCompositionPreset(
            id=f"cpreset_{uuid.uuid4().hex[:10]}",
            name=clean_name[:60],
            spec=sanitize_preset_spec(spec),
            created_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        )
        presets.append(preset)
        self._save_raw(presets)
        return preset

    def overwrite_preset(
        self, preset_id: str, spec: Dict[str, Any]
    ) -> Optional[CustomCompositionPreset]:
        presets = self._load_raw()
        for preset in presets:
            if preset.id == preset_id:
                preset.spec = sanitize_preset_spec(spec)
                self._save_raw(presets)
                return preset
        return None

    def rename_preset(
        self, preset_id: str, new_name: str
    ) -> Optional[CustomCompositionPreset]:
        clean_name = new_name.strip()
        if not clean_name:
            return None
        presets = self._load_raw()
        for preset in presets:
            if preset.id == preset_id:
                preset.name = clean_name[:60]
                self._save_raw(presets)
                return preset
        return None

    def delete_preset(self, preset_id: str) -> bool:
        presets = self._load_raw()
        remaining = [p for p in presets if p.id != preset_id]
        if len(remaining) == len(presets):
            return False
        self._save_raw(remaining)
        return True
