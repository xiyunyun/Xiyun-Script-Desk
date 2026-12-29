"""Interactive 2D top-down stage blocking map linked to the 3D Composition Desk."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QWheelEvent,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from core.composition import camera_horizontal_fov_deg, create_default_spec
from core.models import CharacterAsset
from ui.theme import theme_manager


class BlockingMapWidget(QWidget):
    """Top-down metric blueprint for dragging camera, aim target, actors, facing & props."""

    MIN_ZOOM = 0.5
    MAX_ZOOM = 4.0
    DEFAULT_ZOOM = 1.0

    stage_changed = Signal()
    entity_selected = Signal(str, str)  # ("actor"|"prop", entity_id)
    selection_cleared = Signal()
    interaction_started = Signal()
    interaction_finished = Signal()
    zoom_changed = Signal(float)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._spec: Dict[str, Any] = create_default_spec()
        self._motion_override_spec: Optional[Dict[str, Any]] = None
        self._characters_map: Dict[str, CharacterAsset] = {}
        self._selected: Optional[Tuple[str, str]] = None
        self._drag_mode: Optional[str] = None  # "camera"|"target"|"actor"|"actor_yaw"|"prop"|"prop_yaw"|"pan_pending"|"pan"
        self._drag_id: Optional[str] = None
        self._drag_offset = (0.0, 0.0)
        self._hover_kind: Optional[str] = None
        self._hover_id: Optional[str] = None

        # User-controlled preview zoom & pan offsets (in world meters)
        self._zoom: float = self.DEFAULT_ZOOM
        self._pan_x: float = 0.0
        self._pan_z: float = 0.0
        self._pan_press_pos: Optional[QPointF] = None
        self._pan_start_offset: Tuple[float, float] = (0.0, 0.0)

        # Cached mapping transform (updated in paintEvent & _compute_view)
        self._scale = 26.0
        self._cx = 0.0
        self._cz = -0.35

        self.setMouseTracking(True)
        self.setMinimumHeight(theme_manager.scaled(148, 134))
        self.setMaximumHeight(theme_manager.scaled(174, 154))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def zoom(self) -> float:
        return self._zoom

    def is_panned(self) -> bool:
        return abs(self._pan_x) > 1e-3 or abs(self._pan_z) > 1e-3

    def set_zoom(self, zoom: float, emit_signal: bool = True) -> None:
        clamped = round(max(self.MIN_ZOOM, min(self.MAX_ZOOM, float(zoom))), 2)
        if abs(clamped - self._zoom) < 1e-4:
            return
        self._zoom = clamped
        self.update()
        if emit_signal:
            self.zoom_changed.emit(self._zoom)

    def reset_pan(self) -> None:
        if self._pan_x == 0.0 and self._pan_z == 0.0:
            return
        self._pan_x = 0.0
        self._pan_z = 0.0
        self.update()

    def reset_view(self, reset_zoom: bool = True, emit_signal: bool = True) -> None:
        self._pan_x = 0.0
        self._pan_z = 0.0
        zoom_changed = False
        if reset_zoom and abs(self._zoom - self.DEFAULT_ZOOM) >= 1e-4:
            self._zoom = self.DEFAULT_ZOOM
            zoom_changed = True
        self.update()
        if zoom_changed and emit_signal:
            self.zoom_changed.emit(self._zoom)

    def set_motion_override(self, spec: Optional[Dict[str, Any]]) -> None:
        self._motion_override_spec = spec
        self.update()

    def set_state(
        self,
        spec: Dict[str, Any],
        characters_map: Dict[str, CharacterAsset],
        selected: Optional[Tuple[str, str]] = None,
    ) -> None:
        self._spec = spec
        self._characters_map = characters_map
        self._selected = selected
        self.update()

    def apply_scale(self) -> None:
        self.setMinimumHeight(theme_manager.scaled(148, 134))
        self.setMaximumHeight(theme_manager.scaled(174, 154))
        self.update()

    def _compute_base_view(self) -> Tuple[float, float, float]:
        # Keep 1:1 metric scale encompassing stage center + camera/actors/props comfortably
        xs = [-3.6, 3.6]
        zs = [-3.6, 4.2]
        cam = self._spec.get("camera", {})
        xs.extend([float(cam.get("x", 0.0)), float(cam.get("target_x", 0.0))])
        zs.extend([float(cam.get("z", 3.0)), float(cam.get("target_z", 0.0))])
        for a in self._spec.get("actors", []):
            xs.append(float(a.get("x", 0.0)))
            zs.append(float(a.get("z", 0.0)))
        for p in self._spec.get("props", []):
            xs.append(float(p.get("x", 0.0)))
            zs.append(float(p.get("z", 0.0)))

        span_x = (max(xs) - min(xs)) + 1.6
        span_z = (max(zs) - min(zs)) + 1.6
        cx = (max(xs) + min(xs)) * 0.5
        cz = (max(zs) + min(zs)) * 0.5
        avail_w = max(80.0, float(self.width()) - 18.0)
        avail_h = max(80.0, float(self.height()) - 18.0)
        scale = min(avail_w / max(4.0, span_x), avail_h / max(4.0, span_z))
        scale = max(12.0, min(42.0, scale))
        return (scale, cx, cz)

    def _compute_view(self) -> Tuple[float, float, float]:
        base_scale, base_cx, base_cz = self._compute_base_view()
        scale = max(6.0, min(140.0, base_scale * self._zoom))
        return (scale, base_cx + self._pan_x, base_cz + self._pan_z)

    def _w2s(self, wx: float, wz: float) -> QPointF:
        sx = self.width() * 0.5 + (wx - self._cx) * self._scale
        sy = self.height() * 0.5 + (wz - self._cz) * self._scale
        return QPointF(sx, sy)

    def _s2w(self, pt: QPointF) -> Tuple[float, float]:
        wx = self._cx + (float(pt.x()) - self.width() * 0.5) / self._scale
        wz = self._cz + (float(pt.y()) - self.height() * 0.5) / self._scale
        return (wx, wz)

    def _actor_handle_pos(self, actor: Dict[str, Any]) -> QPointF:
        c = self._w2s(float(actor["x"]), float(actor["z"]))
        rad = math.radians(float(actor.get("yaw", 0.0)))
        r_px = 26.0
        return QPointF(c.x() + math.sin(rad) * r_px, c.y() + math.cos(rad) * r_px)

    def _hit_test(self, pos: QPointF) -> Tuple[Optional[str], Optional[str]]:
        actors = self._spec.get("actors", [])

        # 1. Selected actor body first so dragging the active actor is effortless
        if self._selected and self._selected[0] == "actor":
            sel_act = next((a for a in actors if a["id"] == self._selected[1]), None)
            if sel_act is not None:
                ap = self._w2s(float(sel_act["x"]), float(sel_act["z"]))
                if math.hypot(pos.x() - ap.x(), pos.y() - ap.y()) <= 12.5:
                    return ("actor", sel_act["id"])

        # 2. Any other actor body (NEVER hijacked by another actor's yaw handle!)
        for act in reversed(actors):
            ap = self._w2s(float(act["x"]), float(act["z"]))
            if math.hypot(pos.x() - ap.x(), pos.y() - ap.y()) <= 12.5:
                return ("actor", act["id"])

        # 3. Camera icon
        cam = self._spec.get("camera", {})
        cp = self._w2s(float(cam.get("x", 0.0)), float(cam.get("z", 3.0)))
        if math.hypot(pos.x() - cp.x(), pos.y() - cp.y()) <= 13.5:
            return ("camera", None)

        # 4. Selected actor's outer rotation handle
        if self._selected and self._selected[0] == "actor":
            act = next((a for a in actors if a["id"] == self._selected[1]), None)
            if act is not None:
                hp = self._actor_handle_pos(act)
                if math.hypot(pos.x() - hp.x(), pos.y() - hp.y()) <= 9.5:
                    return ("actor_yaw", act["id"])

        # 5. Target crosshair
        tp = self._w2s(float(cam.get("target_x", 0.0)), float(cam.get("target_z", 0.0)))
        if math.hypot(pos.x() - tp.x(), pos.y() - tp.y()) <= 11.0:
            return ("target", None)

        # 6. Props (rotated local-space hit check)
        wx, wz = self._s2w(pos)
        for prop in reversed(self._spec.get("props", [])):
            dx = wx - float(prop["x"])
            dz = wz - float(prop["z"])
            yr = -math.radians(float(prop.get("yaw", 0.0)))
            lx = dx * math.cos(yr) + dz * math.sin(yr)
            lz = -dx * math.sin(yr) + dz * math.cos(yr)
            hw = max(0.28, float(prop["w"]) * 0.5 + 0.14)
            hd = max(0.24, float(prop["d"]) * 0.5 + 0.14)
            if abs(lx) <= hw and abs(lz) <= hd:
                return ("prop", prop["id"])

        return (None, None)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        pos = event.position()
        if event.button() == Qt.MouseButton.MiddleButton:
            self._drag_mode = "pan"
            self._drag_id = None
            self._pan_press_pos = pos
            self._pan_start_offset = (self._pan_x, self._pan_z)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return

        hit_kind, hit_id = self._hit_test(pos)
        if hit_kind is None:
            if event.button() == Qt.MouseButton.LeftButton:
                self._drag_mode = "pan_pending"
                self._drag_id = None
                self._pan_press_pos = pos
                self._pan_start_offset = (self._pan_x, self._pan_z)
                event.accept()
                return
            super().mousePressEvent(event)
            return

        if event.button() == Qt.MouseButton.RightButton:
            if hit_kind in ("actor", "actor_yaw") and hit_id:
                self._drag_mode = "actor_yaw"
                self._drag_id = hit_id
                self._selected = ("actor", hit_id)
                self.interaction_started.emit()
                self.entity_selected.emit("actor", hit_id)
                event.accept()
                return
            if hit_kind == "prop" and hit_id:
                self._drag_mode = "prop_yaw"
                self._drag_id = hit_id
                self._selected = ("prop", hit_id)
                self.interaction_started.emit()
                self.entity_selected.emit("prop", hit_id)
                event.accept()
                return

        if event.button() == Qt.MouseButton.LeftButton:
            wx, wz = self._s2w(pos)
            self._drag_mode = hit_kind
            self._drag_id = hit_id
            self.interaction_started.emit()
            if hit_kind == "camera":
                cam = self._spec["camera"]
                self._drag_offset = (cam["x"] - wx, cam["z"] - wz)
            elif hit_kind == "target":
                cam = self._spec["camera"]
                self._drag_offset = (cam["target_x"] - wx, cam["target_z"] - wz)
            elif hit_kind in ("actor", "actor_yaw") and hit_id:
                act = next((a for a in self._spec["actors"] if a["id"] == hit_id), None)
                if act is not None:
                    self._drag_offset = (act["x"] - wx, act["z"] - wz)
                    self._selected = ("actor", hit_id)
                    self.entity_selected.emit("actor", hit_id)
            elif hit_kind == "prop" and hit_id:
                prop = next((p for p in self._spec["props"] if p["id"] == hit_id), None)
                if prop is not None:
                    self._drag_offset = (prop["x"] - wx, prop["z"] - wz)
                    self._selected = ("prop", hit_id)
                    self.entity_selected.emit("prop", hit_id)
            self.update()
            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        pos = event.position()
        if self._drag_mode is None:
            hk, hid = self._hit_test(pos)
            if hk != self._hover_kind or hid != self._hover_id:
                self._hover_kind = hk
                self._hover_id = hid
                self.setCursor(Qt.CursorShape.OpenHandCursor if hk else Qt.CursorShape.ArrowCursor)
                self.update()
            super().mouseMoveEvent(event)
            return

        if self._drag_mode == "pan_pending":
            if self._pan_press_pos is not None:
                if math.hypot(pos.x() - self._pan_press_pos.x(), pos.y() - self._pan_press_pos.y()) >= 3.5:
                    self._drag_mode = "pan"
                else:
                    event.accept()
                    return

        if self._drag_mode == "pan":
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            if self._pan_press_pos is not None and self._scale > 1e-3:
                dx_w = (float(pos.x()) - float(self._pan_press_pos.x())) / self._scale
                dz_w = (float(pos.y()) - float(self._pan_press_pos.y())) / self._scale
                self._pan_x = max(-10.0, min(10.0, self._pan_start_offset[0] - dx_w))
                self._pan_z = max(-10.0, min(10.0, self._pan_start_offset[1] - dz_w))
                self.update()
            event.accept()
            return

        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        wx, wz = self._s2w(pos)
        snap = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)

        if self._drag_mode == "camera":
            cam = self._spec["camera"]
            nx = max(-7.5, min(7.5, wx + self._drag_offset[0]))
            nz = max(-7.5, min(8.5, wz + self._drag_offset[1]))
            cam["x"] = round(nx, 2)
            cam["z"] = round(nz, 2)
            self.stage_changed.emit()
        elif self._drag_mode == "target":
            cam = self._spec["camera"]
            nx = max(-5.5, min(5.5, wx + self._drag_offset[0]))
            nz = max(-7.5, min(5.5, wz + self._drag_offset[1]))
            cam["target_x"] = round(nx, 2)
            cam["target_z"] = round(nz, 2)
            self.stage_changed.emit()
        elif self._drag_mode == "actor" and self._drag_id:
            act = next((a for a in self._spec["actors"] if a["id"] == self._drag_id), None)
            if act is not None:
                act["x"] = round(max(-5.5, min(5.5, wx + self._drag_offset[0])), 2)
                act["z"] = round(max(-6.5, min(5.5, wz + self._drag_offset[1])), 2)
                self.stage_changed.emit()
        elif self._drag_mode == "actor_yaw" and self._drag_id:
            act = next((a for a in self._spec["actors"] if a["id"] == self._drag_id), None)
            if act is not None:
                ang = math.degrees(math.atan2(wx - act["x"], wz - act["z"]))
                if snap:
                    ang = round(ang / 15.0) * 15.0
                act["yaw"] = round(ang, 1)
                self.stage_changed.emit()
        elif self._drag_mode == "prop" and self._drag_id:
            prop = next((p for p in self._spec["props"] if p["id"] == self._drag_id), None)
            if prop is not None:
                prop["x"] = round(max(-5.8, min(5.8, wx + self._drag_offset[0])), 2)
                prop["z"] = round(max(-7.0, min(6.0, wz + self._drag_offset[1])), 2)
                self.stage_changed.emit()
        elif self._drag_mode == "prop_yaw" and self._drag_id:
            prop = next((p for p in self._spec["props"] if p["id"] == self._drag_id), None)
            if prop is not None:
                ang = math.degrees(math.atan2(wx - prop["x"], wz - prop["z"]))
                if snap:
                    ang = round(ang / 15.0) * 15.0
                prop["yaw"] = round(ang, 1)
                self.stage_changed.emit()
        self.update()
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if self._drag_mode == "pan_pending":
            self._drag_mode = None
            self._pan_press_pos = None
            if self._selected is not None:
                self._selected = None
                self.selection_cleared.emit()
                self.update()
            event.accept()
            return
        if self._drag_mode == "pan":
            self._drag_mode = None
            self._pan_press_pos = None
            self.setCursor(Qt.CursorShape.OpenHandCursor if self._hover_kind else Qt.CursorShape.ArrowCursor)
            event.accept()
            return
        if self._drag_mode is not None:
            self._drag_mode = None
            self._drag_id = None
            self.interaction_finished.emit()
            self.setCursor(Qt.CursorShape.OpenHandCursor if self._hover_kind else Qt.CursorShape.ArrowCursor)
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            hit_kind, _hit_id = self._hit_test(event.position())
            if hit_kind is None:
                self.reset_view(reset_zoom=True, emit_signal=True)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:  # type: ignore[override]
        delta_y = event.angleDelta().y()
        if delta_y == 0:
            super().wheelEvent(event)
            return
        steps = delta_y / 120.0
        factor = 1.15 ** steps
        target = self._zoom * factor
        # Snap gently to clean 5% steps while guaranteeing movement when not clamped
        snapped = round(target * 20.0) / 20.0
        if abs(snapped - self._zoom) < 1e-4:
            snapped = self._zoom + (0.05 if delta_y > 0 else -0.05)
        new_zoom = round(max(self.MIN_ZOOM, min(self.MAX_ZOOM, snapped)), 2)
        if abs(new_zoom - self._zoom) < 1e-4:
            event.accept()
            return

        pos = event.position()
        base_scale, base_cx, base_cz = self._compute_base_view()
        old_scale = max(6.0, min(140.0, base_scale * self._zoom))
        old_cx = base_cx + self._pan_x
        old_cz = base_cz + self._pan_z
        wx = old_cx + (float(pos.x()) - self.width() * 0.5) / old_scale
        wz = old_cz + (float(pos.y()) - self.height() * 0.5) / old_scale

        self._zoom = new_zoom
        new_scale = max(6.0, min(140.0, base_scale * self._zoom))
        new_cx = wx - (float(pos.x()) - self.width() * 0.5) / new_scale
        new_cz = wz - (float(pos.y()) - self.height() * 0.5) / new_scale
        self._pan_x = max(-10.0, min(10.0, new_cx - base_cx))
        self._pan_z = max(-10.0, min(10.0, new_cz - base_cz))
        self.update()
        self.zoom_changed.emit(self._zoom)
        event.accept()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        if self._drag_mode not in ("camera", "target", "actor", "actor_yaw", "prop", "prop_yaw"):
            self._scale, self._cx, self._cz = self._compute_view()
        is_dark = (theme_manager.theme == "dark")

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        bg = QColor("#171B22" if is_dark else "#F2F4F7")
        border = QColor(255, 255, 255, 28) if is_dark else QColor(31, 35, 41, 34)
        painter.setPen(QPen(border, 1.0))
        painter.setBrush(bg)
        painter.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0), 8.0, 8.0)

        # Clip content inside rounded frame
        painter.setClipRect(QRectF(2.0, 2.0, self.width() - 4.0, self.height() - 4.0))

        # 1. Metric grid (Blender X red horizontal, Y green vertical center axes)
        grid_col = QColor(255, 255, 255, 22) if is_dark else QColor(30, 41, 59, 24)
        axis_x_col = QColor(224, 82, 82, 130 if is_dark else 115)
        axis_y_col = QColor(69, 176, 107, 130 if is_dark else 115)
        wx_min, wz_min = self._s2w(QPointF(0.0, 0.0))
        wx_max, wz_max = self._s2w(QPointF(float(self.width()), float(self.height())))

        if self._scale >= 36.0:
            sub_col = QColor(255, 255, 255, 11) if is_dark else QColor(30, 41, 59, 12)
            painter.setPen(QPen(sub_col, 0.6))
            for gx2 in range(int(math.floor(wx_min * 2.0)), int(math.ceil(wx_max * 2.0)) + 1):
                if gx2 % 2 != 0:
                    painter.drawLine(self._w2s(gx2 * 0.5, wz_min), self._w2s(gx2 * 0.5, wz_max))
            for gz2 in range(int(math.floor(wz_min * 2.0)), int(math.ceil(wz_max * 2.0)) + 1):
                if gz2 % 2 != 0:
                    painter.drawLine(self._w2s(wx_min, gz2 * 0.5), self._w2s(wx_max, gz2 * 0.5))

        step = 2 if self._scale < 10.5 else 1
        gx_start = int(math.floor(wx_min / step)) * step
        gx_end = int(math.ceil(wx_max / step)) * step
        for g in range(gx_start, gx_end + 1, step):
            p0 = self._w2s(float(g), wz_min)
            p1 = self._w2s(float(g), wz_max)
            painter.setPen(QPen(axis_y_col if g == 0 else grid_col, 1.25 if g == 0 else 0.75))
            painter.drawLine(p0, p1)
        gz_start = int(math.floor(wz_min / step)) * step
        gz_end = int(math.ceil(wz_max / step)) * step
        for g in range(gz_start, gz_end + 1, step):
            q0 = self._w2s(wx_min, float(g))
            q1 = self._w2s(wx_max, float(g))
            painter.setPen(QPen(axis_x_col if g == 0 else grid_col, 1.25 if g == 0 else 0.75))
            painter.drawLine(q0, q1)

        # 2. Camera FOV Frustum Cone (uses motion override spec during live playback)
        draw_spec = self._motion_override_spec or self._spec
        cam = draw_spec.get("camera", {})
        cam_x, cam_z = float(cam.get("x", 0.0)), float(cam.get("z", 3.0))
        tgt_x, tgt_z = float(cam.get("target_x", 0.0)), float(cam.get("target_z", 0.0))
        dx, dz = tgt_x - cam_x, tgt_z - cam_z
        cam_tgt_dist = math.hypot(dx, dz)
        aim_ang = math.atan2(dx, dz) if cam_tgt_dist > 1e-4 else math.pi
        fov_h = math.radians(camera_horizontal_fov_deg(float(cam.get("focal_mm", 35)), draw_spec.get("aspect_ratio", "16:9")))
        half_fov = fov_h * 0.5
        cone_len = max(2.2, min(7.0, cam_tgt_dist * 1.65 + 1.8))

        p_cam = self._w2s(cam_x, cam_z)
        p_tgt = self._w2s(tgt_x, tgt_z)
        p_l = self._w2s(cam_x + math.sin(aim_ang - half_fov) * cone_len, cam_z + math.cos(aim_ang - half_fov) * cone_len)
        p_r = self._w2s(cam_x + math.sin(aim_ang + half_fov) * cone_len, cam_z + math.cos(aim_ang + half_fov) * cone_len)

        frustum_fill = QColor(46, 139, 122, 34 if is_dark else 26)
        frustum_edge = QColor(62, 184, 158, 120 if is_dark else 115)
        painter.setBrush(frustum_fill)
        painter.setPen(QPen(frustum_edge, 1.0))
        painter.drawPolygon(QPolygonF([p_cam, p_l, p_r]))

        # Optical axis dashed line + live metric distance readout
        painter.setPen(QPen(QColor(62, 184, 158, 155), 1.1, Qt.PenStyle.DashLine))
        painter.drawLine(p_cam, p_tgt)

        # 2b. 180-degree Action Line between first two actors (prevent crossing the axis)
        actors_list = draw_spec.get("actors", [])
        if len(actors_list) >= 2:
            a0x, a0z = float(actors_list[0]["x"]), float(actors_list[0]["z"])
            a1x, a1z = float(actors_list[1]["x"]), float(actors_list[1]["z"])
            abx, abz = a1x - a0x, a1z - a0z
            ab_len = math.hypot(abx, abz)
            if ab_len >= 0.25:
                ux, uz = abx / ab_len, abz / ab_len
                ext = 1.35
                ax0 = self._w2s(a0x - ux * ext, a0z - uz * ext)
                ax1 = self._w2s(a1x + ux * ext, a1z + uz * ext)
                axis_col = QColor(245, 166, 35, 130 if is_dark else 145)
                painter.setPen(QPen(axis_col, 1.0, Qt.PenStyle.DotLine))
                painter.drawLine(ax0, ax1)
                small_f = QFont()
                small_f.setFamilies(["Microsoft YaHei UI", "Segoe UI"])
                small_f.setPixelSize(8)
                small_f.setWeight(QFont.Weight.DemiBold)
                painter.setFont(small_f)
                painter.setPen(axis_col)
                lbl_pt = QPointF(ax1.x() + 3.0, ax1.y() - 2.0)
                if 4.0 < lbl_pt.x() < self.width() - 24.0 and 10.0 < lbl_pt.y() < self.height() - 6.0:
                    painter.drawText(lbl_pt, "180°")

        # 3. Props architectural footprints
        for prop in draw_spec.get("props", []):
            is_sel = (self._selected == ("prop", prop["id"]))
            px, pz = float(prop["x"]), float(prop["z"])
            pw, pd = float(prop["w"]), float(prop["d"])
            yr = math.radians(float(prop.get("yaw", 0.0)))
            col = QColor(prop.get("color", "#64748B"))
            col.setAlpha(215 if is_sel else 165)

            def _rot_rect(lx0: float, lx1: float, lz0: float, lz1: float) -> QPolygonF:
                corners = [(lx0, lz0), (lx1, lz0), (lx1, lz1), (lx0, lz1)]
                pts: List[QPointF] = []
                for cx_l, cz_l in corners:
                    rx = px + cx_l * math.cos(yr) + cz_l * math.sin(yr)
                    rz = pz - cx_l * math.sin(yr) + cz_l * math.cos(yr)
                    pts.append(self._w2s(rx, rz))
                return QPolygonF(pts)

            painter.setBrush(col)
            painter.setPen(QPen(QColor("#3CC9AE") if is_sel else QColor(0, 0, 0, 75), 1.6 if is_sel else 0.9))
            pkind = prop.get("kind")
            if pkind == "doorway":
                jw = max(0.11, min(pw * 0.18, 0.22))
                painter.drawPolygon(_rot_rect(-pw * 0.5, -pw * 0.5 + jw, -pd * 0.5, pd * 0.5))
                painter.drawPolygon(_rot_rect(pw * 0.5 - jw, pw * 0.5, -pd * 0.5, pd * 0.5))
                # Thin opening dash
                painter.setPen(QPen(QColor(255, 255, 255, 110) if is_dark else QColor(40, 50, 65, 110), 0.9, Qt.PenStyle.DotLine))
                a0 = self._w2s(px - (pw * 0.5 - jw) * math.cos(yr), pz + (pw * 0.5 - jw) * math.sin(yr))
                a1 = self._w2s(px + (pw * 0.5 - jw) * math.cos(yr), pz - (pw * 0.5 - jw) * math.sin(yr))
                painter.drawLine(a0, a1)
            elif pkind == "sofa":
                painter.drawPolygon(_rot_rect(-pw * 0.5, pw * 0.5, -pd * 0.5, pd * 0.5))
                back_d = max(0.14, min(pd * 0.28, 0.25))
                painter.setBrush(col.darker(118))
                painter.drawPolygon(_rot_rect(-pw * 0.5, pw * 0.5, -pd * 0.5, -pd * 0.5 + back_d))
            elif pkind == "stairs":
                painter.drawPolygon(_rot_rect(-pw * 0.5, pw * 0.5, -pd * 0.5, pd * 0.5))
                step_pen = QPen(QColor(255, 255, 255, 115) if is_dark else QColor(30, 40, 55, 115), 0.85)
                painter.setPen(step_pen)
                for si in range(1, 5):
                    lz = -pd * 0.5 + pd * (si / 5.0)
                    rx0 = px + (-pw * 0.5) * math.cos(yr) + lz * math.sin(yr)
                    rz0 = pz - (-pw * 0.5) * math.sin(yr) + lz * math.cos(yr)
                    rx1 = px + (pw * 0.5) * math.cos(yr) + lz * math.sin(yr)
                    rz1 = pz - (pw * 0.5) * math.sin(yr) + lz * math.cos(yr)
                    painter.drawLine(self._w2s(rx0, rz0), self._w2s(rx1, rz1))
            else:
                painter.drawPolygon(_rot_rect(-pw * 0.5, pw * 0.5, -pd * 0.5, pd * 0.5))

        # 4. Target Aim Crosshair
        tr_r = 5.5
        tgt_col = QColor("#3CC9AE" if is_dark else "#237868")
        painter.setPen(QPen(tgt_col, 1.4))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(p_tgt, tr_r, tr_r)
        painter.drawLine(QPointF(p_tgt.x() - 8, p_tgt.y()), QPointF(p_tgt.x() + 8, p_tgt.y()))
        painter.drawLine(QPointF(p_tgt.x(), p_tgt.y() - 8), QPointF(p_tgt.x(), p_tgt.y() + 8))

        # 5. Actors (circle + facing nose wedge + orbit handle when selected + FOV in-frame cue)
        font = QFont()
        font.setFamilies(["Microsoft YaHei UI", "Segoe UI"])
        font.setPixelSize(9)
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        for idx, actor in enumerate(actors_list):
            is_sel = (self._selected == ("actor", actor["id"]))
            ax_w, az_w = float(actor["x"]), float(actor["z"])
            ap = self._w2s(ax_w, az_w)
            yaw_rad = math.radians(float(actor.get("yaw", 0.0)))
            gaze_rad = math.radians(float(actor.get("yaw", 0.0)) + float(actor.get("head_yaw", 0.0)))
            base_col = QColor(actor.get("color", "#2E8B7A"))

            # Determine if actor is inside horizontal camera FOV cone
            adx, adz = ax_w - cam_x, az_w - cam_z
            adist = math.hypot(adx, adz)
            if adist > 0.15:
                ang_to_a = math.atan2(adx, adz)
                diff = (ang_to_a - aim_ang + math.pi) % (2.0 * math.pi) - math.pi
                in_fov = abs(diff) <= (half_fov + 0.06)
            else:
                in_fov = False

            draw_col = QColor(base_col)
            if not in_fov and not is_sel:
                draw_col.setAlpha(145)

            # Short gaze indicator line
            g_end = QPointF(ap.x() + math.sin(gaze_rad) * 20.0, ap.y() + math.cos(gaze_rad) * 20.0)
            g_col = QColor(draw_col)
            g_col.setAlpha(200 if in_fov else 110)
            painter.setPen(QPen(g_col, 1.4))
            painter.drawLine(ap, g_end)

            # Subtle dashed offscreen indicator ring
            if not in_fov and not is_sel:
                painter.setPen(QPen(QColor(235, 130, 80, 150), 1.0, Qt.PenStyle.DashLine))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(ap, 11.5, 11.5)

            # Orbiting yaw handle for selected actor
            if is_sel:
                hp = self._actor_handle_pos(actor)
                painter.setPen(QPen(QColor("#3CC9AE" if is_dark else "#1F6F5F"), 1.0, Qt.PenStyle.DashLine))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(ap, 26.0, 26.0)
                painter.setBrush(QColor("#3CC9AE"))
                painter.setPen(QPen(QColor("#11161E"), 1.0))
                painter.drawEllipse(hp, 4.5, 4.5)
            elif self._hover_kind == "actor" and self._hover_id == actor["id"]:
                painter.setPen(QPen(QColor(62, 184, 158, 175), 1.4))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(ap, 13.5, 13.5)

            # Actor directional nose triangle
            nose = QPointF(ap.x() + math.sin(yaw_rad) * 14.0, ap.y() + math.cos(yaw_rad) * 14.0)
            side_l = QPointF(ap.x() + math.sin(yaw_rad - 2.3) * 8.0, ap.y() + math.cos(yaw_rad - 2.3) * 8.0)
            side_r = QPointF(ap.x() + math.sin(yaw_rad + 2.3) * 8.0, ap.y() + math.cos(yaw_rad + 2.3) * 8.0)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(draw_col)
            painter.drawPolygon(QPolygonF([nose, side_l, side_r]))

            # Actor body dot
            painter.setPen(QPen(QColor("#FFFFFF") if is_sel else QColor(15, 20, 28, 175 if in_fov else 110), 1.8 if is_sel else 1.0))
            painter.setBrush(draw_col)
            painter.drawEllipse(ap, 9.0, 9.0)
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(QRectF(ap.x() - 9.0, ap.y() - 9.0, 18.0, 18.0), Qt.AlignmentFlag.AlignCenter, f"{idx + 1}")

        # 5b. Live camera-to-target distance pill along optical axis
        if cam_tgt_dist >= 0.35 and math.hypot(p_tgt.x() - p_cam.x(), p_tgt.y() - p_cam.y()) >= 36.0:
            mx_p = (p_cam.x() + p_tgt.x()) * 0.5
            my_p = (p_cam.y() + p_tgt.y()) * 0.5
            dist_txt = f"{cam_tgt_dist:.1f}m"
            df = QFont()
            df.setFamilies(["Microsoft YaHei UI", "Segoe UI"])
            df.setPixelSize(8)
            df.setWeight(QFont.Weight.DemiBold)
            painter.setFont(df)
            fm_d = painter.fontMetrics()
            dw_px = fm_d.horizontalAdvance(dist_txt) + 8.0
            dh_px = 13.0
            drect = QRectF(mx_p - dw_px * 0.5, my_p - dh_px * 0.5, dw_px, dh_px)
            painter.setPen(QPen(QColor(62, 184, 158, 110), 0.8))
            painter.setBrush(QColor(23, 27, 34, 195) if is_dark else QColor(248, 250, 252, 210))
            painter.drawRoundedRect(drect, 6.0, 6.0)
            painter.setPen(QColor("#B6EFE2") if is_dark else QColor("#1F6F5F"))
            painter.drawText(drect, Qt.AlignmentFlag.AlignCenter, dist_txt)
            painter.setFont(font)

        # 6b. Camera motion trajectory indicator (dashed teal arrow)
        motion_key = str(draw_spec.get("camera_motion") or "static")
        if motion_key != "static":
            vx, vy = p_tgt.x() - p_cam.x(), p_tgt.y() - p_cam.y()
            vlen = math.hypot(vx, vy)
            fx, fy = (vx / vlen, vy / vlen) if vlen > 1e-3 else (0.0, -1.0)
            rx, ry = -fy, fx
            m_col = QColor("#3CC9AE" if is_dark else "#1F7A68")
            m_pen = QPen(m_col, 1.8, Qt.PenStyle.DashLine)
            m_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.save()

            def _draw_arrowhead(tip: QPointF, ux: float, uy: float) -> None:
                sz = 5.5
                p1 = QPointF(tip.x() - ux * sz - uy * sz * 0.6, tip.y() - uy * sz + ux * sz * 0.6)
                p2 = QPointF(tip.x() - ux * sz + uy * sz * 0.6, tip.y() - uy * sz - ux * sz * 0.6)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(m_col)
                painter.drawPolygon(QPolygonF([tip, p1, p2]))

            if motion_key in ("dolly_in", "dolly_out"):
                sgn = 1.0 if motion_key == "dolly_in" else -1.0
                s_pt = QPointF(p_cam.x() + fx * 10.0 * sgn, p_cam.y() + fy * 10.0 * sgn)
                e_pt = QPointF(p_cam.x() + fx * 34.0 * sgn, p_cam.y() + fy * 34.0 * sgn)
                painter.setPen(m_pen)
                painter.drawLine(s_pt, e_pt)
                _draw_arrowhead(e_pt, fx * sgn, fy * sgn)
            elif motion_key in ("truck_left", "truck_right"):
                sgn = 1.0 if motion_key == "truck_right" else -1.0
                s_pt = QPointF(p_cam.x() + rx * 9.0 * sgn, p_cam.y() + ry * 9.0 * sgn)
                e_pt = QPointF(p_cam.x() + rx * 33.0 * sgn, p_cam.y() + ry * 33.0 * sgn)
                painter.setPen(m_pen)
                painter.drawLine(s_pt, e_pt)
                _draw_arrowhead(e_pt, rx * sgn, ry * sgn)
            elif motion_key == "orbit":
                r_orb = max(24.0, min(62.0, vlen))
                a0 = math.atan2(p_cam.y() - p_tgt.y(), p_cam.x() - p_tgt.x())
                sweep = math.radians(52.0)
                path = QPainterPath()
                steps = 12
                for si in range(steps + 1):
                    ang = a0 - sweep * (si / steps)
                    pt = QPointF(p_tgt.x() + math.cos(ang) * r_orb, p_tgt.y() + math.sin(ang) * r_orb)
                    if si == 0:
                        path.moveTo(pt)
                    else:
                        path.lineTo(pt)
                painter.setPen(m_pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(path)
                a_end = a0 - sweep
                tip = QPointF(p_tgt.x() + math.cos(a_end) * r_orb, p_tgt.y() + math.sin(a_end) * r_orb)
                _draw_arrowhead(tip, math.sin(a_end), -math.cos(a_end))
            elif motion_key in ("tilt_up", "tilt_down"):
                sgn = -1.0 if motion_key == "tilt_up" else 1.0
                ox = p_cam.x() + 14.0
                s_pt = QPointF(ox, p_cam.y() - sgn * 8.0)
                e_pt = QPointF(ox, p_cam.y() + sgn * 10.0)
                painter.setPen(QPen(m_col, 1.8))
                painter.drawLine(s_pt, e_pt)
                _draw_arrowhead(e_pt, 0.0, sgn)
            painter.restore()

        # 6. Camera icon (oriented toward target)
        painter.save()
        painter.translate(p_cam)
        # Qt rotate is CW from +X; aim_ang=0 means +Z (screen +Y down)
        painter.rotate(-math.degrees(aim_ang))
        painter.setBrush(QColor("#2E8B7A"))
        painter.setPen(QPen(QColor("#FFFFFF") if is_dark else QColor("#11161E"), 1.2))
        painter.drawRoundedRect(QRectF(-7.0, -7.0, 14.0, 11.0), 2.5, 2.5)
        painter.drawPolygon(QPolygonF([QPointF(-3.5, 4.0), QPointF(3.5, 4.0), QPointF(5.5, 9.0), QPointF(-5.5, 9.0)]))
        painter.restore()

        # 7. Subtle adaptive metric scale bar (bottom-left)
        if self._scale >= 54.0:
            bar_m, bar_label = 0.5, "0.5m"
        elif self._scale >= 13.0:
            bar_m, bar_label = 1.0, "1m"
        elif self._scale >= 6.5:
            bar_m, bar_label = 2.0, "2m"
        else:
            bar_m, bar_label = 5.0, "5m"
        bar_px = self._scale * bar_m
        bx, by = 10.0, self.height() - 10.0
        sc_col = QColor(220, 228, 240, 150) if is_dark else QColor(45, 55, 72, 145)
        painter.setPen(QPen(sc_col, 1.3))
        painter.drawLine(QPointF(bx, by), QPointF(bx + bar_px, by))
        painter.drawLine(QPointF(bx, by - 3), QPointF(bx, by + 2))
        painter.drawLine(QPointF(bx + bar_px, by - 3), QPointF(bx + bar_px, by + 2))
        painter.setFont(font)
        painter.drawText(QPointF(bx + bar_px + 4.0, by + 2.0), bar_label)

        painter.end()
