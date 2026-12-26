"""Storyboard Overview Dialog & high-resolution Storyboard Sheet PNG exporter."""

from __future__ import annotations

import csv
import math
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QFontMetrics,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.composition import (
    analyze_shot_metrics,
    camera_motion_label,
    extract_spec_character_ids,
    lighting_label,
    normalize_spec,
    shot_size_label,
)
from core.exporter import resolve_inline_refs
from core.i18n import camera_tag_label, composition_tag_label, i18n, tr
from core.models import CharacterAsset, ScriptBlock, ScriptProject
from core.storage import sanitize_filename_stem
from ui.icons import get_icon
from ui.theme import theme_manager
from ui.widgets.composition_renderer import paint_composition, render_composition_qimage
from ui.widgets.custom_dialogs import (
    BaseStyledDialog,
    StyledChoiceDialog,
    StyledMessageDialog,
)
from ui.widgets.persistent_popup import StyledDropdownButton


def _fmt_dur(sec: float) -> str:
    val = float(sec or 0.0)
    if val <= 0.0:
        return ""
    return f"{int(round(val))}s" if abs(val - round(val)) < 1e-4 else f"{val:.1f}s"


def _make_font(px: float, bold: bool = False) -> QFont:
    f = QFont()
    f.setFamilies(["Microsoft YaHei UI", "Yu Gothic UI", "Segoe UI", "PingFang SC"])
    f.setPixelSize(max(9, int(round(px))))
    f.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
    return f


def _group_shots_by_scene(project: ScriptProject, lang: str) -> List[Dict[str, Any]]:
    groups: List[Dict[str, Any]] = []
    cur_group: Optional[Dict[str, Any]] = None
    scene_num = 0
    cmap = {c.id: c for c in project.characters}

    def _ensure_group(scene_blk: Optional[ScriptBlock]) -> Dict[str, Any]:
        nonlocal scene_num
        if scene_blk is not None:
            scene_num += 1
            loc = (scene_blk.scene_location or "").strip()
            tm = (scene_blk.scene_time or "").strip()
            title_parts = [p for p in (loc, tm) if p]
            title = " · ".join(title_parts) if title_parts else tr("block.scene")
            grp: Dict[str, Any] = {
                "scene_id": scene_blk.id,
                "scene_code": f"S{scene_num:02d}",
                "scene_title": title,
                "shots": [],
                "total_dur": 0.0,
            }
        else:
            grp = {
                "scene_id": "__pre__",
                "scene_code": "S00",
                "scene_title": tr("storyboard.scene_all"),
                "shots": [],
                "total_dur": 0.0,
            }
        groups.append(grp)
        return grp

    blocks = project.blocks
    i = 0
    while i < len(blocks):
        blk = blocks[i]
        if blk.type == "scene":
            cur_group = _ensure_group(blk)
            i += 1
            continue
        if blk.type in ("camera", "composition"):
            if cur_group is None:
                cur_group = _ensure_group(None)
            shot_idx = len(cur_group["shots"]) + 1
            shot_code = f"{cur_group['scene_code']}-{shot_idx:02d}"
            caption_lines: List[str] = []
            attached_notes: List[str] = []
            attached_char_ids: List[str] = []
            own_txt = resolve_inline_refs((blk.content or "").strip(), project, lang)
            if own_txt:
                caption_lines.append(own_txt)
            for ref_id in re.findall(r"\[\[ref:([A-Za-z0-9_-]+)\]\]", blk.content or ""):
                if ref_id not in attached_char_ids:
                    attached_char_ids.append(ref_id)
            # Collect immediate following dialogue/action/body until next shot/scene (max 2 lines)
            j = i + 1
            while j < len(blocks):
                nb = blocks[j]
                if nb.type in ("scene", "camera", "composition"):
                    break
                if nb.type == "dialogue" and nb.character_id and nb.character_id not in attached_char_ids:
                    attached_char_ids.append(nb.character_id)
                for ref_id in re.findall(r"\[\[ref:([A-Za-z0-9_-]+)\]\]", nb.content or ""):
                    if ref_id not in attached_char_ids:
                        attached_char_ids.append(ref_id)
                nt = resolve_inline_refs((nb.content or "").strip(), project, lang)
                if nt:
                    if nb.type == "dialogue":
                        ch = cmap.get(nb.character_id) if nb.character_id else None
                        sp = ch.name if ch is not None else tr("block.unassigned")
                        emo = f"（{nb.emotion.strip()}）" if (nb.emotion or "").strip() else ""
                        line_txt = f"{sp}{emo}：{nt}"
                    else:
                        line_txt = nt
                    attached_notes.append(line_txt)
                    if len(caption_lines) < 3:
                        caption_lines.append(line_txt)
                j += 1
            dur = float(blk.duration_sec or 0.0)
            cur_group["shots"].append(
                {
                    "block_id": blk.id,
                    "block_idx_1based": i + 1,
                    "shot_code": shot_code,
                    "block": blk,
                    "caption": "\n".join(caption_lines),
                    "own_text": own_txt,
                    "attached_notes": " | ".join(attached_notes),
                    "attached_char_ids": attached_char_ids,
                    "duration_sec": dur,
                }
            )
            cur_group["total_dur"] += dur
        i += 1

    return [g for g in groups if g["shots"]]


