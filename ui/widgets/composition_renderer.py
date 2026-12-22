"""Pure-QPainter vector renderer for XiyunScriptDesk Visual Composition Desk."""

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
    QRadialGradient,
)

from core.composition import (
    ASPECT_RATIOS,
    describe_slot_short,
    infer_slot_visual,
    normalize_spec,
    template_label,
)
from core.models import CharacterAsset
from ui.theme import get_character_color
from ui.widgets.avatar_label import render_avatar_pixmap


def aspect_ratio_wh(aspect_ratio: str) -> Tuple[int, int]:
    for name, w, h in ASPECT_RATIOS:
        if name == aspect_ratio:
            return (w, h)
    return (16, 9)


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


def _c(hex_str: str, alpha: int = 255) -> QColor:
    color = QColor(hex_str)
    if not color.isValid():
        color = QColor("#5B7FA6")
    color.setAlpha(max(0, min(255, alpha)))
    return color


def _mix(hex_a: str, hex_b: str, t: float) -> QColor:
    ca = QColor(hex_a)
    cb = QColor(hex_b)
    if not ca.isValid():
        ca = QColor("#5B7FA6")
    if not cb.isValid():
        cb = QColor("#FFFFFF")
    t = max(0.0, min(1.0, t))
    return QColor(
        int(round(ca.red() * (1 - t) + cb.red() * t)),
        int(round(ca.green() * (1 - t) + cb.green() * t)),
        int(round(ca.blue() * (1 - t) + cb.blue() * t)),
    )


def _font(px: float, bold: bool = False) -> QFont:
    f = QFont()
    f.setFamilies(["Microsoft YaHei UI", "Yu Gothic UI", "Segoe UI", "PingFang SC"])
    f.setPixelSize(max(8, int(round(px))))
    f.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
    return f


def _third_y(vert: str) -> float:
    return {"upper": 0.36, "middle": 0.52, "lower": 0.67}.get(vert, 0.52)


def _anchor_nx(anchor: str) -> float:
    return 0.333 if anchor == "left_third" else (0.667 if anchor == "right_third" else 0.50)


def _horizon_frac(spec: Dict[str, Any]) -> float:
    tmpl = spec["template"]
    p = spec["params"]
    if tmpl == "rule_of_thirds":
        return _third_y(p.get("horizon", "lower"))
    if tmpl == "low_angle":
        return 0.87 if p.get("tilt") == "dramatic" else 0.79
    if tmpl == "high_angle":
        return 0.14 if p.get("tilt") == "dramatic" else 0.24
    if tmpl == "negative_space":
        return 0.66
    return 0.64


def _subject_anchor_point(spec: Dict[str, Any], frame: QRectF) -> QPointF:
    tmpl = spec["template"]
    p = spec["params"]
    if tmpl == "rule_of_thirds":
        nx = 0.333 if p.get("anchor") == "left_third" else 0.667
        ny = _third_y(p.get("vertical", "middle"))
    elif tmpl == "center":
        nx = 0.50
        ny = _third_y(p.get("vertical", "middle"))
    elif tmpl == "symmetry":
        nx = 0.50
        ny = 0.54
    elif tmpl == "foreground_frame":
        nx = _anchor_nx(p.get("anchor", "center"))
        ny = 0.54
    elif tmpl == "over_shoulder":
        side = p.get("shoulder_side", "left")
        nx = 0.64 if side == "left" else 0.36
        ny = 0.49
    elif tmpl == "negative_space":
        side = p.get("space_side", "right")
        ratio = max(40, min(75, int(p.get("space_ratio", 60)))) / 100.0
        if side == "left":
            nx = min(0.84, ratio + (1.0 - ratio) * 0.5)
            ny = 0.56
        elif side == "right":
            nx = max(0.16, (1.0 - ratio) * 0.5)
            ny = 0.56
        else:
            nx = 0.50
            ny = min(0.82, ratio + (1.0 - ratio) * 0.52)
    elif tmpl == "low_angle":
        nx = _anchor_nx(p.get("anchor", "center"))
        ny = 0.57
    elif tmpl == "high_angle":
        nx = _anchor_nx(p.get("anchor", "center"))
        ny = 0.56
    elif tmpl == "pov":
        nx = _anchor_nx(p.get("anchor", "center"))
        ny = 0.52
    elif tmpl == "diagonal":
        anchor = p.get("anchor", "center")
        nx = _anchor_nx(anchor)
        bl_tr = p.get("diag_dir", "bl_tr") == "bl_tr"
        if anchor == "center":
            ny = 0.52
        elif anchor == "left_third":
            ny = 0.64 if bl_tr else 0.40
        else:
            ny = 0.40 if bl_tr else 0.64
    else:
        nx, ny = 0.50, 0.54
    return QPointF(frame.x() + frame.width() * nx, frame.y() + frame.height() * ny)


def compute_interactive_anchors(
    raw_spec: Dict[str, Any], frame_rect: QRectF
) -> List[Tuple[str, QPointF, str]]:
    """Return clickable (anchor_key, point, short_label) handles inside frame_rect."""
    spec = normalize_spec(raw_spec)
    tmpl = spec["template"]
    p = spec["params"]
    anchors: List[Tuple[str, QPointF, str]] = []
    if tmpl == "rule_of_thirds":
        for ax, lx in (("left_third", 0.333), ("right_third", 0.667)):
            for vy in ("upper", "middle", "lower"):
                anchors.append((
                    f"{ax}:{vy}",
                    QPointF(frame_rect.x() + frame_rect.width() * lx, frame_rect.y() + frame_rect.height() * _third_y(vy)),
                    "",
                ))
    elif tmpl == "center":
        for vy in ("upper", "middle", "lower"):
            anchors.append((
                vy,
                QPointF(frame_rect.x() + frame_rect.width() * 0.50, frame_rect.y() + frame_rect.height() * _third_y(vy)),
                "",
            ))
    elif tmpl == "foreground_frame":
        for ax, lx in (("left_third", 0.36), ("center", 0.50), ("right_third", 0.64)):
            anchors.append((
                ax,
                QPointF(frame_rect.x() + frame_rect.width() * lx, frame_rect.y() + frame_rect.height() * 0.54),
                "",
            ))
    elif tmpl == "over_shoulder":
        anchors.append(("left", QPointF(frame_rect.x() + frame_rect.width() * 0.24, frame_rect.y() + frame_rect.height() * 0.72), "L"))
        anchors.append(("right", QPointF(frame_rect.x() + frame_rect.width() * 0.76, frame_rect.y() + frame_rect.height() * 0.72), "R"))
    elif tmpl == "negative_space":
        anchors.append(("left", QPointF(frame_rect.x() + frame_rect.width() * 0.22, frame_rect.y() + frame_rect.height() * 0.50), "L"))
        anchors.append(("right", QPointF(frame_rect.x() + frame_rect.width() * 0.78, frame_rect.y() + frame_rect.height() * 0.50), "R"))
        anchors.append(("top", QPointF(frame_rect.x() + frame_rect.width() * 0.50, frame_rect.y() + frame_rect.height() * 0.22), "T"))
    elif tmpl in ("low_angle", "high_angle", "pov"):
        ny = 0.57 if tmpl == "low_angle" else (0.56 if tmpl == "high_angle" else 0.52)
        for ax in ("left_third", "center", "right_third"):
            anchors.append((
                ax,
                QPointF(frame_rect.x() + frame_rect.width() * _anchor_nx(ax), frame_rect.y() + frame_rect.height() * ny),
                "",
            ))
    elif tmpl == "diagonal":
        bl_tr = p.get("diag_dir", "bl_tr") == "bl_tr"
        pts = (("left_third", 0.333, 0.64 if bl_tr else 0.40), ("center", 0.50, 0.52), ("right_third", 0.667, 0.40 if bl_tr else 0.64))
        for ax, lx, ly in pts:
            anchors.append((ax, QPointF(frame_rect.x() + frame_rect.width() * lx, frame_rect.y() + frame_rect.height() * ly), ""))
    return anchors


def _draw_pill_label(
    painter: QPainter,
    center_or_tl: QPointF,
    text: str,
    accent_hex: str,
    font_px: float,
    centered: bool = True,
    dark_bg: bool = True,
) -> None:
    if not text:
        return
    painter.save()
    painter.setFont(_font(font_px, bold=True))
    fm = painter.fontMetrics()
    tw = fm.horizontalAdvance(text)
    th = fm.height()
    pad_x = max(5.0, font_px * 0.55)
    pad_y = max(2.0, font_px * 0.25)
    bw = tw + pad_x * 2
    bh = th + pad_y * 2
    bx = center_or_tl.x() - bw * 0.5 if centered else center_or_tl.x()
    by = center_or_tl.y() - bh * 0.5 if centered else center_or_tl.y()
    rect = QRectF(bx, by, bw, bh)
    bg = QColor(18, 22, 29, 204) if dark_bg else QColor(255, 252, 246, 228)
    painter.setPen(QPen(_c(accent_hex, 215), max(1.0, font_px * 0.09)))
    painter.setBrush(bg)
    painter.drawRoundedRect(rect, bh * 0.45, bh * 0.45)
    painter.setPen(QColor("#F4F6FA") if dark_bg else QColor("#1F2329"))
    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
    painter.restore()


