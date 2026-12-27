"""Application configuration persistence (app_config.json)."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.ai_client import AIProfile, default_ai_profiles
from core.director_prompts import VALID_DIRECTOR_PRESET_IDS
from core.paths import (
    get_app_dir,
    get_config_path,
    get_default_storage_dir,
    get_fallback_storage_dir,
    is_dir_writable,
)
from core.secrets import is_encrypted_secret, protect_secret, unprotect_secret


def _default_profile_dicts() -> List[Dict[str, Any]]:
    return [p.to_dict() for p in default_ai_profiles()]


@dataclass
class AppConfig:
    storage_dir: str = ""
    language: str = "auto"
    theme: str = "auto"
    last_project_id: Optional[str] = None
    window_x: Optional[int] = None
    window_y: Optional[int] = None
    window_width: Optional[int] = None
    window_height: Optional[int] = None
    window_maximized: bool = False
    splitter_sizes: List[int] = field(default_factory=lambda: [260, 960])
    sidebar_collapsed: bool = False
    auto_alternate_speaker: bool = True
    ui_scale: float = 1.0
    auto_check_update: bool = True
    update_mirror_url: str = ""
    close_to_tray: bool = True
    # AI Assistant settings (all backward-compatible)
    ai_panel_open: bool = False
    ai_panel_width: int = 380
    ai_profiles: List[Dict[str, Any]] = field(default_factory=_default_profile_dicts)
    active_ai_profile_id: str = "deepseek_chat"
    ai_context_scope: str = "scene"
    ai_include_images: bool = False
    ai_script_edit_mode: bool = False
    ai_active_skill_ids: List[str] = field(default_factory=list)
    agent_mirror_hot_reload: bool = True
    director_preset_id: str = "default"
    director_custom_prompt: str = ""
    comp_desk_expanded: bool = False
    comp_desk_sections: Dict[str, bool] = field(default_factory=dict)
    comp_desk_blocking_zoom: float = 1.0

    @classmethod
    def from_dict(cls, data: dict) -> "AppConfig":
        raw_sizes = data.get("splitter_sizes", [260, 960])
        if (
            not isinstance(raw_sizes, list)
            or len(raw_sizes) < 2
            or not all(isinstance(v, (int, float)) and v > 0 for v in raw_sizes[:2])
        ):
            raw_sizes = [260, 960]
        lang = data.get("language", "auto")
        if lang not in ("auto", "zh", "en", "ja"):
            lang = "auto"
        theme = data.get("theme", "auto")
        if theme not in ("auto", "light", "dark"):
            theme = "auto"

        def _opt_int(val: object) -> Optional[int]:
            return int(val) if isinstance(val, (int, float)) and not isinstance(val, bool) else None

        raw_scale = data.get("ui_scale", 1.0)
        try:
            ui_scale = float(raw_scale) if not isinstance(raw_scale, bool) else 1.0
        except (TypeError, ValueError):
            ui_scale = 1.0
        ui_scale = round(max(0.80, min(1.60, ui_scale)), 2)

        raw_ai_w = _opt_int(data.get("ai_panel_width"))
        ai_panel_width = max(280, min(2000, raw_ai_w if raw_ai_w is not None else 380))

        raw_profiles = data.get("ai_profiles")
        profiles: List[Dict[str, Any]] = []
        if isinstance(raw_profiles, list):
            for item in raw_profiles:
                if isinstance(item, dict):
                    prof_dict = AIProfile.from_dict(item).to_dict()
                    prof_dict["api_key"] = unprotect_secret(str(prof_dict.get("api_key", "") or ""))
                    profiles.append(prof_dict)
        if not profiles:
            profiles = _default_profile_dicts()

        active_prof_id = str(data.get("active_ai_profile_id", "") or "").strip()
        if not any(p.get("id") == active_prof_id for p in profiles):
            active_prof_id = str(profiles[0]["id"])

        scope = str(data.get("ai_context_scope", "scene") or "scene").lower()
        if scope not in ("scene", "pin_scene", "block", "full", "none"):
            scope = "scene"

        raw_skill_ids = data.get("ai_active_skill_ids")
        skill_ids: List[str] = []
        if isinstance(raw_skill_ids, list):
            for item in raw_skill_ids:
                sid = str(item or "").strip()
                if sid and sid not in skill_ids:
                    skill_ids.append(sid)
        else:
            legacy_sid = str(data.get("ai_active_skill_id", "") or "").strip()
            if legacy_sid:
                skill_ids.append(legacy_sid)

        director_preset = str(data.get("director_preset_id", "default") or "default").strip()
        if director_preset not in VALID_DIRECTOR_PRESET_IDS:
            director_preset = "default"
        director_custom = str(data.get("director_custom_prompt", "") or "")
        raw_secs = data.get("comp_desk_sections")
        comp_desk_sections: Dict[str, bool] = (
            {str(k): bool(v) for k, v in raw_secs.items()}
            if isinstance(raw_secs, dict)
            else {}
        )
        raw_bm_zoom = data.get("comp_desk_blocking_zoom", 1.0)
        try:
            comp_desk_blocking_zoom = (
                float(raw_bm_zoom) if not isinstance(raw_bm_zoom, bool) else 1.0
            )
        except (TypeError, ValueError):
            comp_desk_blocking_zoom = 1.0
        comp_desk_blocking_zoom = round(max(0.50, min(4.00, comp_desk_blocking_zoom)), 2)

        return cls(
            storage_dir=str(data.get("storage_dir", "") or ""),
            language=lang,
            theme=theme,
            last_project_id=(
                str(data["last_project_id"]) if data.get("last_project_id") else None
            ),
            window_x=_opt_int(data.get("window_x")),
            window_y=_opt_int(data.get("window_y")),
            window_width=_opt_int(data.get("window_width")),
            window_height=_opt_int(data.get("window_height")),
            window_maximized=bool(data.get("window_maximized", False)),
            splitter_sizes=[int(raw_sizes[0]), int(raw_sizes[1])],
            sidebar_collapsed=bool(data.get("sidebar_collapsed", False)),
            auto_alternate_speaker=bool(data.get("auto_alternate_speaker", True)),
            ui_scale=ui_scale,
            auto_check_update=bool(data.get("auto_check_update", True)),
            update_mirror_url=str(data.get("update_mirror_url", "") or "").strip(),
            close_to_tray=bool(data.get("close_to_tray", True)),
            ai_panel_open=bool(data.get("ai_panel_open", False)),
            ai_panel_width=ai_panel_width,
            ai_profiles=profiles,
            active_ai_profile_id=active_prof_id,
            ai_context_scope=scope,
            ai_include_images=bool(data.get("ai_include_images", False)),
            ai_script_edit_mode=bool(data.get("ai_script_edit_mode", False)),
            ai_active_skill_ids=skill_ids,
            agent_mirror_hot_reload=bool(data.get("agent_mirror_hot_reload", True)),
            director_preset_id=director_preset,
            director_custom_prompt=director_custom,
            comp_desk_expanded=bool(data.get("comp_desk_expanded", False)),
            comp_desk_sections=comp_desk_sections,
            comp_desk_blocking_zoom=comp_desk_blocking_zoom,
        )


def atomic_write_json(target_path: Path, payload: dict) -> None:
    """Write JSON atomically using UTF-8, temp file, and os.replace."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_name(f"{target_path.name}.tmp")
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, target_path)