def _shot_meta_text(blk: ScriptBlock, lang: str) -> str:
    parts: List[str] = []
    if blk.composition_spec:
        spec = normalize_spec(blk.composition_spec, blk.composition_tag)
        m = analyze_shot_metrics(spec)
        parts.append(f"{m['focal_mm']}mm")
        parts.append(shot_size_label(m["primary_shot_size"], lang))
        if spec["camera_motion"] != "static":
            parts.append(camera_motion_label(spec["camera_motion"], lang))
        if spec["lighting"] != "front":
            parts.append(lighting_label(spec["lighting"], lang))
    else:
        if blk.type == "camera":
            parts.append(camera_tag_label(blk.camera_tag))
        else:
            parts.append(composition_tag_label(blk.composition_tag))
    return " · ".join([p for p in parts if p])


def _render_no_3d_placeholder(
    painter: QPainter,
    rect: QRectF,
    label_text: str,
    is_dark: bool,
) -> None:
    bg = QColor("#1D222B" if is_dark else "#E8ECF1")
    fg = QColor("#7B889C" if is_dark else "#7D8896")
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setBrush(bg)
    painter.setPen(QPen(QColor(255, 255, 255, 28) if is_dark else QColor(0, 0, 0, 26), 1.0))
    painter.drawRoundedRect(rect, 6.0, 6.0)
    # Minimal thirds cross
    painter.setPen(QPen(QColor(fg.red(), fg.green(), fg.blue(), 70), 0.9, Qt.PenStyle.DashLine))
    for frac in (1.0 / 3.0, 2.0 / 3.0):
        x = rect.x() + rect.width() * frac
        y = rect.y() + rect.height() * frac
        painter.drawLine(QPointF(x, rect.y() + 6), QPointF(x, rect.bottom() - 6))
        painter.drawLine(QPointF(rect.x() + 6, y), QPointF(rect.right() - 6, y))
    painter.setFont(_make_font(max(10.0, rect.height() * 0.11), bold=False))
    painter.setPen(fg)
    painter.drawText(rect.adjusted(8, 8, -8, -8), Qt.AlignmentFlag.AlignCenter, label_text)
    painter.restore()


def _wrap_lines(text: str, fm: QFontMetrics, max_width: int, max_lines: int = 3) -> List[str]:
    if not text:
        return []
    out: List[str] = []
    for para in text.split("\n"):
        if not para:
            continue
        cur = ""
        for ci, ch in enumerate(para):
            cand = cur + ch
            if fm.horizontalAdvance(cand) <= max_width or not cur:
                cur = cand
            else:
                out.append(cur)
                if len(out) >= max_lines:
                    out[-1] = fm.elidedText(out[-1] + para[ci:], Qt.TextElideMode.ElideRight, max_width)
                    return out
                cur = ch
        if cur:
            out.append(cur)
            if len(out) >= max_lines:
                return out
    return out[:max_lines]


