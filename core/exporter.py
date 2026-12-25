"""Script statistics and bilingual Markdown (.md) / plain-text (.txt) exporter."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from core.i18n import (
    CAMERA_TAG_KEYS,
    COMPOSITION_TAG_KEYS,
    LEGACY_CAMERA_TAG_KEYS,
    TRANSLATIONS,
    i18n,
)
from core.models import ScriptProject

INLINE_REF_RE = re.compile(r"\[\[ref:([A-Za-z0-9_-]+)\]\]")


@dataclass
class ScriptStats:
    total_chars: int = 0
    body_blocks: int = 0
    dialogue_blocks: int = 0
    action_blocks: int = 0
    camera_blocks: int = 0
    composition_blocks: int = 0
    scene_blocks: int = 0
    total_blocks: int = 0
    focused_lines: int = 0
    focused_chars: int = 0


def _count_non_ws(text: str) -> int:
    return len("".join(text.split()))


def _tr_lang(key: str, lang: str) -> str:
    table = TRANSLATIONS.get(lang, TRANSLATIONS["zh"])
    return table.get(key, TRANSLATIONS["en"].get(key, key))


def _camera_tag_for_lang(tag_key: str, lang: str) -> str:
    if tag_key in CAMERA_TAG_KEYS or tag_key in LEGACY_CAMERA_TAG_KEYS:
        return _tr_lang(f"camera.{tag_key}", lang)
    return tag_key


def _composition_tag_for_lang(tag_key: str, lang: str) -> str:
    if tag_key in COMPOSITION_TAG_KEYS:
        return _tr_lang(f"composition.{tag_key}", lang)
    return tag_key


def resolve_inline_refs(text: str, project: ScriptProject, lang: Optional[str] = None) -> str:
    """Replace [[ref:<char_id>]] inline tokens with readable @Name text."""
    target_lang = lang if lang in ("zh", "en", "ja") else i18n.language
    unassigned = _tr_lang("block.unassigned", target_lang)

    def _replace(match: re.Match[str]) -> str:
        cid = match.group(1)
        char = project.get_character(cid)
        if char is None:
            return f"[@{unassigned}]"
        return f"@{char.name or char.alias or unassigned}"

    return INLINE_REF_RE.sub(_replace, text)


def block_references_character(content: str, char_id: Optional[str]) -> bool:
    if not char_id:
        return False
    return f"[[ref:{char_id}]]" in content


def compute_script_stats(
    project: ScriptProject,
    focused_char_id: Optional[str] = None,
) -> ScriptStats:
    stats = ScriptStats(total_blocks=len(project.blocks))
    for block in project.blocks:
        if block.type == "body":
            stats.body_blocks += 1
            resolved = resolve_inline_refs(block.content, project)
            c = _count_non_ws(resolved)
            stats.total_chars += c
            if focused_char_id and block_references_character(block.content, focused_char_id):
                stats.focused_lines += 1
                stats.focused_chars += c
        elif block.type == "dialogue":
            stats.dialogue_blocks += 1
            resolved = resolve_inline_refs(block.content, project)
            c = _count_non_ws(resolved)
            stats.total_chars += c
            if focused_char_id and (
                block.character_id == focused_char_id
                or block_references_character(block.content, focused_char_id)
            ):
                stats.focused_lines += 1
                stats.focused_chars += c
        elif block.type == "action":
            stats.action_blocks += 1
            resolved = resolve_inline_refs(block.content, project)
            c = _count_non_ws(resolved)
            stats.total_chars += c
            if focused_char_id and block_references_character(block.content, focused_char_id):
                stats.focused_lines += 1
                stats.focused_chars += c
        elif block.type == "camera":
            stats.camera_blocks += 1
            resolved = resolve_inline_refs(block.content, project)
            c = _count_non_ws(resolved)
            stats.total_chars += c
            if focused_char_id and block_references_character(block.content, focused_char_id):
                stats.focused_lines += 1
                stats.focused_chars += c
        elif block.type == "composition":
            stats.composition_blocks += 1
            resolved = resolve_inline_refs(block.content, project)
            c = _count_non_ws(resolved)
            stats.total_chars += c
            if focused_char_id and block_references_character(block.content, focused_char_id):
                stats.focused_lines += 1
                stats.focused_chars += c
        elif block.type == "scene":
            stats.scene_blocks += 1
            stats.total_chars += _count_non_ws(block.scene_location) + _count_non_ws(block.scene_time)
    return stats


def _format_speaker(project: ScriptProject, char_id: Optional[str], lang: str) -> str:
    char = project.get_character(char_id)
    if char is None:
        return _tr_lang("block.unassigned", lang)
    return char.name or char.alias or _tr_lang("block.unassigned", lang)


def _scene_header_text(scene_num: int, location: str, time_str: str) -> str:
    parts = [f"S{scene_num:02d}"]
    if location.strip():
        parts.append(location.strip())
    if time_str.strip():
        parts.append(time_str.strip())
    return " · ".join(parts)


def export_to_markdown(
    project: ScriptProject,
    lang: Optional[str] = None,
    dialogue_only: bool = False,
    focused_char_id: Optional[str] = None,
) -> str:
    target_lang = lang if lang in ("zh", "en", "ja") else i18n.language
    lines = [f"# {project.title}", ""]

    if project.characters:
        cast_label = _tr_lang("export.cast_label", target_lang)
        cast_names = [
            f"{c.name} ({c.alias})" if c.alias else c.name for c in project.characters
        ]
        sep = "、" if target_lang in ("zh", "ja") else ", "
        colon = "：" if target_lang in ("zh", "ja") else ": "
        lines.append(f"**{cast_label}**{colon}{sep.join(cast_names)}")
        lines.append("")

    scene_num = 0
    for block in project.blocks:
        if block.type == "scene":
            scene_num += 1
            if dialogue_only or focused_char_id:
                continue
            lines.extend([
                "---",
                "",
                f"## {_scene_header_text(scene_num, block.scene_location, block.scene_time)}",
                "",
            ])
        elif block.type == "body":
            if dialogue_only:
                continue
            if focused_char_id and not block_references_character(block.content, focused_char_id):
                continue
            content = resolve_inline_refs(block.content, project, target_lang).strip()
            if content:
                lines.append(content)
                lines.append("")
        elif block.type == "camera":
            if dialogue_only:
                continue
            if focused_char_id and not block_references_character(block.content, focused_char_id):
                continue
            tag = _camera_tag_for_lang(block.camera_tag, target_lang)
            content = resolve_inline_refs(block.content, project, target_lang).strip()
            lines.append(f"**[{tag}]** {content}" if content else f"**[{tag}]**")
            lines.append("")
        elif block.type == "composition":
            if dialogue_only:
                continue
            if focused_char_id and not block_references_character(block.content, focused_char_id):
                continue
            label = _tr_lang("block.composition", target_lang)
            tag = _composition_tag_for_lang(block.composition_tag, target_lang)
            content = resolve_inline_refs(block.content, project, target_lang).strip()
            lines.append(f"**[{label} · {tag}]** {content}" if content else f"**[{label} · {tag}]**")
            lines.append("")
        elif block.type == "action":
            if dialogue_only:
                continue
            if focused_char_id and not block_references_character(block.content, focused_char_id):
                continue
            resolved = resolve_inline_refs(block.content, project, target_lang)
            raw_lines = [ln.strip() for ln in resolved.splitlines() if ln.strip()]
            if raw_lines:
                for ln in raw_lines:
                    lines.append(f"*{ln}*")
                lines.append("")
        elif block.type == "dialogue":
            if focused_char_id and not (
                block.character_id == focused_char_id
                or block_references_character(block.content, focused_char_id)
            ):
                continue
            speaker = _format_speaker(project, block.character_id, target_lang)
            emotion = block.emotion.strip()
            if emotion:
                header = (
                    f"**{speaker}**（{emotion}）："
                    if target_lang in ("zh", "ja")
                    else f"**{speaker}** ({emotion}): "
                )
            else:
                header = f"**{speaker}**：" if target_lang in ("zh", "ja") else f"**{speaker}**: "
            content = resolve_inline_refs(block.content, project, target_lang).strip()
            if "\n" in content:
                sub_lines = content.splitlines()
                lines.append(f"{header}{sub_lines[0]}")
                for sl in sub_lines[1:]:
                    lines.append(f"  {sl}")
            else:
                lines.append(f"{header}{content}")
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def export_to_text(
    project: ScriptProject,
    lang: Optional[str] = None,
    dialogue_only: bool = False,
    focused_char_id: Optional[str] = None,
) -> str:
    target_lang = lang if lang in ("zh", "en", "ja") else i18n.language
    lines = [
        project.title,
        "=" * max(12, len(project.title) * 2 if target_lang in ("zh", "ja") else len(project.title)),
        "",
    ]

    if project.characters:
        cast_label = _tr_lang("export.cast_label", target_lang)
        cast_names = [
            f"{c.name} ({c.alias})" if c.alias else c.name for c in project.characters
        ]
        sep = "、" if target_lang in ("zh", "ja") else ", "
        colon = "：" if target_lang in ("zh", "ja") else ": "
        lines.append(f"{cast_label}{colon}{sep.join(cast_names)}")
        lines.append("")

    scene_num = 0
    for block in project.blocks:
        if block.type == "scene":
            scene_num += 1
            if dialogue_only or focused_char_id:
                continue
            lines.append(f"=== {_scene_header_text(scene_num, block.scene_location, block.scene_time)} ===")
            lines.append("")
        elif block.type == "body":
            if dialogue_only:
                continue
            if focused_char_id and not block_references_character(block.content, focused_char_id):
                continue
            content = resolve_inline_refs(block.content, project, target_lang).strip()
            if content:
                lines.append(content)
                lines.append("")
        elif block.type == "camera":
            if dialogue_only:
                continue
            if focused_char_id and not block_references_character(block.content, focused_char_id):
                continue
            tag = _camera_tag_for_lang(block.camera_tag, target_lang)
            content = resolve_inline_refs(block.content, project, target_lang).strip()
            lines.append(f"[{tag}] {content}" if content else f"[{tag}]")
            lines.append("")
        elif block.type == "composition":
            if dialogue_only:
                continue
            if focused_char_id and not block_references_character(block.content, focused_char_id):
                continue
            label = _tr_lang("block.composition", target_lang)
            tag = _composition_tag_for_lang(block.composition_tag, target_lang)
            content = resolve_inline_refs(block.content, project, target_lang).strip()
            lines.append(f"[{label} · {tag}] {content}" if content else f"[{label} · {tag}]")
            lines.append("")
        elif block.type == "action":
            if dialogue_only:
                continue
            if focused_char_id and not block_references_character(block.content, focused_char_id):
                continue
            content = resolve_inline_refs(block.content, project, target_lang).strip()
            if content:
                lines.append(content)
                lines.append("")
        elif block.type == "dialogue":
            if focused_char_id and not (
                block.character_id == focused_char_id
                or block_references_character(block.content, focused_char_id)
            ):
                continue
            speaker = _format_speaker(project, block.character_id, target_lang)
            emotion = block.emotion.strip()
            if emotion:
                header = (
                    f"{speaker}（{emotion}）："
                    if target_lang in ("zh", "ja")
                    else f"{speaker} ({emotion}): "
                )
            else:
                header = f"{speaker}：" if target_lang in ("zh", "ja") else f"{speaker}: "
            lines.append(f"{header}{resolve_inline_refs(block.content, project, target_lang).strip()}")
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def export_to_xiyun_format(
    project: ScriptProject,
    dialogue_only: bool = False,
    focused_char_id: Optional[str] = None,
) -> str:
    """Export the script in shareable XiyunScriptDesk `.xiyun.md` format (zero local paths)."""
    from core.agent_bridge import serialize_project_to_mirror_md

    if not dialogue_only and not focused_char_id:
        return serialize_project_to_mirror_md(project, storage=None, for_sharing=True)

    filtered_blocks = []
    used_char_ids: set[str] = set()
    for block in project.blocks:
        if dialogue_only and block.type != "dialogue":
            continue
        if focused_char_id:
            if block.type == "scene":
                continue
            if block.type == "dialogue":
                if block.character_id != focused_char_id and not block_references_character(
                    block.content, focused_char_id
                ):
                    continue
            elif not block_references_character(block.content, focused_char_id):
                continue
        filtered_blocks.append(block.clone())
        if block.type == "dialogue" and block.character_id:
            used_char_ids.add(block.character_id)
        for m in INLINE_REF_RE.finditer(block.content or ""):
            used_char_ids.add(m.group(1))

    filtered_chars = [c.clone() for c in project.characters if c.id in used_char_ids]
    subset = ScriptProject(
        id=project.id,
        title=project.title,
        characters=filtered_chars,
        blocks=filtered_blocks,
        updated_at=project.updated_at,
    )
    return serialize_project_to_mirror_md(subset, storage=None, for_sharing=True)


def write_export_file(target_path: Path, content: str) -> None:
    """Atomically write exported UTF-8 text/Markdown file."""
    target_path = Path(target_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_name(f"{target_path.name}.tmp")
    with open(tmp_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, target_path)
