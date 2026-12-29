"""Collapsible Blender-style inspector tab builders for CompositionDeskWindow."""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, List, Tuple

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.composition import (
    ACTOR_EXPRESSION_KEYS,
    ACTOR_POSE_KEYS,
    ALL_COMPOSITION_TEMPLATES,
    CAMERA_ANGLE_PRESET_KEYS,
    CAMERA_MOTION_KEYS,
    GUIDE_MODE_KEYS,
    LIGHTING_KEY_KEYS,
    PROP_KIND_KEYS,
    SHOT_SIZE_KEYS,
    SWATCH_COLORS,
)
from core.i18n import tr
from ui.theme import theme_manager
from ui.widgets.composition_desk_widgets import make_divider, make_seg_track, make_track_btn
from ui.widgets.scrub_number_field import ScrubNumberField

if TYPE_CHECKING:
    from ui.composition_desk import CompositionDeskWindow


def build_camera_page(desk: CompositionDeskWindow) -> QWidget:
    """Build Tab 0: built-in templates, custom saved stages, camera framing, meta, motion/light, env."""
    page = QWidget(desk._inspector_stack)
    lay = QVBoxLayout(page)
    lay.setContentsMargins(0, 2, 0, 6)
    lay.setSpacing(5)

    # 1. Built-in Composition Presets (ONLY section expanded by default)
    sec_tmpl = desk._make_section("cam.templates", "comp_desk.sec.cam_templates", page)
    t_grid = QGridLayout()
    t_grid.setContentsMargins(0, 0, 0, 0)
    t_grid.setHorizontalSpacing(4)
    t_grid.setVerticalSpacing(3)
    t_grid.setColumnStretch(0, 1)
    t_grid.setColumnStretch(1, 1)
    desk._tmpl_btns = {}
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
        btn.clicked.connect(lambda _c=False, t=tmpl: desk._set_template(t))
        t_grid.addWidget(btn, idx // 2, idx % 2)
        desk._tmpl_btns[tmpl] = btn
    sec_tmpl.body_layout.addLayout(t_grid)
    lay.addWidget(sec_tmpl)

    # 2. User-saved Custom Stage & Camera Presets
    sec_custom = desk._make_section("cam.custom_presets", "comp_desk.sec.custom_presets", page)
    desk._save_preset_btn = QToolButton(sec_custom)
    desk._save_preset_btn.setObjectName("CompMiniBtn")
    desk._save_preset_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    desk._save_preset_btn.setIconSize(QSize(12, 12))
    desk._save_preset_btn.setText(tr("comp_desk.custom_preset_save"))
    desk._save_preset_btn.setMinimumHeight(theme_manager.scaled(24, 21))
    desk._save_preset_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    desk._save_preset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    desk._save_preset_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    desk._save_preset_btn.clicked.connect(desk._on_save_custom_preset)
    sec_custom.body_layout.addWidget(desk._save_preset_btn)

    desk._custom_presets_host = QWidget(sec_custom)
    desk._custom_presets_layout = QVBoxLayout(desk._custom_presets_host)
    desk._custom_presets_layout.setContentsMargins(0, 0, 0, 0)
    desk._custom_presets_layout.setSpacing(3)
    sec_custom.body_layout.addWidget(desk._custom_presets_host)
    lay.addWidget(sec_custom)

    # 3. Framing & Camera
    sec_frame = desk._make_section("cam.framing", "comp_desk.sec.cam_framing", page)
    desk._cam_pos_lbl = QLabel(tr("comp_desk.cam.pos_group"), sec_frame)
    desk._cam_pos_lbl.setObjectName("CompFieldLabel")
    sec_frame.body_layout.addWidget(desk._cam_pos_lbl)
    pos_row = QHBoxLayout()
    pos_row.setSpacing(4)
    desk._nf_cam_x = desk._reg_scrub(ScrubNumberField(tr("comp_desk.cam.x"), -8.0, 8.0, 0.0, step=0.1, sensitivity=0.02, unit="m", decimals=2, default_value=0.0, parent=sec_frame))
    desk._nf_cam_y = desk._reg_scrub(ScrubNumberField(tr("comp_desk.cam.y"), -9.0, 8.0, -3.15, step=0.1, sensitivity=0.02, unit="m", decimals=2, default_value=-3.15, parent=sec_frame))
    desk._nf_cam_z = desk._reg_scrub(ScrubNumberField(tr("comp_desk.cam.z"), 0.20, 4.50, 1.48, step=0.1, sensitivity=0.015, unit="m", decimals=2, default_value=1.48, parent=sec_frame))
    desk._nf_cam_x.value_changed.connect(lambda v: desk._on_cam_translate_blender(bx=v))
    desk._nf_cam_y.value_changed.connect(lambda v: desk._on_cam_translate_blender(by=v))
    desk._nf_cam_z.value_changed.connect(lambda v: desk._on_cam_translate_blender(bz=v))
    for nf in (desk._nf_cam_x, desk._nf_cam_y, desk._nf_cam_z):
        pos_row.addWidget(nf, 1)
    sec_frame.body_layout.addLayout(pos_row)

    desk._shot_size_lbl = QLabel(tr("comp_desk.shot_size_group"), sec_frame)
    desk._shot_size_lbl.setObjectName("CompFieldLabel")
    sec_frame.body_layout.addWidget(desk._shot_size_lbl)
    ss_track, ss_lay = make_seg_track(sec_frame)
    desk._shot_size_btns = {}
    for sk in SHOT_SIZE_KEYS:
        sb = make_track_btn(tr(f"comp_desk.shot_size.{sk}"), ss_track, min_h=20)
        sb.clicked.connect(lambda _c=False, s=sk: desk._on_set_shot_size(s))
        ss_lay.addWidget(sb, 1)
        desk._shot_size_btns[sk] = sb
    sec_frame.body_layout.addWidget(ss_track)

    desk._cam_angle_lbl = QLabel(tr("comp_desk.cam.angle_group"), sec_frame)
    desk._cam_angle_lbl.setObjectName("CompFieldLabel")
    sec_frame.body_layout.addWidget(desk._cam_angle_lbl)
    ang_track, ang_lay = make_seg_track(sec_frame)
    desk._angle_btns = {}
    for ak in CAMERA_ANGLE_PRESET_KEYS:
        ab = make_track_btn(tr(f"comp_desk.angle_preset.{ak}"), ang_track, min_h=20)
        ab.clicked.connect(lambda _c=False, a=ak: desk._on_set_camera_angle(a))
        ang_lay.addWidget(ab, 1)
        desk._angle_btns[ak] = ab
    sec_frame.body_layout.addWidget(ang_track)

    quick_cam_row = QHBoxLayout()
    quick_cam_row.setSpacing(4)
    desk._reverse_shot_btn = QToolButton(sec_frame)
    desk._reverse_shot_btn.setObjectName("CompMiniBtn")
    desk._reverse_shot_btn.setText(tr("comp_desk.reverse_shot"))
    desk._reverse_shot_btn.setToolTip(tr("comp_desk.reverse_shot_tip"))
    desk._reverse_shot_btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    desk._reverse_shot_btn.setMinimumHeight(theme_manager.scaled(22, 19))
    desk._reverse_shot_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    desk._reverse_shot_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    desk._reverse_shot_btn.clicked.connect(desk._on_reverse_shot)
    quick_cam_row.addWidget(desk._reverse_shot_btn, 1)

    desk._mirror_h_btn = QToolButton(sec_frame)
    desk._mirror_h_btn.setObjectName("CompMiniBtn")
    desk._mirror_h_btn.setText(tr("comp_desk.mirror_h"))
    desk._mirror_h_btn.setToolTip(tr("comp_desk.mirror_h_tip"))
    desk._mirror_h_btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    desk._mirror_h_btn.setMinimumHeight(theme_manager.scaled(22, 19))
    desk._mirror_h_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    desk._mirror_h_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    desk._mirror_h_btn.clicked.connect(desk._on_mirror_horizontal)
    quick_cam_row.addWidget(desk._mirror_h_btn, 1)
    sec_frame.body_layout.addLayout(quick_cam_row)

    desk._cam_rot_lbl = QLabel(tr("comp_desk.cam.rot_group"), sec_frame)
    desk._cam_rot_lbl.setObjectName("CompFieldLabel")
    sec_frame.body_layout.addWidget(desk._cam_rot_lbl)
    rot_row = QHBoxLayout()
    rot_row.setSpacing(4)
    desk._nf_cam_pitch = desk._reg_scrub(ScrubNumberField(tr("comp_desk.cam.pitch"), -75.0, 75.0, 0.0, step=1.0, sensitivity=0.4, unit="°", decimals=0, signed=True, default_value=0.0, parent=sec_frame))
    desk._nf_cam_yaw = desk._reg_scrub(ScrubNumberField(tr("comp_desk.cam.yaw"), -180.0, 180.0, 0.0, step=5.0, sensitivity=0.5, unit="°", decimals=0, signed=True, default_value=0.0, parent=sec_frame))
    desk._nf_cam_roll = desk._reg_scrub(ScrubNumberField(tr("comp_desk.cam.roll"), -30.0, 30.0, 0.0, step=1.0, sensitivity=0.3, unit="°", decimals=0, signed=True, default_value=0.0, parent=sec_frame))
    desk._nf_cam_pitch.value_changed.connect(lambda v: desk._on_cam_rotate(pitch_deg=v))
    desk._nf_cam_yaw.value_changed.connect(lambda v: desk._on_cam_rotate(yaw_deg=v))
    desk._nf_cam_roll.value_changed.connect(lambda v: desk._on_cam_rotate(roll_deg=v))
    for nf in (desk._nf_cam_pitch, desk._nf_cam_yaw, desk._nf_cam_roll):
        rot_row.addWidget(nf, 1)
    sec_frame.body_layout.addLayout(rot_row)

    lens_row = QHBoxLayout()
    lens_row.setSpacing(4)
    desk._nf_cam_focal = desk._reg_scrub(ScrubNumberField(tr("comp_desk.cam.focal"), 18.0, 135.0, 35.0, step=1.0, sensitivity=0.35, unit="mm", decimals=0, default_value=35.0, parent=sec_frame))
    desk._nf_cam_focal.value_changed.connect(desk._on_cam_focal_field)
    lens_row.addWidget(desk._nf_cam_focal, 1)
    desk._aim_btn = QToolButton(sec_frame)
    desk._aim_btn.setObjectName("CompMiniBtn")
    desk._aim_btn.setText(tr("comp_desk.aim_actor"))
    desk._aim_btn.setMinimumHeight(theme_manager.scaled(24, 21))
    desk._aim_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    desk._aim_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    desk._aim_btn.clicked.connect(desk._on_aim_active_entity)
    lens_row.addWidget(desk._aim_btn, 0)
    sec_frame.body_layout.addLayout(lens_row)
    lay.addWidget(sec_frame)

    # 4. Duration & Guides
    sec_meta = desk._make_section("cam.shot_meta", "comp_desk.sec.cam_shot_meta", page)
    dur_row = QHBoxLayout()
    dur_row.setSpacing(4)
    desk._nf_duration = desk._reg_scrub(ScrubNumberField(tr("comp_desk.duration"), 0.0, 60.0, 0.0, step=0.5, sensitivity=0.04, unit="s", decimals=1, default_value=0.0, parent=sec_meta))
    desk._nf_duration.value_changed.connect(desk._on_duration_field_changed)
    dur_row.addWidget(desk._nf_duration, 1)
    desk._inherit_btn = QToolButton(sec_meta)
    desk._inherit_btn.setObjectName("CompMiniBtn")
    desk._inherit_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    desk._inherit_btn.setIconSize(QSize(12, 12))
    desk._inherit_btn.setText(tr("comp_desk.inherit_prev"))
    desk._inherit_btn.setToolTip(tr("comp_desk.inherit_prev_tip"))
    desk._inherit_btn.setMinimumHeight(theme_manager.scaled(24, 21))
    desk._inherit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    desk._inherit_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    desk._inherit_btn.clicked.connect(desk._on_inherit_prev_shot)
    dur_row.addWidget(desk._inherit_btn, 0)
    sec_meta.body_layout.addLayout(dur_row)

    gm_row = QHBoxLayout()
    gm_row.setSpacing(6)
    desk._gm_lbl = QLabel(tr("comp_desk.cam.guide_mode"), sec_meta)
    desk._gm_lbl.setObjectName("CompFieldLabel")
    desk._gm_lbl.setFixedWidth(theme_manager.scaled(46, 38))
    gm_row.addWidget(desk._gm_lbl, 0)
    gm_track, gm_lay = make_seg_track(sec_meta)
    desk._guide_btns = {}
    for gk in GUIDE_MODE_KEYS:
        b = make_track_btn(tr(f"comp_desk.guide.{gk}"), gm_track, min_h=20)
        b.clicked.connect(lambda _c=False, k=gk: desk._set_guide_mode(k))
        gm_lay.addWidget(b, 1)
        desk._guide_btns[gk] = b
    gm_row.addWidget(gm_track, 1)
    sec_meta.body_layout.addLayout(gm_row)
    lay.addWidget(sec_meta)

    # 5. Motion & Lighting
    sec_ml = desk._make_section("cam.motion_light", "comp_desk.sec.cam_motion_light", page)
    desk._motion_lbl = QLabel(tr("comp_desk.cam.motion"), sec_ml)
    desk._motion_lbl.setObjectName("CompFieldLabel")
    sec_ml.body_layout.addWidget(desk._motion_lbl)
    motion_grid = QGridLayout()
    motion_grid.setContentsMargins(0, 0, 0, 0)
    motion_grid.setHorizontalSpacing(4)
    motion_grid.setVerticalSpacing(3)
    for c in range(4):
        motion_grid.setColumnStretch(c, 1)
    desk._motion_btns = {}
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
        mb.clicked.connect(lambda _c=False, k=mk: desk._set_camera_motion(k))
        motion_grid.addWidget(mb, idx // 4, idx % 4)
        desk._motion_btns[mk] = mb
    sec_ml.body_layout.addLayout(motion_grid)

    desk._light_lbl = QLabel(tr("comp_desk.cam.lighting"), sec_ml)
    desk._light_lbl.setObjectName("CompFieldLabel")
    sec_ml.body_layout.addWidget(desk._light_lbl)
    light_grid = QGridLayout()
    light_grid.setContentsMargins(0, 0, 0, 0)
    light_grid.setHorizontalSpacing(4)
    light_grid.setVerticalSpacing(3)
    for c in range(3):
        light_grid.setColumnStretch(c, 1)
    desk._light_btns = {}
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
        lb.clicked.connect(lambda _c=False, k=lk: desk._set_lighting(k))
        light_grid.addWidget(lb, idx // 3, idx % 3)
        desk._light_btns[lk] = lb
    sec_ml.body_layout.addLayout(light_grid)
    lay.addWidget(sec_ml)

    # 6. Environment & Reference Backdrop
    sec_env = desk._make_section("cam.environment", "comp_desk.sec.cam_env", page)
    desk._env_edit = QLineEdit(sec_env)
    desk._env_edit.setPlaceholderText(tr("comp_desk.env_placeholder"))
    desk._env_edit.textChanged.connect(desk._on_env_changed)
    sec_env.body_layout.addWidget(desk._env_edit)

    desk._backdrop_lbl = QLabel(tr("comp_desk.backdrop_label"), sec_env)
    desk._backdrop_lbl.setObjectName("CompFieldLabel")
    sec_env.body_layout.addWidget(desk._backdrop_lbl)

    desk._backdrop_btn = QPushButton(sec_env)
    desk._backdrop_btn.setObjectName("CompCharPickBtn")
    desk._backdrop_btn.setMinimumHeight(theme_manager.scaled(28, 24))
    desk._backdrop_btn.setIconSize(QSize(18, 18))
    desk._backdrop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    desk._backdrop_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    desk._backdrop_btn.setToolTip(tr("comp_desk.backdrop_tip"))
    desk._backdrop_btn.clicked.connect(desk._on_pick_backdrop)
    sec_env.body_layout.addWidget(desk._backdrop_btn)

    desk._backdrop_op_host = QWidget(sec_env)
    bop_lay = QHBoxLayout(desk._backdrop_op_host)
    bop_lay.setContentsMargins(0, 2, 0, 0)
    bop_lay.setSpacing(6)
    desk._backdrop_op_lbl = QLabel(tr("comp_desk.backdrop_opacity"), desk._backdrop_op_host)
    desk._backdrop_op_lbl.setObjectName("CompHintLabel")
    bop_lay.addWidget(desk._backdrop_op_lbl, 0)
    desk._backdrop_op_slider = QSlider(Qt.Orientation.Horizontal, desk._backdrop_op_host)
    desk._backdrop_op_slider.setObjectName("CompBlockingZoomSlider")
    desk._backdrop_op_slider.setRange(10, 100)
    desk._backdrop_op_slider.setSingleStep(5)
    desk._backdrop_op_slider.setValue(45)
    desk._backdrop_op_slider.setCursor(Qt.CursorShape.PointingHandCursor)
    desk._backdrop_op_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    desk._backdrop_op_slider.valueChanged.connect(desk._on_backdrop_opacity_changed)
    bop_lay.addWidget(desk._backdrop_op_slider, 1)
    desk._backdrop_op_val_lbl = QLabel("45%", desk._backdrop_op_host)
    desk._backdrop_op_val_lbl.setObjectName("CompHintLabel")
    desk._backdrop_op_val_lbl.setMinimumWidth(34)
    desk._backdrop_op_val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    bop_lay.addWidget(desk._backdrop_op_val_lbl, 0)
    desk._backdrop_op_host.hide()
    sec_env.body_layout.addWidget(desk._backdrop_op_host)
    lay.addWidget(sec_env)

    lay.addStretch(1)
    return page


def build_actors_page(desk: CompositionDeskWindow) -> QWidget:
    """Build Tab 1: pinned actor stage list card + character picker + 3 collapsible Blender sections."""
    page = QWidget(desk._inspector_stack)
    lay = QVBoxLayout(page)
    lay.setContentsMargins(0, 2, 0, 6)
    lay.setSpacing(6)

    # Placed Actors Card (clearly separated header + wrapping 3-column grid)
    actor_card = QFrame(page)
    actor_card.setObjectName("CompEntityListCard")
    ac_lay = QVBoxLayout(actor_card)
    ac_lay.setContentsMargins(8, 7, 8, 8)
    ac_lay.setSpacing(6)

    ac_hdr = QHBoxLayout()
    ac_hdr.setContentsMargins(0, 0, 0, 0)
    ac_hdr.setSpacing(6)
    desk._actor_list_title_lbl = QLabel(tr("comp_desk.actor.stage_list"), actor_card)
    desk._actor_list_title_lbl.setObjectName("CompSectionTitle")
    ac_hdr.addWidget(desk._actor_list_title_lbl, 0)

    desk._actor_count_lbl = QLabel("1 / 6", actor_card)
    desk._actor_count_lbl.setObjectName("CompCountPill")
    ac_hdr.addWidget(desk._actor_count_lbl, 0)
    ac_hdr.addStretch(1)

    desk._add_actor_btn = QToolButton(actor_card)
    desk._add_actor_btn.setObjectName("CompPropAddChip")
    desk._add_actor_btn.setText(tr("comp_desk.actor.add"))
    desk._add_actor_btn.setMinimumHeight(theme_manager.scaled(22, 19))
    desk._add_actor_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    desk._add_actor_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    desk._add_actor_btn.clicked.connect(desk._on_add_actor)
    ac_hdr.addWidget(desk._add_actor_btn, 0)
    ac_lay.addLayout(ac_hdr)

    desk._actor_strip_grid = QGridLayout()
    desk._actor_strip_grid.setContentsMargins(0, 0, 0, 0)
    desk._actor_strip_grid.setHorizontalSpacing(4)
    desk._actor_strip_grid.setVerticalSpacing(4)
    for c in range(3):
        desk._actor_strip_grid.setColumnStretch(c, 1)
    ac_lay.addLayout(desk._actor_strip_grid)
    lay.addWidget(actor_card)

    desk._actor_char_btn = QPushButton(page)
    desk._actor_char_btn.setObjectName("CompCharPickBtn")
    desk._actor_char_btn.setMinimumHeight(theme_manager.scaled(30, 25))
    desk._actor_char_btn.setIconSize(QSize(20, 20))
    desk._actor_char_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    desk._actor_char_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    desk._actor_char_btn.clicked.connect(desk._on_pick_actor_char)
    lay.addWidget(desk._actor_char_btn)

    # 1. Position & Facing
    sec_tr = desk._make_section("actor.transform", "comp_desk.sec.actor_transform", page)
    desk._actor_pos_lbl = QLabel(tr("comp_desk.actor.pos_group"), sec_tr)
    desk._actor_pos_lbl.setObjectName("CompFieldLabel")
    sec_tr.body_layout.addWidget(desk._actor_pos_lbl)
    apos_row = QHBoxLayout()
    apos_row.setSpacing(4)
    desk._nf_actor_x = desk._reg_scrub(ScrubNumberField(tr("comp_desk.actor.x"), -5.5, 5.5, 0.0, step=0.1, sensitivity=0.02, unit="m", decimals=2, default_value=0.0, parent=sec_tr))
    desk._nf_actor_y = desk._reg_scrub(ScrubNumberField(tr("comp_desk.actor.y"), -5.5, 6.5, 0.0, step=0.1, sensitivity=0.02, unit="m", decimals=2, default_value=0.0, parent=sec_tr))
    desk._nf_actor_z = desk._reg_scrub(ScrubNumberField(tr("comp_desk.actor.z"), -1.5, 4.5, 0.0, step=0.1, sensitivity=0.015, unit="m", decimals=2, default_value=0.0, parent=sec_tr))
    desk._nf_actor_x.value_changed.connect(lambda v: desk._set_actor_num("x", v))
    desk._nf_actor_y.value_changed.connect(lambda v: desk._set_actor_blender_y(v))
    desk._nf_actor_z.value_changed.connect(lambda v: desk._set_actor_num("y", v))
    for nf in (desk._nf_actor_x, desk._nf_actor_y, desk._nf_actor_z):
        apos_row.addWidget(nf, 1)
    sec_tr.body_layout.addLayout(apos_row)

    arot_row = QHBoxLayout()
    arot_row.setSpacing(4)
    desk._nf_actor_yaw = desk._reg_scrub(ScrubNumberField(tr("comp_desk.actor.yaw"), -180.0, 180.0, 0.0, step=15.0, sensitivity=0.6, unit="°", decimals=0, signed=True, default_value=0.0, parent=sec_tr))
    desk._nf_head_yaw = desk._reg_scrub(ScrubNumberField(tr("comp_desk.actor.head_yaw"), -60.0, 60.0, 0.0, step=5.0, sensitivity=0.35, unit="°", decimals=0, signed=True, default_value=0.0, parent=sec_tr))
    desk._nf_actor_scale = desk._reg_scrub(ScrubNumberField(tr("comp_desk.actor.scale"), 0.50, 1.35, 1.0, step=0.05, sensitivity=0.004, unit="×", decimals=2, default_value=1.0, parent=sec_tr))
    desk._nf_actor_yaw.value_changed.connect(lambda v: desk._set_actor_num("yaw", v))
    desk._nf_head_yaw.value_changed.connect(lambda v: desk._set_actor_num("head_yaw", v))
    desk._nf_actor_scale.value_changed.connect(lambda v: desk._set_actor_num("scale", v))
    for nf in (desk._nf_actor_yaw, desk._nf_head_yaw, desk._nf_actor_scale):
        arot_row.addWidget(nf, 1)
    sec_tr.body_layout.addLayout(arot_row)

    snap_row = QHBoxLayout()
    snap_row.setSpacing(4)
    desk._snap_btns = []
    for skey, ang in (("front", 0.0), ("left", -90.0), ("right", 90.0), ("back", 180.0)):
        b = QToolButton(sec_tr)
        b.setObjectName("CompMiniBtn")
        b.setText(tr(f"comp_desk.actor.snap_{skey}"))
        b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        b.setMinimumHeight(theme_manager.scaled(21, 18))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.clicked.connect(lambda _c=False, a=ang: desk._snap_actor_yaw(a))
        snap_row.addWidget(b, 1)
        desk._snap_btns.append((skey, ang, b))
    sec_tr.body_layout.addLayout(snap_row)

    face_row = QHBoxLayout()
    face_row.setSpacing(4)
    desk._face_cam_btn = QToolButton(sec_tr)
    desk._face_cam_btn.setObjectName("CompMiniBtn")
    desk._face_cam_btn.setText(tr("comp_desk.actor.face_camera"))
    desk._face_cam_btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    desk._face_cam_btn.setMinimumHeight(theme_manager.scaled(21, 18))
    desk._face_cam_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    desk._face_cam_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    desk._face_cam_btn.clicked.connect(desk._on_face_camera)
    face_row.addWidget(desk._face_cam_btn, 1)

    desk._face_other_btn = QToolButton(sec_tr)
    desk._face_other_btn.setObjectName("CompMiniBtn")
    desk._face_other_btn.setText(tr("comp_desk.actor.face_other"))
    desk._face_other_btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    desk._face_other_btn.setMinimumHeight(theme_manager.scaled(21, 18))
    desk._face_other_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    desk._face_other_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    desk._face_other_btn.clicked.connect(desk._on_face_other)
    face_row.addWidget(desk._face_other_btn, 1)
    sec_tr.body_layout.addLayout(face_row)
    lay.addWidget(sec_tr)

    # 2. Posture & Sub-Poses
    sec_pose = desk._make_section("actor.pose", "comp_desk.sec.actor_pose", page)
    pose_grid = QGridLayout()
    pose_grid.setContentsMargins(0, 0, 0, 0)
    pose_grid.setHorizontalSpacing(4)
    pose_grid.setVerticalSpacing(3)
    for c in range(3):
        pose_grid.setColumnStretch(c, 1)
    desk._pose_btns = {}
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
        b.clicked.connect(lambda _c=False, k=pk: desk._set_actor_pose(k))
        pose_grid.addWidget(b, idx // 3, idx % 3)
        desk._pose_btns[pk] = b
    sec_pose.body_layout.addLayout(pose_grid)

    sec_pose.body_layout.addWidget(make_divider(sec_pose))

    sub_hdr = QHBoxLayout()
    sub_hdr.setSpacing(6)
    desk._actor_sub_lbl = QLabel(tr("comp_desk.actor.sub_pose"), sec_pose)
    desk._actor_sub_lbl.setObjectName("CompFieldLabel")
    sub_hdr.addWidget(desk._actor_sub_lbl, 1)
    desk._pose_count_lbl = QLabel("", sec_pose)
    desk._pose_count_lbl.setObjectName("CompHintLabel")
    desk._pose_count_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    sub_hdr.addWidget(desk._pose_count_lbl, 0)
    sec_pose.body_layout.addLayout(sub_hdr)

    desk._sub_pose_grid = QGridLayout()
    desk._sub_pose_grid.setContentsMargins(0, 0, 0, 0)
    desk._sub_pose_grid.setHorizontalSpacing(4)
    desk._sub_pose_grid.setVerticalSpacing(3)
    desk._sub_pose_grid.setColumnStretch(0, 1)
    desk._sub_pose_grid.setColumnStretch(1, 1)
    desk._sub_pose_btns = {}
    sec_pose.body_layout.addLayout(desk._sub_pose_grid)
    lay.addWidget(sec_pose)

    # 3. Mood, Action Note & Color
    sec_mood = desk._make_section("actor.mood_style", "comp_desk.sec.actor_mood", page)
    desk._actor_expr_lbl = QLabel(tr("comp_desk.actor.expression"), sec_mood)
    desk._actor_expr_lbl.setObjectName("CompFieldLabel")
    sec_mood.body_layout.addWidget(desk._actor_expr_lbl)

    expr_grid = QGridLayout()
    expr_grid.setContentsMargins(0, 0, 0, 0)
    expr_grid.setHorizontalSpacing(4)
    expr_grid.setVerticalSpacing(3)
    for c in range(4):
        expr_grid.setColumnStretch(c, 1)
    desk._expr_btns = {}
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
        eb.clicked.connect(lambda _c=False, k=ek: desk._set_actor_expr(k))
        expr_grid.addWidget(eb, idx // 4, idx % 4)
        desk._expr_btns[ek] = eb
    sec_mood.body_layout.addLayout(expr_grid)

    desk._actor_action_edit = QLineEdit(sec_mood)
    desk._actor_action_edit.setPlaceholderText(tr("comp_desk.pose_placeholder"))
    desk._actor_action_edit.textChanged.connect(desk._on_actor_action_changed)
    sec_mood.body_layout.addWidget(desk._actor_action_edit)

    sw_row = QHBoxLayout()
    sw_row.setSpacing(6)
    desk._actor_swatches = {}
    for hx in SWATCH_COLORS:
        sw = QToolButton(sec_mood)
        sw.setFixedSize(20, 20)
        sw.setCursor(Qt.CursorShape.PointingHandCursor)
        sw.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        sw.clicked.connect(lambda _c=False, c=hx: desk._set_actor_color(c))
        sw_row.addWidget(sw)
        desk._actor_swatches[hx] = sw
    sw_row.addStretch(1)
    desk._dup_actor_btn = QToolButton(sec_mood)
    desk._dup_actor_btn.setObjectName("CompMiniBtn")
    desk._dup_actor_btn.setText(tr("comp_desk.dup_entity"))
    desk._dup_actor_btn.setToolTip(tr("comp_desk.dup_entity_tip"))
    desk._dup_actor_btn.setMinimumHeight(theme_manager.scaled(22, 19))
    desk._dup_actor_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    desk._dup_actor_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    desk._dup_actor_btn.clicked.connect(desk._on_duplicate_actor)
    sw_row.addWidget(desk._dup_actor_btn, 0)
    desk._remove_actor_btn = QPushButton(tr("comp_desk.actor.remove"), sec_mood)
    desk._remove_actor_btn.setObjectName("DangerButton")
    desk._remove_actor_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    desk._remove_actor_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    desk._remove_actor_btn.clicked.connect(desk._on_remove_actor)
    sw_row.addWidget(desk._remove_actor_btn, 0)
    sec_mood.body_layout.addLayout(sw_row)
    lay.addWidget(sec_mood)

    lay.addStretch(1)
    return page


def build_props_page(desk: CompositionDeskWindow) -> QWidget:
    """Build Tab 2: distinct add-prop palette + stage-props selector card + 2 collapsible sections."""
    page = QWidget(desk._inspector_stack)
    lay = QVBoxLayout(page)
    lay.setContentsMargins(0, 2, 0, 6)
    lay.setSpacing(6)

    # Zone 1: Creation Palette (visually recessed dashed container for "+ Add" tools)
    palette_card = QFrame(page)
    palette_card.setObjectName("CompPropPaletteCard")
    pal_lay = QVBoxLayout(palette_card)
    pal_lay.setContentsMargins(8, 7, 8, 8)
    pal_lay.setSpacing(5)

    pal_hdr = QHBoxLayout()
    pal_hdr.setContentsMargins(0, 0, 0, 0)
    pal_hdr.setSpacing(6)
    desk._prop_add_lbl = QLabel(tr("comp_desk.prop.add_label"), palette_card)
    desk._prop_add_lbl.setObjectName("CompFieldLabel")
    pal_hdr.addWidget(desk._prop_add_lbl, 1)
    pal_lay.addLayout(pal_hdr)

    add_grid = QGridLayout()
    add_grid.setContentsMargins(0, 0, 0, 0)
    add_grid.setHorizontalSpacing(4)
    add_grid.setVerticalSpacing(4)
    for c in range(5):
        add_grid.setColumnStretch(c, 1)
    desk._prop_add_btns = {}
    for idx, pk in enumerate(PROP_KIND_KEYS):
        b = QToolButton(palette_card)
        b.setObjectName("CompPropAddChip")
        b.setText(f"+ {tr(f'comp_desk.prop.kind.{pk}')}")
        b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        b.setMinimumHeight(theme_manager.scaled(22, 19))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.clicked.connect(lambda _c=False, k=pk: desk._on_add_prop(k))
        add_grid.addWidget(b, idx // 5, idx % 5)
        desk._prop_add_btns[pk] = b
    pal_lay.addLayout(add_grid)
    lay.addWidget(palette_card)

    # Zone 2: Placed Stage Props Card (solid card, 3-column grid so labels never truncate)
    list_card = QFrame(page)
    list_card.setObjectName("CompEntityListCard")
    lc_lay = QVBoxLayout(list_card)
    lc_lay.setContentsMargins(8, 7, 8, 8)
    lc_lay.setSpacing(6)

    lc_hdr = QHBoxLayout()
    lc_hdr.setContentsMargins(0, 0, 0, 0)
    lc_hdr.setSpacing(6)
    desk._prop_list_title_lbl = QLabel(tr("comp_desk.prop.stage_list"), list_card)
    desk._prop_list_title_lbl.setObjectName("CompSectionTitle")
    lc_hdr.addWidget(desk._prop_list_title_lbl, 0)

    desk._prop_count_lbl = QLabel("0 / 8", list_card)
    desk._prop_count_lbl.setObjectName("CompCountPill")
    lc_hdr.addWidget(desk._prop_count_lbl, 0)
    lc_hdr.addStretch(1)
    lc_lay.addLayout(lc_hdr)

    desk._prop_strip_grid = QGridLayout()
    desk._prop_strip_grid.setContentsMargins(0, 0, 0, 0)
    desk._prop_strip_grid.setHorizontalSpacing(4)
    desk._prop_strip_grid.setVerticalSpacing(4)
    for c in range(3):
        desk._prop_strip_grid.setColumnStretch(c, 1)
    lc_lay.addLayout(desk._prop_strip_grid)

    desk._prop_empty_lbl = QLabel(tr("comp_desk.prop.empty"), list_card)
    desk._prop_empty_lbl.setObjectName("CompHintLabel")
    desk._prop_empty_lbl.setWordWrap(True)
    lc_lay.addWidget(desk._prop_empty_lbl)
    lay.addWidget(list_card)

    desk._prop_detail = QWidget(page)
    pd_lay = QVBoxLayout(desk._prop_detail)
    pd_lay.setContentsMargins(0, 0, 0, 0)
    pd_lay.setSpacing(5)

    sec_ptr = desk._make_section("prop.transform", "comp_desk.sec.prop_transform", desk._prop_detail)
    desk._prop_pos_lbl = QLabel(tr("comp_desk.prop.pos_group"), sec_ptr)
    desk._prop_pos_lbl.setObjectName("CompFieldLabel")
    sec_ptr.body_layout.addWidget(desk._prop_pos_lbl)
    ppos_row = QHBoxLayout()
    ppos_row.setSpacing(4)
    desk._nf_prop_x = desk._reg_scrub(ScrubNumberField(tr("comp_desk.actor.x"), -6.0, 6.0, 0.0, step=0.1, sensitivity=0.02, unit="m", decimals=2, default_value=0.0, parent=sec_ptr))
    desk._nf_prop_y = desk._reg_scrub(ScrubNumberField(tr("comp_desk.actor.y"), -6.5, 7.5, -1.4, step=0.1, sensitivity=0.02, unit="m", decimals=2, default_value=-1.4, parent=sec_ptr))
    desk._nf_prop_z = desk._reg_scrub(ScrubNumberField(tr("comp_desk.actor.z"), -1.0, 4.5, 0.0, step=0.1, sensitivity=0.015, unit="m", decimals=2, default_value=0.0, parent=sec_ptr))
    desk._nf_prop_x.value_changed.connect(lambda v: desk._set_prop_num("x", v))
    desk._nf_prop_y.value_changed.connect(lambda v: desk._set_prop_blender_y(v))
    desk._nf_prop_z.value_changed.connect(lambda v: desk._set_prop_num("y", v))
    for nf in (desk._nf_prop_x, desk._nf_prop_y, desk._nf_prop_z):
        ppos_row.addWidget(nf, 1)
    sec_ptr.body_layout.addLayout(ppos_row)

    pdim_grid = QGridLayout()
    pdim_grid.setContentsMargins(0, 0, 0, 0)
    pdim_grid.setHorizontalSpacing(4)
    pdim_grid.setVerticalSpacing(4)
    desk._nf_prop_w = desk._reg_scrub(ScrubNumberField(tr("comp_desk.prop.width"), 0.2, 5.5, 1.5, step=0.1, sensitivity=0.015, unit="m", decimals=2, parent=sec_ptr))
    desk._nf_prop_h = desk._reg_scrub(ScrubNumberField(tr("comp_desk.prop.height"), 0.2, 3.8, 2.2, step=0.1, sensitivity=0.015, unit="m", decimals=2, parent=sec_ptr))
    desk._nf_prop_d = desk._reg_scrub(ScrubNumberField(tr("comp_desk.prop.depth"), 0.1, 3.5, 0.22, step=0.05, sensitivity=0.01, unit="m", decimals=2, parent=sec_ptr))
    desk._nf_prop_yaw = desk._reg_scrub(ScrubNumberField(tr("comp_desk.prop.yaw"), -180.0, 180.0, 0.0, step=15.0, sensitivity=0.6, unit="°", decimals=0, signed=True, default_value=0.0, parent=sec_ptr))
    desk._nf_prop_w.value_changed.connect(lambda v: desk._set_prop_num("w", v))
    desk._nf_prop_h.value_changed.connect(lambda v: desk._set_prop_num("h", v))
    desk._nf_prop_d.value_changed.connect(lambda v: desk._set_prop_num("d", v))
    desk._nf_prop_yaw.value_changed.connect(lambda v: desk._set_prop_num("yaw", v))
    pdim_grid.addWidget(desk._nf_prop_w, 0, 0)
    pdim_grid.addWidget(desk._nf_prop_h, 0, 1)
    pdim_grid.addWidget(desk._nf_prop_d, 1, 0)
    pdim_grid.addWidget(desk._nf_prop_yaw, 1, 1)
    sec_ptr.body_layout.addLayout(pdim_grid)
    pd_lay.addWidget(sec_ptr)

    sec_pm = desk._make_section("prop.meta", "comp_desk.sec.prop_meta", desk._prop_detail)
    desk._prop_name_edit = QLineEdit(sec_pm)
    desk._prop_name_edit.setPlaceholderText(tr("comp_desk.prop.label_placeholder"))
    desk._prop_name_edit.textChanged.connect(desk._on_prop_label_changed)
    sec_pm.body_layout.addWidget(desk._prop_name_edit)

    psw_row = QHBoxLayout()
    psw_row.setSpacing(6)
    desk._prop_swatches = {}
    for hx in SWATCH_COLORS:
        sw = QToolButton(sec_pm)
        sw.setFixedSize(20, 20)
        sw.setCursor(Qt.CursorShape.PointingHandCursor)
        sw.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        sw.clicked.connect(lambda _c=False, c=hx: desk._set_prop_color(c))
        psw_row.addWidget(sw)
        desk._prop_swatches[hx] = sw
    psw_row.addStretch(1)
    desk._dup_prop_btn = QToolButton(sec_pm)
    desk._dup_prop_btn.setObjectName("CompMiniBtn")
    desk._dup_prop_btn.setText(tr("comp_desk.dup_entity"))
    desk._dup_prop_btn.setToolTip(tr("comp_desk.dup_entity_tip"))
    desk._dup_prop_btn.setMinimumHeight(theme_manager.scaled(22, 19))
    desk._dup_prop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    desk._dup_prop_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    desk._dup_prop_btn.clicked.connect(desk._on_duplicate_prop)
    psw_row.addWidget(desk._dup_prop_btn, 0)
    desk._remove_prop_btn = QPushButton(tr("comp_desk.prop.remove"), sec_pm)
    desk._remove_prop_btn.setObjectName("DangerButton")
    desk._remove_prop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    desk._remove_prop_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    desk._remove_prop_btn.clicked.connect(desk._on_remove_prop)
    psw_row.addWidget(desk._remove_prop_btn, 0)
    sec_pm.body_layout.addLayout(psw_row)
    pd_lay.addWidget(sec_pm)

    lay.addWidget(desk._prop_detail)
    lay.addStretch(1)
    return page
