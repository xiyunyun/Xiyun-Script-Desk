"""Standalone compact 3D Clay-Studio Composition Desk window (Blender-style controls)."""

from __future__ import annotations

import copy
import math
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QIcon, QKeyEvent, QKeySequence, QMouseEvent, QPainter, QPixmap, QShortcut, QWheelEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSizePolicy,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.composition import (
    ACTOR_DEFAULT_COLORS,
    ACTOR_EXPRESSION_KEYS,
    ACTOR_FOCUS_Y,
    ACTOR_POSE_KEYS,
    ALL_COMPOSITION_TEMPLATES,
    ASPECT_RATIOS,
    CAMERA_MOTION_KEYS,
    DEFAULT_SUB_POSE_BY_POSE,
    GUIDE_MODE_KEYS,
    LIGHTING_KEY_KEYS,
    MAX_ACTORS,
    MAX_PROPS,
    PROP_KIND_KEYS,
    SHOT_SIZE_KEYS,
    SUB_POSES_BY_POSE,
    SUB_POSE_TO_BASE,
    SWATCH_COLORS,
    _pose_label,
    aim_camera_at,
    analyze_shot_metrics,
    apply_camera_rotation,
    apply_camera_translation,
    apply_shot_size_to_camera,
    blender_to_internal_xyz,
    build_composition_summary_parts,
    camera_motion_label,
    camera_to_blender_params,
    compute_camera_basis,
    create_default_spec,
    expression_label,
    find_non_overlapping_actor_pos,
    find_non_overlapping_prop_pos,
    internal_to_blender_xyz,
    lighting_label,
    make_actor,
    make_prop,
    normalize_spec,
    project_camera_point,
    project_world_ray_to_axis,
    prop_kind_label,
    ray_intersect_horizontal_plane,
    ray_intersect_plane,
    sensor_size_mm,
    serialize_composition_for_ai,
    shot_size_label,
    sub_pose_label,
    switch_spec_template,
    template_label,
    world_to_camera,
)
from core.i18n import i18n, tr
from core.models import CharacterAsset, ScriptBlock, ScriptProject
from ui.icons import get_icon
from ui.theme import get_character_color, theme_manager
from ui.widgets.avatar_label import render_avatar_pixmap
from ui.widgets.composition_blocking_map import BlockingMapWidget
from ui.widgets.composition_renderer import (
    hit_test_3d_scene,
    paint_composition,
    render_composition_qimage,
)
from ui.widgets.custom_dialogs import StyledMessageDialog
from ui.widgets.persistent_popup import PersistentMenu
from ui.widgets.scrub_number_field import ScrubNumberField

_TAB_ORDER: Tuple[str, ...] = ("camera", "actors", "props")

_DEFAULT_SECTIONS_STATE: Dict[str, bool] = {
    "cam.templates": True,
    "cam.framing": False,
    "cam.shot_meta": False,
    "cam.motion_light": False,
    "cam.environment": False,
    "actor.transform": False,
    "actor.pose": False,
    "actor.mood_style": False,
    "prop.transform": False,
    "prop.meta": False,
}


