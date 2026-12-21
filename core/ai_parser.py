"""Prompt block extraction, ComfyUI TXT export, and AI-to-ScriptBlock write-back parser."""

from __future__ import annotations

import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from core.i18n import CAMERA_TAG_KEYS, COMPOSITION_TAG_KEYS, SUPPORTED_LANGUAGES, TRANSLATIONS
from core.models import ScriptBlock, ScriptProject

_FENCE_RE = re.compile(r"```([A-Za-z0-9_-]*)[ \t]*\r?\n(.*?)\r?\n?```", re.DOTALL)
_PROMPT_LANGS = {"prompt", "comfyui", "positive", "negative", "txt", "text", ""}
_HEADING_RE = re.compile(r"^\s{0,3}(?:#{1,6}\s+|\*\*)([^\n*#]+?)(?:\*\*)?\s*$")

_SCENE_TAG_RE = re.compile(r"^\[(?:场景|scene)\]\s*(.+)$", re.IGNORECASE)
_SCENE_HEADER_RE = re.compile(r"^(?:##\s*)?S\d{1,3}\s*[·|\-]\s*(.+)$", re.IGNORECASE)
_CAMERA_TAG_RE = re.compile(r"^\[(?:镜头|camera)\s*[:：]\s*([^\]]+)\]\s*(.*)$", re.IGNORECASE)
_COMP_TAG_RE = re.compile(r"^\[(?:构图|構図|composition|framing)\s*[:：·]\s*([^\]]+)\]\s*(.*)$", re.IGNORECASE)
_CAMERA_MD_RE = re.compile(r"^\*\*\[([^\]]+)\]\*\*\s*(.*)$")
_ACTION_TAG_RE = re.compile(r"^\[(?:描写|动作|旁白|环境|氛围|direction|action)\]\s*(.*)$", re.IGNORECASE)
_DIALOGUE_RE = re.compile(
    r"^(?:\*\*)?([^:：\n（(]{1,24}?)(?:\*\*)?\s*(?:[（(]([^）)\n]{1,32})[）)])?\s*[:：]\s*(.+)$"
)


@dataclass
class PromptBlock:
    index: int
    title: str
    language: str
    text: str


def _build_camera_label_reverse_map() -> Dict[str, str]:
    rev: Dict[str, str] = {}
    for key in CAMERA_TAG_KEYS:
        rev[key.lower()] = key
        for lang in SUPPORTED_LANGUAGES:
            lbl = TRANSLATIONS.get(lang, {}).get(f"camera.{key}")
            if lbl:
                rev[lbl.lower()] = key
    return rev


def _build_composition_label_reverse_map() -> Dict[str, str]:
    rev: Dict[str, str] = {}
    for key in COMPOSITION_TAG_KEYS:
        rev[key.lower()] = key
        for lang in SUPPORTED_LANGUAGES:
            lbl = TRANSLATIONS.get(lang, {}).get(f"composition.{key}")
            if lbl:
                rev[lbl.lower()] = key
    return rev


_CAMERA_LABEL_TO_KEY = _build_camera_label_reverse_map()
_COMP_LABEL_TO_KEY = _build_composition_label_reverse_map()


def _nearest_heading(prefix_text: str, fallback_index: int) -> str:
    lines = [ln.strip() for ln in prefix_text.splitlines() if ln.strip()]
    for line in reversed(lines[-4:]):
        m = _HEADING_RE.match(line)
        if m:
            candidate = m.group(1).strip(" ：:-")
            if candidate:
                return candidate[:64]
        if len(line) <= 48 and not line.startswith("```"):
            cleaned = line.strip("#* ：:-")
            if cleaned:
                return cleaned[:64]
    return f"Prompt {fallback_index:02d}"


def extract_prompt_blocks(markdown_text: str) -> List[PromptBlock]:
    """Extract ComfyUI / prompt fenced code blocks in order from an AI response."""
    blocks: List[PromptBlock] = []
    for match in _FENCE_RE.finditer(markdown_text or ""):
        lang = (match.group(1) or "").strip().lower()
        body = (match.group(2) or "").strip()
        if not body or lang not in _PROMPT_LANGS:
            continue
        idx = len(blocks) + 1
        title = _nearest_heading((markdown_text or "")[: match.start()], idx)
        blocks.append(PromptBlock(index=idx, title=title, language=lang or "prompt", text=body))
    return blocks


