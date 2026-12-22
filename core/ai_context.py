"""Structured script context serializer and multimodal character image encoder."""

from __future__ import annotations

import base64
import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageOps

from core.composition import (
    extract_spec_character_ids,
    format_composition_summary,
    serialize_composition_for_ai,
)
from core.exporter import (
    INLINE_REF_RE,
    _camera_tag_for_lang,
    _composition_tag_for_lang,
    resolve_inline_refs,
)
from core.models import CharacterAsset, ScriptBlock, ScriptProject
from core.storage import StorageManager


@dataclass
class SceneInfo:
    block_id: str
    number: int
    location: str
    time_str: str
    child_count: int

    @property
    def code(self) -> str:
        return f"S{self.number:02d}"

    def formatted_title(self, lang: str = "zh") -> str:
        fallback_loc = "未命名地点" if lang == "zh" else ("無題の場所" if lang == "ja" else "Untitled")
        loc = self.location.strip() or fallback_loc
        t_str = self.time_str.strip()
        if t_str:
            return f"{loc} · {t_str}"
        return loc


@dataclass
class AttachedCharImage:
    index: int            # 1-based (<图片1>, <图片2>...)
    char_id: str
    char_name: str
    source_path: Optional[Path]
    data_url: str
    width: int
    height: int
    kind: str = "character"


@dataclass
class ScriptContextBundle:
    scope: str
    scope_label: str
    text_context: str
    attached_images: List[AttachedCharImage] = field(default_factory=list)
    char_count: int = 0
    approx_tokens: int = 0
    scene_label: str = ""
    candidate_image_count: int = 0
    badge_text: str = ""
    detail_text: str = ""


def list_project_scenes(project: ScriptProject) -> List[SceneInfo]:
    """Return ordered SceneInfo summaries for all scene blocks in the project."""
    scenes: List[SceneInfo] = []
    current: Optional[SceneInfo] = None
    for block in project.blocks:
        if block.type == "scene":
            current = SceneInfo(
                block_id=block.id,
                number=len(scenes) + 1,
                location=block.scene_location.strip(),
                time_str=block.scene_time.strip(),
                child_count=0,
            )
            scenes.append(current)
        elif current is not None:
            current.child_count += 1
    return scenes


def describe_active_block(
    project: ScriptProject,
    active_block_id: Optional[str],
    lang: str = "zh",
) -> str:
    """Return a concise single-line preview for the currently selected block."""
    if not active_block_id:
        return ""
    for idx, block in enumerate(project.blocks, start=1):
        if block.id != active_block_id:
            continue
        if block.type == "scene":
            fallback_scene = "未命名场景" if lang == "zh" else ("無題のシーン" if lang == "ja" else "Untitled scene")
            loc = block.scene_location.strip() or fallback_scene
            t_str = f" · {block.scene_time.strip()}" if block.scene_time.strip() else ""
            raw = f"{loc}{t_str}"
        elif block.type == "dialogue":
            char = project.get_character(block.character_id)
            unassigned = "未指定" if lang == "zh" else ("未設定" if lang == "ja" else "Unassigned")
            speaker = (char.name or char.alias) if char else unassigned
            txt = resolve_inline_refs(block.content, project, lang).replace("\n", " ").strip()
            raw = f"{speaker}：{txt}" if txt else speaker
        elif block.type == "camera":
            tag = _camera_tag_for_lang(block.camera_tag, lang)
            txt = resolve_inline_refs(block.content, project, lang).replace("\n", " ").strip()
            raw = f"[{tag}] {txt}".strip()
        elif block.type == "composition":
            tag = _composition_tag_for_lang(block.composition_tag, lang)
            txt = resolve_inline_refs(block.content, project, lang).replace("\n", " ").strip()
            raw = f"[{tag}] {txt}".strip()
        elif block.type == "action":
            txt = resolve_inline_refs(block.content, project, lang).replace("\n", " ").strip()
            raw = txt or ("描写" if lang == "zh" else ("ト書き" if lang == "ja" else "Direction"))
        else:
            txt = resolve_inline_refs(block.content, project, lang).replace("\n", " ").strip()
            raw = txt or ("正文" if lang == "zh" else ("本文" if lang == "ja" else "Text"))
        preview = (raw[:22] + "…") if len(raw) > 23 else raw
        return f"#{idx} {preview}"
    return ""