def render_storyboard_sheet_qimage(
    project: ScriptProject,
    resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    scene_block_id: Optional[str] = None,
    cols: int = 3,
    include_captions: bool = True,
    lang: str = "zh",
    is_dark: bool = False,
    sheet_width: int = 2400,
) -> QImage:
    """Render a print-ready high-resolution storyboard contact sheet PNG."""
    all_groups = _group_shots_by_scene(project, lang)
    groups = [
        g for g in all_groups
        if not scene_block_id or scene_block_id == "__all__" or g["scene_id"] == scene_block_id
    ]
    safe_cols = 4 if cols == 4 else 3
    cmap = {c.id: c for c in project.characters}

    pad = 48
    gap = 26
    card_pad = 16
    hdr_h = 112
    scene_hdr_h = 56
    scene_gap = 36
    card_w = (sheet_width - pad * 2 - gap * (safe_cols - 1)) / safe_cols
    img_w = card_w - card_pad * 2
    img_h = img_w * (9.0 / 16.0)
    meta_h = 34
    cap_h = 84 if include_captions else 10
    card_h = card_pad + img_h + 10 + meta_h + cap_h + card_pad * 0.6

    total_h = pad + hdr_h
    if not groups:
        total_h += 220
    else:
        for gi, g in enumerate(groups):
            rows = int(math.ceil(len(g["shots"]) / safe_cols))
            total_h += scene_hdr_h + rows * card_h + max(0, rows - 1) * gap
            if gi < len(groups) - 1:
                total_h += scene_gap
    total_h += pad

    sheet = QImage(int(sheet_width), int(math.ceil(total_h)), QImage.Format.Format_ARGB32_Premultiplied)
    bg_col = QColor("#15181E" if is_dark else "#F6F5F0")
    card_bg = QColor("#20242C" if is_dark else "#FFFFFF")
    border_col = QColor("#323845" if is_dark else "#DDDAD0")
    fg_main = QColor("#E8ECF2" if is_dark else "#1F2329")
    fg_sub = QColor("#98A4B5" if is_dark else "#5E6673")
    accent = QColor("#2E8B7A")

    sheet.fill(bg_col)
    painter = QPainter(sheet)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    # Header banner
    painter.setFont(_make_font(34, bold=True))
    painter.setPen(fg_main)
    title_str = project.title or tr("app.untitled")
    painter.drawText(QRectF(pad, pad, sheet_width - pad * 2, 48), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, title_str)

    total_shots = sum(len(g["shots"]) for g in groups)
    total_dur = sum(float(g["total_dur"]) for g in groups)
    sub_bits = [
        tr("storyboard.title"),
        tr("storyboard.scene_meta_dur", shots=total_shots, dur=_fmt_dur(total_dur))
        if total_dur > 0.0
        else tr("storyboard.scene_meta", shots=total_shots),
        datetime.now().strftime("%Y-%m-%d"),
    ]
    painter.setFont(_make_font(18, bold=False))
    painter.setPen(fg_sub)
    painter.drawText(QRectF(pad, pad + 52, sheet_width - pad * 2, 30), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "  ·  ".join(sub_bits))
    painter.setPen(QPen(border_col, 2.0))
    painter.drawLine(QPointF(pad, pad + hdr_h - 14), QPointF(sheet_width - pad, pad + hdr_h - 14))

    y = float(pad + hdr_h)
    if not groups:
        painter.setFont(_make_font(22))
        painter.setPen(fg_sub)
        painter.drawText(QRectF(pad, y + 60, sheet_width - pad * 2, 60), Qt.AlignmentFlag.AlignCenter, tr("storyboard.empty"))
        painter.end()
        return sheet

    meta_font = _make_font(15, bold=True)
    cap_font = _make_font(14, bold=False)
    cap_fm = QFontMetrics(cap_font)

    for gi, g in enumerate(groups):
        # Scene header
        painter.setBrush(accent)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(pad, y + 8, 6, 30), 3, 3)

        painter.setFont(_make_font(23, bold=True))
        painter.setPen(fg_main)
        scene_lbl = f"{g['scene_code']}  {g['scene_title']}"
        painter.drawText(QRectF(pad + 18, y + 2, sheet_width - pad * 2 - 260, 42), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, scene_lbl)

        sc_dur = float(g["total_dur"])
        sc_meta = (
            tr("storyboard.scene_meta_dur", shots=len(g["shots"]), dur=_fmt_dur(sc_dur))
            if sc_dur > 0.0
            else tr("storyboard.scene_meta", shots=len(g["shots"]))
        )
        painter.setFont(_make_font(17, bold=False))
        painter.setPen(fg_sub)
        painter.drawText(QRectF(sheet_width - pad - 260, y + 2, 260, 42), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, sc_meta)
        y += scene_hdr_h

        for idx, sh in enumerate(g["shots"]):
            r = idx // safe_cols
            c = idx % safe_cols
            cx = pad + c * (card_w + gap)
            cy = y + r * (card_h + gap)
            crect = QRectF(cx, cy, card_w, card_h)
            painter.setBrush(card_bg)
            painter.setPen(QPen(border_col, 1.5))
            painter.drawRoundedRect(crect, 12.0, 12.0)

            img_rect = QRectF(cx + card_pad, cy + card_pad, img_w, img_h)
            blk: ScriptBlock = sh["block"]
            if blk.composition_spec:
                paint_composition(
                    painter,
                    img_rect,
                    blk.composition_spec,
                    cmap,
                    resolve_image_path,
                    show_labels=True,
                    dpr=1.0,
                    lang=lang,
                    is_dark=is_dark,
                )
            else:
                _render_no_3d_placeholder(painter, img_rect, tr("storyboard.no_3d_hint"), is_dark)

            # Shot badge + duration pill + metadata
            my = img_rect.bottom() + 10.0
            painter.setFont(meta_font)
            badge_w = QFontMetrics(meta_font).horizontalAdvance(sh["shot_code"]) + 18
            brect = QRectF(cx + card_pad, my, badge_w, 26)
            painter.setBrush(QColor(46, 139, 122, 42 if is_dark else 26))
            painter.setPen(QPen(accent, 1.1))
            painter.drawRoundedRect(brect, 6, 6)
            painter.setPen(accent)
            painter.drawText(brect, Qt.AlignmentFlag.AlignCenter, sh["shot_code"])

            right_edge = cx + card_w - card_pad
            dur_str = _fmt_dur(sh["duration_sec"])
            if dur_str:
                dw = QFontMetrics(meta_font).horizontalAdvance(dur_str) + 16
                drect = QRectF(right_edge - dw, my, dw, 26)
                painter.setBrush(QColor("#2A303C" if is_dark else "#EFECE4"))
                painter.setPen(QPen(border_col, 1.0))
                painter.drawRoundedRect(drect, 6, 6)
                painter.setPen(fg_main)
                painter.drawText(drect, Qt.AlignmentFlag.AlignCenter, dur_str)
                right_edge = drect.left() - 8.0

            meta_txt = _shot_meta_text(blk, lang)
            mrect = QRectF(brect.right() + 10.0, my, max(20.0, right_edge - brect.right() - 10.0), 26)
            painter.setPen(fg_sub)
            painter.drawText(
                mrect,
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                QFontMetrics(meta_font).elidedText(meta_txt, Qt.TextElideMode.ElideRight, int(mrect.width())),
            )

            if include_captions and sh["caption"]:
                painter.setFont(cap_font)
                painter.setPen(fg_main)
                lines = _wrap_lines(sh["caption"], cap_fm, int(img_w), max_lines=3)
                ly = my + meta_h
                for line in lines:
                    painter.drawText(QRectF(cx + card_pad, ly, img_w, 22), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, line)
                    ly += 22.0

        rows = int(math.ceil(len(g["shots"]) / safe_cols))
        y += rows * card_h + max(0, rows - 1) * gap
        if gi < len(groups) - 1:
            y += scene_gap

    painter.end()
    return sheet


