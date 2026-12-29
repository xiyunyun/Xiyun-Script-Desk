"""Soft-3D clay studio QPainter renderer for XiyunScriptDesk Visual Composition Desk."""

from __future__ import annotations

import base64
from collections import OrderedDict
import math
import os
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, OrderedDict as OrderedDictType, Tuple

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QImageReader,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)

from core.composition import (
    DEFAULT_SUB_POSE_BY_POSE,
    _pose_label,
    analyze_shot_metrics,
    angle_label,
    aspect_ratio_wh,
    camera_motion_label,
    compute_camera_basis,
    expression_label,
    lighting_label,
    normalize_spec,
    project_camera_point,
    prop_kind_label,
    sensor_size_mm,
    shot_size_label,
    sub_pose_label,
    template_label,
    world_to_camera,
)
from core.composition_3d_geom import Pt2, _NEAR_Z, _clip_seg_near, _to_screen, project_3d_scene
from core.models import CharacterAsset
from ui.theme import get_character_color, theme_manager
from ui.widgets.avatar_label import render_avatar_pixmap


def aspect_size_for_width(aspect_ratio: str, width: int) -> Tuple[int, int]:
    rw, rh = aspect_ratio_wh(aspect_ratio)
    safe_w = max(64, int(width))
    safe_h = max(48, int(round(safe_w * (rh / float(rw)))))
    return (safe_w, safe_h)


def fit_frame_rect(bounds: QRectF, aspect_ratio: str) -> QRectF:
    """Fit an aspect-correct frame rectangle centered inside bounds."""
    rw, rh = aspect_ratio_wh(aspect_ratio)
    ratio = rw / float(rh)
    bw = max(10.0, bounds.width())
    bh = max(10.0, bounds.height())
    if bw / bh > ratio:
        fh = bh
        fw = fh * ratio
    else:
        fw = bw
        fh = fw / ratio
    fx = bounds.x() + (bw - fw) * 0.5
    fy = bounds.y() + (bh - fh) * 0.5
    return QRectF(fx, fy, fw, fh)


def _font(px: float, bold: bool = False) -> QFont:
    f = QFont()
    f.setFamilies(["Microsoft YaHei UI", "Yu Gothic UI", "Segoe UI", "PingFang SC"])
    f.setPixelSize(max(8, int(round(px))))
    f.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
    return f


def _draw_cyclorama_and_floor(
    painter: QPainter,
    frame: QRectF,
    horizon_seg: Optional[Tuple[Pt2, Pt2]],
    is_dark: bool,
) -> None:
    """Draw a calm neutral studio cyclorama split along the true 3D horizon line."""
    sky_top = QColor("#1A1F28" if is_dark else "#E6EBF1")
    sky_hor = QColor("#252C38" if is_dark else "#D6DDE7")
    gnd_hor = QColor("#202631" if is_dark else "#CFD6E0")
    gnd_bot = QColor("#151921" if is_dark else "#BAC3D0")

    sky_grad = QLinearGradient(frame.topLeft(), frame.bottomLeft())
    sky_grad.setColorAt(0.0, sky_top)
    sky_grad.setColorAt(1.0, sky_hor)
    painter.fillRect(frame, sky_grad)

    if horizon_seg is None:
        return

    (x0, y0), (x1, y1) = horizon_seg
    dx = x1 - x0
    dy = y1 - y0
    ln = math.hypot(dx, dy)
    if ln < 1e-3:
        return
    ux, uy = dx / ln, dy / ln
    # Extend horizon segment well past frame bounds so rotated roll horizons still fill cleanly
    ext = max(frame.width(), frame.height()) * 2.5
    # Normal pointing toward screen-down (+Y in screen space)
    nx, ny = -uy, ux
    if ny < 0.0:
        nx, ny = -nx, -ny

    ax, ay = x0 - ux * ext, y0 - uy * ext
    bx, by = x1 + ux * ext, y1 + uy * ext
    cx, cy = bx + nx * ext, by + ny * ext
    dx_p, dy_p = ax + nx * ext, ay + ny * ext

    floor_poly = QPolygonF([QPointF(ax, ay), QPointF(bx, by), QPointF(cx, cy), QPointF(dx_p, dy_p)])
    gnd_grad = QLinearGradient(QPointF((x0 + x1) * 0.5, (y0 + y1) * 0.5), QPointF((x0 + x1) * 0.5 + nx * frame.height() * 0.75, (y0 + y1) * 0.5 + ny * frame.height() * 0.75))
    gnd_grad.setColorAt(0.0, gnd_hor)
    gnd_grad.setColorAt(1.0, gnd_bot)
    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(gnd_grad)
    painter.drawPolygon(floor_poly)

    # Subtle horizon crisp line
    hor_col = QColor(255, 255, 255, 58) if is_dark else QColor(65, 78, 96, 72)
    painter.setPen(QPen(hor_col, max(0.8, frame.height() * 0.0028)))
    painter.drawLine(QPointF(ax, ay), QPointF(bx, by))
    painter.restore()