class ConfigManager:
    """Manages loading and atomically saving app_config.json."""

    def __init__(self, config_path: Optional[Path] = None) -> None:
        if config_path is not None:
            self.config_path = Path(config_path)
            self._using_fallback_config = False
        else:
            primary = get_config_path()
            if is_dir_writable(get_app_dir()):
                self.config_path = primary
                self._using_fallback_config = False
            else:
                self.config_path = get_fallback_storage_dir() / "app_config.json"
                self._using_fallback_config = True
        self.config = AppConfig()
        self.load()

    @property
    def using_fallback_config(self) -> bool:
        return self._using_fallback_config

    def load(self) -> AppConfig:
        needs_encrypt_migration = False
        if self.config_path.is_file():
            try:
                with open(self.config_path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    raw_profiles = data.get("ai_profiles")
                    if isinstance(raw_profiles, list):
                        for item in raw_profiles:
                            if isinstance(item, dict):
                                raw_key = str(item.get("api_key", "") or "").strip()
                                if raw_key and not is_encrypted_secret(raw_key):
                                    needs_encrypt_migration = True
                                    break
                    self.config = AppConfig.from_dict(data)
            except (OSError, json.JSONDecodeError):
                self.config = AppConfig()
        if needs_encrypt_migration:
            self.save()
        return self.config

    def save(self) -> bool:
        try:
            payload = asdict(self.config)
            raw_profiles = payload.get("ai_profiles")
            if isinstance(raw_profiles, list):
                protected_profiles: List[Dict[str, Any]] = []
                for item in raw_profiles:
                    if isinstance(item, dict):
                        copied = dict(item)
                        raw_key = str(copied.get("api_key", "") or "")
                        if raw_key:
                            copied["api_key"] = protect_secret(raw_key)
                        protected_profiles.append(copied)
                    else:
                        protected_profiles.append(item)
                payload["ai_profiles"] = protected_profiles
            atomic_write_json(self.config_path, payload)
            return True
        except OSError:
            return False

    def resolved_storage_dir(self) -> Path:
        raw = self.config.storage_dir.strip()
        if raw:
            return Path(raw).expanduser().resolve()
        return get_default_storage_dir().resolve()