def _shot_sequence_filename(shot: Dict[str, Any], lang: str) -> str:
    blk: ScriptBlock = shot["block"]
    parts: List[str] = [str(shot["shot_code"])]
    if blk.composition_spec:
        spec = normalize_spec(blk.composition_spec, blk.composition_tag)
        m = analyze_shot_metrics(spec)
        parts.append(shot_size_label(m["primary_shot_size"], lang))
        if spec["camera_motion"] != "static":
            parts.append(camera_motion_label(spec["camera_motion"], lang))
    else:
        tag_lbl = (
            camera_tag_label(blk.camera_tag)
            if blk.type == "camera"
            else composition_tag_label(blk.composition_tag)
        )
        if tag_lbl:
            parts.append(tag_lbl)
    raw_stem = "_".join(p for p in parts if p)
    return f"{sanitize_filename_stem(raw_stem)}.png"


def _render_shot_frame_qimage(
    shot: Dict[str, Any],
    characters_map: Dict[str, CharacterAsset],
    resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    width: int = 1280,
    lang: str = "zh",
    is_dark: bool = False,
) -> QImage:
    blk: ScriptBlock = shot["block"]
    if blk.composition_spec:
        norm = normalize_spec(blk.composition_spec, blk.composition_tag)
        return render_composition_qimage(
            norm,
            characters_map,
            resolve_image_path,
            width=width,
            show_labels=False,
            lang=lang,
        )
    w = max(320, int(width))
    h = max(180, int(round(w * 9.0 / 16.0)))
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor("#1D222B" if is_dark else "#E8ECF1"))
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    tag_lbl = _shot_meta_text(blk, lang)
    placeholder_txt = f"{shot['shot_code']} · {tag_lbl}" if tag_lbl else str(shot["shot_code"])
    _render_no_3d_placeholder(painter, QRectF(0, 0, w, h), placeholder_txt, is_dark)
    painter.end()
    return img


