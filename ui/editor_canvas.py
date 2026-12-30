"""Compact AI-workbench / document-flow canvas with asset strip, inline pills, Find bar & @ / popups."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPropertyAnimation, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
    QKeyEvent,
    QMouseEvent,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.exporter import block_references_character
from core.i18n import i18n, tr
from core.models import VALID_BLOCK_TYPES, BlockType, CharacterAsset, ScriptBlock, ScriptProject
from ui.theme import theme_manager
from ui.widgets.block_card import BLOCK_DRAG_MIME, BlockCard
from ui.widgets.custom_dialogs import StyledChoiceDialog
from ui.widgets.editor_chrome import (
    _AddBlockBar,
    _AssetStrip,
    _AssetThumbButton,
    _FloatingScrollNav,
    _SceneJumpOverlay,
    _SceneJumpRow,
)
from ui.widgets.find_replace_bar import (
    FindReplaceBar,
    composition_spec_uses_char,
    find_pill_matches_by_char_id,
    find_text_and_pill_matches,
    find_text_matches_safe,
    replace_char_in_composition_spec,
    replace_spans_in_raw,
    resolve_replacement_for_text_mode,
)
from ui.widgets.persistent_popup import PersistentOverlay
from ui.widgets.popup_menu import BlockTypePopup, CharacterMentionPopup
from ui.widgets.scene_group_card import _SceneGroupCard

_CMD_TRIGGERS = ("/", "、")
_MENTION_TRIGGERS = ("@", "＠")

__all__ = [
    "EditorCanvas",
    "FindReplaceBar",
    "_AddBlockBar",
    "_AssetStrip",
    "_AssetThumbButton",
    "_FloatingScrollNav",
    "_SceneGroupCard",
    "_SceneJumpOverlay",
    "_SceneJumpRow",
]


class EditorCanvas(QWidget):
    """Sticky-header document-flow canvas with top asset strip, add bar, and smooth scroll."""

    MAX_READING_WIDTH = 980
    SIDE_MARGIN = 14
    BOTTOM_PADDING = 140
    REFLOW_DEBOUNCE_MS = 40

    project_modified = Signal()
    before_structural_change = Signal()
    typing_activity = Signal(str, str)
    undo_requested = Signal()
    redo_requested = Signal()
    active_block_changed = Signal(object)
    clear_filters_requested = Signal()
    import_images_requested = Signal()
    composition_edit_requested = Signal(str)

    def __init__(
        self,
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("EditorCanvasRoot")

        self._resolve_image_path = resolve_image_path
        self._project: Optional[ScriptProject] = None
        self._cards: List[BlockCard] = []
        self._cards_by_id: Dict[str, BlockCard] = {}
        self._scene_groups: List[_SceneGroupCard] = []
        self._collapsed_scenes: set[str] = set()
        self._active_block_id: Optional[str] = None
        self._dialogue_only = False
        self._focused_char_id: Optional[str] = None
        self._auto_alternate_speaker = True
        self._last_reflow_width = -1
        self._popup_block_id: Optional[str] = None
        self._popup_mode: str = ""  # "command" | "mention"
        self._popup_trigger_start: int = 0
        self._popup_trigger_end: int = 0
        self._suppress_triggers = False
        self._search_matches: List[Tuple[str, str, int, int]] = []
        self._search_index: int = -1

        self._reflow_timer = QTimer(self)
        self._reflow_timer.setSingleShot(True)
        self._reflow_timer.setInterval(self.REFLOW_DEBOUNCE_MS)
        self._reflow_timer.timeout.connect(self._perform_reflow)

        self.mention_popup = CharacterMentionPopup(self)
        self.mention_popup.character_selected.connect(self._apply_mention_character)
        self.mention_popup.dismiss_requested.connect(self._on_mention_popup_dismissed)
        self.command_popup = BlockTypePopup(self)
        self.command_popup.type_selected.connect(self._apply_command_type)

        self._build_ui()
        self._scroll_anim = QPropertyAnimation(self._scroll.verticalScrollBar(), b"value", self)
        self._scroll_anim.setDuration(220)
        self._scroll_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self.viewport().installEventFilter(self)
        self._host.installEventFilter(self)
        self._flow_container.installEventFilter(self)
        self._flow_container.setAcceptDrops(True)

        i18n.language_changed.connect(self.retranslate_ui)
        theme_manager.theme_changed.connect(self.apply_theme)
        theme_manager.scale_changed.connect(self._on_scale_changed)

    def viewport(self) -> QWidget:
        return self._scroll.viewport()

    def verticalScrollBar(self):
        return self._scroll.verticalScrollBar()

    def ensureWidgetVisible(self, childWidget: QWidget, xmargin: int = 50, ymargin: int = 50) -> None:
        self._scroll.ensureWidgetVisible(childWidget, xmargin, ymargin)

    def smooth_scroll_to(self, target_val: int) -> None:
        vbar = self._scroll.verticalScrollBar()
        clamped = max(vbar.minimum(), min(vbar.maximum(), int(target_val)))
        if vbar.value() == clamped:
            return
        self._scroll_anim.stop()
        self._scroll_anim.setStartValue(vbar.value())
        self._scroll_anim.setEndValue(clamped)
        self._scroll_anim.start()

    def scroll_to_top(self) -> None:
        self.smooth_scroll_to(0)

    def scroll_to_bottom(self) -> None:
        self.smooth_scroll_to(self._scroll.verticalScrollBar().maximum())

    def _build_ui(self) -> None:
        outer_root = QVBoxLayout(self)
        outer_root.setContentsMargins(0, 0, 0, 0)
        outer_root.setSpacing(0)

        # Sticky top header holding Asset Strip + Add Block Bar + Top/Bottom jump buttons
        self._sticky_header = QFrame(self)
        self._sticky_header.setObjectName("EditorStickyHeader")
        self._sticky_header.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._sticky_header.setMinimumWidth(260)
        sh_outer = QHBoxLayout(self._sticky_header)
        sh_outer.setContentsMargins(self.SIDE_MARGIN, 8, self.SIDE_MARGIN, 6)
        sh_outer.setSpacing(0)
        sh_outer.addStretch(1)

        self._sticky_inner = QWidget(self._sticky_header)
        self._sticky_inner.setObjectName("TransparentHost")
        self._sticky_inner.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._sticky_inner.setMinimumWidth(0)
        self._sticky_inner.setMaximumWidth(self.MAX_READING_WIDTH)
        sticky_col = QVBoxLayout(self._sticky_inner)
        sticky_col.setContentsMargins(0, 0, 0, 0)
        sticky_col.setSpacing(4)

        self._asset_strip = _AssetStrip(self._resolve_image_path, self._sticky_inner)
        self._asset_strip.asset_clicked.connect(self.insert_inline_reference)
        self._asset_strip.add_clicked.connect(self.import_images_requested.emit)
        sticky_col.addWidget(self._asset_strip)

        self._add_bar = _AddBlockBar(self._sticky_inner)
        self._add_bar.add_requested.connect(self._on_add_bar_clicked)
        sticky_col.addWidget(self._add_bar)

        sh_outer.addWidget(self._sticky_inner, 0)
        sh_outer.addStretch(1)
        outer_root.addWidget(self._sticky_header)

        # Collapsible Find & Replace bar (Ctrl+F / Ctrl+H)
        self._find_bar = FindReplaceBar(self)
        self._find_bar.mode_changed.connect(self._on_find_mode_changed)
        self._find_bar.query_changed.connect(self._on_find_query_changed)
        self._find_bar.char_query_changed.connect(self._on_find_char_query_changed)
        self._find_bar.find_next_requested.connect(self.find_next_match)
        self._find_bar.find_prev_requested.connect(self.find_prev_match)
        self._find_bar.replace_one_requested.connect(self.replace_current_match)
        self._find_bar.replace_all_requested.connect(self.replace_all_matches)
        self._find_bar.char_replace_one_requested.connect(self.replace_current_char_match)
        self._find_bar.char_replace_all_requested.connect(self.replace_all_char_matches)
        self._find_bar.closed.connect(self._on_find_bar_closed)
        outer_root.addWidget(self._find_bar)

        # Scrollable script flow below sticky header
        self._scroll = QScrollArea(self)
        self._scroll.setObjectName("EditorScrollArea")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        self._host = QWidget(self._scroll)
        self._host.setObjectName("EditorViewportHost")
        host_layout = QHBoxLayout(self._host)
        host_layout.setContentsMargins(
            self.SIDE_MARGIN, 10, self.SIDE_MARGIN, self.BOTTOM_PADDING
        )
        host_layout.setSpacing(0)
        host_layout.addStretch(1)

        self._flow_container = QWidget(self._host)
        self._flow_container.setObjectName("EditorFlowContainer")
        self._flow_container.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred
        )

        self._flow_layout = QVBoxLayout(self._flow_container)
        self._flow_layout.setContentsMargins(0, 0, 0, 0)
        self._flow_layout.setSpacing(6)

        # Active filter banner
        self._filter_banner = QFrame(self._flow_container)
        self._filter_banner.setObjectName("FilterBanner")
        banner_layout = QHBoxLayout(self._filter_banner)
        banner_layout.setContentsMargins(10, 5, 6, 5)
        banner_layout.setSpacing(8)
        self._filter_banner_label = QLabel(self._filter_banner)
        self._filter_banner_label.setObjectName("FilterBannerLabel")
        self._filter_clear_btn = QPushButton(self._filter_banner)
        self._filter_clear_btn.setObjectName("FilterClearBtn")
        self._filter_clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._filter_clear_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._filter_clear_btn.clicked.connect(self.clear_filters_requested.emit)
        banner_layout.addWidget(self._filter_banner_label, 1)
        banner_layout.addWidget(self._filter_clear_btn)
        self._filter_banner.hide()
        self._flow_layout.addWidget(self._filter_banner)

        # Pre-scene container (holds blocks created before the first S01 scene block)
        self._pre_scene_host = QWidget(self._flow_container)
        self._pre_scene_host.setObjectName("TransparentHost")
        self._pre_scene_layout = QVBoxLayout(self._pre_scene_host)
        self._pre_scene_layout.setContentsMargins(0, 0, 0, 0)
        self._pre_scene_layout.setSpacing(4)
        self._pre_scene_host.hide()
        self._flow_layout.addWidget(self._pre_scene_host)

        # Floating scene group cards container
        self._scene_groups_layout = QVBoxLayout()
        self._scene_groups_layout.setContentsMargins(0, 0, 0, 0)
        self._scene_groups_layout.setSpacing(14)
        self._flow_layout.addLayout(self._scene_groups_layout)

        # Empty-state box (padding on layout margins, NOT QLabel QSS, so wordWrap height is exact)
        self._empty_box = QWidget(self._flow_container)
        empty_layout = QVBoxLayout(self._empty_box)
        empty_layout.setContentsMargins(16, 42, 16, 28)
        empty_layout.setSpacing(10)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._empty_hint = QLabel(self._empty_box)
        self._empty_hint.setObjectName("EditorEmptyHint")
        self._empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_hint.setWordWrap(True)
        self._empty_hint.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        empty_layout.addWidget(self._empty_hint)

        self._flow_layout.addWidget(self._empty_box)

        self._flow_layout.addStretch(1)

        self._drop_indicator = QFrame(self._flow_container)
        self._drop_indicator.setObjectName("DropIndicatorLine")
        self._drop_indicator.setFixedHeight(2)
        self._drop_indicator.hide()

        host_layout.addWidget(self._flow_container, 0, Qt.AlignmentFlag.AlignTop)
        host_layout.addStretch(1)

        self._scroll.setWidget(self._host)
        outer_root.addWidget(self._scroll, 1)

        self._floating_scroll_nav = _FloatingScrollNav(self._scroll.viewport())
        self._floating_scroll_nav.scene_jump_requested.connect(self._show_scene_jump_overlay)
        self._floating_scroll_nav.toggle_collapse_all_requested.connect(self.toggle_all_scenes_collapsed)
        self._floating_scroll_nav.scroll_top_requested.connect(self.scroll_to_top)
        self._floating_scroll_nav.scroll_bottom_requested.connect(self.scroll_to_bottom)
        self._active_scene_jump_overlay: Optional[_SceneJumpOverlay] = None
        vbar = self._scroll.verticalScrollBar()
        vbar.valueChanged.connect(lambda *_: self._update_floating_scroll_nav())
        vbar.rangeChanged.connect(lambda *_: self._update_floating_scroll_nav())
        self.retranslate_ui()

    def _all_scenes_collapsed(self) -> bool:
        if not self._scene_groups:
            return False
        return all(g.scene_block_id in self._collapsed_scenes for g in self._scene_groups)

    def _update_floating_scroll_nav(self) -> None:
        if not hasattr(self, "_floating_scroll_nav"):
            return
        vbar = self._scroll.verticalScrollBar()
        scene_count = 0 if self._dialogue_only else len(self._scene_groups)
        self._floating_scroll_nav.update_state(
            vbar.value(),
            vbar.maximum(),
            scene_count=scene_count,
            all_collapsed=self._all_scenes_collapsed(),
        )
        self._floating_scroll_nav.reposition(self._scroll.viewport().size())

    def _collect_scene_jump_items(self) -> List[Tuple[str, str, str, str, int, bool, bool]]:
        items: List[Tuple[str, str, str, str, int, bool, bool]] = []
        aid = self._active_block_id
        for idx, grp in enumerate(self._scene_groups, start=1):
            blk = grp.scene_card.block
            is_active = bool(
                aid and (aid == grp.scene_block_id or any(c.block.id == aid for c in grp.child_cards))
            )
            items.append(
                (
                    grp.scene_block_id,
                    f"S{idx:02d}",
                    blk.scene_location or "",
                    blk.scene_time or "",
                    len(grp.child_cards),
                    is_active,
                    grp.scene_block_id in self._collapsed_scenes,
                )
            )
        return items

    def _show_scene_jump_overlay(self) -> None:
        anchor = self._floating_scroll_nav.toc_btn
        if PersistentOverlay.is_open_for(anchor):
            PersistentOverlay.close_all()
            return
        if PersistentOverlay.was_just_toggled_closed(anchor):
            return
        PersistentOverlay.close_all()
        items = self._collect_scene_jump_items()
        if not items:
            return
        ov = _SceneJumpOverlay(self.window(), anchor)
        ov.scene_selected.connect(self.jump_to_scene)
        ov.toggle_collapse_all_requested.connect(self._on_jump_overlay_toggle_all)
        self._active_scene_jump_overlay = ov
        ov.populate(items, self._all_scenes_collapsed(), anchor)
        if len(items) >= 5:
            ov.search_edit.setFocus(Qt.FocusReason.PopupFocusReason)

    def _on_jump_overlay_toggle_all(self) -> None:
        self.toggle_all_scenes_collapsed()
        ov = self._active_scene_jump_overlay
        if ov is not None:
            try:
                if ov.isVisible():
                    ov.populate(
                        self._collect_scene_jump_items(),
                        self._all_scenes_collapsed(),
                        self._floating_scroll_nav.toc_btn,
                    )
            except RuntimeError:
                self._active_scene_jump_overlay = None

    def toggle_all_scenes_collapsed(self) -> bool:
        """Toggle collapsing/expanding all scene group cards; returns new all_collapsed state."""
        scene_ids = [g.scene_block_id for g in self._scene_groups]
        if not scene_ids:
            return False
        if all(sid in self._collapsed_scenes for sid in scene_ids):
            self._collapsed_scenes.clear()
            all_collapsed = False
        else:
            self._collapsed_scenes.update(scene_ids)
            all_collapsed = True
        self.apply_view_filters()
        self._update_floating_scroll_nav()
        return all_collapsed

    def jump_to_scene(self, scene_block_id: str) -> bool:
        """Auto-expand if collapsed, highlight active, and smooth-scroll to a scene group card."""
        grp = next((g for g in self._scene_groups if g.scene_block_id == scene_block_id), None)
        if grp is None:
            return False
        if scene_block_id in self._collapsed_scenes:
            self._collapsed_scenes.discard(scene_block_id)
            self.apply_view_filters()
        self.set_active_block(scene_block_id)

        def _scroll_now() -> None:
            target_y = grp.mapTo(self._host, QPoint(0, 0)).y() - theme_manager.scaled(12, 8)
            self.smooth_scroll_to(max(0, target_y))

        QTimer.singleShot(0, _scroll_now)
        return True

    def scroll_to_block(self, block_id: str) -> bool:
        """Auto-expand owning scene if collapsed, select block, and smooth-scroll into view."""
        card = self._cards_by_id.get(block_id)
        if card is None:
            return False
        for grp in self._scene_groups:
            if any(c.block.id == block_id for c in grp.child_cards):
                if grp.scene_block_id in self._collapsed_scenes:
                    self._collapsed_scenes.discard(grp.scene_block_id)
                    self.apply_view_filters()
                break
        self.set_active_block(block_id)

        def _scroll_now() -> None:
            if block_id not in self._cards_by_id:
                return
            c = self._cards_by_id[block_id]
            target_y = c.mapTo(self._host, QPoint(0, 0)).y() - theme_manager.scaled(36, 24)
            self.smooth_scroll_to(max(0, target_y))

        QTimer.singleShot(0, _scroll_now)
        return True

    def _characters_provider(self) -> List[CharacterAsset]:
        if self._project is None:
            return []
        return self._project.characters

    def hide_popups(self) -> None:
        self.mention_popup.hide()
        self.command_popup.hide()
        self._popup_block_id = None
        self._popup_mode = ""
        self._popup_trigger_start = 0
        self._popup_trigger_end = 0

    def _active_popup(self):
        if self.command_popup.isVisible():
            return self.command_popup
        if self.mention_popup.isVisible():
            return self.mention_popup
        return None

    def _handle_popup_key(self, event: QKeyEvent) -> bool:
        popup = self._active_popup()
        if popup is None:
            return False
        key = event.key()
        if key == Qt.Key.Key_Up:
            popup.move_selection(-1)
            return True
        if key == Qt.Key.Key_Down:
            popup.move_selection(1)
            return True
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Tab):
            if popup.confirm_selection():
                return True
            self.hide_popups()
            return True
        if key == Qt.Key.Key_Escape:
            self.hide_popups()
            return True
        return False

    def _on_mention_popup_dismissed(self) -> None:
        block_id = self._popup_block_id
        self.hide_popups()
        if block_id and block_id in self._cards_by_id:
            card = self._cards_by_id[block_id]
            if card.text_edit is not None:
                card.text_edit.setFocus(Qt.FocusReason.OtherFocusReason)

    def _evaluate_text_triggers(self, block_id: str) -> None:
        if self._suppress_triggers or self._project is None:
            return
        card = self._cards_by_id.get(block_id)
        if card is None or card.text_edit is None or not card.text_edit.hasFocus():
            return

        text = card.text_edit.toPlainText()
        cursor_pos = card.text_edit.textCursor().position()
        before = text[:cursor_pos]

        # 1. Leading / or Chinese IME 、 at index 0 -> block type command popup
        if (
            before
            and before[0] in _CMD_TRIGGERS
            and "\n" not in before
            and " " not in before
            and "\ufffc" not in before
            and len(before) <= 16
        ):
            self._popup_block_id = block_id
            self._popup_mode = "command"
            self._popup_trigger_start = 0
            self._popup_trigger_end = cursor_pos
            self.mention_popup.hide()
            self.command_popup.update_items(before[1:])
            self.command_popup.show_at_rect(card.text_edit.cursor_global_rect())
            return

        # 2. Anywhere in line: @ or full-width ＠ -> asset inline pill (or speaker on empty dialogue)
        line_start = before.rfind("\n") + 1
        line_before = before[line_start:]
        at_idx = max(line_before.rfind("@"), line_before.rfind("＠"))
        if at_idx >= 0:
            query = line_before[at_idx + 1 :]
            if (
                "\ufffc" not in query
                and " " not in query
                and "\t" not in query
                and len(query) <= 24
            ):
                was_open = self.mention_popup.isVisible() and self._popup_block_id == block_id
                full_len = max(0, card.text_edit.document().characterCount() - 1)
                is_empty_dialogue_start = (
                    card.block.type == "dialogue"
                    and (line_start + at_idx) == 0
                    and cursor_pos == full_len
                )
                self._popup_block_id = block_id
                self._popup_mode = "mention"
                self._popup_trigger_start = line_start + at_idx
                self._popup_trigger_end = cursor_pos
                self.command_popup.hide()
                self.mention_popup.update_items(
                    self._project.characters,
                    query,
                    self._resolve_image_path,
                    categories=self._project.all_asset_categories(),
                    characters_only=is_empty_dialogue_start,
                    reset_category=(not was_open),
                )
                self.mention_popup.show_at_rect(card.text_edit.cursor_global_rect())
                return

        self.hide_popups()

    def _apply_mention_character(self, char_id: str) -> None:
        block_id = self._popup_block_id
        t_start = self._popup_trigger_start
        t_end = self._popup_trigger_end
        self.hide_popups()
        if not block_id or self._project is None:
            return
        card = self._cards_by_id.get(block_id)
        char = self._project.get_character(char_id)
        if card is None or char is None or card.text_edit is None:
            return

        self.before_structural_change.emit()
        self._suppress_triggers = True
        try:
            edit = card.text_edit
            full_len = max(0, edit.document().characterCount() - 1)
            is_empty_dialogue_start = (
                card.block.type == "dialogue"
                and t_start == 0
                and t_end == full_len
            )
            cursor = edit.textCursor()
            cursor.beginEditBlock()
            cursor.setPosition(max(0, min(t_start, full_len)))
            cursor.setPosition(max(0, min(t_end, full_len)), QTextCursor.MoveMode.KeepAnchor)
            cursor.removeSelectedText()
            cursor.endEditBlock()
            edit.setTextCursor(cursor)

            if is_empty_dialogue_start:
                card.block.character_id = char_id
                card.refresh_character_display()
            else:
                # Insert crisp inline [avatar + name] pill right where @query was!
                card.insert_inline_pill(char)

            card.block.content = edit.get_tokenized_text()
            edit.setFocus(Qt.FocusReason.OtherFocusReason)
            edit.recalculate_height()
        finally:
            self._suppress_triggers = False
        self.apply_view_filters()
        self.project_modified.emit()

    def _apply_command_type(self, new_type: str) -> None:
        block_id = self._popup_block_id
        t_start = self._popup_trigger_start
        t_end = self._popup_trigger_end
        self.hide_popups()
        if not block_id or self._project is None:
            return
        card = self._cards_by_id.get(block_id)
        if card is None:
            return

        self.before_structural_change.emit()
        self._suppress_triggers = True
        try:
            if card.text_edit is not None:
                edit = card.text_edit
                full_len = max(0, edit.document().characterCount() - 1)
                cursor = edit.textCursor()
                cursor.setPosition(max(0, min(t_start, full_len)))
                cursor.setPosition(max(0, min(t_end, full_len)), QTextCursor.MoveMode.KeepAnchor)
                cursor.removeSelectedText()
                edit.setTextCursor(cursor)
                remaining = edit.get_tokenized_text()
            else:
                remaining = ""

            card.block.content = remaining
            if card.block.type == new_type:
                card.focus_primary_input(cursor_at_end=False)
            else:
                self._change_block_type_internal(block_id, new_type, record_history=False)
                new_card = self._cards_by_id.get(block_id)
                if new_card is not None:
                    if new_card.block.type != "scene":
                        new_card.set_text_content_silent(remaining, 0)
                    new_card.focus_primary_input(cursor_at_end=False)
        finally:
            self._suppress_triggers = False
        self.project_modified.emit()

    def insert_inline_reference(self, char_id: str) -> None:
        """Insert an inline [avatar + name] pill at cursor (creating a body block if needed)."""
        if self._project is None:
            return
        char = self._project.get_character(char_id)
        if char is None:
            return

        target_card: Optional[BlockCard] = None
        if self._active_block_id and self._active_block_id in self._cards_by_id:
            cand = self._cards_by_id[self._active_block_id]
            if cand.text_edit is not None:
                target_card = cand
        if target_card is None:
            for card in reversed(self._cards):
                if card.text_edit is not None:
                    target_card = card
                    break
        if target_card is None:
            new_blk = self.add_block("body", focus=True, record_history=True)
            if new_blk is None:
                return
            target_card = self._cards_by_id.get(new_blk.id)
        if target_card is None or target_card.text_edit is None:
            return

        self.before_structural_change.emit()
        self._suppress_triggers = True
        try:
            self.set_active_block(target_card.block.id)
            target_card.insert_inline_pill(char)
            target_card.block.content = target_card.text_edit.get_tokenized_text()
            target_card.text_edit.setFocus(Qt.FocusReason.OtherFocusReason)
            target_card.recalculate_height()
            self.ensureWidgetVisible(target_card, 0, 32)
        finally:
            self._suppress_triggers = False
        self.apply_view_filters()
        self.project_modified.emit()

    def _refresh_add_bar_hint(self) -> None:
        if not hasattr(self, "_add_bar"):
            return
        if self._active_block_id:
            idx = next(
                (i for i, c in enumerate(self._cards) if c.block.id == self._active_block_id),
                -1,
            )
            if idx >= 0:
                self._add_bar.set_insert_target(idx + 1)
                return
        self._add_bar.set_insert_target(None)

    def clear_editing_focus(self) -> None:
        """Exit editing mode: dismiss popups, blur active input, and clear block selection."""
        self.hide_popups()
        if self._active_block_id and self._active_block_id in self._cards_by_id:
            self._cards_by_id[self._active_block_id].clear_text_selection()
        fw = QApplication.focusWidget()
        if fw is not None and (fw is self or self.isAncestorOf(fw)):
            fw.clearFocus()
        self.set_active_block(None)

    def _on_card_escape(self) -> None:
        if self._active_popup() is not None:
            self.hide_popups()
        else:
            self.clear_editing_focus()

    def _on_add_bar_clicked(self, block_type: str) -> None:
        anchor_id: Optional[str] = None
        default_char_id: Optional[str] = None
        if self._active_block_id and self._project is not None:
            active_idx = next(
                (i for i, b in enumerate(self._project.blocks) if b.id == self._active_block_id),
                -1,
            )
            if active_idx >= 0:
                anchor_id = self._active_block_id
                if block_type == "dialogue" and self._project.characters:
                    default_char_id = self._pick_next_dialogue_character(active_idx)
        if block_type == "dialogue" and default_char_id is None and self._project:
            speakers = self._project.speaking_characters()
            if speakers:
                default_char_id = speakers[0].id
        self.add_block(
            block_type=block_type,  # type: ignore[arg-type]
            character_id=default_char_id,
            after_block_id=anchor_id,
            focus=True,
        )

    def _on_add_in_scene(self, scene_block_id: str, block_type: str) -> None:
        if self._project is None:
            return
        scene_idx = next(
            (i for i, b in enumerate(self._project.blocks) if b.id == scene_block_id),
            -1,
        )
        if scene_idx < 0:
            return
        # Collect all blocks belonging to this scene (header + child blocks until next scene)
        scene_member_indices: Dict[str, int] = {scene_block_id: scene_idx}
        last_id = scene_block_id
        last_idx = scene_idx
        for i in range(scene_idx + 1, len(self._project.blocks)):
            blk = self._project.blocks[i]
            if blk.type == "scene":
                break
            scene_member_indices[blk.id] = i
            last_id = blk.id
            last_idx = i

        # Insert directly below the currently selected row if it belongs to this scene
        if self._active_block_id and self._active_block_id in scene_member_indices:
            anchor_id = self._active_block_id
            anchor_idx = scene_member_indices[self._active_block_id]
        else:
            anchor_id = last_id
            anchor_idx = last_idx

        default_char_id: Optional[str] = None
        if block_type == "dialogue" and self._project.characters:
            default_char_id = self._pick_next_dialogue_character(anchor_idx)
        self.add_block(
            block_type=block_type,  # type: ignore[arg-type]
            character_id=default_char_id,
            after_block_id=anchor_id,
            focus=True,
        )

    def _pick_next_dialogue_character(self, current_idx: int) -> Optional[str]:
        if self._project is None:
            return None
        chars = self._project.speaking_characters()
        if not chars:
            return None
        char_ids = [c.id for c in chars]
        cur_block = self._project.blocks[current_idx] if 0 <= current_idx < len(self._project.blocks) else None
        cur_speaker = cur_block.character_id if cur_block and cur_block.type == "dialogue" else None

        if not self._auto_alternate_speaker:
            return cur_speaker if cur_speaker in char_ids else char_ids[0]

        for i in range(current_idx - 1, -1, -1):
            b = self._project.blocks[i]
            if b.type == "scene":
                break
            if b.type == "dialogue" and b.character_id in char_ids and b.character_id != cur_speaker:
                return b.character_id

        if cur_speaker in char_ids and len(char_ids) >= 2:
            return char_ids[(char_ids.index(cur_speaker) + 1) % len(char_ids)]
        return cur_speaker if cur_speaker in char_ids else char_ids[0]

    def _on_card_new_block(self, block_id: str) -> None:
        """Triggered explicitly by Ctrl+Enter (never by plain Enter!)."""
        if self._project is None:
            return
        idx = next((i for i, b in enumerate(self._project.blocks) if b.id == block_id), -1)
        if idx < 0:
            return
        cur_block = self._project.blocks[idx]
        next_type: BlockType = "body" if cur_block.type == "scene" else cur_block.type
        next_char_id = (
            self._pick_next_dialogue_character(idx) if next_type == "dialogue" else None
        )
        self.add_block(
            block_type=next_type,
            character_id=next_char_id,
            after_block_id=block_id,
            focus=True,
        )

    def _on_card_tab_cycle(self, block_id: str, reverse: bool) -> None:
        card = self._cards_by_id.get(block_id)
        if card is None or not card.is_empty():
            return
        cur_idx = VALID_BLOCK_TYPES.index(card.block.type)
        step = -1 if reverse else 1
        next_type = VALID_BLOCK_TYPES[(cur_idx + step) % len(VALID_BLOCK_TYPES)]
        self.change_block_type(block_id, next_type)

    def _on_card_backspace_empty(self, block_id: str) -> None:
        card = self._cards_by_id.get(block_id)
        if card is None or not card.is_empty():
            return
        self._on_delete_block_requested(block_id)

    def _navigate_adjacent(self, block_id: str, delta: int) -> None:
        idx = next((i for i, c in enumerate(self._cards) if c.block.id == block_id), -1)
        if idx < 0:
            return
        target_idx = idx + delta
        if target_idx < 0 or target_idx >= len(self._cards):
            return
        target_card = self._cards[target_idx]
        self.set_active_block(target_card.block.id)
        target_card.focus_primary_input(cursor_at_end=(delta < 0))
        self.ensureWidgetVisible(target_card, 0, 32)

    def eventFilter(self, watched, event) -> bool:  # type: ignore[override]
        etype = event.type()
        if watched is self.viewport() and etype == QEvent.Type.Resize:
            self._update_flow_width()
            self._update_floating_scroll_nav()
            self.hide_popups()
        elif watched in (self.viewport(), self._host, self._flow_container) and etype == QEvent.Type.MouseButtonPress:
            if isinstance(event, QMouseEvent) and event.button() == Qt.MouseButton.LeftButton:
                # Only exit edit focus when clicking directly on blank canvas/container space
                child = watched.childAt(event.position().toPoint()) if isinstance(watched, QWidget) else None
                if child is None or child in (self._host, self._flow_container, self._empty_box, self._empty_hint):
                    self.clear_editing_focus()
        if watched is self._flow_container:
            if etype == QEvent.Type.DragEnter and isinstance(event, QDragEnterEvent):
                if event.mimeData().hasFormat(BLOCK_DRAG_MIME):
                    event.acceptProposedAction()
                    return True
            elif etype == QEvent.Type.DragMove and isinstance(event, QDragMoveEvent):
                if event.mimeData().hasFormat(BLOCK_DRAG_MIME):
                    event.acceptProposedAction()
                    self._update_drop_indicator(event.position().toPoint())
                    return True
            elif etype == QEvent.Type.DragLeave and isinstance(event, QDragLeaveEvent):
                self._drop_indicator.hide()
                return True
            elif etype == QEvent.Type.Drop and isinstance(event, QDropEvent):
                self._drop_indicator.hide()
                if event.mimeData().hasFormat(BLOCK_DRAG_MIME):
                    raw = bytes(event.mimeData().data(BLOCK_DRAG_MIME)).decode("utf-8", errors="ignore")
                    target_idx = self._compute_drop_index(event.position().toPoint().y())
                    if raw:
                        self.reorder_block(raw, target_idx)
                    event.acceptProposedAction()
                    return True
        return super().eventFilter(watched, event)

    def _card_flow_y(self, card: BlockCard) -> int:
        return card.mapTo(self._flow_container, QPoint(0, 0)).y()

    def _compute_drop_index(self, y_pos: int) -> int:
        for idx, card in enumerate(self._cards):
            if not card.isVisible():
                continue
            mid_y = self._card_flow_y(card) + card.height() // 2
            if y_pos < mid_y:
                return idx
        return len(self._cards)

    def _update_drop_indicator(self, flow_pos) -> None:
        idx = self._compute_drop_index(flow_pos.y())
        w = self._flow_container.width()
        visible = [(i, c) for i, c in enumerate(self._cards) if c.isVisible()]
        if not visible:
            y = 0
        else:
            pos_in_vis = next((vi for vi, (ri, _c) in enumerate(visible) if ri >= idx), len(visible))
            if pos_in_vis == 0:
                y = max(0, self._card_flow_y(visible[0][1]) - 4)
            elif pos_in_vis >= len(visible):
                if self._scene_groups and self._scene_groups[-1].isVisible():
                    last_grp = self._scene_groups[-1]
                    y = last_grp.mapTo(self._flow_container, QPoint(0, 0)).y() + last_grp.height() + 4
                else:
                    last_c = visible[-1][1]
                    y = self._card_flow_y(last_c) + last_c.height() + 4
            else:
                prev_c = visible[pos_in_vis - 1][1]
                next_c = visible[pos_in_vis][1]
                y = (self._card_flow_y(prev_c) + prev_c.height() + self._card_flow_y(next_c)) // 2 - 1

        self._drop_indicator.setGeometry(0, y, w, 3)
        self._drop_indicator.raise_()
        self._drop_indicator.show()

        vp_y = self._flow_container.mapTo(self.viewport(), flow_pos).y()
        vp_h = self.viewport().height()
        vbar = self.verticalScrollBar()
        if vp_y < 40:
            vbar.setValue(vbar.value() - 18)
        elif vp_y > vp_h - 40:
            vbar.setValue(vbar.value() + 18)

    def _update_flow_width(self) -> None:
        vp_w = self.viewport().width()
        if vp_w <= 0:
            return
        max_w = min(1320, theme_manager.scaled(self.MAX_READING_WIDTH, 680))
        target_w = max(240, min(max_w, vp_w - self.SIDE_MARGIN * 2))
        if self._flow_container.width() != target_w:
            self._flow_container.setFixedWidth(target_w)
        self._sticky_inner.setMaximumWidth(target_w)
        if target_w != self._last_reflow_width:
            self._reflow_timer.start()

    def _on_scale_changed(self, *_: object) -> None:
        self._asset_strip.apply_theme()
        self._add_bar.apply_theme()
        self._find_bar.apply_theme()
        self._floating_scroll_nav.apply_theme()
        self._scene_groups_layout.setSpacing(theme_manager.scaled(14, 10))
        self._pre_scene_layout.setSpacing(theme_manager.scaled(5, 3))
        for grp in self._scene_groups:
            grp.apply_scale()
        self._last_reflow_width = -1
        self.schedule_reflow()
        self._update_floating_scroll_nav()

    def schedule_reflow(self) -> None:
        self._update_flow_width()
        self._reflow_timer.start()

    def _reflow_group_if_needed(self, grp: _SceneGroupCard) -> None:
        if not grp.needs_reflow or grp.is_collapsed:
            return
        grp.ensure_children_mounted()
        grp.body_widget.setUpdatesEnabled(False)
        try:
            for card in grp.child_cards:
                card.recalculate_height()
        finally:
            grp.body_widget.setUpdatesEnabled(True)
        grp.needs_reflow = False

    def _perform_reflow(self) -> None:
        self._last_reflow_width = self._flow_container.width()
        collapsed_card_ids: set[str] = set()
        if not self._dialogue_only:
            for grp in self._scene_groups:
                if grp.is_collapsed:
                    grp.needs_reflow = True
                    for c in grp.child_cards:
                        collapsed_card_ids.add(c.block.id)
                else:
                    grp.needs_reflow = False
        self._flow_container.setUpdatesEnabled(False)
        try:
            for card in self._cards:
                if card.block.id in collapsed_card_ids:
                    continue
                card.recalculate_height()
        finally:
            self._flow_container.setUpdatesEnabled(True)
        self._update_floating_scroll_nav()

    def _create_card(self, block: ScriptBlock, scene_number: int = 1) -> BlockCard:
        card = BlockCard(
            block=block,
            characters_provider=self._characters_provider,
            resolve_image_path=self._resolve_image_path,
            scene_number=scene_number,
            parent=self._flow_container,
        )
        card.set_popup_key_handler(self._handle_popup_key)
        card.field_edited.connect(self._on_card_field_edited)
        card.text_trigger_changed.connect(self._evaluate_text_triggers)
        card.new_block_requested.connect(self._on_card_new_block)
        card.tab_cycle_requested.connect(self._on_card_tab_cycle)
        card.backspace_empty_requested.connect(self._on_card_backspace_empty)
        card.navigate_prev_requested.connect(lambda bid: self._navigate_adjacent(bid, -1))
        card.navigate_next_requested.connect(lambda bid: self._navigate_adjacent(bid, 1))
        card.undo_requested.connect(self.undo_requested.emit)
        card.redo_requested.connect(self.redo_requested.emit)
        card.escape_pressed.connect(self._on_card_escape)
        card.type_change_requested.connect(self.change_block_type)
        card.character_change_requested.connect(self.set_block_character)
        card.delete_requested.connect(self._on_delete_block_requested)
        card.duplicate_requested.connect(self.duplicate_block)
        card.move_up_requested.connect(lambda bid: self.move_block(bid, -1))
        card.move_down_requested.connect(lambda bid: self.move_block(bid, 1))
        card.insert_after_requested.connect(self._on_insert_after)
        card.composition_edit_requested.connect(self.composition_edit_requested.emit)
        card.duration_changed.connect(self._on_block_duration_changed)
        card.activated.connect(self.set_active_block)
        return card

    def _on_block_duration_changed(self, block_id: str, duration_sec: float) -> None:
        card = self._cards_by_id.get(block_id)
        if card is None:
            return
        new_dur = round(max(0.0, min(600.0, float(duration_sec))), 1)
        if abs(float(card.block.duration_sec or 0.0) - new_dur) < 1e-4:
            return
        self.before_structural_change.emit()
        card.block.duration_sec = new_dur
        card.refresh_duration_pill()
        self._refresh_scene_group_metas()
        self.project_modified.emit()

    def _refresh_scene_group_metas(self) -> None:
        for grp in self._scene_groups:
            total_children = len(grp.child_cards)
            vis_children = sum(
                1
                for c in grp.child_cards
                if (not self._dialogue_only or c.block.type == "dialogue")
            )
            shot_count = sum(1 for c in grp.child_cards if c.block.type in ("camera", "composition"))
            total_dur = sum(
                float(c.block.duration_sec or 0.0)
                for c in grp.child_cards
                if c.block.type in ("camera", "composition")
            )
            grp.update_meta(vis_children, total_children, self._dialogue_only, shot_count, total_dur)

    def refresh_block_composition(self, block_id: str) -> None:
        card = self._cards_by_id.get(block_id)
        if card is None:
            return
        if card.block.type == "composition" and card.composition_pill is not None:
            card._populate_composition_pill()
        card.refresh_duration_pill()
        card.refresh_composition_thumb()
        card.recalculate_height()
        self._refresh_scene_group_metas()

    def _destroy_scene_groups(self) -> None:
        for grp in self._scene_groups:
            grp.detach_all_cards(self._flow_container)
            grp.dispose()
            grp.hide()
            self._scene_groups_layout.removeWidget(grp)
            grp.setParent(None)
            grp.deleteLater()
        self._scene_groups.clear()

    def _sync_scene_groups(self) -> None:
        """Incrementally sync floating scene group containers around self._cards."""
        self._flow_container.setUpdatesEnabled(False)
        try:
            desired_pre: List[BlockCard] = []
            desired_groups: List[Tuple[BlockCard, List[BlockCard]]] = []
            for card in self._cards:
                if card.block.type == "scene":
                    desired_groups.append((card, []))
                elif desired_groups:
                    desired_groups[-1][1].append(card)
                else:
                    desired_pre.append(card)

            desired_scene_map = {sc.block.id: sc for sc, _ in desired_groups}
            existing_by_id: Dict[str, _SceneGroupCard] = {}
            for grp in self._scene_groups:
                sc = desired_scene_map.get(grp.scene_block_id)
                if sc is not None and grp.scene_card is sc:
                    existing_by_id[grp.scene_block_id] = grp
                else:
                    grp.detach_all_cards(self._flow_container)
                    grp.dispose()
                    grp.hide()
                    self._scene_groups_layout.removeWidget(grp)
                    grp.setParent(None)
                    grp.deleteLater()

            new_groups: List[_SceneGroupCard] = []
            for scene_card, _children in desired_groups:
                grp = existing_by_id.get(scene_card.block.id)
                if grp is None:
                    grp = _SceneGroupCard(
                        scene_card=scene_card,
                        collapsed=(scene_card.block.id in self._collapsed_scenes),
                        parent=self._flow_container,
                    )
                    grp.collapse_toggled.connect(self._on_scene_collapse_toggled)
                    grp.add_in_scene_requested.connect(self._on_add_in_scene)
                    grp.blank_clicked.connect(self.clear_editing_focus)
                new_groups.append(grp)

            if new_groups != self._scene_groups:
                while self._scene_groups_layout.count() > 0:
                    self._scene_groups_layout.takeAt(0)
                for grp in new_groups:
                    self._scene_groups_layout.addWidget(grp)
                self._scene_groups = new_groups

            cur_pre = [
                self._pre_scene_layout.itemAt(i).widget()
                for i in range(self._pre_scene_layout.count())
            ]
            if cur_pre != desired_pre:
                pre_set = set(desired_pre)
                for i in range(self._pre_scene_layout.count() - 1, -1, -1):
                    item = self._pre_scene_layout.itemAt(i)
                    w = item.widget() if item is not None else None
                    if w is not None and w not in pre_set:
                        self._pre_scene_layout.removeWidget(w)
                for idx, card in enumerate(desired_pre):
                    cur = (
                        self._pre_scene_layout.itemAt(idx).widget()
                        if idx < self._pre_scene_layout.count()
                        else None
                    )
                    if cur is not card:
                        self._pre_scene_layout.insertWidget(idx, card)

            for grp, (_scene_card, target_children) in zip(new_groups, desired_groups):
                grp.sync_children(target_children)

            self._pre_scene_host.setVisible(len(desired_pre) > 0)
            self._refresh_group_active_highlights()
        finally:
            self._flow_container.setUpdatesEnabled(True)
        self._update_floating_scroll_nav()

    def _on_scene_collapse_toggled(self, scene_block_id: str) -> None:
        if scene_block_id in self._collapsed_scenes:
            self._collapsed_scenes.discard(scene_block_id)
        else:
            self._collapsed_scenes.add(scene_block_id)
        self.apply_view_filters()

    def _refresh_group_active_highlights(self) -> None:
        aid = self._active_block_id
        for grp in self._scene_groups:
            is_act = (aid == grp.scene_block_id) or any(
                c.block.id == aid for c in grp.child_cards
            )
            grp.set_active_highlight(bool(aid and is_act))

    def _clear_cards(self) -> None:
        self.hide_popups()
        self._destroy_scene_groups()
        while self._pre_scene_layout.count() > 0:
            self._pre_scene_layout.takeAt(0)
        for card in self._cards:
            card.dispose()
            card.hide()
            card.setParent(None)
            card.deleteLater()
        self._cards.clear()
        self._cards_by_id.clear()
        self._active_block_id = None
        self._pre_scene_host.hide()

    def _update_empty_hint(self) -> None:
        self._empty_box.setVisible(len(self._cards) == 0)

    def load_project(self, project: ScriptProject) -> None:
        self._project = project
        self._collapsed_scenes.clear()
        self._suppress_triggers = True
        self._flow_container.setUpdatesEnabled(False)
        try:
            self._asset_strip.set_characters(
                project.characters,
                categories=project.all_asset_categories(),
            )
            self._clear_cards()
            scene_num = 0
            for block in project.blocks:
                if block.type == "scene":
                    scene_num += 1
                card = self._create_card(block, scene_number=max(1, scene_num))
                self._cards.append(card)
                self._cards_by_id[block.id] = card
            self._sync_scene_groups()
            self._update_empty_hint()
            self.apply_view_filters()
        finally:
            self._flow_container.setUpdatesEnabled(True)
            self._suppress_triggers = False

        self._last_reflow_width = -1
        self._update_flow_width()
        self._refresh_add_bar_hint()
        if hasattr(self, "_find_bar"):
            self._find_bar.set_characters(project.characters, self._resolve_image_path)
            if self._find_bar.isVisible():
                self._recompute_search_matches(jump_to_current=False)
        QTimer.singleShot(0, self._perform_reflow)

    # ---- Script-Wide Find & Replace (Ctrl+F / Ctrl+H) ----

    def _clear_all_search_highlights(self) -> None:
        for card in self._cards:
            card.clear_search_highlight()

    def _owning_scene_id_for_block(self, block_id: str) -> Optional[str]:
        if self._project is None:
            return None
        current_scene_id: Optional[str] = None
        for b in self._project.blocks:
            if b.type == "scene":
                current_scene_id = b.id
            if b.id == block_id:
                return current_scene_id
        return None

    def open_find_bar(self, with_replace: bool = False, mode: Optional[str] = None) -> None:
        initial = ""
        if self._active_block_id and self._active_block_id in self._cards_by_id:
            card = self._cards_by_id[self._active_block_id]
            if card.text_edit is not None and card.text_edit.hasFocus():
                sel = card.text_edit.textCursor().selectedText()
                if sel and "\u2029" not in sel and "\ufffc" not in sel and len(sel) <= 64:
                    initial = sel
            else:
                for le in (card.scene_location_edit, card.scene_time_edit, card.emotion_edit):
                    if le is not None and le.hasFocus() and le.selectedText():
                        initial = le.selectedText()[:64]
                        break
        if self._project is not None:
            self._find_bar.set_characters(self._project.characters, self._resolve_image_path)
        self._find_bar.open_bar(with_replace=with_replace, initial_query=initial, mode=mode)

    def open_find_for_character(self, char_id: str) -> None:
        if self._project is None or not char_id:
            return
        self._find_bar.set_characters(self._project.characters, self._resolve_image_path)
        self._find_bar.open_bar(with_replace=False, mode="character")
        self._find_bar.select_source_character(char_id, include_all_slots=True)

    def close_find_bar(self) -> None:
        self._find_bar.close_bar()

    def _on_find_bar_closed(self) -> None:
        self._search_matches.clear()
        self._search_index = -1
        self._clear_all_search_highlights()

    def _on_find_mode_changed(self, _mode: str) -> None:
        self._search_index = 0
        self._recompute_search_matches(jump_to_current=True)

    def _on_find_query_changed(self, _query: str, _case_sensitive: bool) -> None:
        self._recompute_search_matches(jump_to_current=True)

    def _on_find_char_query_changed(self, _char_id: str, _include_all: bool) -> None:
        self._search_index = 0
        self._recompute_search_matches(jump_to_current=True)

    def _recompute_search_matches(self, jump_to_current: bool = True) -> List[Tuple[str, str, int, int]]:
        self._clear_all_search_highlights()
        self._search_matches.clear()
        if self._project is None:
            self._search_index = -1
            self._find_bar.set_match_status(-1, 0)
            return []

        if self._find_bar.mode() == "character":
            src_id = self._find_bar.selected_source_char_id()
            include_all = self._find_bar.include_all_char_slots()
            if not src_id:
                self._search_index = -1
                self._find_bar.set_match_status(-1, 0)
                return []
            for blk in self._project.blocks:
                if self._dialogue_only and blk.type != "dialogue":
                    continue
                pill_spans = find_pill_matches_by_char_id(blk.content, src_id)
                if include_all and blk.type == "dialogue" and blk.character_id == src_id:
                    self._search_matches.append((blk.id, "speaker", 0, 0))
                for s, e in pill_spans:
                    self._search_matches.append((blk.id, "content", s, e))
                if (
                    include_all
                    and not pill_spans
                    and composition_spec_uses_char(blk.composition_spec, src_id)
                ):
                    self._search_matches.append((blk.id, "composition", 0, 0))
        else:
            query = self._find_bar.query()
            case_sensitive = self._find_bar.case_sensitive()
            if not query:
                self._search_index = -1
                self._find_bar.set_match_status(-1, 0)
                return []
            cmap = {c.id: c for c in self._project.characters}
            for blk in self._project.blocks:
                if self._dialogue_only and blk.type != "dialogue":
                    continue
                if blk.type == "scene":
                    for fname, txt in (("scene_location", blk.scene_location), ("scene_time", blk.scene_time)):
                        for s, e in find_text_matches_safe(txt, query, case_sensitive):
                            self._search_matches.append((blk.id, fname, s, e))
                else:
                    if blk.type == "dialogue":
                        for s, e in find_text_matches_safe(blk.emotion, query, case_sensitive):
                            self._search_matches.append((blk.id, "emotion", s, e))
                    for s, e, _kind in find_text_and_pill_matches(blk.content, query, case_sensitive, cmap):
                        self._search_matches.append((blk.id, "content", s, e))

        total = len(self._search_matches)
        if total == 0:
            self._search_index = -1
            self._find_bar.set_match_status(-1, 0)
            return []

        if self._search_index < 0 or self._search_index >= total:
            self._search_index = 0
        self._find_bar.set_match_status(self._search_index, total)
        if jump_to_current:
            self._focus_current_search_match()
        return list(self._search_matches)

    def _focus_current_search_match(self) -> None:
        if self._search_index < 0 or self._search_index >= len(self._search_matches):
            return
        block_id, field_name, start, end = self._search_matches[self._search_index]
        scene_id = self._owning_scene_id_for_block(block_id)
        if scene_id and scene_id in self._collapsed_scenes:
            self._collapsed_scenes.discard(scene_id)
            self.apply_view_filters()
            self._update_floating_scroll_nav()
        self._clear_all_search_highlights()
        card = self._cards_by_id.get(block_id)
        if card is None:
            return
        self.set_active_block(block_id)
        card.highlight_search_match(field_name, start, end)
        self.ensureWidgetVisible(card, 0, 48)
        self._find_bar.set_match_status(self._search_index, len(self._search_matches))

    def find_next_match(self) -> None:
        if not self._search_matches:
            self._recompute_search_matches(jump_to_current=True)
            return
        self._search_index = (self._search_index + 1) % len(self._search_matches)
        self._focus_current_search_match()

    def find_prev_match(self) -> None:
        if not self._search_matches:
            self._recompute_search_matches(jump_to_current=True)
            return
        self._search_index = (self._search_index - 1) % len(self._search_matches)
        self._focus_current_search_match()

    def _get_block_field_text(self, blk: ScriptBlock, field_name: str) -> str:
        if field_name == "scene_location":
            return blk.scene_location
        if field_name == "scene_time":
            return blk.scene_time
        if field_name == "emotion":
            return blk.emotion
        return blk.content

    def _set_block_field_text(self, blk: ScriptBlock, field_name: str, val: str) -> None:
        if field_name == "scene_location":
            blk.scene_location = val
        elif field_name == "scene_time":
            blk.scene_time = val
        elif field_name == "emotion":
            blk.emotion = val
        else:
            blk.content = val

    def replace_current_match(self, replacement: str) -> bool:
        if self._project is None or not self._search_matches:
            return False
        if self._search_index < 0 or self._search_index >= len(self._search_matches):
            return False
        block_id, field_name, start, end = self._search_matches[self._search_index]
        blk = next((b for b in self._project.blocks if b.id == block_id), None)
        if blk is None:
            return False
        cmap = {c.id: c for c in self._project.characters}
        eff_rep = (
            resolve_replacement_for_text_mode(replacement, cmap)
            if field_name == "content"
            else replacement
        )
        old_val = self._get_block_field_text(blk, field_name)
        new_val = replace_spans_in_raw(old_val, [(start, end)], eff_rep)
        if new_val == old_val:
            return False
        self.before_structural_change.emit()
        self._suppress_triggers = True
        try:
            self._set_block_field_text(blk, field_name, new_val)
            card = self._cards_by_id.get(block_id)
            if card is not None:
                card.reload_field_from_block(field_name)
        finally:
            self._suppress_triggers = False
        self.project_modified.emit()
        self._recompute_search_matches(jump_to_current=True)
        return True

    def replace_all_matches(self, replacement: str) -> int:
        if self._project is None or not self._search_matches:
            return 0
        grouped: Dict[Tuple[str, str], List[Tuple[int, int]]] = {}
        for block_id, field_name, start, end in self._search_matches:
            grouped.setdefault((block_id, field_name), []).append((start, end))
        if not grouped:
            return 0
        total_replaced = len(self._search_matches)
        bmap = {b.id: b for b in self._project.blocks}
        cmap = {c.id: c for c in self._project.characters}
        content_rep = resolve_replacement_for_text_mode(replacement, cmap)
        self.before_structural_change.emit()
        self._suppress_triggers = True
        try:
            for (block_id, field_name), spans in grouped.items():
                blk = bmap.get(block_id)
                if blk is None:
                    continue
                eff_rep = content_rep if field_name == "content" else replacement
                old_val = self._get_block_field_text(blk, field_name)
                new_val = replace_spans_in_raw(old_val, spans, eff_rep)
                self._set_block_field_text(blk, field_name, new_val)
                card = self._cards_by_id.get(block_id)
                if card is not None:
                    card.reload_field_from_block(field_name)
        finally:
            self._suppress_triggers = False
        self.project_modified.emit()
        self._search_index = 0
        self._recompute_search_matches(jump_to_current=True)
        return total_replaced

    def replace_current_char_match(self, dst_id: str) -> bool:
        src_id = self._find_bar.selected_source_char_id()
        if (
            self._project is None
            or not self._search_matches
            or not src_id
            or not dst_id
            or src_id == dst_id
        ):
            return False
        if self._search_index < 0 or self._search_index >= len(self._search_matches):
            return False
        block_id, field_name, start, end = self._search_matches[self._search_index]
        blk = next((b for b in self._project.blocks if b.id == block_id), None)
        if blk is None:
            return False
        self.before_structural_change.emit()
        self._suppress_triggers = True
        changed = False
        try:
            card = self._cards_by_id.get(block_id)
            if field_name == "speaker" and blk.type == "dialogue" and blk.character_id == src_id:
                blk.character_id = dst_id
                changed = True
                if card is not None:
                    card.refresh_character_display(refresh_pills=False)
            elif field_name == "composition":
                new_spec, spec_changed = replace_char_in_composition_spec(
                    blk.composition_spec, src_id, dst_id
                )
                if spec_changed:
                    blk.composition_spec = new_spec
                    changed = True
                    if card is not None:
                        card.refresh_composition_thumb()
            elif field_name == "content":
                new_val = replace_spans_in_raw(blk.content, [(start, end)], f"[[ref:{dst_id}]]")
                if new_val != blk.content:
                    blk.content = new_val
                    changed = True
                    if card is not None:
                        card.reload_field_from_block("content")
                if (
                    changed
                    and self._find_bar.include_all_char_slots()
                    and not find_pill_matches_by_char_id(blk.content, src_id)
                    and composition_spec_uses_char(blk.composition_spec, src_id)
                ):
                    new_spec, spec_changed = replace_char_in_composition_spec(
                        blk.composition_spec, src_id, dst_id
                    )
                    if spec_changed:
                        blk.composition_spec = new_spec
                        if card is not None:
                            card.refresh_composition_thumb()
        finally:
            self._suppress_triggers = False
        if not changed:
            return False
        self.apply_view_filters()
        self.project_modified.emit()
        self._recompute_search_matches(jump_to_current=True)
        return True

    def replace_all_char_matches(self, dst_id: str) -> int:
        src_id = self._find_bar.selected_source_char_id()
        if (
            self._project is None
            or not self._search_matches
            or not src_id
            or not dst_id
            or src_id == dst_id
        ):
            return 0
        bmap = {b.id: b for b in self._project.blocks}
        pill_spans: Dict[str, List[Tuple[int, int]]] = {}
        speaker_ids: List[str] = []
        comp_ids: List[str] = []
        for block_id, field_name, start, end in self._search_matches:
            if field_name == "speaker":
                speaker_ids.append(block_id)
            elif field_name == "composition":
                comp_ids.append(block_id)
            elif field_name == "content":
                pill_spans.setdefault(block_id, []).append((start, end))
        if self._find_bar.include_all_char_slots():
            for blk in self._project.blocks:
                if self._dialogue_only and blk.type != "dialogue":
                    continue
                if blk.id not in comp_ids and composition_spec_uses_char(blk.composition_spec, src_id):
                    comp_ids.append(blk.id)

        total_replaced = len(self._search_matches)
        self.before_structural_change.emit()
        self._suppress_triggers = True
        try:
            for block_id in speaker_ids:
                blk = bmap.get(block_id)
                if blk is not None and blk.type == "dialogue":
                    blk.character_id = dst_id
                    card = self._cards_by_id.get(block_id)
                    if card is not None:
                        card.refresh_character_display(refresh_pills=False)
            for block_id in comp_ids:
                blk = bmap.get(block_id)
                if blk is not None:
                    new_spec, spec_changed = replace_char_in_composition_spec(
                        blk.composition_spec, src_id, dst_id
                    )
                    if spec_changed:
                        blk.composition_spec = new_spec
                        card = self._cards_by_id.get(block_id)
                        if card is not None:
                            card.refresh_composition_thumb()
            for block_id, spans in pill_spans.items():
                blk = bmap.get(block_id)
                if blk is not None:
                    blk.content = replace_spans_in_raw(blk.content, spans, f"[[ref:{dst_id}]]")
                    card = self._cards_by_id.get(block_id)
                    if card is not None:
                        card.reload_field_from_block("content")
        finally:
            self._suppress_triggers = False
        self.apply_view_filters()
        self.project_modified.emit()
        self._search_index = 0
        self._recompute_search_matches(jump_to_current=True)
        return total_replaced

    def add_block(
        self,
        block_type: BlockType,
        character_id: Optional[str] = None,
        after_block_id: Optional[str] = None,
        after_active: bool = False,
        focus: bool = True,
        record_history: bool = True,
    ) -> Optional[ScriptBlock]:
        if self._project is None:
            return None
        if record_history:
            self.before_structural_change.emit()
        self.hide_popups()

        new_block = ScriptBlock(
            id=f"blk_{uuid.uuid4().hex[:10]}",
            type=block_type,
            character_id=character_id if block_type == "dialogue" else None,
        )

        insert_idx = len(self._project.blocks)
        anchor_id = after_block_id if after_block_id else (self._active_block_id if after_active else None)
        if anchor_id:
            for idx, b in enumerate(self._project.blocks):
                if b.id == anchor_id:
                    insert_idx = idx + 1
                    break

        self._project.blocks.insert(insert_idx, new_block)
        card = self._create_card(new_block)
        self._cards.insert(insert_idx, card)
        self._cards_by_id[new_block.id] = card

        # If adding a block inside a collapsed scene, expand that scene so the user sees it
        if new_block.type != "scene":
            for back_i in range(insert_idx - 1, -1, -1):
                if self._project.blocks[back_i].type == "scene":
                    self._collapsed_scenes.discard(self._project.blocks[back_i].id)
                    break

        self._sync_scene_groups()
        self.refresh_scene_numbers()
        self._update_empty_hint()
        self.apply_view_filters()
        self._refresh_add_bar_hint()
        card.recalculate_height()

        appended_at_end = (insert_idx == len(self._project.blocks) - 1)
        if focus:
            self.set_active_block(new_block.id)
            QTimer.singleShot(
                20 if appended_at_end else 0,
                lambda c=card, end=appended_at_end: self._focus_and_reveal(c, smooth_to_end=end),
            )

        self.project_modified.emit()
        return new_block

    def _focus_and_reveal(self, card: BlockCard, smooth_to_end: bool = False) -> None:
        if card.block.id not in self._cards_by_id:
            return
        card.recalculate_height()
        card.focus_primary_input(cursor_at_end=True)
        if smooth_to_end:
            self.scroll_to_bottom()
            return
        # Smoothly bring non-end cards into view if outside the visible viewport
        vp_h = self.viewport().height()
        top_y = card.mapTo(self._host, QPoint(0, 0)).y()
        bot_y = top_y + card.height()
        vbar = self.verticalScrollBar()
        cur = vbar.value()
        if top_y < cur + 16:
            self.smooth_scroll_to(max(0, top_y - 24))
        elif bot_y > cur + vp_h - 24:
            self.smooth_scroll_to(bot_y - vp_h + 48)

    def _on_insert_after(self, after_block_id: str, block_type: str) -> None:
        default_char_id: Optional[str] = None
        if block_type == "dialogue" and self._project and self._project.characters:
            anchor = self._cards_by_id.get(after_block_id)
            if anchor and anchor.block.type == "dialogue" and anchor.block.character_id:
                default_char_id = anchor.block.character_id
            else:
                default_char_id = self._project.characters[0].id
        self.add_block(
            block_type=block_type,  # type: ignore[arg-type]
            character_id=default_char_id,
            after_block_id=after_block_id,
            focus=True,
        )

    def _on_card_field_edited(self, block_id: str, field_name: str) -> None:
        if self._suppress_triggers:
            return
        self.typing_activity.emit(block_id, field_name)
        self.project_modified.emit()

    def _get_scene_span(self, block_id: str) -> Optional[Tuple[int, int, str]]:
        """Return (start_idx, end_idx, scene_label) if block_id is a scene block, else None."""
        if self._project is None:
            return None
        blocks = self._project.blocks
        idx = next((i for i, b in enumerate(blocks) if b.id == block_id), -1)
        if idx < 0 or blocks[idx].type != "scene":
            return None
        scene_num = sum(1 for i in range(idx + 1) if blocks[i].type == "scene")
        end_idx = idx + 1
        while end_idx < len(blocks) and blocks[end_idx].type != "scene":
            end_idx += 1
        loc = (blocks[idx].scene_location or "").strip()
        label = f"S{scene_num:02d} · {loc}" if loc else f"S{scene_num:02d}"
        return (idx, end_idx, label)

    def _on_delete_block_requested(self, block_id: str) -> None:
        span = self._get_scene_span(block_id)
        if span is None:
            self.delete_block(block_id, record_history=True)
            return
        start_idx, end_idx, scene_label = span
        child_count = end_idx - start_idx - 1
        if child_count <= 0:
            self.delete_block(block_id, record_history=True)
            return
        choice = StyledChoiceDialog.choose(
            self.window(),
            tr("scene.delete_confirm_title"),
            tr("scene.delete_confirm_body", scene=scene_label, count=child_count),
            [
                ("delete_all", tr("scene.delete_all_btn", count=child_count), "danger"),
                ("delete_header", tr("scene.delete_header_only_btn"), "normal"),
                ("cancel", tr("common.cancel"), "normal"),
            ],
        )
        if choice == "delete_all":
            self.delete_scene_with_contents(block_id, record_history=True)
        elif choice == "delete_header":
            self.delete_block(block_id, record_history=True)

    def delete_scene_with_contents(self, block_id: str, record_history: bool = True) -> int:
        """Delete a scene header together with all child blocks belonging to it in one undo step."""
        if self._project is None:
            return 0
        span = self._get_scene_span(block_id)
        if span is None:
            return 0
        start_idx, end_idx, _scene_label = span

        if record_history:
            self.before_structural_change.emit()
        self.hide_popups()

        removed_ids = {b.id for b in self._project.blocks[start_idx:end_idx]}
        del self._project.blocks[start_idx:end_idx]
        removed_cards = self._cards[start_idx:end_idx]
        del self._cards[start_idx:end_idx]
        for card in removed_cards:
            self._cards_by_id.pop(card.block.id, None)
            self._collapsed_scenes.discard(card.block.id)
            card.dispose()
            card.hide()
            card.setParent(None)
            card.deleteLater()

        self._sync_scene_groups()
        self.refresh_scene_numbers()
        self._update_empty_hint()
        self.apply_view_filters()

        if self._active_block_id in removed_ids:
            self._active_block_id = None
            if self._cards:
                neighbor = self._cards[start_idx - 1] if start_idx > 0 else self._cards[0]
                self.set_active_block(neighbor.block.id)
                neighbor.focus_primary_input(cursor_at_end=(start_idx > 0))
            else:
                self.active_block_changed.emit(None)
        self._refresh_add_bar_hint()

        self.project_modified.emit()
        return end_idx - start_idx

    def delete_block(self, block_id: str, record_history: bool = True) -> bool:
        if self._project is None or block_id not in self._cards_by_id:
            return False
        idx = next((i for i, b in enumerate(self._project.blocks) if b.id == block_id), -1)
        if idx < 0:
            return False

        if record_history:
            self.before_structural_change.emit()
        self.hide_popups()

        self._project.blocks.pop(idx)
        card = self._cards.pop(idx)
        self._cards_by_id.pop(block_id, None)
        self._collapsed_scenes.discard(block_id)
        card.dispose()
        card.hide()
        card.setParent(None)
        card.deleteLater()

        self._sync_scene_groups()
        self.refresh_scene_numbers()
        self._update_empty_hint()
        self.apply_view_filters()

        if self._active_block_id == block_id:
            self._active_block_id = None
            if self._cards:
                neighbor = self._cards[idx - 1] if idx > 0 else self._cards[0]
                self.set_active_block(neighbor.block.id)
                neighbor.focus_primary_input(cursor_at_end=(idx > 0))
            else:
                self.active_block_changed.emit(None)
        self._refresh_add_bar_hint()

        self.project_modified.emit()
        return True

    def _change_block_type_internal(
        self,
        block_id: str,
        new_type: str,
        record_history: bool = True,
    ) -> bool:
        if self._project is None or block_id not in self._cards_by_id:
            return False
        idx = next((i for i, b in enumerate(self._project.blocks) if b.id == block_id), -1)
        if idx < 0:
            return False
        block = self._project.blocks[idx]
        if block.type == new_type:
            return False

        if record_history:
            self.before_structural_change.emit()
        self.hide_popups()

        block.type = new_type  # type: ignore[assignment]
        if new_type == "dialogue" and not block.character_id:
            speakers = self._project.speaking_characters()
            if speakers:
                block.character_id = speakers[0].id

        old_card = self._cards[idx]
        old_card.dispose()
        old_card.hide()
        old_card.setParent(None)
        old_card.deleteLater()

        new_card = self._create_card(block)
        self._cards[idx] = new_card
        self._cards_by_id[block_id] = new_card

        self._sync_scene_groups()
        self.refresh_scene_numbers()
        self.apply_view_filters()
        self.set_active_block(block_id)
        QTimer.singleShot(0, lambda c=new_card: self._focus_and_reveal(c))
        if record_history:
            self.project_modified.emit()
        return True

    def change_block_type(self, block_id: str, new_type: str) -> bool:
        return self._change_block_type_internal(block_id, new_type, record_history=True)

    def set_block_character(self, block_id: str, char_id: Optional[str], record_history: bool = True) -> bool:
        card = self._cards_by_id.get(block_id)
        if card is None or card.block.type != "dialogue":
            return False
        if card.block.character_id == char_id:
            return False
        if record_history:
            self.before_structural_change.emit()
        card.block.character_id = char_id
        card.refresh_character_display(refresh_pills=False)
        if self._focused_char_id is not None or self._dialogue_only:
            self.apply_view_filters()
        self.project_modified.emit()
        return True

    def duplicate_block(
        self,
        block_id: Optional[str] = None,
        record_history: bool = True,
    ) -> Optional[ScriptBlock]:
        """Deep-copy *block_id* (or active block) and insert it right below with a fresh ID."""
        if self._project is None:
            return None
        target_id = block_id or self._active_block_id
        if not target_id:
            return None
        idx = next((i for i, b in enumerate(self._project.blocks) if b.id == target_id), -1)
        if idx < 0:
            return None
        src = self._project.blocks[idx]

        if record_history:
            self.before_structural_change.emit()
        self.hide_popups()

        dup = src.clone()
        dup.id = f"blk_{uuid.uuid4().hex[:10]}"
        insert_idx = idx + 1
        self._project.blocks.insert(insert_idx, dup)
        card = self._create_card(dup)
        self._cards.insert(insert_idx, card)
        self._cards_by_id[dup.id] = card

        if dup.type != "scene":
            for back_i in range(insert_idx - 1, -1, -1):
                if self._project.blocks[back_i].type == "scene":
                    self._collapsed_scenes.discard(self._project.blocks[back_i].id)
                    break

        self._sync_scene_groups()
        self.refresh_scene_numbers()
        self._update_empty_hint()
        self.apply_view_filters()
        self._refresh_add_bar_hint()
        card.recalculate_height()

        appended_at_end = (insert_idx == len(self._project.blocks) - 1)
        self.set_active_block(dup.id)
        QTimer.singleShot(
            20 if appended_at_end else 0,
            lambda c=card, end=appended_at_end: self._focus_and_reveal(c, smooth_to_end=end),
        )
        self.project_modified.emit()
        return dup

    def move_active_block(self, delta: int) -> bool:
        if not self._active_block_id:
            return False
        return self.move_block(self._active_block_id, delta)

    def move_block(self, block_id: str, delta: int, record_history: bool = True) -> bool:
        if self._project is None or delta == 0:
            return False
        idx = next((i for i, b in enumerate(self._project.blocks) if b.id == block_id), -1)
        if idx < 0:
            return False
        target = idx + delta
        if target < 0 or target >= len(self._project.blocks):
            return False

        if record_history:
            self.before_structural_change.emit()
        self.hide_popups()

        block = self._project.blocks.pop(idx)
        self._project.blocks.insert(target, block)

        card = self._cards.pop(idx)
        self._cards.insert(target, card)

        self._sync_scene_groups()
        self.refresh_scene_numbers()
        self.apply_view_filters()
        self.set_active_block(block_id)
        self._refresh_add_bar_hint()
        card.focus_primary_input(cursor_at_end=True)
        self.ensureWidgetVisible(card, 0, 32)
        self.project_modified.emit()
        return True

    def reorder_block(self, block_id: str, insert_index: int, record_history: bool = True) -> bool:
        if self._project is None:
            return False
        old_idx = next((i for i, b in enumerate(self._project.blocks) if b.id == block_id), -1)
        if old_idx < 0:
            return False
        target_idx = insert_index - 1 if insert_index > old_idx else insert_index
        target_idx = max(0, min(target_idx, len(self._project.blocks) - 1))
        if target_idx == old_idx:
            return False

        if record_history:
            self.before_structural_change.emit()
        self.hide_popups()

        block = self._project.blocks.pop(old_idx)
        self._project.blocks.insert(target_idx, block)

        card = self._cards.pop(old_idx)
        self._cards.insert(target_idx, card)

        self._sync_scene_groups()
        self.refresh_scene_numbers()
        self.apply_view_filters()
        self.set_active_block(block_id)
        self._refresh_add_bar_hint()
        self.ensureWidgetVisible(card, 0, 32)
        self.project_modified.emit()
        return True

    def get_active_block_id(self) -> Optional[str]:
        return self._active_block_id

    def insert_blocks_batch(
        self,
        blocks: List[ScriptBlock],
        after_active: bool = True,
        focus_first: bool = True,
    ) -> int:
        """Insert multiple blocks sequentially as a single Undo/Redo structural step."""
        if self._project is None or not blocks:
            return 0
        self.before_structural_change.emit()
        self.hide_popups()

        insert_idx = len(self._project.blocks)
        if after_active and self._active_block_id:
            for idx, b in enumerate(self._project.blocks):
                if b.id == self._active_block_id:
                    insert_idx = idx + 1
                    break

        first_card: Optional[BlockCard] = None
        for offset, blk in enumerate(blocks):
            pos = insert_idx + offset
            self._project.blocks.insert(pos, blk)
            card = self._create_card(blk)
            self._cards.insert(pos, card)
            self._cards_by_id[blk.id] = card
            if first_card is None:
                first_card = card

        # Expand enclosing scene if collapsed so newly inserted blocks are visible
        if any(b.type != "scene" for b in blocks):
            for back_i in range(insert_idx - 1, -1, -1):
                if self._project.blocks[back_i].type == "scene":
                    self._collapsed_scenes.discard(self._project.blocks[back_i].id)
                    break

        self._sync_scene_groups()
        self.refresh_scene_numbers()
        self._update_empty_hint()
        self.apply_view_filters()
        self._refresh_add_bar_hint()
        for blk in blocks:
            c = self._cards_by_id.get(blk.id)
            if c is not None:
                c.recalculate_height()

        if focus_first and first_card is not None:
            self.set_active_block(first_card.block.id)
            QTimer.singleShot(0, lambda c=first_card: self._focus_and_reveal(c))

        self.project_modified.emit()
        return len(blocks)

    def get_scene_range_for_target(
        self,
        active_block_id: Optional[str],
        pinned_scene_id: Optional[str] = None,
    ) -> Optional[Tuple[int, int, str]]:
        """Return (start_idx, end_idx, scene_title) matching core.ai_context._locate_scene_slice."""
        if self._project is None or not self._project.blocks:
            return None
        blocks = self._project.blocks
        scene_indices = [i for i, b in enumerate(blocks) if b.type == "scene"]
        if not scene_indices:
            return None

        chosen_pos = -1
        if pinned_scene_id:
            for pos, sidx in enumerate(scene_indices):
                if blocks[sidx].id == pinned_scene_id:
                    chosen_pos = pos
                    break
        if chosen_pos < 0:
            active_idx = -1
            if active_block_id:
                for i, b in enumerate(blocks):
                    if b.id == active_block_id:
                        active_idx = i
                        break
            if active_idx < 0:
                chosen_pos = 0
            elif active_idx < scene_indices[0]:
                return None
            else:
                chosen_pos = 0
                for pos, sidx in enumerate(scene_indices):
                    if sidx <= active_idx:
                        chosen_pos = pos
                    else:
                        break

        start = scene_indices[chosen_pos]
        end = scene_indices[chosen_pos + 1] if chosen_pos + 1 < len(scene_indices) else len(blocks)
        sb = blocks[start]
        code = f"S{chosen_pos + 1:02d}"
        loc = sb.scene_location.strip() or tr("block.scene")
        title = f"{code} · {loc}" + (f" · {sb.scene_time.strip()}" if sb.scene_time.strip() else "")
        return (start, end, title)

    def replace_blocks_range(
        self,
        start_idx: int,
        end_idx: int,
        new_blocks: List[ScriptBlock],
        focus_first: bool = True,
    ) -> int:
        """Replace blocks[start_idx:end_idx] with new_blocks in a single Undo/Redo step."""
        if self._project is None or not new_blocks:
            return 0
        s_idx = max(0, min(len(self._project.blocks), int(start_idx)))
        e_idx = max(s_idx, min(len(self._project.blocks), int(end_idx)))

        self.before_structural_change.emit()
        self.hide_popups()

        # Remove old cards cleanly
        removed_ids: List[str] = []
        for _ in range(e_idx - s_idx):
            old_blk = self._project.blocks.pop(s_idx)
            removed_ids.append(old_blk.id)
            old_card = self._cards.pop(s_idx)
            self._cards_by_id.pop(old_blk.id, None)
            self._collapsed_scenes.discard(old_blk.id)
            old_card.dispose()
            old_card.hide()
            old_card.setParent(None)
            old_card.deleteLater()

        if self._active_block_id in removed_ids:
            self._active_block_id = None

        # Insert new blocks at s_idx
        first_card: Optional[BlockCard] = None
        for offset, blk in enumerate(new_blocks):
            pos = s_idx + offset
            self._project.blocks.insert(pos, blk)
            card = self._create_card(blk)
            self._cards.insert(pos, card)
            self._cards_by_id[blk.id] = card
            if first_card is None:
                first_card = card

        # Expand enclosing scene if collapsed
        if any(b.type != "scene" for b in new_blocks):
            for back_i in range(s_idx - 1, -1, -1):
                if self._project.blocks[back_i].type == "scene":
                    self._collapsed_scenes.discard(self._project.blocks[back_i].id)
                    break

        self._sync_scene_groups()
        self.refresh_scene_numbers()
        self._update_empty_hint()
        self.apply_view_filters()
        self._refresh_add_bar_hint()
        for blk in new_blocks:
            c = self._cards_by_id.get(blk.id)
            if c is not None:
                c.recalculate_height()

        if focus_first and first_card is not None:
            self.set_active_block(first_card.block.id)
            QTimer.singleShot(0, lambda c=first_card: self._focus_and_reveal(c))

        self.project_modified.emit()
        return len(new_blocks)

    def get_active_focus_state(self) -> Tuple[Optional[str], str, int]:
        if self._active_block_id and self._active_block_id in self._cards_by_id:
            field_name, cursor_pos = self._cards_by_id[self._active_block_id].get_focus_state()
            return (self._active_block_id, field_name, cursor_pos)
        return (None, "content", 0)

    def restore_focus_state(
        self,
        block_id: Optional[str],
        field_name: str = "content",
        cursor_pos: int = 0,
    ) -> None:
        if not block_id or block_id not in self._cards_by_id:
            return
        card = self._cards_by_id[block_id]
        self.set_active_block(block_id)
        card.restore_focus_state(field_name, cursor_pos)
        self.ensureWidgetVisible(card, 0, 32)

    def refresh_character_bindings(self) -> None:
        if self._project is not None:
            self._asset_strip.set_characters(
                self._project.characters,
                categories=self._project.all_asset_categories(),
            )
            if hasattr(self, "_find_bar"):
                self._find_bar.set_characters(self._project.characters, self._resolve_image_path)
        for card in self._cards:
            card.refresh_character_display()
        self.apply_view_filters()

    def refresh_scene_numbers(self) -> None:
        num = 0
        for card in self._cards:
            if card.block.type == "scene":
                num += 1
                card.set_scene_number(num)

    def set_active_block(self, block_id: Optional[str]) -> None:
        if self._active_block_id == block_id:
            return
        self.hide_popups()
        if self._active_block_id and self._active_block_id in self._cards_by_id:
            old_card = self._cards_by_id[self._active_block_id]
            old_card.clear_text_selection()
            old_card.set_active(False)
        self._active_block_id = block_id
        if block_id and block_id in self._cards_by_id:
            self._cards_by_id[block_id].set_active(True)
        self._refresh_group_active_highlights()
        self._refresh_add_bar_hint()
        self.active_block_changed.emit(block_id)

    def apply_view_filters(self) -> None:
        self._flow_container.setUpdatesEnabled(False)
        try:
            focus_id = self._focused_char_id
            focus_char = self._project.get_character(focus_id) if (self._project and focus_id) else None
            if focus_char is None:
                focus_id = None

            # Track cards inside collapsed, unmounted scenes so we skip Qt mutations until expanded.
            deferred_card_ids: set[str] = set()
            if not self._dialogue_only:
                for grp in self._scene_groups:
                    if grp.scene_block_id in self._collapsed_scenes and not grp._children_mounted:
                        for c in grp.child_cards:
                            deferred_card_ids.add(c.block.id)

            match_count = 0
            for card in self._cards:
                is_match = False
                if focus_id is not None:
                    is_match = (
                        (card.block.type == "dialogue" and card.block.character_id == focus_id)
                        or block_references_character(card.block.content, focus_id)
                    )
                    if is_match:
                        match_count += 1

                if card.block.id in deferred_card_ids:
                    continue

                if self._dialogue_only:
                    card.setVisible(card.block.type == "dialogue")
                else:
                    card.setVisible(True)

                if focus_id is not None:
                    card.set_speaker_highlighted(is_match)
                    card.set_dimmed(not is_match)
                else:
                    card.set_speaker_highlighted(False)
                    card.set_dimmed(False)

            # Update pre-scene host visibility
            pre_visible = 0
            pre_total = self._pre_scene_layout.count()
            for i in range(pre_total):
                w = self._pre_scene_layout.itemAt(i).widget()
                if w is not None and isinstance(w, BlockCard):
                    if not self._dialogue_only or w.block.type == "dialogue":
                        pre_visible += 1
            self._pre_scene_host.setVisible(pre_visible > 0)

            # Update floating scene group cards (collapse state, lazy mount/reflow, counts)
            for grp in self._scene_groups:
                is_collapsed = grp.scene_block_id in self._collapsed_scenes
                total_children = len(grp.child_cards)
                vis_children = sum(
                    1
                    for c in grp.child_cards
                    if (not self._dialogue_only or c.block.type == "dialogue")
                )
                shot_count = sum(1 for c in grp.child_cards if c.block.type in ("camera", "composition"))
                total_dur = sum(
                    float(c.block.duration_sec or 0.0)
                    for c in grp.child_cards
                    if c.block.type in ("camera", "composition")
                )
                if self._dialogue_only:
                    if vis_children > 0:
                        grp.ensure_children_mounted()
                        grp.set_collapsed(False)
                        self._reflow_group_if_needed(grp)
                    grp.header_frame.setVisible(False)
                    grp.setVisible(vis_children > 0)
                    grp.body_widget.setVisible(vis_children > 0)
                else:
                    grp.set_collapsed(is_collapsed)
                    if not is_collapsed:
                        self._reflow_group_if_needed(grp)
                    grp.header_frame.setVisible(True)
                    grp.setVisible(True)
                    grp.body_widget.setVisible(not is_collapsed)
                grp.update_meta(vis_children, total_children, self._dialogue_only, shot_count, total_dur)

            parts: List[str] = []
            if self._dialogue_only:
                parts.append(tr("filter.dialogue_only_active"))
            if focus_char is not None:
                parts.append(tr("filter.focus_active", name=focus_char.name, count=match_count))

            if parts:
                self._filter_banner_label.setText(" · ".join(parts))
                self._filter_banner.show()
            else:
                self._filter_banner.hide()
        finally:
            self._flow_container.setUpdatesEnabled(True)
        self._update_floating_scroll_nav()

    def set_auto_alternate_speaker(self, enabled: bool) -> None:
        self._auto_alternate_speaker = bool(enabled)

    def set_dialogue_only(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if self._dialogue_only == enabled:
            return
        self._dialogue_only = enabled
        self.apply_view_filters()
        if not enabled:
            QTimer.singleShot(0, self._perform_reflow)

    def set_focused_character(self, char_id: Optional[str]) -> None:
        if self._focused_char_id == char_id:
            return
        self._focused_char_id = char_id
        self.apply_view_filters()

    def retranslate_ui(self, *_: object) -> None:
        self._empty_hint.setText(tr("editor.empty_hint"))
        self._filter_clear_btn.setText(tr("filter.clear"))
        self._asset_strip.retranslate_ui()
        self._add_bar.retranslate_ui()
        self._find_bar.retranslate_ui()
        self._floating_scroll_nav.retranslate_ui()
        for grp in self._scene_groups:
            grp.retranslate_ui()
        self.apply_view_filters()

    def apply_theme(self, *_: object) -> None:
        self._asset_strip.apply_theme()
        self._add_bar.apply_theme()
        self._find_bar.apply_theme()
        self._floating_scroll_nav.apply_theme()
        self._update_floating_scroll_nav()
        if self._find_bar.isVisible() and 0 <= self._search_index < len(self._search_matches):
            bid, fname, s, e = self._search_matches[self._search_index]
            card = self._cards_by_id.get(bid)
            if card is not None:
                card.highlight_search_match(fname, s, e)