def _draw_guides_overlay(
    painter: QPainter,
    frame: QRectF,
    guide_mode: str,
    is_dark: bool,
) -> None:
    if guide_mode == "none":
        return
    w, h = frame.width(), frame.height()
    lw = max(0.75, h * 0.0026)
    main_col = QColor(255, 255, 255, 118) if is_dark else QColor(36, 48, 64, 92)
    sub_col = QColor(255, 255, 255, 64) if is_dark else QColor(36, 48, 64, 52)

    painter.save()
    if guide_mode == "thirds":
        painter.setPen(QPen(main_col, lw, Qt.PenStyle.DashLine))
        for frac in (1.0 / 3.0, 2.0 / 3.0):
            x = frame.x() + w * frac
            y = frame.y() + h * frac
            painter.drawLine(QPointF(x, frame.top()), QPointF(x, frame.bottom()))
            painter.drawLine(QPointF(frame.left(), y), QPointF(frame.right(), y))
        # Subtle power-point cross ticks
        tick = max(3.5, min(w, h) * 0.018)
        painter.setPen(QPen(QColor(46, 139, 122, 185 if is_dark else 160), max(1.0, lw * 1.4)))
        for fx in (1.0 / 3.0, 2.0 / 3.0):
            for fy in (1.0 / 3.0, 2.0 / 3.0):
                px = frame.x() + w * fx
                py = frame.y() + h * fy
                painter.drawLine(QPointF(px - tick, py), QPointF(px + tick, py))
                painter.drawLine(QPointF(px, py - tick), QPointF(px, py + tick))
    elif guide_mode == "center":
        cx, cy = frame.center().x(), frame.center().y()
        painter.setPen(QPen(main_col, lw, Qt.PenStyle.DashLine))
        painter.drawLine(QPointF(cx, frame.top()), QPointF(cx, frame.bottom()))
        painter.drawLine(QPointF(frame.left(), cy), QPointF(frame.right(), cy))
        r = min(w, h) * 0.22
        painter.setPen(QPen(sub_col, lw, Qt.PenStyle.SolidLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), r, r)
    elif guide_mode == "diagonal":
        painter.setPen(QPen(main_col, lw * 1.15, Qt.PenStyle.DashLine))
        painter.drawLine(frame.bottomLeft(), frame.topRight())
        painter.setPen(QPen(sub_col, lw, Qt.PenStyle.DotLine))
        painter.drawLine(frame.topLeft(), frame.bottomRight())

    # Subtle 90% cinema action-safe corner brackets
    if w >= 260:
        mx, my = w * 0.045, h * 0.055
        bl = min(w, h) * 0.045
        painter.setPen(QPen(sub_col, max(1.0, lw * 1.15)))
        for x0, y0, sx, sy in (
            (frame.left() + mx, frame.top() + my, 1, 1),
            (frame.right() - mx, frame.top() + my, -1, 1),
            (frame.left() + mx, frame.bottom() - my, 1, -1),
            (frame.right() - mx, frame.bottom() - my, -1, -1),
        ):
            painter.drawLine(QPointF(x0, y0), QPointF(x0 + sx * bl, y0))
            painter.drawLine(QPointF(x0, y0), QPointF(x0, y0 + sy * bl))
    painter.restore()


def _draw_tag_pill(
    painter: QPainter,
    anchor: Pt2,
    frame: QRectF,
    text: str,
    accent_hex: str,
    font_px: float,
    avatar_pm=None,
    selected: bool = False,
) -> None:
    if not text and avatar_pm is None:
        return
    painter.save()
    painter.setFont(_font(font_px, bold=True))
    fm = painter.fontMetrics()
    av_sz = max(14.0, font_px * 1.55) if avatar_pm is not None else 0.0
    gap = 4.0 if (avatar_pm is not None and text) else 0.0
    tw = fm.horizontalAdvance(text) if text else 0.0
    pad_x = 6.0 if avatar_pm is None else 4.0
    pad_y = 2.5
    bw = pad_x + av_sz + gap + tw + 6.0
    bh = max(av_sz + pad_y * 2.0, fm.height() + pad_y * 2.0)

    bx = max(frame.left() + 6.0, min(frame.right() - bw - 6.0, anchor[0] - bw * 0.5))
    by = max(frame.top() + 6.0, min(frame.bottom() - bh - 34.0, anchor[1] - bh * 0.65))
    rect = QRectF(bx, by, bw, bh)

    bg = QColor(18, 22, 29, 214)
    border = QColor("#3CC9AE" if selected else accent_hex)
    border.setAlpha(245 if selected else 210)
    painter.setPen(QPen(border, 1.5 if selected else 1.0))
    painter.setBrush(bg)
    painter.drawRoundedRect(rect, bh * 0.5, bh * 0.5)

    cur_x = bx + pad_x
    if avatar_pm is not None:
        av_rect = QRectF(cur_x, by + (bh - av_sz) * 0.5, av_sz, av_sz)
        painter.drawPixmap(av_rect, avatar_pm, QRectF(0, 0, avatar_pm.width(), avatar_pm.height()))
        cur_x += av_sz + gap
    if text:
        painter.setPen(QColor("#F4F6FA"))
        painter.drawText(
            QRectF(cur_x, by, tw + 2.0, bh),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            text,
        )
    painter.restore()