# ---------------------------------------------------------------------------
# Background visual motifs (8 distinct stylized scenes)
# ---------------------------------------------------------------------------

def _draw_background_layer(painter: QPainter, frame: QRectF, spec: Dict[str, Any]) -> None:
    bg_slot = spec["slots"]["background"]
    bg_hex = bg_slot["color"]
    motif = infer_slot_visual("background", bg_slot)
    tmpl = spec["template"]
    p = spec["params"]
    w, h = frame.width(), frame.height()
    hy = frame.y() + h * _horizon_frac(spec)

    painter.save()
    # Sky / backdrop gradient tailored per motif
    grad = QLinearGradient(frame.topLeft(), frame.bottomLeft())
    if motif == "neon_night":
        grad.setColorAt(0.0, _mix(bg_hex, "#0E1326", 0.72))
        grad.setColorAt(0.62, _mix(bg_hex, "#1D2140", 0.48))
        grad.setColorAt(1.0, _mix(bg_hex, "#0B0D18", 0.65))
    elif motif == "sea_horizon":
        grad.setColorAt(0.0, _mix(bg_hex, "#C8E6F5", 0.56))
        grad.setColorAt(0.58, _mix(bg_hex, "#F8EBD8", 0.46))
        grad.setColorAt(1.0, _mix(bg_hex, "#1B4B6B", 0.42))
    elif motif == "forest":
        grad.setColorAt(0.0, _mix(bg_hex, "#CFE4D5", 0.52))
        grad.setColorAt(0.58, _mix(bg_hex, "#EBF2E4", 0.36))
        grad.setColorAt(1.0, _mix(bg_hex, "#1D3225", 0.50))
    elif motif == "interior":
        grad.setColorAt(0.0, _mix(bg_hex, "#F2E6D6", 0.56))
        grad.setColorAt(0.65, _mix(bg_hex, "#E3D2BE", 0.35))
        grad.setColorAt(1.0, _mix(bg_hex, "#3A2C22", 0.48))
    elif motif == "classroom":
        grad.setColorAt(0.0, _mix(bg_hex, "#EAF2EC", 0.56))
        grad.setColorAt(0.62, _mix(bg_hex, "#F6F1E2", 0.46))
        grad.setColorAt(1.0, _mix(bg_hex, "#524B3E", 0.40))
    else:
        grad.setColorAt(0.0, _mix(bg_hex, "#DCE7F3", 0.56))
        grad.setColorAt(0.56, _mix(bg_hex, "#F4EFE6", 0.42))
        grad.setColorAt(1.0, _mix(bg_hex, "#2B323D", 0.38))
    painter.fillRect(frame, grad)

    painter.setPen(Qt.PenStyle.NoPen)

    if motif == "mountains":
        # Soft sun disc
        sun_c = QPointF(frame.left() + w * 0.72, frame.top() + h * max(0.16, _horizon_frac(spec) - 0.24))
        sun_r = min(w, h) * 0.085
        painter.setBrush(QColor(255, 246, 214, 150))
        painter.drawEllipse(sun_c, sun_r, sun_r)
        # Far ridge
        far = QPainterPath()
        far.moveTo(frame.left(), hy + h * 0.03)
        for fx, dy in ((0.14, -0.17), (0.30, -0.05), (0.50, -0.22), (0.70, -0.07), (0.86, -0.15), (1.0, -0.02)):
            far.lineTo(frame.left() + w * fx, hy + h * dy)
        far.lineTo(frame.right(), frame.bottom())
        far.lineTo(frame.left(), frame.bottom())
        far.closeSubpath()
        painter.setBrush(_c(bg_hex, 66))
        painter.drawPath(far)
        # Near ridge
        near = QPainterPath()
        near.moveTo(frame.left(), hy + h * 0.05)
        for fx, dy in ((0.20, -0.09), (0.42, 0.00), (0.65, -0.11), (0.88, -0.03), (1.0, 0.03)):
            near.lineTo(frame.left() + w * fx, hy + h * dy)
        near.lineTo(frame.right(), frame.bottom())
        near.lineTo(frame.left(), frame.bottom())
        near.closeSubpath()
        painter.setBrush(_c(bg_hex, 96))
        painter.drawPath(near)
        # Ground plane + crisp horizon
        painter.setBrush(_c(bg_hex, 54))
        painter.drawRect(QRectF(frame.left(), hy, w, frame.bottom() - hy))
        painter.setPen(QPen(QColor(255, 255, 255, 115), max(1.0, h * 0.004)))
        painter.drawLine(QPointF(frame.left(), hy), QPointF(frame.right(), hy))

    elif motif == "city_street":
        cx = frame.center().x()
        # Left & right buildings receding to horizon
        bld_specs = (
            (0.00, 0.13, 0.56), (0.11, 0.10, 0.40), (0.20, 0.09, 0.28),
            (0.71, 0.09, 0.30), (0.79, 0.11, 0.44), (0.88, 0.13, 0.58),
        )
        for bx_f, bw_f, bh_f in bld_specs:
            bx = frame.left() + w * bx_f
            bw = w * bw_f
            bh = h * bh_f
            by = max(frame.top() + h * 0.02, hy - bh + h * 0.04)
            painter.setBrush(_mix(bg_hex, "#1F2937", 0.34))
            painter.drawRect(QRectF(bx, by, bw, max(8.0, hy - by + h * 0.06)))
            # Warm lit window grid
            if w >= 140:
                painter.setBrush(QColor(255, 234, 178, 125))
                cols = max(2, int(bw / max(8.0, w * 0.032)))
                rows = max(2, int((hy - by) / max(8.0, h * 0.075)))
                for r in range(min(5, rows)):
                    for c in range(min(3, cols)):
                        wx = bx + bw * (0.18 + c * 0.28)
                        wy = by + h * (0.04 + r * 0.07)
                        if wy + h * 0.035 < hy:
                            painter.drawRect(QRectF(wx, wy, bw * 0.14, h * 0.032))
        # Distant skyline strip
        painter.setBrush(_c(bg_hex, 85))
        painter.drawRect(QRectF(frame.left() + w * 0.28, hy - h * 0.16, w * 0.44, h * 0.18))
        # Perspective road
        road = QPolygonF([
            QPointF(cx - w * 0.08, hy),
            QPointF(cx + w * 0.08, hy),
            QPointF(frame.right() - w * 0.08, frame.bottom()),
            QPointF(frame.left() + w * 0.08, frame.bottom()),
        ])
        painter.setBrush(_mix(bg_hex, "#242B35", 0.45))
        painter.drawPolygon(road)
        painter.setPen(QPen(QColor(255, 245, 210, 145), max(1.0, h * 0.006), Qt.PenStyle.DashLine))
        painter.drawLine(QPointF(cx, hy), QPointF(cx, frame.bottom()))

    elif motif == "classroom":
        # Back wall chalkboard
        board = QRectF(frame.left() + w * 0.30, frame.top() + h * 0.18, w * 0.48, h * 0.30)
        painter.setBrush(QColor("#2F4B43"))
        painter.setPen(QPen(QColor("#B9966E"), max(1.5, h * 0.01)))
        painter.drawRoundedRect(board, 3, 3)
        # Tall sunlit windows on left wall
        painter.setPen(Qt.PenStyle.NoPen)
        for idx in range(3):
            wx = frame.left() + w * (0.03 + idx * 0.085)
            wy = frame.top() + h * (0.12 + idx * 0.025)
            ww = w * 0.068
            wh = h * 0.38
            painter.setBrush(QColor(255, 251, 235, 195))
            painter.drawRect(QRectF(wx, wy, ww, wh))
            # Diagonal sunlit beam
            shaft = QPolygonF([
                QPointF(wx, wy + wh),
                QPointF(wx + ww, wy + wh),
                QPointF(wx + ww + w * 0.24, frame.bottom()),
                QPointF(wx + w * 0.14, frame.bottom()),
            ])
            painter.setBrush(QColor(255, 244, 196, 36))
            painter.drawPolygon(shaft)
        # Floor & desk row silhouettes
        painter.setBrush(_mix(bg_hex, "#6B5641", 0.42))
        painter.drawRect(QRectF(frame.left(), hy, w, frame.bottom() - hy))
        painter.setBrush(_mix(bg_hex, "#3E3228", 0.46))
        for dx in (0.18, 0.42, 0.66):
            painter.drawRect(QRectF(frame.left() + w * dx, hy + h * 0.04, w * 0.15, h * 0.045))

    elif motif == "hallway":
        vp = QPointF(frame.center().x(), frame.top() + h * 0.44)
        # Side walls & floor shading
        left_wall = QPolygonF([frame.topLeft(), vp, frame.bottomLeft()])
        right_wall = QPolygonF([frame.topRight(), vp, frame.bottomRight()])
        floor_poly = QPolygonF([frame.bottomLeft(), vp, frame.bottomRight()])
        painter.setBrush(_c(bg_hex, 62))
        painter.drawPolygon(left_wall)
        painter.drawPolygon(right_wall)
        painter.setBrush(_mix(bg_hex, "#373028", 0.36))
        painter.drawPolygon(floor_poly)
        # Ceiling light strips
        for frac in (0.16, 0.34, 0.56):
            ly = frame.top() + (vp.y() - frame.top()) * frac
            lw = w * (0.28 * (1.0 - frac * 0.68))
            painter.setBrush(QColor(255, 250, 232, 165))
            painter.drawRect(QRectF(vp.x() - lw * 0.5, ly, lw, max(2.0, h * 0.022)))
        # Recessed perspective frame lines
        painter.setPen(QPen(_mix(bg_hex, "#FFFFFF", 0.35), max(1.0, h * 0.005)))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for corner in (frame.topLeft(), frame.topRight(), frame.bottomLeft(), frame.bottomRight()):
            painter.drawLine(corner, vp)
        for frac in (0.26, 0.50, 0.72):
            rw, rh = w * frac, h * frac * 0.90
            painter.drawRect(QRectF(vp.x() - rw * 0.5, vp.y() - rh * 0.44, rw, rh))

    elif motif == "sea_horizon":
        sun_c = QPointF(frame.left() + w * 0.52, max(frame.top() + h * 0.16, hy - h * 0.11))
        sr = min(w, h) * 0.095
        glow = QRadialGradient(sun_c, sr * 2.2)
        glow.setColorAt(0.0, QColor(255, 240, 196, 190))
        glow.setColorAt(1.0, QColor(255, 240, 196, 0))
        painter.setBrush(glow)
        painter.drawEllipse(sun_c, sr * 2.2, sr * 2.2)
        painter.setBrush(QColor(255, 249, 224, 220))
        painter.drawEllipse(sun_c, sr * 0.65, sr * 0.65)
        # Ocean body
        sea_grad = QLinearGradient(QPointF(0, hy), QPointF(0, frame.bottom()))
        sea_grad.setColorAt(0.0, _mix(bg_hex, "#4AA3C7", 0.35))
        sea_grad.setColorAt(1.0, _mix(bg_hex, "#163B57", 0.55))
        painter.fillRect(QRectF(frame.left(), hy, w, frame.bottom() - hy), sea_grad)
        painter.setPen(QPen(QColor(255, 248, 220, 155), max(1.0, h * 0.005)))
        painter.drawLine(QPointF(frame.left(), hy), QPointF(frame.right(), hy))
        # Shimmering reflection waves
        for i in range(6):
            wy = hy + h * (0.045 + i * 0.052)
            half_w = w * (0.045 + i * 0.018)
            painter.setPen(QPen(QColor(255, 246, 206, max(45, 160 - i * 20)), max(1.0, h * 0.006)))
            painter.drawLine(QPointF(sun_c.x() - half_w, wy), QPointF(sun_c.x() + half_w, wy))

    elif motif == "neon_night":
        # Stars
        painter.setBrush(QColor(255, 255, 255, 145))
        for sx, sy, rr in ((0.12, 0.14, 1.5), (0.28, 0.09, 1.2), (0.44, 0.18, 1.0), (0.63, 0.11, 1.6), (0.81, 0.16, 1.2), (0.91, 0.08, 1.3)):
            painter.drawEllipse(QPointF(frame.left() + w * sx, frame.top() + h * sy), rr, rr)
        # Skyline silhouette
        skyline = (
            (0.00, 0.14, 0.44), (0.13, 0.11, 0.30), (0.23, 0.12, 0.50),
            (0.35, 0.14, 0.24), (0.49, 0.12, 0.38), (0.61, 0.13, 0.54),
            (0.74, 0.11, 0.32), (0.85, 0.16, 0.46),
        )
        painter.setBrush(QColor("#111629"))
        for bx_f, bw_f, bh_f in skyline:
            bx = frame.left() + w * bx_f
            painter.drawRect(QRectF(bx, hy - h * bh_f, w * bw_f + 1, h * bh_f + h * 0.04))
        # Neon vertical sign strips & street glow reflections
        neons = ((0.16, 0.16, "#22D3EE"), (0.31, 0.24, "#F472B6"), (0.66, 0.22, "#FBBF24"), (0.86, 0.18, "#A78BFA"))
        for nx_f, nh_f, col in neons:
            nx = frame.left() + w * nx_f
            ny = hy - h * nh_f - h * 0.06
            painter.setBrush(_c(col, 55))
            painter.drawRoundedRect(QRectF(nx - w * 0.025, ny - 4, w * 0.05, h * nh_f + 8), 6, 6)
            painter.setBrush(_c(col, 215))
            painter.drawRoundedRect(QRectF(nx - w * 0.008, ny, w * 0.016, h * nh_f), 3, 3)
            # Wet pavement shimmer
            painter.setBrush(_c(col, 48))
            painter.drawEllipse(QPointF(nx, hy + h * 0.14), w * 0.05, h * 0.09)
        painter.setBrush(QColor(12, 16, 30, 175))
        painter.drawRect(QRectF(frame.left(), hy, w, frame.bottom() - hy))

    elif motif == "forest":
        # Sun shafts
        for sx in (0.28, 0.56):
            beam = QPolygonF([
                QPointF(frame.left() + w * sx, frame.top()),
                QPointF(frame.left() + w * (sx + 0.10), frame.top()),
                QPointF(frame.left() + w * (sx + 0.28), frame.bottom()),
                QPointF(frame.left() + w * (sx + 0.14), frame.bottom()),
            ])
            painter.setBrush(QColor(255, 250, 222, 34))
            painter.drawPolygon(beam)
        # Distant trunks
        for tx_f, tw_f, alpha in ((0.08, 0.045, 130), (0.22, 0.030, 92), (0.42, 0.024, 72), (0.62, 0.032, 95), (0.78, 0.042, 128), (0.91, 0.055, 155)):
            tx = frame.left() + w * tx_f
            tw = max(4.0, w * tw_f)
            painter.setBrush(_c(_mix(bg_hex, "#1B2E22", 0.52).name(), alpha))
            painter.drawRect(QRectF(tx - tw * 0.5, frame.top(), tw, frame.bottom() - frame.top()))
        # Soft canopy ellipses across top
        painter.setBrush(_c(_mix(bg_hex, "#2D5A3E", 0.35).name(), 115))
        for cx_f, cy_f, rx_f, ry_f in ((0.12, 0.06, 0.22, 0.16), (0.40, 0.03, 0.24, 0.13), (0.72, 0.05, 0.26, 0.15), (0.94, 0.08, 0.18, 0.14)):
            painter.drawEllipse(QPointF(frame.left() + w * cx_f, frame.top() + h * cy_f), w * rx_f, h * ry_f)
        # Forest floor
        painter.setBrush(_c(_mix(bg_hex, "#223626", 0.48).name(), 145))
        painter.drawRect(QRectF(frame.left(), hy, w, frame.bottom() - hy))

    elif motif == "interior":
        # Wainscot panel band & floor
        wainscot_y = hy - h * 0.12
        painter.setBrush(_mix(bg_hex, "#9C7B5C", 0.22))
        painter.drawRect(QRectF(frame.left(), wainscot_y, w, hy - wainscot_y))
        painter.setBrush(_mix(bg_hex, "#4A3628", 0.46))
        painter.drawRect(QRectF(frame.left(), hy, w, frame.bottom() - hy))
        # Wall art frame
        art = QRectF(frame.left() + w * 0.38, frame.top() + h * 0.16, w * 0.22, h * 0.22)
        painter.setBrush(_mix(bg_hex, "#FAF3E8", 0.45))
        painter.setPen(QPen(_mix(bg_hex, "#4A3728", 0.45), max(1.5, h * 0.01)))
        painter.drawRect(art)
        # Warm floor lamp glow on left
        painter.setPen(Qt.PenStyle.NoPen)
        lc = QPointF(frame.left() + w * 0.16, frame.top() + h * 0.28)
        lg = QRadialGradient(lc, min(w, h) * 0.28)
        lg.setColorAt(0.0, QColor(255, 224, 156, 155))
        lg.setColorAt(1.0, QColor(255, 224, 156, 0))
        painter.setBrush(lg)
        painter.drawEllipse(lc, min(w, h) * 0.28, min(w, h) * 0.28)
        painter.setBrush(QColor("#FFF3D1"))
        painter.drawPolygon(QPolygonF([
            QPointF(lc.x() - w * 0.032, lc.y() - h * 0.04),
            QPointF(lc.x() + w * 0.032, lc.y() - h * 0.04),
            QPointF(lc.x() + w * 0.048, lc.y() + h * 0.04),
            QPointF(lc.x() - w * 0.048, lc.y() + h * 0.04),
        ]))
        painter.setPen(QPen(_mix(bg_hex, "#3A2C22", 0.55), max(1.5, h * 0.008)))
        painter.drawLine(QPointF(lc.x(), lc.y() + h * 0.04), QPointF(lc.x(), hy + h * 0.05))

    # Overlay symmetry accents cleanly so corridor / reflection always read
    if tmpl == "symmetry":
        mode = p.get("sym_mode", "vertical_axis")
        cx = frame.center().x()
        if mode == "corridor" and motif != "hallway":
            vp = QPointF(cx, frame.y() + h * 0.44)
            painter.setPen(QPen(_c(bg_hex, 120), max(1.0, h * 0.005)))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for corner in (frame.topLeft(), frame.topRight(), frame.bottomLeft(), frame.bottomRight()):
                painter.drawLine(corner, vp)
            for frac in (0.28, 0.52):
                rw, rh = w * frac, h * frac
                painter.drawRect(QRectF(vp.x() - rw * 0.5, vp.y() - rh * 0.45, rw, rh))
        elif mode == "reflection":
            ry = frame.y() + h * 0.58
            painter.setBrush(_c(bg_hex, 68))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRect(QRectF(frame.left(), ry, w, frame.bottom() - ry))
            painter.setPen(QPen(QColor(255, 255, 255, 150), max(1.0, h * 0.005), Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(frame.left(), ry), QPointF(frame.right(), ry))

    painter.restore()


# ---------------------------------------------------------------------------
# Composition Guides & Interactive Anchors (all 10 templates)
# ---------------------------------------------------------------------------

def _draw_guides(
    painter: QPainter,
    frame: QRectF,
    spec: Dict[str, Any],
    show_labels: bool,
    show_anchors: bool,
    hovered_anchor: Optional[str],
) -> None:
    tmpl = spec["template"]
    p = spec["params"]
    w, h = frame.width(), frame.height()
    line_w = max(0.8, h * 0.004)
    painter.save()

    if tmpl == "rule_of_thirds":
        pen = QPen(QColor(255, 255, 255, 132), line_w, Qt.PenStyle.DashLine)
        painter.setPen(pen)
        for frac in (1 / 3.0, 2 / 3.0):
            x = frame.x() + w * frac
            y = frame.y() + h * frac
            painter.drawLine(QPointF(x, frame.top()), QPointF(x, frame.bottom()))
            painter.drawLine(QPointF(frame.left(), y), QPointF(frame.right(), y))

    elif tmpl == "center":
        cx, cy = frame.center().x(), frame.y() + h * _third_y(p.get("vertical", "middle"))
        vig = p.get("vignette", "soft")
        if vig in ("soft", "strong"):
            rg = QRadialGradient(QPointF(cx, cy), max(w, h) * 0.62)
            rg.setColorAt(0.32, QColor(0, 0, 0, 0))
            rg.setColorAt(1.0, QColor(12, 16, 24, 92 if vig == "soft" else 168))
            painter.fillRect(frame, rg)
        painter.setPen(QPen(QColor(255, 255, 255, 128), line_w, Qt.PenStyle.DashLine))
        painter.drawLine(QPointF(cx, frame.top()), QPointF(cx, frame.bottom()))
        painter.drawLine(QPointF(frame.left(), cy), QPointF(frame.right(), cy))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        r = min(w, h) * 0.24
        painter.drawEllipse(QPointF(cx, cy), r, r)

    elif tmpl == "symmetry":
        pen = QPen(QColor(255, 255, 255, 160), line_w * 1.2, Qt.PenStyle.DashLine)
        painter.setPen(pen)
        cx = frame.center().x()
        painter.drawLine(QPointF(cx, frame.top()), QPointF(cx, frame.bottom()))

    elif tmpl == "negative_space":
        side = p.get("space_side", "right")
        ratio = max(40, min(75, int(p.get("space_ratio", 60)))) / 100.0
        if side == "left":
            zone = QRectF(frame.left(), frame.top(), w * ratio, h)
        elif side == "right":
            zone = QRectF(frame.right() - w * ratio, frame.top(), w * ratio, h)
        else:
            zone = QRectF(frame.left(), frame.top(), w, h * ratio)
        painter.setBrush(QColor(255, 255, 255, 42))
        painter.setPen(QPen(QColor(255, 255, 255, 145), line_w, Qt.PenStyle.DashLine))
        painter.drawRect(zone.adjusted(2, 2, -2, -2))
        if show_labels and w >= 190:
            _draw_pill_label(painter, zone.center(), f"{int(round(ratio * 100))}%", "#64748B", max(9.0, h * 0.036), centered=True, dark_bg=False)

    elif tmpl == "low_angle":
        vp = QPointF(frame.x() + w * _anchor_nx(p.get("anchor", "center")), frame.top() + h * (0.04 if p.get("tilt") == "dramatic" else 0.14))
        painter.setPen(QPen(QColor(255, 255, 255, 125), line_w, Qt.PenStyle.DashLine))
        for fx in (0.0, 0.25, 0.75, 1.0):
            painter.drawLine(QPointF(frame.left() + w * fx, frame.bottom()), vp)

    elif tmpl == "high_angle":
        vp = QPointF(frame.x() + w * _anchor_nx(p.get("anchor", "center")), frame.bottom() - h * (0.02 if p.get("tilt") == "dramatic" else 0.08))
        painter.setPen(QPen(QColor(255, 255, 255, 118), line_w, Qt.PenStyle.DashLine))
        for fx in (0.0, 0.25, 0.75, 1.0):
            painter.drawLine(QPointF(frame.left() + w * fx, frame.top()), vp)
        for fy in (0.36, 0.56, 0.76):
            painter.drawLine(QPointF(frame.left(), frame.top() + h * fy), QPointF(frame.right(), frame.top() + h * fy))

    elif tmpl == "pov":
        cx, cy = frame.center().x(), frame.center().y()
        painter.setPen(QPen(QColor(255, 255, 255, 140), max(1.0, line_w * 1.1)))
        cr = min(w, h) * 0.04
        painter.drawLine(QPointF(cx - cr, cy), QPointF(cx + cr, cy))
        painter.drawLine(QPointF(cx, cy - cr), QPointF(cx, cy + cr))
        if p.get("pov_frame") == "viewfinder":
            m = min(w, h) * 0.08
            bl = min(w, h) * 0.09
            painter.setPen(QPen(QColor(255, 255, 255, 210), max(1.6, line_w * 1.8)))
            # Four corner brackets
            for x0, y0, sx, sy in (
                (frame.left() + m, frame.top() + m, 1, 1),
                (frame.right() - m, frame.top() + m, -1, 1),
                (frame.left() + m, frame.bottom() - m, 1, -1),
                (frame.right() - m, frame.bottom() - m, -1, -1),
            ):
                painter.drawLine(QPointF(x0, y0), QPointF(x0 + sx * bl, y0))
                painter.drawLine(QPointF(x0, y0), QPointF(x0, y0 + sy * bl))
            # Subtle REC indicator dot at top-right
            if w >= 180:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#EF4444"))
                painter.drawEllipse(QPointF(frame.right() - m - bl * 0.35, frame.top() + m + bl * 0.28), max(3.0, h * 0.012), max(3.0, h * 0.012))

    elif tmpl == "diagonal":
        bl_tr = p.get("diag_dir", "bl_tr") == "bl_tr"
        p1 = QPointF(frame.left(), frame.bottom()) if bl_tr else QPointF(frame.left(), frame.top())
        p2 = QPointF(frame.right(), frame.top()) if bl_tr else QPointF(frame.right(), frame.bottom())
        painter.setPen(QPen(QColor(255, 255, 255, 165), max(1.2, line_w * 1.4), Qt.PenStyle.DashLine))
        painter.drawLine(p1, p2)
        painter.setPen(QPen(QColor(255, 255, 255, 80), line_w, Qt.PenStyle.DotLine))
        for off in (-0.22, 0.22):
            painter.drawLine(QPointF(p1.x() + w * off, p1.y()), QPointF(p2.x() + w * off, p2.y()))

    # Interactive anchor dots ONLY in live viewfinder editing mode
    if show_anchors and w >= 220:
        anchors = compute_interactive_anchors(spec, frame)
        for key, pt, _lbl in anchors:
            is_hov = (hovered_anchor == key)
            r = max(4.5, h * (0.023 if is_hov else 0.015))
            painter.setPen(QPen(QColor("#2E8B7A" if is_hov else "#FFFFFF"), max(1.2, line_w * 1.4)))
            painter.setBrush(QColor(46, 139, 122, 195 if is_hov else 80))
            painter.drawEllipse(pt, r, r)
    painter.restore()


def _facing_angle_deg(facing: str) -> Optional[float]:
    return {
        "left": 180.0,
        "three_quarter_left": 152.0,
        "right": 0.0,
        "three_quarter_right": 28.0,
        "over_shoulder_look": 140.0,
    }.get(facing)


# ---------------------------------------------------------------------------
# Character figure renderer with 5 distinct Shot Framings
# ---------------------------------------------------------------------------

def _draw_character_figure(
    painter: QPainter,
    center: QPointF,
    frame: QRectF,
    scale_h: float,
    color_hex: str,
    facing: str,
    framing: str = "half_body",
    avatar_pixmap=None,
    blurred: bool = False,
    opacity: float = 1.0,
    label: str = "",
    font_px: float = 11.0,
    show_label: bool = True,
) -> None:
    painter.save()
    painter.setOpacity(max(0.15, min(1.0, opacity)))
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    # Framing-specific silhouette geometry
    if framing == "full_body":
        sh = scale_h * 1.18
        head_r = sh * 0.115
        head_c = QPointF(center.x(), center.y() - sh * 0.36)
        neck_w = head_r * 0.48
        sh_top_y = head_c.y() + head_r * 1.05
        waist_y = sh_top_y + sh * 0.30
        foot_y = sh_top_y + sh * 0.66
        shoulder_hw = sh * 0.14
        waist_hw = sh * 0.115
        body_path = QPainterPath()
        body_path.moveTo(center.x() - shoulder_hw, waist_y - sh * 0.04)
        body_path.quadTo(center.x() - shoulder_hw, sh_top_y, center.x() - neck_w, sh_top_y)
        body_path.lineTo(center.x() + neck_w, sh_top_y)
        body_path.quadTo(center.x() + shoulder_hw, sh_top_y, center.x() + shoulder_hw, waist_y - sh * 0.04)
        body_path.lineTo(center.x() + waist_hw * 1.18, waist_y + sh * 0.08)
        body_path.lineTo(center.x() + waist_hw * 0.90, foot_y)
        body_path.lineTo(center.x() + waist_hw * 0.20, foot_y)
        body_path.lineTo(center.x() + waist_hw * 0.12, waist_y + sh * 0.08)
        body_path.lineTo(center.x() - waist_hw * 0.12, waist_y + sh * 0.08)
        body_path.lineTo(center.x() - waist_hw * 0.20, foot_y)
        body_path.lineTo(center.x() - waist_hw * 0.90, foot_y)
        body_path.lineTo(center.x() - waist_hw * 1.18, waist_y + sh * 0.08)
        body_path.closeSubpath()
        # Ground shadow
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 60))
        painter.drawEllipse(QPointF(center.x(), foot_y + 2.0), shoulder_hw * 1.05, max(2.5, sh * 0.032))
        badge_cy = (sh_top_y + waist_y) * 0.5
        cone_scale = sh * 0.52

    elif framing == "knees":
        sh = scale_h * 1.10
        head_r = sh * 0.145
        head_c = QPointF(center.x(), center.y() - sh * 0.30)
        neck_w = head_r * 0.48
        sh_top_y = head_c.y() + head_r * 1.02
        bot_y = sh_top_y + sh * 0.58
        shoulder_hw = sh * 0.20
        body_path = QPainterPath()
        body_path.moveTo(center.x() - shoulder_hw * 0.88, bot_y)
        body_path.lineTo(center.x() - shoulder_hw, sh_top_y + sh * 0.08)
        body_path.quadTo(center.x() - shoulder_hw, sh_top_y, center.x() - neck_w, sh_top_y)
        body_path.lineTo(center.x() + neck_w, sh_top_y)
        body_path.quadTo(center.x() + shoulder_hw, sh_top_y, center.x() + shoulder_hw, sh_top_y + sh * 0.08)
        body_path.lineTo(center.x() + shoulder_hw * 0.88, bot_y)
        body_path.lineTo(center.x() + shoulder_hw * 0.16, bot_y)
        body_path.lineTo(center.x(), bot_y - sh * 0.18)
        body_path.lineTo(center.x() - shoulder_hw * 0.16, bot_y)
        body_path.closeSubpath()
        badge_cy = sh_top_y + sh * 0.20
        cone_scale = sh * 0.58

    elif framing == "bust":
        sh = scale_h * 1.24
        head_r = sh * 0.24
        head_c = QPointF(center.x(), center.y() - sh * 0.16)
        neck_w = head_r * 0.52
        sh_top_y = head_c.y() + head_r * 0.94
        bot_y = max(frame.bottom() + 4.0, head_c.y() + sh * 0.72)
        shoulder_hw = sh * 0.44
        body_path = QPainterPath()
        body_path.moveTo(center.x() - shoulder_hw, bot_y)
        body_path.lineTo(center.x() - shoulder_hw, sh_top_y + shoulder_hw * 0.42)
        body_path.quadTo(center.x() - shoulder_hw, sh_top_y, center.x() - neck_w, sh_top_y)
        body_path.lineTo(center.x() + neck_w, sh_top_y)
        body_path.quadTo(center.x() + shoulder_hw, sh_top_y, center.x() + shoulder_hw, sh_top_y + shoulder_hw * 0.42)
        body_path.lineTo(center.x() + shoulder_hw, bot_y)
        body_path.closeSubpath()
        badge_cy = (sh_top_y + min(bot_y, frame.bottom())) * 0.5
        cone_scale = sh * 0.68

    elif framing == "head_closeup":
        head_r = min(frame.width() * 0.26, frame.height() * 0.30) * max(0.65, min(1.05, scale_h / max(1.0, frame.height() * 0.46)))
        head_cy = max(frame.top() + frame.height() * 0.19 + head_r, min(frame.bottom() - head_r * 0.95, center.y() - head_r * 0.06))
        head_c = QPointF(center.x(), head_cy)
        neck_hw = head_r * 0.52
        sh_top_y = head_c.y() + head_r * 0.88
        bot_y = frame.bottom() + 8.0
        shoulder_hw = head_r * 1.65
        body_path = QPainterPath()
        body_path.moveTo(center.x() - shoulder_hw, bot_y)
        body_path.quadTo(center.x() - shoulder_hw * 0.86, sh_top_y + head_r * 0.12, center.x() - neck_hw, sh_top_y)
        body_path.lineTo(center.x() + neck_hw, sh_top_y)
        body_path.quadTo(center.x() + shoulder_hw * 0.86, sh_top_y + head_r * 0.12, center.x() + shoulder_hw, bot_y)
        body_path.closeSubpath()
        badge_cy = (sh_top_y + frame.bottom()) * 0.5
        cone_scale = head_r * 2.55

    else:  # half_body (default)
        sh = scale_h
        head_r = sh * 0.22
        head_c = QPointF(center.x(), center.y() - sh * 0.22)
        neck_w = head_r * 0.52
        sh_top_y = head_c.y() + head_r * 0.94
        bot_y = head_c.y() + sh * 0.72
        shoulder_hw = sh * 0.40
        body_path = QPainterPath()
        body_path.moveTo(center.x() - shoulder_hw, bot_y)
        body_path.lineTo(center.x() - shoulder_hw, sh_top_y + shoulder_hw * 0.46)
        body_path.quadTo(center.x() - shoulder_hw, sh_top_y, center.x() - neck_w * 1.05, sh_top_y)
        body_path.lineTo(center.x() + neck_w * 1.05, sh_top_y)
        body_path.quadTo(center.x() + shoulder_hw, sh_top_y, center.x() + shoulder_hw, sh_top_y + shoulder_hw * 0.46)
        body_path.lineTo(center.x() + shoulder_hw, bot_y)
        body_path.closeSubpath()
        badge_cy = (sh_top_y + bot_y) * 0.5
        cone_scale = sh * 0.72

    body_color = _mix(color_hex, "#1E2530", 0.35 if facing == "back" or blurred else 0.08)
    outline_color = QColor(255, 255, 255, 138 if blurred else 225)
    painter.setPen(QPen(outline_color, max(1.1, head_r * 0.09)))
    painter.setBrush(_c(body_color.name(), 196 if blurred else 234))
    painter.drawPath(body_path)

    # Gaze cone & directional facing arrow
    if not blurred:
        angle = _facing_angle_deg(facing)
        if angle is not None:
            rad = math.radians(angle)
            dx, dy = math.cos(rad), math.sin(rad) * 0.35
            perp_x, perp_y = -dy, dx
            tip = QPointF(head_c.x() + dx * cone_scale, head_c.y() + dy * cone_scale)
            spread = cone_scale * 0.32
            p1 = QPointF(head_c.x() + dx * head_r * 0.90, head_c.y() + dy * head_r * 0.90)
            p2 = QPointF(tip.x() + perp_x * spread, tip.y() + perp_y * spread)
            p3 = QPointF(tip.x() - perp_x * spread, tip.y() - perp_y * spread)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 232, 163, 95))
            painter.drawPolygon(QPolygonF([p1, p2, p3]))

            arrow_end = QPointF(head_c.x() + dx * cone_scale * 0.75, head_c.y() + dy * cone_scale * 0.75)
            arrow_pen = QPen(QColor("#FFF8E1"), max(1.5, head_r * 0.14), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(arrow_pen)
            painter.drawLine(p1, arrow_end)
            ah = max(5.0, head_r * 0.45)
            left_w = QPointF(arrow_end.x() - dx * ah + perp_x * ah * 0.55, arrow_end.y() - dy * ah + perp_y * ah * 0.55)
            right_w = QPointF(arrow_end.x() - dx * ah - perp_x * ah * 0.55, arrow_end.y() - dy * ah - perp_y * ah * 0.55)
            painter.setBrush(QColor("#FFF8E1"))
            painter.drawPolygon(QPolygonF([arrow_end, left_w, right_w]))
        elif facing == "front":
            painter.setPen(QPen(QColor(255, 248, 225, 190), max(1.1, head_r * 0.08)))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(head_c, head_r * 1.22, head_r * 1.22)
        elif facing == "back":
            painter.setPen(QPen(QColor(255, 255, 255, 105), max(1.0, head_r * 0.08), Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(head_c, head_r * 1.16, head_r * 1.16)

    # Head circle (avatar if bound & non-back)
    head_rect = QRectF(head_c.x() - head_r, head_c.y() - head_r, head_r * 2, head_r * 2)
    clip = QPainterPath()
    clip.addEllipse(head_rect)
    painter.save()
    painter.setClipPath(clip)
    if avatar_pixmap is not None and not avatar_pixmap.isNull() and facing != "back":
        painter.drawPixmap(head_rect.toRect(), avatar_pixmap)
        if blurred:
            painter.fillRect(head_rect, QColor(20, 24, 30, 90))
    else:
        painter.fillRect(head_rect, _mix(color_hex, "#1E2530", 0.45 if facing == "back" else 0.05))
    painter.restore()
    painter.setPen(QPen(outline_color, max(1.3, head_r * 0.11)))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(head_rect)

    if facing == "back" and avatar_pixmap is not None and not avatar_pixmap.isNull() and not blurred:
        br = max(6.0, head_r * 0.56)
        badge_r = QRectF(center.x() - br, badge_cy - br, br * 2, br * 2)
        bclip = QPainterPath()
        bclip.addEllipse(badge_r)
        painter.save()
        painter.setClipPath(bclip)
        painter.drawPixmap(badge_r.toRect(), avatar_pixmap)
        painter.restore()

    if show_label and label:
        pill_y = max(frame.top() + font_px * 1.35 + frame.height() * 0.08, head_rect.top() - max(10.0, font_px * 1.05))
        _draw_pill_label(
            painter,
            QPointF(center.x(), pill_y),
            label,
            color_hex,
            font_px,
            centered=True,
        )
    painter.restore()


# ---------------------------------------------------------------------------
# Subject layer with multi-character depth ordering & collision nudging
# ---------------------------------------------------------------------------

def _draw_subject_layer(
    painter: QPainter,
    frame: QRectF,
    spec: Dict[str, Any],
    characters_map: Dict[str, CharacterAsset],
    resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    show_labels: bool,
    dpr: float,
    lang: str,
) -> None:
    slot = spec["slots"]["subject"]
    pt = _subject_anchor_point(spec, frame)
    tmpl = spec["template"]
    w, h = frame.width(), frame.height()
    base_scale = h * (0.46 if tmpl != "negative_space" else 0.36)
    if tmpl == "low_angle":
        base_scale *= 1.08
    elif tmpl == "high_angle":
        base_scale *= 0.86
    font_px = max(9.0, h * 0.034)

    if slot["kind"] != "character":
        short = describe_slot_short(slot, characters_map, lang)
        bw = max(36.0, w * 0.16)
        bh = max(28.0, h * 0.24)
        rect = QRectF(pt.x() - bw * 0.5, pt.y() - bh * 0.5, bw, bh)
        painter.save()
        painter.setPen(QPen(QColor(255, 255, 255, 210), max(1.2, h * 0.006)))
        painter.setBrush(_c(slot["color"], 210))
        painter.drawRoundedRect(rect, 8, 8)
        painter.restore()
        if show_labels and w >= 190:
            _draw_pill_label(painter, pt, f"B · {short}", slot["color"], font_px, centered=True)
        return

    extras: List[Dict[str, Any]] = slot.get("extra_characters") or []
    entries: List[Dict[str, Any]] = [
        {
            "character_id": slot.get("character_id"),
            "facing": slot.get("facing", "front"),
            "framing": slot.get("framing", "half_body"),
            "color": slot.get("color", "#2E8B7A"),
            "center": QPointF(pt.x(), pt.y()),
            "scale_mul": 1.0,
            "depth": 1,
            "opacity": 1.0,
            "prefix": "B1" if extras else "B",
        }
    ]

    for idx, ex in enumerate(extras):
        pos = ex.get("position", "right")
        if pos == "left":
            cx, cy, depth, smul, op = pt.x() - w * 0.22, pt.y() + h * 0.02, 1, 0.94, 1.0
        elif pos == "right":
            cx, cy, depth, smul, op = pt.x() + w * 0.22, pt.y() + h * 0.02, 1, 0.94, 1.0
        elif pos == "center":
            cx, cy, depth, smul, op = frame.center().x(), pt.y() + h * 0.02, 1, 0.96, 1.0
        elif pos == "back_left":
            cx, cy, depth, smul, op = frame.left() + w * 0.27, pt.y() - h * 0.06, 0, 0.78, 0.88
        else:  # back_right
            cx, cy, depth, smul, op = frame.left() + w * 0.73, pt.y() - h * 0.06, 0, 0.78, 0.88
        cx = max(frame.left() + w * 0.13, min(frame.right() - w * 0.13, cx))
        entries.append({
            "character_id": ex.get("character_id"),
            "facing": ex.get("facing", "three_quarter_left"),
            "framing": ex.get("framing", "half_body"),
            "color": ex.get("color", "#5B7FA6"),
            "center": QPointF(cx, cy),
            "scale_mul": smul,
            "depth": depth,
            "opacity": op,
            "prefix": f"B{idx + 2}",
        })

    # Gentle horizontal separation so same-depth characters never stack on top of each other
    min_dx = w * 0.16
    for depth_val in (0, 1):
        group = [e for e in entries if e["depth"] == depth_val]
        group.sort(key=lambda e: e["center"].x())
        for i in range(1, len(group)):
            prev_x = group[i - 1]["center"].x()
            cur_x = group[i]["center"].x()
            if cur_x - prev_x < min_dx:
                shift = (min_dx - (cur_x - prev_x)) * 0.5
                group[i - 1]["center"].setX(max(frame.left() + w * 0.11, prev_x - shift))
                group[i]["center"].setX(min(frame.right() - w * 0.11, cur_x + shift))

    # Draw back plane first, front plane on top
    entries.sort(key=lambda e: e["depth"])
    for item in entries:
        cid = item["character_id"]
        char = characters_map.get(cid) if cid else None
        color_hex = get_character_color(char.color_key) if char is not None else item["color"]
        short = (char.name or char.alias or "?") if char is not None else (
            "通用人物" if lang == "zh" else ("人物" if lang == "ja" else "Character")
        )
        eff_scale = base_scale * item["scale_mul"] * (0.90 if len(entries) >= 3 and item["framing"] == "half_body" else 1.0)
        pm = None
        if char is not None:
            px_sz = max(24, int(round(eff_scale * (0.72 if item["framing"] == "head_closeup" else 0.48))))
            pm = render_avatar_pixmap(
                image_path=resolve_image_path(char),
                size=px_sz,
                radius=px_sz // 2,
                dpr=dpr,
                fallback_color=color_hex,
                fallback_char=char.name or char.alias or "?",
            )
        _draw_character_figure(
            painter,
            center=item["center"],
            frame=frame,
            scale_h=eff_scale,
            color_hex=color_hex,
            facing=item["facing"],
            framing=item["framing"],
            avatar_pixmap=pm,
            opacity=item["opacity"],
            label=f"{item['prefix']} · {short}",
            font_px=font_px,
            show_label=show_labels and w >= 190,
        )


# ---------------------------------------------------------------------------
# Foreground visual motifs (8 distinct stylized overlays + POV hands)
# ---------------------------------------------------------------------------

def _draw_foreground_motif(painter: QPainter, frame: QRectF, motif: str, fg_hex: str, frac: float) -> None:
    w, h = frame.width(), frame.height()
    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)

    if motif == "roadside_tree":
        trunk_w = max(8.0, w * (0.055 + frac * 0.14))
        painter.setBrush(_c(_mix(fg_hex, "#2E241E", 0.35).name(), 200))
        painter.drawRect(QRectF(frame.left() - 2, frame.top(), trunk_w, h))
        painter.setBrush(_c(_mix(fg_hex, "#2F5B42", 0.25).name(), 175))
        r = max(16.0, min(w, h) * (0.14 + frac * 0.42))
        painter.drawEllipse(QPointF(frame.left() + r * 0.35, frame.top() + r * 0.12), r * 0.95, r * 0.65)
        painter.drawEllipse(QPointF(frame.left() + r * 0.95, frame.top() + r * 0.05), r * 0.65, r * 0.48)
        painter.drawEllipse(QPointF(frame.left() + trunk_w * 0.9, frame.top() + r * 0.55), r * 0.52, r * 0.38)

    elif motif == "door_frame":
        bw = max(10.0, w * frac * 0.44)
        bh = max(8.0, h * frac * 0.28)
        painter.setBrush(_c(_mix(fg_hex, "#2C2018", 0.35).name(), 210))
        painter.drawRect(QRectF(frame.left(), frame.top(), bw, h))
        painter.drawRect(QRectF(frame.left(), frame.top(), w, bh))

    elif motif == "window_frame":
        bw = max(10.0, w * frac * 0.34)
        painter.setBrush(_c(_mix(fg_hex, "#27323F", 0.25).name(), 195))
        painter.drawRect(QRectF(frame.left(), frame.top(), bw, h))
        painter.drawRect(QRectF(frame.left(), frame.bottom() - bw * 0.6, w, bw * 0.6))
        mul = max(3.0, bw * 0.18)
        painter.drawRect(QRectF(frame.left() + bw * 0.42, frame.top(), mul, h))
        painter.drawRect(QRectF(frame.left(), frame.center().y(), w * (0.35 + frac * 0.5), mul))

    elif motif == "blurred_crowd":
        painter.setBrush(_c(_mix(fg_hex, "#1B202A", 0.40).name(), 158))
        for cx_f, scale_m in ((0.12, 0.95), (0.30, 0.72), (0.86, 1.05)):
            hr = max(10.0, h * (0.065 + frac * 0.11) * scale_m)
            cx = frame.left() + w * cx_f
            cy = frame.bottom() - h * (0.08 + frac * 0.18) * scale_m
            painter.drawEllipse(QPointF(cx, cy - hr * 0.9), hr, hr)
            painter.drawEllipse(QPointF(cx, frame.bottom() + hr * 0.1), hr * 1.9, hr * 2.2)

    elif motif == "branches":
        twig_pen = QPen(_c(_mix(fg_hex, "#2B221B", 0.42).name(), 200), max(2.0, h * 0.012), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(twig_pen)
        painter.drawLine(QPointF(frame.left() - 4, frame.top() + h * 0.08), QPointF(frame.left() + w * (0.18 + frac * 0.35), frame.top() + h * (0.16 + frac * 0.14)))
        painter.drawLine(QPointF(frame.right() + 4, frame.bottom() - h * 0.14), QPointF(frame.right() - w * (0.16 + frac * 0.32), frame.bottom() - h * (0.20 + frac * 0.16)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_c(fg_hex, 185))
        lr = max(8.0, min(w, h) * (0.045 + frac * 0.08))
        for lx, ly in (
            (0.08, 0.09), (0.16, 0.16), (0.22, 0.10), (0.88, 0.80), (0.78, 0.72), (0.94, 0.74),
        ):
            painter.drawEllipse(QPointF(frame.left() + w * lx, frame.top() + h * ly), lr * 1.25, lr * 0.68)

    elif motif == "table_cup":
        tab_h = max(16.0, h * (0.10 + frac * 0.38))
        painter.setBrush(_c(_mix(fg_hex, "#3C2B20", 0.28).name(), 200))
        painter.drawRect(QRectF(frame.left(), frame.bottom() - tab_h, w, tab_h))
        # Cup body + handle + gentle steam curls
        cw = max(16.0, w * (0.075 + frac * 0.08))
        ch = cw * 0.92
        cx = frame.left() + w * 0.17
        cy = frame.bottom() - tab_h - ch * 0.42
        painter.setBrush(QColor("#F4ECE1"))
        painter.setPen(QPen(_c(_mix(fg_hex, "#2E241E", 0.35).name(), 210), max(1.2, h * 0.006)))
        painter.drawRoundedRect(QRectF(cx, cy, cw, ch), 4, 6)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(QRectF(cx + cw - cw * 0.18, cy + ch * 0.22, cw * 0.42, ch * 0.50), -90 * 16, 180 * 16)
        painter.setPen(QPen(QColor(255, 255, 255, 145), max(1.0, h * 0.005), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for dx in (0.30, 0.62):
            sx = cx + cw * dx
            sp = QPainterPath()
            sp.moveTo(sx, cy - 3)
            sp.cubicTo(sx - 5, cy - ch * 0.35, sx + 5, cy - ch * 0.65, sx, cy - ch * 0.95)
            painter.drawPath(sp)

    elif motif == "railing":
        top_y = frame.bottom() - h * (0.14 + frac * 0.42)
        bar_col = _c(_mix(fg_hex, "#232A34", 0.40).name(), 215)
        painter.setPen(QPen(bar_col, max(3.5, h * 0.024)))
        painter.drawLine(QPointF(frame.left(), top_y), QPointF(frame.right(), top_y + h * 0.04))
        painter.setPen(QPen(bar_col, max(2.0, h * 0.011)))
        for fx in (0.08, 0.24, 0.40, 0.56, 0.72, 0.88):
            bx = frame.left() + w * fx
            by = top_y + h * 0.04 * fx
            painter.drawLine(QPointF(bx, by), QPointF(bx, frame.bottom()))

    elif motif == "rain_bokeh":
        painter.setPen(Qt.PenStyle.NoPen)
        for bx, by, br, col in (
            (0.10, 0.22, 0.08, "#93C5FD"), (0.20, 0.76, 0.11, "#FDE68A"),
            (0.84, 0.28, 0.09, "#C4B5FD"), (0.90, 0.74, 0.12, "#7DD3FC"),
            (0.06, 0.56, 0.06, "#FBCFE8"), (0.76, 0.84, 0.07, "#BAE6FD"),
        ):
            r = min(w, h) * br * (0.75 + frac * 0.9)
            painter.setBrush(_c(col, 85))
            painter.drawEllipse(QPointF(frame.left() + w * bx, frame.top() + h * by), r, r)
        painter.setPen(QPen(QColor(226, 240, 255, 115), max(1.0, h * 0.004)))
        for i in range(10):
            rx = frame.left() + w * ((i * 0.113 + 0.04) % 1.0)
            ry = frame.top() + h * ((i * 0.197 + 0.06) % 0.85)
            painter.drawLine(QPointF(rx, ry), QPointF(rx - w * 0.025, ry + h * 0.12))

    painter.restore()


def _draw_foreground_layer(
    painter: QPainter,
    frame: QRectF,
    spec: Dict[str, Any],
    characters_map: Dict[str, CharacterAsset],
    resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    show_labels: bool,
    dpr: float,
    lang: str,
) -> None:
    tmpl = spec["template"]
    p = spec["params"]
    slot = spec["slots"]["foreground"]
    fg_ratio = max(0, min(55, int(p.get("fg_ratio", 0))))
    w, h = frame.width(), frame.height()
    fg_hex = slot["color"]
    font_px = max(9.0, h * 0.034)
    fg_label = describe_slot_short(slot, characters_map, lang)

    # POV reaching hands silhouette
    if tmpl == "pov" and p.get("pov_frame") == "hands":
        frac = max(0.16, fg_ratio / 100.0)
        painter.save()
        painter.setPen(QPen(QColor(255, 255, 255, 110), max(1.2, h * 0.006)))
        painter.setBrush(_c(_mix(fg_hex, "#D8A98F", 0.55).name(), 205))
        for side_s in (-1, 1):
            bx = frame.left() + w * (0.24 if side_s == -1 else 0.76)
            arm = QPainterPath()
            arm.moveTo(bx - side_s * w * 0.11, frame.bottom() + 6)
            arm.quadTo(bx - side_s * w * 0.06, frame.bottom() - h * (0.18 + frac * 0.28), bx + side_s * w * 0.04, frame.bottom() - h * (0.14 + frac * 0.26))
            arm.lineTo(bx + side_s * w * 0.09, frame.bottom() + 6)
            arm.closeSubpath()
            painter.drawPath(arm)
        painter.restore()
        if not slot.get("text", "").strip():
            return

    if fg_ratio <= 0:
        return

    painter.save()
    if tmpl == "foreground_frame":
        shape = p.get("frame_shape", "doorway")
        blur = p.get("fg_blur", "soft")
        alpha_map = {"sharp": 235, "soft": 185, "heavy": 125, "silhouette": 245}
        base_color = QColor("#151921") if blur == "silhouette" else QColor(fg_hex)
        base_color.setAlpha(alpha_map.get(blur, 185))
        frac = fg_ratio / 100.0
        border_w = max(8.0, w * frac * 0.42)
        border_h = max(8.0, h * frac * 0.36)

        outer = QPainterPath()
        outer.addRect(frame)
        if shape == "doorway":
            hole = QPainterPath()
            hole.addRect(QRectF(frame.left() + border_w, frame.top() + border_h * 0.55, w - border_w * 2, h - border_h * 0.55))
            painter.fillPath(outer.subtracted(hole), base_color)
        elif shape == "sides":
            painter.fillRect(QRectF(frame.left(), frame.top(), border_w, h), base_color)
            painter.fillRect(QRectF(frame.right() - border_w, frame.top(), border_w, h), base_color)
        elif shape == "window":
            hole = QPainterPath()
            inner_r = QRectF(frame.left() + border_w, frame.top() + border_h, w - border_w * 2, h - border_h * 2)
            hole.addRect(inner_r)
            painter.fillPath(outer.subtracted(hole), base_color)
            mul_w = max(3.0, min(10.0, border_w * 0.14))
            painter.fillRect(QRectF(inner_r.center().x() - mul_w * 0.5, inner_r.top(), mul_w, inner_r.height()), base_color)
            painter.fillRect(QRectF(inner_r.left(), inner_r.center().y() - mul_w * 0.5, inner_r.width(), mul_w), base_color)
        elif shape == "arch":
            inner_w = max(20.0, w - border_w * 2)
            inner_h = max(20.0, h - border_h * 0.45)
            arch_x = frame.left() + border_w
            arch_top = frame.top() + border_h * 0.45
            arch_r = min(inner_w * 0.5, inner_h * 0.48)
            hole = QPainterPath()
            hole.moveTo(arch_x, frame.bottom())
            hole.lineTo(arch_x, arch_top + arch_r)
            hole.arcTo(QRectF(arch_x, arch_top, inner_w, arch_r * 2), 180, -180)
            hole.lineTo(arch_x + inner_w, frame.bottom())
            hole.closeSubpath()
            painter.fillPath(outer.subtracted(hole), base_color)
        else:  # foliage
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(base_color)
            r = max(14.0, min(w, h) * frac * 0.65)
            for cx, cy, rr in (
                (frame.left() + r * 0.25, frame.top() + r * 0.2, r * 0.9),
                (frame.left() + r * 0.95, frame.top() + r * 0.05, r * 0.68),
                (frame.right() - r * 0.2, frame.top() + r * 0.22, r * 0.85),
                (frame.right() - r * 0.9, frame.top() + r * 0.08, r * 0.62),
                (frame.left() + r * 0.15, frame.bottom() - r * 0.15, r * 0.72),
                (frame.right() - r * 0.15, frame.bottom() - r * 0.18, r * 0.72),
            ):
                painter.drawEllipse(QPointF(cx, cy), rr, rr * 0.72)

        if show_labels and w >= 190:
            fg_pill_y = frame.bottom() - max(42.0, h * 0.18)
            _draw_pill_label(painter, QPointF(frame.left() + w * 0.025, fg_pill_y), f"C · {fg_label} ({fg_ratio}%)", fg_hex, font_px, centered=False)

    elif tmpl == "over_shoulder" and slot.get("kind") == "character":
        side = p.get("shoulder_side", "left")
        frac = fg_ratio / 100.0
        scale_h = h * (0.52 + frac * 0.44)
        cx = frame.left() + w * (0.20 if side == "left" else 0.80)
        cy = frame.bottom() - scale_h * 0.46
        char = characters_map.get(slot["character_id"]) if slot.get("character_id") else None
        color_hex = get_character_color(char.color_key) if char is not None else fg_hex
        pm = None
        if char is not None:
            px_sz = max(28, int(round(scale_h * 0.42)))
            pm = render_avatar_pixmap(
                image_path=resolve_image_path(char),
                size=px_sz,
                radius=px_sz // 2,
                dpr=dpr,
                fallback_color=color_hex,
                fallback_char=char.name or char.alias or "?",
            )
        _draw_character_figure(
            painter,
            center=QPointF(cx, cy),
            frame=frame,
            scale_h=scale_h,
            color_hex=color_hex,
            facing=slot.get("facing", "back"),
            framing=slot.get("framing", "bust"),
            avatar_pixmap=pm,
            blurred=True,
            opacity=0.88,
            label=f"C · {fg_label}",
            font_px=font_px,
            show_label=show_labels and w >= 190,
        )
    else:
        frac = fg_ratio / 100.0
        motif = infer_slot_visual("foreground", slot)
        _draw_foreground_motif(painter, frame, motif, fg_hex, frac)
        if show_labels and w >= 190:
            fg_pill_y = frame.bottom() - max(42.0, h * 0.18)
            _draw_pill_label(painter, QPointF(frame.left() + w * 0.025, fg_pill_y), f"C · {fg_label} ({fg_ratio}%)", fg_hex, font_px, centered=False)
    painter.restore()


# ---------------------------------------------------------------------------
# Entrypoints
# ---------------------------------------------------------------------------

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
) -> QRectF:
    """Paint complete layered composition diagram fitted inside target_rect."""
    spec = normalize_spec(raw_spec)
    frame = fit_frame_rect(target_rect, spec["aspect_ratio"])
    guides_on = spec["show_guides"] if show_guides is None else bool(show_guides)

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    clip = QPainterPath()
    rad = min(10.0, max(4.0, frame.height() * 0.035))
    clip.addRoundedRect(frame, rad, rad)
    painter.setClipPath(clip)

    cmap = characters_map
    bg_label = describe_slot_short(spec["slots"]["background"], cmap, lang)
    bg_hex = spec["slots"]["background"]["color"]

    _draw_background_layer(painter, frame, spec)
    if guides_on:
        _draw_guides(
            painter,
            frame,
            spec,
            show_labels=show_labels,
            show_anchors=show_anchors,
            hovered_anchor=hovered_anchor,
        )
    _draw_subject_layer(painter, frame, spec, cmap, resolve_image_path, show_labels, dpr, lang)
    _draw_foreground_layer(painter, frame, spec, cmap, resolve_image_path, show_labels, dpr, lang)

    # Always render background pill ABOVE foreground frame so it is never obscured
    if show_labels and frame.width() >= 190:
        _draw_pill_label(
            painter,
            QPointF(frame.left() + frame.width() * 0.025, frame.top() + frame.height() * 0.035),
            f"A · {bg_label}",
            bg_hex,
            max(9.0, frame.height() * 0.034),
            centered=False,
        )

    # Bottom semi-transparent legend strip for PNG exports & large preview
    if show_labels and frame.width() >= 240:
        bar_h = max(20.0, min(36.0, frame.height() * 0.085))
        bar_rect = QRectF(frame.left(), frame.bottom() - bar_h, frame.width(), bar_h)
        painter.fillRect(bar_rect, QColor(15, 19, 25, 186))
        t_name = template_label(spec["template"], lang)
        b_txt = describe_slot_short(spec["slots"]["subject"], cmap, lang)
        c_txt = describe_slot_short(spec["slots"]["foreground"], cmap, lang)
        legend = f"{t_name} ({spec['aspect_ratio']})  |  A:{bg_label}  ·  B:{b_txt}  ·  C:{c_txt}"
        painter.setFont(_font(max(9.5, bar_h * 0.42), bold=True))
        painter.setPen(QColor("#F3F4F6"))
        painter.drawText(
            bar_rect.adjusted(10, 0, -10, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            painter.fontMetrics().elidedText(legend, Qt.TextElideMode.ElideRight, int(bar_rect.width() - 20)),
        )

    painter.restore()

    # Crisp frame outline
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(QPen(QColor(0, 0, 0, 48), 1.0))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(frame, rad, rad)
    painter.restore()
    return frame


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