def _scene_label_from_info(info: SceneInfo, lang: str = "zh") -> str:
    return f"{info.code} · {info.formatted_title(lang)}"


def _locate_scene_slice(
    blocks: List[ScriptBlock],
    active_block_id: Optional[str],
    pinned_scene_id: Optional[str] = None,
    lang: str = "zh",
) -> Tuple[int, str, str, str, List[ScriptBlock]]:
    """Return (scene_num, scene_code, scene_title, full_label, slice_blocks)."""
    if not blocks:
        return (0, "", "", "", [])

    scene_indices = [i for i, b in enumerate(blocks) if b.type == "scene"]
    if not scene_indices:
        title = "全篇内容" if lang == "zh" else ("台本全体" if lang == "ja" else "All Blocks")
        return (0, "S00", title, title, list(blocks))

    chosen_pos = -1
    if pinned_scene_id:
        for pos, sidx in enumerate(scene_indices):
            if blocks[sidx].id == pinned_scene_id:
                chosen_pos = pos
                break

    if chosen_pos < 0:
        active_idx = -1
        if active_block_id:
            for i, b in enumerate(blocks):
                if b.id == active_block_id:
                    active_idx = i
                    break

        if active_idx < 0:
            chosen_pos = 0
        elif active_idx < scene_indices[0]:
            title = "序" if lang == "zh" else ("プロローグ" if lang == "ja" else "Prologue")
            return (0, "序" if lang != "en" else "P", title, title, blocks[: scene_indices[0]])
        else:
            chosen_pos = 0
            for pos, sidx in enumerate(scene_indices):
                if sidx <= active_idx:
                    chosen_pos = pos
                else:
                    break

    start = scene_indices[chosen_pos]
    end = scene_indices[chosen_pos + 1] if chosen_pos + 1 < len(scene_indices) else len(blocks)
    sb = blocks[start]
    snum = chosen_pos + 1
    code = f"S{snum:02d}"
    fallback_loc = "未命名地点" if lang == "zh" else ("未設定の場所" if lang == "ja" else "Untitled")
    loc = sb.scene_location.strip() or fallback_loc
    t_str = sb.scene_time.strip()
    title = f"{loc} · {t_str}" if t_str else loc
    full_label = f"{code} · {title}"
    return (snum, code, title, full_label, blocks[start:end])


