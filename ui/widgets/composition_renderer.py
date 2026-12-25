"""Soft-3D clay studio QPainter renderer for XiyunScriptDesk Visual Composition Desk."""

from __future__ import annotations

import base64
import math
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)

from core.composition import (
    analyze_shot_metrics,
    angle_label,
    aspect_ratio_wh,
    normalize_spec,
    prop_kind_label,
    shot_size_label,
    template_label,
)
from core.composition_3d_geom import Pt2, project_3d_scene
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
) -> QRectF:
    """Paint the Soft-3D clay studio composition fitted inside target_rect."""
    del show_anchors, hovered_anchor  # Kept for signature backward compatibility
    spec = normalize_spec(raw_spec)
    frame = fit_frame_rect(target_rect, spec["aspect_ratio"])
    dark = (theme_manager.theme == "dark") if is_dark is None else bool(is_dark)
    guides_on = spec["show_guides"] if show_guides is None else bool(show_guides)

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

    # 2. Perspective 1m metric floor grid
    grid_rgb = (255, 255, 255) if dark else (52, 64, 80)
    for ln in scene.grid_lines:
        col = QColor(grid_rgb[0], grid_rgb[1], grid_rgb[2], int(round(ln.alpha * 255)))
        painter.setPen(QPen(col, ln.width))
        painter.drawLine(QPointF(ln.p0[0], ln.p0[1]), QPointF(ln.p1[0], ln.p1[1]))

    # 3. Ground contact shadows
    painter.setPen(Qt.PenStyle.NoPen)
    sh_col = QColor(0, 0, 0, 95 if dark else 52)
    painter.setBrush(sh_col)
    for sp in scene.shadows:
        painter.drawPolygon(QPolygonF([QPointF(x, y) for x, y in sp]))

    # 4. Ground selection ring (drawn cleanly beneath mannequin feet)
    if selected_entity is not None:
        sel_kind, sel_id = selected_entity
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

    # 8. Compact actor/prop floating tags
    if show_labels and frame.width() >= 220:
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
            is_sel = (selected_entity == ("actor", ai.actor_id))
            _draw_tag_pill(painter, ai.head_anchor, frame, lbl, ai.color_hex, font_px, avatar_pm=av_pm, selected=is_sel)

        for pi in scene.props:
            if pi.label_anchor is None or not pi.label:
                continue
            is_sel = (selected_entity == ("prop", pi.prop_id))
            _draw_tag_pill(painter, pi.label_anchor, frame, pi.label, pi.color_hex, max(9.0, font_px - 1.0), selected=is_sel)

    # 9. Slim Cinema Monitor Telemetry HUD
    if show_labels and frame.width() >= 240:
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
