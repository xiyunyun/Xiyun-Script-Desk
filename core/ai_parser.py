"""Prompt block extraction, ComfyUI TXT export, and AI-to-ScriptBlock converter."""

from __future__ import annotations

import copy
import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from core.composition import parse_ai_composition_directive
from core.i18n import (
    CAMERA_TAG_KEYS,
    COMPOSITION_TAG_KEYS,
    LEGACY_CAMERA_TAG_KEYS,
    SUPPORTED_LANGUAGES,
    TRANSLATIONS,
)
from core.models import ScriptBlock, ScriptProject

_FENCE_RE = re.compile(r"```([A-Za-z0-9_-]*)[ \t]*\r?\n(.*?)\r?\n?```", re.DOTALL)
_PROMPT_LANGS = {"prompt", "comfyui", "positive", "negative", "txt", "text", ""}
_SCRIPT_FENCE_LANGS = {"script", "xiyun"}
_HEADING_RE = re.compile(r"^\s{0,3}(?:#{1,6}\s+|\*\*)([^\n*#]+?)(?:\*\*)?\s*$")

_ORDERED_PREFIX_RE = re.compile(r"^\d{1,3}\s*[.、)]\s+")
_BULLET_PREFIX_RE = re.compile(r"^[-*•]\s+")
_TAG_WRAP_RE = re.compile(r"^(?:`+|\*\*|__)\s*(\[[^\]]+\])\s*(?:`+|\*\*|__)\s*(.*)$")

_SCENE_TAG_RE = re.compile(
    r"^\[(?:场景|シーン|scene)(?:\s+S?\d{1,3})?\]\s*(.+)$", re.IGNORECASE
)
_SCENE_HEADER_RE = re.compile(r"^(?:##\s*)?S\d{1,3}\s*[·|\-]\s*(.+)$", re.IGNORECASE)
_SCENE_LOC_LABEL_RE = re.compile(r"^(?:地点|場所|location)\s*[:：]\s*", re.IGNORECASE)
_SCENE_TIME_LABEL_RE = re.compile(r"^(?:时间|時間|time)\s*[:：]\s*", re.IGNORECASE)

_COMP_TAG_RE = re.compile(
    r"^\[(?:构图|構図|composition|framing)\s*[:：·]\s*([^\]]+)\]\s*(.*)$", re.IGNORECASE
)
_COMP_BODY_PREFIX_RE = re.compile(r"^(?:画面构图|構図説明|framing)\s*[:：]\s*", re.IGNORECASE)

_CAMERA_TAG_RE = re.compile(
    r"^\[(?:镜头|カメラ|camera)\s*[:：·]\s*([^\]]+)\]\s*(.*)$", re.IGNORECASE
)
_CAMERA_BODY_PREFIX_RE = re.compile(r"^(?:画面说明|画面説明|visual)\s*[:：]\s*", re.IGNORECASE)
_CAMERA_MD_RE = re.compile(r"^\*\*\[([^\]]+)\]\*\*\s*(.*)$")

_ACTION_TAG_RE = re.compile(
    r"^\[(?:描写|动作|旁白|环境|氛围|ト書き|direction|action)\]\s*(.*)$", re.IGNORECASE
)
_BODY_TAG_RE = re.compile(r"^\[(?:正文|本文|text)\]\s*(.*)$", re.IGNORECASE)
_DIALOGUE_TAG_RE = re.compile(r"^\[(?:台词|セリフ|dialogue)\]\s*(.+)$", re.IGNORECASE)
_DIALOGUE_STRUCTURED_RE = re.compile(
    r"^(?:说话人|話者|speaker)\s*[:：]\s*([^|\n（(]{1,28}?)"
    r"(?:\s*[（(]([^）)\n]{1,40})[）)])?"
    r"\s*\|\s*(?:台词|セリフ|line)\s*[:：]\s*(.+)$",
    re.IGNORECASE,
)
_EMO_PREFIX_RE = re.compile(r"^(?:神态|语气|表情・口調|表情|口調|mood)\s*[:：]\s*", re.IGNORECASE)
_DIALOGUE_RE = re.compile(
    r"^(?:\*\*)?([^:：\n（(]{1,24}?)(?:\*\*)?\s*(?:[（(]([^）)\n]{1,32})[）)])?\s*[:：]\s*(.+)$"
)
_REF_TOKEN_SPLIT_RE = re.compile(r"(\[\[ref:[^\]]+\]\])")