def _serialize_block(
    block: ScriptBlock,
    project: ScriptProject,
    scene_num_map: dict,
    lang: str = "zh",
    char_image_index: Optional[Dict[str, int]] = None,
) -> str:
    if block.type == "scene":
        snum = scene_num_map.get(block.id, 1)
        fallback_loc = "未命名地点" if lang == "zh" else ("未設定の場所" if lang == "ja" else "Untitled")
        loc = block.scene_location.strip() or fallback_loc
        t_str = block.scene_time.strip()
        if lang == "zh":
            tail = f" | 时间：{t_str}" if t_str else ""
            return f"[场景 S{snum:02d}] 地点：{loc}{tail}"
        if lang == "ja":
            tail = f" | 時間：{t_str}" if t_str else ""
            return f"[シーン S{snum:02d}] 場所：{loc}{tail}"
        tail = f" | Time: {t_str}" if t_str else ""
        return f"[Scene S{snum:02d}] Location: {loc}{tail}"
    if block.type == "camera":
        tag = _camera_tag_for_lang(block.camera_tag, lang)
        text = resolve_inline_refs(block.content, project, lang).strip()
        if lang == "zh":
            base = f"[镜头 · {tag}] 画面说明：{text}" if text else f"[镜头 · {tag}]"
        elif lang == "ja":
            base = f"[カメラ · {tag}] 画面説明：{text}" if text else f"[カメラ · {tag}]"
        else:
            base = f"[Camera · {tag}] Visual: {text}" if text else f"[Camera · {tag}]"
        if block.composition_spec:
            base += "\n   " + serialize_composition_for_ai(
                block.composition_spec, project, char_image_index=char_image_index, lang=lang
            )
        return base
    if block.type == "composition":
        tag = _composition_tag_for_lang(block.composition_tag, lang)
        text = resolve_inline_refs(block.content, project, lang).strip()
        if lang == "zh":
            base = f"[构图 · {tag}] 画面构图：{text}" if text else f"[构图 · {tag}]"
        elif lang == "ja":
            base = f"[構図 · {tag}] 構図説明：{text}" if text else f"[構図 · {tag}]"
        else:
            base = f"[Composition · {tag}] Framing: {text}" if text else f"[Composition · {tag}]"
        if block.composition_spec:
            base += "\n   " + serialize_composition_for_ai(
                block.composition_spec, project, char_image_index=char_image_index, lang=lang
            )
        return base
    if block.type == "action":
        text = resolve_inline_refs(block.content, project, lang).strip()
        if lang == "zh":
            return f"[描写] {text}" if text else "[描写]"
        if lang == "ja":
            return f"[ト書き] {text}" if text else "[ト書き]"
        return f"[Direction] {text}" if text else "[Direction]"
    if block.type == "dialogue":
        char = project.get_character(block.character_id)
        unassigned = "未指定角色" if lang == "zh" else ("未設定" if lang == "ja" else "Unassigned")
        speaker = (char.name or char.alias) if char else unassigned
        emo = block.emotion.strip()
        text = resolve_inline_refs(block.content, project, lang).strip()
        if lang == "zh":
            emo_part = f"（神态：{emo}）" if emo else ""
            return f"[台词] 说话人：{speaker}{emo_part} | 台词：{text}"
        if lang == "ja":
            emo_part = f"（表情・口調：{emo}）" if emo else ""
            return f"[セリフ] 話者：{speaker}{emo_part} | セリフ：{text}"
        emo_part = f" (mood: {emo})" if emo else ""
        return f"[Dialogue] Speaker: {speaker}{emo_part} | Line: {text}"
    text = resolve_inline_refs(block.content, project, lang).strip()
    if lang == "zh":
        return f"[正文] {text}"
    if lang == "ja":
        return f"[本文] {text}"
    return f"[Text] {text}"


def _collect_scope_characters(
    project: ScriptProject,
    slice_blocks: List[ScriptBlock],
) -> List[CharacterAsset]:
    seen: List[str] = []
    for block in slice_blocks:
        if block.type == "dialogue" and block.character_id and block.character_id not in seen:
            seen.append(block.character_id)
        for match in INLINE_REF_RE.finditer(block.content):
            cid = match.group(1)
            if cid not in seen:
                seen.append(cid)
        if block.composition_spec:
            for cid in extract_spec_character_ids(block.composition_spec):
                if cid not in seen:
                    seen.append(cid)
    chars: List[CharacterAsset] = []
    for cid in seen:
        c = project.get_character(cid)
        if c is not None:
            chars.append(c)
    if not chars:
        chars = list(project.characters)
    return chars


def _resolve_char_source_path(
    storage: Optional[StorageManager],
    project_id: str,
    char: CharacterAsset,
) -> Optional[Path]:
    if storage is None:
        return None
    for rel in (char.source_image_rel_path, char.image_rel_path):
        if rel:
            resolved = storage.resolve_asset_path(project_id, rel)
            if resolved is not None and resolved.is_file():
                return resolved
    return None


def _encode_image_to_data_url(
    path: Path,
    max_edge: int = 768,
    quality: int = 86,
) -> Optional[Tuple[str, int, int]]:
    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode in ("RGBA", "LA", "P"):
                bg = Image.new("RGB", im.size, (255, 255, 255))
                converted = im.convert("RGBA")
                bg.paste(converted, mask=converted.split()[-1])
                rgb = bg
            else:
                rgb = im.convert("RGB")
            if max(rgb.size) > max_edge:
                rgb.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=quality, optimize=True)
            encoded = base64.b64encode(buf.getvalue()).decode("ascii")
            return (f"data:image/jpeg;base64,{encoded}", rgb.width, rgb.height)
    except Exception:
        return None


def _estimate_tokens(text: str) -> int:
    cjk = sum(1 for ch in text if ord(ch) > 127)
    ascii_len = len(text) - cjk
    return max(0, int(round(cjk * 0.8 + ascii_len * 0.3)))


