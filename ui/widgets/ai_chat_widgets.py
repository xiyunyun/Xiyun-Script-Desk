"""AI chat bubbles, prompt cards, reasoning box & drag-selection watcher widgets."""

from __future__ import annotations

import re
from typing import List, Optional

import shiboken6
from PySide6.QtCore import QEvent, QObject, QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QMouseEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.ai_markdown import render_markdown_to_html
from core.ai_parser import PromptBlock, split_markdown_and_prompt_segments
from core.ai_sessions import ChatMessage
from core.i18n import tr
from ui.icons import get_icon
from ui.theme import theme_manager
from ui.widgets.hover_button import HoverIconButton


class _ChatSelectionWatcher(QObject):
    """Watches selectable chat QLabels and pops a floating Quote action when text is highlighted."""

    selection_ready = Signal(object, str, QPoint)
    selection_cleared = Signal()

    def eventFilter(self, watched, event) -> bool:  # type: ignore[override]
        et = event.type()
        if et == QEvent.Type.MouseButtonPress:
            self.selection_cleared.emit()
        elif et == QEvent.Type.MouseButtonRelease:
            if hasattr(event, "button") and event.button() == Qt.MouseButton.LeftButton:
                if isinstance(watched, QLabel) and watched.hasSelectedText():
                    sel = watched.selectedText().replace("\u2029", "\n").strip()
                    if len(sel) >= 2:
                        gp = event.globalPosition().toPoint() if hasattr(event, "globalPosition") else watched.mapToGlobal(QPoint(watched.width() // 2, 0))
                        self.selection_ready.emit(watched, sel, gp)
                        return False
                self.selection_cleared.emit()
        elif et == QEvent.Type.KeyRelease:
            if isinstance(watched, QLabel) and watched.hasSelectedText():
                sel = watched.selectedText().replace("\u2029", "\n").strip()
                if len(sel) >= 2:
                    gp = watched.mapToGlobal(QPoint(watched.width() // 2, 0))
                    self.selection_ready.emit(watched, sel, gp)
                    return False
            self.selection_cleared.emit()
        return False


def _collapse_preview(text: str, max_len: int = 120) -> str:
    compact = re.sub(r"\s+", " ", text or "").strip()
    if len(compact) > max_len:
        return compact[: max_len - 1] + "…"
    return compact


def _extract_selected_label_text(labels: List[QLabel]) -> str:
    for lbl in labels:
        if shiboken6.isValid(lbl) and lbl.hasSelectedText():
            sel = lbl.selectedText().replace("\u2029", "\n").strip()
            if sel:
                return sel
    return ""


class _PromptCard(QFrame):
    """Interactive ComfyUI / prompt code block card with one-click Copy feedback."""

    copied_state_changed = Signal(bool)

    def __init__(self, block: PromptBlock, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.block = block
        self.setObjectName("AIPromptCard")
        self.setMinimumWidth(0)
        self._copied = False
        self._reset_timer = QTimer(self)
        self._reset_timer.setSingleShot(True)
        self._reset_timer.setInterval(1500)
        self._reset_timer.timeout.connect(self._reset_copy_btn)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QFrame(self)
        header.setObjectName("AIPromptHeader")
        self._header = header
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(9, 4, 6, 4)
        h_lay.setSpacing(6)

        self._title_lbl = QLabel(f"#{block.index:02d}  {block.title}", header)
        self._title_lbl.setObjectName("AIPromptTitle")
        self._title_lbl.setWordWrap(True)
        self._title_lbl.setMinimumWidth(0)
        h_lay.addWidget(self._title_lbl, 1)

        self._copy_btn = QToolButton(header)
        self._copy_btn.setObjectName("AIPromptCopyBtn")
        self._copy_btn.setProperty("copied", "false")
        self._copy_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._copy_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._copy_btn.clicked.connect(self._on_copy)
        h_lay.addWidget(self._copy_btn)
        root.addWidget(header)

        self._text_lbl = QLabel(block.text, self)
        self._text_lbl.setObjectName("AIPromptText")
        self._text_lbl.setWordWrap(True)
        self._text_lbl.setMinimumWidth(0)
        self._text_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        root.addWidget(self._text_lbl)

        self.apply_theme()

    @property
    def is_copied(self) -> bool:
        return self._copied

    def trigger_copy(self) -> None:
        self._on_copy()

    def _on_copy(self) -> None:
        QApplication.clipboard().setText(self.block.text)
        self._copied = True
        self._copy_btn.setProperty("copied", "true")
        self._copy_btn.style().unpolish(self._copy_btn)
        self._copy_btn.style().polish(self._copy_btn)
        self._refresh_copy_btn()
        self._reset_timer.start()
        self.copied_state_changed.emit(True)

    def _reset_copy_btn(self) -> None:
        self._copied = False
        self._copy_btn.setProperty("copied", "false")
        self._copy_btn.style().unpolish(self._copy_btn)
        self._copy_btn.style().polish(self._copy_btn)
        self._refresh_copy_btn()
        self.copied_state_changed.emit(False)

    def _refresh_copy_btn(self) -> None:
        p = theme_manager.palette
        ic_sz = theme_manager.scaled(12, 10)
        self._copy_btn.setIconSize(QSize(ic_sz, ic_sz))
        if self._copied:
            self._copy_btn.setText(f" {tr('ai.prompt_copied')}")
            self._copy_btn.setIcon(get_icon("check", "#1F7A52", ic_sz, self))
        else:
            self._copy_btn.setText(f" {tr('ai.prompt_copy')}")
            self._copy_btn.setIcon(get_icon("copy", p.text_secondary, ic_sz, self))

    def install_selection_watcher(self, watcher: QObject) -> None:
        self._text_lbl.installEventFilter(watcher)

    def selected_text(self) -> str:
        return _extract_selected_label_text([self._text_lbl])

    def apply_theme(self) -> None:
        self._refresh_copy_btn()


class _UserMessageBubble(QFrame):
    """Right-aligned compact chat bubble for user turns with optional embedded quote block."""

    def __init__(self, text: str, quoted_text: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("AIUserBubble")
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        self._raw_text = text
        self._quoted_text = (quoted_text or "").strip()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(11, 7, 11, 8)
        lay.setSpacing(5)

        self._quote_box: Optional[QFrame] = None
        self._quote_lbl: Optional[QLabel] = None
        if self._quoted_text:
            qb = QFrame(self)
            qb.setObjectName("AIUserQuoteBox")
            qb_lay = QVBoxLayout(qb)
            qb_lay.setContentsMargins(7, 4, 7, 4)
            qb_lay.setSpacing(0)
            ql = QLabel(_collapse_preview(self._quoted_text, 140), qb)
            ql.setObjectName("AIUserQuoteText")
            ql.setWordWrap(True)
            ql.setMinimumWidth(0)
            ql.setToolTip(self._quoted_text)
            qb_lay.addWidget(ql)
            lay.addWidget(qb)
            self._quote_box = qb
            self._quote_lbl = ql

        self._body_lbl = QLabel(text, self)
        self._body_lbl.setObjectName("AIUserText")
        self._body_lbl.setWordWrap(True)
        self._body_lbl.setMinimumWidth(0)
        self._body_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self._body_lbl)

    def install_selection_watcher(self, watcher: QObject) -> None:
        self._body_lbl.installEventFilter(watcher)

    def selected_text(self) -> str:
        return _extract_selected_label_text([self._body_lbl])

    def update_width_limit(self, avail_w: int) -> None:
        self._body_lbl.ensurePolished()
        max_w = max(150, int(avail_w * 0.82))
        fm = QFontMetrics(self._body_lbl.font())
        lines = self._raw_text.splitlines() or [self._raw_text]
        longest = max((fm.horizontalAdvance(ln) for ln in lines), default=24)
        if self._quote_lbl is not None:
            self._quote_lbl.ensurePolished()
            qfm = QFontMetrics(self._quote_lbl.font())
            q_w = qfm.horizontalAdvance(self._quote_lbl.text()) + 20
            longest = max(longest, q_w)
        # 22px horizontal margins + 2px border + 2px rounding guard so short lines stay hugged and crisp
        target_w = max(52, min(max_w, longest + 26))
        self.setFixedWidth(target_w)
        self._body_lbl.setMaximumWidth(max(24, target_w - 22))
        if self._quote_lbl is not None:
            self._quote_lbl.setMaximumWidth(max(24, target_w - 38))
            self._quote_lbl.updateGeometry()
        self._body_lbl.updateGeometry()
        self.updateGeometry()


class _UserMessageRow(QWidget):
    """Right-aligned user turn row with compact top-right metadata, quote/delete icons, and hugged bubble."""

    delete_requested = Signal(object)
    quote_requested = Signal(object)

    def __init__(
        self,
        text: str,
        scope_label: str,
        skill_names: Optional[List[str]] = None,
        image_count: int = 0,
        image_labels: Optional[List[str]] = None,
        script_edit: bool = False,
        quoted_text: str = "",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("AIUserRow")
        self.setMinimumWidth(0)
        self.message_obj: Optional[ChatMessage] = None
        self.paired_assistant_row: Optional["_AssistantMessageRow"] = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 4, 0, 0)
        root.setSpacing(3)

        meta_parts = [scope_label]
        if skill_names:
            meta_parts.append(" / ".join(skill_names))
        if image_labels:
            meta_parts.append(" · ".join(image_labels))
        elif image_count > 0:
            meta_parts.append(tr("ai.vision_chip_fmt", count=image_count))
        if script_edit:
            meta_parts.append(tr("ai.script_edit_chip"))

        meta_text = " · ".join(p for p in meta_parts if p)
        self._meta_lbl: Optional[QLabel] = None
        if meta_text:
            meta_row = QHBoxLayout()
            meta_row.setContentsMargins(0, 0, 2, 0)
            meta_row.setSpacing(0)
            meta_row.addStretch(1)
            self._meta_lbl = QLabel(meta_text, self)
            self._meta_lbl.setObjectName("AIUserMeta")
            self._meta_lbl.setWordWrap(True)
            self._meta_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self._meta_lbl.setMinimumWidth(0)
            meta_row.addWidget(self._meta_lbl, 0, Qt.AlignmentFlag.AlignRight)
            root.addLayout(meta_row)

        bubble_row = QHBoxLayout()
        bubble_row.setContentsMargins(0, 0, 0, 0)
        bubble_row.setSpacing(4)
        bubble_row.addStretch(1)

        actions_row = QHBoxLayout()
        actions_row.setContentsMargins(0, 0, 0, 0)
        actions_row.setSpacing(2)
        self._quote_btn = HoverIconButton("quote", size=11, normal_color_attr="text_muted", parent=self)
        self._quote_btn.clicked.connect(lambda: self.quote_requested.emit(self))
        self._delete_btn = HoverIconButton("trash", size=11, normal_color_attr="text_muted", danger=True, parent=self)
        self._delete_btn.clicked.connect(lambda: self.delete_requested.emit(self))
        for btn in (self._quote_btn, self._delete_btn):
            sp = btn.sizePolicy()
            sp.setRetainSizeWhenHidden(True)
            btn.setSizePolicy(sp)
            btn.hide()
            actions_row.addWidget(btn, 0)
        bubble_row.addLayout(actions_row)

        self.bubble = _UserMessageBubble(text, quoted_text=quoted_text, parent=self)
        bubble_row.addWidget(self.bubble, 0, Qt.AlignmentFlag.AlignRight)
        root.addLayout(bubble_row)
        self.retranslate_ui()

    def _set_actions_visible(self, visible: bool) -> None:
        self._quote_btn.setVisible(visible)
        self._delete_btn.setVisible(visible)

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self._set_actions_visible(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._set_actions_visible(False)
        super().leaveEvent(event)

    def install_selection_watcher(self, watcher: QObject) -> None:
        self.bubble.install_selection_watcher(watcher)

    def selected_text(self) -> str:
        return self.bubble.selected_text()

    def update_width_limit(self, avail_w: int) -> None:
        safe_w = max(180, int(avail_w))
        if self._meta_lbl is not None:
            self._meta_lbl.setMaximumWidth(max(150, int(safe_w * 0.88)))
        self.bubble.update_width_limit(max(160, safe_w - 50))
        self.updateGeometry()

    def retranslate_ui(self) -> None:
        self._quote_btn.setToolTip(tr("ai.quote_msg_tip"))
        self._delete_btn.setToolTip(tr("ai.delete_turn_tip"))

    def apply_theme(self) -> None:
        self._quote_btn.refresh_icon()
        self._delete_btn.refresh_icon()


class _AssistantMessageCard(QFrame):
    """Live Rich-HTML Markdown streaming card with collapsible reasoning & prompt cards."""

    export_txt_requested = Signal(str, str)
    insert_script_requested = Signal(str)
    prompt_copy_state_changed = Signal()

    def __init__(
        self,
        message_id: str,
        scene_hint: str = "",
        show_convert_action: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.message_id = message_id
        self.scene_hint = scene_hint
        self._show_convert_action = bool(show_convert_action)
        self.setObjectName("AIAssistantCard")
        self.setMinimumWidth(0)
        self.reasoning_text = ""
        self.content_text = ""
        self.error_text = ""
        self._reasoning_expanded = False
        self._finished = False
        self._prompt_cards: List[_PromptCard] = []
        self._prose_entries: List[tuple[QLabel, str]] = []
        self._selection_watcher: Optional[QObject] = None
        self._copy_reset_timer = QTimer(self)
        self._copy_reset_timer.setSingleShot(True)
        self._copy_reset_timer.setInterval(1500)
        self._copy_reset_timer.timeout.connect(self._reset_copy_all)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(7)

        self._reasoning_toggle = QToolButton(self)
        self._reasoning_toggle.setObjectName("AIReasoningToggle")
        self._reasoning_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self._reasoning_toggle.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._reasoning_toggle.setText(tr("ai.reasoning_show"))
        self._reasoning_toggle.clicked.connect(self._toggle_reasoning)
        self._reasoning_toggle.hide()
        root.addWidget(self._reasoning_toggle)

        self._reasoning_box = QLabel(self)
        self._reasoning_box.setObjectName("AIReasoningBox")
        self._reasoning_box.setWordWrap(True)
        self._reasoning_box.setMinimumWidth(0)
        self._reasoning_box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._reasoning_box.hide()
        root.addWidget(self._reasoning_box)

        # ALWAYS RichText so raw Markdown symbols (###, **, ```) never flash during streaming!
        self._stream_lbl = QLabel(self)
        self._stream_lbl.setObjectName("AIAssistantText")
        self._stream_lbl.setTextFormat(Qt.TextFormat.RichText)
        self._stream_lbl.setWordWrap(True)
        self._stream_lbl.setMinimumWidth(0)
        self._stream_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._stream_lbl.setText(
            f'<span style="color:{theme_manager.palette.text_muted};">{tr("ai.thinking")}</span>'
        )
        root.addWidget(self._stream_lbl)

        self._segments_host = QWidget(self)
        self._segments_host.setMinimumWidth(0)
        self._segments_layout = QVBoxLayout(self._segments_host)
        self._segments_layout.setContentsMargins(0, 0, 0, 0)
        self._segments_layout.setSpacing(8)
        self._segments_host.hide()
        root.addWidget(self._segments_host)

        self._error_lbl = QLabel(self)
        self._error_lbl.setObjectName("AIErrorCard")
        self._error_lbl.setWordWrap(True)
        self._error_lbl.setMinimumWidth(0)
        self._error_lbl.hide()
        root.addWidget(self._error_lbl)

        self._actions_row = QHBoxLayout()
        self._actions_row.setContentsMargins(0, 3, 0, 0)
        self._actions_row.setSpacing(6)

        self._copy_all_btn = QToolButton(self)
        self._copy_all_btn.setObjectName("AIMsgActionBtn")
        self._copy_all_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._copy_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._copy_all_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._copy_all_btn.clicked.connect(self._on_copy_all)

        self._export_btn = QToolButton(self)
        self._export_btn.setObjectName("AIMsgActionBtn")
        self._export_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._export_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._export_btn.clicked.connect(
            lambda: self.export_txt_requested.emit(self.content_text, self.scene_hint)
        )

        self._insert_btn = QToolButton(self)
        self._insert_btn.setObjectName("AIMsgActionBtn")
        self._insert_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._insert_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._insert_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._insert_btn.clicked.connect(
            lambda: self.insert_script_requested.emit(self.content_text)
        )

        self._insert_btn.setVisible(self._show_convert_action)
        self._actions_row.addWidget(self._copy_all_btn)
        self._actions_row.addWidget(self._export_btn)
        self._actions_row.addWidget(self._insert_btn)
        self._actions_row.addStretch(1)
        self._actions_host = QWidget(self)
        self._actions_host.setLayout(self._actions_row)
        self._actions_host.hide()
        root.addWidget(self._actions_host)

        self.apply_theme()
        self.retranslate_ui()

    def _toggle_reasoning(self) -> None:
        self._reasoning_expanded = not self._reasoning_expanded
        self._reasoning_box.setVisible(self._reasoning_expanded)
        self._reasoning_toggle.setText(
            tr("ai.reasoning_hide" if self._reasoning_expanded else "ai.reasoning_show")
        )

    def _render_html(self, md_text: str, streaming: bool) -> str:
        return render_markdown_to_html(
            md_text, theme_manager.palette, scale=theme_manager.scale, streaming=streaming
        )

    def refresh_streaming(self) -> None:
        if self.reasoning_text:
            self._reasoning_toggle.show()
            self._reasoning_box.setText(self.reasoning_text.strip())
            if not self.content_text and not self._reasoning_expanded:
                self._reasoning_toggle.setText(f"{tr('ai.reasoning_label')} ({tr('ai.thinking')})")
            else:
                self._reasoning_toggle.setText(
                    tr("ai.reasoning_hide" if self._reasoning_expanded else "ai.reasoning_show")
                )
        if self.content_text:
            self._stream_lbl.setText(self._render_html(self.content_text, streaming=True))
        elif self.reasoning_text:
            self._stream_lbl.setText(
                f'<span style="color:{theme_manager.palette.text_muted};">{tr("ai.thinking")}</span>'
            )

    def set_finished(self, full_reasoning: str, full_content: str) -> None:
        self._finished = True
        self.reasoning_text = full_reasoning
        self.content_text = full_content
        if full_reasoning:
            self._reasoning_toggle.show()
            self._reasoning_box.setText(full_reasoning.strip())
            self._reasoning_toggle.setText(
                tr("ai.reasoning_hide" if self._reasoning_expanded else "ai.reasoning_show")
            )
        self._render_final_segments()
        self._actions_host.setVisible(bool(full_content.strip()))

    def set_error(self, error_text: str) -> None:
        self._finished = True
        self.error_text = error_text
        self._stream_lbl.setVisible(bool(self.content_text.strip()))
        self._error_lbl.setText(error_text)
        self._error_lbl.show()
        self._actions_host.setVisible(bool(self.content_text.strip()))

    def _clear_segments(self) -> None:
        while self._segments_layout.count():
            item = self._segments_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._prompt_cards.clear()
        self._prose_entries.clear()

    def _render_final_segments(self) -> None:
        self._clear_segments()
        text = self.content_text.strip()
        if not text:
            self._stream_lbl.setText(
                f'<span style="color:{theme_manager.palette.text_muted};">{tr("ai.stopped_note")}</span>'
            )
            self._stream_lbl.show()
            self._segments_host.hide()
            return

        segments = split_markdown_and_prompt_segments(text)
        has_prompt = any(kind == "prompt" for kind, _ in segments)
        if not has_prompt:
            self._stream_lbl.setText(self._render_html(text, streaming=False))
            self._stream_lbl.show()
            self._segments_host.hide()
            return

        self._stream_lbl.hide()
        for kind, payload in segments:
            if kind == "text":
                raw_md = str(payload)
                lbl = QLabel(self._segments_host)
                lbl.setObjectName("AIAssistantText")
                lbl.setTextFormat(Qt.TextFormat.RichText)
                lbl.setWordWrap(True)
                lbl.setMinimumWidth(0)
                lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                lbl.setText(self._render_html(raw_md, streaming=False))
                if self._selection_watcher is not None:
                    lbl.installEventFilter(self._selection_watcher)
                self._segments_layout.addWidget(lbl)
                self._prose_entries.append((lbl, raw_md))
            elif kind == "prompt" and isinstance(payload, PromptBlock):
                card = _PromptCard(payload, self._segments_host)
                card.copied_state_changed.connect(lambda _c: self.prompt_copy_state_changed.emit())
                if self._selection_watcher is not None:
                    card.install_selection_watcher(self._selection_watcher)
                self._segments_layout.addWidget(card)
                self._prompt_cards.append(card)
        self._segments_host.show()

    def install_selection_watcher(self, watcher: QObject) -> None:
        self._selection_watcher = watcher
        self._stream_lbl.installEventFilter(watcher)
        self._reasoning_box.installEventFilter(watcher)
        for lbl, _raw in self._prose_entries:
            if shiboken6.isValid(lbl):
                lbl.installEventFilter(watcher)
        for pc in self._prompt_cards:
            if shiboken6.isValid(pc):
                pc.install_selection_watcher(watcher)

    def selected_text(self) -> str:
        sel = _extract_selected_label_text(
            [self._stream_lbl, self._reasoning_box] + [lbl for lbl, _ in self._prose_entries]
        )
        if sel:
            return sel
        for pc in self._prompt_cards:
            if shiboken6.isValid(pc):
                psel = pc.selected_text()
                if psel:
                    return psel
        return ""

    def prompt_cards(self) -> List[_PromptCard]:
        return self._prompt_cards

    def _on_copy_all(self) -> None:
        QApplication.clipboard().setText(self.content_text)
        self._copy_all_btn.setText(f" {tr('ai.prompt_copied')}")
        self._copy_all_btn.setIcon(
            get_icon("check", "#1F7A52", theme_manager.scaled(12, 10), self)
        )
        self._copy_reset_timer.start()

    def _reset_copy_all(self) -> None:
        p = theme_manager.palette
        ic_sz = theme_manager.scaled(12, 10)
        self._copy_all_btn.setText(f" {tr('ai.action_copy_all')}")
        self._copy_all_btn.setIcon(get_icon("copy", p.text_secondary, ic_sz, self))

    def retranslate_ui(self) -> None:
        self._copy_all_btn.setText(f" {tr('ai.action_copy_all')}")
        self._export_btn.setText(f" {tr('ai.action_export_txt')}")
        self._insert_btn.setText(f" {tr('ai.action_insert_script')}")
        if self.reasoning_text:
            self._reasoning_toggle.setText(
                tr("ai.reasoning_hide" if self._reasoning_expanded else "ai.reasoning_show")
            )
        for pc in self._prompt_cards:
            pc._refresh_copy_btn()

    def apply_theme(self) -> None:
        p = theme_manager.palette
        ic_sz = theme_manager.scaled(12, 10)
        for btn, icon_name in (
            (self._copy_all_btn, "copy"),
            (self._export_btn, "file_text"),
            (self._insert_btn, "insert_below"),
        ):
            btn.setIconSize(QSize(ic_sz, ic_sz))
            btn.setIcon(get_icon(icon_name, p.text_secondary, ic_sz, self))
        if self._finished:
            if self._prose_entries:
                for lbl, raw_md in self._prose_entries:
                    lbl.setText(self._render_html(raw_md, streaming=False))
            elif self.content_text.strip():
                self._stream_lbl.setText(self._render_html(self.content_text.strip(), streaming=False))
        elif self.content_text:
            self._stream_lbl.setText(self._render_html(self.content_text, streaming=True))
        for pc in self._prompt_cards:
            pc.apply_theme()


class _AssistantMessageRow(QWidget):
    """Left-aligned assistant turn row with compact avatar header, Quote/Delete actions, and right breathing margin."""

    delete_requested = Signal(object)
    quote_requested = Signal(object)

    def __init__(self, card: _AssistantMessageCard, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("AIAssistantRow")
        self.setMinimumWidth(0)
        self.card = card
        self.message_obj: Optional[ChatMessage] = None
        self.paired_user_row: Optional[_UserMessageRow] = None

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(0, 2, theme_manager.scaled(20, 12), 0)
        self._root.setSpacing(4)

        hdr = QHBoxLayout()
        hdr.setContentsMargins(2, 0, 2, 0)
        hdr.setSpacing(5)
        self._avatar_lbl = QLabel(self)
        self._avatar_lbl.setObjectName("AIAssistantAvatar")
        self._avatar_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hdr.addWidget(self._avatar_lbl, 0)
        self._role_lbl = QLabel(tr("ai.panel_title"), self)
        self._role_lbl.setObjectName("AIAssistantRoleLbl")
        hdr.addWidget(self._role_lbl, 0)
        hdr.addStretch(1)

        self._quote_btn = HoverIconButton("quote", size=12, normal_color_attr="text_muted", parent=self)
        self._quote_btn.clicked.connect(lambda: self.quote_requested.emit(self))
        self._delete_btn = HoverIconButton("trash", size=12, normal_color_attr="text_muted", danger=True, parent=self)
        self._delete_btn.clicked.connect(lambda: self.delete_requested.emit(self))
        self._hovered = False
        self._streaming = False
        for btn in (self._quote_btn, self._delete_btn):
            sp = btn.sizePolicy()
            sp.setRetainSizeWhenHidden(True)
            btn.setSizePolicy(sp)
            hdr.addWidget(btn, 0)
        self._sync_action_visibility()
        self._root.addLayout(hdr)

        card.setParent(self)
        self._root.addWidget(card)
        self._refresh_header_style()
        self.retranslate_ui()

    def _sync_action_visibility(self) -> None:
        show = self._hovered and not self._streaming
        self._quote_btn.setVisible(show)
        self._delete_btn.setVisible(show)

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self._hovered = True
        self._sync_action_visibility()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hovered = False
        self._sync_action_visibility()
        super().leaveEvent(event)

    def set_streaming(self, streaming: bool) -> None:
        self._streaming = bool(streaming)
        self._quote_btn.setEnabled(not self._streaming)
        self._delete_btn.setEnabled(not self._streaming)
        self._sync_action_visibility()

    def selected_text(self) -> str:
        return self.card.selected_text()

    def _refresh_header_style(self) -> None:
        p = theme_manager.palette
        av_sz = theme_manager.scaled(19, 15)
        ic_sz = theme_manager.scaled(11, 9)
        self._root.setContentsMargins(0, 2, theme_manager.scaled(20, 12), 0)
        self._avatar_lbl.setFixedSize(av_sz, av_sz)
        self._avatar_lbl.setPixmap(get_icon("sparkles", p.accent, ic_sz, self).pixmap(QSize(ic_sz, ic_sz)))
        self._quote_btn.refresh_icon()
        self._delete_btn.refresh_icon()

    def retranslate_ui(self) -> None:
        self._role_lbl.setText(tr("ai.panel_title"))
        self._quote_btn.setToolTip(tr("ai.quote_msg_tip"))
        self._delete_btn.setToolTip(tr("ai.delete_turn_tip"))
        self.card.retranslate_ui()

    def apply_theme(self) -> None:
        self._refresh_header_style()
        self.card.apply_theme()