def _draw_selection_hud(
    painter: QPainter,
    frame: QRectF,
    spec: Dict[str, Any],
    selected_entity: Tuple[str, str],
    characters_map: Dict[str, CharacterAsset],
    resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    dpr: float,
    lang: str,
    is_dark: bool,
) -> None:
    """Draw a compact top-left selection info / bound character card inside the 3D frame."""
    sel_kind, sel_id = selected_entity
    avatar_pm = None
    badge_txt = ""
    badge_col = "#F59E0B"
    line1 = ""
    line2 = ""

    if sel_kind == "actor":
        actors = spec.get("actors", [])
        match = next(((i, a) for i, a in enumerate(actors) if a["id"] == sel_id), None)
        if match is None:
            return
        idx, actor = match
        badge_txt = f"B{idx + 1}"
        badge_col = str(actor.get("color") or "#2E8B7A")
        ch = characters_map.get(actor.get("character_id")) if actor.get("character_id") else None
        if ch is not None:
            alias_s = f" ({ch.alias})" if ch.alias else ""
            line1 = f"B{idx + 1} · {ch.name or ch.alias or '?'}{alias_s}"
            avatar_pm = render_avatar_pixmap(
                resolve_image_path(ch),
                size=30,
                radius=7,
                dpr=dpr,
                fallback_color=get_character_color(ch.color_key),
                fallback_char=ch.name or ch.alias or "?",
            )
        else:
            generic = "通用人偶" if lang == "zh" else ("人物モデル" if lang == "ja" else "Mannequin")
            line1 = f"B{idx + 1} · {generic}"
        pose = str(actor.get("pose") or "standing")
        sub_p = str(actor.get("sub_pose") or DEFAULT_SUB_POSE_BY_POSE.get(pose, "neutral"))
        pose_txt = _pose_label(pose, lang)
        if sub_p != DEFAULT_SUB_POSE_BY_POSE.get(pose):
            pose_txt += f"·{sub_pose_label(sub_p, lang)}"
        expr = str(actor.get("expression") or "calm")
        line2 = f"{pose_txt} · {expression_label(expr, lang)}"
    elif sel_kind == "prop":
        props = spec.get("props", [])
        match = next(((i, p) for i, p in enumerate(props) if p["id"] == sel_id), None)
        if match is None:
            return
        idx, prop = match
        badge_txt = f"P{idx + 1}"
        badge_col = str(prop.get("color") or "#64748B")
        k_lbl = prop_kind_label(str(prop.get("kind") or "block"), lang)
        lbl = str(prop.get("label") or "").strip()
        line1 = f"P{idx + 1} · {lbl or k_lbl}"
        line2 = f"{k_lbl} · {float(prop.get('w', 1.0)):.1f}×{float(prop.get('h', 1.0)):.1f}m"
    else:
        return

    f1 = _font(11.5, bold=True)
    f2 = _font(10.0, bold=False)
    painter.setFont(f1)
    w1 = painter.fontMetrics().horizontalAdvance(line1)
    painter.setFont(f2)
    w2 = painter.fontMetrics().horizontalAdvance(line2)

    icon_sz = 30.0
    pad_x = 8.0
    pad_y = 6.0
    gap = 8.0
    card_w = min(frame.width() * 0.56, max(124.0, pad_x + icon_sz + gap + max(w1, w2) + pad_x + 4.0))
    card_h = pad_y * 2.0 + icon_sz
    rect = QRectF(frame.x() + 10.0, frame.y() + 10.0, card_w, card_h)

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    bg = QColor(18, 22, 30, 214) if is_dark else QColor(255, 255, 255, 232)
    outline = QColor("#FFB020" if is_dark else "#F59E0B")
    painter.setBrush(bg)
    painter.setPen(QPen(outline, 1.3))
    painter.drawRoundedRect(rect, 8.0, 8.0)

    # Left amber accent stripe
    stripe = QRectF(rect.x() + 1.5, rect.y() + 6.0, 3.0, rect.height() - 12.0)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(outline)
    painter.drawRoundedRect(stripe, 1.5, 1.5)

    ic_rect = QRectF(rect.x() + pad_x + 1.0, rect.y() + pad_y, icon_sz, icon_sz)
    if avatar_pm is not None and not avatar_pm.isNull():
        painter.drawPixmap(ic_rect.topLeft(), avatar_pm)
    else:
        painter.setBrush(QColor(badge_col))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(ic_rect, 7.0, 7.0)
        painter.setPen(QColor("#FFFFFF"))
        painter.setFont(_font(11.0, bold=True))
        painter.drawText(ic_rect, Qt.AlignmentFlag.AlignCenter, badge_txt)

    tx = ic_rect.right() + gap
    tw = max(20.0, rect.right() - tx - pad_x)
    painter.setFont(f1)
    painter.setPen(QColor("#F3F6FA") if is_dark else QColor("#1F2329"))
    painter.drawText(
        QRectF(tx, rect.y() + pad_y - 1.0, tw, 17.0),
        Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
        painter.fontMetrics().elidedText(line1, Qt.TextElideMode.ElideRight, int(tw)),
    )
    painter.setFont(f2)
    painter.setPen(QColor("#A3B1C6") if is_dark else QColor("#5E6673"))
    painter.drawText(
        QRectF(tx, rect.y() + pad_y + 15.0, tw, 15.0),
        Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
        painter.fontMetrics().elidedText(line2, Qt.TextElideMode.ElideRight, int(tw)),
    )
    painter.restore()


