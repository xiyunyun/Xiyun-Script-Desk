"""Subscription AI / external Agent bridge (Plan A mirror hot-reload + Plan B clipboard packs).

Pure Python module (zero Qt imports) so core storage and unit checks stay headless and fast.
"""

from __future__ import annotations

import hashlib
import os
import re
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from core.ai_parser import (
    _ACTION_TAG_RE,
    _BODY_TAG_RE,
    _CAMERA_LABEL_TO_KEY,
    _CAMERA_MD_RE,
    _CAMERA_TAG_RE,
    _COMP_BODY_PREFIX_RE,
    _COMP_DESK_TAG_RE,
    _COMP_LABEL_TO_KEY,
    _COMP_TAG_RE,
    _CAMERA_BODY_PREFIX_RE,
    _DIALOGUE_STRUCTURED_RE,
    _DIALOGUE_TAG_RE,
    _EMO_PREFIX_RE,
    _FENCE_RE,
    _SCENE_LOC_LABEL_RE,
    _SCENE_TIME_LABEL_RE,
    _SCRIPT_FENCE_LANGS,
    _match_character_id,
    _restore_inline_refs,
    _strip_md_wrappers,
)
from core.composition import (
    format_composition_summary,
    normalize_spec,
    parse_ai_composition_directive,
    serialize_composition_directive,
    serialize_composition_for_ai,
)
from core.i18n import (
    CAMERA_TAG_KEYS,
    COMPOSITION_TAG_KEYS,
    LEGACY_CAMERA_TAG_KEYS,
    TRANSLATIONS,
)
from core.models import CharacterAsset, ScriptBlock, ScriptProject

if TYPE_CHECKING:
    from core.ai_skills import AISkill
    from core.storage import StorageManager

MIRROR_FILENAME = "script.xiyun.md"
AGENT_GUIDE_FILENAME = "AGENTS.md"

_INLINE_REF_RE = re.compile(r"\[\[ref:([A-Za-z0-9_-]+)\]\]")
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_MIRROR_SCENE_RE = re.compile(
    r"^\[(?:场景|シーン|scene)(?:\s+S?\d{1,3})?\]\s*(.*)$", re.IGNORECASE
)
_MIRROR_SCENE_HEADER_RE = re.compile(r"^(?:##\s*)?S\d{1,3}\s*[·|\-]\s*(.*)$", re.IGNORECASE)
_MIRROR_DIALOGUE_EMPTY_RE = re.compile(
    r"^(?:\*\*)?([^:：\n（(]{1,32}?)(?:\*\*)?\s*(?:[（(]([^）)\n]{1,48})[）)])?\s*[:：]\s*(.*)$"
)
_ORDERED_PREFIX_RE = re.compile(r"^\d{1,3}\s*[.、)]\s+")
_BULLET_PREFIX_RE = re.compile(r"^[-*•]\s+")


def _zh_camera_label(tag_key: str) -> str:
    if tag_key in CAMERA_TAG_KEYS or tag_key in LEGACY_CAMERA_TAG_KEYS:
        return TRANSLATIONS.get("zh", {}).get(f"camera.{tag_key}", tag_key)
    return tag_key or TRANSLATIONS.get("zh", {}).get("camera.medium", "中景")


def _zh_composition_label(tag_key: str) -> str:
    if tag_key in COMPOSITION_TAG_KEYS:
        return TRANSLATIONS.get("zh", {}).get(f"composition.{tag_key}", tag_key)
    return tag_key or TRANSLATIONS.get("zh", {}).get("composition.rule_of_thirds", "三分构图")


def _encode_inline_refs(text: str, project: ScriptProject) -> str:
    """Convert internal `[[ref:<id>]]` tokens into readable `@角色名` syntax."""

    def _replace(match: re.Match[str]) -> str:
        cid = match.group(1)
        char = project.get_character(cid)
        if char is None:
            return "[@未指定角色]"
        label = (char.name or "").strip() or (char.alias or "").strip() or char.id
        return f"@{label}"

    return _INLINE_REF_RE.sub(_replace, text or "")


def _append_multiline(lines: List[str], prefix: str, raw_content: str) -> None:
    parts = raw_content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    first = parts[0]
    lines.append(f"{prefix}{first}")
    for cont in parts[1:]:
        lines.append(f"  {cont}")


def serialize_project_to_mirror_md(
    project: ScriptProject,
    storage: Optional["StorageManager"] = None,
    for_sharing: bool = False,
) -> str:
    """Serialize a ScriptProject into clean, human- & AI-editable `.xiyun.md`.

    When *for_sharing* is True, omits local `assets/` paths and records Morandi
    color keys instead so the file can be shared safely across machines.
    """
    safe_title = (project.title or "Untitled").replace("-->", "—>").replace("\n", " ").strip()
    if for_sharing:
        header_lines: List[str] = [
            f'<!-- xiyun-script-desk:v1 share="true" project="{safe_title}" -->',
            "<!-- 可分享的《熙云剧本台》剧本文件：在软件左上角项目列表点击「导入」即可还原完整结构、台词、引用与构图台，并可通过 Ctrl+H「角色」模式一键替换角色。 -->",
        ]
    else:
        header_lines = [
            f'<!-- xiyun-script-desk:v1 project="{safe_title}" -->',
            "<!-- 说明：直接编辑并保存本文件，熙云剧本台会自动热重载（可按 Ctrl+Z 单步撤销）。请勿手动修改 script.json。 -->",
        ]
    if project.characters:
        if for_sharing:
            roster_lines = ["<!-- 角色清单（导入后可在角色库上传头像，或用 Ctrl+H 替换为已有角色）："]
        else:
            roster_lines = ["<!-- 角色清单（正文引用写 @角色名；图片路径相对于本项目目录）："]
        for idx, ch in enumerate(project.characters, start=1):
            nm = (ch.name or ch.alias or ch.id).replace("-->", "—>").strip()
            alias_part = f"（简称：{ch.alias.strip()}）" if (ch.alias or "").strip() else ""
            if for_sharing:
                meta_part = f" | color={ch.color_key}" if ch.color_key else ""
            else:
                rel = (ch.source_image_rel_path or ch.image_rel_path or "").replace("\\", "/").strip()
                meta_part = f" | {rel}" if rel else ""
                if storage is not None and rel:
                    resolved = storage.resolve_asset_path(project.id, rel)
                    if resolved is not None and not resolved.is_file():
                        meta_part += " (缺失)"
            roster_lines.append(f"  - #{idx} {nm}{alias_part}{meta_part}")
        roster_lines.append("-->")
        header_lines.extend(roster_lines)

    body_lines: List[str] = []
    for idx, block in enumerate(project.blocks):
        if block.type == "scene":
            if body_lines and body_lines[-1] != "":
                body_lines.append("")
            loc = (block.scene_location or "").strip()
            tm = (block.scene_time or "").strip()
            if loc and tm:
                body_lines.append(f"[场景] {loc} | {tm}")
            elif loc:
                body_lines.append(f"[场景] {loc}")
            elif tm:
                body_lines.append(f"[场景]  | {tm}")
            else:
                body_lines.append("[场景]")
        elif block.type == "camera":
            tag = _zh_camera_label(block.camera_tag)
            dur_tok = _format_duration_token(block.duration_sec)
            hdr_tag = f"{tag} · {dur_tok}" if dur_tok else tag
            encoded = _encode_inline_refs(block.content, project)
            prefix = f"[镜头 · {hdr_tag}] " if encoded else f"[镜头 · {hdr_tag}]"
            _append_multiline(body_lines, prefix, encoded)
            if block.composition_spec:
                directive = serialize_composition_directive(block.composition_spec, project)
                body_lines.append(f"[构图台] {directive}")
                ai_summary = (
                    serialize_composition_for_ai(block.composition_spec, project, lang="zh")
                    .replace("-->", "—>")
                    .replace("\n", " ")
                    .strip()
                )
                if ai_summary:
                    body_lines.append(f"<!-- {ai_summary} -->")
        elif block.type == "composition":
            tag = _zh_composition_label(block.composition_tag)
            dur_tok = _format_duration_token(block.duration_sec)
            hdr_tag = f"{tag} · {dur_tok}" if dur_tok else tag
            encoded = _encode_inline_refs(block.content, project)
            prefix = f"[构图 · {hdr_tag}] " if encoded else f"[构图 · {hdr_tag}]"
            _append_multiline(body_lines, prefix, encoded)
            if block.composition_spec:
                directive = serialize_composition_directive(block.composition_spec, project)
                body_lines.append(f"[构图台] {directive}")
                ai_summary = (
                    serialize_composition_for_ai(block.composition_spec, project, lang="zh")
                    .replace("-->", "—>")
                    .replace("\n", " ")
                    .strip()
                )
                if ai_summary:
                    body_lines.append(f"<!-- {ai_summary} -->")
        elif block.type == "action":
            encoded = _encode_inline_refs(block.content, project)
            prefix = "[描写] " if encoded else "[描写]"
            _append_multiline(body_lines, prefix, encoded)
        elif block.type == "dialogue":
            char = project.get_character(block.character_id)
            speaker = (
                ((char.name or "").strip() or (char.alias or "").strip() or char.id)
                if char is not None
                else "未指定角色"
            )
            emo = (block.emotion or "").strip()
            emo_part = f"（{emo}）" if emo else ""
            encoded = _encode_inline_refs(block.content, project)
            prefix = f"[台词] {speaker}{emo_part}："
            _append_multiline(body_lines, prefix, encoded)
        else:
            encoded = _encode_inline_refs(block.content, project)
            prefix = "[正文] " if encoded else "[正文]"
            _append_multiline(body_lines, prefix, encoded)

    if body_lines:
        return "\n".join(header_lines) + "\n\n" + "\n".join(body_lines) + "\n"
    return "\n".join(header_lines) + "\n"