_COMMENTARY_STOP_RE = re.compile(
    r"^(?:改动要点|修改要点|修改说明|优化要点|调整说明|审稿建议|改进建议|备注|说明|"
    r"notes?|changes?|revisions?|summary|変更点|修正点|補足)\s*[:：]?$",
    re.IGNORECASE,
)
_TITLE_SKIP_RE = re.compile(
    r"^(?:润色后|改写后|优化后|修订后|续写结果|剧本内容|script|revised|polished)(?:\s*[·|\-:：].*)?$",
    re.IGNORECASE,
)
_CLOSER_SKIP_RE = re.compile(
    r"^(?:如需|已生成|如果你?想|以上是|如果还需|需要我|let me know|feel free|hope this helps)",
    re.IGNORECASE,
)
_COMP_ECHO_RE = re.compile(r"^(?:可视化构图|Visual\s*Composition)\s*\[", re.IGNORECASE)
_COMP_DESK_TAG_RE = re.compile(
    r"^\[(?:构图台|構図台|composition\s*desk|compdesk|comp_desk)\]\s*(.*)$", re.IGNORECASE
)


@dataclass
class PromptBlock:
    index: int
    title: str
    language: str
    text: str


def _build_camera_label_reverse_map() -> Dict[str, str]:
    rev: Dict[str, str] = {}
    for key in CAMERA_TAG_KEYS + LEGACY_CAMERA_TAG_KEYS:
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


def _clean_md_title(raw: str) -> str:
    txt = (raw or "").strip()
    txt = _BULLET_PREFIX_RE.sub("", txt)
    txt = _ORDERED_PREFIX_RE.sub("", txt)
    txt = re.sub(r"^#{1,6}\s+", "", txt)
    txt = txt.replace("**", "").replace("__", "").replace("~~", "").replace("`", "")
    txt = re.sub(r"^\*+|\*+$", "", txt)
    return txt.strip(" ：:-•*")[:64]


def _nearest_heading(prefix_text: str, fallback_index: int) -> str:
    lines = [ln.strip() for ln in prefix_text.splitlines() if ln.strip()]
    for line in reversed(lines[-4:]):
        if line.startswith("```"):
            continue
        m = _HEADING_RE.match(line)
        if m:
            candidate = _clean_md_title(m.group(1))
            if candidate:
                return candidate
        if len(line) <= 68:
            cleaned = _clean_md_title(line)
            if cleaned:
                return cleaned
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
    clean = (raw_name or "").strip().strip("*`").strip()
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


def _restore_inline_refs(text: str, project: ScriptProject, match_plain: bool = False) -> str:
    """Convert @CharacterName (and optionally plain character names >=2 chars) into [[ref:<id>]] pills."""
    result = text
    candidates = sorted(
        project.characters,
        key=lambda c: len(c.name or c.alias or ""),
        reverse=True,
    )
    # 1. Explicit @ / ＠ references (works for both name and alias)
    for char in candidates:
        for token in (char.name, char.alias):
            tok = (token or "").strip()
            if not tok:
                continue
            escaped = re.escape(tok)
            if tok[-1].isascii() and (tok[-1].isalnum() or tok[-1] == "_"):
                pattern = rf"[@＠]{escaped}(?![A-Za-z0-9_])"
            else:
                pattern = rf"[@＠]{escaped}"
            result = re.sub(pattern, f"[[ref:{char.id}]]", result)
    if not match_plain:
        return result

    # 2. Restore plain character names (>= 2 chars) outside existing [[ref:...]] tokens
    plain_candidates = sorted(
        (c for c in project.characters if c.name and len(c.name.strip()) >= 2),
        key=lambda c: len(c.name.strip()),
        reverse=True,
    )
    if not plain_candidates:
        return result

    parts = _REF_TOKEN_SPLIT_RE.split(result)
    for idx in range(0, len(parts), 2):
        seg = parts[idx]
        if not seg:
            continue
        for char in plain_candidates:
            name = char.name.strip()
            if name in seg:
                seg = seg.replace(name, f"[[ref:{char.id}]]")
        parts[idx] = seg
    return "".join(parts)


def _strip_md_wrappers(line: str) -> str:
    txt = line.strip()
    m_wrap = _TAG_WRAP_RE.match(txt)
    if m_wrap:
        return f"{m_wrap.group(1)} {m_wrap.group(2)}".strip()
    # Handle plain `**text**` full-line wrapper
    if len(txt) >= 4 and txt.startswith("**") and txt.endswith("**") and txt.count("**") == 2:
        return txt[2:-2].strip()
    return txt