def _select_scope_blocks(
    project: ScriptProject,
    active_block_id: Optional[str],
    scope: str,
    pinned_scene_id: Optional[str] = None,
    lang: str = "zh",
) -> Tuple[str, str, str, str, List[ScriptBlock], Optional[str]]:
    """Return (eff_scope, badge_text, detail_text, scene_label, blocks, highlight_id)."""
    blocks = project.blocks
    if scope == "none" or not blocks:
        if lang == "zh":
            return ("none", "不附剧本", "纯自由对话", "", [], None)
        if lang == "ja":
            return ("none", "台本なし", "フリーチャット", "", [], None)
        return ("none", "No Context", "Free chat only", "", [], None)

    if scope == "full":
        scenes_cnt = sum(1 for b in blocks if b.type == "scene")
        if lang == "zh":
            return ("full", "整部剧本", f"共 {scenes_cnt} 场 · {len(blocks)} 条", "", list(blocks), None)
        if lang == "ja":
            return ("full", "台本全体", f"{scenes_cnt} シーン · {len(blocks)} 件", "", list(blocks), None)
        return ("full", "Full Script", f"{scenes_cnt} scenes · {len(blocks)} blocks", "", list(blocks), None)

    if scope == "block" and active_block_id:
        idx = next((i for i, b in enumerate(blocks) if b.id == active_block_id), -1)
        if idx >= 0:
            start = max(0, idx - 1)
            end = min(len(blocks), idx + 2)
            _snum, _scode, _stitle, s_label, _ = _locate_scene_slice(blocks, active_block_id, lang=lang)
            preview = describe_active_block(project, active_block_id, lang)
            badge = "选中块" if lang == "zh" else ("選択中" if lang == "ja" else "Block")
            return ("block", badge, preview, s_label, blocks[start:end], active_block_id)

    if scope == "pin_scene" and pinned_scene_id:
        has_pin = any(b.type == "scene" and b.id == pinned_scene_id for b in blocks)
        if has_pin:
            _snum, code, title, s_label, slice_blocks = _locate_scene_slice(
                blocks, active_block_id, pinned_scene_id=pinned_scene_id, lang=lang
            )
            badge = f"已选 {code}" if lang == "zh" else (f"選択 {code}" if lang == "ja" else code)
            return ("pin_scene", badge, title, s_label, slice_blocks, None)

    _snum, code, title, s_label, slice_blocks = _locate_scene_slice(
        blocks, active_block_id, lang=lang
    )
    badge = f"跟随 {code}" if lang == "zh" else (f"自動 {code}" if lang == "ja" else f"Auto {code}")
    return ("scene", badge, title, s_label, slice_blocks, None)


@dataclass
class ImageCandidates:
    scene_char_ids: List[str] = field(default_factory=list)
    all_chars: List[Tuple[CharacterAsset, Path]] = field(default_factory=list)
    comp_blocks: List[Tuple[int, ScriptBlock, str]] = field(default_factory=list)


def list_project_image_candidates(
    project: ScriptProject,
    storage: Optional[StorageManager],
    active_block_id: Optional[str],
    scope: str = "scene",
    pinned_scene_id: Optional[str] = None,
    lang: str = "zh",
) -> ImageCandidates:
    """List available character reference images and optional composition blueprints."""
    _eff_scope, _badge, _detail, _scene_label, slice_blocks, _hl = _select_scope_blocks(
        project, active_block_id, scope, pinned_scene_id, lang
    )
    all_chars: List[Tuple[CharacterAsset, Path]] = []
    valid_char_ids: set[str] = set()
    for ch in project.characters:
        src = _resolve_char_source_path(storage, project.id, ch)
        if src is not None:
            all_chars.append((ch, src))
            valid_char_ids.add(ch.id)

    scene_char_ids: List[str] = []
    if slice_blocks:
        for ch in _collect_scope_characters(project, slice_blocks):
            if ch.id in valid_char_ids and ch.id not in scene_char_ids:
                scene_char_ids.append(ch.id)

    slice_ids = {b.id for b in slice_blocks}
    scope_comps: List[Tuple[int, ScriptBlock, str]] = []
    other_comps: List[Tuple[int, ScriptBlock, str]] = []
    for row_num, blk in enumerate(project.blocks, start=1):
        if blk.type not in ("camera", "composition") or not blk.composition_spec:
            continue
        summary = format_composition_summary(blk.composition_spec, project, lang)
        entry = (row_num, blk, summary)
        if blk.id in slice_ids:
            scope_comps.append(entry)
        else:
            other_comps.append(entry)

    return ImageCandidates(
        scene_char_ids=scene_char_ids,
        all_chars=all_chars,
        comp_blocks=scope_comps + other_comps,
    )


