"""Interactive Soft-3D viewfinder widget with Blender-style G/R/S modal transform controls."""

from __future__ import annotations

import copy
import math
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QMouseEvent, QPainter, QWheelEvent
from PySide6.QtWidgets import QApplication, QSizePolicy, QWidget

from core.composition import (
    apply_camera_translation,
    blender_to_internal_xyz,
    compute_camera_basis,
    create_default_spec,
    internal_to_blender_xyz,
    project_camera_point,
    project_world_ray_to_axis,
    ray_intersect_horizontal_plane,
    ray_intersect_plane,
    sensor_size_mm,
    world_to_camera,
)
from core.i18n import i18n, tr
from core.models import CharacterAsset
from ui.theme import theme_manager
from ui.widgets.composition_renderer import hit_test_3d_scene, paint_composition


class _Interactive3DViewfinder(QWidget):
    """Aspect-aware Soft-3D viewfinder: drag actors/props on floor, orbit empty space, pan/dolly/zoom."""

    camera_changed = Signal()
    entity_moved = Signal()
    entity_selected = Signal(str, str)
    selection_cleared = Signal()
    interaction_started = Signal()
    interaction_finished = Signal()
    modal_state_changed = Signal(str, str, str)  # (mode, constraint, readout)
    modal_cancelled = Signal()
    about_to_wheel = Signal()

    _AXIS_DIRS: Dict[str, Tuple[float, float, float]] = {
        "x": (1.0, 0.0, 0.0),
        "y": (0.0, 0.0, -1.0),
        "z": (0.0, 1.0, 0.0),
    }
    _PLANE_NORMALS: Dict[str, Tuple[float, float, float]] = {
        "xy": (0.0, 1.0, 0.0),
        "xz": (0.0, 0.0, 1.0),
        "yz": (1.0, 0.0, 0.0),
    }

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._spec: Dict[str, Any] = create_default_spec()
        self._motion_override_spec: Optional[Dict[str, Any]] = None
        self._motion_progress: float = 0.0
        self._clean_mode: bool = False
        self._characters_map: Dict[str, CharacterAsset] = {}
        self._resolve_image_path: Callable[[CharacterAsset], Optional[Path]] = lambda _c: None
        self._resolve_source_image_path: Optional[Callable[[CharacterAsset], Optional[Path]]] = None
        self._selected: Optional[Tuple[str, str]] = None
        self._last_frame_rect = QRectF()

        self._drag_mode: Optional[str] = None  # "orbit_pending" | "orbit" | "pan" | "entity"
        self._drag_entity: Optional[Tuple[str, str]] = None
        self._drag_plane_y = 0.0
        self._drag_offset_xz = (0.0, 0.0)
        self._hovered_entity: Optional[Tuple[str, str]] = None
        self._press_pos = QPoint()
        self._press_hit: Optional[Tuple[str, str]] = None
        self._last_pos = QPoint()

        # Blender-style modal transform state (G / R / S)
        self._modal_mode: str = ""  # "" | "grab" | "rotate" | "scale"
        self._modal_constraint: str = ""  # "" | "x" | "y" | "z" | "xy" | "xz" | "yz"
        self._modal_entity: Optional[Tuple[str, str]] = None
        self._modal_orig: Optional[Dict[str, Any]] = None
        self._modal_pivot_world: Optional[Tuple[float, float, float]] = None
        self._modal_pivot_2d: Tuple[float, float] = (0.0, 0.0)
        self._modal_start_pos = QPoint()
        self._modal_cur_pos = QPoint()
        self._modal_start_axis_t: Optional[float] = None
        self._modal_start_plane_pt: Optional[Tuple[float, float, float]] = None
        self._modal_prev_ang: float = 0.0
        self._modal_accum_ang: float = 0.0
        self._modal_start_radius: float = 60.0
        self._modal_num_buf: str = ""
        self._modal_readout: str = ""
        self._modal_mods: Qt.KeyboardModifiers = Qt.KeyboardModifier.NoModifier

        self.setMouseTracking(True)
        self.setMinimumSize(360, 240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def is_modal_active(self) -> bool:
        return bool(self._modal_mode)

    def modal_mode(self) -> str:
        return self._modal_mode

    def modal_constraint(self) -> str:
        return self._modal_constraint

    def _entity_pivot_world(self, kind: str, ent: Dict[str, Any]) -> Tuple[float, float, float]:
        if kind == "actor":
            base_h = 0.30 if ent.get("pose") == "lying" else 0.85
            return (
                float(ent["x"]),
                float(ent.get("y", 0.0)) + base_h * float(ent.get("scale", 1.0)),
                float(ent["z"]),
            )
        return (
            float(ent["x"]),
            float(ent.get("y", 0.0)) + float(ent.get("h", 1.0)) * 0.5,
            float(ent["z"]),
        )

    def _project_world_to_widget(self, pt: Tuple[float, float, float]) -> Optional[Tuple[float, float]]:
        fr = self._last_frame_rect
        if not fr.isValid():
            return None
        basis = compute_camera_basis(self._spec["camera"])
        sw, sh = sensor_size_mm(self._spec["aspect_ratio"])
        pr = project_camera_point(world_to_camera(pt, basis), basis["focal_mm"], sw, sh, 0.15)
        if pr is None:
            return None
        return (
            fr.x() + (pr[0] * 0.5 + 0.5) * fr.width(),
            fr.y() + (0.5 - pr[1] * 0.5) * fr.height(),
        )

    def _reset_entity_to_orig(self, ent: Dict[str, Any]) -> None:
        if self._modal_orig is None:
            return
        ent.clear()
        ent.update(copy.deepcopy(self._modal_orig))

    def _recompute_modal_anchor(self) -> None:
        if not self._modal_pivot_world:
            self._modal_start_axis_t = None
            self._modal_start_plane_pt = None
            return
        ndc = self._pos_to_ndc(self._modal_start_pos)
        if ndc is None:
            self._modal_start_axis_t = None
            self._modal_start_plane_pt = None
            return
        if self._modal_constraint in self._AXIS_DIRS:
            self._modal_start_axis_t = project_world_ray_to_axis(
                self._spec["camera"],
                self._spec["aspect_ratio"],
                ndc[0],
                ndc[1],
                self._modal_pivot_world,
                self._AXIS_DIRS[self._modal_constraint],
            )
            self._modal_start_plane_pt = None
        elif self._modal_constraint in self._PLANE_NORMALS:
            self._modal_start_plane_pt = ray_intersect_plane(
                self._spec["camera"],
                self._spec["aspect_ratio"],
                ndc[0],
                ndc[1],
                self._modal_pivot_world,
                self._PLANE_NORMALS[self._modal_constraint],
            )
            self._modal_start_axis_t = None
        else:
            self._modal_start_axis_t = None
            self._modal_start_plane_pt = None

    def _modal_label_prefix(self) -> str:
        lbl = tr(f"comp_desk.mode.{self._modal_mode}")
        if self._modal_constraint:
            return f"{lbl} · {self._modal_constraint.upper()}"
        return lbl

    def _emit_modal_state(self) -> None:
        self.modal_state_changed.emit(self._modal_mode, self._modal_constraint, self._modal_readout)

    def start_modal(self, mode: str, global_pos: Optional[QPoint] = None) -> bool:
        if mode not in ("grab", "rotate", "scale"):
            return False
        if self._selected is None:
            return False
        kind, eid = self._selected
        ent = self._find_entity(kind, eid)
        if ent is None:
            return False

        was_active = bool(self._modal_mode)
        if was_active and self._modal_entity == self._selected and self._modal_orig is not None:
            self._reset_entity_to_orig(ent)
        else:
            self._modal_entity = self._selected
            self._modal_orig = copy.deepcopy(ent)
            self._modal_pivot_world = self._entity_pivot_world(kind, ent)
            piv2 = self._project_world_to_widget(self._modal_pivot_world)
            if piv2 is None:
                piv2 = (self._last_frame_rect.center().x(), self._last_frame_rect.center().y())
            self._modal_pivot_2d = piv2
            gpos = global_pos if global_pos is not None else QCursor.pos()
            lpos = self.mapFromGlobal(gpos)
            self._modal_start_pos = lpos
            self._modal_cur_pos = lpos
            self._modal_mods = QApplication.keyboardModifiers()
            dx0 = float(lpos.x()) - piv2[0]
            dy0 = float(lpos.y()) - piv2[1]
            self._modal_prev_ang = math.atan2(dy0, dx0)
            self._modal_accum_ang = 0.0
            self._modal_start_radius = max(18.0, math.hypot(dx0, dy0))
            if not was_active:
                self.interaction_started.emit()

        self._drag_mode = None
        self._modal_mode = mode
        self._modal_num_buf = ""
        if mode == "grab":
            self._modal_constraint = "xy"
        elif mode == "rotate":
            self._modal_constraint = "z"
        else:
            self._modal_constraint = ""
        self._recompute_modal_anchor()
        self._modal_readout = f"{self._modal_label_prefix()}  " + (
            "+0.00m" if mode == "grab" else ("+0°" if mode == "rotate" else "1.00×")
        )
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self._emit_modal_state()
        self.update()
        return True

    def set_modal_constraint_key(self, axis: str, shift: bool = False) -> None:
        if not self._modal_mode or axis not in ("x", "y", "z"):
            return
        if self._modal_entity is None:
            return
        kind = self._modal_entity[0]
        if self._modal_mode == "rotate":
            return
        if self._modal_mode == "scale":
            if kind != "prop":
                return
            self._modal_constraint = "" if self._modal_constraint == axis else axis
        elif self._modal_mode == "grab":
            if shift:
                plane_map = {"x": "yz", "y": "xz", "z": "xy"}
                target = plane_map[axis]
                self._modal_constraint = "xy" if self._modal_constraint == target else target
            else:
                self._modal_constraint = "xy" if self._modal_constraint == axis else axis
            self._recompute_modal_anchor()
        self._apply_modal_transform()

    def handle_modal_numeric_key(self, key: int, text: str) -> bool:
        if not self._modal_mode:
            return False
        if key == Qt.Key.Key_Backspace:
            if not self._modal_num_buf:
                return True
            self._modal_num_buf = self._modal_num_buf[:-1]
            self._apply_modal_transform()
            return True
        if text and text in "0123456789":
            if len(self._modal_num_buf) < 9:
                self._modal_num_buf += text
            self._apply_modal_transform()
            return True
        if text == ".":
            if "." not in self._modal_num_buf:
                self._modal_num_buf = (
                    "0." if self._modal_num_buf in ("", "-") else self._modal_num_buf + "."
                )
            self._apply_modal_transform()
            return True
        if text == "-":
            if self._modal_num_buf.startswith("-"):
                self._modal_num_buf = self._modal_num_buf[1:]
            else:
                self._modal_num_buf = "-" + self._modal_num_buf
            self._apply_modal_transform()
            return True
        return False

    def update_modal_mouse_global(self, global_pos: QPoint, mods: Qt.KeyboardModifiers) -> None:
        if not self._modal_mode:
            return
        lpos = self.mapFromGlobal(global_pos)
        self._modal_mods = mods
        if self._modal_mode == "rotate":
            dx = float(lpos.x()) - self._modal_pivot_2d[0]
            dy = float(lpos.y()) - self._modal_pivot_2d[1]
            if math.hypot(dx, dy) > 4.0:
                ang = math.atan2(dy, dx)
                diff = ang - self._modal_prev_ang
                while diff > math.pi:
                    diff -= 2.0 * math.pi
                while diff < -math.pi:
                    diff += 2.0 * math.pi
                self._modal_accum_ang += diff
                self._modal_prev_ang = ang
        self._modal_cur_pos = lpos
        self._apply_modal_transform()

    def refresh_modal_modifiers(self, mods: Qt.KeyboardModifiers) -> None:
        if not self._modal_mode:
            return
        self._modal_mods = mods
        self._apply_modal_transform()

    def _apply_modal_transform(self) -> None:
        if not self._modal_mode or self._modal_entity is None or self._modal_orig is None:
            return
        kind, eid = self._modal_entity
        ent = self._find_entity(kind, eid)
        if ent is None:
            self.cancel_modal()
            return
        orig = self._modal_orig
        fine = bool(self._modal_mods & Qt.KeyboardModifier.ShiftModifier)
        snap = bool(self._modal_mods & Qt.KeyboardModifier.ControlModifier)
        gain = 0.2 if fine else 1.0

        num_val: Optional[float] = None
        if self._modal_num_buf not in ("", "-", ".", "-."):
            try:
                num_val = float(self._modal_num_buf)
            except ValueError:
                num_val = None

        self._reset_entity_to_orig(ent)
        pfx = self._modal_label_prefix()
        num_suffix = f" [{self._modal_num_buf}]" if self._modal_num_buf else ""

        if self._modal_mode == "grab":
            obx, oby, obz = internal_to_blender_xyz(orig["x"], orig.get("y", 0.0), orig["z"])
            dbx, dby, dbz = 0.0, 0.0, 0.0
            if num_val is not None:
                if self._modal_constraint == "x":
                    dbx = num_val
                elif self._modal_constraint == "y":
                    dby = num_val
                elif self._modal_constraint == "z":
                    dbz = num_val
                else:
                    dbx = num_val
            else:
                ndc = self._pos_to_ndc(self._modal_cur_pos)
                if self._modal_constraint in self._AXIS_DIRS and self._modal_pivot_world is not None:
                    cur_t = (
                        project_world_ray_to_axis(
                            self._spec["camera"],
                            self._spec["aspect_ratio"],
                            ndc[0],
                            ndc[1],
                            self._modal_pivot_world,
                            self._AXIS_DIRS[self._modal_constraint],
                        )
                        if ndc is not None
                        else None
                    )
                    if cur_t is not None and self._modal_start_axis_t is not None:
                        delta = (cur_t - self._modal_start_axis_t) * gain
                    else:
                        dpx = float(self._modal_cur_pos.x() - self._modal_start_pos.x())
                        dpy = float(self._modal_cur_pos.y() - self._modal_start_pos.y())
                        basis = compute_camera_basis(self._spec["camera"])
                        scale = max(0.004, basis["dist"] * 0.0028) * gain
                        delta = (-dpy if self._modal_constraint == "z" else dpx) * scale
                    if snap:
                        delta = round(delta / 0.25) * 0.25
                    if self._modal_constraint == "x":
                        dbx = delta
                    elif self._modal_constraint == "y":
                        dby = delta
                    else:
                        dbz = delta
                elif self._modal_constraint in self._PLANE_NORMALS and self._modal_pivot_world is not None:
                    cur_pt = (
                        ray_intersect_plane(
                            self._spec["camera"],
                            self._spec["aspect_ratio"],
                            ndc[0],
                            ndc[1],
                            self._modal_pivot_world,
                            self._PLANE_NORMALS[self._modal_constraint],
                        )
                        if ndc is not None
                        else None
                    )
                    if cur_pt is not None and self._modal_start_plane_pt is not None:
                        dix = (cur_pt[0] - self._modal_start_plane_pt[0]) * gain
                        diy = (cur_pt[1] - self._modal_start_plane_pt[1]) * gain
                        diz = (cur_pt[2] - self._modal_start_plane_pt[2]) * gain
                        dbx, dby, dbz = internal_to_blender_xyz(dix, diy, diz)
                    else:
                        dpx = float(self._modal_cur_pos.x() - self._modal_start_pos.x())
                        dpy = float(self._modal_cur_pos.y() - self._modal_start_pos.y())
                        basis = compute_camera_basis(self._spec["camera"])
                        scale = max(0.004, basis["dist"] * 0.0028) * gain
                        dbx = dpx * scale
                        dby = -dpy * scale
                    if snap:
                        dbx = round(dbx / 0.25) * 0.25
                        dby = round(dby / 0.25) * 0.25
                        dbz = round(dbz / 0.25) * 0.25
            ix, iy, iz = blender_to_internal_xyz(obx + dbx, oby + dby, obz + dbz)
            if kind == "actor":
                ent["x"] = round(max(-5.5, min(5.5, ix)), 2)
                ent["y"] = round(max(-1.5, min(4.5, iy)), 2)
                ent["z"] = round(max(-6.5, min(5.5, iz)), 2)
            else:
                ent["x"] = round(max(-6.0, min(6.0, ix)), 2)
                ent["y"] = round(max(-1.0, min(4.5, iy)), 2)
                ent["z"] = round(max(-7.5, min(6.5, iz)), 2)
            abx, aby, abz = internal_to_blender_xyz(ent["x"], ent.get("y", 0.0), ent["z"])
            rdx, rdy, rdz = abx - obx, aby - oby, abz - obz
            if self._modal_constraint == "x":
                val_txt = f"{rdx:+.2f}m"
            elif self._modal_constraint == "y":
                val_txt = f"{rdy:+.2f}m"
            elif self._modal_constraint == "z":
                val_txt = f"{rdz:+.2f}m"
            elif self._modal_constraint == "xz":
                val_txt = f"X {rdx:+.2f}  Z {rdz:+.2f}m"
            elif self._modal_constraint == "yz":
                val_txt = f"Y {rdy:+.2f}  Z {rdz:+.2f}m"
            else:
                val_txt = f"X {rdx:+.2f}  Y {rdy:+.2f}m"
            self._modal_readout = f"{pfx}  {val_txt}{num_suffix}"

        elif self._modal_mode == "rotate":
            if num_val is not None:
                d_deg = num_val
            else:
                d_deg = math.degrees(self._modal_accum_ang) * gain
                if snap:
                    d_deg = round(d_deg / 15.0) * 15.0
            new_yaw = ((float(orig["yaw"]) + d_deg + 180.0) % 360.0) - 180.0
            ent["yaw"] = round(new_yaw, 1)
            self._modal_readout = f"{pfx}  {d_deg:+.0f}°{num_suffix}"

        elif self._modal_mode == "scale":
            if num_val is not None:
                fac = max(0.10, min(5.0, abs(num_val)))
            else:
                cur_r = math.hypot(
                    float(self._modal_cur_pos.x()) - self._modal_pivot_2d[0],
                    float(self._modal_cur_pos.y()) - self._modal_pivot_2d[1],
                )
                raw_ratio = cur_r / self._modal_start_radius
                fac = max(0.15, min(4.0, 1.0 + (raw_ratio - 1.0) * gain))
                if snap:
                    fac = max(0.10, round(fac / 0.10) * 0.10)
            if kind == "actor":
                ent["scale"] = round(max(0.50, min(1.35, float(orig.get("scale", 1.0)) * fac)), 2)
                eff = ent["scale"] / max(0.01, float(orig.get("scale", 1.0)))
                self._modal_readout = f"{pfx}  {ent['scale']:.2f}× ({eff:.2f}){num_suffix}"
            else:
                if self._modal_constraint == "x":
                    ent["w"] = round(max(0.2, min(6.0, float(orig["w"]) * fac)), 2)
                elif self._modal_constraint == "y":
                    ent["d"] = round(max(0.1, min(4.0, float(orig["d"]) * fac)), 2)
                elif self._modal_constraint == "z":
                    ent["h"] = round(max(0.2, min(4.0, float(orig["h"]) * fac)), 2)
                else:
                    ent["w"] = round(max(0.2, min(6.0, float(orig["w"]) * fac)), 2)
                    ent["h"] = round(max(0.2, min(4.0, float(orig["h"]) * fac)), 2)
                    ent["d"] = round(max(0.1, min(4.0, float(orig["d"]) * fac)), 2)
                self._modal_readout = f"{pfx}  {fac:.2f}×{num_suffix}"

        self.entity_moved.emit()
        self._emit_modal_state()
        self.update()

    def confirm_modal(self) -> None:
        if not self._modal_mode:
            return
        self._modal_mode = ""
        self._modal_constraint = ""
        self._modal_entity = None
        self._modal_orig = None
        self._modal_pivot_world = None
        self._modal_num_buf = ""
        self._modal_readout = ""
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self._emit_modal_state()
        self.entity_moved.emit()
        self.interaction_finished.emit()
        self.update()

    def cancel_modal(self) -> None:
        if not self._modal_mode:
            return
        if self._modal_entity is not None and self._modal_orig is not None:
            ent = self._find_entity(self._modal_entity[0], self._modal_entity[1])
            if ent is not None:
                self._reset_entity_to_orig(ent)
        self._modal_mode = ""
        self._modal_constraint = ""
        self._modal_entity = None
        self._modal_orig = None
        self._modal_pivot_world = None
        self._modal_num_buf = ""
        self._modal_readout = ""
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self._emit_modal_state()
        self.modal_cancelled.emit()
        self.update()

    def set_clean_mode(self, clean: bool) -> None:
        val = bool(clean)
        if self._clean_mode == val:
            return
        self._clean_mode = val
        self.update()

    def set_motion_override(self, spec: Optional[Dict[str, Any]], progress: float = 0.0) -> None:
        self._motion_override_spec = spec
        self._motion_progress = max(0.0, min(1.0, float(progress)))
        self.update()

    def set_state(
        self,
        spec: Dict[str, Any],
        characters_map: Dict[str, CharacterAsset],
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
        selected: Optional[Tuple[str, str]] = None,
        resolve_source_image_path: Optional[Callable[[CharacterAsset], Optional[Path]]] = None,
    ) -> None:
        self._spec = spec
        self._characters_map = characters_map
        self._resolve_image_path = resolve_image_path
        if resolve_source_image_path is not None:
            self._resolve_source_image_path = resolve_source_image_path
        self._selected = selected
        self.update()

    def _find_entity(self, kind: str, eid: str) -> Optional[Dict[str, Any]]:
        if kind == "actor":
            return next((a for a in self._spec.get("actors", []) if a["id"] == eid), None)
        if kind == "prop":
            return next((p for p in self._spec.get("props", []) if p["id"] == eid), None)
        return None

    def _pos_to_ndc(self, pos: QPoint) -> Optional[Tuple[float, float]]:
        fr = self._last_frame_rect
        if not fr.isValid() or fr.width() < 2.0 or fr.height() < 2.0:
            return None
        ndc_x = ((float(pos.x()) - fr.x()) / fr.width()) * 2.0 - 1.0
        ndc_y = 1.0 - ((float(pos.y()) - fr.y()) / fr.height()) * 2.0
        return (ndc_x, ndc_y)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if self._modal_mode:
            if event.button() == Qt.MouseButton.LeftButton:
                self.confirm_modal()
                event.accept()
                return
            if event.button() == Qt.MouseButton.RightButton:
                self.cancel_modal()
                event.accept()
                return
            event.accept()
            return
        pos = event.position().toPoint()
        self._last_pos = pos
        if event.button() in (Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton) or (
            event.button() == Qt.MouseButton.LeftButton
            and (event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        ):
            self._drag_mode = "pan"
            self.interaction_started.emit()
            self.setCursor(Qt.CursorShape.SizeAllCursor)
            event.accept()
            return

        if event.button() == Qt.MouseButton.LeftButton:
            hit = hit_test_3d_scene(self._spec, self._last_frame_rect, event.position())
            self._press_pos = pos
            self._press_hit = hit
            wants_entity_drag = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
            if wants_entity_drag and hit is not None:
                kind, eid = hit
                ent = self._find_entity(kind, eid)
                if ent is not None:
                    self._drag_mode = "entity"
                    self._drag_entity = hit
                    self._selected = hit
                    self.interaction_started.emit()
                    self.entity_selected.emit(kind, eid)
                    if kind == "actor":
                        base_y = 0.30 if ent.get("pose") == "lying" else 0.85
                        self._drag_plane_y = float(ent.get("y", 0.0)) + base_y * float(ent.get("scale", 1.0))
                    else:
                        self._drag_plane_y = float(ent.get("y", 0.0)) + float(ent.get("h", 1.0)) * 0.5
                    ndc = self._pos_to_ndc(pos)
                    hit_xz = None
                    if ndc is not None:
                        hit_xz = ray_intersect_horizontal_plane(
                            self._spec["camera"], self._spec["aspect_ratio"], ndc[0], ndc[1], self._drag_plane_y
                        )
                    if hit_xz is not None:
                        self._drag_offset_xz = (float(ent["x"]) - hit_xz[0], float(ent["z"]) - hit_xz[1])
                    else:
                        self._drag_offset_xz = (0.0, 0.0)
                    self.setCursor(Qt.CursorShape.ClosedHandCursor)
                    self.update()
                    event.accept()
                    return

            # Default: wait 4px before orbiting so pure clicks cleanly select/deselect objects
            self._drag_mode = "orbit_pending"
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if self._modal_mode:
            self.update_modal_mouse_global(event.globalPosition().toPoint(), event.modifiers())
            event.accept()
            return
        pos = event.position().toPoint()
        if self._drag_mode is None:
            hit = hit_test_3d_scene(self._spec, self._last_frame_rect, event.position())
            alt_held = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
            if hit != self._hovered_entity:
                self._hovered_entity = hit
            if hit:
                cur = Qt.CursorShape.OpenHandCursor if alt_held else Qt.CursorShape.PointingHandCursor
            else:
                cur = Qt.CursorShape.ArrowCursor
            self.setCursor(cur)
            super().mouseMoveEvent(event)
            return

        if self._drag_mode == "orbit_pending":
            if (pos - self._press_pos).manhattanLength() < 4:
                event.accept()
                return
            self._drag_mode = "orbit"
            self.interaction_started.emit()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self._last_pos = self._press_pos

        dx = float(pos.x() - self._last_pos.x())
        dy = float(pos.y() - self._last_pos.y())
        self._last_pos = pos
        if abs(dx) < 1e-3 and abs(dy) < 1e-3:
            return

        cam = self._spec["camera"]
        if self._drag_mode == "entity" and self._drag_entity is not None:
            kind, eid = self._drag_entity
            ent = self._find_entity(kind, eid)
            if ent is not None:
                ndc = self._pos_to_ndc(pos)
                hit_xz = None
                if ndc is not None:
                    hit_xz = ray_intersect_horizontal_plane(
                        cam, self._spec["aspect_ratio"], ndc[0], ndc[1], self._drag_plane_y
                    )
                if hit_xz is not None:
                    nx = hit_xz[0] + self._drag_offset_xz[0]
                    nz = hit_xz[1] + self._drag_offset_xz[1]
                else:
                    basis = compute_camera_basis(cam)
                    step = max(0.004, basis["dist"] * 0.0028)
                    rx, _ry, rz = basis["right"]
                    nx = float(ent["x"]) + dx * step * rx
                    nz = float(ent["z"]) + dx * step * rz
                if kind == "actor":
                    ent["x"] = round(max(-5.5, min(5.5, nx)), 2)
                    ent["z"] = round(max(-6.5, min(5.5, nz)), 2)
                else:
                    ent["x"] = round(max(-6.0, min(6.0, nx)), 2)
                    ent["z"] = round(max(-7.5, min(6.5, nz)), 2)
                self.entity_moved.emit()
                self.update()
            event.accept()
            return

        if self._drag_mode == "orbit":
            vx = cam["x"] - cam["target_x"]
            vy = cam["y"] - cam["target_y"]
            vz = cam["z"] - cam["target_z"]
            dist = max(0.65, math.sqrt(vx * vx + vy * vy + vz * vz))
            azimuth = math.atan2(vx, vz) - dx * 0.0085
            elev = math.asin(max(-0.98, min(0.98, vy / dist))) + dy * 0.0075
            elev = max(math.radians(-42.0), min(math.radians(74.0), elev))
            nx = cam["target_x"] + dist * math.cos(elev) * math.sin(azimuth)
            ny = cam["target_y"] + dist * math.sin(elev)
            nz = cam["target_z"] + dist * math.cos(elev) * math.cos(azimuth)
            cam["x"] = round(max(-8.0, min(8.0, nx)), 2)
            cam["y"] = round(max(0.20, min(4.50, ny)), 2)
            cam["z"] = round(max(-8.0, min(9.0, nz)), 2)
            self.camera_changed.emit()
        elif self._drag_mode == "pan":
            basis = compute_camera_basis(cam)
            scale = max(0.0025, basis["dist"] * 0.0022)
            rx, ry, rz = basis["right"]
            ux, uy, uz = basis["up"]
            shift_x = -dx * scale * rx + dy * scale * ux
            shift_y = -dx * scale * ry + dy * scale * uy
            shift_z = -dx * scale * rz + dy * scale * uz
            apply_camera_translation(cam, cam["x"] + shift_x, cam["y"] + shift_y, cam["z"] + shift_z)
            self.camera_changed.emit()
        self.update()
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        mode = self._drag_mode
        press_hit = self._press_hit
        self._drag_mode = None
        self._drag_entity = None
        self._press_hit = None
        if mode == "orbit_pending":
            if press_hit is not None:
                self._selected = press_hit
                self.entity_selected.emit(press_hit[0], press_hit[1])
                self.update()
            elif self._selected is not None:
                self._selected = None
                self.selection_cleared.emit()
                self.update()
        elif mode is not None:
            self.interaction_finished.emit()
        if self._hovered_entity:
            alt_held = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
            self.setCursor(Qt.CursorShape.OpenHandCursor if alt_held else Qt.CursorShape.PointingHandCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hovered_entity = None
        if self._drag_mode is None:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        super().leaveEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:  # type: ignore[override]
        delta = event.angleDelta().y()
        if delta == 0:
            return
        self.about_to_wheel.emit()
        cam = self._spec["camera"]
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            step = 4 if delta > 0 else -4
            cam["focal_mm"] = max(18, min(135, int(cam["focal_mm"]) + step))
            self.camera_changed.emit()
            self.update()
            event.accept()
            return

        vx = cam["x"] - cam["target_x"]
        vy = cam["y"] - cam["target_y"]
        vz = cam["z"] - cam["target_z"]
        dist = max(0.3, math.sqrt(vx * vx + vy * vy + vz * vz))
        factor = 0.90 if delta > 0 else 1.11
        new_dist = max(0.65, min(9.0, dist * factor))
        ratio = new_dist / dist
        cam["x"] = round(max(-8.0, min(8.0, cam["target_x"] + vx * ratio)), 2)
        cam["y"] = round(max(0.20, min(4.50, cam["target_y"] + vy * ratio)), 2)
        cam["z"] = round(max(-8.0, min(9.0, cam["target_z"] + vz * ratio)), 2)
        self.camera_changed.emit()
        self.update()
        event.accept()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        dpr = max(1.0, float(self.devicePixelRatioF()))
        bounds = QRectF(4, 4, self.width() - 8, self.height() - 8)
        modal_ov = None
        if self._modal_mode and self._modal_pivot_world is not None:
            modal_ov = {
                "mode": self._modal_mode,
                "constraint": self._modal_constraint,
                "pivot_world": self._modal_pivot_world,
                "mouse_pos": (float(self._modal_cur_pos.x()), float(self._modal_cur_pos.y())),
                "readout": self._modal_readout,
            }
        draw_spec = self._motion_override_spec or self._spec
        self._last_frame_rect = paint_composition(
            painter,
            bounds,
            draw_spec,
            self._characters_map,
            self._resolve_image_path,
            show_labels=True,
            dpr=dpr,
            lang=i18n.language,
            selected_entity=None if self._motion_override_spec is not None else self._selected,
            is_dark=(theme_manager.theme == "dark"),
            show_selection_hud=(self._motion_override_spec is None),
            modal_overlay=None if self._motion_override_spec is not None else modal_ov,
            clean_mode=self._clean_mode,
            resolve_source_image_path=self._resolve_source_image_path,
        )
        if self._motion_override_spec is not None and self._last_frame_rect.isValid():
            fr = self._last_frame_rect
            bar_h = 3.0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 42))
            painter.drawRect(QRectF(fr.left(), fr.top(), fr.width(), bar_h))
            painter.setBrush(QColor("#3CC9AE"))
            painter.drawRect(QRectF(fr.left(), fr.top(), fr.width() * self._motion_progress, bar_h))
        painter.end()