def _extract_script_source(raw_text: str) -> Tuple[str, bool]:
    """Return (source_text, is_strict_script_fence)."""
    cleaned = (raw_text or "").strip()
    if not cleaned:
        return ("", False)

    fences = list(_FENCE_RE.finditer(cleaned))
    script_fences = [
        m for m in fences if (m.group(1) or "").strip().lower() in _SCRIPT_FENCE_LANGS
    ]
    if script_fences:
        return ("\n".join(m.group(2).strip() for m in script_fences if m.group(2).strip()), True)

    if len(fences) == 1 and fences[0].start() == 0 and fences[0].end() == len(cleaned):
        lang = (fences[0].group(1) or "").strip().lower()
        body = fences[0].group(2).strip()
        if lang in _SCRIPT_FENCE_LANGS:
            return (body, True)
        if lang in ("", "txt", "text", "markdown", "md") and re.search(
            r"\[(?:场景|シーン|scene|镜头|カメラ|camera|构图|構図|composition|framing|描写|动作|台词|正文)",
            body,
            re.IGNORECASE,
        ):
            return (body, True)
        return (body, False)

    # Otherwise drop fenced ComfyUI/prompt code blocks so prompt prose never leaks into script
    if fences:
        out_parts: List[str] = []
        last = 0
        for m in fences:
            lang = (m.group(1) or "").strip().lower()
            before = cleaned[last : m.start()]
            if before.strip():
                out_parts.append(before.strip())
            if lang not in _PROMPT_LANGS:
                # Keep unknown non-prompt fence? Better skip code blocks unless script-fenced
                pass
            last = m.end()
        tail = cleaned[last:]
        if tail.strip():
            out_parts.append(tail.strip())
        return ("\n".join(out_parts), False)

    return (cleaned, False)


def _is_pure_heading(raw_line: str) -> bool:
    s = raw_line.strip()
    if re.match(r"^#{1,6}\s+", s):
        return True
    if len(s) >= 4 and s.startswith("**") and s.endswith("**") and s.count("**") == 2 and not s[2:].lstrip().startswith("["):
        return True
    return False