_MODAL_AXIS_DIRS: Dict[str, Tuple[float, float, float]] = {
    "x": (1.0, 0.0, 0.0),
    "y": (0.0, 0.0, -1.0),
    "z": (0.0, 1.0, 0.0),
}
_MODAL_AXIS_COLORS: Dict[str, str] = {
    "x": "#EF4444",
    "y": "#22C55E",
    "z": "#3B82F6",
}


def _draw_modal_overlay(
    painter: QPainter,
    frame: QRectF,
    spec: Dict[str, Any],
    modal_overlay: Dict[str, Any],
    is_dark: bool,
) -> None:
    mode = str(modal_overlay.get("mode") or "")
    constraint = str(modal_overlay.get("constraint") or "")
    pivot = modal_overlay.get("pivot_world")
    if not mode or not pivot:
        return

    basis = compute_camera_basis(spec["camera"])
    sw, sh = sensor_size_mm(spec["aspect_ratio"])
    focal = basis["focal_mm"]
    px, py, pz = float(pivot[0]), float(pivot[1]), float(pivot[2])

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    # Project infinite axis extension lines through pivot
    axes_to_draw: List[str] = []
    is_single = False
    if constraint in ("x", "y", "z"):
        axes_to_draw = [constraint]
        is_single = True
    elif constraint in ("xy", "xz", "yz"):
        axes_to_draw = list(constraint)
    elif mode == "rotate":
        axes_to_draw = ["z"]
        is_single = True

    ext = max(frame.width(), frame.height()) * 2.5
    for ax_k in axes_to_draw:
        dx, dy, dz = _MODAL_AXIS_DIRS[ax_k]
        c0 = world_to_camera((px - dx * 28.0, py - dy * 28.0, pz - dz * 28.0), basis)
        c1 = world_to_camera((px + dx * 28.0, py + dy * 28.0, pz + dz * 28.0), basis)
        clipped = _clip_seg_near(c0, c1, _NEAR_Z)
        if clipped is None:
            continue
        pr0 = project_camera_point(clipped[0], focal, sw, sh, _NEAR_Z)
        pr1 = project_camera_point(clipped[1], focal, sw, sh, _NEAR_Z)
        if pr0 is None or pr1 is None:
            continue
        s0 = _to_screen(pr0[0], pr0[1], frame.x(), frame.y(), frame.width(), frame.height())
        s1 = _to_screen(pr1[0], pr1[1], frame.x(), frame.y(), frame.width(), frame.height())
        vx, vy = s1[0] - s0[0], s1[1] - s0[1]
        ln = math.hypot(vx, vy)
        if ln < 1e-2:
            continue
        ux, uy = vx / ln, vy / ln
        mx, my = (s0[0] + s1[0]) * 0.5, (s0[1] + s1[1]) * 0.5
        p_a = QPointF(mx - ux * ext, my - uy * ext)
        p_b = QPointF(mx + ux * ext, my + uy * ext)
        col = QColor(_MODAL_AXIS_COLORS[ax_k])
        if is_single:
            glow = QColor(col)
            glow.setAlpha(75 if is_dark else 65)
            painter.setPen(QPen(glow, 4.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(p_a, p_b)
            core = QColor(col)
            core.setAlpha(235)
            painter.setPen(QPen(core, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(p_a, p_b)
        else:
            plane_c = QColor(col)
            plane_c.setAlpha(145 if is_dark else 130)
            painter.setPen(QPen(plane_c, 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(p_a, p_b)

    # Dashed connector from pivot to cursor for rotate / scale
    piv_pr = project_camera_point(world_to_camera((px, py, pz), basis), focal, sw, sh, _NEAR_Z)
    mouse_pos = modal_overlay.get("mouse_pos")
    if piv_pr is not None:
        piv_2d = _to_screen(piv_pr[0], piv_pr[1], frame.x(), frame.y(), frame.width(), frame.height())
        if mode in ("rotate", "scale") and mouse_pos is not None:
            dash_col = QColor("#F59E0B" if not is_dark else "#FFB020")
            dash_col.setAlpha(210)
            painter.setPen(QPen(dash_col, 1.4, Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(piv_2d[0], piv_2d[1]), QPointF(float(mouse_pos[0]), float(mouse_pos[1])))
        painter.setPen(QPen(QColor("#111827"), 1.0))
        painter.setBrush(QColor("#FFB020" if is_dark else "#F59E0B"))
        painter.drawEllipse(QPointF(piv_2d[0], piv_2d[1]), 3.5, 3.5)

    # Floating top-center readout pill
    readout = str(modal_overlay.get("readout") or "").strip()
    if readout:
        dot_hex = _MODAL_AXIS_COLORS.get(constraint, "#F59E0B")
        painter.setFont(_font(11.5, bold=True))
        fm = painter.fontMetrics()
        tw = fm.horizontalAdvance(readout)
        bw = min(frame.width() - 24.0, tw + 28.0)
        bh = 25.0
        bx = frame.center().x() - bw * 0.5
        bar_h_est = max(22.0, min(30.0, frame.height() * 0.078))
        by = frame.bottom() - bar_h_est - bh - 8.0
        rect = QRectF(bx, by, bw, bh)
        bg = QColor(18, 22, 30, 224) if is_dark else QColor(255, 255, 255, 240)
        border = QColor(dot_hex)
        border.setAlpha(220)
        painter.setBrush(bg)
        painter.setPen(QPen(border, 1.3))
        painter.drawRoundedRect(rect, bh * 0.5, bh * 0.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(dot_hex))
        painter.drawEllipse(QPointF(bx + 11.0, by + bh * 0.5), 3.6, 3.6)
        painter.setPen(QColor("#F3F6FA") if is_dark else QColor("#1F2329"))
        painter.drawText(
            QRectF(bx + 19.0, by, max(16.0, bw - 26.0), bh),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            fm.elidedText(readout, Qt.TextElideMode.ElideRight, max(16, int(bw - 26.0))),
        )
    painter.restore()


_MAX_BACKDROP_CACHE = 24
_BACKDROP_CACHE: OrderedDictType[Tuple[str, int, int], QImage] = OrderedDict()


def _load_backdrop_image(path: Optional[Path]) -> Optional[QImage]:
    if path is None or not path.is_file():
        return None
    try:
        st = os.stat(path)
        key = (str(path), int(st.st_mtime_ns), int(st.st_size))
    except OSError:
        return None
    cached = _BACKDROP_CACHE.get(key)
    if cached is not None:
        _BACKDROP_CACHE.move_to_end(key)
        return cached
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    img = reader.read()
    if img.isNull():
        return None
    if max(img.width(), img.height()) > 1600:
        img = img.scaled(
            1600,
            1600,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    conv = img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    if len(_BACKDROP_CACHE) >= _MAX_BACKDROP_CACHE:
        _BACKDROP_CACHE.popitem(last=False)
    _BACKDROP_CACHE[key] = conv
    return conv


def _draw_reference_backdrop(
    painter: QPainter,
    frame: QRectF,
    image: QImage,
    opacity: float,
) -> None:
    """Draw a cover-cropped reference background image centered inside *frame*."""
    if image.isNull() or opacity <= 0.01:
        return
    iw, ih = float(image.width()), float(image.height())
    fw, fh = max(1.0, frame.width()), max(1.0, frame.height())
    if iw <= 0.0 or ih <= 0.0:
        return
    img_aspect = iw / ih
    frame_aspect = fw / fh
    if img_aspect > frame_aspect:
        src_h = ih
        src_w = ih * frame_aspect
        src_x = (iw - src_w) * 0.5
        src_y = 0.0
    else:
        src_w = iw
        src_h = iw / frame_aspect
        src_x = 0.0
        src_y = (ih - src_h) * 0.5
    painter.save()
    painter.setOpacity(max(0.0, min(1.0, float(opacity))))
    painter.drawImage(frame, image, QRectF(src_x, src_y, src_w, src_h))
    painter.restore()


def paint_composition(
    painter: QPainter,
    target_rect: QRectF,
    raw_spec: Dict[str, Any],
    characters_map: Dict[str, CharacterAsset],
    resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    show_labels: bool = True,
    show_guides: Optional[bool] = None,
    show_anchors: bool = False,
    hovered_anchor: Optional[str] = None,
    dpr: float = 1.0,
    lang: str = "zh",
    selected_entity: Optional[Tuple[str, str]] = None,
    is_dark: Optional[bool] = None,
    show_selection_hud: bool = False,
    modal_overlay: Optional[Dict[str, Any]] = None,
    clean_mode: bool = False,
    resolve_source_image_path: Optional[Callable[[CharacterAsset], Optional[Path]]] = None,
) -> QRectF:
    """Paint the Soft-3D clay studio composition fitted inside target_rect."""
    del show_anchors, hovered_anchor  # Kept for signature backward compatibility
    spec = normalize_spec(raw_spec)
    frame = fit_frame_rect(target_rect, spec["aspect_ratio"])
    dark = (theme_manager.theme == "dark") if is_dark is None else bool(is_dark)
    guides_on = False if clean_mode else (spec["show_guides"] if show_guides is None else bool(show_guides))
    eff_show_labels = False if clean_mode else bool(show_labels)
    eff_selected = None if clean_mode else selected_entity
    eff_sel_hud = False if clean_mode else bool(show_selection_hud)

    scene = project_3d_scene(spec, frame.x(), frame.y(), frame.width(), frame.height(), is_dark=dark)

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    clip = QPainterPath()
    rad = min(10.0, max(4.0, frame.height() * 0.032))
    clip.addRoundedRect(frame, rad, rad)
    painter.setClipPath(clip)

    # 1. Studio cyclorama & true 3D horizon
    _draw_cyclorama_and_floor(painter, frame, scene.horizon_seg, dark)

    # 1b. Optional reference backdrop image from sidebar library (full-res original preferred)
    backdrop_cid = str(spec.get("backdrop_char_id") or "").strip()
    backdrop_op = float(spec.get("backdrop_opacity", 0.45))
    if backdrop_cid and backdrop_op > 0.01:
        b_char = characters_map.get(backdrop_cid)
        if b_char is not None:
            b_path = resolve_source_image_path(b_char) if resolve_source_image_path is not None else None
            if b_path is None or not b_path.is_file():
                b_path = resolve_image_path(b_char)
            b_img = _load_backdrop_image(b_path)
            if b_img is not None:
                _draw_reference_backdrop(painter, frame, b_img, backdrop_op)

    # 2. Perspective 1m metric floor grid (hidden in clean export/preview mode)
    if not clean_mode:
        grid_rgb = (255, 255, 255) if dark else (52, 64, 80)
        for ln in scene.grid_lines:
            if ln.axis_kind == "x":
                col = QColor(224, 82, 82, 145 if dark else 125)
            elif ln.axis_kind == "y":
                col = QColor(69, 176, 107, 145 if dark else 125)
            else:
                col = QColor(grid_rgb[0], grid_rgb[1], grid_rgb[2], int(round(ln.alpha * 255)))
            painter.setPen(QPen(col, ln.width))
            painter.drawLine(QPointF(ln.p0[0], ln.p0[1]), QPointF(ln.p1[0], ln.p1[1]))

    # 3. Ground contact shadows
    painter.setPen(Qt.PenStyle.NoPen)
    sh_col = QColor(0, 0, 0, 95 if dark else 52)
    painter.setBrush(sh_col)
    for sp in scene.shadows:
        painter.drawPolygon(QPolygonF([QPointF(x, y) for x, y in sp]))

    # 3b. Elevation plumb lines for actors off the ground plane
    if not clean_mode:
        for ai in scene.actors:
            if ai.plumb_seg is None:
                continue
            (bx0, by0), (bx1, by1) = ai.plumb_seg
            pb_col = QColor(59, 130, 246, 165 if dark else 150)
            painter.save()
            painter.setPen(QPen(pb_col, 1.15, Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(bx0, by0), QPointF(bx1, by1))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(pb_col)
            painter.drawEllipse(QPointF(bx0, by0), 2.5, 2.5)
            painter.restore()

    # 4. Ground selection ring (drawn cleanly beneath mannequin feet)
    if eff_selected is not None:
        sel_kind, sel_id = eff_selected
        ring_pts: List[Pt2] = []
        if sel_kind == "actor":
            for ai in scene.actors:
                if ai.actor_id == sel_id:
                    ring_pts = ai.floor_ring
                    break
        elif sel_kind == "prop":
            for pi in scene.props:
                if pi.prop_id == sel_id:
                    ring_pts = pi.floor_ring
                    break
        if len(ring_pts) >= 3:
            painter.save()
            painter.setBrush(QColor(46, 139, 122, 34))
            painter.setPen(QPen(QColor("#2E8B7A"), max(1.4, frame.height() * 0.0045)))
            painter.drawPolygon(QPolygonF([QPointF(x, y) for x, y in ring_pts]))
            painter.restore()

    # 5. Depth-sorted studio clay faces
    edge_w = max(0.55, min(1.15, frame.height() * 0.0022))
    for pf in scene.faces:
        poly = QPolygonF([QPointF(x, y) for x, y in pf.points])
        painter.setBrush(QColor(pf.fill[0], pf.fill[1], pf.fill[2], pf.alpha))
        painter.setPen(QPen(QColor(pf.stroke[0], pf.stroke[1], pf.stroke[2], min(pf.alpha, 165 if frame.width() >= 180 else 110)), edge_w))
        painter.drawPolygon(poly)

    # 5b. True 3D outer silhouette highlight outline (Blender-style amber contour)
    if eff_selected is not None:
        sel_path = QPainterPath()
        sel_path.setFillRule(Qt.FillRule.WindingFill)
        has_sel_face = False
        for pf in scene.faces:
            if pf.entity_key == eff_selected and len(pf.points) >= 3:
                sel_path.addPolygon(QPolygonF([QPointF(x, y) for x, y in pf.points]))
                sel_path.closeSubpath()
                has_sel_face = True
        if has_sel_face:
            outline = sel_path.simplified()
            painter.save()
            painter.setBrush(Qt.BrushStyle.NoBrush)
            halo_w = max(4.4, min(7.0, frame.height() * 0.011))
            inner_w = max(2.0, min(3.0, frame.height() * 0.0048))
            halo_pen = QPen(QColor(245, 158, 11, 92 if dark else 78), halo_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            inner_pen = QPen(QColor("#FFB020" if dark else "#F59E0B"), inner_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(halo_pen)
            painter.drawPath(outline)
            painter.setPen(inner_pen)
            painter.drawPath(outline)
            painter.restore()

    # 6. Gaze direction rays (only on larger views when guides are enabled)
    if guides_on and frame.width() >= 220:
        for ai in scene.actors:
            if ai.gaze_seg is None:
                continue
            (gx0, gy0), (gx1, gy1) = ai.gaze_seg
            ray_col = QColor(ai.color_hex)
            ray_col.setAlpha(215)
            painter.setPen(QPen(ray_col, max(1.3, frame.height() * 0.0038), Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(gx0, gy0), QPointF(gx1, gy1))
            # Arrowhead dot
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(ray_col)
            ar_r = max(2.8, frame.height() * 0.0085)
            painter.drawEllipse(QPointF(gx1, gy1), ar_r, ar_r)

    # 7. Composition guides overlay
    if guides_on:
        _draw_guides_overlay(painter, frame, spec["guide_mode"], dark)

    # 8. Compact actor/prop floating tags (drawn before HUD overlays so HUD cards stay crisp on top)
    if eff_show_labels and frame.width() >= 220:
        font_px = max(9.5, min(12.5, frame.height() * 0.032))
        for idx, ai in enumerate(scene.actors):
            if ai.head_anchor is None:
                continue
            ch = characters_map.get(ai.character_id) if ai.character_id else None
            av_pm = None
            if ch is not None:
                lbl = ch.name or ch.alias or f"B{idx + 1}"
                av_pm = render_avatar_pixmap(
                    resolve_image_path(ch),
                    size=int(round(max(14.0, font_px * 1.5))),
                    radius=int(round(max(7.0, font_px * 0.75))),
                    dpr=dpr,
                    fallback_color=get_character_color(ch.color_key),
                    fallback_char=lbl,
                )
            else:
                lbl = f"B{idx + 1}"
            is_sel = (eff_selected == ("actor", ai.actor_id))
            _draw_tag_pill(painter, ai.head_anchor, frame, lbl, ai.color_hex, font_px, avatar_pm=av_pm, selected=is_sel)

        for pi in scene.props:
            if pi.label_anchor is None or not pi.label:
                continue
            is_sel = (eff_selected == ("prop", pi.prop_id))
            _draw_tag_pill(painter, pi.label_anchor, frame, pi.label, pi.color_hex, max(9.0, font_px - 1.0), selected=is_sel)

    # 8a. Blender modal transform axis lines & bottom-center readout pill
    if modal_overlay:
        _draw_modal_overlay(painter, frame, spec, modal_overlay, dark)

    # 8b. Top-left Selection / Character Card HUD (interactive desk only, always above tags)
    if eff_sel_hud and eff_selected is not None and frame.width() >= 220:
        _draw_selection_hud(
            painter, frame, spec, eff_selected,
            characters_map, resolve_image_path, dpr, lang, dark,
        )

    # 8c. Compact Motion / Lighting HUD badge (anchored right when selection HUD is active)
    motion_key = spec.get("camera_motion", "static")
    light_key = spec.get("lighting", "front")
    if not clean_mode and frame.width() >= 180 and (motion_key != "static" or light_key != "front"):
        _motion_glyphs = {
            "dolly_in": "↑",
            "dolly_out": "↓",
            "truck_left": "←",
            "truck_right": "→",
            "tilt_up": "⤒",
            "tilt_down": "⤓",
            "orbit": "↻",
        }
        badge_parts: List[str] = []
        if motion_key != "static":
            g = _motion_glyphs.get(motion_key, "→")
            badge_parts.append(f"{g} {camera_motion_label(motion_key, lang)}")
        if light_key != "front":
            badge_parts.append(f"◐ {lighting_label(light_key, lang)}")
        badge_txt = "  ·  ".join(badge_parts)
        b_px = max(9.0, min(11.5, frame.height() * 0.030))
        painter.setFont(_font(b_px, bold=True))
        fm_b = painter.fontMetrics()
        bw = fm_b.horizontalAdvance(badge_txt) + 14.0
        bh = b_px + 8.0
        bx = (frame.right() - bw - 10.0) if show_selection_hud else (frame.x() + 8.0)
        by = frame.y() + (10.0 if show_selection_hud else 8.0)
        b_rect = QRectF(bx, by, min(bw, frame.width() - 16.0), bh)
        painter.setPen(QPen(QColor(255, 255, 255, 42), 0.9))
        painter.setBrush(QColor(18, 22, 30, 178))
        painter.drawRoundedRect(b_rect, bh * 0.45, bh * 0.45)
        painter.setPen(QColor("#E8EDF4"))
        painter.drawText(b_rect, Qt.AlignmentFlag.AlignCenter, badge_txt)

    # 9. Slim Cinema Monitor Telemetry HUD
    if eff_show_labels and frame.width() >= 240:
        metrics = analyze_shot_metrics(spec)
        bar_h = max(22.0, min(30.0, frame.height() * 0.078))
        bar_rect = QRectF(frame.left(), frame.bottom() - bar_h, frame.width(), bar_h)
        painter.fillRect(bar_rect, QColor(14, 18, 25, 198))
        painter.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        painter.drawLine(bar_rect.topLeft(), bar_rect.topRight())

        ang_txt = f"{angle_label(metrics['angle_key'], lang)} {metrics['pitch_deg']:+.0f}°"
        roll_txt = f" · {metrics['roll_deg']:+.0f}°" if abs(metrics["roll_deg"]) >= 1.5 else ""
        h_lbl = "机高" if lang == "zh" else ("高" if lang == "ja" else "H")
        left_hud = (
            f"{metrics['focal_mm']}mm  ·  {h_lbl} {metrics['cam_height_m']:.2f}m"
            f"  ·  {ang_txt}{roll_txt}  ·  {shot_size_label(metrics['primary_shot_size'], lang)}"
            f"  ·  {spec['aspect_ratio']}"
        )
        right_parts = [template_label(spec["template"], lang)]
        if spec["environment"]:
            right_parts.append(spec["environment"])
        right_hud = " · ".join(right_parts)

        hud_px = max(9.0, min(11.5, bar_h * 0.44))
        painter.setFont(_font(hud_px, bold=True))
        fm = painter.fontMetrics()
        rw = fm.horizontalAdvance(right_hud) + 12.0
        left_rect = bar_rect.adjusted(10.0, 0.0, -min(rw + 8.0, bar_rect.width() * 0.40), 0.0)
        painter.setPen(QColor("#E8EDF4"))
        painter.drawText(
            left_rect,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            fm.elidedText(left_hud, Qt.TextElideMode.ElideRight, max(20, int(left_rect.width()))),
        )
        painter.setPen(QColor("#8FA1B8"))
        right_rect = QRectF(frame.right() - min(rw + 10.0, frame.width() * 0.40), bar_rect.y(), min(rw, frame.width() * 0.38), bar_h)
        painter.drawText(
            right_rect,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            fm.elidedText(right_hud, Qt.TextElideMode.ElideRight, max(20, int(right_rect.width()))),
        )

    painter.restore()

    # Crisp frame outline
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    border_col = QColor(255, 255, 255, 36) if dark else QColor(0, 0, 0, 44)
    painter.setPen(QPen(border_col, 1.0))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(frame, rad, rad)
    painter.restore()
    return frame


def hit_test_3d_scene(
    raw_spec: Dict[str, Any],
    frame_rect: QRectF,
    point: QPointF,
) -> Optional[Tuple[str, str]]:
    """Return closest ('actor'|'prop', id) hit by point inside frame_rect."""
    if not frame_rect.isValid():
        return None
    scene = project_3d_scene(raw_spec, frame_rect.x(), frame_rect.y(), frame_rect.width(), frame_rect.height())
    px, py = float(point.x()), float(point.y())
    best: Optional[Tuple[float, str, str]] = None
    pad = 6.0
    for ai in scene.actors:
        if ai.bbox is None:
            continue
        x0, y0, x1, y1 = ai.bbox
        if (x0 - pad) <= px <= (x1 + pad) and (y0 - pad) <= py <= (y1 + pad):
            if best is None or ai.cam_z < best[0]:
                best = (ai.cam_z, "actor", ai.actor_id)
    for pi in scene.props:
        if pi.bbox is None:
            continue
        x0, y0, x1, y1 = pi.bbox
        if (x0 - 4.0) <= px <= (x1 + 4.0) and (y0 - 4.0) <= py <= (y1 + 4.0):
            # Prefer actor slightly when overlapping same depth
            if best is None or (pi.cam_z + 0.15) < best[0]:
                best = (pi.cam_z, "prop", pi.prop_id)
    return (best[1], best[2]) if best else None


def render_composition_qimage(
    raw_spec: Dict[str, Any],
    characters_map: Dict[str, CharacterAsset],
    resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    width: int = 1280,
    show_labels: bool = True,
    lang: str = "zh",
    clean_mode: bool = False,
    resolve_source_image_path: Optional[Callable[[CharacterAsset], Optional[Path]]] = None,
) -> QImage:
    spec = normalize_spec(raw_spec)
    w, h = aspect_size_for_width(spec["aspect_ratio"], width)
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    paint_composition(
        painter,
        QRectF(0, 0, w, h),
        spec,
        characters_map,
        resolve_image_path,
        show_labels=show_labels,
        dpr=1.0,
        lang=lang,
        is_dark=(theme_manager.theme == "dark"),
        clean_mode=clean_mode,
        resolve_source_image_path=resolve_source_image_path,
    )
    painter.end()
    return img


def render_composition_to_data_url(
    raw_spec: Dict[str, Any],
    characters_map: Dict[str, CharacterAsset],
    resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    max_edge: int = 960,
    quality: int = 86,
    lang: str = "zh",
) -> Optional[Tuple[str, int, int]]:
    spec = normalize_spec(raw_spec)
    rw, rh = aspect_ratio_wh(spec["aspect_ratio"])
    if rw >= rh:
        w = max_edge
    else:
        w = max(240, int(round(max_edge * (rw / float(rh)))))
    img = render_composition_qimage(spec, characters_map, resolve_image_path, width=w, show_labels=True, lang=lang)
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    ok = img.convertToFormat(QImage.Format.Format_RGB888).save(buf, "JPG", quality)
    data = bytes(buf.data())
    buf.close()
    if not ok or not data:
        return None
    b64 = base64.b64encode(data).decode("ascii")
    return (f"data:image/jpeg;base64,{b64}", img.width(), img.height())