def export_storyboard_sequence_pngs(
    project: ScriptProject,
    resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    out_dir: Path,
    scene_block_id: str = "__all__",
    width: int = 1280,
    lang: str = "zh",
    is_dark: bool = False,
) -> Tuple[int, Path]:
    groups = [
        g for g in _group_shots_by_scene(project, lang)
        if scene_block_id == "__all__" or g["scene_id"] == scene_block_id
    ]
    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    cmap = {c.id: c for c in project.characters}
    count = 0
    for grp in groups:
        for shot in grp["shots"]:
            img = _render_shot_frame_qimage(
                shot, cmap, resolve_image_path, width=width, lang=lang, is_dark=is_dark
            )
            fname = _shot_sequence_filename(shot, lang)
            out_file = target_dir / fname
            if not img.save(str(out_file), "PNG"):
                raise OSError(f"Failed to save frame PNG: {out_file}")
            count += 1
    return (count, target_dir)


def export_storyboard_csv(
    project: ScriptProject,
    out_path: Path,
    scene_block_id: str = "__all__",
    lang: str = "zh",
) -> int:
    groups = [
        g for g in _group_shots_by_scene(project, lang)
        if scene_block_id == "__all__" or g["scene_id"] == scene_block_id
    ]
    cmap = {c.id: c for c in project.characters}
    headers = [
        tr("storyboard.csv_col_scene_code"),
        tr("storyboard.csv_col_scene_title"),
        tr("storyboard.csv_col_shot_code"),
        tr("storyboard.csv_col_type"),
        tr("storyboard.csv_col_shot_size"),
        tr("storyboard.csv_col_focal"),
        tr("storyboard.csv_col_motion"),
        tr("storyboard.csv_col_lighting"),
        tr("storyboard.csv_col_duration"),
        tr("storyboard.csv_col_chars"),
        tr("storyboard.csv_col_desc"),
        tr("storyboard.csv_col_notes"),
        tr("storyboard.csv_col_file"),
    ]
    rows: List[List[str]] = []
    for grp in groups:
        for shot in grp["shots"]:
            blk: ScriptBlock = shot["block"]
            char_ids: List[str] = []
            if blk.composition_spec:
                spec = normalize_spec(blk.composition_spec, blk.composition_tag)
                m = analyze_shot_metrics(spec)
                ss_txt = shot_size_label(m["primary_shot_size"], lang)
                focal_txt = f"{m['focal_mm']}mm"
                motion_txt = camera_motion_label(spec["camera_motion"], lang)
                light_txt = lighting_label(spec["lighting"], lang)
                for cid in extract_spec_character_ids(spec):
                    if cid not in char_ids:
                        char_ids.append(cid)
            else:
                ss_txt = (
                    camera_tag_label(blk.camera_tag)
                    if blk.type == "camera"
                    else composition_tag_label(blk.composition_tag)
                )
                focal_txt = ""
                motion_txt = ""
                light_txt = ""
            for cid in shot.get("attached_char_ids", []):
                if cid not in char_ids:
                    char_ids.append(cid)
            char_names = ", ".join(
                cmap[cid].name for cid in char_ids if cid in cmap and cmap[cid].name
            )
            dur_val = float(shot["duration_sec"] or 0.0)
            dur_txt = (
                f"{int(round(dur_val))}"
                if dur_val > 0.0 and abs(dur_val - round(dur_val)) < 1e-4
                else (f"{dur_val:.1f}" if dur_val > 0.0 else "")
            )
            type_lbl = tr(f"block.{blk.type}")
            rows.append(
                [
                    str(grp["scene_code"]),
                    str(grp["scene_title"]),
                    str(shot["shot_code"]),
                    type_lbl,
                    ss_txt,
                    focal_txt,
                    motion_txt,
                    light_txt,
                    dur_txt,
                    char_names,
                    str(shot.get("own_text", "")),
                    str(shot.get("attached_notes", "")),
                    _shot_sequence_filename(shot, lang),
                ]
            )

    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest.with_name(f"{dest.name}.tmp")
    with open(tmp_path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        writer.writerows(rows)
    os.replace(tmp_path, dest)
    return len(rows)


class _StoryboardPreviewCanvas(QWidget):
    """Paints a single crisp 16:9 shot preview inside a Storyboard card."""

    def __init__(
        self,
        block: ScriptBlock,
        cmap: Dict[str, CharacterAsset],
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
        cols: int = 3,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._block = block
        self._cmap = cmap
        self._resolve_image_path = resolve_image_path
        target_h = theme_manager.scaled(168, 134) if cols == 3 else theme_manager.scaled(128, 102)
        self.setFixedHeight(target_h)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        rect = QRectF(0, 0, self.width(), self.height())
        if self._block.composition_spec:
            paint_composition(
                painter,
                rect,
                self._block.composition_spec,
                self._cmap,
                self._resolve_image_path,
                show_labels=False,
                dpr=max(1.0, float(self.devicePixelRatioF())),
                lang=i18n.language,
                is_dark=(theme_manager.theme == "dark"),
            )
        else:
            _render_no_3d_placeholder(
                painter,
                rect,
                tr("storyboard.no_3d_hint"),
                is_dark=(theme_manager.theme == "dark"),
            )
        painter.end()


class _StoryboardShotCard(QFrame):
    """Interactive card for one shot inside StoryboardDialog."""

    jump_clicked = Signal(str)
    open_desk_clicked = Signal(str)

    def __init__(
        self,
        shot: Dict[str, Any],
        cmap: Dict[str, CharacterAsset],
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
        show_caption: bool,
        cols: int = 3,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.block_id = str(shot["block_id"])
        blk: ScriptBlock = shot["block"]
        self.setObjectName("StoryboardCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(tr("storyboard.jump_block"))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        preview = _StoryboardPreviewCanvas(blk, cmap, resolve_image_path, cols=cols, parent=self)
        lay.addWidget(preview)

        top_row = QHBoxLayout()
        top_row.setSpacing(5)
        badge = QLabel(shot["shot_code"], self)
        badge.setObjectName("StoryboardShotBadge")
        top_row.addWidget(badge, 0)

        meta_lbl = QLabel(_shot_meta_text(blk, i18n.language), self)
        meta_lbl.setObjectName("CompHintLabel")
        meta_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        top_row.addWidget(meta_lbl, 1)

        dur_str = _fmt_dur(shot["duration_sec"])
        if dur_str:
            dur_lbl = QLabel(dur_str, self)
            dur_lbl.setObjectName("CompSavedBadge")
            top_row.addWidget(dur_lbl, 0)
        lay.addLayout(top_row)

        if show_caption and shot["caption"]:
            raw_cap = shot["caption"].strip().replace("\n", " / ")
            if len(raw_cap) > 64:
                raw_cap = raw_cap[:63].rstrip() + "…"
            cap_lbl = QLabel(raw_cap, self)
            cap_lbl.setObjectName("CompSummaryLabel")
            cap_lbl.setWordWrap(True)
            cap_lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            lay.addWidget(cap_lbl)

        lay.addStretch(1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        desk_btn = QToolButton(self)
        desk_btn.setObjectName("CompMiniBtn")
        desk_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        desk_btn.setIconSize(QSize(11, 11))
        desk_btn.setIcon(get_icon("composition", theme_manager.palette.comp_tag_text, 11, self))
        desk_btn.setText(f" {tr('storyboard.open_desk')}")
        desk_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        desk_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        desk_btn.clicked.connect(lambda: self.open_desk_clicked.emit(self.block_id))
        btn_row.addWidget(desk_btn, 0)
        lay.addLayout(btn_row)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.jump_clicked.emit(self.block_id)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class StoryboardDialog(BaseStyledDialog):
    """Frameless Storyboard Overview grid grouped by scene with high-res PNG sheet export."""

    jump_to_block_requested = Signal(str)
    open_comp_desk_requested = Signal(str)

    def __init__(
        self,
        project: ScriptProject,
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(tr("storyboard.title"), parent)
        self._project = project
        self._resolve_image_path = resolve_image_path
        self._scene_filter: str = "__all__"
        self._cols: int = 3
        self._show_captions: bool = True

        self.resize(theme_manager.scaled(1080, 920), theme_manager.scaled(720, 620))
        self.setMinimumSize(820, 520)

        self._build_controls()
        self._rebuild_grid()

    def _build_controls(self) -> None:
        bar = QHBoxLayout()
        bar.setSpacing(8)

        self._scene_dd = StyledDropdownButton(self._body_widget, min_menu_width=220)
        self._scene_dd.addItem(tr("storyboard.scene_all"), "__all__")
        for g in _group_shots_by_scene(self._project, i18n.language):
            self._scene_dd.addItem(f"{g['scene_code']} · {g['scene_title']}", g["scene_id"])
        self._scene_dd.currentIndexChanged.connect(self._on_scene_changed)
        bar.addWidget(self._scene_dd, 0)

        col_track = QFrame(self._body_widget)
        col_track.setObjectName("CompTabTrack")
        cl = QHBoxLayout(col_track)
        cl.setContentsMargins(2, 2, 2, 2)
        cl.setSpacing(2)
        self._col_btns: Dict[int, QToolButton] = {}
        for n, key in ((3, "storyboard.cols_3"), (4, "storyboard.cols_4")):
            b = QToolButton(col_track)
            b.setObjectName("CompTabBtn")
            b.setText(tr(key))
            b.setCheckable(True)
            b.setChecked(n == self._cols)
            b.setMinimumHeight(theme_manager.scaled(24, 20))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _c=False, c_val=n: self._set_cols(c_val))
            cl.addWidget(b)
            self._col_btns[n] = b
        bar.addWidget(col_track, 0)

        self._cap_chk = QCheckBox(tr("storyboard.include_caption"), self._body_widget)
        self._cap_chk.setChecked(self._show_captions)
        self._cap_chk.toggled.connect(self._on_caption_toggled)
        bar.addWidget(self._cap_chk, 0)

        bar.addStretch(1)

        p = theme_manager.palette
        self._export_seq_btn = QPushButton(tr("storyboard.export_seq"), self._body_widget)
        self._export_seq_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._export_seq_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._export_seq_btn.setIcon(get_icon("image", p.text_primary, 14, self))
        self._export_seq_btn.clicked.connect(self._on_export_seq)
        bar.addWidget(self._export_seq_btn, 0)

        self._export_csv_btn = QPushButton(tr("storyboard.export_csv"), self._body_widget)
        self._export_csv_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._export_csv_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._export_csv_btn.setIcon(get_icon("file_text", p.text_primary, 14, self))
        self._export_csv_btn.clicked.connect(self._on_export_csv)
        bar.addWidget(self._export_csv_btn, 0)

        self._export_btn = QPushButton(tr("storyboard.export_png"), self._body_widget)
        self._export_btn.setObjectName("ExportButton")
        self._export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._export_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._export_btn.setIcon(get_icon("download", "#FFFFFF", 14, self))
        self._export_btn.clicked.connect(self._on_export_png)
        bar.addWidget(self._export_btn, 0)

        self.content_layout.addLayout(bar)

        self._scroll = QScrollArea(self._body_widget)
        self._scroll.setObjectName("TransparentScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._host = QWidget(self._scroll)
        self._host.setObjectName("TransparentHost")
        self._host_lay = QVBoxLayout(self._host)
        self._host_lay.setContentsMargins(2, 4, 6, 8)
        self._host_lay.setSpacing(14)
        self._scroll.setWidget(self._host)

        self.content_layout.addWidget(self._scroll, 1)

    def _on_scene_changed(self, _idx: int) -> None:
        val = self._scene_dd.currentData()
        self._scene_filter = str(val or "__all__")
        self._rebuild_grid()

    def _set_cols(self, cols: int) -> None:
        self._cols = cols
        for n, b in self._col_btns.items():
            b.setChecked(n == cols)
        self._rebuild_grid()

    def _on_caption_toggled(self, checked: bool) -> None:
        self._show_captions = bool(checked)
        self._rebuild_grid()

    def _rebuild_grid(self) -> None:
        while self._host_lay.count():
            item = self._host_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        groups = [
            g for g in _group_shots_by_scene(self._project, i18n.language)
            if self._scene_filter == "__all__" or g["scene_id"] == self._scene_filter
        ]
        has_shots = bool(groups)
        self._export_btn.setEnabled(has_shots)
        self._export_seq_btn.setEnabled(has_shots)
        self._export_csv_btn.setEnabled(has_shots)
        if not groups:
            empty = QLabel(tr("storyboard.empty"), self._host)
            empty.setObjectName("CompHintLabel")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setMinimumHeight(200)
            self._host_lay.addWidget(empty)
            self._host_lay.addStretch(1)
            return

        cmap = {c.id: c for c in self._project.characters}
        for g in groups:
            sec = QWidget(self._host)
            sec_lay = QVBoxLayout(sec)
            sec_lay.setContentsMargins(0, 0, 0, 0)
            sec_lay.setSpacing(8)

            hdr = QHBoxLayout()
            hdr.setSpacing(8)
            sc_lbl = QLabel(f"{g['scene_code']}  ·  {g['scene_title']}", sec)
            sc_lbl.setObjectName("StoryboardSceneHdr")
            hdr.addWidget(sc_lbl, 0)
            dur = float(g["total_dur"])
            meta_txt = (
                tr("storyboard.scene_meta_dur", shots=len(g["shots"]), dur=_fmt_dur(dur))
                if dur > 0.0
                else tr("storyboard.scene_meta", shots=len(g["shots"]))
            )
            meta_lbl = QLabel(meta_txt, sec)
            meta_lbl.setObjectName("CompHintLabel")
            hdr.addWidget(meta_lbl, 0)
            hdr.addStretch(1)
            sec_lay.addLayout(hdr)

            grid = QGridLayout()
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(10)
            grid.setVerticalSpacing(10)
            for c in range(self._cols):
                grid.setColumnStretch(c, 1)
            for idx, sh in enumerate(g["shots"]):
                card = _StoryboardShotCard(
                    sh, cmap, self._resolve_image_path, self._show_captions, cols=self._cols, parent=sec
                )
                card.jump_clicked.connect(self._on_jump)
                card.open_desk_clicked.connect(self._on_open_desk)
                grid.addWidget(card, idx // self._cols, idx % self._cols)
            sec_lay.addLayout(grid)
            self._host_lay.addWidget(sec)

        self._host_lay.addStretch(1)

    def _on_jump(self, block_id: str) -> None:
        self.jump_to_block_requested.emit(block_id)
        self.accept()

    def _on_open_desk(self, block_id: str) -> None:
        self.open_comp_desk_requested.emit(block_id)
        self.accept()

    def _safe_export_stem(self) -> str:
        return sanitize_filename_stem(self._project.title or "storyboard") or "storyboard"

    def _on_export_seq(self) -> None:
        chosen_dir = QFileDialog.getExistingDirectory(
            self,
            tr("storyboard.export_seq_title"),
        )
        if not chosen_dir:
            return
        out_dir = Path(chosen_dir) / f"{self._safe_export_stem()}_shots"
        try:
            count, saved_dir = export_storyboard_sequence_pngs(
                self._project,
                self._resolve_image_path,
                out_dir,
                scene_block_id=self._scene_filter,
                width=1280,
                lang=i18n.language,
                is_dark=(theme_manager.theme == "dark"),
            )
        except OSError:
            StyledMessageDialog.warning(self, tr("common.warning"), tr("storyboard.export_failed"))
            return
        choice = StyledChoiceDialog.choose(
            self,
            tr("storyboard.export_seq_title"),
            tr("storyboard.export_seq_done", count=count, path=str(saved_dir)),
            [
                ("open_folder", tr("export.open_folder_btn"), "normal"),
                ("ok", tr("common.ok"), "primary"),
            ],
        )
        if choice == "open_folder":
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(saved_dir.resolve())))

    def _on_export_csv(self) -> None:
        default_name = f"{self._safe_export_stem()}_storyboard.csv"
        path_str, _ = QFileDialog.getSaveFileName(
            self,
            tr("storyboard.export_csv_title"),
            default_name,
            "CSV (*.csv)",
        )
        if not path_str:
            return
        if not path_str.lower().endswith(".csv"):
            path_str += ".csv"
        try:
            count = export_storyboard_csv(
                self._project,
                Path(path_str),
                scene_block_id=self._scene_filter,
                lang=i18n.language,
            )
        except OSError:
            StyledMessageDialog.warning(self, tr("common.warning"), tr("storyboard.export_failed"))
            return
        choice = StyledChoiceDialog.choose(
            self,
            tr("storyboard.export_csv_title"),
            tr("storyboard.export_csv_done", count=count, path=path_str),
            [
                ("open_folder", tr("export.open_folder_btn"), "normal"),
                ("ok", tr("common.ok"), "primary"),
            ],
        )
        if choice == "open_folder":
            QDesktopServices.openUrl(
                QUrl.fromLocalFile(str(Path(path_str).resolve().parent))
            )

    def _on_export_png(self) -> None:
        default_name = f"{self._safe_export_stem()}_storyboard.png"
        path_str, _ = QFileDialog.getSaveFileName(
            self,
            tr("storyboard.export_title"),
            default_name,
            "PNG Image (*.png)",
        )
        if not path_str:
            return
        if not path_str.lower().endswith(".png"):
            path_str += ".png"
        img = render_storyboard_sheet_qimage(
            self._project,
            self._resolve_image_path,
            scene_block_id=self._scene_filter,
            cols=self._cols,
            include_captions=self._show_captions,
            lang=i18n.language,
            is_dark=(theme_manager.theme == "dark"),
        )
        if img.save(path_str, "PNG"):
            choice = StyledChoiceDialog.choose(
                self,
                tr("storyboard.export_title"),
                tr("storyboard.export_done", path=path_str),
                [
                    ("open_folder", tr("export.open_folder_btn"), "normal"),
                    ("ok", tr("common.ok"), "primary"),
                ],
            )
            if choice == "open_folder":
                QDesktopServices.openUrl(
                    QUrl.fromLocalFile(str(Path(path_str).resolve().parent))
                )
        else:
            StyledMessageDialog.warning(self, tr("common.warning"), tr("storyboard.export_failed"))