def parse_ai_text_to_blocks(text: str, project: ScriptProject) -> List[ScriptBlock]:
    """Parse structured AI output into native XiyunScriptDesk ScriptBlock objects."""
    source, strict_fence = _extract_script_source(text)
    if not source.strip():
        return []

    parsed: List[ScriptBlock] = []
    lines = source.splitlines()
    line_i = 0
    while line_i < len(lines):
        raw_line = lines[line_i]
        line_i += 1
        line = raw_line.strip()
        if not line:
            continue
        if line in ("---", "***", "___"):
            continue
        if _COMP_ECHO_RE.match(line):
            continue

        was_bullet = bool(_BULLET_PREFIX_RE.match(line))
        heading_line = _is_pure_heading(line)
        plain_title = _clean_md_title(line)

        if not strict_fence:
            if parsed and _COMMENTARY_STOP_RE.match(plain_title):
                break
            if (heading_line or not parsed) and _TITLE_SKIP_RE.match(plain_title):
                continue
            if not strict_fence and parsed and _CLOSER_SKIP_RE.match(line):
                continue

        # Strip list numbers / bullets before checking structural markers
        line = _ORDERED_PREFIX_RE.sub("", line)
        line = _BULLET_PREFIX_RE.sub("", line)
        line = _strip_md_wrappers(line)
        if not line:
            continue

        # 0. AI Composition Desk directive: `[构图台] {...}` (supports single-line & multi-line JSON)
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
                        # Never let a malformed unclosed `{` swallow the next script block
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
                    if parsed[-1].type == "composition":
                        parsed[-1].composition_tag = spec["template"]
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

        # Skip pure commentary headings
        if heading_line and not line.startswith("[") and not _SCENE_HEADER_RE.match(line):
            if not strict_fence:
                continue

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
            loc = _SCENE_LOC_LABEL_RE.sub("", parts[0]).strip()
            time_str = _SCENE_TIME_LABEL_RE.sub("", parts[1]).strip() if len(parts) > 1 else ""
            parsed.append(
                ScriptBlock(
                    id=f"blk_{uuid.uuid4().hex[:10]}",
                    type="scene",
                    scene_location=loc,
                    scene_time=time_str,
                )
            )
            continue

        # 2. Composition lines (must run before generic _CAMERA_MD_RE)
        m_comp = _COMP_TAG_RE.match(line)
        if m_comp:
            raw_tag = m_comp.group(1).strip()
            tag_key = _COMP_LABEL_TO_KEY.get(raw_tag.lower(), raw_tag or "rule_of_thirds")
            raw_body = _COMP_BODY_PREFIX_RE.sub("", m_comp.group(2).strip()).strip()
            body = _restore_inline_refs(raw_body, project, match_plain=True)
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
            raw_body = _CAMERA_BODY_PREFIX_RE.sub("", m_cam.group(2).strip()).strip()
            body = _restore_inline_refs(raw_body, project, match_plain=True)
            parsed.append(
                ScriptBlock(
                    id=f"blk_{uuid.uuid4().hex[:10]}",
                    type="camera",
                    camera_tag=tag_key,
                    content=body,
                )
            )
            continue

        # 4. Direction / Action lines
        m_act = _ACTION_TAG_RE.match(line)
        if m_act:
            parsed.append(
                ScriptBlock(
                    id=f"blk_{uuid.uuid4().hex[:10]}",
                    type="action",
                    content=_restore_inline_refs(m_act.group(1).strip(), project, match_plain=True),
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
                        content=_restore_inline_refs(inner, project, match_plain=True),
                    )
                )
                continue

        # 5. Explicit [正文] / [Text] lines
        m_body = _BODY_TAG_RE.match(line)
        if m_body:
            parsed.append(
                ScriptBlock(
                    id=f"blk_{uuid.uuid4().hex[:10]}",
                    type="body",
                    content=_restore_inline_refs(m_body.group(1).strip(), project, match_plain=True),
                )
            )
            continue

        # 6. Explicit [台词] lines (both mirrored `说话人：X | 台词：Y` and `X（神态）：Y`)
        m_dtag = _DIALOGUE_TAG_RE.match(line)
        if m_dtag:
            inner = m_dtag.group(1).strip()
            m_struct = _DIALOGUE_STRUCTURED_RE.match(inner)
            if m_struct:
                speaker_raw = m_struct.group(1).strip()
                emo_raw = _EMO_PREFIX_RE.sub("", (m_struct.group(2) or "").strip()).strip()
                content_raw = m_struct.group(3).strip()
                parsed.append(
                    ScriptBlock(
                        id=f"blk_{uuid.uuid4().hex[:10]}",
                        type="dialogue",
                        character_id=_match_character_id(project, speaker_raw),
                        emotion=emo_raw,
                        content=_restore_inline_refs(content_raw, project),
                    )
                )
                continue
            m_d2 = _DIALOGUE_RE.match(inner)
            if m_d2:
                speaker_raw = m_d2.group(1).strip()
                emo_raw = _EMO_PREFIX_RE.sub("", (m_d2.group(2) or "").strip()).strip()
                content_raw = m_d2.group(3).strip()
                parsed.append(
                    ScriptBlock(
                        id=f"blk_{uuid.uuid4().hex[:10]}",
                        type="dialogue",
                        character_id=_match_character_id(project, speaker_raw),
                        emotion=emo_raw,
                        content=_restore_inline_refs(content_raw, project),
                    )
                )
                continue

        # 7. Plain Dialogue lines (match known character name/alias, or explicit bold/emotion syntax)
        m_dial = _DIALOGUE_RE.match(line)
        if m_dial:
            speaker_raw = m_dial.group(1).strip()
            emotion_raw = _EMO_PREFIX_RE.sub("", (m_dial.group(2) or "").strip()).strip()
            content_raw = m_dial.group(3).strip()
            char_id = _match_character_id(project, speaker_raw)
            has_explicit_syntax = bool(emotion_raw) or raw_line.strip().startswith("**")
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

        # 8. Outside a strict script fence, skip bullet commentary & pure headings once structured blocks exist
        if not strict_fence and parsed and was_bullet:
            continue
        if not strict_fence and heading_line:
            continue

        # 9. Fallback body text
        parsed.append(
            ScriptBlock(
                id=f"blk_{uuid.uuid4().hex[:10]}",
                type="body",
                content=_restore_inline_refs(line, project, match_plain=True),
            )
        )

    return parsed


def preserve_composition_specs(
    old_blocks: List[ScriptBlock],
    new_blocks: List[ScriptBlock],
) -> int:
    """Carry over existing visual composition_spec dicts onto matching new camera/composition blocks."""
    old_with_spec = [
        b for b in old_blocks if b.type in ("camera", "composition") and b.composition_spec
    ]
    if not old_with_spec:
        return 0

    used_old: set[int] = set()
    used_new: set[int] = set()
    preserved = 0

    # Pass 1: match identical block type in order
    for target_type in ("composition", "camera"):
        old_candidates = [i for i, b in enumerate(old_with_spec) if b.type == target_type]
        new_candidates = [i for i, b in enumerate(new_blocks) if b.type == target_type and not b.composition_spec]
        for oi, ni in zip(old_candidates, new_candidates):
            new_blocks[ni].composition_spec = copy.deepcopy(old_with_spec[oi].composition_spec)
            used_old.add(oi)
            used_new.add(ni)
            preserved += 1

    # Pass 2: cross-type fallback across remaining camera/composition blocks in order
    rem_old = [i for i in range(len(old_with_spec)) if i not in used_old]
    rem_new = [
        i
        for i, b in enumerate(new_blocks)
        if b.type in ("camera", "composition") and not b.composition_spec and i not in used_new
    ]
    for oi, ni in zip(rem_old, rem_new):
        new_blocks[ni].composition_spec = copy.deepcopy(old_with_spec[oi].composition_spec)
        preserved += 1

    return preserved
