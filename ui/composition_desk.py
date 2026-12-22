"""Standalone dynamic-saving Visual Composition Desk window."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import QEvent, QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QMouseEvent, QPainter
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSizePolicy,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.composition import (
    ALL_COMPOSITION_TEMPLATES,
    ASPECT_RATIOS,
    DIAG_DIR_KEYS,
    EXTRA_POS_KEYS,
    FACING_KEYS,
    FG_BLUR_KEYS,
    FRAME_SHAPE_KEYS,
    FRAMING_KEYS,
    MAX_EXTRA_CHARACTERS,
    POV_FRAME_KEYS,
    QUICK_PRESETS,
    SWATCH_COLORS,
    SYM_MODE_KEYS,
    TILT_KEYS,
    VIGNETTE_KEYS,
    create_default_spec,
    normalize_spec,
    serialize_composition_for_ai,
    switch_spec_template,
)
from core.i18n import i18n, tr
from core.models import CharacterAsset, ScriptBlock, ScriptProject
from ui.icons import get_icon
from ui.theme import get_character_color, theme_manager
from ui.widgets.avatar_label import render_avatar_pixmap
from ui.widgets.composition_renderer import (
    compute_interactive_anchors,
    paint_composition,
    render_composition_qimage,
)
from ui.widgets.custom_dialogs import StyledMessageDialog
from ui.widgets.persistent_popup import PersistentMenu


class _InteractiveViewfinder(QWidget):
    """Live aspect-aware vector viewfinder with clickable composition anchor handles."""

    anchor_clicked = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._spec: Dict[str, Any] = create_default_spec()
        self._characters_map: Dict[str, CharacterAsset] = {}
        self._resolve_image_path: Callable[[CharacterAsset], Optional[Path]] = lambda _c: None
        self._hovered_anchor: Optional[str] = None
        self._last_frame_rect = QRectF()
        self.setMouseTracking(True)
        self.setMinimumSize(380, 260)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_state(
        self,
        spec: Dict[str, Any],
        characters_map: Dict[str, CharacterAsset],
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    ) -> None:
        self._spec = spec
        self._characters_map = characters_map
        self._resolve_image_path = resolve_image_path
        self.update()

    def _hit_anchor(self, pos: QPoint) -> Optional[str]:
        if not self._last_frame_rect.isValid():
            return None
        anchors = compute_interactive_anchors(self._spec, self._last_frame_rect)
        px, py = float(pos.x()), float(pos.y())
        best: Optional[Tuple[str, float]] = None
        for key, pt, _lbl in anchors:
            dist = ((pt.x() - px) ** 2 + (pt.y() - py) ** 2) ** 0.5
            if dist <= 22.0 and (best is None or dist < best[1]):
                best = (key, dist)
        return best[0] if best else None

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        hit = self._hit_anchor(event.position().toPoint())
        if hit != self._hovered_anchor:
            self._hovered_anchor = hit
            self.setCursor(Qt.CursorShape.PointingHandCursor if hit else Qt.CursorShape.ArrowCursor)
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        if self._hovered_anchor is not None:
            self._hovered_anchor = None
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            hit = self._hit_anchor(event.position().toPoint())
            if hit is not None:
                self.anchor_clicked.emit(hit)
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        dpr = max(1.0, float(self.devicePixelRatioF()))
        bounds = QRectF(8, 8, self.width() - 16, self.height() - 16)
        self._last_frame_rect = paint_composition(
            painter,
            bounds,
            self._spec,
            self._characters_map,
            self._resolve_image_path,
            show_labels=True,
            show_anchors=True,
            hovered_anchor=self._hovered_anchor,
            dpr=dpr,
            lang=i18n.language,
        )
        painter.end()


def _make_seg_btn(text: str, parent: QWidget, checked: bool = False) -> QToolButton:
    btn = QToolButton(parent)
    btn.setObjectName("CompSegBtn")
    btn.setText(text)
    btn.setCheckable(True)
    btn.setChecked(checked)
    btn.setMinimumHeight(theme_manager.scaled(24, 20))
    btn.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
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
        color_hex = get_character_color(char.color_key)
        pm = render_avatar_pixmap(
            resolve_image_path(char),
            size=18,
            radius=9,
            dpr=dpr,
            fallback_color=color_hex,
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


class _ExtraCharCard(QFrame):
    """Compact sub-card for an additional co-star character (B2/B3/B4) inside slot B."""

    changed = Signal(int, dict)
    removed = Signal(int)

    def __init__(
        self,
        index: int,
        data: Dict[str, Any],
        characters: List[CharacterAsset],
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.index = index
        self._data = copy.deepcopy(data)
        self._characters = list(characters)
        self._resolve_image_path = resolve_image_path

        self.setObjectName("CompSubCharCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 7, 8, 7)
        lay.setSpacing(5)
        lay.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        self._badge = QLabel(tr("comp_desk.extra_char_badge", n=index + 2), self)
        self._badge.setObjectName("CompSubLabel")
        hdr.addWidget(self._badge, 1)
        self._del_btn = QToolButton(self)
        self._del_btn.setObjectName("CompSegBtn")
        self._del_btn.setText(tr("comp_desk.remove_extra_char"))
        self._del_btn.setMinimumHeight(theme_manager.scaled(22, 18))
        self._del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._del_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._del_btn.clicked.connect(lambda: self.removed.emit(self.index))
        hdr.addWidget(self._del_btn, 0)
        lay.addLayout(hdr)

        self._char_btn = QPushButton(self)
        self._char_btn.setObjectName("CompCharPickBtn")
        self._char_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._char_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._char_btn.setIconSize(QSize(18, 18))
        self._char_btn.clicked.connect(
            lambda: _popup_char_picker(
                self._char_btn,
                self._data.get("character_id"),
                self._characters,
                self._resolve_image_path,
                self._set_char,
                self,
            )
        )
        lay.addWidget(self._char_btn)

        # Position row (5 options)
        pos_lbl = QLabel(tr("comp_desk.pos_label"), self)
        pos_lbl.setObjectName("CompSubLabel")
        lay.addWidget(pos_lbl)
        pos_row = QHBoxLayout()
        pos_row.setSpacing(3)
        self._pos_btns: Dict[str, QToolButton] = {}
        for pkey in EXTRA_POS_KEYS:
            b = _make_seg_btn(tr(f"comp_desk.pos.{pkey}"), self, checked=(self._data.get("position") == pkey))
            b.clicked.connect(lambda _c=False, k=pkey: self._set_pos(k))
            pos_row.addWidget(b, 1)
            self._pos_btns[pkey] = b
        lay.addLayout(pos_row)

        # Framing row (5 options)
        fr_lbl = QLabel(tr("comp_desk.framing_label"), self)
        fr_lbl.setObjectName("CompSubLabel")
        lay.addWidget(fr_lbl)
        fr_row = QHBoxLayout()
        fr_row.setSpacing(3)
        self._framing_btns: Dict[str, QToolButton] = {}
        for fkey in FRAMING_KEYS:
            b = _make_seg_btn(tr(f"comp_desk.framing.{fkey}"), self, checked=(self._data.get("framing", "half_body") == fkey))
            b.clicked.connect(lambda _c=False, k=fkey: self._set_framing(k))
            fr_row.addWidget(b, 1)
            self._framing_btns[fkey] = b
        lay.addLayout(fr_row)

        # Facing 2-row buttons
        fc_lbl = QLabel(tr("comp_desk.facing_label"), self)
        fc_lbl.setObjectName("CompSubLabel")
        lay.addWidget(fc_lbl)
        fc_box = QVBoxLayout()
        fc_box.setSpacing(3)
        fc_box.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        r1 = QHBoxLayout()
        r1.setSpacing(3)
        r2 = QHBoxLayout()
        r2.setSpacing(3)
        self._facing_btns: Dict[str, QToolButton] = {}
        for idx, fkey in enumerate(FACING_KEYS):
            b = _make_seg_btn(tr(f"comp_desk.facing.{fkey}"), self, checked=(self._data.get("facing", "three_quarter_left") == fkey))
            b.clicked.connect(lambda _c=False, k=fkey: self._set_facing(k))
            (r1 if idx < 4 else r2).addWidget(b)
            self._facing_btns[fkey] = b
        r1.addStretch(1)
        r2.addStretch(1)
        fc_box.addLayout(r1)
        fc_box.addLayout(r2)
        lay.addLayout(fc_box)

        self._pose_edit = QLineEdit(self)
        self._pose_edit.setPlaceholderText(tr("comp_desk.pose_placeholder"))
        self._pose_edit.setText(self._data.get("pose", ""))
        self._pose_edit.textChanged.connect(self._on_pose)
        lay.addWidget(self._pose_edit)

        self.refresh_char()

    def refresh_char(self) -> None:
        _refresh_char_button(self._char_btn, self._data.get("character_id"), self._characters, self._resolve_image_path, self)

    def _set_char(self, cid: Optional[str]) -> None:
        self._data["character_id"] = cid
        self.refresh_char()
        self.changed.emit(self.index, copy.deepcopy(self._data))

    def _set_pos(self, key: str) -> None:
        self._data["position"] = key
        for k, b in self._pos_btns.items():
            b.setChecked(k == key)
        self.changed.emit(self.index, copy.deepcopy(self._data))

    def _set_framing(self, key: str) -> None:
        self._data["framing"] = key
        for k, b in self._framing_btns.items():
            b.setChecked(k == key)
        self.changed.emit(self.index, copy.deepcopy(self._data))

    def _set_facing(self, key: str) -> None:
        self._data["facing"] = key
        for k, b in self._facing_btns.items():
            b.setChecked(k == key)
        self.changed.emit(self.index, copy.deepcopy(self._data))

    def _on_pose(self, text: str) -> None:
        self._data["pose"] = text
        self.changed.emit(self.index, copy.deepcopy(self._data))


class _LayerSlotCard(QFrame):
    """Modular A/B/C layer editor supporting visual presets, framing, and multi-character B."""

    slot_changed = Signal(str, dict)
    fg_auto_enable_requested = Signal()

    def __init__(
        self,
        slot_key: str,
        code: str,
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.slot_key = slot_key
        self._code = code
        self._resolve_image_path = resolve_image_path
        self._characters: List[CharacterAsset] = []
        self._slot_data: Dict[str, Any] = {
            "kind": "text",
            "text": "",
            "character_id": None,
            "facing": "front",
            "framing": "half_body",
            "pose": "",
            "color": "#5B7FA6",
            "visual": "auto",
        }
        if slot_key == "subject":
            self._slot_data["extra_characters"] = []
        self._syncing = False
        self._template = "rule_of_thirds"
        self._extra_cards: List[_ExtraCharCard] = []

        self.setObjectName("CompSlotCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 9)
        root.setSpacing(6)
        root.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

        # Header row: [A] Title  |  [Text] [Character]
        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        self._code_badge = QLabel(code, self)
        self._code_badge.setObjectName("CompSlotCode")
        self._code_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._code_badge.setFixedSize(20, 20)
        hdr.addWidget(self._code_badge, 0)

        self._title_lbl = QLabel(self)
        self._title_lbl.setObjectName("CompSlotTitle")
        hdr.addWidget(self._title_lbl, 1)

        self._mode_text_btn = _make_seg_btn(tr("comp_desk.mode.text"), self)
        self._mode_char_btn = _make_seg_btn(tr("comp_desk.mode.character"), self)
        self._mode_text_btn.clicked.connect(lambda: self._set_mode("text"))
        self._mode_char_btn.clicked.connect(lambda: self._set_mode("character"))
        hdr.addWidget(self._mode_text_btn, 0)
        hdr.addWidget(self._mode_char_btn, 0)
        root.addLayout(hdr)

        # Text / Visual Preset Mode Panel
        self._text_panel = QWidget(self)
        self._text_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        tp_lay = QVBoxLayout(self._text_panel)
        tp_lay.setContentsMargins(0, 0, 0, 0)
        tp_lay.setSpacing(5)
        tp_lay.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

        self._text_edit = QLineEdit(self._text_panel)
        self._text_edit.setPlaceholderText(tr("comp_desk.text_placeholder"))
        self._text_edit.textChanged.connect(self._on_text_edited)
        tp_lay.addWidget(self._text_edit)

        self._visual_lbl = QLabel(tr("comp_desk.visual_label"), self._text_panel)
        self._visual_lbl.setObjectName("CompSubLabel")
        tp_lay.addWidget(self._visual_lbl)

        self._chips_grid = QGridLayout()
        self._chips_grid.setContentsMargins(0, 0, 0, 0)
        self._chips_grid.setHorizontalSpacing(4)
        self._chips_grid.setVerticalSpacing(4)
        self._chips_grid.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self._chip_btns: List[Tuple[str, str, str, QToolButton]] = []
        tp_lay.addLayout(self._chips_grid)

        swatch_row = QHBoxLayout()
        swatch_row.setContentsMargins(0, 2, 0, 0)
        swatch_row.setSpacing(5)
        self._swatch_btns: Dict[str, QToolButton] = {}
        for hx in SWATCH_COLORS:
            sw = QToolButton(self._text_panel)
            sw.setFixedSize(18, 18)
            sw.setCursor(Qt.CursorShape.PointingHandCursor)
            sw.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            sw.clicked.connect(lambda _c=False, c_hex=hx: self._set_color(c_hex))
            swatch_row.addWidget(sw)
            self._swatch_btns[hx] = sw
        swatch_row.addStretch(1)
        tp_lay.addLayout(swatch_row)
        root.addWidget(self._text_panel)

        # Character Mode Panel
        self._char_panel = QWidget(self)
        self._char_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        cp_lay = QVBoxLayout(self._char_panel)
        cp_lay.setContentsMargins(0, 0, 0, 0)
        cp_lay.setSpacing(5)
        cp_lay.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

        self._char_pick_btn = QPushButton(self._char_panel)
        self._char_pick_btn.setObjectName("CompCharPickBtn")
        self._char_pick_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._char_pick_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._char_pick_btn.setIconSize(QSize(18, 18))
        self._char_pick_btn.clicked.connect(
            lambda: _popup_char_picker(
                self._char_pick_btn,
                self._slot_data.get("character_id"),
                self._characters,
                self._resolve_image_path,
                self._select_char,
                self,
            )
        )
        cp_lay.addWidget(self._char_pick_btn)

        # Shot Framing (入镜占比) row
        self._framing_lbl = QLabel(tr("comp_desk.framing_label"), self._char_panel)
        self._framing_lbl.setObjectName("CompSubLabel")
        cp_lay.addWidget(self._framing_lbl)

        fr_row = QHBoxLayout()
        fr_row.setSpacing(4)
        self._framing_btns: Dict[str, QToolButton] = {}
        for fkey in FRAMING_KEYS:
            btn = _make_seg_btn(tr(f"comp_desk.framing.{fkey}"), self._char_panel)
            btn.clicked.connect(lambda _c=False, k=fkey: self._set_framing(k))
            fr_row.addWidget(btn, 1)
            self._framing_btns[fkey] = btn
        cp_lay.addLayout(fr_row)

        self._facing_lbl = QLabel(tr("comp_desk.facing_label"), self._char_panel)
        self._facing_lbl.setObjectName("CompSubLabel")
        cp_lay.addWidget(self._facing_lbl)

        self._facing_rows = QVBoxLayout()
        self._facing_rows.setSpacing(4)
        self._facing_rows.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self._facing_btns: Dict[str, QToolButton] = {}
        row1 = QHBoxLayout()
        row1.setSpacing(4)
        row2 = QHBoxLayout()
        row2.setSpacing(4)
        for idx, fkey in enumerate(FACING_KEYS):
            btn = _make_seg_btn(tr(f"comp_desk.facing.{fkey}"), self._char_panel)
            btn.clicked.connect(lambda _c=False, k=fkey: self._set_facing(k))
            (row1 if idx < 4 else row2).addWidget(btn)
            self._facing_btns[fkey] = btn
        row1.addStretch(1)
        row2.addStretch(1)
        self._facing_rows.addLayout(row1)
        self._facing_rows.addLayout(row2)
        cp_lay.addLayout(self._facing_rows)

        self._pose_edit = QLineEdit(self._char_panel)
        self._pose_edit.setPlaceholderText(tr("comp_desk.pose_placeholder"))
        self._pose_edit.textChanged.connect(self._on_pose_edited)
        cp_lay.addWidget(self._pose_edit)

        # Multi-character manager (only for subject slot B)
        if self.slot_key == "subject":
            self._extras_layout = QVBoxLayout()
            self._extras_layout.setContentsMargins(0, 2, 0, 0)
            self._extras_layout.setSpacing(6)
            self._extras_layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
            cp_lay.addLayout(self._extras_layout)

            self._add_extra_btn = QPushButton(tr("comp_desk.add_extra_char"), self._char_panel)
            self._add_extra_btn.setObjectName("CompCharPickBtn")
            self._add_extra_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self._add_extra_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self._add_extra_btn.clicked.connect(self._on_add_extra_char)
            cp_lay.addWidget(self._add_extra_btn)
        else:
            self._extras_layout = None
            self._add_extra_btn = None

        root.addWidget(self._char_panel)
        self._rebuild_chips()
        self._refresh_swatches()

    def _title_key(self) -> str:
        if self.slot_key == "foreground":
            if self._template == "foreground_frame":
                return "comp_desk.slot.foreground_frame"
            if self._template == "over_shoulder":
                return "comp_desk.slot.foreground_ots"
            return "comp_desk.slot.foreground"
        return f"comp_desk.slot.{self.slot_key}"

    def _rebuild_chips(self) -> None:
        while self._chips_grid.count():
            item = self._chips_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self._chip_btns.clear()

        presets = QUICK_PRESETS.get(self.slot_key, ())
        lang = i18n.language
        cols = 4 if len(presets) >= 8 else 3
        for idx, (vkey, chex, labels) in enumerate(presets):
            word = labels.get(lang, labels["zh"])
            btn = QToolButton(self._text_panel)
            btn.setObjectName("CompQuickChip")
            btn.setText(word)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            btn.setMinimumHeight(theme_manager.scaled(22, 18))
            btn.clicked.connect(lambda _c=False, vk=vkey, hx=chex, wt=word: self._apply_preset(vk, hx, wt))
            self._chips_grid.addWidget(btn, idx // cols, idx % cols)
            self._chip_btns.append((vkey, chex, word, btn))
        self._sync_chip_checks()

    def _sync_chip_checks(self) -> None:
        cur_visual = str(self._slot_data.get("visual") or "auto")
        cur_text = str(self._slot_data.get("text") or "").strip()
        for vkey, _chex, word, btn in self._chip_btns:
            is_active = (vkey != "auto" and cur_visual == vkey) or (cur_text == word and cur_text != "")
            btn.setChecked(is_active)

    def _refresh_swatches(self) -> None:
        cur = str(self._slot_data.get("color", "#5B7FA6")).lower()
        for hx, btn in self._swatch_btns.items():
            sel = hx.lower() == cur
            border = "#FFFFFF" if (sel and theme_manager.theme == "dark") else ("#1F2329" if sel else "transparent")
            btn.setStyleSheet(
                f"QToolButton {{ background-color: {hx}; border: 2px solid {border}; border-radius: 9px; }}"
            )
        self._code_badge.setStyleSheet(
            f"background-color: {cur}; color: #FFFFFF; border-radius: 5px; font-size: 11px; font-weight: 700;"
        )

    def _refresh_char_btn(self) -> None:
        _refresh_char_button(self._char_pick_btn, self._slot_data.get("character_id"), self._characters, self._resolve_image_path, self)
        for card in self._extra_cards:
            card._characters = list(self._characters)
            card.refresh_char()

    def _rebuild_extras(self) -> None:
        if self._extras_layout is None or self._add_extra_btn is None:
            return
        while self._extras_layout.count():
            item = self._extras_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self._extra_cards.clear()

        extras: List[Dict[str, Any]] = self._slot_data.get("extra_characters") or []
        for idx, ex in enumerate(extras):
            card = _ExtraCharCard(idx, ex, self._characters, self._resolve_image_path, self._char_panel)
            card.changed.connect(self._on_extra_changed)
            card.removed.connect(self._on_extra_removed)
            self._extras_layout.addWidget(card)
            self._extra_cards.append(card)
        self._add_extra_btn.setVisible(len(extras) < MAX_EXTRA_CHARACTERS)

    def bind(self, template: str, slot_data: Dict[str, Any], characters: List[CharacterAsset]) -> None:
        self._syncing = True
        try:
            self._template = template
            self._characters = list(characters)
            self._slot_data = copy.deepcopy(slot_data)
            if self.slot_key == "subject" and "extra_characters" not in self._slot_data:
                self._slot_data["extra_characters"] = []
            self._title_lbl.setText(tr(self._title_key()))
            is_char = self._slot_data.get("kind") == "character"
            self._mode_text_btn.setChecked(not is_char)
            self._mode_char_btn.setChecked(is_char)
            self._text_panel.setVisible(not is_char)
            self._char_panel.setVisible(is_char)
            self._text_edit.setText(self._slot_data.get("text", ""))
            self._pose_edit.setText(self._slot_data.get("pose", ""))
            cur_fr = self._slot_data.get("framing", "half_body")
            for k, btn in self._framing_btns.items():
                btn.setChecked(k == cur_fr)
            cur_f = self._slot_data.get("facing", "front")
            for k, btn in self._facing_btns.items():
                btn.setChecked(k == cur_f)
            self._sync_chip_checks()
            self._refresh_swatches()
            self._refresh_char_btn()
            self._rebuild_extras()
        finally:
            self._syncing = False

    def _emit_change(self) -> None:
        if not self._syncing:
            self.slot_changed.emit(self.slot_key, copy.deepcopy(self._slot_data))

    def _set_mode(self, mode: str) -> None:
        if self._slot_data.get("kind") == mode:
            self._mode_text_btn.setChecked(mode == "text")
            self._mode_char_btn.setChecked(mode == "character")
            return
        self._slot_data["kind"] = mode
        if mode == "character":
            if not self._slot_data.get("character_id") and self._characters:
                self._slot_data["character_id"] = self._characters[0].id
            if self._template == "over_shoulder" and self.slot_key == "foreground":
                self._slot_data["facing"] = "back"
                self._slot_data["framing"] = "bust"
                for k, btn in self._facing_btns.items():
                    btn.setChecked(k == "back")
                for k, btn in self._framing_btns.items():
                    btn.setChecked(k == "bust")
        self._mode_text_btn.setChecked(mode == "text")
        self._mode_char_btn.setChecked(mode == "character")
        self._text_panel.setVisible(mode == "text")
        self._char_panel.setVisible(mode == "character")
        self._refresh_char_btn()
        self._emit_change()

    def _on_text_edited(self, text: str) -> None:
        if self._syncing:
            return
        self._slot_data["text"] = text
        self._sync_chip_checks()
        self._emit_change()

    def _apply_preset(self, visual_key: str, color_hex: str, word: str) -> None:
        self._syncing = True
        try:
            self._slot_data["text"] = word
            self._slot_data["visual"] = visual_key
            self._slot_data["color"] = color_hex
            self._text_edit.setText(word)
            self._refresh_swatches()
            self._sync_chip_checks()
        finally:
            self._syncing = False
        self._emit_change()
        if self.slot_key == "foreground":
            self.fg_auto_enable_requested.emit()

    def _set_color(self, hex_color: str) -> None:
        self._slot_data["color"] = hex_color
        self._refresh_swatches()
        self._emit_change()

    def _set_framing(self, key: str) -> None:
        self._slot_data["framing"] = key
        for k, btn in self._framing_btns.items():
            btn.setChecked(k == key)
        self._emit_change()

    def _set_facing(self, key: str) -> None:
        self._slot_data["facing"] = key
        for k, btn in self._facing_btns.items():
            btn.setChecked(k == key)
        self._emit_change()

    def _on_pose_edited(self, text: str) -> None:
        if self._syncing:
            return
        self._slot_data["pose"] = text
        self._emit_change()

    def _select_char(self, char_id: Optional[str]) -> None:
        self._slot_data["character_id"] = char_id
        self._refresh_char_btn()
        self._emit_change()

    def _on_add_extra_char(self) -> None:
        extras: List[Dict[str, Any]] = self._slot_data.setdefault("extra_characters", [])
        if len(extras) >= MAX_EXTRA_CHARACTERS:
            return
        used_ids = {self._slot_data.get("character_id")} | {e.get("character_id") for e in extras}
        pick_id = next((c.id for c in self._characters if c.id not in used_ids), None)
        if pick_id is None and self._characters:
            pick_id = self._characters[len(extras) % len(self._characters)].id
        used_pos = {e.get("position") for e in extras}
        pick_pos = next((p for p in ("right", "left", "back_right", "back_left", "center") if p not in used_pos), "right")
        palette = ("#5B7FA6", "#B07D62", "#7C6A96")
        extras.append({
            "character_id": pick_id,
            "position": pick_pos,
            "framing": self._slot_data.get("framing", "half_body"),
            "facing": "three_quarter_left" if "right" in pick_pos else "three_quarter_right",
            "pose": "",
            "color": palette[len(extras) % len(palette)],
        })
        self._rebuild_extras()
        self._emit_change()

    def _on_extra_changed(self, idx: int, data: Dict[str, Any]) -> None:
        extras: List[Dict[str, Any]] = self._slot_data.setdefault("extra_characters", [])
        if 0 <= idx < len(extras):
            extras[idx] = data
            self._emit_change()

    def _on_extra_removed(self, idx: int) -> None:
        extras: List[Dict[str, Any]] = self._slot_data.setdefault("extra_characters", [])
        if 0 <= idx < len(extras):
            extras.pop(idx)
            self._rebuild_extras()
            self._emit_change()

    def retranslate_ui(self) -> None:
        self._title_lbl.setText(tr(self._title_key()))
        self._mode_text_btn.setText(tr("comp_desk.mode.text"))
        self._mode_char_btn.setText(tr("comp_desk.mode.character"))
        self._text_edit.setPlaceholderText(tr("comp_desk.text_placeholder"))
        self._visual_lbl.setText(tr("comp_desk.visual_label"))
        self._framing_lbl.setText(tr("comp_desk.framing_label"))
        self._facing_lbl.setText(tr("comp_desk.facing_label"))
        self._pose_edit.setPlaceholderText(tr("comp_desk.pose_placeholder"))
        for k, btn in self._framing_btns.items():
            btn.setText(tr(f"comp_desk.framing.{k}"))
        for k, btn in self._facing_btns.items():
            btn.setText(tr(f"comp_desk.facing.{k}"))
        if self._add_extra_btn is not None:
            self._add_extra_btn.setText(tr("comp_desk.add_extra_char"))
        self._rebuild_chips()
        self._refresh_char_btn()
        self._rebuild_extras()


class CompositionDeskWindow(QWidget):
    """Independent frameless Visual Composition Desk with live dynamic saving."""

    before_first_edit_for_block = Signal(str)
    spec_updated = Signal(str)
    spec_cleared = Signal(str)
    backdrop_focus_changed = Signal(bool)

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
        self._edited_blocks_this_session: set[str] = set()
        self._drag_offset: Optional[QPoint] = None
        self._close_hovered = False
        self._syncing_ui = False
        self._positioned_once = False

        self._build_ui()
        self.resize(1184, 744)
        self.setMinimumSize(944, 604)

        i18n.language_changed.connect(self.retranslate_ui)
        theme_manager.theme_changed.connect(self.apply_theme)
        theme_manager.scale_changed.connect(self.apply_theme)
        self.apply_theme()

    def _sync_close_icon(self, hovered: bool = False) -> None:
        self._close_hovered = bool(hovered)
        color = "#FFFFFF" if self._close_hovered else theme_manager.palette.text_secondary
        self._close_btn.setIcon(get_icon("win_close", color, 13, self))

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 26)
        outer.setSpacing(0)

        self._surface = QFrame(self)
        self._surface.setObjectName("CompDeskSurface")
        surf_lay = QVBoxLayout(self._surface)
        surf_lay.setContentsMargins(0, 0, 0, 0)
        surf_lay.setSpacing(0)

        # ---- Header ----
        self._header = QFrame(self._surface)
        self._header.setObjectName("CompDeskHeader")
        h_lay = QHBoxLayout(self._header)
        h_lay.setContentsMargins(14, 9, 8, 9)
        h_lay.setSpacing(8)

        self._icon_lbl = QLabel(self._header)
        h_lay.addWidget(self._icon_lbl, 0)

        self._title_lbl = QLabel(tr("comp_desk.title"), self._header)
        self._title_lbl.setObjectName("DialogTitle")
        h_lay.addWidget(self._title_lbl, 0)

        self._autosave_badge = QLabel(tr("comp_desk.autosaved"), self._header)
        self._autosave_badge.setObjectName("CompSavedBadge")
        h_lay.addWidget(self._autosave_badge, 0)

        h_lay.addStretch(1)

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

        # ---- Main Two-Pane Body ----
        body = QFrame(self._surface)
        body.setObjectName("DialogBody")
        body_lay = QHBoxLayout(body)
        body_lay.setContentsMargins(14, 10, 14, 12)
        body_lay.setSpacing(14)

        # Left Pane: Aspect + Guides + Viewfinder + AI Summary
        left = QVBoxLayout()
        left.setSpacing(8)

        ar_row = QHBoxLayout()
        ar_row.setSpacing(5)
        self._ar_lbl = QLabel(tr("comp_desk.aspect_label"), body)
        self._ar_lbl.setObjectName("CompSubLabel")
        ar_row.addWidget(self._ar_lbl)
        self._ar_btns: Dict[str, QToolButton] = {}
        for ar_name, _rw, _rh in ASPECT_RATIOS:
            btn = _make_seg_btn(ar_name, body)
            btn.clicked.connect(lambda _c=False, a=ar_name: self._set_aspect_ratio(a))
            ar_row.addWidget(btn)
            self._ar_btns[ar_name] = btn
        ar_row.addStretch(1)

        self._guides_chk = QCheckBox(tr("comp_desk.guides"), body)
        self._guides_chk.setChecked(True)
        self._guides_chk.toggled.connect(self._on_guides_toggled)
        ar_row.addWidget(self._guides_chk)
        left.addLayout(ar_row)

        vf_frame = QFrame(body)
        vf_frame.setObjectName("CompViewfinderFrame")
        vf_lay = QVBoxLayout(vf_frame)
        vf_lay.setContentsMargins(6, 6, 6, 6)
        self._viewfinder = _InteractiveViewfinder(vf_frame)
        self._viewfinder.anchor_clicked.connect(self._on_anchor_clicked)
        vf_lay.addWidget(self._viewfinder, 1)
        left.addWidget(vf_frame, 1)

        self._hint_lbl = QLabel(tr("comp_desk.hint_click_anchor"), body)
        self._hint_lbl.setObjectName("CompHintLabel")
        left.addWidget(self._hint_lbl)

        sum_box = QFrame(body)
        sum_box.setObjectName("CompSummaryBox")
        sum_lay = QVBoxLayout(sum_box)
        sum_lay.setContentsMargins(10, 7, 10, 7)
        sum_lay.setSpacing(3)
        self._sum_title = QLabel(tr("comp_desk.summary_title"), sum_box)
        self._sum_title.setObjectName("CompSubLabel")
        self._sum_text = QLabel("", sum_box)
        self._sum_text.setObjectName("CompSummaryLabel")
        self._sum_text.setWordWrap(True)
        sum_lay.addWidget(self._sum_title)
        sum_lay.addWidget(self._sum_text)
        left.addWidget(sum_box)

        body_lay.addLayout(left, 6)

        # Right Pane: Scrollable 10-Template Grid + Dynamic Params + A/B/C Slots
        right_scroll = QScrollArea(body)
        right_scroll.setObjectName("TransparentScroll")
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QFrame.Shape.NoFrame)
        right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right_scroll.setMinimumWidth(410)
        right_scroll.setMaximumWidth(490)

        right_host = QWidget(right_scroll)
        right_host.setObjectName("TransparentHost")
        r_lay = QVBoxLayout(right_host)
        r_lay.setContentsMargins(0, 0, 6, 6)
        r_lay.setSpacing(9)
        r_lay.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

        # All 10 Templates in a tidy 2×5 grid
        tmpl_card = QFrame(right_host)
        tmpl_card.setObjectName("CompSectionCard")
        tmpl_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        tc_lay = QVBoxLayout(tmpl_card)
        tc_lay.setContentsMargins(10, 8, 10, 9)
        tc_lay.setSpacing(6)
        tc_lay.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self._tmpl_title = QLabel(tr("comp_desk.templates_title"), tmpl_card)
        self._tmpl_title.setObjectName("CompSlotTitle")
        tc_lay.addWidget(self._tmpl_title)

        self._tmpl_btns: Dict[str, QToolButton] = {}
        t_grid = QGridLayout()
        t_grid.setHorizontalSpacing(4)
        t_grid.setVerticalSpacing(4)
        t_grid.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        for idx, tmpl in enumerate(ALL_COMPOSITION_TEMPLATES):
            btn = _make_seg_btn(tr(f"comp_desk.tmpl.{tmpl}"), tmpl_card)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            btn.clicked.connect(lambda _c=False, t=tmpl: self._set_template(t))
            t_grid.addWidget(btn, idx // 5, idx % 5)
            self._tmpl_btns[tmpl] = btn
        tc_lay.addLayout(t_grid)
        r_lay.addWidget(tmpl_card)

        # Dynamic Template Parameters card
        self._params_card = QFrame(right_host)
        self._params_card.setObjectName("CompSectionCard")
        self._params_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        pc_lay = QVBoxLayout(self._params_card)
        pc_lay.setContentsMargins(10, 8, 10, 9)
        pc_lay.setSpacing(6)
        pc_lay.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self._params_title = QLabel(tr("comp_desk.params_title"), self._params_card)
        self._params_title.setObjectName("CompSlotTitle")
        pc_lay.addWidget(self._params_title)
        self._params_body = QVBoxLayout()
        self._params_body.setSpacing(6)
        self._params_body.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        pc_lay.addLayout(self._params_body)
        r_lay.addWidget(self._params_card)

        # Layer slots (C Foreground -> B Subject -> A Background)
        self._slot_cards: Dict[str, _LayerSlotCard] = {}
        for skey, code in (("foreground", "C"), ("subject", "B"), ("background", "A")):
            card = _LayerSlotCard(skey, code, self._resolve_image_path, right_host)
            card.slot_changed.connect(self._on_slot_changed)
            if skey == "foreground":
                card.fg_auto_enable_requested.connect(self._on_fg_auto_enable)
            r_lay.addWidget(card)
            self._slot_cards[skey] = card

        r_lay.addStretch(1)
        right_scroll.setWidget(right_host)
        body_lay.addWidget(right_scroll, 4)

        surf_lay.addWidget(body, 1)

        grip_row = QHBoxLayout()
        grip_row.setContentsMargins(0, 0, 2, 2)
        grip_row.addStretch(1)
        self._size_grip = QSizeGrip(self._surface)
        grip_row.addWidget(self._size_grip, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)
        surf_lay.addLayout(grip_row)

        outer.addWidget(self._surface)

    def _chars_map(self) -> Dict[str, CharacterAsset]:
        if self._project is None:
            return {}
        return {c.id: c for c in self._project.characters}

    def open_for_block(
        self,
        project: ScriptProject,
        block: ScriptBlock,
        block_index_1based: int,
    ) -> None:
        self._project = project
        self._block = block
        self._block_idx_1based = block_index_1based
        created_new = block.composition_spec is None
        if created_new:
            fallback = block.composition_tag if block.type == "composition" else "rule_of_thirds"
            self._spec = create_default_spec(fallback)
            self._persist_spec()
        else:
            self._spec = normalize_spec(block.composition_spec, block.composition_tag)

        self._refresh_header_title()
        self._sync_controls_from_spec()
        self._sync_close_icon(False)
        if not self._positioned_once:
            self._positioned_once = True
            self._center_over_parent()
        self.show()
        self.raise_()
        self.activateWindow()
        self.backdrop_focus_changed.emit(True)

    def _center_over_parent(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        pg = parent.frameGeometry()
        x = pg.center().x() - self.width() // 2
        y = pg.center().y() - self.height() // 2
        scr = parent.screen() or self.screen()
        if scr is not None:
            av = scr.availableGeometry()
            x = max(av.left() + 8, min(av.right() - self.width() - 8, x))
            y = max(av.top() + 8, min(av.bottom() - self.height() - 8, y))
        self.move(x, y)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        # Multi-layer floating ambient + contact drop shadow (zero QGraphicsDropShadowEffect stutter)
        base = QRectF(self._surface.geometry())
        if not base.isValid():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        rad = float(theme_manager.scaled(12, 8))
        is_dark = theme_manager.theme == "dark"
        layers = (
            (18.0, 9.0, 26 if is_dark else 10),
            (14.0, 7.0, 32 if is_dark else 12),
            (10.0, 5.0, 38 if is_dark else 15),
            (7.0, 3.5, 44 if is_dark else 18),
            (4.5, 2.0, 50 if is_dark else 20),
            (2.5, 1.0, 56 if is_dark else 22),
            (1.0, 0.5, 62 if is_dark else 24),
        )
        for spread, dy, alpha in layers:
            rect = base.adjusted(-spread, -spread + dy, spread, spread + dy)
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(rect, rad + spread * 0.65, rad + spread * 0.65)
        painter.end()

    def refresh_characters(self, project: ScriptProject) -> None:
        self._project = project
        if not self.isVisible() or self._block is None:
            return
        self._sync_controls_from_spec()

    def current_block_id(self) -> Optional[str]:
        return self._block.id if self._block is not None else None

    def _refresh_header_title(self) -> None:
        if self._block is None:
            self._title_lbl.setText(tr("comp_desk.title"))
            return
        kind = tr(f"block.{self._block.type}")
        self._title_lbl.setText(tr("comp_desk.title_fmt", idx=self._block_idx_1based, kind=kind))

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

    def _rebuild_params_ui(self) -> None:
        while self._params_body.count():
            item = self._params_body.takeAt(0)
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

        tmpl = self._spec["template"]
        p = self._spec["params"]

        def _add_choice_row(label_key: str, param_key: str, options: Tuple[str, ...], prefix: str) -> None:
            row = QHBoxLayout()
            row.setSpacing(4)
            lbl = QLabel(tr(label_key), self._params_card)
            lbl.setObjectName("CompSubLabel")
            lbl.setMinimumWidth(68)
            row.addWidget(lbl)
            cur = p.get(param_key)
            for opt in options:
                btn = _make_seg_btn(tr(f"{prefix}.{opt}"), self._params_card, checked=(cur == opt))
                btn.clicked.connect(lambda _c=False, pk=param_key, v=opt: self._set_param(pk, v))
                row.addWidget(btn)
            row.addStretch(1)
            self._params_body.addLayout(row)

        def _add_slider_row(label_key: str, param_key: str, lo: int, hi: int) -> None:
            row = QHBoxLayout()
            row.setSpacing(8)
            lbl = QLabel(tr(label_key), self._params_card)
            lbl.setObjectName("CompSubLabel")
            lbl.setMinimumWidth(68)
            row.addWidget(lbl)
            slider = QSlider(Qt.Orientation.Horizontal, self._params_card)
            slider.setObjectName("ScaleSlider")
            slider.setRange(lo, hi)
            slider.setValue(int(p.get(param_key, lo)))
            val_lbl = QLabel(f"{int(p.get(param_key, lo))}%", self._params_card)
            val_lbl.setObjectName("CompSubLabel")
            val_lbl.setMinimumWidth(36)
            val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            def _on_slide(v: int, pk=param_key, vl=val_lbl) -> None:
                vl.setText(f"{v}%")
                self._set_param(pk, v, rebuild=False)

            slider.valueChanged.connect(_on_slide)
            row.addWidget(slider, 1)
            row.addWidget(val_lbl)
            self._params_body.addLayout(row)

        if tmpl == "rule_of_thirds":
            _add_choice_row("comp_desk.param.anchor", "anchor", ("left_third", "right_third"), "comp_desk.param.anchor")
            _add_choice_row("comp_desk.param.vertical", "vertical", ("upper", "middle", "lower"), "comp_desk.param.vertical")
            _add_choice_row("comp_desk.param.horizon", "horizon", ("upper", "middle", "lower"), "comp_desk.param.vertical")
            _add_slider_row("comp_desk.param.fg_ratio", "fg_ratio", 0, 40)
        elif tmpl == "center":
            _add_choice_row("comp_desk.param.vertical", "vertical", ("upper", "middle", "lower"), "comp_desk.param.vertical")
            _add_choice_row("comp_desk.param.vignette", "vignette", VIGNETTE_KEYS, "comp_desk.param.vignette")
            _add_slider_row("comp_desk.param.fg_ratio", "fg_ratio", 0, 35)
        elif tmpl == "symmetry":
            _add_choice_row("comp_desk.param.sym_mode", "sym_mode", SYM_MODE_KEYS, "comp_desk.param.sym_mode")
            _add_slider_row("comp_desk.param.fg_ratio", "fg_ratio", 0, 35)
        elif tmpl == "foreground_frame":
            _add_choice_row("comp_desk.param.frame_shape", "frame_shape", FRAME_SHAPE_KEYS, "comp_desk.param.frame_shape")
            _add_choice_row("comp_desk.param.fg_blur", "fg_blur", FG_BLUR_KEYS, "comp_desk.param.fg_blur")
            _add_choice_row("comp_desk.param.anchor", "anchor", ("left_third", "center", "right_third"), "comp_desk.param.anchor")
            _add_slider_row("comp_desk.param.fg_ratio", "fg_ratio", 15, 55)
        elif tmpl == "over_shoulder":
            _add_choice_row("comp_desk.param.shoulder_side", "shoulder_side", ("left", "right"), "comp_desk.param.shoulder_side")
            _add_slider_row("comp_desk.param.fg_ratio", "fg_ratio", 18, 45)
        elif tmpl == "negative_space":
            _add_choice_row("comp_desk.param.space_side", "space_side", ("left", "right", "top"), "comp_desk.param.space_side")
            _add_slider_row("comp_desk.param.space_ratio", "space_ratio", 40, 75)
            _add_slider_row("comp_desk.param.fg_ratio", "fg_ratio", 0, 30)
        elif tmpl in ("low_angle", "high_angle"):
            _add_choice_row("comp_desk.param.tilt", "tilt", TILT_KEYS, "comp_desk.param.tilt")
            _add_choice_row("comp_desk.param.anchor", "anchor", ("left_third", "center", "right_third"), "comp_desk.param.anchor")
            _add_slider_row("comp_desk.param.fg_ratio", "fg_ratio", 0, 35)
        elif tmpl == "pov":
            _add_choice_row("comp_desk.param.pov_frame", "pov_frame", POV_FRAME_KEYS, "comp_desk.param.pov_frame")
            _add_choice_row("comp_desk.param.anchor", "anchor", ("left_third", "center", "right_third"), "comp_desk.param.anchor")
            _add_slider_row("comp_desk.param.fg_ratio", "fg_ratio", 0, 40)
        elif tmpl == "diagonal":
            _add_choice_row("comp_desk.param.diag_dir", "diag_dir", DIAG_DIR_KEYS, "comp_desk.param.diag_dir")
            _add_choice_row("comp_desk.param.anchor", "anchor", ("left_third", "center", "right_third"), "comp_desk.param.anchor")
            _add_slider_row("comp_desk.param.fg_ratio", "fg_ratio", 0, 35)

    def _sync_controls_from_spec(self) -> None:
        self._syncing_ui = True
        try:
            for ar_name, btn in self._ar_btns.items():
                btn.setChecked(self._spec["aspect_ratio"] == ar_name)
            self._guides_chk.setChecked(bool(self._spec.get("show_guides", True)))
            for tmpl, btn in self._tmpl_btns.items():
                btn.setChecked(self._spec["template"] == tmpl)
            self._rebuild_params_ui()
            chars = list(self._project.characters) if self._project is not None else []
            for skey, card in self._slot_cards.items():
                card.bind(self._spec["template"], self._spec["slots"][skey], chars)
            self._refresh_preview_and_summary()
        finally:
            self._syncing_ui = False

    def _refresh_preview_and_summary(self) -> None:
        self._viewfinder.set_state(self._spec, self._chars_map(), self._resolve_image_path)
        if self._project is not None:
            self._sum_text.setText(serialize_composition_for_ai(self._spec, self._project, lang=i18n.language))
        else:
            self._sum_text.setText("")

    def _set_aspect_ratio(self, ar: str) -> None:
        self._spec["aspect_ratio"] = ar
        for name, btn in self._ar_btns.items():
            btn.setChecked(name == ar)
        self._refresh_preview_and_summary()
        self._persist_spec()

    def _on_guides_toggled(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        self._spec["show_guides"] = bool(checked)
        self._refresh_preview_and_summary()
        self._persist_spec()

    def _set_template(self, tmpl: str) -> None:
        if self._spec["template"] == tmpl:
            self._tmpl_btns[tmpl].setChecked(True)
            return
        self._spec = switch_spec_template(self._spec, tmpl)
        self._sync_controls_from_spec()
        self._persist_spec()

    def _set_param(self, key: str, value: Any, rebuild: bool = True) -> None:
        if self._syncing_ui:
            return
        self._spec["params"][key] = value
        if rebuild:
            self._rebuild_params_ui()
        self._refresh_preview_and_summary()
        self._persist_spec()

    def _on_fg_auto_enable(self) -> None:
        if int(self._spec["params"].get("fg_ratio", 0)) <= 0:
            self._spec["params"]["fg_ratio"] = 18
            self._rebuild_params_ui()
            self._refresh_preview_and_summary()
            self._persist_spec()

    def _on_anchor_clicked(self, anchor_key: str) -> None:
        tmpl = self._spec["template"]
        if tmpl == "rule_of_thirds" and ":" in anchor_key:
            ax, vy = anchor_key.split(":", 1)
            self._spec["params"]["anchor"] = ax
            self._spec["params"]["vertical"] = vy
        elif tmpl == "center":
            self._spec["params"]["vertical"] = anchor_key
        elif tmpl in ("foreground_frame", "low_angle", "high_angle", "pov", "diagonal"):
            self._spec["params"]["anchor"] = anchor_key
        elif tmpl == "over_shoulder":
            self._spec["params"]["shoulder_side"] = anchor_key
        elif tmpl == "negative_space":
            self._spec["params"]["space_side"] = anchor_key
        self._rebuild_params_ui()
        self._refresh_preview_and_summary()
        self._persist_spec()

    def _on_slot_changed(self, slot_key: str, data: Dict[str, Any]) -> None:
        if self._syncing_ui:
            return
        self._spec["slots"][slot_key] = data
        self._refresh_preview_and_summary()
        self._persist_spec()

    def _on_export_png(self) -> None:
        default_name = f"composition_{self._spec['template']}.png"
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
            StyledMessageDialog.info(
                self,
                tr("comp_desk.export_title"),
                tr("comp_desk.export_done", path=path_str),
            )
        else:
            StyledMessageDialog.warning(
                self,
                tr("common.warning"),
                tr("comp_desk.export_failed"),
            )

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

    def showEvent(self, event) -> None:  # type: ignore[override]
        self._sync_close_icon(False)
        super().showEvent(event)

    def hideEvent(self, event) -> None:  # type: ignore[override]
        self._sync_close_icon(False)
        self.backdrop_focus_changed.emit(False)
        super().hideEvent(event)

    def eventFilter(self, watched, event) -> bool:  # type: ignore[override]
        etype = event.type()
        if watched is self and etype == QEvent.Type.WindowDeactivate:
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
            if etype == QEvent.Type.MouseButtonPress and isinstance(event, QMouseEvent):
                if event.button() == Qt.MouseButton.LeftButton:
                    self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                    return True
            elif etype == QEvent.Type.MouseMove and isinstance(event, QMouseEvent):
                if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
                    self.move(event.globalPosition().toPoint() - self._drag_offset)
                    return True
            elif etype == QEvent.Type.MouseButtonRelease:
                self._drag_offset = None
                return True
        return super().eventFilter(watched, event)

    def retranslate_ui(self, *_: object) -> None:
        self._refresh_header_title()
        self._autosave_badge.setText(tr("comp_desk.autosaved"))
        self._export_btn.setText(tr("comp_desk.export_png"))
        self._clear_btn.setText(tr("comp_desk.clear"))
        self._ar_lbl.setText(tr("comp_desk.aspect_label"))
        self._guides_chk.setText(tr("comp_desk.guides"))
        self._hint_lbl.setText(tr("comp_desk.hint_click_anchor"))
        self._sum_title.setText(tr("comp_desk.summary_title"))
        self._tmpl_title.setText(tr("comp_desk.templates_title"))
        self._params_title.setText(tr("comp_desk.params_title"))
        for tmpl, btn in self._tmpl_btns.items():
            btn.setText(tr(f"comp_desk.tmpl.{tmpl}"))
        for card in self._slot_cards.values():
            card.retranslate_ui()
        self._rebuild_params_ui()
        self._refresh_preview_and_summary()

    def apply_theme(self, *_: object) -> None:
        p = theme_manager.palette
        min_seg_h = theme_manager.scaled(24, 20)
        for btn in self.findChildren(QToolButton, "CompSegBtn"):
            btn.setMinimumHeight(min_seg_h)
        self._icon_lbl.setPixmap(get_icon("composition", p.comp_tag_text, 16, self).pixmap(QSize(16, 16)))
        hovered = self.isVisible() and self._close_btn.underMouse()
        self._sync_close_icon(hovered)
        for card in self._slot_cards.values():
            card._refresh_swatches()
            card._refresh_char_btn()
        self._refresh_preview_and_summary()

    def closeEvent(self, event) -> None:  # type: ignore[override]
        PersistentMenu.close_all()
        self._sync_close_icon(False)
        self._edited_blocks_this_session.clear()
        self.backdrop_focus_changed.emit(False)
        super().closeEvent(event)

    def dispose(self) -> None:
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
