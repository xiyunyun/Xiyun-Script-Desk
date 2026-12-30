"""Standalone compact 3D Clay-Studio Composition Desk window (Blender-style controls)."""

from __future__ import annotations

import copy
import math
from pathlib import Path
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QKeyEvent, QKeySequence, QMouseEvent, QPainter, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.composition import (
    ACTOR_DEFAULT_COLORS,
    ACTOR_FOCUS_Y,
    ASPECT_RATIOS,
    DEFAULT_SUB_POSE_BY_POSE,
    MAX_ACTORS,
    MAX_PROPS,
    SUB_POSES_BY_POSE,
    SUB_POSE_TO_BASE,
    SWATCH_COLORS,
    _pose_label,
    aim_camera_at,
    analyze_shot_metrics,
    apply_camera_angle_preset,
    apply_camera_rotation,
    apply_camera_translation,
    apply_reverse_shot,
    apply_shot_size_to_camera,
    blender_to_internal_xyz,
    build_composition_summary_parts,
    camera_motion_label,
    camera_to_blender_params,
    compute_camera_basis,
    create_default_spec,
    evaluate_motion_camera,
    expression_label,
    face_actor_toward_camera,
    face_actor_toward_other,
    find_non_overlapping_actor_pos,
    find_non_overlapping_prop_pos,
    internal_to_blender_xyz,
    lighting_label,
    make_actor,
    make_prop,
    mirror_spec_horizontal,
    normalize_spec,
    prop_kind_label,
    serialize_composition_for_ai,
    shot_size_label,
    sub_pose_label,
    switch_spec_template,
    template_label,
)
from core.composition_presets import (
    CompositionPresetStore,
    CustomCompositionPreset,
    apply_preset_preserving_cast,
)
from core.i18n import asset_category_label, i18n, tr
from core.models import ASSET_CATEGORY_SCENE, CharacterAsset, ScriptBlock, ScriptProject
from ui.icons import get_icon
from ui.theme import get_character_color, theme_manager
from ui.widgets.composition_blocking_map import BlockingMapWidget
from ui.widgets.composition_desk_widgets import (
    _BlenderSectionCard,
    _ElidedSingleLineLabel,
    _make_color_dot_icon,
    _make_divider,
    _make_seg_track,
    _make_track_btn,
    _popup_char_picker,
    _refresh_char_button,
)
from ui.widgets.composition_inspector import (
    build_actors_page,
    build_camera_page,
    build_props_page,
)
from ui.widgets.composition_renderer import render_composition_qimage
from ui.widgets.composition_viewfinder import _Interactive3DViewfinder
from ui.widgets.custom_dialogs import StyledInputDialog, StyledMessageDialog
from ui.widgets.persistent_popup import PersistentMenu
from ui.widgets.scrub_number_field import ScrubNumberField

_TAB_ORDER: Tuple[str, ...] = ("camera", "actors", "props")