def summarize_context_preview(
    project: ScriptProject,
    storage: Optional[StorageManager],
    active_block_id: Optional[str],
    scope: str = "scene",
    pinned_scene_id: Optional[str] = None,
    lang: str = "zh",
) -> ScriptContextBundle:
    """Fast lightweight context summary without base64 image encoding."""
    eff_scope, badge_text, detail_text, scene_label, slice_blocks, highlight_id = (
        _select_scope_blocks(project, active_block_id, scope, pinned_scene_id, lang)
    )
    if eff_scope == "none" or not slice_blocks:
        return ScriptContextBundle(
            scope="none",
            scope_label=badge_text,
            text_context="",
            char_count=0,
            approx_tokens=0,
            scene_label="",
            candidate_image_count=0,
            badge_text=badge_text,
            detail_text=detail_text,
        )

    scene_num_map = {}
    s_counter = 0
    for b in project.blocks:
        if b.type == "scene":
            s_counter += 1
            scene_num_map[b.id] = s_counter

    lines = []
    for row_idx, b in enumerate(slice_blocks, start=1):
        ln = f"{row_idx}. {_serialize_block(b, project, scene_num_map, lang)}"
        if highlight_id and b.id == highlight_id:
            ln = f">>> {ln}   [当前选中]"
        lines.append(ln)
    body_text = "\n".join(lines)

    chars = _collect_scope_characters(project, slice_blocks)
    char_img_count = sum(
        1 for c in chars[:8] if _resolve_char_source_path(storage, project.id, c) is not None
    )
    # Candidate count reflects ONLY character reference images (blueprints are off by default).
    img_count = char_img_count

    scope_label = f"{badge_text} · {detail_text}" if detail_text else badge_text
    return ScriptContextBundle(
        scope=eff_scope,
        scope_label=scope_label,
        text_context=body_text,
        attached_images=[],
        char_count=len(body_text),
        approx_tokens=_estimate_tokens(body_text),
        scene_label=scene_label,
        candidate_image_count=img_count,
        badge_text=badge_text,
        detail_text=detail_text,
    )