def split_markdown_and_prompt_segments(
    markdown_text: str,
) -> List[Tuple[str, object]]:
    """Split AI Markdown into ordered ('text', str) and ('prompt', PromptBlock) segments."""
    segments: List[Tuple[str, object]] = []
    last_end = 0
    prompt_idx = 0
    text = markdown_text or ""
    for match in _FENCE_RE.finditer(text):
        lang = (match.group(1) or "").strip().lower()
        body = (match.group(2) or "").strip()
        if not body or lang not in _PROMPT_LANGS:
            continue
        before = text[last_end : match.start()].strip()
        if before:
            segments.append(("text", before))
        prompt_idx += 1
        title = _nearest_heading(text[: match.start()], prompt_idx)
        segments.append(
            ("prompt", PromptBlock(index=prompt_idx, title=title, language=lang or "prompt", text=body))
        )
        last_end = match.end()
    tail = text[last_end:].strip()
    if tail:
        segments.append(("text", tail))
    return segments


def format_prompts_for_txt(blocks: List[PromptBlock], include_headers: bool = True) -> str:
    """Format extracted prompt blocks into a clean ComfyUI-friendly UTF-8 TXT document."""
    chunks: List[str] = []
    for pb in blocks:
        if include_headers:
            chunks.append(f"### [{pb.index:02d}] {pb.title}\n{pb.text.strip()}")
        else:
            chunks.append(pb.text.strip())
    return "\n\n".join(chunks).rstrip() + "\n"


