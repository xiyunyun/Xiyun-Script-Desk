"""Project storage, Copy-on-Import, deferred asset cleanup, and migration."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image, UnidentifiedImageError

from core.agent_bridge import (
    MIRROR_FILENAME,
    atomic_write_text_with_hash,
    parse_xiyun_share_md,
    serialize_project_to_mirror_md,
)
from core.config import atomic_write_json
from core.models import (
    ASSET_CATEGORY_CHARACTER,
    SUPPORTED_IMAGE_EXTS,
    CharacterAsset,
    ScriptProject,
    normalize_asset_category,
)
from core.paths import ensure_storage_layout, is_dir_writable, is_same_or_subpath

# Keep in sync with ui/theme.py CHARACTER_COLORS order
CHARACTER_COLOR_KEYS: Tuple[str, ...] = (
    "coral",
    "haze_blue",
    "sage",
    "amber",
    "lavender",
    "teal",
    "peach",
    "dusty_rose",
    "indigo",
    "olive_gold",
    "warm_brown",
    "mauve_gray",
)

_UNSAFE_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_MULTISPACE_RE = re.compile(r"\s+")
_LEGACY_PROJ_ID_RE = re.compile(r"^proj_[0-9a-f]{10}$")
_WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def sanitize_project_folder_name(title: str) -> str:
    """Convert a project title into a safe, human-readable Windows folder name."""
    cleaned = _UNSAFE_CHARS_RE.sub(" ", str(title or ""))
    cleaned = _MULTISPACE_RE.sub(" ", cleaned).strip(" ._")
    if not cleaned:
        return "Untitled"
    cleaned = cleaned[:64].rstrip(" .")
    if not cleaned:
        return "Untitled"
    stem = cleaned.split(".")[0].upper()
    if stem in _WINDOWS_RESERVED_NAMES:
        cleaned = f"_{cleaned}"
    return cleaned


MAX_PROJECT_BACKUPS = 8
BACKUP_MIN_INTERVAL_SEC = 180.0
_BACKUP_NAME_RE = re.compile(
    r"^script_\d{8}_\d{6}_\d{3}(?:_([a-z_]+))?\.json$"
)


@dataclass
class ProjectBackupInfo:
    filename: str
    path: Path
    created_at: float
    size_bytes: int
    block_count: int
    character_count: int
    reason: str = "auto"


@dataclass
class ProjectSummary:
    id: str
    title: str
    updated_at: float
    character_count: int = 0
    block_count: int = 0
    preview_snippet: str = ""
    character_previews: List[Tuple[str, str, str]] = field(default_factory=list)
    # Each item: (abs_image_path_or_empty, color_key, char_name)
    created_at: float = 0.0
    scene_count: int = 0
    dialogue_count: int = 0
    shot_count: int = 0
    comp_3d_count: int = 0
    total_duration_sec: float = 0.0
    image_count: int = 0
    scene_titles: List[str] = field(default_factory=list)
    description: str = ""
    pinned: bool = False
    cover_image_path: str = ""


@dataclass
class ProjectAssetDetail:
    id: str
    name: str
    alias: str
    color_key: str
    thumb_path: Optional[Path] = None
    source_path: Optional[Path] = None
    ref_count: int = 0


@dataclass
class ProjectSceneOutline:
    code: str
    title: str
    block_count: int = 0
    dialogue_count: int = 0
    shot_count: int = 0
    duration_sec: float = 0.0
    first_line: str = ""


@dataclass
class ProjectDetail:
    id: str
    title: str
    folder_path: Path
    updated_at: float
    created_at: float
    block_count: int = 0
    scene_count: int = 0
    dialogue_count: int = 0
    action_count: int = 0
    shot_count: int = 0
    comp_3d_count: int = 0
    body_count: int = 0
    text_char_count: int = 0
    total_duration_sec: float = 0.0
    backup_count: int = 0
    assets: List[ProjectAssetDetail] = field(default_factory=list)
    scenes: List[ProjectSceneOutline] = field(default_factory=list)
    excerpt_lines: List[Tuple[str, str]] = field(default_factory=list)
    description: str = ""
    pinned: bool = False


_INLINE_REF_RE = re.compile(r"\[\[ref:([A-Za-z0-9_-]+)\]\]")
_MD_CODE_RE = re.compile(r"`([^`]+)`")
_MD_BOLD_RE = re.compile(r"(\*\*|__)(.+?)\1")
_MD_ITALIC_RE = re.compile(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)")
_MD_PREFIX_RE = re.compile(r"^(?:[#>]+|\-\s+)\s*")
_TECH_BRACKET_RE = re.compile(r"【([^】]*)】")
_TECH_PAREN_RE = re.compile(r"[（(]([^）)]*)[）)]")
_TECH_AUDIO_TAIL_RE = re.compile(r"(?:音频参考|参考音频|BGM\s*参考|配乐参考)\s*[:：].*$")
_TECH_HINT_RE = re.compile(
    r"(?:参考背景|参考图|提示词|对应|目录|Shot\s*\d|S\d{2}|#\d+|已完成|未完成|待生成|已生成"
    r"|动作迁移|总景|空间参考|闭源|开源|模型平台|模型|机位|运镜|固定全景|音频|配乐|BGM"
    r"|@\S|\b\d+(?:\.\d+)?\s*(?:s|sec|秒)\b)",
    re.IGNORECASE,
)
_DUP_SEP_RE = re.compile(r"(?:\s*[·|/]\s*){2,}")
_NORM_MIDDOT_RE = re.compile(r"\s*·\s*")
_EDGE_SEP_RE = re.compile(r"^[\s·|/,:：;；，。、—–-]+|[\s·|/,;；，—–-]+$")


def clean_preview_text(raw: str, max_len: int = 0) -> str:
    """Strip Markdown markers and technical production notes for clean UI previews."""
    if not raw:
        return ""
    base = " ".join(str(raw).split()).strip()
    if not base:
        return ""

    # First strip Markdown inline formatting so fallback text is already readable
    plain = _MD_PREFIX_RE.sub("", base)
    plain = _MD_CODE_RE.sub(r"\1", plain)
    plain = _MD_BOLD_RE.sub(r"\2", plain)
    plain = _MD_ITALIC_RE.sub(r"\1", plain)
    plain = " ".join(plain.split()).strip()

    cleaned = _TECH_BRACKET_RE.sub(
        lambda m: "" if _TECH_HINT_RE.search(m.group(1)) else m.group(0),
        plain,
    )
    cleaned = _TECH_PAREN_RE.sub(
        lambda m: "" if _TECH_HINT_RE.search(m.group(1)) else m.group(0),
        cleaned,
    )
    cleaned = _TECH_AUDIO_TAIL_RE.sub("", cleaned)
    cleaned = _DUP_SEP_RE.sub(" · ", cleaned)
    cleaned = _NORM_MIDDOT_RE.sub(" · ", cleaned)
    cleaned = _EDGE_SEP_RE.sub("", cleaned)
    cleaned = " ".join(cleaned.split()).strip()

    # Keep markdown-stripped text if everything was inside technical tags
    result = cleaned if cleaned else plain
    if max_len > 0 and len(result) > max_len:
        result = result[: max(1, max_len - 1)].rstrip() + "…"
    return result


def _summarize_raw_blocks(
    project_id: str,
    title: str,
    updated_at: float,
    created_at: float,
    char_previews: List[Tuple[str, str, str]],
    char_name_map: Dict[str, str],
    image_count: int,
    blocks: List[dict],
    description: str = "",
    pinned: bool = False,
) -> ProjectSummary:
    """Shared summary builder used by both list_projects() and build_project_summary()."""
    snippet_parts: List[str] = []
    scene_titles: List[str] = []
    scene_count = 0
    dialogue_count = 0
    shot_count = 0
    comp_3d_count = 0
    total_dur = 0.0

    for b in blocks:
        btype = str(b.get("type", "body"))
        if btype == "scene":
            scene_count += 1
            loc = str(b.get("scene_location", "") or "").strip()
            tm = str(b.get("scene_time", "") or "").strip()
            raw_title = " · ".join(x for x in (loc, tm) if x)
            if raw_title:
                scene_titles.append(raw_title)
                if len(" · ".join(snippet_parts)) < 72 and len(snippet_parts) < 2:
                    clean_sc = " · ".join(
                        part for part in (clean_preview_text(loc), clean_preview_text(tm)) if part
                    )
                    if clean_sc:
                        snippet_parts.append(clean_sc)
        else:
            if btype == "dialogue":
                dialogue_count += 1
            elif btype in ("camera", "composition"):
                shot_count += 1
            if b.get("composition_spec"):
                comp_3d_count += 1
            try:
                dur_v = float(b.get("duration_sec", 0.0) or 0.0)
            except (TypeError, ValueError):
                dur_v = 0.0
            if dur_v > 0.0:
                total_dur += dur_v
            if len(" · ".join(snippet_parts)) < 72 and len(snippet_parts) < 2:
                txt = str(b.get("content", "") or "").strip()
                if txt:
                    txt = _INLINE_REF_RE.sub(
                        lambda m: f"@{char_name_map.get(m.group(1), '?')}", txt
                    )
                    cleaned_txt = clean_preview_text(txt)
                    if cleaned_txt:
                        snippet_parts.append(cleaned_txt)

    clean_desc = " ".join(str(description or "").split()).strip()[:160]
    snippet = clean_desc if clean_desc else " · ".join(snippet_parts)
    if len(snippet) > 96:
        snippet = snippet[:95].rstrip() + "…"

    cover_image_path = ""
    for abs_img, _ck, _cn in char_previews:
        if abs_img:
            cover_image_path = abs_img
            break

    return ProjectSummary(
        id=project_id,
        title=title or project_id,
        updated_at=updated_at,
        character_count=len(char_previews),
        block_count=len(blocks),
        preview_snippet=snippet,
        character_previews=char_previews,
        created_at=created_at,
        scene_count=scene_count,
        dialogue_count=dialogue_count,
        shot_count=shot_count,
        comp_3d_count=comp_3d_count,
        total_duration_sec=round(total_dur, 1),
        image_count=image_count,
        scene_titles=scene_titles,
        description=clean_desc,
        pinned=bool(pinned),
        cover_image_path=cover_image_path,
    )


def sanitize_filename_stem(stem: str) -> str:
    cleaned = _UNSAFE_CHARS_RE.sub("_", stem).strip(" ._")
    if not cleaned:
        return "image"
    return cleaned[:48]


def validate_image_file(source_path: Path) -> bool:
    """Verify extension and integrity using Pillow without leaving file handles open."""
    if not source_path.is_file():
        return False
    if source_path.suffix.lower() not in SUPPORTED_IMAGE_EXTS:
        return False
    try:
        with Image.open(source_path) as img:
            img.verify()
        return True
    except (UnidentifiedImageError, OSError, ValueError):
        return False


class StorageManager:
    """Manages portable ScriptData/projects/<project_id> storage."""

    def __init__(self, storage_root: Path) -> None:
        self._storage_root = Path(storage_root).resolve()
        self._projects_dir_norm = os.path.normcase(os.path.normpath(str(self.projects_dir)))
        self._last_mirror_hashes: Dict[str, str] = {}

    @property
    def storage_root(self) -> Path:
        return self._storage_root

    @storage_root.setter
    def storage_root(self, new_root: Path) -> None:
        self._storage_root = Path(new_root).resolve()
        self._projects_dir_norm = os.path.normcase(os.path.normpath(str(self.projects_dir)))

    @property
    def projects_dir(self) -> Path:
        return self._storage_root / "projects"

    def ensure_ready(self) -> Path:
        return ensure_storage_layout(self._storage_root)

    def project_dir(self, project_id: str) -> Path:
        return self.projects_dir / project_id

    def script_path(self, project_id: str) -> Path:
        return self.project_dir(project_id) / "script.json"

    def mirror_script_path(self, project_id: str) -> Path:
        return self.project_dir(project_id) / MIRROR_FILENAME

    def last_mirror_hash(self, project_id: str) -> Optional[str]:
        return self._last_mirror_hashes.get(project_id)

    def set_last_mirror_hash(self, project_id: str, digest: str) -> None:
        self._last_mirror_hashes[project_id] = digest

    def sync_project_mirror(self, project: ScriptProject) -> Tuple[Path, str]:
        """Write AI/human-readable mirror `script.xiyun.md` atomically and cache its SHA-256."""
        mirror_path = self.mirror_script_path(project.id)
        md_text = serialize_project_to_mirror_md(project, self)
        digest = atomic_write_text_with_hash(mirror_path, md_text)
        self._last_mirror_hashes[project.id] = digest
        return (mirror_path, digest)

    def assets_dir(self, project_id: str) -> Path:
        return self.project_dir(project_id) / "assets"

    def backups_dir(self, project_id: str) -> Path:
        return self.project_dir(project_id) / "backups"

    def _backup_files_sorted(self, project_id: str) -> List[Path]:
        bdir = self.backups_dir(project_id)
        if not bdir.is_dir():
            return []
        files = [p for p in bdir.iterdir() if p.is_file() and _BACKUP_NAME_RE.match(p.name)]
        files.sort(key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
        return files

    def create_project_backup(
        self,
        project_id: str,
        reason: str = "auto",
        force: bool = False,
    ) -> Optional[Path]:
        """Snapshot current script.json into backups/ with rolling retention (max 8)."""
        src = self.script_path(project_id)
        if not src.is_file():
            return None
        try:
            raw = src.read_bytes()
            parsed = json.loads(raw.decode("utf-8"))
            if not isinstance(parsed, dict):
                return None
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return None

        safe_reason = re.sub(r"[^a-z_]+", "", str(reason or "auto").lower()) or "auto"
        existing = self._backup_files_sorted(project_id)
        cur_hash = hashlib.sha256(raw).hexdigest()
        now = time.time()

        if existing and not force:
            latest = existing[0]
            try:
                latest_mtime = latest.stat().st_mtime
                if (now - latest_mtime) < BACKUP_MIN_INTERVAL_SEC:
                    return None
                latest_hash = hashlib.sha256(latest.read_bytes()).hexdigest()
                if latest_hash == cur_hash:
                    return None
            except OSError:
                pass
        elif existing and force and safe_reason != "manual":
            try:
                latest_hash = hashlib.sha256(existing[0].read_bytes()).hexdigest()
                if latest_hash == cur_hash:
                    return existing[0]
            except OSError:
                pass

        bdir = self.backups_dir(project_id)
        bdir.mkdir(parents=True, exist_ok=True)
        dt = datetime.fromtimestamp(now)
        ms = int(dt.microsecond / 1000)
        name = f"script_{dt.strftime('%Y%m%d_%H%M%S')}_{ms:03d}_{safe_reason}.json"
        dest = bdir / name
        suffix = 1
        while dest.exists():
            name = f"script_{dt.strftime('%Y%m%d_%H%M%S')}_{min(999, ms + suffix):03d}_{safe_reason}.json"
            dest = bdir / name
            suffix += 1
            if suffix > 20:
                break

        tmp_path = dest.with_name(f"{dest.name}.tmp")
        try:
            with open(tmp_path, "wb") as handle:
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, dest)
        except OSError:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
            return None

        # Prune oldest snapshots beyond cap
        after = self._backup_files_sorted(project_id)
        for stale in after[MAX_PROJECT_BACKUPS:]:
            try:
                stale.unlink()
            except OSError:
                pass
        return dest

    def list_project_backups(self, project_id: str) -> List[ProjectBackupInfo]:
        """List rolling JSON snapshots for *project_id*, newest-first."""
        items: List[ProjectBackupInfo] = []
        for path in self._backup_files_sorted(project_id):
            m = _BACKUP_NAME_RE.match(path.name)
            reason = (m.group(1) if m and m.group(1) else "auto")
            try:
                st = path.stat()
                data = json.loads(path.read_text(encoding="utf-8"))
                blocks_n = len(data.get("blocks", []) or []) if isinstance(data, dict) else 0
                chars_n = len(data.get("characters", []) or []) if isinstance(data, dict) else 0
                items.append(
                    ProjectBackupInfo(
                        filename=path.name,
                        path=path,
                        created_at=float(st.st_mtime),
                        size_bytes=int(st.st_size),
                        block_count=blocks_n,
                        character_count=chars_n,
                        reason=reason,
                    )
                )
            except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
                continue
        return items

    def restore_project_backup(
        self,
        project_id: str,
        backup_path: Path,
    ) -> Optional[ScriptProject]:
        """Safely restore a snapshot after saving a before_restore backup of current script.json."""
        bdir_nc = os.path.normcase(os.path.normpath(str(self.backups_dir(project_id))))
        cand_nc = os.path.normcase(os.path.normpath(str(backup_path)))
        if not cand_nc.startswith(bdir_nc + os.sep) or not backup_path.is_file():
            return None
        try:
            data = json.loads(backup_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return None
            restored = ScriptProject.from_dict(data)
            restored.id = project_id
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
            return None

        self.create_project_backup(project_id, reason="before_restore", force=True)
        self.save_project(restored, sync_mirror=True, create_backup=False)
        return restored

    def resolve_asset_path(self, project_id: str, rel_path: str) -> Optional[Path]:
        if not rel_path or os.path.isabs(rel_path):
            return None
        base = os.path.normpath(os.path.join(str(self.projects_dir), project_id))
        cand = os.path.normpath(os.path.join(base, rel_path))
        base_nc = os.path.normcase(base)
        cand_nc = os.path.normcase(cand)
        if cand_nc != base_nc and not cand_nc.startswith(base_nc + os.sep):
            return None
        return Path(cand)

    def build_project_summary(self, project: ScriptProject) -> ProjectSummary:
        """Build a ProjectSummary directly from an in-memory project without disk re-reads."""
        char_name_map: Dict[str, str] = {}
        char_previews: List[Tuple[str, str, str]] = []
        base_str = str(self.project_dir(project.id))
        base_nc = os.path.normcase(os.path.normpath(base_str))
        image_count = 0
        for c in project.characters:
            cname = c.name or c.alias or "?"
            char_name_map[c.id] = cname
            abs_path = ""
            if c.image_rel_path and not os.path.isabs(c.image_rel_path):
                cand = os.path.normpath(os.path.join(base_str, c.image_rel_path))
                cand_nc = os.path.normcase(cand)
                if (cand_nc == base_nc or cand_nc.startswith(base_nc + os.sep)) and os.path.isfile(cand):
                    abs_path = cand
                    image_count += 1
            char_previews.append((abs_path, c.color_key, cname))

        blocks_data = [
            {
                "type": b.type,
                "scene_location": b.scene_location,
                "scene_time": b.scene_time,
                "content": b.content,
                "composition_spec": b.composition_spec,
                "duration_sec": b.duration_sec,
            }
            for b in project.blocks
        ]

        updated_at = float(project.updated_at or 0.0)
        created_at = updated_at
        sf = self.script_path(project.id)
        try:
            if sf.is_file():
                st = sf.stat()
                ctime = float(st.st_ctime or 0.0)
                if ctime > 0.0:
                    created_at = min(ctime, updated_at) if updated_at > 0.0 else ctime
        except OSError:
            pass

        return _summarize_raw_blocks(
            project_id=project.id,
            title=project.title or project.id,
            updated_at=updated_at,
            created_at=created_at,
            char_previews=char_previews,
            char_name_map=char_name_map,
            image_count=image_count,
            blocks=blocks_data,
            description=project.description,
            pinned=project.pinned,
        )

    def build_project_detail(self, project: ScriptProject) -> ProjectDetail:
        """Build rich ProjectDetail (stats, cast gallery with ref counts, scene outline, excerpt)."""
        folder = self.project_dir(project.id)
        updated_at = float(project.updated_at or 0.0)
        created_at = updated_at
        sf = self.script_path(project.id)
        try:
            if sf.is_file():
                st = sf.stat()
                ctime = float(st.st_ctime or 0.0)
                if ctime > 0.0:
                    created_at = min(ctime, updated_at) if updated_at > 0.0 else ctime
        except OSError:
            pass

        char_name_map: Dict[str, str] = {
            c.id: (c.name or c.alias or "?") for c in project.characters
        }
        ref_counts: Dict[str, int] = {c.id: 0 for c in project.characters}

        def _clean_text(raw: str) -> str:
            t = _INLINE_REF_RE.sub(lambda m: f"@{char_name_map.get(m.group(1), '?')}", raw or "")
            return clean_preview_text(t)

        scene_count = 0
        dialogue_count = 0
        action_count = 0
        shot_count = 0
        comp_3d_count = 0
        body_count = 0
        text_char_count = 0
        total_dur = 0.0
        scenes: List[ProjectSceneOutline] = []
        cur_scene: Optional[ProjectSceneOutline] = None
        excerpt_lines: List[Tuple[str, str]] = []

        for b in project.blocks:
            btype = b.type
            seen_cids: set[str] = set()
            if b.character_id and b.character_id in ref_counts:
                seen_cids.add(b.character_id)
            for m in _INLINE_REF_RE.finditer(b.content or ""):
                cid = m.group(1)
                if cid in ref_counts:
                    seen_cids.add(cid)
            if isinstance(b.composition_spec, dict):
                for actor in b.composition_spec.get("actors") or []:
                    if isinstance(actor, dict):
                        acid = str(actor.get("character_id") or "")
                        if acid in ref_counts:
                            seen_cids.add(acid)
                bcid = str(b.composition_spec.get("backdrop_char_id") or "")
                if bcid in ref_counts:
                    seen_cids.add(bcid)
            for cid in seen_cids:
                ref_counts[cid] += 1

            if btype == "scene":
                scene_count += 1
                loc = (b.scene_location or "").strip()
                tm = (b.scene_time or "").strip()
                text_char_count += len(loc) + len(tm)
                stitle = " · ".join(
                    part for part in (clean_preview_text(loc), clean_preview_text(tm)) if part
                )
                cur_scene = ProjectSceneOutline(
                    code=f"S{scene_count:02d}",
                    title=stitle,
                )
                scenes.append(cur_scene)
                continue

            clean = _clean_text(b.content or "")
            text_char_count += len(clean)
            dur_v = float(b.duration_sec or 0.0)
            if dur_v > 0.0:
                total_dur += dur_v
            if b.composition_spec:
                comp_3d_count += 1

            if btype == "dialogue":
                dialogue_count += 1
            elif btype == "action":
                action_count += 1
            elif btype in ("camera", "composition"):
                shot_count += 1
            else:
                body_count += 1

            if cur_scene is not None:
                cur_scene.block_count += 1
                if btype == "dialogue":
                    cur_scene.dialogue_count += 1
                if btype in ("camera", "composition"):
                    cur_scene.shot_count += 1
                if dur_v > 0.0:
                    cur_scene.duration_sec = round(cur_scene.duration_sec + dur_v, 1)
                if not cur_scene.first_line and clean:
                    if btype == "dialogue" and b.character_id and b.character_id in char_name_map:
                        cur_scene.first_line = f"{char_name_map[b.character_id]}：{clean}"
                    else:
                        cur_scene.first_line = clean

            if len(excerpt_lines) < 6 and clean:
                if btype == "dialogue" and b.character_id and b.character_id in char_name_map:
                    excerpt_lines.append((char_name_map[b.character_id], clean))
                else:
                    excerpt_lines.append((btype, clean))

        assets: List[ProjectAssetDetail] = []
        for c in project.characters:
            thumb = self.resolve_asset_path(project.id, c.image_rel_path) if c.image_rel_path else None
            if thumb is not None and not thumb.is_file():
                thumb = None
            src_rel = c.source_image_rel_path or c.image_rel_path
            src = self.resolve_asset_path(project.id, src_rel) if src_rel else None
            if src is not None and not src.is_file():
                src = thumb
            assets.append(
                ProjectAssetDetail(
                    id=c.id,
                    name=c.name or c.alias or "?",
                    alias=c.alias or "",
                    color_key=c.color_key,
                    thumb_path=thumb,
                    source_path=src,
                    ref_count=ref_counts.get(c.id, 0),
                )
            )

        backup_count = len(self._backup_files_sorted(project.id))
        return ProjectDetail(
            id=project.id,
            title=project.title or project.id,
            folder_path=folder,
            updated_at=updated_at,
            created_at=created_at,
            block_count=len(project.blocks),
            scene_count=scene_count,
            dialogue_count=dialogue_count,
            action_count=action_count,
            shot_count=shot_count,
            comp_3d_count=comp_3d_count,
            body_count=body_count,
            text_char_count=text_char_count,
            total_duration_sec=round(total_dur, 1),
            backup_count=backup_count,
            assets=assets,
            scenes=scenes,
            excerpt_lines=excerpt_lines,
            description=" ".join(str(project.description or "").split()).strip()[:160],
            pinned=bool(project.pinned),
        )

    def load_project_detail(self, project_id: str) -> Optional[ProjectDetail]:
        """Load full rich detail for *project_id* from disk."""
        proj = self.load_project(project_id)
        if proj is None:
            return None
        return self.build_project_detail(proj)

    def has_projects(self) -> bool:
        return len(self.list_projects()) > 0

    def list_projects(self) -> List[ProjectSummary]:
        summaries: List[ProjectSummary] = []
        if not self.projects_dir.is_dir():
            return summaries
        for entry in self.projects_dir.iterdir():
            if not entry.is_dir():
                continue
            script_file = entry / "script.json"
            if not script_file.is_file():
                continue
            try:
                st = script_file.stat()
                with open(script_file, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                chars_raw = data.get("characters", []) or []
                blocks_raw = data.get("blocks", []) or []
                char_name_map = {}
                char_previews: List[Tuple[str, str, str]] = []
                image_count = 0
                base_str = os.path.normpath(str(entry))
                base_nc = os.path.normcase(base_str)
                for c in chars_raw:
                    if not isinstance(c, dict):
                        continue
                    cid = str(c.get("id", ""))
                    cname = str(c.get("name", "") or c.get("alias", "") or "?")
                    ckey = str(c.get("color_key", "coral"))
                    rel = str(c.get("image_rel_path", "") or "")
                    char_name_map[cid] = cname
                    abs_path = ""
                    if rel and not os.path.isabs(rel):
                        cand = os.path.normpath(os.path.join(base_str, rel))
                        cand_nc = os.path.normcase(cand)
                        if (cand_nc == base_nc or cand_nc.startswith(base_nc + os.sep)) and os.path.isfile(cand):
                            abs_path = cand
                            image_count += 1
                    char_previews.append((abs_path, ckey, cname))

                valid_blocks = [b for b in blocks_raw if isinstance(b, dict)]
                updated_at = float(data.get("updated_at", 0.0) or 0.0)
                if updated_at <= 0.0:
                    updated_at = float(st.st_mtime or 0.0)
                ctime = float(st.st_ctime or 0.0)
                created_at = min(ctime, updated_at) if (ctime > 0.0 and updated_at > 0.0) else (ctime or updated_at)

                summaries.append(
                    _summarize_raw_blocks(
                        project_id=entry.name,
                        title=str(data.get("title") or entry.name),
                        updated_at=updated_at,
                        created_at=created_at,
                        char_previews=char_previews,
                        char_name_map=char_name_map,
                        image_count=image_count,
                        blocks=valid_blocks,
                        description=str(data.get("description", "") or ""),
                        pinned=bool(data.get("pinned", False)),
                    )
                )
            except (OSError, json.JSONDecodeError, ValueError):
                continue
        summaries.sort(key=lambda item: (0 if item.pinned else 1, -item.updated_at))
        return summaries

    def allocate_project_folder_name(self, title: str, exclude_name: Optional[str] = None) -> str:
        """Allocate a unique case-insensitive readable folder name under projects/."""
        base = sanitize_project_folder_name(title)
        existing_lower: set[str] = set()
        if self.projects_dir.is_dir():
            excl_lower = exclude_name.lower() if exclude_name else None
            for entry in self.projects_dir.iterdir():
                if not entry.is_dir():
                    continue
                if excl_lower is not None and entry.name.lower() == excl_lower:
                    continue
                existing_lower.add(entry.name.lower())
        if base.lower() not in existing_lower:
            return base
        idx = 2
        while True:
            candidate = f"{base} ({idx})"
            if candidate.lower() not in existing_lower:
                return candidate
            idx += 1

    def create_project(self, title: str) -> ScriptProject:
        self.ensure_ready()
        clean_title = title.strip() or "Untitled"
        folder_name = self.allocate_project_folder_name(clean_title)
        now = time.time()
        project = ScriptProject(
            id=folder_name,
            title=clean_title,
            characters=[],
            blocks=[],
            updated_at=now,
        )
        self.assets_dir(folder_name).mkdir(parents=True, exist_ok=True)
        self.save_project(project)
        return project

    def rename_project(self, project: ScriptProject, new_title: str) -> Tuple[str, str]:
        """Rename project title and synchronize its readable folder name on disk."""
        old_id = project.id
        cleaned_title = new_title.strip() or project.title
        project.title = cleaned_title
        new_folder = self.allocate_project_folder_name(cleaned_title, exclude_name=old_id)
        new_id = old_id

        if new_folder != old_id:
            old_dir = self.project_dir(old_id)
            new_dir = self.project_dir(new_folder)
            if old_dir.is_dir():
                try:
                    if old_id.lower() == new_folder.lower():
                        # Case-only rename on Windows requires a temporary hop
                        tmp_dir = self.projects_dir / f".__rename_{uuid.uuid4().hex[:8]}"
                        old_dir.rename(tmp_dir)
                        tmp_dir.rename(new_dir)
                    else:
                        old_dir.rename(new_dir)
                    new_id = new_folder
                except OSError:
                    # Directory locked by another process: keep old folder, still persist new title
                    new_id = old_id
            else:
                new_id = new_folder

        project.id = new_id
        if new_id != old_id:
            self._last_mirror_hashes.pop(old_id, None)
        self.save_project(project)
        return (old_id, new_id)

    def migrate_legacy_project_dirs(self) -> Dict[str, str]:
        """Rename legacy proj_<10hex> directories to readable title-based folder names."""
        migrated: Dict[str, str] = {}
        if not self.projects_dir.is_dir():
            return migrated
        entries = sorted(self.projects_dir.iterdir(), key=lambda p: p.name)
        for entry in entries:
            if not entry.is_dir() or not _LEGACY_PROJ_ID_RE.match(entry.name):
                continue
            script_file = entry / "script.json"
            if not script_file.is_file():
                continue
            try:
                with open(script_file, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if not isinstance(data, dict):
                    continue
                title = str(data.get("title") or entry.name)
                new_folder = self.allocate_project_folder_name(title, exclude_name=entry.name)
                if new_folder == entry.name:
                    continue
                new_dir = self.projects_dir / new_folder
                entry.rename(new_dir)
                data["id"] = new_folder
                atomic_write_json(new_dir / "script.json", data)
                migrated[entry.name] = new_folder
            except (OSError, json.JSONDecodeError, ValueError):
                continue
        return migrated

    def load_project(self, project_id: str) -> Optional[ScriptProject]:
        path = self.script_path(project_id)
        if not path.is_file():
            return None
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            project = ScriptProject.from_dict(data)
            project.id = project_id
            return project
        except (OSError, json.JSONDecodeError, ValueError):
            return None

    def update_project_metadata(
        self,
        project_id: str,
        *,
        description: Optional[str] = None,
        pinned: Optional[bool] = None,
    ) -> bool:
        """Update lightweight card metadata (description / pinned) without bumping updated_at."""
        path = self.script_path(project_id)
        if not path.is_file():
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if not isinstance(data, dict):
                return False
            if description is not None:
                data["description"] = " ".join(str(description).split()).strip()[:160]
            if pinned is not None:
                data["pinned"] = bool(pinned)
            atomic_write_json(path, data)
            return True
        except (OSError, json.JSONDecodeError, ValueError):
            return False

    def save_project(
        self,
        project: ScriptProject,
        sync_mirror: bool = True,
        create_backup: bool = True,
    ) -> None:
        project.updated_at = time.time()
        proj_dir = self.project_dir(project.id)
        (proj_dir / "assets").mkdir(parents=True, exist_ok=True)
        if create_backup and (proj_dir / "script.json").is_file():
            self.create_project_backup(project.id, reason="auto", force=False)
        atomic_write_json(proj_dir / "script.json", project.to_dict())
        if sync_mirror:
            self.sync_project_mirror(project)

    def delete_project(self, project_id: str) -> bool:
        proj_dir = self.project_dir(project_id)
        if not proj_dir.is_dir():
            return False
        shutil.rmtree(proj_dir, ignore_errors=False)
        self._last_mirror_hashes.pop(project_id, None)
        return True

    def duplicate_project(
        self,
        source_project_id: str,
        new_title: str,
        include_script_blocks: bool = True,
    ) -> Optional[ScriptProject]:
        """Duplicate a project into a new readable folder, copying all referenced character assets."""
        source = self.load_project(source_project_id)
        if source is None:
            return None
        clean_title = (new_title or "").strip() or source.title
        new_folder = self.allocate_project_folder_name(clean_title)
        new_assets = self.assets_dir(new_folder)
        new_assets.mkdir(parents=True, exist_ok=True)

        copied_rel: set[str] = set()
        for ch in source.characters:
            for rel in (ch.image_rel_path, ch.source_image_rel_path):
                norm_rel = (rel or "").replace("\\", "/").strip()
                if not norm_rel or norm_rel in copied_rel:
                    continue
                src_file = self.resolve_asset_path(source_project_id, norm_rel)
                if src_file is not None and src_file.is_file():
                    dest_file = new_assets / src_file.name
                    shutil.copy2(src_file, dest_file)
                    copied_rel.add(norm_rel)

        new_proj = ScriptProject(
            id=new_folder,
            title=clean_title,
            characters=[c.clone() for c in source.characters],
            blocks=[b.clone() for b in source.blocks] if include_script_blocks else [],
            updated_at=time.time(),
            asset_categories=list(source.asset_categories),
            description=source.description,
            pinned=False,
        )
        self.save_project(new_proj)
        return new_proj

    def import_xiyun_script(self, source_path: Path) -> ScriptProject:
        """Import a shareable `.xiyun.md` file as a new readable project folder."""
        src = Path(source_path)
        raw_text = src.read_text(encoding="utf-8")
        stem = src.name
        if stem.lower().endswith(".xiyun.md"):
            stem = stem[: -len(".xiyun.md")]
        else:
            stem = src.stem
        parsed = parse_xiyun_share_md(raw_text, fallback_title=stem or "Untitled")
        if not parsed.blocks and not parsed.characters:
            raise ValueError("empty_script")
        new_folder = self.allocate_project_folder_name(parsed.title or stem or "Untitled")
        parsed.id = new_folder
        parsed.updated_at = time.time()
        self.assets_dir(new_folder).mkdir(parents=True, exist_ok=True)
        self.save_project(parsed, sync_mirror=True, create_backup=False)
        return parsed

    def import_character_image(
        self,
        project: ScriptProject,
        source_path: str | Path,
        existing_character: Optional[CharacterAsset] = None,
        category: str = ASSET_CATEGORY_CHARACTER,
    ) -> CharacterAsset:
        """Validate and Copy-on-Import an image into project/assets/.

        When replacing an existing character's avatar, the old image file is
        intentionally kept on disk so Ctrl+Z undo never creates broken links;
        call cleanup_orphan_assets() during close/housekeeping.
        """
        src = Path(source_path)
        if not validate_image_file(src):
            raise ValueError(f"Unsupported or invalid image: {src.name}")

        assets = self.assets_dir(project.id)
        assets.mkdir(parents=True, exist_ok=True)

        ext = src.suffix.lower()
        stem_safe = sanitize_filename_stem(src.stem)
        dest_name = f"{uuid.uuid4().hex[:8]}_{stem_safe}{ext}"
        dest_path = assets / dest_name
        shutil.copy2(src, dest_path)

        rel_path = f"assets/{dest_name}"
        if existing_character is not None:
            existing_character.image_rel_path = rel_path
            existing_character.source_image_rel_path = rel_path
            return existing_character

        used_colors = {c.color_key for c in project.characters}
        color_key = CHARACTER_COLOR_KEYS[len(project.characters) % len(CHARACTER_COLOR_KEYS)]
        for key in CHARACTER_COLOR_KEYS:
            if key not in used_colors:
                color_key = key
                break

        char = CharacterAsset(
            id=f"char_{uuid.uuid4().hex[:8]}",
            name=src.stem.strip() or stem_safe,
            image_rel_path=rel_path,
            color_key=color_key,
            alias="",
            source_image_rel_path=rel_path,
            category=normalize_asset_category(category),
        )
        project.characters.append(char)
        return char

    def save_cropped_character_avatar(
        self,
        project: ScriptProject,
        character: CharacterAsset,
        cropped_qimage: object,
        new_source_path: Optional[str | Path] = None,
    ) -> CharacterAsset:
        """Persist a 1:1 cropped avatar PNG while preserving the original uncropped source image.

        Old asset files stay on disk until cleanup_orphan_assets() runs so Ctrl+Z Undo works.
        """
        assets = self.assets_dir(project.id)
        assets.mkdir(parents=True, exist_ok=True)

        stem_source = character.name
        if new_source_path is not None:
            src = Path(new_source_path)
            if not validate_image_file(src):
                raise ValueError(f"Unsupported or invalid image: {src.name}")
            ext = src.suffix.lower()
            src_stem = sanitize_filename_stem(src.stem)
            src_dest_name = f"{uuid.uuid4().hex[:8]}_src_{src_stem}{ext}"
            shutil.copy2(src, assets / src_dest_name)
            character.source_image_rel_path = f"assets/{src_dest_name}"
            stem_source = src.stem
        elif not character.source_image_rel_path and character.image_rel_path:
            character.source_image_rel_path = character.image_rel_path

        crop_stem = sanitize_filename_stem(stem_source or character.id)
        crop_dest_name = f"{uuid.uuid4().hex[:8]}_crop_{crop_stem}.png"
        crop_dest_path = assets / crop_dest_name
        saved = bool(cropped_qimage.save(str(crop_dest_path), "PNG"))  # type: ignore[attr-defined]
        if not saved:
            raise OSError(f"Failed to save cropped avatar: {crop_dest_path}")

        character.image_rel_path = f"assets/{crop_dest_name}"
        return character

    def cleanup_orphan_assets(self, project: ScriptProject, extra_referenced: Optional[set[str]] = None) -> int:
        """Remove unreferenced files in project/assets/ safely (deferred cleanup)."""
        assets = self.assets_dir(project.id)
        if not assets.is_dir():
            return 0
        referenced: set[str] = set()
        for c in project.characters:
            if c.image_rel_path:
                referenced.add(c.image_rel_path.replace("\\", "/"))
            if c.source_image_rel_path:
                referenced.add(c.source_image_rel_path.replace("\\", "/"))
        if extra_referenced:
            referenced.update(p.replace("\\", "/") for p in extra_referenced if p)

        removed = 0
        for file_path in assets.iterdir():
            if not file_path.is_file():
                continue
            rel = f"assets/{file_path.name}"
            if rel not in referenced:
                try:
                    file_path.unlink()
                    removed += 1
                except OSError:
                    pass
        return removed

    @staticmethod
    def validate_new_storage_dir(old_root: Path, new_root: Path) -> Optional[str]:
        """Return an i18n error key if new_root is invalid, else None."""
        old_resolved = Path(old_root).resolve()
        new_resolved = Path(new_root).resolve()
        if old_resolved == new_resolved:
            return "settings.invalid_dir_same"
        if is_same_or_subpath(new_resolved, old_resolved):
            return "settings.invalid_dir_nested"
        if not is_dir_writable(new_resolved):
            return "settings.invalid_dir_unwritable"
        return None

    @staticmethod
    def migrate_storage(old_root: Path, new_root: Path) -> None:
        """Copy projects/ from old_root into new_root, preserving old_root as backup."""
        old_projects = Path(old_root).resolve() / "projects"
        new_projects = ensure_storage_layout(Path(new_root).resolve())
        if old_projects.is_dir():
            shutil.copytree(old_projects, new_projects, dirs_exist_ok=True)