def build_script_context(
    project: ScriptProject,
    storage: Optional[StorageManager],
    active_block_id: Optional[str],
    scope: str = "scene",
    pinned_scene_id: Optional[str] = None,
    include_images: bool = False,
    max_images: int = 8,
    max_image_edge: int = 768,
    lang: str = "zh",
    selected_image_refs: Optional[List[str]] = None,
) -> ScriptContextBundle:
    """Build complete text context and optional ordered base64 JPEG reference images."""
    eff_scope, badge_text, detail_text, scene_label, slice_blocks, highlight_id = (
        _select_scope_blocks(project, active_block_id, scope, pinned_scene_id, lang)
    )
    if eff_scope == "none" or not slice_blocks:
        return ScriptContextBundle(
            scope="none",
            scope_label=badge_text,
            text_context="",
            attached_images=[],
            char_count=0,
            approx_tokens=0,
            scene_label="",
            candidate_image_count=0,
            badge_text=badge_text,
            detail_text=detail_text,
        )

    scene_num_map = {}
    s_counter = 0
    for b in project.blocks:
        if b.type == "scene":
            s_counter += 1
            scene_num_map[b.id] = s_counter

    chars = _collect_scope_characters(project, slice_blocks)
    attached_images: List[AttachedCharImage] = []
    ref_lines: List[str] = []
    char_image_index: Dict[str, int] = {}

    if include_images:
        img_idx = 0
        block_row_map = {b.id: (i + 1, b) for i, b in enumerate(project.blocks)}
        cmap = {c.id: c for c in project.characters}

        def _attach_char(char: CharacterAsset) -> None:
            nonlocal img_idx
            if img_idx >= max_images:
                return
            src_path = _resolve_char_source_path(storage, project.id, char)
            if src_path is None:
                return
            encoded = _encode_image_to_data_url(src_path, max_edge=max_image_edge)
            if encoded is None:
                return
            data_url, w, h = encoded
            img_idx += 1
            char_image_index[char.id] = img_idx
            attached_images.append(
                AttachedCharImage(
                    index=img_idx,
                    char_id=char.id,
                    char_name=char.name or char.alias or f"Character {img_idx}",
                    source_path=src_path,
                    data_url=data_url,
                    width=w,
                    height=h,
                    kind="character",
                )
            )
            alias_str = f"（简称：{char.alias}）" if char.alias else ""
            if lang == "en":
                alias_en = f" (alias: {char.alias})" if char.alias else ""
                ref_lines.append(
                    f"- <Picture {img_idx}>: {char.name}{alias_en} (Character reference sheet, file `{src_path.name}`)"
                )
            elif lang == "ja":
                alias_ja = f"（略称：{char.alias}）" if char.alias else ""
                ref_lines.append(
                    f"- <Picture {img_idx}>：{char.name}{alias_ja}（キャラ参照画像・ファイル `{src_path.name}`）"
                )
            else:
                ref_lines.append(
                    f"- <图片{img_idx}> / <Picture {img_idx}>：{char.name}{alias_str}（角色参考图，文件 `{src_path.name}`）"
                )

        def _attach_comp(block_id: str) -> None:
            nonlocal img_idx
            if img_idx >= max_images:
                return
            hit = block_row_map.get(block_id)
            if hit is None:
                return
            row_num, cb = hit
            if cb.type not in ("camera", "composition") or not cb.composition_spec:
                return
            from ui.widgets.composition_renderer import render_composition_to_data_url

            def _resolve_for_comp(ch: CharacterAsset) -> Optional[Path]:
                if storage is None or not ch.image_rel_path:
                    return None
                return storage.resolve_asset_path(project.id, ch.image_rel_path)

            rendered = render_composition_to_data_url(
                cb.composition_spec or {},
                cmap,
                _resolve_for_comp,
                max_edge=max(768, max_image_edge),
                lang=lang,
            )
            if rendered is None:
                return
            data_url, rw, rh = rendered
            img_idx += 1
            if lang == "en":
                kind_lbl = "Composition" if cb.type == "composition" else "Camera"
            elif lang == "ja":
                kind_lbl = "構図" if cb.type == "composition" else "カメラ"
            else:
                kind_lbl = "构图" if cb.type == "composition" else "镜头"
            summary = format_composition_summary(cb.composition_spec, project, lang)
            attached_images.append(
                AttachedCharImage(
                    index=img_idx,
                    char_id="",
                    char_name=f"#{row_num} {kind_lbl}",
                    source_path=None,
                    data_url=data_url,
                    width=rw,
                    height=rh,
                    kind="composition",
                )
            )
            if lang == "en":
                ref_lines.append(
                    f"- <Picture {img_idx}>: [SCHEMATIC LAYOUT ONLY — NOT a video/image generator input] "
                    f"#{row_num} {kind_lbl} · {summary} "
                    f"(NEVER reference <Picture {img_idx}> in prompts or retention_analysis)"
                )
            elif lang == "ja":
                ref_lines.append(
                    f"- <Picture {img_idx}>：【構図配置メモのみ・動画/画像生成の入力参照ではない】"
                    f"#{row_num} {kind_lbl} · {summary} "
                    f"（プロンプトや retention_analysis に <Picture {img_idx}> を書かないこと）"
                )
            else:
                ref_lines.append(
                    f"- <图片{img_idx}> / <Picture {img_idx}>：【仅构图排布示意，非视频/生图输入参考图】"
                    f"#{row_num} {kind_lbl} · {summary} "
                    f"（严禁将 <Picture {img_idx}> 写入提示词或 retention_analysis）"
                )

        if selected_image_refs is not None:
            for ref in selected_image_refs:
                if img_idx >= max_images:
                    break
                if ref.startswith("char:"):
                    char = cmap.get(ref[5:])
                    if char is not None:
                        _attach_char(char)
                elif ref.startswith("comp:"):
                    _attach_comp(ref[5:])
        else:
            # Legacy fallback: attach ONLY character reference sheets (never auto-attach blueprints).
            for char in chars:
                if img_idx >= max_images:
                    break
                _attach_char(char)

    header_parts = [f"【剧本标题】{project.title}"]
    if chars:
        cast_desc = "、".join(
            f"{c.name}({c.alias})" if c.alias else c.name for c in chars
        )
        header_parts.append(f"【涉及角色】{cast_desc}")
    if ref_lines:
        if lang == "en":
            ref_lines.append(
                "- NOTE 1: Strictly obey the exact user-specified numbering above (#1 = <Picture 1>, #2 = <Picture 2>, ...)."
            )
            ref_lines.append(
                "- NOTE 2: Character names/aliases above are ONLY for script comprehension. "
                "When writing image/video generation prompts, NEVER include custom character names; "
                "refer to them by objective appearance/pronouns + `<Picture N>` (e.g. `the young woman from <Picture 1>`)."
            )
            ref_lines.append(
                "- NOTE 3: NEVER treat text `可视化构图[...]` or schematic composition diagrams as `<Picture N>` or `weak_reference` inputs inside prompts or `retention_analysis`."
            )
        elif lang == "ja":
            ref_lines.append(
                "- 注意1：上記のユーザー指定番号（#1 = <Picture 1>、#2 = <Picture 2>...）を厳守してください。"
            )
            ref_lines.append(
                "- 注意2：上記のキャラ名・略称は台本理解専用です。画像・動画生成プロンプト内にはキャラ名を絶対に入れず、"
                "外見・代名詞 + `<Picture N>` で参照してください（例：`the young woman from <Picture 1>`）。"
            )
            ref_lines.append(
                "- 注意3：テキストの `可视化构图[...]` や構図配置メモ画像をプロンプトや `retention_analysis` の `<Picture N>` / `weak_reference` 入力として絶対に扱わないでください。"
            )
        else:
            ref_lines.append(
                "- 重要提示 1：请严格遵守用户指定的图片编号顺序（#1 对应 `<Picture 1>`，#2 对应 `<Picture 2>`，以此类推）。"
            )
            ref_lines.append(
                "- 重要提示 2：以上角色名/简称仅用于理解剧本。编写任何生图/生视频提示词时，严禁把角色名写入提示词正文"
                "（模型不识别自定义名字且会分散注意力）；请一律改用外貌特征/代词 + `<Picture N>` / `<图片N>` 指代"
                "（例如：用 `the young woman from <Picture 1>`，不要写 `雾宁 from <Picture 1>`）。"
            )
            ref_lines.append(
                "- 重要提示 3：严禁把文字版 `可视化构图[...]` 或构图示意图当成视频/生图输入参考图写进提示词或 `retention_analysis`（如 `weak_reference`）。"
            )
        header_parts.append("【参考素材对应关系】\n" + "\n".join(ref_lines))

    script_lines = []
    for row_idx, b in enumerate(slice_blocks, start=1):
        ln = f"{row_idx}. {_serialize_block(b, project, scene_num_map, lang, char_image_index=char_image_index)}"
        if highlight_id and b.id == highlight_id:
            ln = f">>> {ln}   [当前选中]"
        script_lines.append(ln)

    scope_desc = {
        "full": "整部剧本",
        "block": "选中片段（含前后各 1 条上下文）",
        "pin_scene": f"指定场景 {scene_label}".strip(),
        "scene": f"当前场景 {scene_label}".strip(),
    }.get(eff_scope, "当前场景")
    header_parts.append(f"【剧本内容 · {scope_desc}】\n" + "\n".join(script_lines))

    full_text = "\n\n".join(header_parts)
    scope_label = f"{badge_text} · {detail_text}" if detail_text else badge_text
    return ScriptContextBundle(
        scope=eff_scope,
        scope_label=scope_label,
        text_context=full_text,
        attached_images=attached_images,
        char_count=len(full_text),
        approx_tokens=_estimate_tokens(full_text),
        scene_label=scene_label,
        candidate_image_count=len(attached_images),
        badge_text=badge_text,
        detail_text=detail_text,
    )