def export_prompts_to_txt(
    target_path: Path,
    blocks: List[PromptBlock],
    include_headers: bool = True,
) -> None:
    """Atomically write ComfyUI prompts to a UTF-8 .txt file."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_name(f"{target_path.name}.tmp")
    content = format_prompts_for_txt(blocks, include_headers=include_headers)
    with open(tmp_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, target_path)


def _match_character_id(project: ScriptProject, raw_name: str) -> Optional[str]:
    clean = (raw_name or "").strip().strip("*").strip()
    if not clean:
        return None
    for char in project.characters:
        if char.name and char.name.strip() == clean:
            return char.id
    for char in project.characters:
        if char.alias and char.alias.strip() == clean:
            return char.id
    for char in project.characters:
        if char.name and char.name.strip().lower() == clean.lower():
            return char.id
    return None


def _restore_inline_refs(text: str, project: ScriptProject) -> str:
    """Convert @CharacterName tokens back into [[ref:<char_id>]] pills where matched."""
    result = text
    # Sort longest names first so partial prefixes never shadow full names
    candidates = sorted(
        project.characters,
        key=lambda c: len(c.name or c.alias or ""),
        reverse=True,
    )
    for char in candidates:
        for token in (char.name, char.alias):
            tok = (token or "").strip()
            if not tok:
                continue
            escaped = re.escape(tok)
            result = re.sub(
                rf"[@＠]{escaped}(?=[\s，。！？；：、,.!?;:)\]]|$)",
                f"[[ref:{char.id}]]",
                result,
            )
    return result


def parse_ai_text_to_blocks(text: str, project: ScriptProject) -> List[ScriptBlock]:
    """Parse structured AI output into native XiyunScriptDesk ScriptBlock objects."""
    cleaned = (text or "").strip()
    if not cleaned:
        return []

    # Strip outer fenced code block if the whole snippet is wrapped
    fences = list(_FENCE_RE.finditer(cleaned))
    if len(fences) == 1 and fences[0].start() == 0 and fences[0].end() == len(cleaned):
        cleaned = fences[0].group(2).strip()

    parsed: List[ScriptBlock] = []
    for raw_line in cleaned.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line in ("---", "***", "___"):
            continue
        # Remove leading markdown bullet marker if user/model added "- "
        if line.startswith("- ") or line.startswith("* "):
            maybe = line[2:].strip()
            if maybe:
                line = maybe

        # 1. Scene markers
        m_scene = _SCENE_TAG_RE.match(line) or _SCENE_HEADER_RE.match(line)
        if m_scene:
            rest = m_scene.group(1).strip()
            if "|" in rest:
                parts = [p.strip() for p in rest.split("|", 1)]
            elif "·" in rest:
                parts = [p.strip() for p in rest.split("·", 1)]
            else:
                parts = [rest, ""]
            parsed.append(
                ScriptBlock(
                    id=f"blk_{uuid.uuid4().hex[:10]}",
                    type="scene",
                    scene_location=parts[0],
                    scene_time=parts[1] if len(parts) > 1 else "",
                )
            )
            continue

        # 2. Composition lines (must run before generic _CAMERA_MD_RE)
        m_comp = _COMP_TAG_RE.match(line)
        if m_comp:
            raw_tag = m_comp.group(1).strip()
            tag_key = _COMP_LABEL_TO_KEY.get(raw_tag.lower(), raw_tag or "rule_of_thirds")
            body = _restore_inline_refs(m_comp.group(2).strip(), project)
            parsed.append(
                ScriptBlock(
                    id=f"blk_{uuid.uuid4().hex[:10]}",
                    type="composition",
                    composition_tag=tag_key,
                    content=body,
                )
            )
            continue

        # 3. Camera lines
        m_cam = _CAMERA_TAG_RE.match(line) or _CAMERA_MD_RE.match(line)
        if m_cam:
            raw_tag = m_cam.group(1).strip()
            tag_key = _CAMERA_LABEL_TO_KEY.get(raw_tag.lower(), raw_tag or "medium")
            body = _restore_inline_refs(m_cam.group(2).strip(), project)
            parsed.append(
                ScriptBlock(
                    id=f"blk_{uuid.uuid4().hex[:10]}",
                    type="camera",
                    camera_tag=tag_key,
                    content=body,
                )
            )
            continue

        # 3. Direction / Action lines
        m_act = _ACTION_TAG_RE.match(line)
        if m_act:
            parsed.append(
                ScriptBlock(
                    id=f"blk_{uuid.uuid4().hex[:10]}",
                    type="action",
                    content=_restore_inline_refs(m_act.group(1).strip(), project),
                )
            )
            continue
        if len(line) >= 3 and line.startswith("*") and line.endswith("*") and not line.startswith("**"):
            inner = line[1:-1].strip()
            if inner:
                parsed.append(
                    ScriptBlock(
                        id=f"blk_{uuid.uuid4().hex[:10]}",
                        type="action",
                        content=_restore_inline_refs(inner, project),
                    )
                )
                continue

        # 4. Dialogue lines (match known character name/alias, or explicit bold/emotion syntax)
        m_dial = _DIALOGUE_RE.match(line)
        if m_dial:
            speaker_raw = m_dial.group(1).strip()
            emotion_raw = (m_dial.group(2) or "").strip()
            content_raw = m_dial.group(3).strip()
            char_id = _match_character_id(project, speaker_raw)
            has_explicit_syntax = bool(emotion_raw) or line.startswith("**")
            # Avoid misclassifying generic prose like "注意：..." or "Negative: ..." as dialogue
            if char_id is not None or (
                has_explicit_syntax and speaker_raw.lower() not in ("negative", "prompt", "positive", "note")
            ):
                parsed.append(
                    ScriptBlock(
                        id=f"blk_{uuid.uuid4().hex[:10]}",
                        type="dialogue",
                        character_id=char_id,
                        emotion=emotion_raw,
                        content=_restore_inline_refs(content_raw, project),
                    )
                )
                continue

        # 5. Ignore pure markdown headings like "### 版本 A" when building script blocks
        if re.match(r"^#{1,6}\s+", line):
            continue

        # 6. Fallback body text
        parsed.append(
            ScriptBlock(
                id=f"blk_{uuid.uuid4().hex[:10]}",
                type="body",
                content=_restore_inline_refs(line, project),
            )
        )

    return parsed