def _strip_optional_script_fence(text: str) -> str:
    cleaned = text
    fences = list(_FENCE_RE.finditer(cleaned))
    if len(fences) == 1:
        lang = (fences[0].group(1) or "").strip().lower()
        if lang in _SCRIPT_FENCE_LANGS and cleaned[: fences[0].start()].strip() == "" and cleaned[fences[0].end() :].strip() == "":
            return fences[0].group(2)
    return cleaned


def _parse_dialogue_payload(inner: str, project: ScriptProject) -> Optional[ScriptBlock]:
    m_struct = _DIALOGUE_STRUCTURED_RE.match(inner)
    if m_struct:
        speaker_raw = m_struct.group(1).strip()
        emo_raw = _EMO_PREFIX_RE.sub("", (m_struct.group(2) or "").strip()).strip()
        content_raw = m_struct.group(3)
        return ScriptBlock(
            id=f"blk_{uuid.uuid4().hex[:10]}",
            type="dialogue",
            character_id=_match_character_id(project, speaker_raw),
            emotion=emo_raw,
            content=_restore_inline_refs(content_raw, project, match_plain=False),
        )
    m_d = _MIRROR_DIALOGUE_EMPTY_RE.match(inner)
    if m_d:
        speaker_raw = m_d.group(1).strip()
        emo_raw = _EMO_PREFIX_RE.sub("", (m_d.group(2) or "").strip()).strip()
        content_raw = m_d.group(3)
        return ScriptBlock(
            id=f"blk_{uuid.uuid4().hex[:10]}",
            type="dialogue",
            character_id=_match_character_id(project, speaker_raw),
            emotion=emo_raw,
            content=_restore_inline_refs(content_raw, project, match_plain=False),
        )
    return None


def parse_mirror_md_to_blocks(md_text: str, project: ScriptProject) -> List[ScriptBlock]:
    """Losslessly parse `script.xiyun.md` back into ScriptBlock objects."""
    if not md_text:
        return []
    source = md_text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    source = _HTML_COMMENT_RE.sub("", source)
    source = _strip_optional_script_fence(source)

    parsed: List[ScriptBlock] = []
    lines = source.split("\n")
    line_i = 0
    while line_i < len(lines):
        raw_line = lines[line_i]
        line_i += 1

        # Preserve 2-space indented continuation lines (including intentional blank lines inside a block)
        if (
            raw_line.startswith("  ")
            and parsed
            and parsed[-1].type != "scene"
            and not raw_line.strip().startswith("[构图台]")
        ):
            cont_text = raw_line[2:]
            parsed[-1].content += "\n" + _restore_inline_refs(cont_text, project, match_plain=False)
            continue

        stripped = raw_line.strip()
        if not stripped or stripped in ("---", "***", "___"):
            continue

        line = _ORDERED_PREFIX_RE.sub("", stripped)
        line = _BULLET_PREFIX_RE.sub("", line)
        line = _strip_md_wrappers(line)
        if not line:
            continue

        # 0. Composition Desk directive `[构图台] {...}` (supports single-line & multi-line JSON)
        m_cdesk = _COMP_DESK_TAG_RE.match(line)
        if m_cdesk:
            payload = m_cdesk.group(1).strip().strip("`").strip()
            saved_line_i = line_i
            if payload.startswith("{") and payload.count("{") > payload.count("}"):
                buf = [payload]
                depth = payload.count("{") - payload.count("}")
                while line_i < len(lines) and depth > 0:
                    nxt = lines[line_i].strip()
                    if nxt.startswith("["):
                        break
                    line_i += 1
                    buf.append(nxt)
                    depth += nxt.count("{") - nxt.count("}")
                payload = "\n".join(buf)
            spec = parse_ai_composition_directive(payload, project)
            if spec is None:
                line_i = saved_line_i
            else:
                if parsed and parsed[-1].type in ("camera", "composition"):
                    parsed[-1].composition_spec = spec
                else:
                    parsed.append(
                        ScriptBlock(
                            id=f"blk_{uuid.uuid4().hex[:10]}",
                            type="composition",
                            composition_tag=spec["template"],
                            content="",
                            composition_spec=spec,
                        )
                    )
            continue

        # 1. Scene (supports empty `[场景]`, `[场景] loc`, `[场景]  | time`, `[场景] loc | time`)
        m_scene = _MIRROR_SCENE_RE.match(line) or _MIRROR_SCENE_HEADER_RE.match(line)
        if m_scene:
            rest = m_scene.group(1).strip()
            if not rest:
                loc, time_str = "", ""
            elif "|" in rest:
                parts = rest.split("|", 1)
                loc = _SCENE_LOC_LABEL_RE.sub("", parts[0].strip()).strip()
                time_str = _SCENE_TIME_LABEL_RE.sub("", parts[1].strip()).strip()
            elif "·" in rest:
                parts = rest.split("·", 1)
                loc = _SCENE_LOC_LABEL_RE.sub("", parts[0].strip()).strip()
                time_str = _SCENE_TIME_LABEL_RE.sub("", parts[1].strip()).strip()
            else:
                loc = _SCENE_LOC_LABEL_RE.sub("", rest).strip()
                time_str = ""
            parsed.append(
                ScriptBlock(
                    id=f"blk_{uuid.uuid4().hex[:10]}",
                    type="scene",
                    scene_location=loc,
                    scene_time=time_str,
                )
            )
            continue

        # 2. Composition (must run before generic _CAMERA_MD_RE)
        m_comp = _COMP_TAG_RE.match(line)
        if m_comp:
            raw_tag, dur_sec = _split_tag_duration(m_comp.group(1).strip())
            tag_key = _COMP_LABEL_TO_KEY.get(raw_tag.lower(), raw_tag or "rule_of_thirds")
            raw_body = _COMP_BODY_PREFIX_RE.sub("", m_comp.group(2))
            if raw_body.startswith(" "):
                raw_body = raw_body[1:]
            parsed.append(
                ScriptBlock(
                    id=f"blk_{uuid.uuid4().hex[:10]}",
                    type="composition",
                    composition_tag=tag_key,
                    content=_restore_inline_refs(raw_body, project, match_plain=False),
                    duration_sec=dur_sec,
                )
            )
            continue

        # 3. Camera
        m_cam = _CAMERA_TAG_RE.match(line) or _CAMERA_MD_RE.match(line)
        if m_cam:
            raw_tag, dur_sec = _split_tag_duration(m_cam.group(1).strip())
            tag_key = _CAMERA_LABEL_TO_KEY.get(raw_tag.lower(), raw_tag or "medium")
            raw_body = _CAMERA_BODY_PREFIX_RE.sub("", m_cam.group(2))
            if raw_body.startswith(" "):
                raw_body = raw_body[1:]
            parsed.append(
                ScriptBlock(
                    id=f"blk_{uuid.uuid4().hex[:10]}",
                    type="camera",
                    camera_tag=tag_key,
                    content=_restore_inline_refs(raw_body, project, match_plain=False),
                    duration_sec=dur_sec,
                )
            )
            continue

        # 4. Action / Direction
        m_act = _ACTION_TAG_RE.match(line)
        if m_act:
            parsed.append(
                ScriptBlock(
                    id=f"blk_{uuid.uuid4().hex[:10]}",
                    type="action",
                    content=_restore_inline_refs(m_act.group(1), project, match_plain=False),
                )
            )
            continue

        # 5. Body
        m_body = _BODY_TAG_RE.match(line)
        if m_body:
            parsed.append(
                ScriptBlock(
                    id=f"blk_{uuid.uuid4().hex[:10]}",
                    type="body",
                    content=_restore_inline_refs(m_body.group(1), project, match_plain=False),
                )
            )
            continue

        # 6. Explicit [台词] (including empty content after colon)
        m_dtag = _DIALOGUE_TAG_RE.match(line)
        if m_dtag:
            d_blk = _parse_dialogue_payload(m_dtag.group(1), project)
            if d_blk is not None:
                parsed.append(d_blk)
                continue
            parsed.append(
                ScriptBlock(
                    id=f"blk_{uuid.uuid4().hex[:10]}",
                    type="dialogue",
                    character_id=None,
                    emotion="",
                    content=_restore_inline_refs(m_dtag.group(1).strip(), project, match_plain=False),
                )
            )
            continue

        # 7. Forgiving plain dialogue written by external Agents (e.g. `雾宁（轻声）：你好`)
        m_dial = _MIRROR_DIALOGUE_EMPTY_RE.match(line)
        if m_dial:
            speaker_raw = m_dial.group(1).strip()
            emotion_raw = _EMO_PREFIX_RE.sub("", (m_dial.group(2) or "").strip()).strip()
            content_raw = m_dial.group(3)
            char_id = _match_character_id(project, speaker_raw)
            has_explicit_syntax = bool(emotion_raw) or stripped.startswith("**")
            if content_raw.strip() and (
                char_id is not None
                or (
                    has_explicit_syntax
                    and speaker_raw.lower() not in ("negative", "prompt", "positive", "note")
                )
            ):
                parsed.append(
                    ScriptBlock(
                        id=f"blk_{uuid.uuid4().hex[:10]}",
                        type="dialogue",
                        character_id=char_id,
                        emotion=emotion_raw,
                        content=_restore_inline_refs(content_raw, project, match_plain=False),
                    )
                )
                continue

        # 8. Fallback body paragraph
        parsed.append(
            ScriptBlock(
                id=f"blk_{uuid.uuid4().hex[:10]}",
                type="body",
                content=_restore_inline_refs(line, project, match_plain=False),
            )
        )

    return parsed


