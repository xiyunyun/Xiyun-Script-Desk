"""Application configuration persistence (app_config.json)."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List, Optional

from core.paths import (
    get_app_dir,
    get_config_path,
    get_default_storage_dir,
    get_fallback_storage_dir,
    is_dir_writable,
)


@dataclass
class AppConfig:
    storage_dir: str = ""
    language: str = "zh"
    theme: str = "light"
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

    @classmethod
    def from_dict(cls, data: dict) -> "AppConfig":
        raw_sizes = data.get("splitter_sizes", [260, 960])
        if (
            not isinstance(raw_sizes, list)
            or len(raw_sizes) != 2
            or not all(isinstance(v, (int, float)) and v > 0 for v in raw_sizes)
        ):
            raw_sizes = [260, 960]
        lang = data.get("language", "zh")
        if lang not in ("zh", "en"):
            lang = "zh"
        theme = data.get("theme", "light")
        if theme not in ("light", "dark"):
            theme = "light"

        def _opt_int(val: object) -> Optional[int]:
            return int(val) if isinstance(val, (int, float)) and not isinstance(val, bool) else None

        raw_scale = data.get("ui_scale", 1.0)
        try:
            ui_scale = float(raw_scale) if not isinstance(raw_scale, bool) else 1.0
        except (TypeError, ValueError):
            ui_scale = 1.0
        ui_scale = round(max(0.80, min(1.60, ui_scale)), 2)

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
        if self.config_path.is_file():
            try:
                with open(self.config_path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    self.config = AppConfig.from_dict(data)
            except (OSError, json.JSONDecodeError):
                self.config = AppConfig()
        return self.config

    def save(self) -> bool:
        try:
            atomic_write_json(self.config_path, asdict(self.config))
            return True
        except OSError:
            return False

    def resolved_storage_dir(self) -> Path:
        raw = self.config.storage_dir.strip()
        if raw:
            return Path(raw).expanduser().resolve()
        return get_default_storage_dir().resolve()
