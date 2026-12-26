"""Elevated floating scene group container widget wrapping scene header and child blocks."""

from __future__ import annotations

from typing import Dict, List, Optional

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.i18n import tr
from core.models import BlockType
from ui.icons import get_icon
from ui.theme import theme_manager
from ui.widgets.block_card import BlockCard
from ui.widgets.hover_button import HoverIconButton


class _SceneGroupCard(QFrame):
    """Elevated floating container card wrapping a scene header and all its child blocks."""

    collapse_toggled = Signal(str)
    add_in_scene_requested = Signal(str, str)  # (scene_block_id, block_type)
    blank_clicked = Signal()

    def __init__(
        self,
        scene_card: BlockCard,
        collapsed: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.scene_block_id = scene_card.block.id
        self.scene_card = scene_card
        self.child_cards: List[BlockCard] = []
        self._collapsed = not bool(collapsed)
        self._children_mounted = not bool(collapsed)
        self.needs_reflow = bool(collapsed)
        self._hovered = False
        self._scene_active = False
        self._dialogue_only = False

        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setObjectName("SceneGroupCard")
        self.setProperty("active", "false")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.header_frame = QFrame(self)
        self.header_frame.setObjectName("SceneGroupHeader")
        self.header_frame.setProperty("collapsed", "true" if collapsed else "false")
        self._header_layout = QHBoxLayout(self.header_frame)
        self._header_layout.setContentsMargins(8, 3, 10, 3)
        self._header_layout.setSpacing(4)

        self.collapse_btn = HoverIconButton(
            "chevron_right" if collapsed else "chevron_down",
            size=14,
            normal_color_attr="text_secondary",
            hover_color_attr="accent",
            parent=self.header_frame,
        )
        self.collapse_btn.clicked.connect(lambda: self.collapse_toggled.emit(self.scene_block_id))
        self._header_layout.addWidget(self.collapse_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self._header_layout.addWidget(self.scene_card, 1)

        self.count_lbl = QLabel(self.header_frame)
        self.count_lbl.setObjectName("SceneGroupCount")
        self.count_lbl.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._header_layout.addWidget(self.count_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        outer.addWidget(self.header_frame)

        self.body_widget = QWidget(self)
        self.body_widget.setObjectName("TransparentHost")
        self.body_layout = QVBoxLayout(self.body_widget)
        self.body_layout.setContentsMargins(12, 10, 12, 8)
        self.body_layout.setSpacing(8)

        self._cards_col = QVBoxLayout()
        self._cards_col.setContentsMargins(0, 0, 0, 0)
        self._cards_col.setSpacing(7)
        self.body_layout.addLayout(self._cards_col)

        self.empty_lbl = QLabel(self.body_widget)
        self.empty_lbl.setObjectName("SceneGroupEmpty")
        self.empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_lbl.setWordWrap(True)
        self.body_layout.addWidget(self.empty_lbl)

        # Quiet per-scene quick-add row (retained height avoids hover jitter)
        self.quick_add_bar = QFrame(self.body_widget)
        self.quick_add_bar.setObjectName("SceneQuickAddBar")
        qa_sp = self.quick_add_bar.sizePolicy()
        qa_sp.setRetainSizeWhenHidden(True)
        self.quick_add_bar.setSizePolicy(qa_sp)
        qa_lay = QHBoxLayout(self.quick_add_bar)
        qa_lay.setContentsMargins(2, 2, 2, 0)
        qa_lay.setSpacing(6)
        self._qa_specs = (
            ("dialogue", "editor.add_dialogue"),
            ("action", "editor.add_action"),
            ("camera", "editor.add_camera"),
            ("composition", "editor.add_composition"),
            ("body", "editor.add_body"),
        )
        self._qa_buttons: Dict[str, QToolButton] = {}
        for btype, _key in self._qa_specs:
            btn = QToolButton(self.quick_add_bar)
            btn.setObjectName("SceneQuickAddBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.clicked.connect(
                lambda _checked=False, t=btype: self.add_in_scene_requested.emit(self.scene_block_id, t)
            )
            qa_lay.addWidget(btn)
            self._qa_buttons[btype] = btn
        qa_lay.addStretch(1)
        self.body_layout.addWidget(self.quick_add_bar)

        outer.addWidget(self.body_widget)
        self.apply_scale()
        self.retranslate_ui()
        self.set_collapsed(collapsed)
        self._update_quick_add_visibility()

    @property
    def is_collapsed(self) -> bool:
        return self._collapsed

    def _update_quick_add_visibility(self) -> None:
        show = (
            (self._hovered or self._scene_active or len(self.child_cards) == 0)
            and not self._collapsed
            and not self._dialogue_only
        )
        self.quick_add_bar.setVisible(show)

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self._hovered = True
        self.scene_card.set_parent_hovered(True)
        self._update_quick_add_visibility()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hovered = False
        self.scene_card.set_parent_hovered(False)
        self._update_quick_add_visibility()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            hit = self.childAt(pos)
            # Only treat clicks directly on scene blank space as deselecting
            is_inside_card_or_qa = False
            w = hit
            while w is not None and w is not self:
                if isinstance(w, BlockCard) or w is self.quick_add_bar:
                    is_inside_card_or_qa = True
                    break
                w = w.parentWidget()
            if not is_inside_card_or_qa:
                self.blank_clicked.emit()
        super().mousePressEvent(event)

    def ensure_children_mounted(self) -> bool:
        """Mount deferred child cards into _cards_col on first expand (zero overhead while collapsed)."""
        if self._children_mounted:
            return False
        self._children_mounted = True
        self.body_widget.setUpdatesEnabled(False)
        try:
            for idx, card in enumerate(self.child_cards):
                cur = (
                    self._cards_col.itemAt(idx).widget()
                    if idx < self._cards_col.count()
                    else None
                )
                if cur is not card:
                    self._cards_col.insertWidget(idx, card)
        finally:
            self.body_widget.setUpdatesEnabled(True)
        return True

    def add_child_card(self, card: BlockCard) -> None:
        self.child_cards.append(card)
        if self._children_mounted:
            self._cards_col.addWidget(card)
        else:
            card.hide()

    def sync_children(self, target_cards: List[BlockCard]) -> None:
        """Incrementally align _cards_col with target_cards, deferring layout mount while collapsed."""
        if self._collapsed and not self._children_mounted:
            target_set = set(target_cards)
            for i in range(self._cards_col.count() - 1, -1, -1):
                item = self._cards_col.itemAt(i)
                w = item.widget() if item is not None else None
                if w is not None and w not in target_set:
                    self._cards_col.removeWidget(w)
            for card in target_cards:
                if card.isVisible():
                    card.hide()
            self.child_cards = list(target_cards)
            self.needs_reflow = True
            return
        if self.child_cards == target_cards and self._children_mounted:
            return
        self._children_mounted = True
        target_set = set(target_cards)
        for i in range(self._cards_col.count() - 1, -1, -1):
            item = self._cards_col.itemAt(i)
            w = item.widget() if item is not None else None
            if w is not None and w not in target_set:
                self._cards_col.removeWidget(w)
        for idx, card in enumerate(target_cards):
            cur = self._cards_col.itemAt(idx).widget() if idx < self._cards_col.count() else None
            if cur is card:
                continue
            self._cards_col.insertWidget(idx, card)
        self.child_cards = list(target_cards)

    def detach_all_cards(self, target_parent: QWidget) -> None:
        self._header_layout.removeWidget(self.scene_card)
        self.scene_card.set_parent_hovered(False)
        self.scene_card.setParent(target_parent)
        for child in self.child_cards:
            self._cards_col.removeWidget(child)
            child.setParent(target_parent)
        self.child_cards.clear()
        self._children_mounted = False

    def set_collapsed(self, collapsed: bool) -> None:
        collapsed = bool(collapsed)
        if not collapsed:
            self.ensure_children_mounted()
        if self._collapsed == collapsed:
            return
        self._collapsed = collapsed
        self.collapse_btn.set_icon_name("chevron_right" if self._collapsed else "chevron_down")
        self.collapse_btn.setToolTip(
            tr("scene.expand_tip") if self._collapsed else tr("scene.collapse_tip")
        )
        self.header_frame.setProperty("collapsed", "true" if self._collapsed else "false")
        self.header_frame.style().unpolish(self.header_frame)
        self.header_frame.style().polish(self.header_frame)
        self.body_widget.setVisible(not self._collapsed)
        self._update_quick_add_visibility()

    def set_active_highlight(self, active: bool) -> None:
        self._scene_active = bool(active)
        val = "true" if self._scene_active else "false"
        if self.property("active") != val:
            self.setProperty("active", val)
            self.style().unpolish(self)
            self.style().polish(self)
        self._update_quick_add_visibility()

    def update_meta(
        self,
        visible_count: int,
        total_count: int,
        dialogue_only: bool,
        shot_count: int = 0,
        total_duration_sec: float = 0.0,
    ) -> None:
        self._dialogue_only = dialogue_only
        shown = visible_count if dialogue_only else total_count
        if total_duration_sec > 0.0 and not dialogue_only:
            dur_txt = (
                f"{int(round(total_duration_sec))}s"
                if abs(total_duration_sec - round(total_duration_sec)) < 1e-4
                else f"{total_duration_sec:.1f}s"
            )
            self.count_lbl.setText(
                tr("scene.block_count_dur", count=shown, shots=shot_count, dur=dur_txt)
            )
        else:
            self.count_lbl.setText(tr("scene.block_count", count=shown))
        self.empty_lbl.setVisible(total_count == 0 and not dialogue_only and not self._collapsed)
        self._update_quick_add_visibility()

    def apply_scale(self) -> None:
        s = theme_manager.scaled
        self._header_layout.setContentsMargins(s(8, 5), s(3, 2), s(10, 6), s(3, 2))
        self._header_layout.setSpacing(s(4, 2))
        self.body_layout.setContentsMargins(s(12, 8), s(10, 6), s(12, 8), s(6, 4))
        self.body_layout.setSpacing(s(6, 4))
        self._cards_col.setSpacing(s(7, 5))

    def retranslate_ui(self) -> None:
        self.empty_lbl.setText(tr("scene.empty_hint"))
        self.collapse_btn.setToolTip(
            tr("scene.expand_tip") if self._collapsed else tr("scene.collapse_tip")
        )
        self.count_lbl.setText(tr("scene.block_count", count=len(self.child_cards)))
        for btype, key in self._qa_specs:
            self._qa_buttons[btype].setText(f"+ {tr(key)}")

    def dispose(self) -> None:
        self.collapse_btn.dispose()