_TAG_DURATION_SUFFIX_RE = re.compile(r"\s*[·|]\s*(\d+(?:\.\d+)?)\s*s\s*$", re.IGNORECASE)


def _format_duration_token(sec: float) -> str:
    val = float(sec or 0.0)
    if val <= 0.0:
        return ""
    if abs(val - round(val)) < 1e-4:
        return f"{int(round(val))}s"
    return f"{val:.1f}s"


def _split_tag_duration(raw_tag: str) -> Tuple[str, float]:
    m = _TAG_DURATION_SUFFIX_RE.search(raw_tag)
    if not m:
        return (raw_tag, 0.0)
    clean = raw_tag[: m.start()].strip()
    try:
        dur = round(max(0.0, min(600.0, float(m.group(1)))), 1)
    except ValueError:
        dur = 0.0
    return (clean, dur)


def _block_semantic_key(block: ScriptBlock) -> Tuple[Any, ...]:
    spec_norm = normalize_spec(block.composition_spec) if block.composition_spec else None
    return (
        block.type,
        block.content,
        block.character_id,
        block.emotion,
        block.camera_tag,
        block.composition_tag,
        spec_norm,
        block.scene_location,
        block.scene_time,
        round(float(block.duration_sec or 0.0), 1),
    )


def blocks_semantically_equal(
    old_blocks: List[ScriptBlock],
    new_blocks: List[ScriptBlock],
) -> bool:
    """Return True if two block lists represent identical script content and specs."""
    if len(old_blocks) != len(new_blocks):
        return False
    for ob, nb in zip(old_blocks, new_blocks):
        if _block_semantic_key(ob) != _block_semantic_key(nb):
            return False
    return True


def align_block_ids(
    old_blocks: List[ScriptBlock],
    new_blocks: List[ScriptBlock],
) -> None:
    """Reuse existing block IDs for matching blocks so selection & open Composition Desk stay stable."""
    used_old: set[int] = set()
    assigned_new: set[int] = set()

    # Pass 1: exact semantic match
    old_by_sig: Dict[str, List[int]] = {}
    for oi, ob in enumerate(old_blocks):
        sig = repr(_block_semantic_key(ob))
        old_by_sig.setdefault(sig, []).append(oi)
    for ni, nb in enumerate(new_blocks):
        sig = repr(_block_semantic_key(nb))
        bucket = old_by_sig.get(sig)
        if bucket:
            oi = bucket.pop(0)
            nb.id = old_blocks[oi].id
            used_old.add(oi)
            assigned_new.add(ni)

    # Pass 2: positional same-type fallback for modified blocks
    for ni, nb in enumerate(new_blocks):
        if ni in assigned_new:
            continue
        if ni < len(old_blocks) and ni not in used_old and old_blocks[ni].type == nb.type:
            nb.id = old_blocks[ni].id
            used_old.add(ni)
            assigned_new.add(ni)

    # Pass 3: ordered same-type remaining fallback
    for ni, nb in enumerate(new_blocks):
        if ni in assigned_new:
            continue
        for oi, ob in enumerate(old_blocks):
            if oi not in used_old and ob.type == nb.type:
                nb.id = ob.id
                used_old.add(oi)
                assigned_new.add(ni)
                break


def atomic_write_text_with_hash(target_path: Path, content: str) -> str:
    """Atomically write UTF-8 (LF) text via temp file + os.replace and return SHA-256 hex."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    encoded = normalized.encode("utf-8")
    digest = hashlib.sha256(encoded).hexdigest()
    tmp_path = target_path.with_name(f"{target_path.name}.{uuid.uuid4().hex[:6]}.tmp")
    with open(tmp_path, "wb") as handle:
        handle.write(encoded)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, target_path)
    return digest


def compute_file_sha256(path: Path) -> Optional[str]:
    """Return SHA-256 hex digest of a file, or None if unavailable."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