class _ElidedSingleLineLabel(QLabel):
    """Fixed-height single-line label that elides with '...' and never triggers layout jitter."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__("", parent)
        self._full_text = ""
        self.setWordWrap(False)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.set_full_text(text)

    def full_text(self) -> str:
        return self._full_text

    def set_full_text(self, text: str) -> None:
        val = str(text or "")
        if val == self._full_text and self.text():
            return
        self._full_text = val
        self._apply_elide()

    def _apply_elide(self) -> None:
        avail = max(16, self.width() - 2)
        if not self._full_text:
            super().setText("")
            return
        elided = self.fontMetrics().elidedText(self._full_text, Qt.TextElideMode.ElideRight, avail)
        super().setText(elided)

    def sizeHint(self) -> QSize:  # type: ignore[override]
        return QSize(0, max(16, self.fontMetrics().height() + 2))

    def minimumSizeHint(self) -> QSize:  # type: ignore[override]
        return QSize(0, max(16, self.fontMetrics().height() + 2))

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._apply_elide()

    def changeEvent(self, event) -> None:  # type: ignore[override]
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self.updateGeometry()
            self._apply_elide()


class _BlenderSectionCard(QFrame):
    """Collapsible Blender-style inspector section card with chevron, title & live right badge."""

    toggled = Signal(str, bool)

    def __init__(
        self,
        key: str,
        title: str,
        expanded: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.key = key
        self._expanded = bool(expanded)
        self.setObjectName("CompSectionCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._header_btn = QPushButton(self)
        self._header_btn.setObjectName("CompSectionHeader")
        self._header_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._header_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._header_btn.setMinimumHeight(theme_manager.scaled(28, 24))
        self._header_btn.clicked.connect(lambda: self.set_expanded(not self._expanded, emit_signal=True))

        h_lay = QHBoxLayout(self._header_btn)
        h_lay.setContentsMargins(8, 3, 9, 3)
        h_lay.setSpacing(5)
        self._chevron_lbl = QLabel(self._header_btn)
        self._chevron_lbl.setFixedSize(12, 12)
        self._chevron_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        h_lay.addWidget(self._chevron_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        self._title_lbl = QLabel(title, self._header_btn)
        self._title_lbl.setObjectName("CompSectionTitle")
        self._title_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        h_lay.addWidget(self._title_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        self._badge_lbl = _ElidedSingleLineLabel("", self._header_btn)
        self._badge_lbl.setObjectName("CompSectionBadge")
        self._badge_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._badge_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        h_lay.addWidget(self._badge_lbl, 1, Qt.AlignmentFlag.AlignVCenter)

        outer.addWidget(self._header_btn)

        self._body = QWidget(self)
        body_outer = QVBoxLayout(self._body)
        body_outer.setContentsMargins(0, 0, 0, 0)
        body_outer.setSpacing(0)
        body_outer.addWidget(_make_divider(self._body))

        content = QWidget(self._body)
        self.body_layout = QVBoxLayout(content)
        self.body_layout.setContentsMargins(8, 7, 8, 8)
        self.body_layout.setSpacing(6)
        body_outer.addWidget(content)

        outer.addWidget(self._body)
        self._body.setVisible(self._expanded)
        self._sync_chevron()

    def is_expanded(self) -> bool:
        return self._expanded

    def set_expanded(self, expanded: bool, emit_signal: bool = True) -> None:
        target = bool(expanded)
        changed = (target != self._expanded)
        self._expanded = target
        self._body.setVisible(target)
        self._sync_chevron()
        self.updateGeometry()
        if emit_signal and changed:
            self.toggled.emit(self.key, target)

    def set_title(self, title: str) -> None:
        self._title_lbl.setText(title)

    def set_badge(self, text: str) -> None:
        self._badge_lbl.set_full_text(text)

    def _sync_chevron(self) -> None:
        p = theme_manager.palette
        ic = "chevron_down" if self._expanded else "chevron_right"
        self._chevron_lbl.setPixmap(get_icon(ic, p.text_secondary, 11, self).pixmap(QSize(11, 11)))

    def apply_theme(self) -> None:
        self._header_btn.setMinimumHeight(theme_manager.scaled(28, 24))
        self._sync_chevron()
        self._badge_lbl._apply_elide()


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
        self._characters_map: Dict[str, CharacterAsset] = {}
        self._resolve_image_path: Callable[[CharacterAsset], Optional[Path]] = lambda _c: None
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
                self._modal_num_buf = ("0." if self._modal_num_buf in ("", "-") else self._modal_num_buf + ".")
                if self._modal_num_buf == "0." and self._modal_num_buf.startswith("0"):
                    pass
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
                ent["scale"] = round(max(0.75, min(1.20, float(orig.get("scale", 1.0)) * fac)), 2)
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

    def set_state(
        self,
        spec: Dict[str, Any],
        characters_map: Dict[str, CharacterAsset],
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
        selected: Optional[Tuple[str, str]] = None,
    ) -> None:
        self._spec = spec
        self._characters_map = characters_map
        self._resolve_image_path = resolve_image_path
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
        self._last_frame_rect = paint_composition(
            painter,
            bounds,
            self._spec,
            self._characters_map,
            self._resolve_image_path,
            show_labels=True,
            dpr=dpr,
            lang=i18n.language,
            selected_entity=self._selected,
            is_dark=(theme_manager.theme == "dark"),
            show_selection_hud=True,
            modal_overlay=modal_ov,
        )
        painter.end()


def _make_divider(parent: QWidget) -> QFrame:
    line = QFrame(parent)
    line.setObjectName("CompDivider")
    line.setFixedHeight(1)
    line.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    return line


def _make_color_dot_icon(hex_color: str, filled: bool = True, size: int = 8) -> QIcon:
    dpr = 2.0
    px = int(round(size * dpr))
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    col = QColor(hex_color)
    r = QRectF(1.0 * dpr, 1.0 * dpr, (size - 2.0) * dpr, (size - 2.0) * dpr)
    if filled:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(col)
    else:
        pen = painter.pen()
        pen.setColor(col)
        pen.setWidthF(1.2 * dpr)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(r)
    painter.end()
    pm.setDevicePixelRatio(dpr)
    return QIcon(pm)


def _make_seg_track(parent: QWidget) -> Tuple[QFrame, QHBoxLayout]:
    track = QFrame(parent)
    track.setObjectName("CompSegTrack")
    track.setMinimumWidth(0)
    track.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    lay = QHBoxLayout(track)
    lay.setContentsMargins(2, 2, 2, 2)
    lay.setSpacing(2)
    return track, lay


def _make_track_btn(
    text: str,
    parent: QWidget,
    checked: bool = False,
    equal_ignore: bool = True,
    min_h: int = 23,
) -> QToolButton:
    btn = QToolButton(parent)
    btn.setObjectName("CompTrackBtn")
    btn.setText(text)
    btn.setCheckable(True)
    btn.setChecked(checked)
    btn.setMinimumHeight(theme_manager.scaled(min_h, max(18, min_h - 4)))
    if equal_ignore:
        btn.setMinimumWidth(0)
        btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    else:
        btn.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return btn


def _refresh_char_button(
    btn: QPushButton,
    char_id: Optional[str],
    characters: List[CharacterAsset],
    resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    owner: QWidget,
) -> None:
    char = next((c for c in characters if c.id == char_id), None) if char_id else None
    dpr = max(1.0, float(owner.devicePixelRatioF()))
    if char is not None:
        pm = render_avatar_pixmap(
            resolve_image_path(char),
            size=20,
            radius=10,
            dpr=dpr,
            fallback_color=get_character_color(char.color_key),
            fallback_char=char.name or char.alias or "?",
        )
        btn.setIcon(QIcon(pm))
        btn.setText(f"  {char.name}" + (f" ({char.alias})" if char.alias else ""))
    else:
        btn.setIcon(get_icon("user", theme_manager.palette.text_secondary, 15, owner))
        btn.setText(f"  {tr('comp_desk.char_generic')}")


def _popup_char_picker(
    anchor_btn: QPushButton,
    current_id: Optional[str],
    characters: List[CharacterAsset],
    resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    on_pick: Callable[[Optional[str]], None],
    owner: QWidget,
) -> None:
    def _populate(menu: PersistentMenu) -> None:
        dpr = max(1.0, float(owner.devicePixelRatioF()))
        for char in characters:
            pm = render_avatar_pixmap(
                resolve_image_path(char),
                size=18,
                radius=9,
                dpr=dpr,
                fallback_color=get_character_color(char.color_key),
                fallback_char=char.name or char.alias or "?",
            )
            lbl = f"{char.name} ({char.alias})" if char.alias else char.name
            menu.add_item(
                lbl,
                callback=lambda cid=char.id: on_pick(cid),
                icon=QIcon(pm),
                checkable=True,
                checked=(current_id == char.id),
            )
        if characters:
            menu.add_separator()
        menu.add_item(
            tr("comp_desk.char_generic"),
            callback=lambda: on_pick(None),
            icon=get_icon("user", theme_manager.palette.text_secondary, 14, owner),
            checkable=True,
            checked=(current_id is None),
        )

    PersistentMenu.toggle_for(anchor_btn, _populate, prefer_above=False, min_width=210)


class CompositionDeskWindow(QWidget):
    """Compact frameless 3D Composition Desk with Viewfinder, Blocking Map & Blender-style Inspector."""

    before_first_edit_for_block = Signal(str)
    spec_updated = Signal(str)
    spec_cleared = Signal(str)
    backdrop_focus_changed = Signal(bool)
    expanded_changed = Signal(bool)
    sections_state_changed = Signal(dict)
    shot_navigated = Signal(str)
    duration_updated = Signal(str)

    def __init__(
        self,
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._resolve_image_path = resolve_image_path
        self._project: Optional[ScriptProject] = None
        self._block: Optional[ScriptBlock] = None
        self._block_idx_1based: int = 1
        self._spec: Dict[str, Any] = create_default_spec()
        self._selected: Optional[Tuple[str, str]] = ("actor", "a1")
        self._edited_blocks_this_session: set[str] = set()
        self._undo_stack: List[Tuple[Dict[str, Any], Optional[Tuple[str, str]], float]] = []
        self._redo_stack: List[Tuple[Dict[str, Any], Optional[Tuple[str, str]], float]] = []
        self._gesture_snapshot: Optional[Tuple[Dict[str, Any], Optional[Tuple[str, str]], float]] = None
        self._coalesce_key: Optional[str] = None
        self._coalesce_timer = QTimer(self)
        self._coalesce_timer.setSingleShot(True)
        self._coalesce_timer.timeout.connect(self._end_coalesce)
        self._is_expanded = False
        self._normal_geometry: Optional[QRect] = None
        self._normal_size: Optional[QSize] = None
        self._normal_rel_offset: Optional[QPoint] = None
        self._drag_offset: Optional[QPoint] = None
        self._parent_drag_offset: Optional[QPoint] = None
        self._last_parent_pos: Optional[QPoint] = (
            parent.geometry().topLeft() if parent is not None else None
        )
        self._syncing_parent_drag = False
        self._modal_app_filter_installed = False
        self._header_press_global: Optional[QPoint] = None
        self._header_press_frac_x: float = 0.5
        self._close_hovered = False
        self._syncing_ui = False
        self._positioned_once = False
        self._active_tab_key = "camera"
        self._scrub_fields: List[ScrubNumberField] = []
        self._sections: Dict[str, _BlenderSectionCard] = {}
        self._section_title_keys: Dict[str, str] = {}
        self._sections_state: Dict[str, bool] = dict(_DEFAULT_SECTIONS_STATE)

        if parent is not None:
            parent.installEventFilter(self)

        self._build_ui()
        self.resize(1000, 668)
        self.setMinimumSize(880, 580)

        self._sc_undo = QShortcut(QKeySequence.StandardKey.Undo, self)
        self._sc_undo.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._sc_undo.activated.connect(self._on_shortcut_undo)
        self._sc_redo_y = QShortcut(QKeySequence("Ctrl+Y"), self)
        self._sc_redo_y.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._sc_redo_y.activated.connect(self._on_shortcut_redo)
        self._sc_redo_sz = QShortcut(QKeySequence("Ctrl+Shift+Z"), self)
        self._sc_redo_sz.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._sc_redo_sz.activated.connect(self._on_shortcut_redo)

        i18n.language_changed.connect(self.retranslate_ui)
        theme_manager.theme_changed.connect(self.apply_theme)
        theme_manager.scale_changed.connect(self.apply_theme)
        self.apply_theme()

    def _reg_scrub(self, field: ScrubNumberField) -> ScrubNumberField:
        field.interaction_started.connect(self._on_interaction_started)
        field.interaction_finished.connect(self._on_interaction_finished)
        self._scrub_fields.append(field)
        return field

    def _sync_close_icon(self, hovered: bool = False) -> None:
        self._close_hovered = bool(hovered)
        color = "#FFFFFF" if self._close_hovered else theme_manager.palette.text_secondary
        self._close_btn.setIcon(get_icon("win_close", color, 13, self))

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 20)
        outer.setSpacing(0)
        self._outer_layout = outer

        self._surface = QFrame(self)
        self._surface.setObjectName("CompDeskSurface")
        self._surface.setProperty("expanded", "false")
        surf_lay = QVBoxLayout(self._surface)
        surf_lay.setContentsMargins(0, 0, 0, 0)
        surf_lay.setSpacing(0)

        # ---- Header ----
        self._header = QFrame(self._surface)
        self._header.setObjectName("CompDeskHeader")
        self._header.setProperty("expanded", "false")
        h_lay = QHBoxLayout(self._header)
        h_lay.setContentsMargins(14, 8, 8, 8)
        h_lay.setSpacing(6)

        self._icon_lbl = QLabel(self._header)
        h_lay.addWidget(self._icon_lbl, 0)

        self._title_lbl = QLabel(tr("comp_desk.title"), self._header)
        self._title_lbl.setObjectName("DialogTitle")
        h_lay.addWidget(self._title_lbl, 0)

        self._autosave_badge = QLabel(tr("comp_desk.autosaved"), self._header)
        self._autosave_badge.setObjectName("CompSavedBadge")
        h_lay.addWidget(self._autosave_badge, 0)

        self._prev_shot_btn = QToolButton(self._header)
        self._prev_shot_btn.setObjectName("CompHeaderIconBtn")
        self._prev_shot_btn.setIconSize(QSize(13, 13))
        self._prev_shot_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._prev_shot_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._prev_shot_btn.setToolTip(tr("comp_desk.prev_shot"))
        self._prev_shot_btn.clicked.connect(lambda: self._navigate_shot(-1))
        h_lay.addWidget(self._prev_shot_btn, 0)

        self._shot_nav_lbl = QLabel("—", self._header)
        self._shot_nav_lbl.setObjectName("CompNavBadge")
        self._shot_nav_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h_lay.addWidget(self._shot_nav_lbl, 0)

        self._next_shot_btn = QToolButton(self._header)
        self._next_shot_btn.setObjectName("CompHeaderIconBtn")
        self._next_shot_btn.setIconSize(QSize(13, 13))
        self._next_shot_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._next_shot_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._next_shot_btn.setToolTip(tr("comp_desk.next_shot"))
        self._next_shot_btn.clicked.connect(lambda: self._navigate_shot(1))
        h_lay.addWidget(self._next_shot_btn, 0)

        h_lay.addStretch(1)

        self._undo_btn = QToolButton(self._header)
        self._undo_btn.setObjectName("CompHeaderIconBtn")
        self._undo_btn.setIconSize(QSize(14, 14))
        self._undo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._undo_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._undo_btn.setToolTip(tr("comp_desk.undo"))
        self._undo_btn.setEnabled(False)
        self._undo_btn.clicked.connect(self._undo)
        h_lay.addWidget(self._undo_btn, 0)

        self._redo_btn = QToolButton(self._header)
        self._redo_btn.setObjectName("CompHeaderIconBtn")
        self._redo_btn.setIconSize(QSize(14, 14))
        self._redo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._redo_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._redo_btn.setToolTip(tr("comp_desk.redo"))
        self._redo_btn.setEnabled(False)
        self._redo_btn.clicked.connect(self._redo)
        h_lay.addWidget(self._redo_btn, 0)

        self._reset_btn = QPushButton(tr("comp_desk.reset_view"), self._header)
        self._reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._reset_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._reset_btn.clicked.connect(self._on_reset_view)
        h_lay.addWidget(self._reset_btn, 0)

        self._export_btn = QPushButton(tr("comp_desk.export_png"), self._header)
        self._export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._export_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._export_btn.clicked.connect(self._on_export_png)
        h_lay.addWidget(self._export_btn, 0)

        self._clear_btn = QPushButton(tr("comp_desk.clear"), self._header)
        self._clear_btn.setObjectName("DangerButton")
        self._clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._clear_btn.clicked.connect(self._on_clear_comp)
        h_lay.addWidget(self._clear_btn, 0)

        self._expand_btn = QToolButton(self._header)
        self._expand_btn.setObjectName("CompHeaderIconBtn")
        self._expand_btn.setIconSize(QSize(13, 13))
        self._expand_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._expand_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._expand_btn.clicked.connect(self._toggle_expand_window)
        h_lay.addWidget(self._expand_btn, 0)

        self._close_btn = QToolButton(self._header)
        self._close_btn.setObjectName("DialogCloseBtn")
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.setIconSize(QSize(13, 13))
        self._close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._close_btn.clicked.connect(self.close)
        h_lay.addWidget(self._close_btn, 0)

        self._header.installEventFilter(self)
        self._title_lbl.installEventFilter(self)
        self._close_btn.installEventFilter(self)
        self.installEventFilter(self)
        surf_lay.addWidget(self._header)

        # ---- Main Two-Pane Compact Body ----
        body = QFrame(self._surface)
        body.setObjectName("DialogBody")
        body_lay = QHBoxLayout(body)
        body_lay.setContentsMargins(12, 10, 12, 8)
        body_lay.setSpacing(10)

        # Left Stage: Slim Toolbar + 3D Viewfinder + Compact AI Preview
        left = QVBoxLayout()
        left.setSpacing(7)

        tb_row = QHBoxLayout()
        tb_row.setSpacing(4)
        self._tb_row = tb_row

        ar_track, ar_lay = _make_seg_track(body)
        ar_track.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self._ar_btns: Dict[str, QToolButton] = {}
        for ar_name, _rw, _rh in ASPECT_RATIOS:
            b = _make_track_btn(ar_name, ar_track, equal_ignore=False, min_h=21)
            b.clicked.connect(lambda _c=False, a=ar_name: self._set_aspect_ratio(a))
            ar_lay.addWidget(b)
            self._ar_btns[ar_name] = b
        tb_row.addWidget(ar_track, 0)

        lens_track, lens_lay = _make_seg_track(body)
        lens_track.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self._lens_btns: Dict[int, QToolButton] = {}
        for mm in (24, 35, 50, 85):
            b = _make_track_btn(f"{mm}mm", lens_track, equal_ignore=False, min_h=21)
            b.clicked.connect(lambda _c=False, f=mm: self._set_focal(f))
            lens_lay.addWidget(b)
            self._lens_btns[mm] = b
        tb_row.addWidget(lens_track, 0)

        self._mode_badge = QLabel(tr("comp_desk.mode.view"), body)
        self._mode_badge.setObjectName("CompModeBadge")
        self._mode_badge.setProperty("mode", "view")
        self._mode_badge.setProperty("axis", "")
        self._mode_badge.setToolTip(tr("comp_desk.mode_tip"))
        self._mode_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tb_row.addWidget(self._mode_badge, 0)

        tb_row.addStretch(1)
        self._guides_chk = QCheckBox(tr("comp_desk.guides"), body)
        self._guides_chk.setChecked(True)
        self._guides_chk.toggled.connect(self._on_guides_toggled)
        tb_row.addWidget(self._guides_chk, 0)
        left.addLayout(tb_row)

        vf_frame = QFrame(body)
        vf_frame.setObjectName("CompViewfinderFrame")
        vf_lay = QVBoxLayout(vf_frame)
        vf_lay.setContentsMargins(4, 4, 4, 4)
        self._viewfinder = _Interactive3DViewfinder(vf_frame)
        self._viewfinder.camera_changed.connect(self._on_3d_camera_dragged)
        self._viewfinder.entity_moved.connect(self._on_3d_entity_moved)
        self._viewfinder.entity_selected.connect(self._on_entity_selected)
        self._viewfinder.selection_cleared.connect(self._on_selection_cleared)
        self._viewfinder.interaction_started.connect(self._on_interaction_started)
        self._viewfinder.interaction_finished.connect(self._on_interaction_finished)
        self._viewfinder.modal_state_changed.connect(self._on_modal_state_changed)
        self._viewfinder.modal_cancelled.connect(self._on_modal_cancelled)
        self._viewfinder.about_to_wheel.connect(self._on_3d_about_to_wheel)
        vf_lay.addWidget(self._viewfinder, 1)
        left.addWidget(vf_frame, 1)

        self._sum_box = QFrame(body)
        self._sum_box.setObjectName("CompSummaryBox")
        self._sum_box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        sum_lay = QVBoxLayout(self._sum_box)
        sum_lay.setContentsMargins(10, 6, 10, 6)
        sum_lay.setSpacing(3)
        self._sum_lay = sum_lay

        sum_hdr = QHBoxLayout()
        sum_hdr.setSpacing(8)
        self._sum_title = QLabel(tr("comp_desk.summary_title"), self._sum_box)
        self._sum_title.setObjectName("CompFieldLabel")
        self._sum_meta = _ElidedSingleLineLabel("", self._sum_box)
        self._sum_meta.setObjectName("CompSummaryMeta")
        self._sum_meta.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        sum_hdr.addWidget(self._sum_title, 0)
        sum_hdr.addWidget(self._sum_meta, 1)
        sum_lay.addLayout(sum_hdr)

        cast_row = QHBoxLayout()
        cast_row.setSpacing(6)
        self._sum_cast_tag = QLabel(tr("comp_desk.sum_tag_cast"), self._sum_box)
        self._sum_cast_tag.setObjectName("CompSummaryTag")
        self._sum_cast_tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._sum_cast_lbl = _ElidedSingleLineLabel("", self._sum_box)
        self._sum_cast_lbl.setObjectName("CompSummaryLabel")
        cast_row.addWidget(self._sum_cast_tag, 0)
        cast_row.addWidget(self._sum_cast_lbl, 1)
        sum_lay.addLayout(cast_row)

        stage_row = QHBoxLayout()
        stage_row.setSpacing(6)
        self._sum_stage_tag = QLabel(tr("comp_desk.sum_tag_stage"), self._sum_box)
        self._sum_stage_tag.setObjectName("CompSummaryTag")
        self._sum_stage_tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._sum_stage_lbl = _ElidedSingleLineLabel("", self._sum_box)
        self._sum_stage_lbl.setObjectName("CompSummarySubLabel")
        stage_row.addWidget(self._sum_stage_tag, 0)
        stage_row.addWidget(self._sum_stage_lbl, 1)
        sum_lay.addLayout(stage_row)
        left.addWidget(self._sum_box)

        body_lay.addLayout(left, 11)

        # Right Compact Rail: Top-Down Blocking Map + 3-Tab Inspector
        self._inspector_pane = QFrame(body)
        self._inspector_pane.setObjectName("CompInspectorPane")
        self._inspector_pane.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        pane_lay = QVBoxLayout(self._inspector_pane)
        pane_lay.setContentsMargins(8, 8, 6, 8)
        pane_lay.setSpacing(7)

        bm_hdr = QHBoxLayout()
        bm_hdr.setSpacing(6)
        self._bm_title = QLabel(tr("comp_desk.blocking_title"), self._inspector_pane)
        self._bm_title.setObjectName("CompGroupTitle")
        bm_hdr.addWidget(self._bm_title, 1)
        self._bm_tip = QLabel(tr("comp_desk.blocking_hint"), self._inspector_pane)
        self._bm_tip.setObjectName("CompHintLabel")
        self._bm_tip.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        bm_hdr.addWidget(self._bm_tip, 0)
        pane_lay.addLayout(bm_hdr)

        bm_frame = QFrame(self._inspector_pane)
        bm_frame.setObjectName("CompBlockingFrame")
        bm_lay = QVBoxLayout(bm_frame)
        bm_lay.setContentsMargins(2, 2, 2, 2)
        self._blocking_map = BlockingMapWidget(bm_frame)
        self._blocking_map.stage_changed.connect(self._on_blocking_map_changed)
        self._blocking_map.entity_selected.connect(self._on_entity_selected)
        self._blocking_map.selection_cleared.connect(self._on_selection_cleared)
        self._blocking_map.interaction_started.connect(self._on_interaction_started)
        self._blocking_map.interaction_finished.connect(self._on_interaction_finished)
        bm_lay.addWidget(self._blocking_map)
        pane_lay.addWidget(bm_frame, 0)

        # 3-Tab Segmented Bar
        tab_track = QFrame(self._inspector_pane)
        tab_track.setObjectName("CompTabTrack")
        tab_lay = QHBoxLayout(tab_track)
        tab_lay.setContentsMargins(2, 2, 2, 2)
        tab_lay.setSpacing(2)
        self._tab_btns: Dict[str, QToolButton] = {}
        for tkey in _TAB_ORDER:
            tb = QToolButton(tab_track)
            tb.setObjectName("CompTabBtn")
            tb.setText(tr(f"comp_desk.tab.{tkey}"))
            tb.setCheckable(True)
            tb.setMinimumWidth(0)
            tb.setMinimumHeight(theme_manager.scaled(24, 21))
            tb.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            tb.setCursor(Qt.CursorShape.PointingHandCursor)
            tb.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            tb.clicked.connect(lambda _c=False, k=tkey: self._set_active_tab(k))
            tab_lay.addWidget(tb, 1)
            self._tab_btns[tkey] = tb
        pane_lay.addWidget(tab_track)

        # Width-Locked Scrollable Stack
        self._inspector_scroll = QScrollArea(self._inspector_pane)
        self._inspector_scroll.setObjectName("TransparentScroll")
        self._inspector_scroll.setWidgetResizable(True)
        self._inspector_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._inspector_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._inspector_scroll.viewport().installEventFilter(self)

        self._inspector_host = QWidget(self._inspector_scroll)
        self._inspector_host.setObjectName("TransparentHost")
        host_lay = QVBoxLayout(self._inspector_host)
        host_lay.setContentsMargins(0, 0, 2, 2)
        host_lay.setSpacing(0)

        self._inspector_stack = QStackedWidget(self._inspector_host)
        self._inspector_stack.setMinimumWidth(0)
        self._inspector_stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        host_lay.addWidget(self._inspector_stack)
        host_lay.addStretch(1)

        self._cam_page = self._build_camera_page()
        self._actors_page = self._build_actors_page()
        self._props_page = self._build_props_page()
        self._tab_pages = [self._cam_page, self._actors_page, self._props_page]
        for pg in self._tab_pages:
            self._inspector_stack.addWidget(pg)

        self._inspector_scroll.setWidget(self._inspector_host)
        pane_lay.addWidget(self._inspector_scroll, 1)
        body_lay.addWidget(self._inspector_pane, 0)

        surf_lay.addWidget(body, 1)

        self._status_bar = QFrame(self._surface)
        self._status_bar.setObjectName("CompDeskStatusBar")
        self._status_bar.setProperty("expanded", "false")
        sb_lay = QHBoxLayout(self._status_bar)
        sb_lay.setContentsMargins(12, 3, 4, 3)
        sb_lay.setSpacing(8)
        self._hint_lbl = _ElidedSingleLineLabel(tr("comp_desk.hint_3d_nav"), self._status_bar)
        self._hint_lbl.setObjectName("CompHintLabel")
        self._hint_lbl.setToolTip(tr("comp_desk.hint_3d_nav"))
        sb_lay.addWidget(self._hint_lbl, 1, Qt.AlignmentFlag.AlignVCenter)
        self._size_grip = QSizeGrip(self._status_bar)
        sb_lay.addWidget(self._size_grip, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)
        surf_lay.addWidget(self._status_bar)

        outer.addWidget(self._surface)
        self._set_active_tab("camera")

    def _make_section(self, key: str, title_key: str, parent: QWidget) -> _BlenderSectionCard:
        sec = _BlenderSectionCard(
            key,
            tr(title_key),
            expanded=self._sections_state.get(key, _DEFAULT_SECTIONS_STATE.get(key, False)),
            parent=parent,
        )
        sec.toggled.connect(self._on_section_toggled)
        self._sections[key] = sec
        self._section_title_keys[key] = title_key
        return sec

    def _on_section_toggled(self, key: str, expanded: bool) -> None:
        self._sections_state[key] = bool(expanded)
        self._inspector_stack.updateGeometry()
        self._inspector_host.updateGeometry()
        self._sync_inspector_width()
        QTimer.singleShot(0, self._sync_inspector_width)
        self.sections_state_changed.emit(dict(self._sections_state))

    def apply_sections_state(self, state: Optional[Dict[str, bool]]) -> None:
        merged = dict(_DEFAULT_SECTIONS_STATE)
        if isinstance(state, dict):
            for k in _DEFAULT_SECTIONS_STATE:
                if k in state:
                    merged[k] = bool(state[k])
        self._sections_state = merged
        for k, sec in self._sections.items():
            sec.set_expanded(merged.get(k, False), emit_signal=False)
        self._sync_inspector_width()

    # ---- Tab 0: Blender-Style Collapsible Camera Sections ----
    def _build_camera_page(self) -> QWidget:
        page = QWidget(self._inspector_stack)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 2, 0, 6)
        lay.setSpacing(5)

        # 1. Composition Presets (ONLY section expanded by default)
        sec_tmpl = self._make_section("cam.templates", "comp_desk.sec.cam_templates", page)
        t_grid = QGridLayout()
        t_grid.setContentsMargins(0, 0, 0, 0)
        t_grid.setHorizontalSpacing(4)
        t_grid.setVerticalSpacing(3)
        t_grid.setColumnStretch(0, 1)
        t_grid.setColumnStretch(1, 1)
        self._tmpl_btns: Dict[str, QToolButton] = {}
        for idx, tmpl in enumerate(ALL_COMPOSITION_TEMPLATES):
            btn = QToolButton(sec_tmpl)
            btn.setObjectName("CompTemplateTile")
            btn.setText(tr(f"comp_desk.tmpl.{tmpl}"))
            btn.setCheckable(True)
            btn.setMinimumWidth(0)
            btn.setMinimumHeight(theme_manager.scaled(24, 20))
            btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.clicked.connect(lambda _c=False, t=tmpl: self._set_template(t))
            t_grid.addWidget(btn, idx // 2, idx % 2)
            self._tmpl_btns[tmpl] = btn
        sec_tmpl.body_layout.addLayout(t_grid)
        lay.addWidget(sec_tmpl)

        # 2. Framing & Camera
        sec_frame = self._make_section("cam.framing", "comp_desk.sec.cam_framing", page)
        self._cam_pos_lbl = QLabel(tr("comp_desk.cam.pos_group"), sec_frame)
        self._cam_pos_lbl.setObjectName("CompFieldLabel")
        sec_frame.body_layout.addWidget(self._cam_pos_lbl)
        pos_row = QHBoxLayout()
        pos_row.setSpacing(4)
        self._nf_cam_x = self._reg_scrub(ScrubNumberField(tr("comp_desk.cam.x"), -8.0, 8.0, 0.0, step=0.1, sensitivity=0.02, unit="m", decimals=2, default_value=0.0, parent=sec_frame))
        self._nf_cam_y = self._reg_scrub(ScrubNumberField(tr("comp_desk.cam.y"), -9.0, 8.0, -3.15, step=0.1, sensitivity=0.02, unit="m", decimals=2, default_value=-3.15, parent=sec_frame))
        self._nf_cam_z = self._reg_scrub(ScrubNumberField(tr("comp_desk.cam.z"), 0.20, 4.50, 1.48, step=0.1, sensitivity=0.015, unit="m", decimals=2, default_value=1.48, parent=sec_frame))
        self._nf_cam_x.value_changed.connect(lambda v: self._on_cam_translate_blender(bx=v))
        self._nf_cam_y.value_changed.connect(lambda v: self._on_cam_translate_blender(by=v))
        self._nf_cam_z.value_changed.connect(lambda v: self._on_cam_translate_blender(bz=v))
        for nf in (self._nf_cam_x, self._nf_cam_y, self._nf_cam_z):
            pos_row.addWidget(nf, 1)
        sec_frame.body_layout.addLayout(pos_row)

        self._shot_size_lbl = QLabel(tr("comp_desk.shot_size_group"), sec_frame)
        self._shot_size_lbl.setObjectName("CompFieldLabel")
        sec_frame.body_layout.addWidget(self._shot_size_lbl)
        ss_track, ss_lay = _make_seg_track(sec_frame)
        self._shot_size_btns: Dict[str, QToolButton] = {}
        for sk in SHOT_SIZE_KEYS:
            sb = _make_track_btn(tr(f"comp_desk.shot_size.{sk}"), ss_track, min_h=20)
            sb.clicked.connect(lambda _c=False, s=sk: self._on_set_shot_size(s))
            ss_lay.addWidget(sb, 1)
            self._shot_size_btns[sk] = sb
        sec_frame.body_layout.addWidget(ss_track)

        self._cam_rot_lbl = QLabel(tr("comp_desk.cam.rot_group"), sec_frame)
        self._cam_rot_lbl.setObjectName("CompFieldLabel")
        sec_frame.body_layout.addWidget(self._cam_rot_lbl)
        rot_row = QHBoxLayout()
        rot_row.setSpacing(4)
        self._nf_cam_pitch = self._reg_scrub(ScrubNumberField(tr("comp_desk.cam.pitch"), -75.0, 75.0, 0.0, step=1.0, sensitivity=0.4, unit="°", decimals=0, signed=True, default_value=0.0, parent=sec_frame))
        self._nf_cam_yaw = self._reg_scrub(ScrubNumberField(tr("comp_desk.cam.yaw"), -180.0, 180.0, 0.0, step=5.0, sensitivity=0.5, unit="°", decimals=0, signed=True, default_value=0.0, parent=sec_frame))
        self._nf_cam_roll = self._reg_scrub(ScrubNumberField(tr("comp_desk.cam.roll"), -30.0, 30.0, 0.0, step=1.0, sensitivity=0.3, unit="°", decimals=0, signed=True, default_value=0.0, parent=sec_frame))
        self._nf_cam_pitch.value_changed.connect(lambda v: self._on_cam_rotate(pitch_deg=v))
        self._nf_cam_yaw.value_changed.connect(lambda v: self._on_cam_rotate(yaw_deg=v))
        self._nf_cam_roll.value_changed.connect(lambda v: self._on_cam_rotate(roll_deg=v))
        for nf in (self._nf_cam_pitch, self._nf_cam_yaw, self._nf_cam_roll):
            rot_row.addWidget(nf, 1)
        sec_frame.body_layout.addLayout(rot_row)

        lens_row = QHBoxLayout()
        lens_row.setSpacing(4)
        self._nf_cam_focal = self._reg_scrub(ScrubNumberField(tr("comp_desk.cam.focal"), 18.0, 135.0, 35.0, step=1.0, sensitivity=0.35, unit="mm", decimals=0, default_value=35.0, parent=sec_frame))
        self._nf_cam_focal.value_changed.connect(self._on_cam_focal_field)
        lens_row.addWidget(self._nf_cam_focal, 1)
        self._aim_btn = QToolButton(sec_frame)
        self._aim_btn.setObjectName("CompMiniBtn")
        self._aim_btn.setText(tr("comp_desk.aim_actor"))
        self._aim_btn.setMinimumHeight(theme_manager.scaled(24, 21))
        self._aim_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._aim_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._aim_btn.clicked.connect(self._on_aim_active_entity)
        lens_row.addWidget(self._aim_btn, 0)
        sec_frame.body_layout.addLayout(lens_row)
        lay.addWidget(sec_frame)

        # 3. Duration & Guides
        sec_meta = self._make_section("cam.shot_meta", "comp_desk.sec.cam_shot_meta", page)
        dur_row = QHBoxLayout()
        dur_row.setSpacing(4)
        self._nf_duration = self._reg_scrub(ScrubNumberField(tr("comp_desk.duration"), 0.0, 60.0, 0.0, step=0.5, sensitivity=0.04, unit="s", decimals=1, default_value=0.0, parent=sec_meta))
        self._nf_duration.value_changed.connect(self._on_duration_field_changed)
        dur_row.addWidget(self._nf_duration, 1)
        self._inherit_btn = QToolButton(sec_meta)
        self._inherit_btn.setObjectName("CompMiniBtn")
        self._inherit_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._inherit_btn.setIconSize(QSize(12, 12))
        self._inherit_btn.setText(tr("comp_desk.inherit_prev"))
        self._inherit_btn.setToolTip(tr("comp_desk.inherit_prev_tip"))
        self._inherit_btn.setMinimumHeight(theme_manager.scaled(24, 21))
        self._inherit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._inherit_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._inherit_btn.clicked.connect(self._on_inherit_prev_shot)
        dur_row.addWidget(self._inherit_btn, 0)
        sec_meta.body_layout.addLayout(dur_row)

        gm_row = QHBoxLayout()
        gm_row.setSpacing(6)
        self._gm_lbl = QLabel(tr("comp_desk.cam.guide_mode"), sec_meta)
        self._gm_lbl.setObjectName("CompFieldLabel")
        self._gm_lbl.setFixedWidth(theme_manager.scaled(46, 38))
        gm_row.addWidget(self._gm_lbl, 0)
        gm_track, gm_lay = _make_seg_track(sec_meta)
        self._guide_btns: Dict[str, QToolButton] = {}
        for gk in GUIDE_MODE_KEYS:
            b = _make_track_btn(tr(f"comp_desk.guide.{gk}"), gm_track, min_h=20)
            b.clicked.connect(lambda _c=False, k=gk: self._set_guide_mode(k))
            gm_lay.addWidget(b, 1)
            self._guide_btns[gk] = b
        gm_row.addWidget(gm_track, 1)
        sec_meta.body_layout.addLayout(gm_row)
        lay.addWidget(sec_meta)

        # 4. Motion & Lighting
        sec_ml = self._make_section("cam.motion_light", "comp_desk.sec.cam_motion_light", page)
        self._motion_lbl = QLabel(tr("comp_desk.cam.motion"), sec_ml)
        self._motion_lbl.setObjectName("CompFieldLabel")
        sec_ml.body_layout.addWidget(self._motion_lbl)
        motion_grid = QGridLayout()
        motion_grid.setContentsMargins(0, 0, 0, 0)
        motion_grid.setHorizontalSpacing(4)
        motion_grid.setVerticalSpacing(3)
        for c in range(4):
            motion_grid.setColumnStretch(c, 1)
        self._motion_btns: Dict[str, QToolButton] = {}
        for idx, mk in enumerate(CAMERA_MOTION_KEYS):
            mb = QToolButton(sec_ml)
            mb.setObjectName("CompExprPill")
            mb.setText(tr(f"comp_desk.motion.{mk}"))
            mb.setCheckable(True)
            mb.setMinimumWidth(0)
            mb.setMinimumHeight(theme_manager.scaled(22, 19))
            mb.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            mb.setCursor(Qt.CursorShape.PointingHandCursor)
            mb.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            mb.clicked.connect(lambda _c=False, k=mk: self._set_camera_motion(k))
            motion_grid.addWidget(mb, idx // 4, idx % 4)
            self._motion_btns[mk] = mb
        sec_ml.body_layout.addLayout(motion_grid)

        self._light_lbl = QLabel(tr("comp_desk.cam.lighting"), sec_ml)
        self._light_lbl.setObjectName("CompFieldLabel")
        sec_ml.body_layout.addWidget(self._light_lbl)
        light_grid = QGridLayout()
        light_grid.setContentsMargins(0, 0, 0, 0)
        light_grid.setHorizontalSpacing(4)
        light_grid.setVerticalSpacing(3)
        for c in range(3):
            light_grid.setColumnStretch(c, 1)
        self._light_btns: Dict[str, QToolButton] = {}
        for idx, lk in enumerate(LIGHTING_KEY_KEYS):
            lb = QToolButton(sec_ml)
            lb.setObjectName("CompExprPill")
            lb.setText(tr(f"comp_desk.light.{lk}"))
            lb.setCheckable(True)
            lb.setMinimumWidth(0)
            lb.setMinimumHeight(theme_manager.scaled(22, 19))
            lb.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            lb.setCursor(Qt.CursorShape.PointingHandCursor)
            lb.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            lb.clicked.connect(lambda _c=False, k=lk: self._set_lighting(k))
            light_grid.addWidget(lb, idx // 3, idx % 3)
            self._light_btns[lk] = lb
        sec_ml.body_layout.addLayout(light_grid)
        lay.addWidget(sec_ml)

        # 5. Environment
        sec_env = self._make_section("cam.environment", "comp_desk.sec.cam_env", page)
        self._env_edit = QLineEdit(sec_env)
        self._env_edit.setPlaceholderText(tr("comp_desk.env_placeholder"))
        self._env_edit.textChanged.connect(self._on_env_changed)
        sec_env.body_layout.addWidget(self._env_edit)
        lay.addWidget(sec_env)

        lay.addStretch(1)
        return page

    # ---- Tab 1: Actors (pinned picker + 3 collapsible Blender sections) ----
    def _build_actors_page(self) -> QWidget:
        page = QWidget(self._inspector_stack)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 2, 0, 6)
        lay.setSpacing(5)

        self._actor_strip = QHBoxLayout()
        self._actor_strip.setSpacing(4)
        lay.addLayout(self._actor_strip)

        self._actor_char_btn = QPushButton(page)
        self._actor_char_btn.setObjectName("CompCharPickBtn")
        self._actor_char_btn.setMinimumHeight(theme_manager.scaled(30, 25))
        self._actor_char_btn.setIconSize(QSize(20, 20))
        self._actor_char_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._actor_char_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._actor_char_btn.clicked.connect(self._on_pick_actor_char)
        lay.addWidget(self._actor_char_btn)

        # 1. Position & Facing
        sec_tr = self._make_section("actor.transform", "comp_desk.sec.actor_transform", page)
        self._actor_pos_lbl = QLabel(tr("comp_desk.actor.pos_group"), sec_tr)
        self._actor_pos_lbl.setObjectName("CompFieldLabel")
        sec_tr.body_layout.addWidget(self._actor_pos_lbl)
        apos_row = QHBoxLayout()
        apos_row.setSpacing(4)
        self._nf_actor_x = self._reg_scrub(ScrubNumberField(tr("comp_desk.actor.x"), -5.5, 5.5, 0.0, step=0.1, sensitivity=0.02, unit="m", decimals=2, default_value=0.0, parent=sec_tr))
        self._nf_actor_y = self._reg_scrub(ScrubNumberField(tr("comp_desk.actor.y"), -5.5, 6.5, 0.0, step=0.1, sensitivity=0.02, unit="m", decimals=2, default_value=0.0, parent=sec_tr))
        self._nf_actor_z = self._reg_scrub(ScrubNumberField(tr("comp_desk.actor.z"), -1.5, 4.5, 0.0, step=0.1, sensitivity=0.015, unit="m", decimals=2, default_value=0.0, parent=sec_tr))
        self._nf_actor_x.value_changed.connect(lambda v: self._set_actor_num("x", v))
        self._nf_actor_y.value_changed.connect(lambda v: self._set_actor_blender_y(v))
        self._nf_actor_z.value_changed.connect(lambda v: self._set_actor_num("y", v))
        for nf in (self._nf_actor_x, self._nf_actor_y, self._nf_actor_z):
            apos_row.addWidget(nf, 1)
        sec_tr.body_layout.addLayout(apos_row)

        arot_row = QHBoxLayout()
        arot_row.setSpacing(4)
        self._nf_actor_yaw = self._reg_scrub(ScrubNumberField(tr("comp_desk.actor.yaw"), -180.0, 180.0, 0.0, step=15.0, sensitivity=0.6, unit="°", decimals=0, signed=True, default_value=0.0, parent=sec_tr))
        self._nf_head_yaw = self._reg_scrub(ScrubNumberField(tr("comp_desk.actor.head_yaw"), -60.0, 60.0, 0.0, step=5.0, sensitivity=0.35, unit="°", decimals=0, signed=True, default_value=0.0, parent=sec_tr))
        self._nf_actor_scale = self._reg_scrub(ScrubNumberField(tr("comp_desk.actor.scale"), 0.75, 1.20, 1.0, step=0.05, sensitivity=0.004, unit="×", decimals=2, default_value=1.0, parent=sec_tr))
        self._nf_actor_yaw.value_changed.connect(lambda v: self._set_actor_num("yaw", v))
        self._nf_head_yaw.value_changed.connect(lambda v: self._set_actor_num("head_yaw", v))
        self._nf_actor_scale.value_changed.connect(lambda v: self._set_actor_num("scale", v))
        for nf in (self._nf_actor_yaw, self._nf_head_yaw, self._nf_actor_scale):
            arot_row.addWidget(nf, 1)
        sec_tr.body_layout.addLayout(arot_row)

        snap_row = QHBoxLayout()
        snap_row.setSpacing(4)
        self._snap_btns: List[Tuple[str, float, QToolButton]] = []
        for skey, ang in (("front", 0.0), ("left", -90.0), ("right", 90.0), ("back", 180.0)):
            b = QToolButton(sec_tr)
            b.setObjectName("CompMiniBtn")
            b.setText(tr(f"comp_desk.actor.snap_{skey}"))
            b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            b.setMinimumHeight(theme_manager.scaled(21, 18))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _c=False, a=ang: self._snap_actor_yaw(a))
            snap_row.addWidget(b, 1)
            self._snap_btns.append((skey, ang, b))
        sec_tr.body_layout.addLayout(snap_row)
        lay.addWidget(sec_tr)

        # 2. Posture & Sub-Poses
        sec_pose = self._make_section("actor.pose", "comp_desk.sec.actor_pose", page)
        pose_grid = QGridLayout()
        pose_grid.setContentsMargins(0, 0, 0, 0)
        pose_grid.setHorizontalSpacing(4)
        pose_grid.setVerticalSpacing(3)
        for c in range(3):
            pose_grid.setColumnStretch(c, 1)
        self._pose_btns: Dict[str, QToolButton] = {}
        for idx, pk in enumerate(ACTOR_POSE_KEYS):
            b = QToolButton(sec_pose)
            b.setObjectName("CompTemplateTile")
            b.setText(tr(f"comp_desk.pose.{pk}"))
            b.setCheckable(True)
            b.setMinimumWidth(0)
            b.setMinimumHeight(theme_manager.scaled(24, 20))
            b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _c=False, k=pk: self._set_actor_pose(k))
            pose_grid.addWidget(b, idx // 3, idx % 3)
            self._pose_btns[pk] = b
        sec_pose.body_layout.addLayout(pose_grid)

        sec_pose.body_layout.addWidget(_make_divider(sec_pose))

        sub_hdr = QHBoxLayout()
        sub_hdr.setSpacing(6)
        self._actor_sub_lbl = QLabel(tr("comp_desk.actor.sub_pose"), sec_pose)
        self._actor_sub_lbl.setObjectName("CompFieldLabel")
        sub_hdr.addWidget(self._actor_sub_lbl, 1)
        self._pose_count_lbl = QLabel("", sec_pose)
        self._pose_count_lbl.setObjectName("CompHintLabel")
        self._pose_count_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        sub_hdr.addWidget(self._pose_count_lbl, 0)
        sec_pose.body_layout.addLayout(sub_hdr)

        self._sub_pose_grid = QGridLayout()
        self._sub_pose_grid.setContentsMargins(0, 0, 0, 0)
        self._sub_pose_grid.setHorizontalSpacing(4)
        self._sub_pose_grid.setVerticalSpacing(3)
        self._sub_pose_grid.setColumnStretch(0, 1)
        self._sub_pose_grid.setColumnStretch(1, 1)
        self._sub_pose_btns: Dict[str, QToolButton] = {}
        sec_pose.body_layout.addLayout(self._sub_pose_grid)
        lay.addWidget(sec_pose)

        # 3. Mood, Action Note & Color
        sec_mood = self._make_section("actor.mood_style", "comp_desk.sec.actor_mood", page)
        self._actor_expr_lbl = QLabel(tr("comp_desk.actor.expression"), sec_mood)
        self._actor_expr_lbl.setObjectName("CompFieldLabel")
        sec_mood.body_layout.addWidget(self._actor_expr_lbl)

        expr_grid = QGridLayout()
        expr_grid.setContentsMargins(0, 0, 0, 0)
        expr_grid.setHorizontalSpacing(4)
        expr_grid.setVerticalSpacing(3)
        for c in range(4):
            expr_grid.setColumnStretch(c, 1)
        self._expr_btns: Dict[str, QToolButton] = {}
        for idx, ek in enumerate(ACTOR_EXPRESSION_KEYS):
            eb = QToolButton(sec_mood)
            eb.setObjectName("CompExprPill")
            eb.setText(tr(f"comp_desk.expr_short.{ek}"))
            eb.setToolTip(tr(f"comp_desk.expr.{ek}"))
            eb.setCheckable(True)
            eb.setMinimumWidth(0)
            eb.setMinimumHeight(theme_manager.scaled(22, 19))
            eb.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            eb.setCursor(Qt.CursorShape.PointingHandCursor)
            eb.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            eb.clicked.connect(lambda _c=False, k=ek: self._set_actor_expr(k))
            expr_grid.addWidget(eb, idx // 4, idx % 4)
            self._expr_btns[ek] = eb
        sec_mood.body_layout.addLayout(expr_grid)

        self._actor_action_edit = QLineEdit(sec_mood)
        self._actor_action_edit.setPlaceholderText(tr("comp_desk.pose_placeholder"))
        self._actor_action_edit.textChanged.connect(self._on_actor_action_changed)
        sec_mood.body_layout.addWidget(self._actor_action_edit)

        sw_row = QHBoxLayout()
        sw_row.setSpacing(6)
        self._actor_swatches: Dict[str, QToolButton] = {}
        for hx in SWATCH_COLORS:
            sw = QToolButton(sec_mood)
            sw.setFixedSize(20, 20)
            sw.setCursor(Qt.CursorShape.PointingHandCursor)
            sw.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            sw.clicked.connect(lambda _c=False, c=hx: self._set_actor_color(c))
            sw_row.addWidget(sw)
            self._actor_swatches[hx] = sw
        sw_row.addStretch(1)
        self._remove_actor_btn = QPushButton(tr("comp_desk.actor.remove"), sec_mood)
        self._remove_actor_btn.setObjectName("DangerButton")
        self._remove_actor_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._remove_actor_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._remove_actor_btn.clicked.connect(self._on_remove_actor)
        sw_row.addWidget(self._remove_actor_btn, 0)
        sec_mood.body_layout.addLayout(sw_row)
        lay.addWidget(sec_mood)

        lay.addStretch(1)
        return page

    # ---- Tab 2: Minimal Studio Props (pinned add bar + 2 collapsible sections) ----
    def _build_props_page(self) -> QWidget:
        page = QWidget(self._inspector_stack)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 2, 0, 6)
        lay.setSpacing(5)

        self._prop_add_lbl = QLabel(tr("comp_desk.prop.add_label"), page)
        self._prop_add_lbl.setObjectName("CompFieldLabel")
        lay.addWidget(self._prop_add_lbl)

        add_grid = QGridLayout()
        add_grid.setContentsMargins(0, 0, 0, 0)
        add_grid.setHorizontalSpacing(4)
        add_grid.setVerticalSpacing(3)
        for c in range(4):
            add_grid.setColumnStretch(c, 1)
        self._prop_add_btns: Dict[str, QToolButton] = {}
        for idx, pk in enumerate(PROP_KIND_KEYS):
            b = QToolButton(page)
            b.setObjectName("CompMiniBtn")
            b.setText(f"+ {tr(f'comp_desk.prop.kind.{pk}')}")
            b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            b.setMinimumHeight(theme_manager.scaled(22, 19))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _c=False, k=pk: self._on_add_prop(k))
            add_grid.addWidget(b, idx // 4, idx % 4)
            self._prop_add_btns[pk] = b
        lay.addLayout(add_grid)

        self._prop_strip = QHBoxLayout()
        self._prop_strip.setSpacing(4)
        lay.addLayout(self._prop_strip)

        self._prop_empty_lbl = QLabel(tr("comp_desk.prop.empty"), page)
        self._prop_empty_lbl.setObjectName("CompHintLabel")
        self._prop_empty_lbl.setWordWrap(True)
        lay.addWidget(self._prop_empty_lbl)

        self._prop_detail = QWidget(page)
        pd_lay = QVBoxLayout(self._prop_detail)
        pd_lay.setContentsMargins(0, 0, 0, 0)
        pd_lay.setSpacing(5)

        sec_ptr = self._make_section("prop.transform", "comp_desk.sec.prop_transform", self._prop_detail)
        self._prop_pos_lbl = QLabel(tr("comp_desk.prop.pos_group"), sec_ptr)
        self._prop_pos_lbl.setObjectName("CompFieldLabel")
        sec_ptr.body_layout.addWidget(self._prop_pos_lbl)
        ppos_row = QHBoxLayout()
        ppos_row.setSpacing(4)
        self._nf_prop_x = self._reg_scrub(ScrubNumberField(tr("comp_desk.actor.x"), -6.0, 6.0, 0.0, step=0.1, sensitivity=0.02, unit="m", decimals=2, default_value=0.0, parent=sec_ptr))
        self._nf_prop_y = self._reg_scrub(ScrubNumberField(tr("comp_desk.actor.y"), -6.5, 7.5, -1.4, step=0.1, sensitivity=0.02, unit="m", decimals=2, default_value=-1.4, parent=sec_ptr))
        self._nf_prop_z = self._reg_scrub(ScrubNumberField(tr("comp_desk.actor.z"), -1.0, 4.5, 0.0, step=0.1, sensitivity=0.015, unit="m", decimals=2, default_value=0.0, parent=sec_ptr))
        self._nf_prop_x.value_changed.connect(lambda v: self._set_prop_num("x", v))
        self._nf_prop_y.value_changed.connect(lambda v: self._set_prop_blender_y(v))
        self._nf_prop_z.value_changed.connect(lambda v: self._set_prop_num("y", v))
        for nf in (self._nf_prop_x, self._nf_prop_y, self._nf_prop_z):
            ppos_row.addWidget(nf, 1)
        sec_ptr.body_layout.addLayout(ppos_row)

        pdim_grid = QGridLayout()
        pdim_grid.setContentsMargins(0, 0, 0, 0)
        pdim_grid.setHorizontalSpacing(4)
        pdim_grid.setVerticalSpacing(4)
        self._nf_prop_w = self._reg_scrub(ScrubNumberField(tr("comp_desk.prop.width"), 0.2, 5.5, 1.5, step=0.1, sensitivity=0.015, unit="m", decimals=2, parent=sec_ptr))
        self._nf_prop_h = self._reg_scrub(ScrubNumberField(tr("comp_desk.prop.height"), 0.2, 3.8, 2.2, step=0.1, sensitivity=0.015, unit="m", decimals=2, parent=sec_ptr))
        self._nf_prop_d = self._reg_scrub(ScrubNumberField(tr("comp_desk.prop.depth"), 0.1, 3.5, 0.22, step=0.05, sensitivity=0.01, unit="m", decimals=2, parent=sec_ptr))
        self._nf_prop_yaw = self._reg_scrub(ScrubNumberField(tr("comp_desk.prop.yaw"), -180.0, 180.0, 0.0, step=15.0, sensitivity=0.6, unit="°", decimals=0, signed=True, default_value=0.0, parent=sec_ptr))
        self._nf_prop_w.value_changed.connect(lambda v: self._set_prop_num("w", v))
        self._nf_prop_h.value_changed.connect(lambda v: self._set_prop_num("h", v))
        self._nf_prop_d.value_changed.connect(lambda v: self._set_prop_num("d", v))
        self._nf_prop_yaw.value_changed.connect(lambda v: self._set_prop_num("yaw", v))
        pdim_grid.addWidget(self._nf_prop_w, 0, 0)
        pdim_grid.addWidget(self._nf_prop_h, 0, 1)
        pdim_grid.addWidget(self._nf_prop_d, 1, 0)
        pdim_grid.addWidget(self._nf_prop_yaw, 1, 1)
        sec_ptr.body_layout.addLayout(pdim_grid)
        pd_lay.addWidget(sec_ptr)

        sec_pm = self._make_section("prop.meta", "comp_desk.sec.prop_meta", self._prop_detail)
        self._prop_name_edit = QLineEdit(sec_pm)
        self._prop_name_edit.setPlaceholderText(tr("comp_desk.prop.label_placeholder"))
        self._prop_name_edit.textChanged.connect(self._on_prop_label_changed)
        sec_pm.body_layout.addWidget(self._prop_name_edit)

        psw_row = QHBoxLayout()
        psw_row.setSpacing(6)
        self._prop_swatches: Dict[str, QToolButton] = {}
        for hx in SWATCH_COLORS:
            sw = QToolButton(sec_pm)
            sw.setFixedSize(20, 20)
            sw.setCursor(Qt.CursorShape.PointingHandCursor)
            sw.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            sw.clicked.connect(lambda _c=False, c=hx: self._set_prop_color(c))
            psw_row.addWidget(sw)
            self._prop_swatches[hx] = sw
        psw_row.addStretch(1)
        self._remove_prop_btn = QPushButton(tr("comp_desk.prop.remove"), sec_pm)
        self._remove_prop_btn.setObjectName("DangerButton")
        self._remove_prop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._remove_prop_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._remove_prop_btn.clicked.connect(self._on_remove_prop)
        psw_row.addWidget(self._remove_prop_btn, 0)
        sec_pm.body_layout.addLayout(psw_row)
        pd_lay.addWidget(sec_pm)

        lay.addWidget(self._prop_detail)
        lay.addStretch(1)
        return page

    # ---- Helpers ----
    def _chars_map(self) -> Dict[str, CharacterAsset]:
        if self._project is None:
            return {}
        return {c.id: c for c in self._project.characters}

    def _active_actor(self) -> Optional[Dict[str, Any]]:
        actors = self._spec.get("actors", [])
        if not actors:
            return None
        if self._selected and self._selected[0] == "actor":
            found = next((a for a in actors if a["id"] == self._selected[1]), None)
            if found is not None:
                return found
        return actors[0]

    def _active_prop(self) -> Optional[Dict[str, Any]]:
        props = self._spec.get("props", [])
        if not props:
            return None
        if self._selected and self._selected[0] == "prop":
            found = next((p for p in props if p["id"] == self._selected[1]), None)
            if found is not None:
                return found
        return props[0]

    def _sync_inspector_width(self) -> None:
        vp_w = self._inspector_scroll.viewport().width()
        if vp_w > 0:
            self._inspector_host.setFixedWidth(max(220, vp_w))
            self._inspector_stack.updateGeometry()
            self._inspector_host.updateGeometry()

    def _set_active_tab(self, tab_key: str) -> None:
        if tab_key not in _TAB_ORDER:
            tab_key = "camera"
        self._active_tab_key = tab_key
        active_idx = _TAB_ORDER.index(tab_key)
        for idx, pg in enumerate(self._tab_pages):
            pol = pg.sizePolicy()
            pol.setVerticalPolicy(
                QSizePolicy.Policy.Preferred if idx == active_idx else QSizePolicy.Policy.Ignored
            )
            pg.setSizePolicy(pol)
            pg.updateGeometry()
        self._inspector_stack.setCurrentIndex(active_idx)
        for k, btn in self._tab_btns.items():
            btn.setChecked(k == tab_key)
        self._inspector_scroll.verticalScrollBar().setValue(0)
        self._sync_inspector_width()

    def _refresh_swatches(self, btns: Dict[str, QToolButton], cur_hex: str) -> None:
        cur = str(cur_hex).lower()
        border_on = "#FFFFFF" if theme_manager.theme == "dark" else "#1F2329"
        for hx, btn in btns.items():
            sel = hx.lower() == cur
            btn.setStyleSheet(
                f"QToolButton {{ background-color: {hx}; border: 2px solid {border_on if sel else 'transparent'}; border-radius: 10px; }}"
            )

    def _clear_strip(self, lay: QHBoxLayout) -> None:
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def _rebuild_actor_strip(self) -> None:
        self._clear_strip(self._actor_strip)
        actors = self._spec.get("actors", [])
        cur_id = self._selected[1] if (self._selected and self._selected[0] == "actor") else None
        for idx, a in enumerate(actors):
            b = QToolButton(self._actors_page)
            b.setObjectName("CompActorPill")
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            b.setIcon(_make_color_dot_icon(a["color"], filled=True, size=8))
            b.setIconSize(QSize(8, 8))
            b.setText(f" B{idx + 1}")
            b.setCheckable(True)
            b.setChecked(a["id"] == cur_id)
            b.setMinimumHeight(theme_manager.scaled(24, 20))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _c=False, aid=a["id"]: self._select_actor_pill(aid))
            self._actor_strip.addWidget(b, 0)
        self._actor_strip.addStretch(1)
        if len(actors) < MAX_ACTORS:
            add_b = QToolButton(self._actors_page)
            add_b.setObjectName("CompMiniBtn")
            add_b.setText(tr("comp_desk.actor.add"))
            add_b.setMinimumHeight(theme_manager.scaled(24, 20))
            add_b.setCursor(Qt.CursorShape.PointingHandCursor)
            add_b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            add_b.clicked.connect(self._on_add_actor)
            self._actor_strip.addWidget(add_b, 0)

    def _rebuild_prop_strip(self) -> None:
        self._clear_strip(self._prop_strip)
        props = self._spec.get("props", [])
        cur_id = self._selected[1] if (self._selected and self._selected[0] == "prop") else None
        for idx, p in enumerate(props):
            b = QToolButton(self._props_page)
            b.setObjectName("CompActorPill")
            b.setText(f"P{idx + 1} {prop_kind_label(p['kind'], i18n.language)}")
            b.setCheckable(True)
            b.setChecked(p["id"] == cur_id)
            b.setMinimumHeight(theme_manager.scaled(24, 20))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _c=False, pid=p["id"]: self._select_prop_pill(pid))
            self._prop_strip.addWidget(b, 0)
        self._prop_strip.addStretch(1)
        for btn in self._prop_add_btns.values():
            btn.setEnabled(len(props) < MAX_PROPS)

    # ---- Public API (preserved for MainWindow) ----
    def open_for_block(
        self,
        project: ScriptProject,
        block: ScriptBlock,
        block_index_1based: int,
    ) -> None:
        self._viewfinder.cancel_modal()
        self._project = project
        self._block = block
        self._block_idx_1based = block_index_1based
        if block.composition_spec is None:
            fallback = block.composition_tag if block.type == "composition" else "rule_of_thirds"
            self._spec = create_default_spec(fallback)
            self._persist_spec()
        else:
            self._spec = normalize_spec(block.composition_spec, block.composition_tag)

        self._selected = ("actor", self._spec["actors"][0]["id"]) if self._spec["actors"] else None
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._gesture_snapshot = None
        self._coalesce_key = None
        self._coalesce_timer.stop()
        self._sync_undo_redo_btns()
        self._sync_shot_nav()
        self._refresh_header_title()
        self._sync_controls_from_spec()
        self._set_active_tab("camera")
        self._sync_close_icon(False)
        parent = self.parentWidget()
        if parent is not None:
            self._last_parent_pos = parent.geometry().topLeft()
        if self._is_expanded:
            self._positioned_once = True
            self._apply_expand_chrome()
            self.setGeometry(self._compute_expanded_rect())
        elif not self._positioned_once:
            self._positioned_once = True
            self._center_over_parent()
        else:
            self.move(self._clamp_compact_pos(self.pos()))
        self.show()
        self.raise_()
        self.activateWindow()
        QTimer.singleShot(0, self._sync_inspector_width)
        self.backdrop_focus_changed.emit(True)

    def refresh_characters(self, project: ScriptProject) -> None:
        self._project = project
        if not self.isVisible() or self._block is None:
            return
        self._sync_controls_from_spec()

    def current_block_id(self) -> Optional[str]:
        return self._block.id if self._block is not None else None

    def _clamp_compact_pos(self, pos: QPoint) -> QPoint:
        parent = self.parentWidget()
        if parent is None or not parent.isVisible():
            return pos
        pg = parent.geometry()
        m = self._outer_layout.contentsMargins()
        surf_w = self.width() - m.left() - m.right()
        surf_h = self.height() - m.top() - m.bottom()
        if surf_w >= pg.width():
            x = pg.center().x() - self.width() // 2
        else:
            min_x = pg.left() - m.left()
            max_x = pg.left() + pg.width() - self.width() + m.right()
            x = max(min_x, min(max_x, pos.x()))
        if surf_h >= pg.height():
            y = pg.center().y() - self.height() // 2
        else:
            min_y = pg.top() - m.top()
            max_y = pg.top() + pg.height() - self.height() + m.bottom()
            y = max(min_y, min(max_y, pos.y()))
        return QPoint(x, y)

    def _sync_with_parent(self) -> None:
        parent = self.parentWidget()
        if parent is None or not parent.isVisible():
            return
        self._last_parent_pos = parent.geometry().topLeft()
        if not self.isVisible():
            return
        if self._is_expanded:
            self.setGeometry(self._compute_expanded_rect())
        else:
            self.move(self._clamp_compact_pos(self.pos()))

    def _center_over_parent(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        pg = parent.geometry() if parent.isVisible() else parent.frameGeometry()
        x = pg.center().x() - self.width() // 2
        y = pg.center().y() - self.height() // 2
        if parent.isVisible():
            self.move(self._clamp_compact_pos(QPoint(x, y)))
            return
        scr = parent.screen() or self.screen()
        if scr is not None:
            av = scr.availableGeometry()
            x = max(av.left() + 8, min(av.right() - self.width() - 8, x))
            y = max(av.top() + 8, min(av.bottom() - self.height() - 8, y))
        self.move(x, y)

    def _refresh_header_title(self) -> None:
        if self._block is None:
            self._title_lbl.setText(tr("comp_desk.title"))
            return
        kind = tr(f"block.{self._block.type}")
        self._title_lbl.setText(tr("comp_desk.title_fmt", idx=self._block_idx_1based, kind=kind))

    # ---- Shot Navigation & Inherit Previous Stage ----
    def _shot_blocks(self) -> List[Tuple[int, ScriptBlock]]:
        if self._project is None:
            return []
        return [
            (idx + 1, blk)
            for idx, blk in enumerate(self._project.blocks)
            if blk.type in ("camera", "composition")
        ]

    def _find_prev_spec_shot(self) -> Optional[ScriptBlock]:
        if self._block is None:
            return None
        shots = self._shot_blocks()
        pos = next((i for i, (_ix, b) in enumerate(shots) if b.id == self._block.id), -1)
        for i in range(pos - 1, -1, -1):
            if shots[i][1].composition_spec is not None:
                return shots[i][1]
        return None

    def _sync_shot_nav(self) -> None:
        p = theme_manager.palette
        shots = self._shot_blocks()
        pos = (
            next((i for i, (_ix, b) in enumerate(shots) if b.id == self._block.id), -1)
            if self._block is not None
            else -1
        )
        can_prev = pos > 0
        can_next = 0 <= pos < (len(shots) - 1)
        if pos >= 0:
            self._shot_nav_lbl.setText(f"{pos + 1}/{len(shots)}")
        else:
            self._shot_nav_lbl.setText("—")
        self._prev_shot_btn.setEnabled(can_prev)
        self._next_shot_btn.setEnabled(can_next)
        self._prev_shot_btn.setIcon(get_icon("chevron_left", p.text_primary if can_prev else p.text_muted, 13, self))
        self._next_shot_btn.setIcon(get_icon("chevron_right", p.text_primary if can_next else p.text_muted, 13, self))
        self._prev_shot_btn.setToolTip(tr("comp_desk.prev_shot"))
        self._next_shot_btn.setToolTip(tr("comp_desk.next_shot"))
        can_inherit = self._find_prev_spec_shot() is not None
        self._inherit_btn.setEnabled(can_inherit)
        self._inherit_btn.setIcon(get_icon("inherit_stage", p.text_secondary if can_inherit else p.text_muted, 12, self))

    def _navigate_shot(self, delta: int) -> None:
        if self._project is None or self._block is None:
            return
        shots = self._shot_blocks()
        pos = next((i for i, (_ix, b) in enumerate(shots) if b.id == self._block.id), -1)
        if pos < 0:
            return
        nxt = pos + int(delta)
        if not (0 <= nxt < len(shots)):
            return
        idx_1based, blk = shots[nxt]
        self.open_for_block(self._project, blk, idx_1based)
        self.shot_navigated.emit(blk.id)

    def _on_inherit_prev_shot(self) -> None:
        prev = self._find_prev_spec_shot()
        if prev is None or prev.composition_spec is None:
            return
        prev_spec = normalize_spec(prev.composition_spec, prev.composition_tag)
        self._push_undo_snapshot()
        self._spec["actors"] = copy.deepcopy(prev_spec["actors"])
        self._spec["props"] = copy.deepcopy(prev_spec["props"])
        self._spec["environment"] = prev_spec.get("environment", "")
        self._spec["lighting"] = prev_spec.get("lighting", "front")
        self._selected = self._validate_selected(self._selected)
        self._sync_controls_from_spec()
        self._persist_spec()

    def _on_duration_field_changed(self, val: float) -> None:
        if self._syncing_ui or self._block is None:
            return
        dur = round(max(0.0, min(60.0, float(val))), 1)
        if abs(float(self._block.duration_sec or 0.0) - dur) < 1e-4:
            return
        bid = self._block.id
        if bid not in self._edited_blocks_this_session:
            self._edited_blocks_this_session.add(bid)
            self.before_first_edit_for_block.emit(bid)
        self._block.duration_sec = dur
        self.duration_updated.emit(bid)

    def _set_camera_motion(self, motion: str) -> None:
        if self._spec.get("camera_motion", "static") == motion:
            return
        self._push_undo_snapshot()
        self._spec["camera_motion"] = motion
        for k, b in self._motion_btns.items():
            b.setChecked(k == motion)
        self._refresh_views()
        self._persist_spec()

    def _set_lighting(self, lighting: str) -> None:
        if self._spec.get("lighting", "front") == lighting:
            return
        self._push_undo_snapshot()
        self._spec["lighting"] = lighting
        for k, b in self._light_btns.items():
            b.setChecked(k == lighting)
        self._refresh_views()
        self._persist_spec()

    # ---- Undo / Redo Engine (coalesced drags, wheel & typing) ----
    def _capture_snapshot(self) -> Tuple[Dict[str, Any], Optional[Tuple[str, str]], float]:
        dur = round(float(self._block.duration_sec or 0.0), 1) if self._block is not None else 0.0
        return (copy.deepcopy(self._spec), self._selected, dur)

    def _end_coalesce(self) -> None:
        self._coalesce_key = None

    def _push_undo_snapshot(
        self,
        snap: Optional[Tuple[Dict[str, Any], Optional[Tuple[str, str]], float]] = None,
    ) -> None:
        self._coalesce_timer.stop()
        self._coalesce_key = None
        entry = snap if snap is not None else self._capture_snapshot()
        if self._undo_stack and self._undo_stack[-1][0] == entry[0] and abs(self._undo_stack[-1][2] - entry[2]) < 1e-4:
            return
        self._undo_stack.append(entry)
        if len(self._undo_stack) > 60:
            self._undo_stack = self._undo_stack[-60:]
        self._redo_stack.clear()
        self._sync_undo_redo_btns()

    def _begin_coalesced_edit(self, key: str) -> None:
        if self._coalesce_key != key:
            entry = self._capture_snapshot()
            if not self._undo_stack or self._undo_stack[-1][0] != entry[0] or abs(self._undo_stack[-1][2] - entry[2]) >= 1e-4:
                self._undo_stack.append(entry)
                if len(self._undo_stack) > 60:
                    self._undo_stack = self._undo_stack[-60:]
            self._redo_stack.clear()
            self._coalesce_key = key
            self._sync_undo_redo_btns()
        self._coalesce_timer.start(750)

    def _on_interaction_started(self) -> None:
        self._gesture_snapshot = self._capture_snapshot()

    def _on_interaction_finished(self) -> None:
        if self._gesture_snapshot is not None:
            snap = self._gesture_snapshot
            self._gesture_snapshot = None
            cur_dur = round(float(self._block.duration_sec or 0.0), 1) if self._block is not None else 0.0
            if snap[0] != self._spec or abs(snap[2] - cur_dur) >= 1e-4:
                self._push_undo_snapshot(snap)

    def _on_3d_about_to_wheel(self) -> None:
        self._begin_coalesced_edit("wheel")

    def _validate_selected(
        self,
        sel: Optional[Tuple[str, str]],
    ) -> Optional[Tuple[str, str]]:
        if sel is None:
            return None
        kind, eid = sel
        if kind == "actor" and any(a["id"] == eid for a in self._spec.get("actors", [])):
            return sel
        if kind == "prop" and any(p["id"] == eid for p in self._spec.get("props", [])):
            return sel
        actors = self._spec.get("actors", [])
        return ("actor", actors[0]["id"]) if actors else None

    def _on_shortcut_undo(self) -> None:
        fw = QApplication.focusWidget()
        if isinstance(fw, QLineEdit) and fw.objectName() == "CompScrubEdit":
            fw.undo()
            return
        self._undo()

    def _on_shortcut_redo(self) -> None:
        fw = QApplication.focusWidget()
        if isinstance(fw, QLineEdit) and fw.objectName() == "CompScrubEdit":
            fw.redo()
            return
        self._redo()

    def _undo(self) -> None:
        self._coalesce_timer.stop()
        self._coalesce_key = None
        self._gesture_snapshot = None
        if not self._undo_stack:
            return
        self._redo_stack.append(self._capture_snapshot())
        prev_spec, prev_sel, prev_dur = self._undo_stack.pop()
        self._spec = prev_spec
        self._selected = self._validate_selected(prev_sel)
        dur_changed = False
        if self._block is not None and abs(float(self._block.duration_sec or 0.0) - prev_dur) >= 1e-4:
            self._block.duration_sec = prev_dur
            dur_changed = True
        self._sync_controls_from_spec()
        self._persist_spec()
        if dur_changed and self._block is not None:
            self.duration_updated.emit(self._block.id)
        self._sync_undo_redo_btns()

    def _redo(self) -> None:
        self._coalesce_timer.stop()
        self._coalesce_key = None
        self._gesture_snapshot = None
        if not self._redo_stack:
            return
        self._undo_stack.append(self._capture_snapshot())
        next_spec, next_sel, next_dur = self._redo_stack.pop()
        self._spec = next_spec
        self._selected = self._validate_selected(next_sel)
        dur_changed = False
        if self._block is not None and abs(float(self._block.duration_sec or 0.0) - next_dur) >= 1e-4:
            self._block.duration_sec = next_dur
            dur_changed = True
        self._sync_controls_from_spec()
        self._persist_spec()
        if dur_changed and self._block is not None:
            self.duration_updated.emit(self._block.id)
        self._sync_undo_redo_btns()

    def _sync_undo_redo_btns(self) -> None:
        p = theme_manager.palette
        can_undo = bool(self._undo_stack)
        can_redo = bool(self._redo_stack)
        self._undo_btn.setEnabled(can_undo)
        self._redo_btn.setEnabled(can_redo)
        self._undo_btn.setIcon(get_icon("undo", p.text_primary if can_undo else p.text_muted, 14, self))
        self._redo_btn.setIcon(get_icon("redo", p.text_primary if can_redo else p.text_muted, 14, self))
        self._undo_btn.setToolTip(tr("comp_desk.undo"))
        self._redo_btn.setToolTip(tr("comp_desk.redo"))

    # ---- Expand / Restore Window ----
    def _sync_expand_icon(self) -> None:
        p = theme_manager.palette
        icon_name = "win_restore" if self._is_expanded else "win_maximize"
        tip = tr("comp_desk.restore_win") if self._is_expanded else tr("comp_desk.expand_win")
        self._expand_btn.setIcon(get_icon(icon_name, p.text_secondary, 13, self))
        self._expand_btn.setToolTip(tip)

    def _compute_expanded_rect(self) -> QRect:
        parent = self.parentWidget()
        if parent is not None and parent.isVisible():
            rect = QRect(parent.geometry())
            scr = parent.screen() or self.screen() or QApplication.primaryScreen()
            if scr is not None:
                av = scr.availableGeometry()
                if rect.width() > av.width() or rect.height() > av.height():
                    rect = rect.intersected(av)
            return rect
        scr = self.screen() or QApplication.primaryScreen()
        if scr is not None:
            return scr.availableGeometry().adjusted(12, 12, -12, -12)
        return QRect(self.geometry())

    def _apply_expand_chrome(self) -> None:
        if self._is_expanded:
            self._outer_layout.setContentsMargins(0, 0, 0, 0)
        else:
            self._outer_layout.setContentsMargins(18, 14, 18, 20)
        prop_val = "true" if self._is_expanded else "false"
        for w in (self._surface, self._header, self._status_bar):
            w.setProperty("expanded", prop_val)
            st = w.style()
            if st is not None:
                st.unpolish(w)
                st.polish(w)
        self._size_grip.setVisible(not self._is_expanded)
        self._sync_expand_icon()
        self.update()

    def set_expanded(self, expanded: bool, emit_signal: bool = True) -> None:
        target = bool(expanded)
        parent = self.parentWidget()
        if target == self._is_expanded:
            if target and self.isVisible():
                self.setGeometry(self._compute_expanded_rect())
            return
        if target:
            if self.isVisible() or self._positioned_once:
                self._normal_geometry = QRect(self.geometry())
                self._normal_size = QSize(self.size())
                if parent is not None and parent.isVisible():
                    self._normal_rel_offset = self.pos() - parent.geometry().topLeft()
            self._is_expanded = True
            self._apply_expand_chrome()
            if self.isVisible() or (parent is not None and parent.isVisible()):
                self.setGeometry(self._compute_expanded_rect())
        else:
            self._is_expanded = False
            self._apply_expand_chrome()
            if self._normal_size is not None and self._normal_size.isValid():
                self.resize(self._normal_size)
            elif self._normal_geometry is not None and self._normal_geometry.isValid():
                self.resize(self._normal_geometry.size())
            else:
                self.resize(1000, 668)
            if parent is not None and parent.isVisible():
                if self._normal_rel_offset is not None:
                    self.move(self._clamp_compact_pos(parent.geometry().topLeft() + self._normal_rel_offset))
                else:
                    self._center_over_parent()
            elif self._normal_geometry is not None and self._normal_geometry.isValid():
                self.setGeometry(self._normal_geometry)
            else:
                self._center_over_parent()
        if emit_signal:
            self.expanded_changed.emit(self._is_expanded)
        QTimer.singleShot(0, self._sync_inspector_width)

    def _toggle_expand_window(self) -> None:
        self.set_expanded(not self._is_expanded, emit_signal=True)

    def _persist_spec(self) -> None:
        if self._block is None:
            return
        bid = self._block.id
        if bid not in self._edited_blocks_this_session:
            self._edited_blocks_this_session.add(bid)
            self.before_first_edit_for_block.emit(bid)
        self._block.composition_spec = copy.deepcopy(self._spec)
        if self._block.type == "composition":
            self._block.composition_tag = self._spec["template"]
        self.spec_updated.emit(bid)

    def _sync_numeric_fields_only(self) -> None:
        bp = camera_to_blender_params(self._spec["camera"])
        cbx, cby, cbz = internal_to_blender_xyz(bp["x"], bp["y"], bp["z"])
        self._nf_cam_x.set_value(cbx)
        self._nf_cam_y.set_value(cby)
        self._nf_cam_z.set_value(cbz)
        self._nf_cam_pitch.set_value(bp["pitch_deg"])
        self._nf_cam_yaw.set_value(bp["yaw_deg"])
        self._nf_cam_roll.set_value(bp["roll_deg"])
        self._nf_cam_focal.set_value(bp["focal_mm"])
        self._nf_duration.set_value(float(self._block.duration_sec or 0.0) if self._block is not None else 0.0)
        for mm, b in self._lens_btns.items():
            b.setChecked(int(round(bp["focal_mm"])) == mm)

        metrics = analyze_shot_metrics(self._spec)
        target_ss = metrics["primary_shot_size"]
        if self._selected and self._selected[0] == "actor":
            am = next((m for m in metrics["actors"] if m["id"] == self._selected[1]), None)
            if am is not None:
                target_ss = am["shot_size"]
        for sk, sb in self._shot_size_btns.items():
            sb.setChecked(sk == target_ss)

        act = self._active_actor()
        if act is not None:
            abx, aby, abz = internal_to_blender_xyz(act["x"], act.get("y", 0.0), act["z"])
            self._nf_actor_x.set_value(abx)
            self._nf_actor_y.set_value(aby)
            self._nf_actor_z.set_value(abz)
            self._nf_actor_yaw.set_value(act["yaw"])
            self._nf_head_yaw.set_value(act["head_yaw"])
            self._nf_actor_scale.set_value(act.get("scale", 1.0))

        prop = self._active_prop()
        if prop is not None:
            pbx, pby, pbz = internal_to_blender_xyz(prop["x"], prop.get("y", 0.0), prop["z"])
            self._nf_prop_x.set_value(pbx)
            self._nf_prop_y.set_value(pby)
            self._nf_prop_z.set_value(pbz)
            self._nf_prop_w.set_value(prop["w"])
            self._nf_prop_h.set_value(prop["h"])
            self._nf_prop_d.set_value(prop["d"])
            self._nf_prop_yaw.set_value(prop["yaw"])

    def _sync_controls_from_spec(self) -> None:
        self._syncing_ui = True
        try:
            for ar_name, btn in self._ar_btns.items():
                btn.setChecked(self._spec["aspect_ratio"] == ar_name)
            self._guides_chk.setChecked(bool(self._spec.get("show_guides", True)))
            for tmpl, btn in self._tmpl_btns.items():
                btn.setChecked(self._spec["template"] == tmpl)
            for gk, btn in self._guide_btns.items():
                btn.setChecked(self._spec["guide_mode"] == gk)
            cur_motion = self._spec.get("camera_motion", "static")
            for mk, btn in self._motion_btns.items():
                btn.setChecked(cur_motion == mk)
            cur_light = self._spec.get("lighting", "front")
            for lk, btn in self._light_btns.items():
                btn.setChecked(cur_light == lk)
            self._env_edit.setText(self._spec.get("environment", ""))

            # Actor tab
            self._rebuild_actor_strip()
            act = self._active_actor()
            chars = list(self._project.characters) if self._project is not None else []
            if act is not None:
                _refresh_char_button(self._actor_char_btn, act.get("character_id"), chars, self._resolve_image_path, self)
                for pk, b in self._pose_btns.items():
                    b.setChecked(act["pose"] == pk)
                cur_sub = act.get("sub_pose") or DEFAULT_SUB_POSE_BY_POSE[act["pose"]]
                self._rebuild_sub_pose_grid(act["pose"], cur_sub)
                cur_expr = str(act.get("expression") or "calm")
                for ek, eb in self._expr_btns.items():
                    eb.setChecked(ek == cur_expr)
                self._actor_action_edit.setText(act.get("action", ""))
                self._refresh_swatches(self._actor_swatches, act["color"])
                self._remove_actor_btn.setEnabled(len(self._spec["actors"]) > 1)

            # Prop tab
            self._rebuild_prop_strip()
            prop = self._active_prop()
            has_prop = prop is not None
            self._prop_empty_lbl.setVisible(not has_prop)
            self._prop_detail.setVisible(has_prop)
            if prop is not None:
                self._prop_name_edit.setText(prop.get("label", ""))
                self._refresh_swatches(self._prop_swatches, prop["color"])

            self._sync_numeric_fields_only()
            self._refresh_views()
        finally:
            self._syncing_ui = False

        self._sync_section_badges()

    def _sync_section_badges(self) -> None:
        if not self._sections:
            return
        lang = i18n.language
        metrics = analyze_shot_metrics(self._spec)
        target_ss = metrics["primary_shot_size"]
        if self._selected and self._selected[0] == "actor":
            am = next((m for m in metrics["actors"] if m["id"] == self._selected[1]), None)
            if am is not None:
                target_ss = am["shot_size"]

        self._sections["cam.templates"].set_badge(template_label(self._spec["template"], lang))
        self._sections["cam.framing"].set_badge(f"{shot_size_label(target_ss, lang)} · {metrics['focal_mm']}mm")
        dur_v = float(self._block.duration_sec or 0.0) if self._block is not None else 0.0
        dur_s = f"{dur_v:.1f}s" if dur_v > 0.0 else "—"
        g_lbl = tr(f"comp_desk.guide.{self._spec.get('guide_mode', 'thirds')}")
        self._sections["cam.shot_meta"].set_badge(f"{dur_s} · {g_lbl}")
        m_lbl = camera_motion_label(self._spec.get("camera_motion", "static"), lang)
        l_lbl = lighting_label(self._spec.get("lighting", "front"), lang)
        self._sections["cam.motion_light"].set_badge(f"{m_lbl} · {l_lbl}")
        self._sections["cam.environment"].set_badge(self._spec.get("environment", "") or "—")

        act = self._active_actor()
        if act is not None:
            abx, aby, abz = internal_to_blender_xyz(act["x"], act.get("y", 0.0), act["z"])
            self._sections["actor.transform"].set_badge(f"{abx:.1f}, {aby:.1f}, {abz:.1f}")
            pose = str(act.get("pose") or "standing")
            sub_p = str(act.get("sub_pose") or DEFAULT_SUB_POSE_BY_POSE.get(pose, "neutral"))
            p_txt = _pose_label(pose, lang)
            if sub_p != DEFAULT_SUB_POSE_BY_POSE.get(pose):
                p_txt += f"·{sub_pose_label(sub_p, lang)}"
            self._sections["actor.pose"].set_badge(p_txt)
            self._sections["actor.mood_style"].set_badge(expression_label(str(act.get("expression") or "calm"), lang))

        prop = self._active_prop()
        if prop is not None:
            self._sections["prop.transform"].set_badge(f"{prop['w']:.1f}×{prop['d']:.1f}×{prop['h']:.1f}m")
            p_lbl = prop.get("label") or prop_kind_label(prop["kind"], lang)
            self._sections["prop.meta"].set_badge(p_lbl)

    def _sync_summary_chrome(self) -> None:
        s = theme_manager.scaled
        # Ensure consistent vertical tag alignment and strictly constant card height across all scales
        self._sum_cast_tag.setMinimumWidth(0)
        self._sum_stage_tag.setMinimumWidth(0)
        tag_w = max(
            s(46, 38),
            self._sum_cast_tag.sizeHint().width(),
            self._sum_stage_tag.sizeHint().width(),
        )
        self._sum_cast_tag.setFixedWidth(tag_w)
        self._sum_stage_tag.setFixedWidth(tag_w)
        row0_h = max(16, self._sum_title.fontMetrics().height() + 2, self._sum_meta.fontMetrics().height() + 2)
        row1_h = max(18, self._sum_cast_lbl.fontMetrics().height() + 3, self._sum_cast_tag.fontMetrics().height() + 4)
        row2_h = max(18, self._sum_stage_lbl.fontMetrics().height() + 3, self._sum_stage_tag.fontMetrics().height() + 4)
        pad_y = s(6, 4)
        spacing = 3
        self._sum_lay.setContentsMargins(s(10, 8), pad_y, s(10, 8), pad_y)
        self._sum_lay.setSpacing(spacing)
        self._sum_box.setFixedHeight(pad_y * 2 + row0_h + row1_h + row2_h + spacing * 2 + 2)
        self._status_bar.setFixedHeight(max(s(24, 20), self._hint_lbl.fontMetrics().height() + 8))
        for lbl in (self._sum_meta, self._sum_cast_lbl, self._sum_stage_lbl, self._hint_lbl):
            lbl._apply_elide()

    def _refresh_views(self) -> None:
        cmap = self._chars_map()
        self._viewfinder.set_state(self._spec, cmap, self._resolve_image_path, self._selected)
        self._blocking_map.set_state(self._spec, cmap, self._selected)
        if self._project is not None:
            parts = build_composition_summary_parts(self._spec, self._project, lang=i18n.language)
            self._sum_meta.set_full_text(parts["meta"])
            self._sum_cast_lbl.set_full_text(parts["actors_line"])
            stage_txt = parts["stage_line"] or tr("comp_desk.sum_stage_empty")
            self._sum_stage_lbl.set_full_text(stage_txt)
            self._sum_box.setToolTip(parts["full"])
            self._sum_cast_lbl.setToolTip(parts["actors_line"])
            self._sum_stage_lbl.setToolTip(parts["stage_line"] or stage_txt)
        else:
            self._sum_meta.set_full_text("")
            self._sum_cast_lbl.set_full_text("")
            self._sum_stage_lbl.set_full_text("")
            self._sum_box.setToolTip("")
            self._sum_cast_lbl.setToolTip("")
            self._sum_stage_lbl.setToolTip("")
        self._sync_section_badges()

    # ---- Slots / Event Handlers ----
    def _on_3d_camera_dragged(self) -> None:
        self._sync_numeric_fields_only()
        self._refresh_views()
        self._persist_spec()

    def _on_3d_entity_moved(self) -> None:
        self._sync_numeric_fields_only()
        self._refresh_views()
        self._persist_spec()

    def _on_blocking_map_changed(self) -> None:
        self._sync_numeric_fields_only()
        self._refresh_views()
        self._persist_spec()

    def _on_entity_selected(self, kind: str, entity_id: str) -> None:
        self._selected = (kind, entity_id)
        if kind == "actor" and self._active_tab_key != "actors":
            self._set_active_tab("actors")
        elif kind == "prop" and self._active_tab_key != "props":
            self._set_active_tab("props")
        self._sync_controls_from_spec()

    def _on_selection_cleared(self) -> None:
        if self._selected is None:
            return
        self._selected = None
        self._sync_controls_from_spec()

    def _set_aspect_ratio(self, ar: str) -> None:
        if self._spec["aspect_ratio"] == ar:
            return
        self._push_undo_snapshot()
        self._spec["aspect_ratio"] = ar
        for name, b in self._ar_btns.items():
            b.setChecked(name == ar)
        self._refresh_views()
        self._persist_spec()

    def _set_focal(self, focal_mm: int) -> None:
        if int(self._spec["camera"]["focal_mm"]) == int(focal_mm):
            return
        self._push_undo_snapshot()
        self._spec["camera"]["focal_mm"] = int(focal_mm)
        self._sync_numeric_fields_only()
        self._refresh_views()
        self._persist_spec()

    def _on_cam_focal_field(self, val: float) -> None:
        if self._syncing_ui:
            return
        self._spec["camera"]["focal_mm"] = max(18, min(135, int(round(val))))
        for mm, b in self._lens_btns.items():
            b.setChecked(self._spec["camera"]["focal_mm"] == mm)
        self._refresh_views()
        self._persist_spec()

    def _on_cam_translate_blender(
        self,
        bx: Optional[float] = None,
        by: Optional[float] = None,
        bz: Optional[float] = None,
    ) -> None:
        if self._syncing_ui:
            return
        apply_camera_translation(
            self._spec["camera"],
            x=bx,
            y=bz,
            z=(-by if by is not None else None),
        )
        self._refresh_views()
        self._persist_spec()

    def _on_set_shot_size(self, shot_size: str) -> None:
        actor_id = self._selected[1] if (self._selected and self._selected[0] == "actor") else None
        snap = self._capture_snapshot()
        if apply_shot_size_to_camera(self._spec, shot_size, actor_id=actor_id):
            if self._spec != snap[0]:
                self._push_undo_snapshot(snap)
            self._sync_numeric_fields_only()
            self._refresh_views()
            self._persist_spec()

    def _on_cam_rotate(
        self,
        pitch_deg: Optional[float] = None,
        yaw_deg: Optional[float] = None,
        roll_deg: Optional[float] = None,
    ) -> None:
        if self._syncing_ui:
            return
        apply_camera_rotation(self._spec["camera"], pitch_deg=pitch_deg, yaw_deg=yaw_deg, roll_deg=roll_deg)
        self._refresh_views()
        self._persist_spec()

    def _on_aim_active_entity(self) -> None:
        if self._selected and self._selected[0] == "prop":
            prop = next((p for p in self._spec.get("props", []) if p["id"] == self._selected[1]), None)
            if prop is not None:
                snap = self._capture_snapshot()
                aim_camera_at(
                    self._spec["camera"],
                    float(prop["x"]),
                    float(prop.get("y", 0.0)) + float(prop.get("h", 1.0)) * 0.5,
                    float(prop["z"]),
                )
                if self._spec != snap[0]:
                    self._push_undo_snapshot(snap)
                self._sync_numeric_fields_only()
                self._refresh_views()
                self._persist_spec()
                return
        act = self._active_actor()
        if act is None:
            return
        snap = self._capture_snapshot()
        sc = float(act.get("scale", 1.0))
        fy = float(act.get("y", 0.0)) + ACTOR_FOCUS_Y.get(act.get("pose", "standing"), 1.38) * sc
        aim_camera_at(self._spec["camera"], float(act["x"]), fy, float(act["z"]))
        if self._spec != snap[0]:
            self._push_undo_snapshot(snap)
        self._sync_numeric_fields_only()
        self._refresh_views()
        self._persist_spec()

    def _on_guides_toggled(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        val = bool(checked)
        if bool(self._spec.get("show_guides", True)) == val:
            return
        self._push_undo_snapshot()
        self._spec["show_guides"] = val
        self._refresh_views()
        self._persist_spec()

    def _set_guide_mode(self, mode: str) -> None:
        if self._spec["guide_mode"] == mode:
            return
        self._push_undo_snapshot()
        self._spec["guide_mode"] = mode
        for k, b in self._guide_btns.items():
            b.setChecked(k == mode)
        self._refresh_views()
        self._persist_spec()

    def _set_template(self, tmpl: str) -> None:
        new_spec = switch_spec_template(self._spec, tmpl)
        if new_spec == self._spec:
            return
        self._push_undo_snapshot()
        self._spec = new_spec
        self._selected = ("actor", self._spec["actors"][0]["id"]) if self._spec["actors"] else None
        self._sync_controls_from_spec()
        self._persist_spec()

    def _on_reset_view(self) -> None:
        self._set_template(self._spec["template"])

    def _on_env_changed(self, text: str) -> None:
        if self._syncing_ui:
            return
        val = text.strip()
        if self._spec.get("environment", "") == val:
            return
        self._begin_coalesced_edit("env")
        self._spec["environment"] = val
        self._refresh_views()
        self._persist_spec()

    # Actors
    def _select_actor_pill(self, actor_id: str) -> None:
        self._selected = ("actor", actor_id)
        self._sync_controls_from_spec()

    def _on_add_actor(self) -> None:
        actors = self._spec["actors"]
        if len(actors) >= MAX_ACTORS:
            return
        self._push_undo_snapshot()
        used_ids = {a.get("character_id") for a in actors}
        pick_cid = None
        if self._project is not None:
            pick_cid = next((c.id for c in self._project.characters if c.id not in used_ids), None)
        px, pz, pyaw = find_non_overlapping_actor_pos(actors, self._spec["camera"])
        n = len(actors)
        existing_ids = {a["id"] for a in actors}
        k = n + 1
        new_id = f"a{k}"
        while new_id in existing_ids:
            k += 1
            new_id = f"a{k}"
        actors.append(
            make_actor(
                new_id,
                character_id=pick_cid,
                x=px,
                z=pz,
                yaw=pyaw,
                color=ACTOR_DEFAULT_COLORS[n % len(ACTOR_DEFAULT_COLORS)],
            )
        )
        self._selected = ("actor", new_id)
        self._sync_controls_from_spec()
        self._persist_spec()

    def _on_remove_actor(self) -> None:
        actors = self._spec["actors"]
        if len(actors) <= 1:
            return
        act = self._active_actor()
        if act is None:
            return
        self._push_undo_snapshot()
        self._spec["actors"] = [a for a in actors if a["id"] != act["id"]]
        self._selected = ("actor", self._spec["actors"][0]["id"])
        self._sync_controls_from_spec()
        self._persist_spec()

    def _on_pick_actor_char(self) -> None:
        act = self._active_actor()
        if act is None or self._project is None:
            return
        _popup_char_picker(
            self._actor_char_btn,
            act.get("character_id"),
            list(self._project.characters),
            self._resolve_image_path,
            self._set_actor_char,
            self,
        )

    def _set_actor_char(self, cid: Optional[str]) -> None:
        act = self._active_actor()
        if act is None or act.get("character_id") == cid:
            return
        self._push_undo_snapshot()
        act["character_id"] = cid
        self._sync_controls_from_spec()
        self._persist_spec()

    def _rebuild_sub_pose_grid(self, pose: str, cur_sub: str) -> None:
        while self._sub_pose_grid.count():
            item = self._sub_pose_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self._sub_pose_btns.clear()
        options = SUB_POSES_BY_POSE.get(pose, SUB_POSES_BY_POSE["standing"])
        self._pose_count_lbl.setText(
            tr("comp_desk.actor.sub_pose_count", pose=tr(f"comp_desk.pose.{pose}"), count=len(options))
        )
        min_h = theme_manager.scaled(23, 19)
        for idx, sp_key in enumerate(options):
            b = QToolButton(self._actors_page)
            b.setObjectName("CompActorPill")
            b.setText(tr(f"comp_desk.sub_pose.{sp_key}"))
            b.setCheckable(True)
            b.setChecked(sp_key == cur_sub)
            b.setMinimumWidth(0)
            b.setMinimumHeight(min_h)
            b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _c=False, sk=sp_key: self._set_actor_sub_pose(sk))
            self._sub_pose_grid.addWidget(b, idx // 2, idx % 2)
            self._sub_pose_btns[sp_key] = b

    def _set_actor_pose(self, pose: str) -> None:
        act = self._active_actor()
        if act is None or act.get("pose") == pose:
            return
        self._push_undo_snapshot()
        act["pose"] = pose
        if act.get("sub_pose") not in SUB_POSES_BY_POSE.get(pose, ()):
            act["sub_pose"] = DEFAULT_SUB_POSE_BY_POSE[pose]
        for k, b in self._pose_btns.items():
            b.setChecked(k == pose)
        self._rebuild_sub_pose_grid(pose, act["sub_pose"])
        self._refresh_views()
        self._persist_spec()

    def _set_actor_sub_pose(self, sub_pose: str) -> None:
        act = self._active_actor()
        if act is None:
            return
        base = SUB_POSE_TO_BASE.get(sub_pose, act.get("pose", "standing"))
        if act.get("pose") == base and act.get("sub_pose") == sub_pose:
            return
        self._push_undo_snapshot()
        act["pose"] = base
        act["sub_pose"] = sub_pose
        for k, b in self._pose_btns.items():
            b.setChecked(k == base)
        self._rebuild_sub_pose_grid(base, sub_pose)
        self._refresh_views()
        self._persist_spec()

    def _set_actor_expr(self, expr: str) -> None:
        act = self._active_actor()
        if act is None or str(act.get("expression") or "calm") == expr:
            return
        self._push_undo_snapshot()
        act["expression"] = expr
        for ek, eb in self._expr_btns.items():
            eb.setChecked(ek == expr)
        self._refresh_views()
        self._persist_spec()

    def _set_actor_blender_y(self, by: float) -> None:
        if self._syncing_ui:
            return
        act = self._active_actor()
        if act is None:
            return
        _ix, _iy, iz = blender_to_internal_xyz(0.0, by, 0.0)
        act["z"] = round(max(-6.5, min(5.5, iz)), 2)
        self._refresh_views()
        self._persist_spec()

    def _set_actor_num(self, key: str, val: float) -> None:
        if self._syncing_ui:
            return
        act = self._active_actor()
        if act is None:
            return
        act[key] = round(float(val), 2 if key in ("x", "y", "z", "scale") else 1)
        self._refresh_views()
        self._persist_spec()

    def _snap_actor_yaw(self, ang: float) -> None:
        act = self._active_actor()
        if act is None or abs(float(act.get("yaw", 0.0)) - float(ang)) < 1e-4:
            return
        self._push_undo_snapshot()
        act["yaw"] = float(ang)
        self._nf_actor_yaw.set_value(ang)
        self._refresh_views()
        self._persist_spec()

    def _on_actor_action_changed(self, text: str) -> None:
        if self._syncing_ui:
            return
        act = self._active_actor()
        if act is None:
            return
        val = text.strip()
        if act.get("action", "") == val:
            return
        self._begin_coalesced_edit("actor_action")
        act["action"] = val
        self._refresh_views()
        self._persist_spec()

    def _set_actor_color(self, hx: str) -> None:
        act = self._active_actor()
        if act is None or str(act.get("color", "")).lower() == str(hx).lower():
            return
        self._push_undo_snapshot()
        act["color"] = hx
        self._refresh_swatches(self._actor_swatches, hx)
        self._rebuild_actor_strip()
        self._refresh_views()
        self._persist_spec()

    # Props
    def _select_prop_pill(self, prop_id: str) -> None:
        self._selected = ("prop", prop_id)
        self._sync_controls_from_spec()

    def _on_add_prop(self, kind: str) -> None:
        props = self._spec["props"]
        if len(props) >= MAX_PROPS:
            return
        self._push_undo_snapshot()
        existing = {p["id"] for p in props}
        k = len(props) + 1
        new_id = f"p{k}"
        while new_id in existing:
            k += 1
            new_id = f"p{k}"
        px, pz = find_non_overlapping_prop_pos(kind, self._spec["actors"], props)
        props.append(make_prop(new_id, kind=kind, label="", x=px, z=pz))
        self._selected = ("prop", new_id)
        self._sync_controls_from_spec()
        self._persist_spec()

    def _on_remove_prop(self) -> None:
        prop = self._active_prop()
        if prop is None:
            return
        self._push_undo_snapshot()
        self._spec["props"] = [p for p in self._spec["props"] if p["id"] != prop["id"]]
        if self._spec["props"]:
            self._selected = ("prop", self._spec["props"][0]["id"])
        elif self._spec["actors"]:
            self._selected = ("actor", self._spec["actors"][0]["id"])
        else:
            self._selected = None
        self._sync_controls_from_spec()
        self._persist_spec()

    def _on_prop_label_changed(self, text: str) -> None:
        if self._syncing_ui:
            return
        prop = self._active_prop()
        if prop is None:
            return
        val = text.strip()
        if prop.get("label", "") == val:
            return
        self._begin_coalesced_edit("prop_label")
        prop["label"] = val
        self._refresh_views()
        self._persist_spec()

    def _set_prop_blender_y(self, by: float) -> None:
        if self._syncing_ui:
            return
        prop = self._active_prop()
        if prop is None:
            return
        _ix, _iy, iz = blender_to_internal_xyz(0.0, by, 0.0)
        prop["z"] = round(max(-7.5, min(6.5, iz)), 2)
        self._refresh_views()
        self._persist_spec()

    def _set_prop_num(self, key: str, val: float) -> None:
        if self._syncing_ui:
            return
        prop = self._active_prop()
        if prop is None:
            return
        prop[key] = round(float(val), 2 if key != "yaw" else 1)
        self._refresh_views()
        self._persist_spec()

    def _set_prop_color(self, hx: str) -> None:
        prop = self._active_prop()
        if prop is None or str(prop.get("color", "")).lower() == str(hx).lower():
            return
        self._push_undo_snapshot()
        prop["color"] = hx
        self._refresh_swatches(self._prop_swatches, hx)
        self._refresh_views()
        self._persist_spec()

    # Export / Clear
    def _on_export_png(self) -> None:
        default_name = f"composition_3d_{self._spec['template']}.png"
        path_str, _ = QFileDialog.getSaveFileName(
            self,
            tr("comp_desk.export_title"),
            default_name,
            "PNG Image (*.png)",
        )
        if not path_str:
            return
        if not path_str.lower().endswith(".png"):
            path_str += ".png"
        img = render_composition_qimage(
            self._spec,
            self._chars_map(),
            self._resolve_image_path,
            width=1280,
            show_labels=True,
            lang=i18n.language,
        )
        if img.save(path_str, "PNG"):
            StyledMessageDialog.info(self, tr("comp_desk.export_title"), tr("comp_desk.export_done", path=path_str))
        else:
            StyledMessageDialog.warning(self, tr("common.warning"), tr("comp_desk.export_failed"))

    def _on_clear_comp(self) -> None:
        if self._block is None:
            return
        if not StyledMessageDialog.confirm(
            self,
            tr("comp_desk.clear_title"),
            tr("comp_desk.clear_body"),
            confirm_text=tr("comp_desk.clear"),
            danger=True,
        ):
            return
        bid = self._block.id
        self.before_first_edit_for_block.emit(bid)
        self._block.composition_spec = None
        self.spec_cleared.emit(bid)
        self.close()

    # Painting / Window events
    def paintEvent(self, event) -> None:  # type: ignore[override]
        if self._is_expanded:
            return
        base = QRectF(self._surface.geometry())
        if not base.isValid():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        rad = float(theme_manager.scaled(12, 8))
        is_dark = theme_manager.theme == "dark"
        layers = (
            (15.0, 8.0, 24 if is_dark else 9),
            (11.0, 5.5, 30 if is_dark else 12),
            (7.0, 3.5, 38 if is_dark else 15),
            (4.0, 2.0, 46 if is_dark else 18),
            (1.5, 0.5, 54 if is_dark else 22),
        )
        for spread, dy, alpha in layers:
            rect = base.adjusted(-spread, -spread + dy, spread, spread + dy)
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(rect, rad + spread * 0.65, rad + spread * 0.65)
        painter.end()

    def showEvent(self, event) -> None:  # type: ignore[override]
        self._sync_close_icon(False)
        QTimer.singleShot(0, self._sync_inspector_width)
        super().showEvent(event)

    def hideEvent(self, event) -> None:  # type: ignore[override]
        self._viewfinder.cancel_modal()
        self._set_modal_app_filter(False)
        self._sync_close_icon(False)
        self.backdrop_focus_changed.emit(False)
        super().hideEvent(event)

    def _set_modal_app_filter(self, active: bool) -> None:
        app = QApplication.instance()
        if app is None:
            return
        if active and not self._modal_app_filter_installed:
            app.installEventFilter(self)
            self._modal_app_filter_installed = True
        elif not active and self._modal_app_filter_installed:
            try:
                app.removeEventFilter(self)
            except RuntimeError:
                pass
            self._modal_app_filter_installed = False

    def _on_modal_cancelled(self) -> None:
        self._gesture_snapshot = None
        self._set_modal_app_filter(False)
        self._sync_controls_from_spec()

    def _on_modal_state_changed(self, mode: str, constraint: str, readout: str) -> None:
        self._set_modal_app_filter(bool(mode))
        if not mode:
            self._mode_badge.setText(tr("comp_desk.mode.view"))
            self._mode_badge.setProperty("mode", "view")
            self._mode_badge.setProperty("axis", "")
            hint = tr("comp_desk.hint_3d_nav")
        else:
            lbl = tr(f"comp_desk.mode.{mode}")
            if constraint:
                lbl = f"{lbl} · {constraint.upper()}"
            self._mode_badge.setText(lbl)
            self._mode_badge.setProperty("mode", mode)
            self._mode_badge.setProperty("axis", constraint if constraint in ("x", "y", "z") else "")
            axis_txt = f" · {constraint.upper()}" if constraint else ""
            val_part = readout.split("  ", 1)[1] if "  " in readout else ""
            hint = tr(f"comp_desk.hint_modal_{mode}", axis=axis_txt, val=val_part)
        self._hint_lbl.set_full_text(hint)
        self._hint_lbl.setToolTip(hint)
        st = self._mode_badge.style()
        if st is not None:
            st.unpolish(self._mode_badge)
            st.polish(self._mode_badge)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        if self._viewfinder.is_modal_active():
            k = event.key()
            mods = event.modifiers()
            if k == Qt.Key.Key_Escape:
                self._viewfinder.cancel_modal()
                event.accept()
                return
            if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
                self._viewfinder.confirm_modal()
                event.accept()
                return
            if k in (Qt.Key.Key_X, Qt.Key.Key_Y, Qt.Key.Key_Z):
                axis = {Qt.Key.Key_X: "x", Qt.Key.Key_Y: "y", Qt.Key.Key_Z: "z"}[k]
                self._viewfinder.set_modal_constraint_key(axis, shift=bool(mods & Qt.KeyboardModifier.ShiftModifier))
                event.accept()
                return
            if k == Qt.Key.Key_G and not (mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)):
                self._viewfinder.start_modal("grab")
                event.accept()
                return
            if k == Qt.Key.Key_R and not (mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)):
                self._viewfinder.start_modal("rotate")
                event.accept()
                return
            if k == Qt.Key.Key_S and not (mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)):
                self._viewfinder.start_modal("scale")
                event.accept()
                return
            if k in (Qt.Key.Key_Shift, Qt.Key.Key_Control):
                self._viewfinder.refresh_modal_modifiers(mods)
                event.accept()
                return
            if self._viewfinder.handle_modal_numeric_key(k, event.text()):
                event.accept()
                return
            event.accept()
            return

        fw = QApplication.focusWidget()
        if event.modifiers() == Qt.KeyboardModifier.NoModifier and event.key() == Qt.Key.Key_Escape:
            if isinstance(fw, QLineEdit):
                if fw.objectName() == "CompScrubEdit":
                    super().keyPressEvent(event)
                    return
                fw.clearFocus()
            if self._selected is not None:
                self._on_selection_cleared()
                event.accept()
                return
        if isinstance(fw, QLineEdit):
            super().keyPressEvent(event)
            return
        if event.modifiers() == Qt.KeyboardModifier.NoModifier:
            k = event.key()
            if k == Qt.Key.Key_1:
                self._set_active_tab("camera")
                event.accept()
                return
            if k == Qt.Key.Key_2:
                self._set_active_tab("actors")
                event.accept()
                return
            if k == Qt.Key.Key_3:
                self._set_active_tab("props")
                event.accept()
                return
            if k == Qt.Key.Key_F:
                self._on_aim_active_entity()
                event.accept()
                return
            if k == Qt.Key.Key_G:
                if self._selected is not None:
                    self._viewfinder.start_modal("grab")
                    event.accept()
                    return
            if k == Qt.Key.Key_R:
                if self._selected is not None:
                    self._viewfinder.start_modal("rotate")
                    event.accept()
                    return
            if k == Qt.Key.Key_S:
                if self._selected is not None:
                    self._viewfinder.start_modal("scale")
                    event.accept()
                    return
            if k in (Qt.Key.Key_BracketLeft, Qt.Key.Key_Left):
                self._navigate_shot(-1)
                event.accept()
                return
            if k in (Qt.Key.Key_BracketRight, Qt.Key.Key_Right):
                self._navigate_shot(1)
                event.accept()
                return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        if self._viewfinder.is_modal_active() and event.key() in (Qt.Key.Key_Shift, Qt.Key.Key_Control):
            self._viewfinder.refresh_modal_modifiers(event.modifiers())
            event.accept()
            return
        super().keyReleaseEvent(event)

    def eventFilter(self, watched, event) -> bool:  # type: ignore[override]
        etype = event.type()
        if self._viewfinder.is_modal_active() and self._modal_app_filter_installed:
            if etype == QEvent.Type.MouseMove and isinstance(event, QMouseEvent):
                self._viewfinder.update_modal_mouse_global(event.globalPosition().toPoint(), event.modifiers())
                return True
            if etype == QEvent.Type.MouseButtonPress and isinstance(event, QMouseEvent):
                if event.button() == Qt.MouseButton.LeftButton:
                    self._viewfinder.confirm_modal()
                    return True
                if event.button() == Qt.MouseButton.RightButton:
                    self._viewfinder.cancel_modal()
                    return True
                return True
            if etype == QEvent.Type.WindowDeactivate and watched is self:
                self._viewfinder.cancel_modal()
                return False
        parent = self.parentWidget()
        if parent is not None and watched is parent:
            if etype == QEvent.Type.Move:
                new_pos = parent.geometry().topLeft()
                if self.isVisible() and not self._syncing_parent_drag:
                    if self._is_expanded:
                        self.setGeometry(self._compute_expanded_rect())
                    elif self._last_parent_pos is not None:
                        delta = new_pos - self._last_parent_pos
                        self.move(self._clamp_compact_pos(self.pos() + delta))
                    else:
                        self.move(self._clamp_compact_pos(self.pos()))
                self._last_parent_pos = new_pos
            elif etype == QEvent.Type.Resize:
                self._last_parent_pos = parent.geometry().topLeft()
                if self.isVisible() and not self._syncing_parent_drag:
                    self._sync_with_parent()
            elif etype == QEvent.Type.WindowStateChange:
                self._last_parent_pos = parent.geometry().topLeft()
                if self.isVisible() and not self._syncing_parent_drag:
                    self._sync_with_parent()
                    QTimer.singleShot(0, self._sync_with_parent)
        elif watched is self._inspector_scroll.viewport() and etype == QEvent.Type.Resize:
            self._sync_inspector_width()
        elif watched is self and etype == QEvent.Type.WindowDeactivate:
            self._sync_close_icon(False)
        elif watched is self and etype == QEvent.Type.WindowActivate:
            if self.isVisible():
                self.backdrop_focus_changed.emit(True)
        elif watched is self._close_btn:
            if etype == QEvent.Type.Enter:
                self._sync_close_icon(True)
            elif etype in (QEvent.Type.Leave, QEvent.Type.HoverLeave):
                self._sync_close_icon(False)
        elif watched in (self._header, self._title_lbl):
            if etype == QEvent.Type.MouseButtonDblClick and isinstance(event, QMouseEvent):
                if event.button() == Qt.MouseButton.LeftButton:
                    self._header_press_global = None
                    self._drag_offset = None
                    self._parent_drag_offset = None
                    self._toggle_expand_window()
                    return True
            elif etype == QEvent.Type.MouseButtonPress and isinstance(event, QMouseEvent):
                if event.button() == Qt.MouseButton.LeftButton:
                    gpos = event.globalPosition().toPoint()
                    if self._is_expanded and parent is not None:
                        self._header_press_global = gpos
                        local_x = float(self.mapFromGlobal(gpos).x())
                        self._header_press_frac_x = max(0.12, min(0.88, local_x / max(1.0, float(self.width()))))
                        self._parent_drag_offset = (
                            None if parent.isMaximized() else (gpos - parent.frameGeometry().topLeft())
                        )
                        return True
                    self._drag_offset = gpos - self.frameGeometry().topLeft()
                    return True
            elif etype == QEvent.Type.MouseMove and isinstance(event, QMouseEvent):
                if event.buttons() & Qt.MouseButton.LeftButton:
                    gpos = event.globalPosition().toPoint()
                    if self._is_expanded and parent is not None:
                        if parent.isMaximized():
                            if (
                                self._header_press_global is not None
                                and (gpos - self._header_press_global).manhattanLength() >= 6
                            ):
                                self._syncing_parent_drag = True
                                try:
                                    ng = parent.normalGeometry()
                                    parent.showNormal()
                                    pw = ng.width() if (ng.isValid() and ng.width() > 200) else parent.width()
                                    nx = int(gpos.x() - pw * self._header_press_frac_x)
                                    ny = gpos.y() - 22
                                    scr = self.screen() or parent.screen() or QApplication.primaryScreen()
                                    if scr is not None:
                                        av = scr.availableGeometry()
                                        ny = max(av.top(), min(av.bottom() - 60, ny))
                                    parent.move(nx, ny)
                                    self._last_parent_pos = parent.geometry().topLeft()
                                    self._parent_drag_offset = gpos - parent.frameGeometry().topLeft()
                                    self.setGeometry(self._compute_expanded_rect())
                                    self._header_press_global = None
                                finally:
                                    self._syncing_parent_drag = False
                                QTimer.singleShot(0, self._sync_with_parent)
                            return True
                        if self._parent_drag_offset is not None:
                            self._syncing_parent_drag = True
                            try:
                                parent.move(gpos - self._parent_drag_offset)
                                self._last_parent_pos = parent.geometry().topLeft()
                                self.setGeometry(self._compute_expanded_rect())
                            finally:
                                self._syncing_parent_drag = False
                            return True
                        return True
                    if not self._is_expanded and self._drag_offset is not None:
                        self.move(self._clamp_compact_pos(gpos - self._drag_offset))
                        return True
            elif etype == QEvent.Type.MouseButtonRelease:
                self._drag_offset = None
                self._parent_drag_offset = None
                self._header_press_global = None
                return True
        return super().eventFilter(watched, event)

    def retranslate_ui(self, *_: object) -> None:
        self._refresh_header_title()
        self._autosave_badge.setText(tr("comp_desk.autosaved"))
        self._reset_btn.setText(tr("comp_desk.reset_view"))
        self._export_btn.setText(tr("comp_desk.export_png"))
        self._clear_btn.setText(tr("comp_desk.clear"))
        self._guides_chk.setText(tr("comp_desk.guides"))
        self._mode_badge.setToolTip(tr("comp_desk.mode_tip"))
        self._on_modal_state_changed(
            self._viewfinder.modal_mode(),
            self._viewfinder.modal_constraint(),
            self._viewfinder._modal_readout,
        )
        self._shot_size_lbl.setText(tr("comp_desk.shot_size_group"))
        for sk, sb in self._shot_size_btns.items():
            sb.setText(tr(f"comp_desk.shot_size.{sk}"))
        self._sum_title.setText(tr("comp_desk.summary_title"))
        self._sum_cast_tag.setText(tr("comp_desk.sum_tag_cast"))
        self._sum_stage_tag.setText(tr("comp_desk.sum_tag_stage"))
        self._sync_summary_chrome()
        self._bm_title.setText(tr("comp_desk.blocking_title"))
        self._bm_tip.setText(tr("comp_desk.blocking_hint"))
        for skey, title_key in self._section_title_keys.items():
            self._sections[skey].set_title(tr(title_key))
        self._cam_pos_lbl.setText(tr("comp_desk.cam.pos_group"))
        self._cam_rot_lbl.setText(tr("comp_desk.cam.rot_group"))
        self._nf_cam_x.set_label(tr("comp_desk.cam.x"))
        self._nf_cam_y.set_label(tr("comp_desk.cam.y"))
        self._nf_cam_z.set_label(tr("comp_desk.cam.z"))
        self._nf_cam_pitch.set_label(tr("comp_desk.cam.pitch"))
        self._nf_cam_yaw.set_label(tr("comp_desk.cam.yaw"))
        self._nf_cam_roll.set_label(tr("comp_desk.cam.roll"))
        self._nf_cam_focal.set_label(tr("comp_desk.cam.focal"))
        self._nf_duration.set_label(tr("comp_desk.duration"))
        self._inherit_btn.setText(tr("comp_desk.inherit_prev"))
        self._inherit_btn.setToolTip(tr("comp_desk.inherit_prev_tip"))
        self._aim_btn.setText(tr("comp_desk.aim_actor"))
        self._gm_lbl.setText(tr("comp_desk.cam.guide_mode"))
        self._motion_lbl.setText(tr("comp_desk.cam.motion"))
        self._light_lbl.setText(tr("comp_desk.cam.lighting"))
        for mk, mb in self._motion_btns.items():
            mb.setText(tr(f"comp_desk.motion.{mk}"))
        for lk, lb in self._light_btns.items():
            lb.setText(tr(f"comp_desk.light.{lk}"))
        self._sync_shot_nav()
        self._env_edit.setPlaceholderText(tr("comp_desk.env_placeholder"))
        self._actor_pos_lbl.setText(tr("comp_desk.actor.pos_group"))
        self._nf_actor_x.set_label(tr("comp_desk.actor.x"))
        self._nf_actor_y.set_label(tr("comp_desk.actor.y"))
        self._nf_actor_z.set_label(tr("comp_desk.actor.z"))
        self._nf_actor_yaw.set_label(tr("comp_desk.actor.yaw"))
        self._nf_head_yaw.set_label(tr("comp_desk.actor.head_yaw"))
        self._nf_actor_scale.set_label(tr("comp_desk.actor.scale"))
        self._actor_sub_lbl.setText(tr("comp_desk.actor.sub_pose"))
        self._actor_expr_lbl.setText(tr("comp_desk.actor.expression"))
        for ek, eb in self._expr_btns.items():
            eb.setText(tr(f"comp_desk.expr_short.{ek}"))
            eb.setToolTip(tr(f"comp_desk.expr.{ek}"))
        self._sync_undo_redo_btns()
        self._sync_expand_icon()
        self._actor_action_edit.setPlaceholderText(tr("comp_desk.pose_placeholder"))
        self._remove_actor_btn.setText(tr("comp_desk.actor.remove"))
        self._prop_add_lbl.setText(tr("comp_desk.prop.add_label"))
        self._prop_empty_lbl.setText(tr("comp_desk.prop.empty"))
        self._prop_name_edit.setPlaceholderText(tr("comp_desk.prop.label_placeholder"))
        self._prop_pos_lbl.setText(tr("comp_desk.prop.pos_group"))
        self._nf_prop_x.set_label(tr("comp_desk.actor.x"))
        self._nf_prop_y.set_label(tr("comp_desk.actor.y"))
        self._nf_prop_z.set_label(tr("comp_desk.actor.z"))
        self._nf_prop_w.set_label(tr("comp_desk.prop.width"))
        self._nf_prop_h.set_label(tr("comp_desk.prop.height"))
        self._nf_prop_d.set_label(tr("comp_desk.prop.depth"))
        self._nf_prop_yaw.set_label(tr("comp_desk.prop.yaw"))
        self._remove_prop_btn.setText(tr("comp_desk.prop.remove"))
        for k, b in self._tab_btns.items():
            b.setText(tr(f"comp_desk.tab.{k}"))
        for tmpl, b in self._tmpl_btns.items():
            b.setText(tr(f"comp_desk.tmpl.{tmpl}"))
        for gk, b in self._guide_btns.items():
            b.setText(tr(f"comp_desk.guide.{gk}"))
        for pk, b in self._pose_btns.items():
            b.setText(tr(f"comp_desk.pose.{pk}"))
        for skey, _ang, b in self._snap_btns:
            b.setText(tr(f"comp_desk.actor.snap_{skey}"))
        for pk, b in self._prop_add_btns.items():
            b.setText(f"+ {tr(f'comp_desk.prop.kind.{pk}')}")
        self._sync_controls_from_spec()

    def apply_theme(self, *_: object) -> None:
        p = theme_manager.palette
        s = theme_manager.scaled
        rail_w = min(s(348, 316), 392)
        self._inspector_pane.setFixedWidth(rail_w)
        self._blocking_map.apply_scale()
        self._gm_lbl.setFixedWidth(s(46, 38))
        for nf in self._scrub_fields:
            nf.apply_scale()

        min_tab_h = s(24, 21)
        min_tile_h = s(26, 22)
        min_seg_h = s(22, 18)
        min_expr_h = s(22, 19)
        hdr_btn_sz = s(26, 22)
        for btn in self.findChildren(QToolButton, "CompTabBtn"):
            btn.setMinimumHeight(min_tab_h)
        for btn in self.findChildren(QToolButton, "CompTemplateTile"):
            btn.setMinimumHeight(min_tile_h)
        for btn in self.findChildren(QToolButton, "CompTrackBtn"):
            btn.setMinimumHeight(min_seg_h)
        for btn in self.findChildren(QToolButton, "CompExprPill"):
            btn.setMinimumHeight(min_expr_h)
        for btn in (self._undo_btn, self._redo_btn, self._expand_btn, self._prev_shot_btn, self._next_shot_btn):
            btn.setFixedSize(hdr_btn_sz, hdr_btn_sz)
        self._aim_btn.setMinimumHeight(s(24, 21))
        self._inherit_btn.setMinimumHeight(s(24, 21))

        bar_font = max(9.0, min(10.8, 10.2 * theme_manager.scale))
        bar_pad_x = 3 if theme_manager.scale >= 1.25 else max(3, min(5, s(5, 3)))
        bar_pad_y = max(1, min(2, s(2, 1)))
        self._tb_row.setSpacing(3 if theme_manager.scale >= 1.25 else 5)
        from PySide6.QtGui import QFont as _QFont, QFontMetrics as _QFontMetrics
        _bf = _QFont()
        _bf.setFamilies(["Microsoft YaHei UI", "Yu Gothic UI", "Segoe UI"])
        _bf.setPixelSize(int(round(bar_font)))
        _bf.setWeight(_QFont.Weight.DemiBold)
        _bfm = _QFontMetrics(_bf)
        for btn in list(self._ar_btns.values()) + list(self._lens_btns.values()):
            btn.setStyleSheet(
                f"QToolButton {{ padding: {bar_pad_y}px {bar_pad_x}px; font-size: {bar_font:.1f}px; }}"
            )
            btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            btn.setMinimumWidth(
                _bfm.horizontalAdvance(btn.text())
                + bar_pad_x * 2
                + (6 if ":" in btn.text() and "." in btn.text() else 4)
            )
            btn.updateGeometry()
        self._mode_badge.setMinimumHeight(s(22, 19))
        self._mode_badge.setMinimumWidth(s(66, 54))
        self._bm_tip.setStyleSheet(f"font-size: {min(10.5, 10.0 * theme_manager.scale):.1f}px;")

        self._icon_lbl.setPixmap(get_icon("composition", p.comp_tag_text, 16, self).pixmap(QSize(16, 16)))
        self._sync_undo_redo_btns()
        self._sync_shot_nav()
        self._sync_expand_icon()
        self._sync_close_icon(self.isVisible() and self._close_btn.underMouse())
        self._sync_controls_from_spec()
        self._sync_summary_chrome()
        for sec in self._sections.values():
            sec.apply_theme()
        self._sync_inspector_width()
        QTimer.singleShot(0, self._sync_inspector_width)
        QTimer.singleShot(0, self._sync_summary_chrome)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self._viewfinder.cancel_modal()
        self._set_modal_app_filter(False)
        PersistentMenu.close_all()
        self._sync_close_icon(False)
        self._edited_blocks_this_session.clear()
        self.backdrop_focus_changed.emit(False)
        super().closeEvent(event)

    def dispose(self) -> None:
        self._viewfinder.cancel_modal()
        self._set_modal_app_filter(False)
        parent = self.parentWidget()
        if parent is not None:
            try:
                parent.removeEventFilter(self)
            except RuntimeError:
                pass
        for sig, slot in (
            (i18n.language_changed, self.retranslate_ui),
            (theme_manager.theme_changed, self.apply_theme),
            (theme_manager.scale_changed, self.apply_theme),
        ):
            try:
                sig.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        self.close()
