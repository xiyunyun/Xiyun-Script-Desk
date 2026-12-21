"""Portable path resolution compatible with source and PyInstaller frozen builds."""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path


def get_app_dir() -> Path:
    """Return the application installation directory.

    Strictly uses sys.executable when frozen (never sys._MEIPASS) so that
    app_config.json and ScriptData/ stay alongside the portable executable.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_resource_path(rel_path: str) -> Path:
    """Return the path to a bundled read-only resource (icon/static asset).

    Checks sys._MEIPASS first when frozen, falling back to get_app_dir().
    """
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidate = Path(meipass) / rel_path
            if candidate.exists():
                return candidate
    return get_app_dir() / rel_path


def get_config_path() -> Path:
    """Return the path to app_config.json next to the executable/source root."""
    return get_app_dir() / "app_config.json"


def get_default_storage_dir() -> Path:
    """Return the default portable storage directory (<app_dir>/ScriptData)."""
    return get_app_dir() / "ScriptData"


def get_fallback_storage_dir() -> Path:
    """Return the fallback writable directory in user Documents."""
    return Path.home() / "Documents" / "XiyunScriptDeskData"


def is_dir_writable(path: Path) -> bool:
    """Check whether a directory exists (or can be created) and is writable."""
    probe_file: Path | None = None
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe_file = path / f".xiyun_write_test_{uuid.uuid4().hex}"
        with open(probe_file, "wb") as handle:
            handle.write(b"ok")
        return True
    except OSError:
        return False
    finally:
        if probe_file is not None and probe_file.exists():
            try:
                os.remove(probe_file)
            except OSError:
                pass


def ensure_storage_layout(storage_root: Path) -> Path:
    """Ensure <storage_root>/projects exists and return the projects directory."""
    projects_dir = Path(storage_root).resolve() / "projects"
    projects_dir.mkdir(parents=True, exist_ok=True)
    return projects_dir


def is_same_or_subpath(candidate: Path, base: Path) -> bool:
    """Return True if candidate is the same path as base or located inside base."""
    try:
        cand_resolved = candidate.resolve()
        base_resolved = base.resolve()
        return cand_resolved == base_resolved or base_resolved in cand_resolved.parents
    except OSError:
        return False