_SHARE_TITLE_RE = re.compile(r'project="([^"]*)"')
_SHARE_ROSTER_LINE_RE = re.compile(
    r"^\s*-\s*#\d+\s+([^（(|]+?)(?:[（(](?:简称[:：]|alias[:：])\s*([^）)]+?)[）)])?(?:\s*\|\s*(.*))?\s*$"
)
_SHARE_COLOR_RE = re.compile(r"color=([a-z_]+)")
_DEFAULT_SHARE_COLORS = (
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


def parse_xiyun_share_md(text: str, fallback_title: str = "Untitled") -> ScriptProject:
    """Parse a shareable `.xiyun.md` file into a standalone ScriptProject with cast placeholders."""
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    title = (fallback_title or "Untitled").strip() or "Untitled"
    characters: List[CharacterAsset] = []
    seen_names: set[str] = set()

    for comment_match in _HTML_COMMENT_RE.finditer(normalized):
        comment_body = comment_match.group(0)
        m_title = _SHARE_TITLE_RE.search(comment_body)
        if m_title and m_title.group(1).strip():
            title = m_title.group(1).strip()
        for raw_line in comment_body.splitlines():
            m_row = _SHARE_ROSTER_LINE_RE.match(raw_line)
            if not m_row:
                continue
            name = m_row.group(1).strip()
            if not name or name.lower() in seen_names:
                continue
            alias = (m_row.group(2) or "").strip()
            meta = (m_row.group(3) or "").strip()
            m_color = _SHARE_COLOR_RE.search(meta)
            color_key = (
                m_color.group(1)
                if m_color and m_color.group(1) in _DEFAULT_SHARE_COLORS
                else _DEFAULT_SHARE_COLORS[len(characters) % len(_DEFAULT_SHARE_COLORS)]
            )
            seen_names.add(name.lower())
            if alias:
                seen_names.add(alias.lower())
            characters.append(
                CharacterAsset(
                    id=f"char_{uuid.uuid4().hex[:8]}",
                    name=name,
                    alias=alias,
                    color_key=color_key,
                    image_rel_path="",
                    source_image_rel_path="",
                )
            )

    # Also auto-discover explicit [台词] speakers not listed in the roster comment
    stripped_body = _HTML_COMMENT_RE.sub("", normalized)
    unassigned_names = {"未指定角色", "unassigned", "未指定", ""}
    for raw_line in stripped_body.splitlines():
        line = raw_line.strip()
        m_dtag = _DIALOGUE_TAG_RE.match(line)
        if not m_dtag:
            continue
        payload = m_dtag.group(1).strip()
        m_sp = _MIRROR_DIALOGUE_EMPTY_RE.match(payload)
        if not m_sp:
            continue
        sp = m_sp.group(1).strip()
        if sp.lower() in unassigned_names or sp.lower() in seen_names:
            continue
        seen_names.add(sp.lower())
        characters.append(
            CharacterAsset(
                id=f"char_{uuid.uuid4().hex[:8]}",
                name=sp,
                alias="",
                color_key=_DEFAULT_SHARE_COLORS[len(characters) % len(_DEFAULT_SHARE_COLORS)],
                image_rel_path="",
                source_image_rel_path="",
            )
        )

    project = ScriptProject(
        id="",
        title=title,
        characters=characters,
        blocks=[],
    )
    project.blocks = parse_mirror_md_to_blocks(normalized, project)
    return project


def detect_offline_mirror_changes(
    project: ScriptProject,
    storage: "StorageManager",
) -> Optional[Tuple[List[ScriptBlock], str, float]]:
    """Detect newer, semantically different edits in `script.xiyun.md` vs `script.json`."""
    script_path = storage.script_path(project.id)
    mirror_path = storage.mirror_script_path(project.id)
    if not script_path.is_file() or not mirror_path.is_file():
        return None
    try:
        script_mtime = script_path.stat().st_mtime
        mirror_mtime = mirror_path.stat().st_mtime
    except OSError:
        return None
    if mirror_mtime <= script_mtime + 1.0:
        return None
    try:
        raw_bytes = mirror_path.read_bytes()
    except OSError:
        return None
    text = raw_bytes.decode("utf-8", errors="replace")
    if not text.strip():
        return None
    new_blocks = parse_mirror_md_to_blocks(text, project)
    if not new_blocks:
        return None
    if blocks_semantically_equal(project.blocks, new_blocks):
        return None
    digest = hashlib.sha256(raw_bytes).hexdigest()
    return (new_blocks, digest, float(mirror_mtime))


def _build_agent_guide_markdown(director_prompt: str = "") -> str:
    zh_t = TRANSLATIONS.get("zh", {})
    cam_tags = " / ".join(zh_t.get(f"camera.{k}", k) for k in CAMERA_TAG_KEYS)
    comp_tags = " / ".join(zh_t.get(f"composition.{k}", k) for k in COMPOSITION_TAG_KEYS)
    style_text = (director_prompt or "").strip()
    style_section = (
        f"\n## 6. 当前导演与分镜风格指引\n\n{style_text}\n"
        if style_text
        else ""
    )
    return f"""# 熙云剧本台（XiyunScriptDesk）— 本地 Agent 协作指南

> 本文件由熙云剧本台自动维护，供 Claude Code / Cursor / Codex / Antigravity 等订阅制本地 Agent 直接读取与操作剧本，**无需安装任何 MCP 服务**。

## 1. 目录结构

```
ScriptData/
├── AGENTS.md                        # 本协作说明
├── skills/                          # 本地可插拔提示词/审稿 Skill（.md）
└── projects/
    └── <项目名>/
        ├── script.xiyun.md          # ★ Agent 主读写镜像（UTF-8，保存即热重载）
        ├── script.json              # 软件规范存储（请勿手动直接编辑）
        ├── assets/                  # 角色参考图（原图与裁剪头像）
        └── ai_sessions.json         # 软件内置聊天记录
```

## 2. 实时热重载工作流

1. 阅读目标项目的 `script.xiyun.md` 顶部注释即可了解**项目标题、全部角色名/简称及相对 `assets/` 图片路径**。
2. 如需查看角色外貌，直接读取 `assets/` 下对应图片文件即可（推荐优先使用 `*_src_*` 或原图）。
3. **直接修改并保存 `script.xiyun.md`**（支持原子替换）。熙云剧本台会监听文件变化，约 **0.5 秒内自动热重载**到画布与构图台，并自动压入一条 `Ctrl+Z` 撤销快照，误改可一键撤回。
4. **切勿直接修改 `script.json`**，以免破坏角色 ID、裁剪元数据或触发冲突。
5. 当用户在对话中提及任意 **Skill 名称**时，请直接前往 `ScriptData/skills/` 目录读取对应的 `.md` 文件并按其规范执行，无需用户重复粘贴 Skill 内容。

## 3. 原生 6 类剧本块语法（每块独占一行）

| 类型 | 语法格式 | 示例 |
| --- | --- | --- |
| 场景 | `[场景] 地点 | 时间` | `[场景] 旧居民楼楼梯间 | 深夜` |
| 镜头 | `[镜头 · 标签] 画面说明` | `[镜头 · 特写] 鞋底砸上水磨石地` |
| 构图 | `[构图 · 标签] 构图说明` | `[构图 · 前景框式] 透过窗框望向 @雾宁` |
| 描写 | `[描写] 动作、环境或氛围` | `[描写] 声控灯“啪”地亮起，@雾宁 站在扶手外沿。` |
| 台词 | `[台词] 角色名（神态）：台词内容` | `[台词] 雾宁（压低声音）：楼上没人应。` |
| 正文 | `[正文] 叙述段落` | `[正文] 她撑着膝盖起身，拍掉袖口的灰。` |

- **行内角色引用**：使用 `@角色名`（或 `@简称`），软件会自动渲染为带头像的角色胶囊。
- **多行内容**：某块若含换行，从第二行起在行首保留 **2 个半角空格** `  ` 作为续行（空续行写两个空格即可）。
- **镜头标签预设**：{cam_tags}
- **构图标签预设**：{comp_tags}

### 块类型分工与节奏建议

充分发挥 6 类块的各自优势交替排布，既保留创作发散空间，又能让剧本像电影分镜脚本一样有主次、有呼吸感：

- **`[镜头 · 景别/运镜]`**：擅长交代机位切换、景别变化与推拉摇跟/转场等镜头运动。
- **`[构图 · 构图方式]` + `[构图台]`**：适合作为**关键画面的视觉锚点**，用来定前景/主体/背景的空间层次与人物站位；按需用在重点调度镜头下，画面主次会更分明。
- **`[描写]`**：擅长承载人物微动作、眼神细节、环境光影与**声音/音效**（如门锁轻响、雨声、脚步声），让剧本更有质感与呼吸感。
- **`[台词]`**：承载角色对白与神态语气（默片或纯视觉戏自然省略即可）。
- **`[正文]`**：适合简短的叙事过渡、情绪留白与节奏收束。

混合节奏参考（无台词戏同样自然）：

```markdown
[场景] 旧旅馆三楼走廊 | 雨夜
[构图 · 前景框式] 透过虚化的湿润门框望向走廊尽头，@雾宁 半身停在 304 房门前
[构图台] {{"v":2,"template":"foreground_frame","aspect":"16:9","camera":{{"x":0,"y":1.46,"z":3.55,"target_x":0,"target_y":1.26,"target_z":-0.5,"focal_mm":35,"roll_deg":0}},"actors":[{{"character":"雾宁","x":0,"z":-0.65,"yaw":180,"color":"#2E8B7A"}}],"props":[{{"kind":"doorway","label":"木门框","x":0,"y":0,"z":1.55,"yaw":0,"w":1.55,"h":2.25,"d":0.22,"color":"#6E523F"}}],"env":"昏暗走廊"}}
[描写] 雨声顺着窗缝渗进来，黄铜门把传来一声极轻的“咔哒”响动，她指尖一顿。
[镜头 · 推镜] 镜头越过 @雾宁 肩头缓缓推向半开的门缝。
[正文] 暖黄灯光静静落在潮湿地毯上，像在等待谁先迈出下一步。
```

## 4. `[构图台]` 3D 可视化构图 JSON 规范（v2，兼容旧版 v1）

在任意 `[镜头 · ...]` 或 `[构图 · ...]` 行正下方紧跟一行 `[构图台] {{...}}`（单行 JSON），软件会自动渲染为 3D 灰模分镜并同步构图台（**旧版 v1 `A/B/C` 格式仍兼容读取并自动升级为 v2**）：

- `v`: `2`
- `template`（10 种预设）：`rule_of_thirds` | `center` | `symmetry` | `foreground_frame` | `over_shoulder` | `negative_space` | `low_angle` | `high_angle` | `pov` | `diagonal`
- `aspect`（5 种画幅）：`16:9` | `9:16` | `2.39:1` | `4:3` | `1:1`
- `motion`（可选运镜轨迹）：`static` | `dolly_in` | `dolly_out` | `truck_left` | `truck_right` | `tilt_up` | `tilt_down` | `orbit`
- `light`（可选主光方向）：`front` | `side_left` | `side_right` | `backlight` | `top` | `soft`
- `camera`（底层存储 Y-up 米制坐标，UI 面板显示为 Blender Z-Up：`X` 左右 / `Y` 前后 / `Z` 高度）：`{{"x":0,"y":1.46,"z":3.55,"target_x":0,"target_y":1.26,"target_z":0,"focal_mm":35,"roll_deg":0}}`（`focal_mm`: `18`–`135`；`y`: `0.20`–`4.50`；`roll_deg`: `-30`–`30`）
- `actors`（1–4 名人物；`y` 为可选离地高度，默认 `0` 时省略；**`scale` 为可选身高缩放，范围 `0.50`–`1.35`，默认 `1.0` 时省略——Q 版/儿童/高大体型差请用 `scale`，切勿用 `actor.y` 垫高！**）：`[{{"character":"角色名","x":0,"y":0,"z":0,"yaw":0,"head_yaw":0,"pose":"standing|walking|sitting|crouching|leaning|lying","sub_pose":"可选（20种细分动作）","expr":"可选（8种神态）","scale":1.0,"action":"可选","color":"#2E8B7A"}}]`
- `props`（0–4 个参考景物；**`y` 是底面离地高度，不是中心高度**，窗户默认 `0.75`）：`[{{"kind":"doorway|window|pillar|wall|table|chair|block","label":"备注","x":0,"y":0,"z":1.5,"yaw":0,"w":1.5,"h":2.2,"d":0.22,"color":"#6E523F"}}]`
- `env`：可选环境氛围简述（如 `"昏暗走廊"`）

### AI 盲写 3D 机位必查物理与光学基准

1. **3D 灰模实测尺度表（`scale=1.0`，实际高度按 `scale` 等比缩放）**：
   - `standing`：头顶 `1.70m` / 眼高 `1.58m` / 肩高 `1.38m` / 肩宽 `~0.48m`
   - `walking`：头顶 `1.70m` / 眼高 `1.58m`
   - `leaning`：头顶 `1.66m` / 眼高 `1.55m`
   - `sitting`：头顶 `1.25m` / 眼高 `1.13m`
   - `crouching`：头顶 `1.15m` / 眼高 `1.02m`
   - `lying`：顶高 `0.27m–0.48m` / 眼高 `0.24m`
2. **相机真实光学公式与景别物距速查表（非 36×24！按画幅裁切）**：
   - 横屏固定水平传感器宽 `sw = 36mm`，竖向高度 `sh = 36 × 高 / 宽`：
     - **`16:9`：`sw = 36.0mm, sh = 20.25mm`** → 可见高度 `H = D × 20.25 / focal_mm`，可见宽度 `W = D × 36 / focal_mm`
     - `2.39:1`：`sw = 36.0mm, sh = 15.06mm`；`4:3`：`sw = 36.0mm, sh = 27.0mm`；竖屏 `9:16`：`sw = 20.25mm, sh = 36.0mm`
   - `16:9` 站姿（`scale=1.0`）安全参考组合（头顶留呼吸空间不削头）：
     - 特写：`focal_mm=85`, `D≈2.2m`, `target_y≈1.48`（`H≈0.52m`）
     - 胸像近景：`focal_mm=50`, `D≈2.2m`, `target_y≈1.36`（`H≈0.89m`）
     - 半身中景：`focal_mm=50`, `D≈3.1m`（或 `35mm`, `D≈2.2m`）, `target_y≈1.24`（`H≈1.26m`）
     - 双人对称中景（`x=±0.55m`）：`focal_mm=35`, `D≈3.3m`, `target_y≈1.15`（`W≈3.39m, H≈1.91m`）
3. **朝向矢量与反打左右镜像公式**：
   - 人物正朝向矢量 `forward = (sin(yaw), 0, cos(yaw))`：`yaw=0° → +Z`（朝默认相机）、`+90° → +X`、`-90° → -X`、`±180° → -Z`（背对默认相机）。
   - 镜头朝 `-Z` 拍时（默认正向）世界 `+X` 在画面右侧；**反打镜头朝 `+Z` 拍时世界 `+X` 变成画面左侧**，正反打切换时请注意左右镜像。
4. **只读景别/空间摘要与穿帮告警自检闭环**：
   - 每条 `[构图台] {{...}}` 正下方会自动生成一行 `<!-- 3D构图[...] -->` 注释，给出物理**景别**、画面落位、机高、仰俯角与相对镜头朝向，以及自动 NDC 检测的 **`⚠️ 告警`**（`头顶裁切(y=...)` / `肩部出框` / `过近(仅露局部头部)` / `画外` / `前景角色画外`）。
   - **强烈建议自检流程**：写完保存 `script.xiyun.md` 后等待约 **0.5 秒**再读回，若发现任何 `⚠️ 告警` 请立即调整 `camera` / `focal_mm` / `target_y` / 站位并再次保存，直到消除非刻意裁切；注释本身会在下次保存时自动刷新，无需手改。

完整示例（`[构图台]` 必须紧跟在对应 `[镜头]` / `[构图]` 行下方）：

```markdown
[构图 · 前景框式] 透过窗框望向黄昏街道上的 @雾宁，半身侧朝左
[构图台] {{"v":2,"template":"foreground_frame","aspect":"16:9","camera":{{"x":0,"y":1.46,"z":3.55,"target_x":0,"target_y":1.26,"target_z":-0.5,"focal_mm":35,"roll_deg":0}},"actors":[{{"character":"雾宁","x":0,"z":-0.65,"yaw":-88,"color":"#2E8B7A"}}],"props":[{{"kind":"window","label":"窗框","x":0,"y":0.72,"z":1.55,"yaw":0,"w":1.75,"h":1.45,"d":0.2,"color":"#4F6478"}}],"env":"黄昏街道"}}
```

`over_shoulder`（过肩镜头）经验证黄金参考示例（前景 B2 位于左下虚化带肩入框，主体 B1 清晰落右三分）：

```markdown
[构图 · 过肩镜头] 越过前景肩背望向面前的 @雾宁，50mm 胸像近景对话机位
[构图台] {{"v":2,"template":"over_shoulder","aspect":"16:9","camera":{{"x":-1.02,"y":1.48,"z":3.05,"target_x":0.24,"target_y":1.32,"target_z":-0.55,"focal_mm":50,"roll_deg":0}},"actors":[{{"character":"雾宁","x":0.38,"z":-0.55,"yaw":-26,"color":"#2E8B7A"}},{{"character":"对手","x":-0.72,"z":1.45,"yaw":146,"color":"#B07D62"}}]}}
```

## 5. 编写生图 / 生视频提示词的硬性规则

1. **严禁把自定义角色名或简称写进生成提示词正文**（模型不识别角色名且会分散注意力）；一律改用客观外貌/性别/身份代词 + `<Picture N>` / `<图片N>`（例如 `the young woman from <Picture 1>`）。
2. **严禁把 `[构图台]` 示意图或 `可视化构图[...]` 文字当成 `<Picture N>` 或 `weak_reference` 输入参考图**；仅用户指定的参考图可按 `#1 = <Picture 1>`、`#2 = <Picture 2>` 顺序引用。
3. 在分镜说明中，「看着我 / 面向我 / 朝我微笑」默认表示第一人称 POV（镜头主观视角）。
4. **提示词 `.txt` 文件纯净化与严格分区（硬性要求）**：
   - 将生成的生图/生视频提示词写入 `.txt` 文件时，**`.txt` 文件内只能包含可直接 `Ctrl+A` → `Ctrl+C` 粘贴到 ComfyUI / 视频生成器的纯提示词正文**。
   - **严禁**在 `.txt` 文件中混入项目标题、`<Picture N>` 上传提醒、警告说明、`导演注释` / `戏核` / `设计`、`==== ... ====` 装饰分隔线、或「可直接整段复制」等任何横幅与注释。
   - **所有**导演注释、镜头设计说明、参考图上传顺序提醒、改动说明，**一律只输出在 Agent 对话框回复中**，绝不写进 `.txt` 文件。
   - 若同一场景需要输出多条独立提示词，除非用户明确要求合并，否则请按镜头拆分为多个纯净 `.txt` 文件（如 `S02_Shot01.txt`、`S02_Shot02.txt`），每个文件都只保留提示词本身。
{style_section}"""


def write_agent_guide_files(storage_root: Path, director_prompt: str = "") -> Path:
    """Create or update `<storage_root>/AGENTS.md` only when missing or content changed."""
    root = Path(storage_root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    guide_path = root / AGENT_GUIDE_FILENAME
    content = _build_agent_guide_markdown(director_prompt=director_prompt)
    target_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    existing_hash = compute_file_sha256(guide_path)
    if existing_hash != target_hash:
        atomic_write_text_with_hash(guide_path, content)
    return guide_path


def _resolve_ordered_ref_entries(
    project: ScriptProject,
    storage: Optional["StorageManager"],
    selected_image_refs: Optional[List[str]],
    scope_slice_char_ids: List[str],
    lang: str = "zh",
) -> List[Tuple[int, str, str, Optional[Path], str]]:
    """Return ordered list of `(index, kind, label, abs_path_or_none, summary)`."""
    entries: List[Tuple[int, str, str, Optional[Path], str]] = []
    cmap = {c.id: c for c in project.characters}
    bmap = {b.id: (i + 1, b) for i, b in enumerate(project.blocks)}

    def _char_path(ch) -> Optional[Path]:
        if storage is None:
            return None
        for rel in (ch.source_image_rel_path, ch.image_rel_path):
            if rel:
                p = storage.resolve_asset_path(project.id, rel)
                if p is not None and p.is_file():
                    return p
        return None

    idx = 0
    if selected_image_refs:
        for ref in selected_image_refs:
            if ref.startswith("char:"):
                ch = cmap.get(ref[5:])
                if ch is None:
                    continue
                idx += 1
                lbl = (ch.name or ch.alias or ch.id).strip()
                entries.append((idx, "character", lbl, _char_path(ch), ch.alias.strip()))
            elif ref.startswith("comp:"):
                hit = bmap.get(ref[5:])
                if hit is None:
                    continue
                rn, blk = hit
                if not blk.composition_spec:
                    continue
                idx += 1
                kl = (
                    ("Composition" if blk.type == "composition" else "Camera")
                    if lang == "en"
                    else (
                        ("構図" if blk.type == "composition" else "カメラ")
                        if lang == "ja"
                        else ("构图" if blk.type == "composition" else "镜头")
                    )
                )
                summ = format_composition_summary(blk.composition_spec, project, lang)
                entries.append((idx, "composition", f"#{rn} {kl}", None, summ))
        return entries

    # Fallback: list character source sheets in scope (or whole cast if none)
    seen: List[str] = []
    for cid in scope_slice_char_ids:
        if cid in cmap and cid not in seen:
            seen.append(cid)
    if not seen:
        seen = [c.id for c in project.characters]
    for cid in seen:
        ch = cmap[cid]
        path = _char_path(ch)
        if path is None:
            continue
        idx += 1
        lbl = (ch.name or ch.alias or ch.id).strip()
        entries.append((idx, "character", lbl, path, ch.alias.strip()))
    return entries


def build_local_agent_handoff_prompt(
    project: ScriptProject,
    storage: "StorageManager",
    active_block_id: Optional[str] = None,
    scope: str = "scene",
    pinned_scene_id: Optional[str] = None,
    selected_skills: Optional[List["AISkill"]] = None,
    selected_image_refs: Optional[List[str]] = None,
    user_draft: str = "",
    quoted_text: str = "",
    script_edit: bool = False,
    lang: str = "zh",
    all_skills: Optional[List["AISkill"]] = None,
) -> str:
    """Build a crisp copy-paste instruction pointing local subscription Agents at disk files."""
    from core.ai_context import _collect_scope_characters, _select_scope_blocks

    guide_path = storage.storage_root / AGENT_GUIDE_FILENAME
    mirror_path = storage.mirror_script_path(project.id)
    skills_dir = storage.storage_root / "skills"
    eff_scope, badge_text, detail_text, _scene_lbl, slice_blocks, _hl = _select_scope_blocks(
        project, active_block_id, scope, pinned_scene_id, lang
    )
    scope_char_ids = [c.id for c in _collect_scope_characters(project, slice_blocks)] if slice_blocks else []
    ref_entries = _resolve_ordered_ref_entries(project, storage, selected_image_refs, scope_char_ids, lang)

    focus_desc = f"{badge_text} · {detail_text}" if detail_text else badge_text
    lines: List[str] = []
    if lang == "en":
        lines.append("Please work directly on my XiyunScriptDesk project files (no MCP required):")
        lines.append(f"- Protocol & syntax guide (read first): `{guide_path}`")
        lines.append(f"- Active mirror script (edit & save to trigger live hot-reload): `{mirror_path}`")
        lines.append(f"- Local Skills directory (read matching `.md` whenever I name a Skill): `{skills_dir}`")
        lines.append(f"- Project: `{project.title}` | Current focus: {focus_desc}")
    elif lang == "ja":
        lines.append("以下の熙云剧本台プロジェクトファイルを直接読み書きしてください（MCP不要）：")
        lines.append(f"- 仕様・構図台ガイド（先に読む）: `{guide_path}`")
        lines.append(f"- 対象台本ミラー（保存すると自動ホットリロード）: `{mirror_path}`")
        lines.append(f"- ローカル Skill ディレクトリ（Skill名を指定したら該当 `.md` を読む）: `{skills_dir}`")
        lines.append(f"- プロジェクト: `{project.title}` | 現在の焦点: {focus_desc}")
    else:
        lines.append("请直接通过本地文件协作处理我的《熙云剧本台》剧本（无需 MCP）：")
        lines.append(f"- 协作与语法规范（请先阅读）：`{guide_path}`")
        lines.append(f"- 当前剧本镜像（直接修改并保存即可实时热重载）：`{mirror_path}`")
        lines.append(f"- 本地 Skill 目录（后续提到任意 Skill 名称时直接读取对应 `.md`）：`{skills_dir}`")
        lines.append(f"- 当前项目：`{project.title}` | 当前焦点范围：{focus_desc}")

    if ref_entries:
        lines.append("")
        if lang == "en":
            lines.append("Reference images (strictly follow #N = <Picture N> order; do NOT write custom character names into generation prompts):")
        elif lang == "ja":
            lines.append("参照画像（#N = <Picture N> の順を厳守。生成プロンプト内にキャラ名を入れないこと）：")
        else:
            lines.append("参考图清单（严格按 #N = <Picture N> 编号顺序；生图/视频提示词中严禁写入自定义角色名）：")
        for idx, kind, lbl, abs_p, summ in ref_entries:
            if kind == "character":
                p_str = f"`{abs_p}`" if abs_p is not None else "(未找到原图)"
                lines.append(f"  - #{idx} `<Picture {idx}>` {lbl}：{p_str}")
            else:
                lines.append(f"  - #{idx} `<Picture {idx}>` 【仅构图排布示意，勿写入视频参考图】{lbl} · {summ}")

    skills = list(selected_skills or [])
    selected_ids = {sk.id for sk in skills}
    selected_files = {sk.file_path.name for sk in skills if sk.file_path is not None}
    if skills:
        lines.append("")
        lines.append("当前已选 Skill：" if lang == "zh" else ("選択中の Skill：" if lang == "ja" else "Selected Skills:"))
        for sk in skills:
            if sk.file_path is not None and sk.file_path.is_file():
                lines.append(f"  - {sk.name}：`{sk.file_path}`")
            elif sk.prompt.strip():
                lines.append(f"  - {sk.name}：{sk.description or '(见下方内嵌要求)'}")

    available_labels: List[str] = []
    if all_skills is not None:
        for sk in all_skills:
            if sk.id in selected_ids:
                continue
            fname = sk.file_path.name if sk.file_path is not None else ""
            available_labels.append(f"{sk.name} ({fname})" if fname else sk.name)
    elif skills_dir.is_dir():
        for md_file in sorted(skills_dir.glob("*.md"), key=lambda p: p.name.lower()):
            if md_file.name in selected_files:
                continue
            available_labels.append(md_file.name)

    if available_labels:
        total_avail = len(available_labels)
        shown = available_labels[:20]
        sep = "、" if lang in ("zh", "ja") else ", "
        joined = sep.join(shown)
        if total_avail > 20:
            if lang == "en":
                joined += f" (and {total_avail - 20} more in skills/)"
            elif lang == "ja":
                joined += f" ほか全 {total_avail} 件"
            else:
                joined += f" 等共 {total_avail} 个"
        if not skills:
            lines.append("")
        if lang == "en":
            lines.append(f"Available Skills in `skills/`: {joined}")
        elif lang == "ja":
            lines.append(f"`skills/` 内の利用可能 Skill：{joined}")
        else:
            lines.append(f"可用 Skill 列表（位于 `skills/`）：{joined}")

    if script_edit:
        lines.append("")
        if lang == "en":
            lines.append("Edit mode: Please update the target section directly in `script.xiyun.md` using native markers and matching `[构图台] {...}` single-line JSON for shots.")
        elif lang == "ja":
            lines.append("編集モード：`script.xiyun.md` 内の対象箇所をネイティブ書式と対応する `[构图台] {...}` JSON で直接更新して保存してください。")
        else:
            lines.append("修改要求：请按规范直接改写并保存 `script.xiyun.md` 中的目标内容，若新增/调整了镜头或构图行，请同步更新其正下方的 `[构图台] {...}` 单行 JSON。")

    lines.append("")
    if lang == "en":
        lines.append("Output rule for prompt `.txt` files: Put ONLY pure copy-ready prompt text inside `.txt` files (no headers, director notes, `<Picture N>` reminders, or `====` dividers). Show all director notes and explanations ONLY in your chat reply.")
    elif lang == "ja":
        lines.append("プロンプト `.txt` 出力ルール：`.txt` ファイル内にはそのままコピペできる純粋なプロンプト本文のみを書いてください（見出し・演出ノート・参照画像注意・`====` 区切り線は禁止）。補足や解説はチャット返信にのみ出力してください。")
    else:
        lines.append("提示词 `.txt` 输出规范：若需要把提示词保存为 `.txt` 文件，文件内只能放可直接 `Ctrl+A` 复制的纯提示词正文（严禁写入项目标题、参考图提醒、导演注释/戏核/设计或 `====` 分隔线）；所有导演注释、参考图说明与补充信息一律只显示在对话框回复里。")

    if quoted_text.strip():
        lines.append("")
        lines.append("引用片段：" if lang == "zh" else ("引用：" if lang == "ja" else "Quoted excerpt:"))
        for ql in quoted_text.strip().splitlines():
            lines.append(f"> {ql}")

    if user_draft.strip():
        lines.append("")
        lines.append("任务说明：" if lang == "zh" else ("依頼内容：" if lang == "ja" else "Task:"))
        lines.append(user_draft.strip())
    elif eff_scope != "none":
        lines.append("")
        if lang == "en":
            lines.append("Task: (Add your instruction here, e.g. polish pacing, sync composition desk, or write ComfyUI prompts.)")
        elif lang == "ja":
            lines.append("依頼内容：（ここに指示を記入：例＝テンポ調整・構図台同期・ComfyUI プロンプト作成）")
        else:
            lines.append("任务说明：（请在这里补充你的需求，例如：润色当前场景节奏并同步构图台，或按分镜生成提示词）")

    return "\n".join(lines).rstrip() + "\n"


def _build_web_system_rules(
    script_edit: bool,
    extra_prompt: str = "",
    director_prompt: str = "",
) -> str:
    rules = (
        "你是《熙云剧本台》的创作与分镜 AI 助手。请严格遵循以下理解与表达原则：\n"
        "1. 剧本行格式：`[场景 Sxx]` 为场景头；`[台词] 说话人：某角色 | 台词：...` 中冒号后的角色就是该句台词的明确说话人；`[镜头 · 景别] 画面说明：...` 为镜头与机位；`[构图 · 构图方式] 画面构图：...` 为构图与视角排布；`[描写]` 为动作/环境；`[正文]` 为叙述。\n"
        "2. 在短剧、动画或视频分镜中，「看着我 / 面向我 / 朝我微笑」默认表示第一人称 POV（观众/镜头主观视角）。\n"
        "3. **表达简洁、高密度、易扫读**：除非用户明确要求长篇详述，否则直接给出有用结论、示范或提示词。\n"
        "4. **生图/生视频提示词严禁写入自定义角色名，且严禁把构图示意图当成视频参考图**：自定义角色名仅用于理解剧本；编写任何生成提示词时一律改用客观外貌/代词 + `<Picture N>` / `<图片N>` 指代，并严格遵守下方用户指定的 `#1 = <Picture 1>` 编号顺序。\n"
        "5. **提示词严格分区（硬性要求）**：` ```prompt ` 代码块内只能放可直接整段复制的纯提示词正文（严禁混入项目标题、参考图提醒、导演注释/戏核/设计或 `====` 分隔线）；所有导演注释、镜头设计与 `<Picture N>` 上传说明一律放在代码块外的对话正文中。"
    )
    if script_edit:
        rules += (
            "\n6. **已开启【编辑剧本】模式 — 请输出可直接回写熙云剧本台的结构化剧本**：\n"
            "   把可直接同步回软件的剧本正文放进独立的 ` ```script ` 代码块内，每行一条原生标记（不要加数字序号、列表符或 `地点：/画面说明：/画面构图：` 等冗余前缀）：\n"
            "   - `[场景] 地点 | 时间`\n"
            "   - `[镜头 · 景别] 镜头与画面说明`\n"
            "   - `[构图 · 构图方式] 构图说明`\n"
            "   - `[描写] 动作、环境或氛围描写`\n"
            "   - `[台词] 角色名（神态）：台词内容`\n"
            "   - `[正文] 叙述段落`\n"
            "   正文中提及角色时写 `@角色名`；简短改动说明放在 ` ```script ` 代码块之外。\n"
            "   **编排节奏建议**：充分发挥 6 类块的各自优势交替排布（即便是纯视觉/无台词戏，也可省略 `[台词]` 后自然穿插 `[镜头]` 交代运镜、`[构图]` 锚定关键空间、`[描写]` 刻画微动作/光影与声效、`[正文]` 做情绪留白），`[构图台]` 优先配在关键调度画面下，使节奏有主次和呼吸感。\n"
            "7. **`[构图台]` 同步规则（v2 3D，兼容旧版 v1）**：每当新增或改写 `[镜头 · ...]` / `[构图 · ...]` 行且涉及空间站位、机位焦段、多人同框或前景/背景景物时，请紧跟在该行正下方输出一行单行 JSON `[构图台] {...}`：\n"
            "   - `v`: `2`\n"
            "   - `template`: `rule_of_thirds | center | symmetry | foreground_frame | over_shoulder | negative_space | low_angle | high_angle | pov | diagonal`\n"
            "   - `aspect`: `16:9 | 9:16 | 2.39:1 | 4:3 | 1:1`\n"
            "   - `motion`（可选运镜）: `static | dolly_in | dolly_out | truck_left | truck_right | tilt_up | tilt_down | orbit`\n"
            "   - `light`（可选主光）: `front | side_left | side_right | backlight | top | soft`\n"
            "   - `camera`: `{\"x\":0,\"y\":1.46,\"z\":3.55,\"target_x\":0,\"target_y\":1.26,\"target_z\":0,\"focal_mm\":35,\"roll_deg\":0}`（单位米，`y` 为机高）\n"
            "   - `actors`（1-4人，`yaw=0` 正朝 `+Z`，`180` 背对镜头，`scale` `0.50-1.35` 表示身高差勿用 `y` 垫高）: `[{\"character\":\"角色名\",\"x\":0,\"z\":0,\"yaw\":0,\"head_yaw\":0,\"pose\":\"standing|walking|sitting|crouching|leaning|lying\",\"sub_pose\":\"可选\",\"expr\":\"可选\",\"scale\":1.0,\"action\":\"可选\"}]`\n"
            "   - `props`（0-4件，`y` 为底面离地高度）: `[{\"kind\":\"doorway|window|pillar|wall|table|chair|block\",\"label\":\"备注\",\"x\":0,\"y\":0,\"z\":1.5,\"yaw\":0,\"w\":1.5,\"h\":2.2,\"d\":0.22}]`\n"
            "   - `env`: 可选环境氛围简述\n"
            "   示例：\n"
            "   `[构图 · 前景框式] 透过窗框望向黄昏街道上的 @雾宁，半身侧朝左`\n"
            "   `[构图台] {\"v\":2,\"template\":\"foreground_frame\",\"aspect\":\"16:9\",\"camera\":{\"x\":0,\"y\":1.46,\"z\":3.55,\"target_x\":0,\"target_y\":1.26,\"target_z\":-0.5,\"focal_mm\":35,\"roll_deg\":0},\"actors\":[{\"character\":\"雾宁\",\"x\":0,\"z\":-0.65,\"yaw\":-88}],\"props\":[{\"kind\":\"window\",\"label\":\"窗框\",\"x\":0,\"y\":0.72,\"z\":1.55,\"yaw\":0,\"w\":1.75,\"h\":1.45,\"d\":0.2}],\"env\":\"黄昏街道\"}`"
        )
    director_text = (director_prompt or "").strip()
    if director_text:
        rules += f"\n\n【导演与分镜风格指引】\n{director_text}"
    extra = (extra_prompt or "").strip()
    if extra:
        rules += f"\n\n【用户附加系统指令】\n{extra}"
    return rules


def build_web_ai_clipboard_pack(
    project: ScriptProject,
    storage: "StorageManager",
    active_block_id: Optional[str] = None,
    scope: str = "scene",
    pinned_scene_id: Optional[str] = None,
    selected_skills: Optional[List["AISkill"]] = None,
    selected_image_refs: Optional[List[str]] = None,
    user_draft: str = "",
    quoted_text: str = "",
    script_edit: bool = False,
    extra_system_prompt: str = "",
    director_prompt: str = "",
    lang: str = "zh",
) -> Tuple[str, Dict[str, Any]]:
    """Build a self-contained clipboard prompt bundle for web/app subscription AI chats."""
    from core.ai_context import _collect_scope_characters, _select_scope_blocks, build_script_context

    bundle = build_script_context(
        project=project,
        storage=storage,
        active_block_id=active_block_id,
        scope=scope,
        pinned_scene_id=pinned_scene_id,
        include_images=False,
        lang=lang,
    )
    _eff_scope, _badge, _detail, _s_lbl, slice_blocks, _hl = _select_scope_blocks(
        project, active_block_id, scope, pinned_scene_id, lang
    )
    scope_char_ids = [c.id for c in _collect_scope_characters(project, slice_blocks)] if slice_blocks else []
    ref_entries = _resolve_ordered_ref_entries(project, storage, selected_image_refs, scope_char_ids, lang)
    skills = list(selected_skills or [])

    sections: List[str] = [
        _build_web_system_rules(
            script_edit=script_edit,
            extra_prompt=extra_system_prompt,
            director_prompt=director_prompt,
        )
    ]

    for idx, sk in enumerate(skills, start=1):
        if sk.prompt.strip():
            sections.append(f"【已启用 Skill {idx}：{sk.name}】\n{sk.prompt.strip()}")

    if ref_entries:
        ref_lines = ["【参考图上传顺序清单（请按此顺序将对应图片拖入网页 AI 对话框）】"]
        for idx, kind, lbl, abs_p, summ in ref_entries:
            if kind == "character":
                fname = abs_p.name if abs_p is not None else "缺失文件"
                ref_lines.append(f"- #{idx} = `<Picture {idx}>`：{lbl}（角色参考图，文件 `{fname}`）")
            else:
                ref_lines.append(f"- #{idx} = `<Picture {idx}>`：【仅构图排布示意，勿写入视频参考图】{lbl} · {summ}")
        sections.append("\n".join(ref_lines))

    if bundle.text_context:
        sections.append(bundle.text_context)

    req_parts: List[str] = []
    if quoted_text.strip():
        q_lines = "\n".join(f"> {ln}" for ln in quoted_text.strip().splitlines())
        req_parts.append(f"【引用内容】\n{q_lines}")
    if user_draft.strip():
        req_parts.append(f"【用户请求】\n{user_draft.strip()}")
    else:
        default_ask = (
            "请基于以上剧本与格式要求，直接给出可回写熙云剧本台的修改方案。"
            if script_edit
            else "请基于以上剧本与已启用 Skill 给出专业建议或提示词。"
        )
        req_parts.append(f"【用户请求】\n{default_ask}")
    sections.append("---\n" + "\n\n".join(req_parts))

    pack_text = "\n\n".join(sections).rstrip() + "\n"
    meta: Dict[str, Any] = {
        "scope_label": bundle.scope_label,
        "skill_count": len(skills),
        "ref_count": len(ref_entries),
        "char_count": len(pack_text),
    }
    return (pack_text, meta)
