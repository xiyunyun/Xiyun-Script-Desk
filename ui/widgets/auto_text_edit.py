"""Compact auto-sizing QTextEdit with natural Enter, inline pills, and wheel pass-through."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Callable, Dict, Optional

from PySide6.QtCore import QMimeData, QRect, Qt, QTimer, Signal
from PySide6.QtGui import (
    QContextMenuEvent,
    QFocusEvent,
    QKeyEvent,
    QKeySequence,
    QResizeEvent,
    QShowEvent,
    QTextCursor,
    QTextOption,
    QWheelEvent,
)
from PySide6.QtWidgets import QFrame, QSizePolicy, QTextEdit, QWidget

from core.models import CharacterAsset
from ui.theme import theme_manager
from ui.widgets.inline_pill import (
    hydrate_document_from_tokens,
    insert_pill_at_cursor,
    refresh_document_pills,
    serialize_document_to_tokens,
)


class AutoTextEdit(QTextEdit):
    """Multi-line document editor that expands vertically to fit wrapped content & inline pills.

    - Plain Enter inserts a normal newline (like txt / md / AI workbench).
    - Ctrl+Enter requests creating a new block below.
    - Enforces plain-text paste (strips HTML/foreign styles from Word/web).
    - Ignores wheel events so parent EditorCanvas scrolls seamlessly.
    """

    height_changed = Signal(int)
    move_up_requested = Signal()
    move_down_requested = Signal()
    duplicate_requested = Signal()       # Ctrl+D
    focused_in = Signal()
    new_block_requested = Signal()       # Ctrl+Enter
    tab_pressed = Signal(bool)           # shift_held
    backspace_on_empty = Signal()
    navigate_prev_requested = Signal()
    navigate_next_requested = Signal()
    undo_requested = Signal()
    redo_requested = Signal()
    escape_pressed = Signal()

    def __init__(
        self,
        min_lines: int = 1,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._min_lines = max(1, int(min_lines))
        self._last_text_width: int = -1
        self._last_height: int = -1
        self._popup_key_handler: Optional[Callable[[QKeyEvent], bool]] = None

        self.setObjectName("BlockTextEdit")
        self.setAcceptRichText(False)
        self.setUndoRedoEnabled(False)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setTabChangesFocus(False)
        self.document().setDocumentMargin(1)

        self.document().contentsChanged.connect(self.recalculate_height)
        self.recalculate_height()

    def set_popup_key_handler(self, handler: Optional[Callable[[QKeyEvent], bool]]) -> None:
        self._popup_key_handler = handler

    def insertFromMimeData(self, source: QMimeData) -> None:  # type: ignore[override]
        if source.hasText():
            self.insertPlainText(source.text())

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:  # type: ignore[override]
        menu = self.createStandardContextMenu(event.pos())
        acts = menu.actions()
        # Qt standard QTextEdit menu: [Undo, Redo, Sep, Cut, Copy, Paste, Delete, Sep, Select All]
        if len(acts) >= 3 and acts[2].isSeparator():
            for act, sig in ((acts[0], self.undo_requested), (acts[1], self.redo_requested)):
                try:
                    act.disconnect()
                except (RuntimeError, TypeError):
                    pass
                act.setEnabled(True)
                act.triggered.connect(lambda _checked=False, s=sig: s.emit())
        menu.exec(event.globalPos())
        menu.deleteLater()

    def wheelEvent(self, event: QWheelEvent) -> None:  # type: ignore[override]
        event.ignore()

    def get_tokenized_text(self) -> str:
        return serialize_document_to_tokens(self.document())

    def set_tokenized_text_silent(
        self,
        tokenized_text: str,
        characters_map: Dict[str, CharacterAsset],
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    ) -> None:
        dpr = max(1.0, float(self.devicePixelRatioF()))
        self.blockSignals(True)
        self.document().blockSignals(True)
        try:
            hydrate_document_from_tokens(
                self,
                tokenized_text,
                characters_map,
                resolve_image_path,
                dpr,
                theme_manager.theme,
            )
        finally:
            self.document().blockSignals(False)
            self.blockSignals(False)
        self.recalculate_height()

    def insert_inline_pill(
        self,
        char: CharacterAsset,
        image_path: Optional[Path],
        add_trailing_space: bool = True,
    ) -> None:
        dpr = max(1.0, float(self.devicePixelRatioF()))
        insert_pill_at_cursor(
            self,
            char,
            image_path,
            dpr,
            theme_manager.theme,
            add_trailing_space=add_trailing_space,
        )
        self.recalculate_height()

    def refresh_inline_pills(
        self,
        characters_map: Dict[str, CharacterAsset],
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    ) -> None:
        dpr = max(1.0, float(self.devicePixelRatioF()))
        refresh_document_pills(
            self,
            characters_map,
            resolve_image_path,
            dpr,
            theme_manager.theme,
        )
        self.recalculate_height()

    def is_on_first_visual_line(self) -> bool:
        cursor = self.textCursor()
        cur_top = self.cursorRect(cursor).top()
        probe = QTextCursor(cursor)
        moved = probe.movePosition(QTextCursor.MoveOperation.Up)
        if not moved:
            return True
        return self.cursorRect(probe).top() >= cur_top

    def is_on_last_visual_line(self) -> bool:
        cursor = self.textCursor()
        cur_top = self.cursorRect(cursor).top()
        probe = QTextCursor(cursor)
        moved = probe.movePosition(QTextCursor.MoveOperation.Down)
        if not moved:
            return True
        return self.cursorRect(probe).top() <= cur_top

    def cursor_global_rect(self) -> QRect:
        local = self.cursorRect()
        top_left = self.viewport().mapToGlobal(local.topLeft())
        return QRect(top_left, local.size())

    def keyPressEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        # 1. Active @ / popup gets first chance (Enter confirms popup, Up/Down selects, Esc closes)
        if self._popup_key_handler is not None and self._popup_key_handler(event):
            event.accept()
            return

        key = event.key()
        mods = event.modifiers()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        alt = bool(mods & Qt.KeyboardModifier.AltModifier)

        # 2. Global Undo / Redo
        if event.matches(QKeySequence.StandardKey.Undo) or (ctrl and not shift and not alt and key == Qt.Key.Key_Z):
            self.undo_requested.emit()
            event.accept()
            return
        if (
            event.matches(QKeySequence.StandardKey.Redo)
            or (ctrl and not alt and key == Qt.Key.Key_Y)
            or (ctrl and shift and not alt and key == Qt.Key.Key_Z)
        ):
            self.redo_requested.emit()
            event.accept()
            return

        # 3. Duplicate current block (Ctrl+D)
        if ctrl and not shift and not alt and key == Qt.Key.Key_D:
            self.duplicate_requested.emit()
            event.accept()
            return

        # 3b. Block reorder (Alt+Up/Down or Ctrl+Shift+Up/Down)
        if (alt and not ctrl and not shift) or (ctrl and shift and not alt):
            if key == Qt.Key.Key_Up:
                self.move_up_requested.emit()
                event.accept()
                return
            if key == Qt.Key.Key_Down:
                self.move_down_requested.emit()
                event.accept()
                return

        # 4. Ctrl+Enter creates new block; plain Enter inserts normal newline!
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if ctrl and not alt:
                self.new_block_requested.emit()
                event.accept()
                return
            # Plain Enter or Shift+Enter -> natural newline inside current block
            self.insertPlainText("\n")
            event.accept()
            return

        # 5. Tab / Shift+Tab
        if key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            self.tab_pressed.emit(shift or key == Qt.Key.Key_Backtab)
            event.accept()
            return

        # 6. Backspace on empty block
        if key == Qt.Key.Key_Backspace and not ctrl and not shift and not alt:
            if not self.get_tokenized_text() and not self.textCursor().hasSelection():
                self.backspace_on_empty.emit()
                event.accept()
                return

        # 7. Cross-block Up / Down navigation on first / last visual line
        if key == Qt.Key.Key_Up and not ctrl and not shift and not alt:
            if self.is_on_first_visual_line():
                self.navigate_prev_requested.emit()
                event.accept()
                return
        if key == Qt.Key.Key_Down and not ctrl and not shift and not alt:
            if self.is_on_last_visual_line():
                self.navigate_next_requested.emit()
                event.accept()
                return

        # 8. Escape
        if key == Qt.Key.Key_Escape:
            self.escape_pressed.emit()
            event.accept()
            return

        super().keyPressEvent(event)

    def clear_selection(self) -> None:
        """Collapse any active text selection without modifying document content."""
        cursor = self.textCursor()
        if cursor.hasSelection():
            cursor.clearSelection()
            self.setTextCursor(cursor)

    def focusInEvent(self, event: QFocusEvent) -> None:  # type: ignore[override]
        super().focusInEvent(event)
        self.focused_in.emit()

    def focusOutEvent(self, event: QFocusEvent) -> None:  # type: ignore[override]
        super().focusOutEvent(event)
        if event.reason() not in (
            Qt.FocusReason.PopupFocusReason,
            Qt.FocusReason.MenuBarFocusReason,
        ):
            self.clear_selection()

    def showEvent(self, event: QShowEvent) -> None:  # type: ignore[override]
        super().showEvent(event)
        QTimer.singleShot(0, self.recalculate_height)

    def resizeEvent(self, event: QResizeEvent) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.recalculate_height()

    def set_plain_text_silent(self, text: str) -> None:
        self.blockSignals(True)
        self.document().blockSignals(True)
        try:
            self.setPlainText(text)
        finally:
            self.document().blockSignals(False)
            self.blockSignals(False)
        self.recalculate_height()

    def recalculate_height(self) -> None:
        margins = self.contentsMargins()
        margin_v = margins.top() + margins.bottom()
        margin_h = margins.left() + margins.right()

        vp_w = self.viewport().width()
        if vp_w <= 0:
            vp_w = self.width() - margin_h
        min_h = max(
            int(math.ceil(self.fontMetrics().lineSpacing() * self._min_lines)) + 6,
            theme_manager.scaled(24, 18),
        )
        if vp_w < 40:
            if min_h != self._last_height:
                self._last_height = min_h
                self.setMinimumHeight(min_h)
                self.setMaximumHeight(min_h)
                self.updateGeometry()
            return

        doc = self.document()
        if vp_w != self._last_text_width:
            self._last_text_width = vp_w
            doc.setTextWidth(float(vp_w))

        doc_h = int(math.ceil(doc.documentLayout().documentSize().height()))
        # Ensure scaled inline pills never clip vertically
        has_img = "\ufffc" in self.toPlainText()
        floor_h = max(min_h, theme_manager.scaled(28, 22) if has_img else min_h)
        target_h = max(floor_h, doc_h + margin_v + 2)

        if target_h != self._last_height:
            self._last_height = target_h
            self.setMinimumHeight(target_h)
            self.setMaximumHeight(target_h)
            self.updateGeometry()
            self.height_changed.emit(target_h)