_DEFAULT_SECTIONS_STATE: Dict[str, bool] = {
    "cam.templates": True,
    "cam.custom_presets": False,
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


class CompositionDeskWindow(QWidget):
    """Compact frameless 3D Composition Desk with Viewfinder, Blocking Map & Blender-style Inspector."""

    before_first_edit_for_block = Signal(str)
    spec_updated = Signal(str)
    spec_cleared = Signal(str)
    backdrop_focus_changed = Signal(bool)
    expanded_changed = Signal(bool)
    sections_state_changed = Signal(dict)
    blocking_zoom_changed = Signal(float)
    shot_navigated = Signal(str)
    duration_updated = Signal(str)

    def __init__(
        self,
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
        parent: Optional[QWidget] = None,
        presets_path_provider: Optional[Callable[[], Path]] = None,
        resolve_source_image_path: Optional[Callable[[CharacterAsset], Optional[Path]]] = None,
    ) -> None:
        super().__init__(parent, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self._resolve_image_path = resolve_image_path
        self._resolve_source_image_path = resolve_source_image_path or resolve_image_path
        self._preset_store = CompositionPresetStore(presets_path_provider)
        self._custom_preset_btns: Dict[str, QToolButton] = {}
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
        self._bm_zoom_save_timer = QTimer(self)
        self._bm_zoom_save_timer.setSingleShot(True)
        self._bm_zoom_save_timer.timeout.connect(self._emit_blocking_zoom_changed)
        self._copy_png_flash_timer = QTimer(self)
        self._copy_png_flash_timer.setSingleShot(True)
        self._copy_png_flash_timer.timeout.connect(self._restore_copy_png_btn)
        self._motion_playing = False
        self._motion_start_ts = 0.0
        self._motion_timer = QTimer(self)
        self._motion_timer.setInterval(30)
        self._motion_timer.timeout.connect(self._on_motion_tick)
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
        self._sc_copy_png = QShortcut(QKeySequence("Ctrl+Shift+C"), self)
        self._sc_copy_png.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._sc_copy_png.activated.connect(self._on_copy_png)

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

        self._copy_png_btn = QPushButton(tr("comp_desk.copy_png"), self._header)
        self._copy_png_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._copy_png_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._copy_png_btn.setToolTip(tr("comp_desk.copy_png_tip"))
        self._copy_png_btn.clicked.connect(self._on_copy_png)
        h_lay.addWidget(self._copy_png_btn, 0)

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

        self._play_motion_btn = QToolButton(body)
        self._play_motion_btn.setObjectName("CompMiniBtn")
        self._play_motion_btn.setText(tr("comp_desk.play_motion"))
        self._play_motion_btn.setToolTip(tr("comp_desk.play_motion_tip"))
        self._play_motion_btn.setCheckable(True)
        self._play_motion_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._play_motion_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._play_motion_btn.clicked.connect(self._toggle_motion_preview)
        tb_row.addWidget(self._play_motion_btn, 0)

        tb_row.addStretch(1)
        self._clean_chk = QCheckBox(tr("comp_desk.clean_export"), body)
        self._clean_chk.setToolTip(tr("comp_desk.clean_export_tip"))
        self._clean_chk.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._clean_chk.toggled.connect(self._on_clean_mode_toggled)
        tb_row.addWidget(self._clean_chk, 0)

        self._guides_chk = QCheckBox(tr("comp_desk.guides"), body)
        self._guides_chk.setChecked(True)
        self._guides_chk.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._guides_chk.toggled.connect(self._on_guides_toggled)
        tb_row.addWidget(self._guides_chk, 0)
        left.addLayout(tb_row)

        vf_frame = QFrame(body)
        vf_frame.setObjectName("CompViewfinderFrame")
        vf_lay = QVBoxLayout(vf_frame)
        vf_lay.setContentsMargins(4, 4, 4, 4)
        self._viewfinder = _Interactive3DViewfinder(vf_frame)
        self._viewfinder.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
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
        self._sum_warn_lbl = _ElidedSingleLineLabel("", self._sum_box)
        self._sum_warn_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._sum_warn_lbl.hide()
        self._sum_meta = _ElidedSingleLineLabel("", self._sum_box)
        self._sum_meta.setObjectName("CompSummaryMeta")
        self._sum_meta.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        sum_hdr.addWidget(self._sum_title, 0)
        sum_hdr.addWidget(self._sum_warn_lbl, 1)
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
        self._blocking_map.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self._blocking_map.setToolTip(tr("comp_desk.blocking_zoom_tip"))
        self._blocking_map.stage_changed.connect(self._on_blocking_map_changed)
        self._blocking_map.entity_selected.connect(self._on_entity_selected)
        self._blocking_map.selection_cleared.connect(self._on_selection_cleared)
        self._blocking_map.interaction_started.connect(self._on_interaction_started)
        self._blocking_map.interaction_finished.connect(self._on_interaction_finished)
        self._blocking_map.zoom_changed.connect(self._on_blocking_map_zoom_changed)
        bm_lay.addWidget(self._blocking_map)
        pane_lay.addWidget(bm_frame, 0)

        bm_zoom_row = QHBoxLayout()
        bm_zoom_row.setContentsMargins(2, 0, 2, 0)
        bm_zoom_row.setSpacing(6)
        self._bm_zoom_lbl = QLabel(tr("comp_desk.blocking_zoom"), self._inspector_pane)
        self._bm_zoom_lbl.setObjectName("CompHintLabel")
        bm_zoom_row.addWidget(self._bm_zoom_lbl, 0)

        self._bm_zoom_slider = QSlider(Qt.Orientation.Horizontal, self._inspector_pane)
        self._bm_zoom_slider.setObjectName("CompBlockingZoomSlider")
        self._bm_zoom_slider.setRange(
            int(round(BlockingMapWidget.MIN_ZOOM * 100)),
            int(round(BlockingMapWidget.MAX_ZOOM * 100)),
        )
        self._bm_zoom_slider.setSingleStep(5)
        self._bm_zoom_slider.setPageStep(25)
        self._bm_zoom_slider.setValue(int(round(BlockingMapWidget.DEFAULT_ZOOM * 100)))
        self._bm_zoom_slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self._bm_zoom_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._bm_zoom_slider.setToolTip(tr("comp_desk.blocking_zoom_tip"))
        self._bm_zoom_slider.valueChanged.connect(self._on_blocking_zoom_slider_changed)
        bm_zoom_row.addWidget(self._bm_zoom_slider, 1)

        self._bm_zoom_reset_btn = QPushButton("100%", self._inspector_pane)
        self._bm_zoom_reset_btn.setObjectName("CompBlockingZoomBtn")
        self._bm_zoom_reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._bm_zoom_reset_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._bm_zoom_reset_btn.setToolTip(tr("comp_desk.blocking_zoom_reset_tip"))
        self._bm_zoom_reset_btn.clicked.connect(self._on_blocking_zoom_reset)
        bm_zoom_row.addWidget(self._bm_zoom_reset_btn, 0)
        pane_lay.addLayout(bm_zoom_row)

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
        self._inspector_scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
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
        self._rebuild_custom_presets_list()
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

    def set_blocking_zoom(self, zoom: float, emit_signal: bool = False) -> None:
        clamped = round(max(BlockingMapWidget.MIN_ZOOM, min(BlockingMapWidget.MAX_ZOOM, float(zoom))), 2)
        pct = int(round(clamped * 100))
        self._blocking_map.set_zoom(clamped, emit_signal=False)
        self._bm_zoom_slider.blockSignals(True)
        self._bm_zoom_slider.setValue(pct)
        self._bm_zoom_slider.blockSignals(False)
        self._bm_zoom_reset_btn.setText(f"{pct}%")
        if emit_signal:
            self._schedule_blocking_zoom_save()

    def _on_blocking_zoom_slider_changed(self, value: int) -> None:
        zoom = round(value / 100.0, 2)
        self._blocking_map.set_zoom(zoom, emit_signal=False)
        self._bm_zoom_reset_btn.setText(f"{value}%")
        self._schedule_blocking_zoom_save()

    def _on_blocking_map_zoom_changed(self, zoom: float) -> None:
        pct = int(round(zoom * 100))
        self._bm_zoom_slider.blockSignals(True)
        self._bm_zoom_slider.setValue(pct)
        self._bm_zoom_slider.blockSignals(False)
        self._bm_zoom_reset_btn.setText(f"{pct}%")
        self._schedule_blocking_zoom_save()

    def _on_blocking_zoom_reset(self) -> None:
        prev_zoom = self._blocking_map.zoom()
        self._blocking_map.reset_view(reset_zoom=True, emit_signal=False)
        pct = int(round(BlockingMapWidget.DEFAULT_ZOOM * 100))
        self._bm_zoom_slider.blockSignals(True)
        self._bm_zoom_slider.setValue(pct)
        self._bm_zoom_slider.blockSignals(False)
        self._bm_zoom_reset_btn.setText(f"{pct}%")
        if abs(prev_zoom - BlockingMapWidget.DEFAULT_ZOOM) >= 1e-4:
            self._schedule_blocking_zoom_save()

    def _schedule_blocking_zoom_save(self) -> None:
        self._bm_zoom_save_timer.start(220)

    def _emit_blocking_zoom_changed(self) -> None:
        self.blocking_zoom_changed.emit(self._blocking_map.zoom())

    def _build_camera_page(self) -> QWidget:
        return build_camera_page(self)

    def _build_actors_page(self) -> QWidget:
        return build_actors_page(self)

    def _build_props_page(self) -> QWidget:
        return build_props_page(self)

    # ---- Custom Stage & Camera Presets ----
    def _clear_custom_presets_layout(self) -> None:
        if not hasattr(self, "_custom_presets_layout"):
            return
        while self._custom_presets_layout.count():
            item = self._custom_presets_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
            elif item.layout() is not None:
                sub = item.layout()
                while sub.count():
                    si = sub.takeAt(0)
                    sw = si.widget()
                    if sw is not None:
                        sw.setParent(None)
                        sw.deleteLater()
                sub.deleteLater()

    def _preset_tooltip(self, preset: CustomCompositionPreset) -> str:
        norm = normalize_spec(preset.spec)
        metrics = analyze_shot_metrics(norm)
        ss = shot_size_label(metrics["primary_shot_size"], i18n.language)
        return (
            f"{preset.name}\n"
            f"{metrics['focal_mm']}mm · {ss} · "
            f"{len(norm.get('actors', []))}A / {len(norm.get('props', []))}P"
        )

    def _rebuild_custom_presets_list(self) -> None:
        if not hasattr(self, "_custom_presets_layout"):
            return
        self._clear_custom_presets_layout()
        presets = self._preset_store.list_presets()
        self._custom_preset_btns = {}
        if not presets:
            empty = QLabel(tr("comp_desk.custom_presets_empty"), self._custom_presets_host)
            empty.setObjectName("CompHintLabel")
            empty.setWordWrap(True)
            self._custom_presets_layout.addWidget(empty)
            self._sync_section_badges()
            return

        p = theme_manager.palette
        s = theme_manager.scaled
        row_h = s(24, 20)
        for preset in presets:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(3)

            btn = QToolButton(self._custom_presets_host)
            btn.setObjectName("CompTemplateTile")
            btn.setText(preset.name)
            btn.setToolTip(self._preset_tooltip(preset))
            btn.setMinimumWidth(0)
            btn.setMinimumHeight(row_h)
            btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.clicked.connect(lambda _c=False, pid=preset.id: self._apply_custom_preset(pid))
            row.addWidget(btn, 1)
            self._custom_preset_btns[preset.id] = btn

            more_btn = QToolButton(self._custom_presets_host)
            more_btn.setObjectName("CompMiniBtn")
            more_btn.setIcon(get_icon("more", p.text_secondary, 13, self))
            more_btn.setIconSize(QSize(13, 13))
            more_btn.setFixedSize(s(24, 21), row_h)
            more_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            more_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            more_btn.clicked.connect(
                lambda _c=False, pid=preset.id, ab=more_btn: self._popup_custom_preset_menu(ab, pid)
            )
            row.addWidget(more_btn, 0)
            self._custom_presets_layout.addLayout(row)

        self._sync_section_badges()

    def _on_save_custom_preset(self) -> None:
        default_name = template_label(self._spec.get("template", "rule_of_thirds"), i18n.language)
        name, ok = StyledInputDialog.get_text(
            self,
            tr("comp_desk.custom_preset_save_title"),
            tr("comp_desk.custom_preset_save_prompt"),
            text=default_name,
        )
        clean = name.strip()
        if not ok or not clean:
            return
        self._preset_store.save_preset(clean, self._spec)
        self._rebuild_custom_presets_list()
        if "cam.custom_presets" in self._sections and not self._sections["cam.custom_presets"].is_expanded():
            self._sections["cam.custom_presets"].set_expanded(True, emit_signal=True)

    def _apply_custom_preset(self, preset_id: str) -> None:
        preset = self._preset_store.get_preset(preset_id)
        if preset is None:
            self._rebuild_custom_presets_list()
            return
        self._push_undo_snapshot()
        self._spec = apply_preset_preserving_cast(preset.spec, self._spec)
        self._selected = self._validate_selected(self._selected)
        self._sync_controls_from_spec()
        self._persist_spec()
        self._refresh_views()

    def _popup_custom_preset_menu(self, anchor_btn: QToolButton, preset_id: str) -> None:
        preset = self._preset_store.get_preset(preset_id)
        if preset is None:
            self._rebuild_custom_presets_list()
            return

        def _overwrite() -> None:
            self._preset_store.overwrite_preset(preset_id, self._spec)
            self._rebuild_custom_presets_list()

        def _rename() -> None:
            cur = self._preset_store.get_preset(preset_id)
            if cur is None:
                return
            new_name, ok = StyledInputDialog.get_text(
                self,
                tr("comp_desk.custom_preset_rename_title"),
                tr("comp_desk.custom_preset_save_prompt"),
                text=cur.name,
            )
            if ok and new_name.strip():
                self._preset_store.rename_preset(preset_id, new_name.strip())
                self._rebuild_custom_presets_list()

        def _delete() -> None:
            self._preset_store.delete_preset(preset_id)
            self._rebuild_custom_presets_list()

        def _populate(menu: PersistentMenu) -> None:
            p = theme_manager.palette
            menu.add_item(
                tr("comp_desk.custom_preset_overwrite"),
                callback=_overwrite,
                icon=get_icon("refresh", p.text_secondary, 13, self),
            )
            menu.add_item(
                tr("comp_desk.custom_preset_rename"),
                callback=_rename,
                icon=get_icon("edit", p.text_secondary, 13, self),
            )
            menu.add_separator()
            menu.add_item(
                tr("comp_desk.custom_preset_delete"),
                callback=_delete,
                icon=get_icon("trash", p.danger, 13, self),
            )

        PersistentMenu.toggle_for(anchor_btn, _populate, prefer_above=False, min_width=168)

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

    def _clear_strip(self, lay: Any) -> None:
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _rebuild_actor_strip(self) -> None:
        self._clear_strip(self._actor_strip_grid)
        actors = self._spec.get("actors", [])
        cur_id = self._selected[1] if (self._selected and self._selected[0] == "actor") else None
        cmap = self._chars_map()
        min_h = theme_manager.scaled(25, 21)
        for idx, a in enumerate(actors):
            b = QToolButton(self._actors_page)
            b.setObjectName("CompEntityItemBtn")
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            b.setIcon(_make_color_dot_icon(a["color"], filled=True, size=8))
            b.setIconSize(QSize(8, 8))
            ch = cmap.get(a.get("character_id") or "")
            short_name = (ch.name or ch.alias) if ch is not None else ""
            if short_name:
                disp = short_name if len(short_name) <= 4 else (short_name[:3] + "…")
                b.setText(f" B{idx + 1} {disp}")
                b.setToolTip(f"B{idx + 1} · {short_name}")
            else:
                b.setText(f" B{idx + 1}")
                b.setToolTip(f"B{idx + 1}")
            b.setCheckable(True)
            b.setChecked(a["id"] == cur_id)
            b.setMinimumWidth(0)
            b.setMinimumHeight(min_h)
            b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _c=False, aid=a["id"]: self._select_actor_pill(aid))
            self._actor_strip_grid.addWidget(b, idx // 3, idx % 3)
        self._actor_count_lbl.setText(f"{len(actors)} / {MAX_ACTORS}")
        self._add_actor_btn.setEnabled(len(actors) < MAX_ACTORS)

    def _rebuild_prop_strip(self) -> None:
        self._clear_strip(self._prop_strip_grid)
        props = self._spec.get("props", [])
        cur_id = self._selected[1] if (self._selected and self._selected[0] == "prop") else None
        lang = i18n.language
        min_h = theme_manager.scaled(25, 21)
        for idx, p in enumerate(props):
            b = QToolButton(self._props_page)
            b.setObjectName("CompEntityItemBtn")
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            b.setIcon(_make_color_dot_icon(p.get("color", "#64748B"), filled=True, size=7))
            b.setIconSize(QSize(7, 7))
            kind_lbl = prop_kind_label(p["kind"], lang)
            custom_lbl = str(p.get("label") or "").strip()
            base_lbl = custom_lbl or kind_lbl
            short_lbl = base_lbl if len(base_lbl) <= 4 else (base_lbl[:3] + "…")
            b.setText(f" P{idx + 1} {short_lbl}")
            tip = f"P{idx + 1} · {kind_lbl}" + (f" ({custom_lbl})" if custom_lbl else "")
            tip += f" · {p['w']:.1f}×{p['d']:.1f}×{p['h']:.1f}m"
            b.setToolTip(tip)
            b.setCheckable(True)
            b.setChecked(p["id"] == cur_id)
            b.setMinimumWidth(0)
            b.setMinimumHeight(min_h)
            b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _c=False, pid=p["id"]: self._select_prop_pill(pid))
            self._prop_strip_grid.addWidget(b, idx // 3, idx % 3)
        self._prop_count_lbl.setText(f"{len(props)} / {MAX_PROPS}")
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
        self._stop_motion_preview()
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
        self._blocking_map.reset_pan()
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
        self.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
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
        self._sync_play_motion_btn()
        self._sync_section_badges()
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
        self._stop_motion_preview()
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
            self._sync_play_motion_btn()

            # Backdrop image picker & opacity slider
            chars = list(self._project.characters) if self._project is not None else []
            b_cid = str(self._spec.get("backdrop_char_id") or "").strip()
            b_char = next((c for c in chars if c.id == b_cid), None) if b_cid else None
            if b_char is not None:
                _refresh_char_button(self._backdrop_btn, b_char.id, chars, self._resolve_image_path, self)
                b_pct = int(round(float(self._spec.get("backdrop_opacity", 0.45)) * 100))
                self._backdrop_op_slider.blockSignals(True)
                self._backdrop_op_slider.setValue(max(10, min(100, b_pct)))
                self._backdrop_op_slider.blockSignals(False)
                self._backdrop_op_val_lbl.setText(f"{max(10, min(100, b_pct))}%")
                self._backdrop_op_host.setVisible(True)
            else:
                self._backdrop_btn.setIcon(get_icon("image", theme_manager.palette.text_secondary, 15, self))
                self._backdrop_btn.setText(f"  {tr('comp_desk.backdrop_none')}")
                self._backdrop_op_host.setVisible(False)

            # Actor tab
            self._rebuild_actor_strip()
            act = self._active_actor()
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
                self._dup_actor_btn.setEnabled(len(self._spec["actors"]) < MAX_ACTORS)
                self._face_other_btn.setEnabled(len(self._spec["actors"]) >= 2)

            # Prop tab
            self._rebuild_prop_strip()
            prop = self._active_prop()
            has_prop = prop is not None
            self._prop_empty_lbl.setVisible(not has_prop)
            self._prop_detail.setVisible(has_prop)
            if prop is not None:
                self._prop_name_edit.setText(prop.get("label", ""))
                self._refresh_swatches(self._prop_swatches, prop["color"])
                self._dup_prop_btn.setEnabled(len(self._spec["props"]) < MAX_PROPS)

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
        if "cam.custom_presets" in self._sections:
            _cp_cnt = len(self._preset_store.list_presets())
            self._sections["cam.custom_presets"].set_badge(
                tr("comp_desk.custom_presets_badge", count=_cp_cnt)
                if _cp_cnt > 0
                else tr("comp_desk.custom_presets_empty_badge")
            )
        self._sections["cam.framing"].set_badge(f"{shot_size_label(target_ss, lang)} · {metrics['focal_mm']}mm")
        dur_v = float(self._block.duration_sec or 0.0) if self._block is not None else 0.0
        dur_s = f"{dur_v:.1f}s" if dur_v > 0.0 else "—"
        g_lbl = tr(f"comp_desk.guide.{self._spec.get('guide_mode', 'thirds')}")
        self._sections["cam.shot_meta"].set_badge(f"{dur_s} · {g_lbl}")
        m_lbl = camera_motion_label(self._spec.get("camera_motion", "static"), lang)
        l_lbl = lighting_label(self._spec.get("lighting", "front"), lang)
        self._sections["cam.motion_light"].set_badge(f"{m_lbl} · {l_lbl}")
        b_cid = str(self._spec.get("backdrop_char_id") or "").strip()
        b_name = ""
        if b_cid and self._project is not None:
            bc = next((c for c in self._project.characters if c.id == b_cid), None)
            if bc is not None:
                b_name = bc.name or bc.alias
        env_parts = [p for p in (self._spec.get("environment", ""), b_name) if p]
        self._sections["cam.environment"].set_badge(" · ".join(env_parts) or "—")

        roll_abs = abs(float(self._spec.get("camera", {}).get("roll_deg", 0.0)))
        pitch_v = float(metrics.get("pitch_deg", 0.0))
        cur_ang = "dutch" if roll_abs >= 5.0 else (
            "low_angle" if pitch_v >= 10.0 else ("high_angle" if pitch_v <= -10.0 else "eye_level")
        )
        for ak, ab in self._angle_btns.items():
            ab.setChecked(ak == cur_ang)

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
        if hasattr(self, "_sum_warn_lbl"):
            self._sum_warn_lbl.setStyleSheet(
                f"color: {theme_manager.palette.danger}; font-weight: 600; font-size: 11px;"
            )
            self._sum_warn_lbl._apply_elide()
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
        self._viewfinder.set_state(
            self._spec,
            cmap,
            self._resolve_image_path,
            self._selected,
            resolve_source_image_path=self._resolve_source_image_path,
        )
        self._blocking_map.set_state(self._spec, cmap, self._selected)
        if self._project is not None:
            parts = build_composition_summary_parts(self._spec, self._project, lang=i18n.language)
            self._sum_meta.set_full_text(parts["meta"])
            warn_txt = parts.get("warnings_line", "")
            self._sum_warn_lbl.set_full_text(warn_txt)
            self._sum_warn_lbl.setToolTip(warn_txt)
            self._sum_warn_lbl.setVisible(bool(warn_txt))
            self._sum_cast_lbl.set_full_text(parts["actors_line"])
            stage_txt = parts["stage_line"] or tr("comp_desk.sum_stage_empty")
            self._sum_stage_lbl.set_full_text(stage_txt)
            self._sum_box.setToolTip(parts["full"])
            self._sum_cast_lbl.setToolTip(parts["actors_line"])
            self._sum_stage_lbl.setToolTip(parts["stage_line"] or stage_txt)
        else:
            self._sum_meta.set_full_text("")
            self._sum_warn_lbl.set_full_text("")
            self._sum_warn_lbl.setToolTip("")
            self._sum_warn_lbl.hide()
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
        self._blocking_map.reset_pan()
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

    # ---- Clean Preview, Motion Playback, Quick Camera & Backdrop ----
    def _on_clean_mode_toggled(self, checked: bool) -> None:
        self._viewfinder.set_clean_mode(bool(checked))

    def _sync_play_motion_btn(self) -> None:
        if not hasattr(self, "_play_motion_btn"):
            return
        motion = str(self._spec.get("camera_motion") or "static")
        has_motion = (motion != "static")
        if not has_motion and self._motion_playing:
            self._stop_motion_preview()
        self._play_motion_btn.setEnabled(has_motion)
        self._play_motion_btn.setChecked(self._motion_playing)
        self._play_motion_btn.setText(
            tr("comp_desk.stop_motion") if self._motion_playing else tr("comp_desk.play_motion")
        )
        self._play_motion_btn.setToolTip(
            tr("comp_desk.play_motion_tip") if has_motion else tr("comp_desk.play_motion_disabled_tip")
        )

    def _toggle_motion_preview(self) -> None:
        if self._motion_playing:
            self._stop_motion_preview()
            return
        if str(self._spec.get("camera_motion") or "static") == "static":
            self._sync_play_motion_btn()
            return
        self._viewfinder.cancel_modal()
        self._motion_playing = True
        self._motion_start_ts = time.monotonic()
        self._motion_timer.start()
        self._sync_play_motion_btn()
        self._on_motion_tick()

    def _stop_motion_preview(self) -> None:
        was_playing = self._motion_playing
        self._motion_playing = False
        if hasattr(self, "_motion_timer"):
            self._motion_timer.stop()
        if was_playing:
            self._viewfinder.set_motion_override(None, 0.0)
            self._blocking_map.set_motion_override(None)
            self._sync_play_motion_btn()

    def _on_motion_tick(self) -> None:
        if not self._motion_playing:
            return
        dur = float(self._block.duration_sec or 0.0) if self._block is not None else 0.0
        move_dur = max(1.8, min(7.0, dur if dur > 0.4 else 3.0))
        hold_start = 0.30
        hold_end = 0.55
        cycle = hold_start + move_dur + hold_end
        elapsed = (time.monotonic() - self._motion_start_ts) % cycle
        if elapsed < hold_start:
            t_norm = 0.0
        elif elapsed < hold_start + move_dur:
            t_norm = (elapsed - hold_start) / move_dur
        else:
            t_norm = 1.0
        anim_spec = evaluate_motion_camera(self._spec, t_norm)
        self._viewfinder.set_motion_override(anim_spec, t_norm)
        self._blocking_map.set_motion_override(anim_spec)

    def _on_set_camera_angle(self, angle_key: str) -> None:
        self._stop_motion_preview()
        self._push_undo_snapshot()
        sel_aid = self._selected[1] if (self._selected and self._selected[0] == "actor") else None
        if apply_camera_angle_preset(self._spec, angle_key, actor_id=sel_aid):
            self._sync_controls_from_spec()
            self._persist_spec()

    def _on_reverse_shot(self) -> None:
        self._stop_motion_preview()
        self._push_undo_snapshot()
        sel_aid = self._selected[1] if (self._selected and self._selected[0] == "actor") else None
        if apply_reverse_shot(self._spec, active_actor_id=sel_aid):
            self._sync_controls_from_spec()
            self._persist_spec()

    def _on_mirror_horizontal(self) -> None:
        self._stop_motion_preview()
        self._push_undo_snapshot()
        mirror_spec_horizontal(self._spec)
        self._sync_controls_from_spec()
        self._persist_spec()

    def _on_face_camera(self) -> None:
        act = self._active_actor()
        if act is None:
            return
        self._stop_motion_preview()
        self._push_undo_snapshot()
        if face_actor_toward_camera(self._spec, act["id"]):
            self._sync_controls_from_spec()
            self._persist_spec()

    def _on_face_other(self) -> None:
        act = self._active_actor()
        if act is None or len(self._spec.get("actors", [])) < 2:
            return
        self._stop_motion_preview()
        self._push_undo_snapshot()
        if face_actor_toward_other(self._spec, act["id"]):
            self._sync_controls_from_spec()
            self._persist_spec()

    def _on_pick_backdrop(self) -> None:
        if self._project is None:
            return
        cur_cid = str(self._spec.get("backdrop_char_id") or "").strip() or None
        chars = list(self._project.characters)
        from ui.widgets.avatar_label import render_avatar_pixmap

        def _add_backdrop_item(menu: PersistentMenu, ch: CharacterAsset, dpr: float) -> None:
            pm = render_avatar_pixmap(
                self._resolve_image_path(ch),
                size=18,
                radius=5,
                dpr=dpr,
                fallback_color=get_character_color(ch.color_key),
                fallback_char=ch.name or ch.alias or "?",
            )
            lbl = f"{ch.name} ({ch.alias})" if ch.alias else ch.name
            menu.add_item(
                lbl,
                callback=lambda cid=ch.id: self._set_backdrop_char(cid),
                icon=QIcon(pm),
                checkable=True,
                checked=(cur_cid == ch.id),
            )

        def _populate(menu: PersistentMenu) -> None:
            dpr = max(1.0, float(self.devicePixelRatioF()))
            menu.add_item(
                tr("comp_desk.backdrop_none"),
                callback=lambda: self._set_backdrop_char(None),
                icon=get_icon("image", theme_manager.palette.text_secondary, 14, self),
                checkable=True,
                checked=(cur_cid is None),
            )
            scenes = [c for c in chars if c.category == ASSET_CATEGORY_SCENE]
            others_by_cat: Dict[str, List[CharacterAsset]] = {}
            for c in chars:
                if c.category != ASSET_CATEGORY_SCENE:
                    others_by_cat.setdefault(c.category, []).append(c)

            if scenes:
                menu.add_separator()
                for ch in scenes:
                    _add_backdrop_item(menu, ch, dpr)
            if others_by_cat:
                menu.add_separator()
                if not scenes and len(others_by_cat) == 1:
                    only_items = next(iter(others_by_cat.values()))
                    for ch in only_items:
                        _add_backdrop_item(menu, ch, dpr)
                else:
                    for cat, items in others_by_cat.items():
                        sub = menu.add_submenu(
                            f"{asset_category_label(cat)} ({len(items)})",
                            icon=get_icon("folder", theme_manager.palette.text_secondary, 13, self),
                        )
                        for ch in items:
                            _add_backdrop_item(sub, ch, dpr)

        PersistentMenu.toggle_for(self._backdrop_btn, _populate, prefer_above=False, min_width=210)

    def _set_backdrop_char(self, char_id: Optional[str]) -> None:
        new_cid = str(char_id or "").strip()
        if str(self._spec.get("backdrop_char_id") or "") == new_cid:
            return
        self._push_undo_snapshot()
        self._spec["backdrop_char_id"] = new_cid
        if new_cid and float(self._spec.get("backdrop_opacity", 0.0)) < 0.10:
            self._spec["backdrop_opacity"] = 0.45
        self._sync_controls_from_spec()
        self._persist_spec()

    def _on_backdrop_opacity_changed(self, value: int) -> None:
        if self._syncing_ui:
            return
        op = round(max(0.10, min(1.0, value / 100.0)), 2)
        self._backdrop_op_val_lbl.setText(f"{value}%")
        if abs(float(self._spec.get("backdrop_opacity", 0.45)) - op) < 1e-4:
            return
        self._begin_coalesced_edit("backdrop_op")
        self._spec["backdrop_opacity"] = op
        self._refresh_views()
        self._persist_spec()

    def _on_duplicate_actor(self) -> None:
        actors = self._spec["actors"]
        act = self._active_actor()
        if act is None or len(actors) >= MAX_ACTORS:
            return
        self._stop_motion_preview()
        self._push_undo_snapshot()
        existing = {a["id"] for a in actors}
        k = len(actors) + 1
        new_id = f"a{k}"
        while new_id in existing:
            k += 1
            new_id = f"a{k}"
        dup = copy.deepcopy(act)
        dup["id"] = new_id
        dup["x"] = round(max(-5.5, min(5.5, float(act["x"]) + 0.65)), 2)
        dup["z"] = round(max(-6.5, min(5.5, float(act["z"]) + 0.25)), 2)
        dup["color"] = ACTOR_DEFAULT_COLORS[(len(actors)) % len(ACTOR_DEFAULT_COLORS)]
        actors.append(dup)
        self._selected = ("actor", new_id)
        self._sync_controls_from_spec()
        self._persist_spec()

    def _on_duplicate_prop(self) -> None:
        props = self._spec["props"]
        prop = self._active_prop()
        if prop is None or len(props) >= MAX_PROPS:
            return
        self._stop_motion_preview()
        self._push_undo_snapshot()
        existing = {p["id"] for p in props}
        k = len(props) + 1
        new_id = f"p{k}"
        while new_id in existing:
            k += 1
            new_id = f"p{k}"
        dup = copy.deepcopy(prop)
        dup["id"] = new_id
        dup["x"] = round(max(-5.8, min(5.8, float(prop["x"]) + 0.60)), 2)
        dup["z"] = round(max(-7.0, min(6.0, float(prop["z"]) + 0.30)), 2)
        props.append(dup)
        self._selected = ("prop", new_id)
        self._sync_controls_from_spec()
        self._persist_spec()

    def _on_duplicate_selected(self) -> None:
        if self._selected is None:
            return
        if self._selected[0] == "actor":
            self._on_duplicate_actor()
        elif self._selected[0] == "prop":
            self._on_duplicate_prop()

    def _on_delete_selected(self) -> None:
        if self._selected is None:
            return
        if self._selected[0] == "actor":
            self._on_remove_actor()
        elif self._selected[0] == "prop":
            self._on_remove_prop()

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
        self._rebuild_prop_strip()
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
        self._set_prop_color_refresh_strip(hx)
        self._refresh_views()
        self._persist_spec()

    def _set_prop_color_refresh_strip(self, hx: str) -> None:
        self._refresh_swatches(self._prop_swatches, hx)
        self._rebuild_prop_strip()

    # Export / Copy / Clear
    def _restore_copy_png_btn(self) -> None:
        self._copy_png_btn.setText(tr("comp_desk.copy_png"))

    def _on_copy_png(self) -> None:
        img = render_composition_qimage(
            self._spec,
            self._chars_map(),
            self._resolve_image_path,
            width=1280,
            show_labels=True,
            lang=i18n.language,
            clean_mode=self._clean_chk.isChecked(),
            resolve_source_image_path=self._resolve_source_image_path,
        )
        clipboard = QApplication.clipboard()
        if clipboard is not None and not img.isNull():
            clipboard.setImage(img)
            self._copy_png_btn.setText(tr("comp_desk.copied_png"))
            self._copy_png_flash_timer.start(1400)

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
            clean_mode=self._clean_chk.isChecked(),
            resolve_source_image_path=self._resolve_source_image_path,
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
        self._stop_motion_preview()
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
        plain_mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if plain_mods == Qt.KeyboardModifier.NoModifier and event.key() == Qt.Key.Key_Escape:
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
        if plain_mods == Qt.KeyboardModifier.ShiftModifier and event.key() == Qt.Key.Key_D:
            self._on_duplicate_selected()
            event.accept()
            return
        if plain_mods == Qt.KeyboardModifier.NoModifier:
            k = event.key()
            if k in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
                self._on_delete_selected()
                event.accept()
                return
            if k == Qt.Key.Key_Space:
                if str(self._spec.get("camera_motion") or "static") != "static" or self._motion_playing:
                    self._toggle_motion_preview()
                    event.accept()
                    return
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
        self._copy_png_flash_timer.stop()
        self._copy_png_btn.setText(tr("comp_desk.copy_png"))
        self._copy_png_btn.setToolTip(tr("comp_desk.copy_png_tip"))
        self._export_btn.setText(tr("comp_desk.export_png"))
        self._clear_btn.setText(tr("comp_desk.clear"))
        self._guides_chk.setText(tr("comp_desk.guides"))
        self._clean_chk.setText(tr("comp_desk.clean_export"))
        self._clean_chk.setToolTip(tr("comp_desk.clean_export_tip"))
        self._sync_play_motion_btn()
        self._mode_badge.setToolTip(tr("comp_desk.mode_tip"))
        self._on_modal_state_changed(
            self._viewfinder.modal_mode(),
            self._viewfinder.modal_constraint(),
            self._viewfinder._modal_readout,
        )
        self._shot_size_lbl.setText(tr("comp_desk.shot_size_group"))
        for sk, sb in self._shot_size_btns.items():
            sb.setText(tr(f"comp_desk.shot_size.{sk}"))
        self._cam_angle_lbl.setText(tr("comp_desk.cam.angle_group"))
        for ak, ab in self._angle_btns.items():
            ab.setText(tr(f"comp_desk.angle_preset.{ak}"))
        self._reverse_shot_btn.setText(tr("comp_desk.reverse_shot"))
        self._reverse_shot_btn.setToolTip(tr("comp_desk.reverse_shot_tip"))
        self._mirror_h_btn.setText(tr("comp_desk.mirror_h"))
        self._mirror_h_btn.setToolTip(tr("comp_desk.mirror_h_tip"))
        self._backdrop_lbl.setText(tr("comp_desk.backdrop_label"))
        self._backdrop_btn.setToolTip(tr("comp_desk.backdrop_tip"))
        self._backdrop_op_lbl.setText(tr("comp_desk.backdrop_opacity"))
        self._face_cam_btn.setText(tr("comp_desk.actor.face_camera"))
        self._face_other_btn.setText(tr("comp_desk.actor.face_other"))
        self._dup_actor_btn.setText(tr("comp_desk.dup_entity"))
        self._dup_actor_btn.setToolTip(tr("comp_desk.dup_entity_tip"))
        self._dup_prop_btn.setText(tr("comp_desk.dup_entity"))
        self._dup_prop_btn.setToolTip(tr("comp_desk.dup_entity_tip"))
        self._sum_title.setText(tr("comp_desk.summary_title"))
        self._sum_cast_tag.setText(tr("comp_desk.sum_tag_cast"))
        self._sum_stage_tag.setText(tr("comp_desk.sum_tag_stage"))
        self._sync_summary_chrome()
        self._bm_title.setText(tr("comp_desk.blocking_title"))
        self._bm_tip.setText(tr("comp_desk.blocking_hint"))
        self._blocking_map.setToolTip(tr("comp_desk.blocking_zoom_tip"))
        self._bm_zoom_lbl.setText(tr("comp_desk.blocking_zoom"))
        self._bm_zoom_slider.setToolTip(tr("comp_desk.blocking_zoom_tip"))
        self._bm_zoom_reset_btn.setToolTip(tr("comp_desk.blocking_zoom_reset_tip"))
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
        self._actor_list_title_lbl.setText(tr("comp_desk.actor.stage_list"))
        self._add_actor_btn.setText(tr("comp_desk.actor.add"))
        self._remove_actor_btn.setText(tr("comp_desk.actor.remove"))
        self._prop_add_lbl.setText(tr("comp_desk.prop.add_label"))
        self._prop_list_title_lbl.setText(tr("comp_desk.prop.stage_list"))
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
        if hasattr(self, "_save_preset_btn"):
            self._save_preset_btn.setText(tr("comp_desk.custom_preset_save"))
            self._rebuild_custom_presets_list()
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
        if hasattr(self, "_save_preset_btn"):
            self._save_preset_btn.setMinimumHeight(s(24, 21))
            self._save_preset_btn.setIcon(get_icon("plus", p.accent, 12, self))
            self._rebuild_custom_presets_list()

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
        self._play_motion_btn.setMinimumHeight(s(22, 19))
        self._bm_tip.setStyleSheet(f"font-size: {min(10.5, 10.0 * theme_manager.scale):.1f}px;")
        self._bm_zoom_lbl.setStyleSheet(f"font-size: {min(10.5, 10.0 * theme_manager.scale):.1f}px;")
        self._bm_zoom_reset_btn.setMinimumWidth(s(50, 44))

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
        self._stop_motion_preview()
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
