"""Right-side collapsible AI Assistant & ComfyUI Prompt Workflow drawer."""

from __future__ import annotations

import re
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFocusEvent, QInputMethodEvent, QKeyEvent, QMouseEvent, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.ai_client import AIClientService, AIProfile
from core.ai_context import (
    build_script_context,
    describe_active_block,
    list_project_scenes,
    summarize_context_preview,
)
from core.ai_markdown import render_markdown_to_html
from core.ai_parser import (
    PromptBlock,
    export_prompts_to_txt,
    extract_prompt_blocks,
    split_markdown_and_prompt_segments,
)
from core.ai_sessions import (
    AISessionStore,
    ChatMessage,
    ChatSession,
    create_session,
    derive_session_title,
)
from core.ai_skills import AISkill, SkillManager
from core.config import ConfigManager
from core.i18n import i18n, tr
from core.models import ScriptProject
from core.storage import StorageManager
from ui.icons import get_icon
from ui.skill_manager_dialog import SkillManagerDialog
from ui.theme import theme_manager
from ui.widgets.custom_dialogs import StyledMessageDialog
from ui.widgets.hover_button import HoverIconButton
from ui.widgets.persistent_popup import PersistentMenu, PersistentOverlay

_SAFE_FILE_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


class _FlowLayout(QLayout):
    """Minimal wrapping flow layout for multi-select Skill tag pills inside the composer."""

    def __init__(self, parent: Optional[QWidget] = None, spacing: int = 5) -> None:
        super().__init__(parent)
        self._items: List[QLayoutItem] = []
        self._h_space = spacing
        self._v_space = spacing

    def addItem(self, item: QLayoutItem) -> None:  # type: ignore[override]
        self._items.append(item)

    def count(self) -> int:  # type: ignore[override]
        return len(self._items)

    def itemAt(self, index: int) -> Optional[QLayoutItem]:  # type: ignore[override]
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int) -> Optional[QLayoutItem]:  # type: ignore[override]
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self) -> Qt.Orientation:  # type: ignore[override]
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # type: ignore[override]
        return True

    def heightForWidth(self, width: int) -> int:  # type: ignore[override]
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:  # type: ignore[override]
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:  # type: ignore[override]
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # type: ignore[override]
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        size += QSize(m.left() + m.right(), m.top() + m.bottom())
        return size

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        m = self.contentsMargins()
        eff = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x = eff.x()
        y = eff.y()
        line_h = 0
        for item in self._items:
            sz = item.sizeHint()
            next_x = x + sz.width()
            if line_h > 0 and next_x > eff.right() + 1:
                x = eff.x()
                y = y + line_h + self._v_space
                next_x = x + sz.width()
                line_h = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), sz))
            x = next_x + self._h_space
            line_h = max(line_h, sz.height())
        return y + line_h - rect.y() + m.bottom()


class _SkillTagPill(QFrame):
    """Removable Skill tag pill rendered directly inside the composer input box."""

    remove_requested = Signal(str)

    def __init__(self, skill: AISkill, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.skill_id = skill.id
        self.setObjectName("AISkillTagPill")
        self.setToolTip(skill.description or skill.name)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(7, 2, 4, 2)
        lay.setSpacing(4)

        self._icon_lbl = QLabel(self)
        self._icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._icon_lbl)

        self._text_lbl = QLabel(skill.name, self)
        self._text_lbl.setObjectName("AISkillTagLabel")
        lay.addWidget(self._text_lbl)

        self._rm_btn = QToolButton(self)
        self._rm_btn.setObjectName("AISkillTagRemove")
        self._rm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._rm_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._rm_btn.setFixedSize(16, 16)
        self._rm_btn.clicked.connect(lambda: self.remove_requested.emit(self.skill_id))
        lay.addWidget(self._rm_btn)

        self.apply_theme()

    def apply_theme(self) -> None:
        p = theme_manager.palette
        ic_sz = theme_manager.scaled(11, 9)
        rm_sz = theme_manager.scaled(16, 13)
        self._icon_lbl.setPixmap(get_icon("wand", p.accent, ic_sz, self).pixmap(QSize(ic_sz, ic_sz)))
        self._rm_btn.setFixedSize(rm_sz, rm_sz)
        self._rm_btn.setIconSize(QSize(max(8, ic_sz - 1), max(8, ic_sz - 1)))
        self._rm_btn.setIcon(get_icon("win_close", p.text_secondary, max(8, ic_sz - 1), self))


class _SessionRow(QFrame):
    """Clickable saved conversation row inside _SessionHistoryOverlay with inline delete."""

    selected = Signal(str)
    delete_requested = Signal(str)

    def __init__(self, session: ChatSession, is_active: bool, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.session_id = session.id
        self.setObjectName("AISessionRow")
        self.setProperty("active", "true" if is_active else "false")
        self.setProperty("hovered", "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 6, 5, 6)
        lay.setSpacing(6)

        p = theme_manager.palette
        if is_active:
            chk = QLabel(self)
            chk.setFixedSize(14, 14)
            chk.setPixmap(get_icon("check", p.accent, 13, self).pixmap(QSize(13, 13)))
            lay.addWidget(chk, 0)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(1)
        title_lbl = QLabel(session.title, self)
        title_lbl.setStyleSheet(
            f"font-size: 12px; font-weight: {'700' if is_active else '600'}; "
            f"color: {p.accent if is_active else p.text_primary};"
        )
        title_lbl.setMinimumWidth(0)
        meta_lbl = QLabel(tr("ai.session_msg_count", count=len(session.messages)), self)
        meta_lbl.setStyleSheet(f"font-size: 10.5px; color: {p.text_muted};")
        text_col.addWidget(title_lbl)
        text_col.addWidget(meta_lbl)
        lay.addLayout(text_col, 1)

        self._del_btn = HoverIconButton(
            "trash", size=12, normal_color_attr="text_muted", danger=True, parent=self
        )
        self._del_btn.setToolTip(tr("ai.session_delete_title"))
        self._del_btn.clicked.connect(lambda: self.delete_requested.emit(self.session_id))
        lay.addWidget(self._del_btn, 0)

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self.setProperty("hovered", "true")
        self.style().unpolish(self)
        self.style().polish(self)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self.setProperty("hovered", "false")
        self.style().unpolish(self)
        self.style().polish(self)
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if child is not self._del_btn:
                self.selected.emit(self.session_id)
                event.accept()
                return
        super().mouseReleaseEvent(event)


class _SessionHistoryOverlay(PersistentOverlay):
    """Screenshot-safe floating history list showing saved project conversations."""

    session_selected = Signal(str)
    session_delete_requested = Signal(str)

    def __init__(self, host_window: QWidget, anchor: QWidget) -> None:
        super().__init__(host_window, anchor=anchor)
        self._auto_destroy_on_close = True
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 4, 6, 8)
        outer.setSpacing(0)

        self._surface = QFrame(self)
        self._surface.setObjectName("PersistentMenu")
        shadow = QGraphicsDropShadowEffect(self._surface)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 5)
        shadow.setColor(QColor(0, 0, 0, 50 if theme_manager.theme == "light" else 130))
        self._surface.setGraphicsEffect(shadow)

        surf_lay = QVBoxLayout(self._surface)
        surf_lay.setContentsMargins(6, 6, 6, 6)
        surf_lay.setSpacing(4)

        hdr = QLabel(tr("ai.session_history_section"), self._surface)
        hdr.setObjectName("PersistentMenuSection")
        surf_lay.addWidget(hdr)

        self._scroll = QScrollArea(self._surface)
        self._scroll.setObjectName("TransparentScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._host = QWidget(self._scroll)
        self._host.setObjectName("TransparentHost")
        self._lay = QVBoxLayout(self._host)
        self._lay.setContentsMargins(1, 1, 1, 1)
        self._lay.setSpacing(3)
        self._scroll.setWidget(self._host)
        surf_lay.addWidget(self._scroll)
        outer.addWidget(self._surface)

    def populate(self, sessions: List[ChatSession], active_id: str, width: int) -> None:
        saved = [s for s in sessions if s.messages]
        if not saved:
            empty = QLabel(tr("ai.session_empty_history"), self._host)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet(f"color: {theme_manager.palette.text_muted}; padding: 14px;")
            self._lay.addWidget(empty)
        else:
            for sess in sorted(saved, key=lambda s: s.updated_at, reverse=True):
                row = _SessionRow(sess, is_active=(sess.id == active_id), parent=self._host)
                row.selected.connect(self._on_pick)
                row.delete_requested.connect(self._on_delete)
                self._lay.addWidget(row)
        self._lay.activate()
        self._host.adjustSize()
        target_w = max(250, min(380, width))
        target_h = max(72, min(340, self._host.sizeHint().height() + 44))
        self._surface.setFixedSize(target_w, target_h)
        self.adjustSize()

    def _on_pick(self, sid: str) -> None:
        self.dismiss_tree()
        self.session_selected.emit(sid)

    def _on_delete(self, sid: str) -> None:
        self.dismiss_tree()
        self.session_delete_requested.emit(sid)


class _ContextSelectorBar(QFrame):
    """High-readability full-width bar clearly showing the active/pinned scene read by AI."""

    clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("AIContextBar")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(0)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(7, 5, 8, 5)
        lay.setSpacing(7)

        self._badge_lbl = QLabel(self)
        self._badge_lbl.setObjectName("AIContextBadge")
        self._badge_lbl.setProperty("pinned", "false")
        lay.addWidget(self._badge_lbl, 0)

        self._title_lbl = QLabel(self)
        self._title_lbl.setObjectName("AIContextTitle")
        self._title_lbl.setMinimumWidth(0)
        lay.addWidget(self._title_lbl, 1)

        self._meta_lbl = QLabel(self)
        self._meta_lbl.setObjectName("AIContextMeta")
        lay.addWidget(self._meta_lbl, 0)

        self._chevron_lbl = QLabel(self)
        self._chevron_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._chevron_lbl, 0)

        self._full_title = ""
        self.apply_theme()

    def update_display(
        self,
        badge_text: str,
        detail_text: str,
        char_count: int,
        pinned: bool,
        tooltip: str,
    ) -> None:
        self._badge_lbl.setText(badge_text)
        p_val = "true" if pinned else "false"
        if self._badge_lbl.property("pinned") != p_val:
            self._badge_lbl.setProperty("pinned", p_val)
            self._badge_lbl.style().unpolish(self._badge_lbl)
            self._badge_lbl.style().polish(self._badge_lbl)
        self._full_title = detail_text
        self._meta_lbl.setText(tr("ai.ctx_chars_fmt", chars=char_count) if char_count > 0 else "")
        self.setToolTip(tooltip)
        self._refresh_elided_title()

    def _refresh_elided_title(self) -> None:
        if self._title_lbl.width() <= 0:
            self._title_lbl.setText(self._full_title)
        else:
            avail = max(40, self._title_lbl.width())
            elided = self._title_lbl.fontMetrics().elidedText(
                self._full_title, Qt.TextElideMode.ElideRight, avail
            )
            self._title_lbl.setText(elided)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._refresh_elided_title()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def apply_theme(self) -> None:
        p = theme_manager.palette
        sz = theme_manager.scaled(12, 10)
        self._chevron_lbl.setPixmap(get_icon("chevron_down", p.text_secondary, sz, self).pixmap(QSize(sz, sz)))


class _PromptCard(QFrame):
    """Interactive ComfyUI / prompt code block card with one-click Copy feedback."""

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

    def _on_copy(self) -> None:
        QApplication.clipboard().setText(self.block.text)
        self._copied = True
        self._copy_btn.setProperty("copied", "true")
        self._copy_btn.style().unpolish(self._copy_btn)
        self._copy_btn.style().polish(self._copy_btn)
        self._refresh_copy_btn()
        self._reset_timer.start()

    def _reset_copy_btn(self) -> None:
        self._copied = False
        self._copy_btn.setProperty("copied", "false")
        self._copy_btn.style().unpolish(self._copy_btn)
        self._copy_btn.style().polish(self._copy_btn)
        self._refresh_copy_btn()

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

    def apply_theme(self) -> None:
        self._refresh_copy_btn()


class _UserMessageBubble(QFrame):
    """Right-tinted compact bubble for user turns with context, skills & image count badge."""

    def __init__(
        self,
        text: str,
        scope_label: str,
        skill_names: Optional[List[str]] = None,
        image_count: int = 0,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("AIUserBubble")
        self.setMinimumWidth(0)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 7, 10, 8)
        lay.setSpacing(3)

        meta_parts = [scope_label]
        if skill_names:
            meta_parts.append(" / ".join(skill_names))
        if image_count > 0:
            meta_parts.append(tr("ai.vision_chip_fmt", count=image_count))

        self._meta_lbl = QLabel(" · ".join(p for p in meta_parts if p), self)
        self._meta_lbl.setObjectName("AIUserMeta")
        self._meta_lbl.setWordWrap(True)
        self._meta_lbl.setMinimumWidth(0)
        lay.addWidget(self._meta_lbl)

        self._body_lbl = QLabel(text, self)
        self._body_lbl.setObjectName("AIUserText")
        self._body_lbl.setWordWrap(True)
        self._body_lbl.setMinimumWidth(0)
        self._body_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self._body_lbl)


class _AssistantMessageCard(QFrame):
    """Live Rich-HTML Markdown streaming card with collapsible reasoning & prompt cards."""

    export_txt_requested = Signal(str, str)
    insert_script_requested = Signal(str)

    def __init__(
        self,
        message_id: str,
        scene_hint: str = "",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.message_id = message_id
        self.scene_hint = scene_hint
        self.setObjectName("AIAssistantCard")
        self.setMinimumWidth(0)
        self.reasoning_text = ""
        self.content_text = ""
        self.error_text = ""
        self._reasoning_expanded = False
        self._finished = False
        self._prompt_cards: List[_PromptCard] = []
        self._prose_entries: List[tuple[QLabel, str]] = []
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
                self._segments_layout.addWidget(lbl)
                self._prose_entries.append((lbl, raw_md))
            elif kind == "prompt" and isinstance(payload, PromptBlock):
                card = _PromptCard(payload, self._segments_host)
                self._segments_layout.addWidget(card)
                self._prompt_cards.append(card)
        self._segments_host.show()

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


class _ChatInputEdit(QPlainTextEdit):
    """Borderless composer input inside #AIComposerBox supporting Enter, @/＠, and Backspace-pop."""

    submit_requested = Signal()
    at_trigger_requested = Signal(str)
    backspace_empty_requested = Signal()
    focus_changed = Signal(bool)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("AIChatInputInner")
        self.setMinimumHeight(46)
        self.setMaximumHeight(118)
        self.setTabChangesFocus(True)

    def focusInEvent(self, event: QFocusEvent) -> None:  # type: ignore[override]
        self.focus_changed.emit(True)
        super().focusInEvent(event)

    def focusOutEvent(self, event: QFocusEvent) -> None:  # type: ignore[override]
        self.focus_changed.emit(False)
        super().focusOutEvent(event)

    def inputMethodEvent(self, event: QInputMethodEvent) -> None:  # type: ignore[override]
        committed = event.commitString()
        if committed in ("@", "＠") and not event.preeditString():
            self.at_trigger_requested.emit(committed)
            event.accept()
            return
        super().inputMethodEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
                self.submit_requested.emit()
                event.accept()
                return
        if event.key() == Qt.Key.Key_Backspace and not self.toPlainText():
            self.backspace_empty_requested.emit()
            event.accept()
            return
        if event.text() in ("@", "＠"):
            self.at_trigger_requested.emit(event.text())
            event.accept()
            return
        super().keyPressEvent(event)


class AIAssistantPanel(QFrame):
    """Freely resizable right-side AI Agent drawer with live Markdown & session history."""

    open_ai_settings_requested = Signal()
    close_requested = Signal()
    insert_text_requested = Signal(str)

    def __init__(
        self,
        config_manager: ConfigManager,
        get_project: Callable[[], ScriptProject],
        get_storage: Callable[[], StorageManager],
        get_active_block_id: Callable[[], Optional[str]],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("AIPanel")
        self.setMinimumWidth(280)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)

        self._config_manager = config_manager
        self._get_project = get_project
        self._get_storage = get_storage
        self._get_active_block_id = get_active_block_id

        self.skill_manager = SkillManager(get_storage().storage_root)
        self.session_store = AISessionStore()
        self.client = AIClientService(self)
        self.client.reasoning_delta.connect(self._on_reasoning_delta)
        self.client.content_delta.connect(self._on_content_delta)
        self.client.stream_finished.connect(self._on_stream_finished)
        self.client.stream_failed.connect(self._on_stream_failed)

        self._profiles: List[AIProfile] = []
        self._skills: List[AISkill] = []
        self._empty_state_widget: Optional[QWidget] = None
        self._skill_tag_pills: List[_SkillTagPill] = []

        self._sessions: List[ChatSession] = []
        self._active_session: ChatSession = create_session(tr("ai.session_untitled"))
        self._loaded_project_id: Optional[str] = None
        self._assistant_cards: Dict[str, _AssistantMessageCard] = {}
        self._active_stream_card: Optional[_AssistantMessageCard] = None
        self._pending_stream_meta: Dict[str, Any] = {}
        self._pinned_scene_id: Optional[str] = None

        self._stream_ui_timer = QTimer(self)
        self._stream_ui_timer.setInterval(70)
        self._stream_ui_timer.timeout.connect(self._flush_stream_ui)

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.setInterval(3600)
        self._toast_timer.timeout.connect(lambda: self._warn_banner.hide())

        self._build_ui()
        self.reload_profiles()
        self.reload_skills()
        self.load_project_sessions()
        self.refresh_context_preview()
        self.retranslate_ui()
        self.apply_theme()

        i18n.language_changed.connect(self.retranslate_ui)
        theme_manager.theme_changed.connect(self.apply_theme)
        theme_manager.scale_changed.connect(self.apply_theme)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- Header ----
        self._header = QFrame(self)
        self._header.setObjectName("AIPanelHeader")
        h_lay = QHBoxLayout(self._header)
        h_lay.setContentsMargins(10, 6, 8, 6)
        h_lay.setSpacing(5)

        self._header_icon = QLabel(self._header)
        self._header_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h_lay.addWidget(self._header_icon)

        self._title_lbl = QLabel(self._header)
        self._title_lbl.setObjectName("AIPanelTitle")
        h_lay.addWidget(self._title_lbl)

        self.profile_btn = QPushButton(self._header)
        self.profile_btn.setObjectName("AIProfileBtn")
        self.profile_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.profile_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.profile_btn.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.profile_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.profile_btn.setMinimumWidth(80)
        self.profile_btn.clicked.connect(self._show_profile_menu)
        h_lay.addWidget(self.profile_btn, 1)

        self.skills_btn = HoverIconButton("wand", size=14, parent=self._header)
        self.skills_btn.clicked.connect(self._open_skill_manager)
        self.settings_btn = HoverIconButton("settings", size=14, parent=self._header)
        self.settings_btn.clicked.connect(self.open_ai_settings_requested.emit)
        self.close_btn = HoverIconButton("win_close", size=12, danger=True, parent=self._header)
        self.close_btn.clicked.connect(self.close_requested.emit)

        for btn in (self.skills_btn, self.settings_btn, self.close_btn):
            h_lay.addWidget(btn)
        root.addWidget(self._header)

        # ---- Multi-Session History Bar ----
        self._session_bar = QFrame(self)
        self._session_bar.setObjectName("AISessionBar")
        sb_lay = QHBoxLayout(self._session_bar)
        sb_lay.setContentsMargins(8, 4, 6, 4)
        sb_lay.setSpacing(5)

        self.session_switcher_btn = QPushButton(self._session_bar)
        self.session_switcher_btn.setObjectName("AISessionSwitcherBtn")
        self.session_switcher_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.session_switcher_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.session_switcher_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.session_switcher_btn.setMinimumWidth(60)
        self.session_switcher_btn.clicked.connect(self._show_session_history)
        sb_lay.addWidget(self.session_switcher_btn, 1)

        self.new_session_btn = QToolButton(self._session_bar)
        self.new_session_btn.setObjectName("AISessionNewBtn")
        self.new_session_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.new_session_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_session_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.new_session_btn.clicked.connect(self.start_new_session)
        sb_lay.addWidget(self.new_session_btn, 0)

        self.delete_session_btn = HoverIconButton("trash", size=13, danger=True, parent=self._session_bar)
        self.delete_session_btn.clicked.connect(lambda: self.delete_session_with_confirm(self._active_session.id))
        sb_lay.addWidget(self.delete_session_btn, 0)
        root.addWidget(self._session_bar)

        # ---- Chat scroll area ----
        self._scroll = QScrollArea(self)
        self._scroll.setObjectName("AIChatScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.viewport().installEventFilter(self)

        self._chat_host = QWidget()
        self._chat_host.setObjectName("AIChatHost")
        self._chat_host.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self._chat_layout = QVBoxLayout(self._chat_host)
        self._chat_layout.setContentsMargins(10, 10, 10, 10)
        self._chat_layout.setSpacing(10)
        self._chat_layout.addStretch(1)
        self._scroll.setWidget(self._chat_host)
        root.addWidget(self._scroll, 1)

        # ---- Composer footer ----
        self._composer = QFrame(self)
        self._composer.setObjectName("AIComposer")
        c_lay = QVBoxLayout(self._composer)
        c_lay.setContentsMargins(10, 7, 10, 10)
        c_lay.setSpacing(6)

        self._warn_banner = QLabel(self._composer)
        self._warn_banner.setObjectName("AIWarnBanner")
        self._warn_banner.setWordWrap(True)
        self._warn_banner.setMinimumWidth(0)
        self._warn_banner.hide()
        c_lay.addWidget(self._warn_banner)

        self.context_bar = _ContextSelectorBar(self._composer)
        self.context_bar.clicked.connect(self._show_scope_menu)
        c_lay.addWidget(self.context_bar)

        self._composer_box = QFrame(self._composer)
        self._composer_box.setObjectName("AIComposerBox")
        self._composer_box.setProperty("focused", "false")
        box_lay = QVBoxLayout(self._composer_box)
        box_lay.setContentsMargins(8, 6, 8, 6)
        box_lay.setSpacing(5)

        self._skill_tags_host = QWidget(self._composer_box)
        self._skill_tags_layout = _FlowLayout(self._skill_tags_host, spacing=5)
        self._skill_tags_layout.setContentsMargins(0, 0, 0, 0)
        self._skill_tags_host.hide()
        box_lay.addWidget(self._skill_tags_host)

        self.chat_input = _ChatInputEdit(self._composer_box)
        self.chat_input.submit_requested.connect(self._on_send_clicked)
        self.chat_input.at_trigger_requested.connect(self._on_at_triggered)
        self.chat_input.backspace_empty_requested.connect(self._pop_last_skill)
        self.chat_input.focus_changed.connect(self._on_input_focus_changed)
        box_lay.addWidget(self.chat_input)

        tb_row = QHBoxLayout()
        tb_row.setContentsMargins(0, 2, 0, 0)
        tb_row.setSpacing(6)

        self.add_skill_btn = QToolButton(self._composer_box)
        self.add_skill_btn.setObjectName("AIComposerToolBtn")
        self.add_skill_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_skill_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.add_skill_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.add_skill_btn.clicked.connect(lambda _checked=False: self._show_skill_menu(from_keyboard=False))

        self.vision_chip = QToolButton(self._composer_box)
        self.vision_chip.setObjectName("AIVisionChip")
        self.vision_chip.setCheckable(True)
        self.vision_chip.setCursor(Qt.CursorShape.PointingHandCursor)
        self.vision_chip.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.vision_chip.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.vision_chip.setChecked(self._config_manager.config.ai_include_images)
        self.vision_chip.toggled.connect(self._on_vision_toggled)

        self.send_btn = QToolButton(self._composer_box)
        self.send_btn.setObjectName("AISendBtn")
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.send_btn.clicked.connect(self._on_send_clicked)

        self.stop_btn = QToolButton(self._composer_box)
        self.stop_btn.setObjectName("AIStopBtn")
        self.stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.stop_btn.clicked.connect(self._on_stop_clicked)
        self.stop_btn.hide()

        tb_row.addWidget(self.add_skill_btn)
        tb_row.addWidget(self.vision_chip)
        tb_row.addStretch(1)
        tb_row.addWidget(self.send_btn)
        tb_row.addWidget(self.stop_btn)
        box_lay.addLayout(tb_row)

        c_lay.addWidget(self._composer_box)
        root.addWidget(self._composer)

    # ---- Viewport clamping & resize hooks ----

    def _sync_chat_host_width(self) -> None:
        vp_w = self._scroll.viewport().width()
        if vp_w > 0:
            self._chat_host.setFixedWidth(max(120, vp_w))

    def eventFilter(self, watched, event) -> bool:  # type: ignore[override]
        if watched is self._scroll.viewport() and event.type() == QEvent.Type.Resize:
            self._sync_chat_host_width()
        return super().eventFilter(watched, event)

    def showEvent(self, event: QShowEvent) -> None:  # type: ignore[override]
        super().showEvent(event)
        QTimer.singleShot(0, self._sync_chat_host_width)
        QTimer.singleShot(0, self._refresh_profile_btn)
        QTimer.singleShot(0, self._refresh_session_bar)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._refresh_profile_btn()
        self._refresh_session_bar()

    def _on_input_focus_changed(self, focused: bool) -> None:
        self._composer_box.setProperty("focused", "true" if focused else "false")
        self._composer_box.style().unpolish(self._composer_box)
        self._composer_box.style().polish(self._composer_box)

    # ---- Multi-Session History ----

    def load_project_sessions(self) -> None:
        if self.client.is_streaming:
            self._on_stop_clicked()
        self._assistant_cards.clear()
        self._active_stream_card = None
        project = self._get_project()
        self._loaded_project_id = project.id
        self._pinned_scene_id = None
        if self._config_manager.config.ai_context_scope == "pin_scene":
            self._config_manager.config.ai_context_scope = "scene"
            self._config_manager.save()
        self._sessions = self.session_store.load_sessions(self._get_storage(), project.id)
        if self._sessions:
            latest = max(self._sessions, key=lambda s: s.updated_at)
            self._active_session = latest
            self._render_session_messages(latest)
        else:
            self._active_session = create_session(tr("ai.session_untitled"))
            self._show_empty_state()
        self._refresh_session_bar()
        self.refresh_context_preview()

    def _persist_sessions(self) -> None:
        if not self._loaded_project_id:
            return
        if self._active_session.messages and self._active_session not in self._sessions:
            self._sessions.append(self._active_session)
        self.session_store.save_sessions(
            self._get_storage(), self._loaded_project_id, self._sessions
        )
        self._refresh_session_bar()

    def _refresh_session_bar(self) -> None:
        saved_count = sum(1 for s in self._sessions if s.messages)
        title = self._active_session.title or tr("ai.session_untitled")
        suffix = f" ({saved_count})" if saved_count > 1 else ""
        full_text = f"{title}{suffix}"
        if self.session_switcher_btn.width() > 0:
            avail = max(40, self.session_switcher_btn.width() - 28)
            elided = self.session_switcher_btn.fontMetrics().elidedText(
                full_text, Qt.TextElideMode.ElideRight, avail
            )
        else:
            elided = full_text
        self.session_switcher_btn.setText(f" {elided}")
        self.session_switcher_btn.setToolTip(f"{full_text}\n{tr('ai.session_history_tip')}")
        self.delete_session_btn.setEnabled(bool(self._active_session.messages) or saved_count > 0)

    def start_new_session(self) -> None:
        if self.client.is_streaming:
            self._on_stop_clicked()
        if self._active_session.messages and self._active_session not in self._sessions:
            self._sessions.append(self._active_session)
            self._persist_sessions()
        self._active_session = create_session(tr("ai.session_untitled"))
        self._assistant_cards.clear()
        self._active_stream_card = None
        self._show_empty_state()
        self._refresh_session_bar()
        self.chat_input.setFocus()

    def switch_session(self, session_id: str) -> None:
        if session_id == self._active_session.id:
            return
        if self.client.is_streaming:
            self._on_stop_clicked()
        target = next((s for s in self._sessions if s.id == session_id), None)
        if target is None:
            return
        self._active_session = target
        self._render_session_messages(target)
        self._refresh_session_bar()

    def delete_session_with_confirm(self, session_id: str) -> None:
        target = (
            self._active_session
            if session_id == self._active_session.id
            else next((s for s in self._sessions if s.id == session_id), None)
        )
        if target is None or (not target.messages and session_id not in {s.id for s in self._sessions}):
            return
        if not StyledMessageDialog.confirm(
            self,
            tr("ai.session_delete_title"),
            tr("ai.session_delete_body", title=target.title, count=len(target.messages)),
            confirm_text=tr("project.delete"),
            danger=True,
        ):
            return
        self._perform_delete_session(target.id)

    def _perform_delete_session(self, session_id: str) -> None:
        removed_title = ""
        new_list: List[ChatSession] = []
        for s in self._sessions:
            if s.id == session_id:
                removed_title = s.title
            else:
                new_list.append(s)
        self._sessions = new_list
        if self._loaded_project_id:
            self.session_store.save_sessions(
                self._get_storage(), self._loaded_project_id, self._sessions
            )
        if self._active_session.id == session_id:
            if self._sessions:
                self._active_session = max(self._sessions, key=lambda s: s.updated_at)
                self._render_session_messages(self._active_session)
            else:
                self._active_session = create_session(tr("ai.session_untitled"))
                self._show_empty_state()
        self._refresh_session_bar()
        if removed_title:
            self.show_feedback_banner(tr("ai.session_deleted_toast", title=removed_title))

    def _show_session_history(self) -> None:
        if PersistentOverlay.is_open_for(self.session_switcher_btn):
            PersistentOverlay.close_all()
            return
        if PersistentOverlay.was_just_toggled_closed(self.session_switcher_btn):
            return
        PersistentOverlay.close_all()
        overlay = _SessionHistoryOverlay(self.session_switcher_btn.window(), self.session_switcher_btn)
        overlay.populate(self._sessions, self._active_session.id, max(270, self._session_bar.width() - 16))
        overlay.session_selected.connect(self.switch_session)
        overlay.session_delete_requested.connect(self.delete_session_with_confirm)
        overlay.position_near(self.session_switcher_btn, prefer_above=False, offset_y=4)

    def _render_session_messages(self, session: ChatSession) -> None:
        self._assistant_cards.clear()
        self._active_stream_card = None
        if not session.messages:
            self._show_empty_state()
            return
        self._clear_chat_widgets()
        for msg in session.messages:
            if msg.role == "user":
                bubble = _UserMessageBubble(
                    msg.content,
                    scope_label=msg.scope_label,
                    skill_names=msg.skill_names,
                    image_count=msg.image_count,
                    parent=self._chat_host,
                )
                self._append_chat_widget(bubble)
            else:
                mid = f"ai_{uuid.uuid4().hex[:10]}"
                card = _AssistantMessageCard(mid, scene_hint=msg.scene_hint, parent=self._chat_host)
                card.export_txt_requested.connect(self._on_export_prompts_txt)
                card.insert_script_requested.connect(self.insert_text_requested.emit)
                card.set_finished(msg.reasoning, msg.content)
                if msg.error_text:
                    card.set_error(msg.error_text)
                self._assistant_cards[mid] = card
                self._append_chat_widget(card)
        QTimer.singleShot(30, self._scroll_to_bottom)

    # ---- Public API ----

    def set_storage_root(self, storage_root: Path) -> None:
        self.skill_manager.set_storage_root(storage_root)
        self.reload_skills()

    def _vision_suffix(self) -> str:
        if i18n.language == "zh":
            return " · 视觉"
        if i18n.language == "ja":
            return " · 視覚"
        return " · Vision"

    def _refresh_profile_btn(self) -> None:
        prof = self.active_profile()
        if prof is None:
            self.profile_btn.setText("-")
            return
        tag = self._vision_suffix() if prof.supports_vision else ""
        full_label = f"{prof.name}{tag}"
        avail = max(60, self.profile_btn.width() - 28) if self.profile_btn.width() > 0 else 180
        elided = self.profile_btn.fontMetrics().elidedText(
            full_label, Qt.TextElideMode.ElideRight, avail
        )
        self.profile_btn.setText(f" {elided} ")
        self.profile_btn.setToolTip(f"{full_label}\n{prof.model}")

    def reload_profiles(self) -> None:
        self._profiles = [AIProfile.from_dict(p) for p in self._config_manager.config.ai_profiles]
        if self._profiles and not any(
            p.id == self._config_manager.config.active_ai_profile_id for p in self._profiles
        ):
            self._config_manager.config.active_ai_profile_id = self._profiles[0].id
        self._refresh_profile_btn()
        self._update_vision_tooltip()

    def _show_profile_menu(self) -> None:
        def _populate(menu: PersistentMenu) -> None:
            cur_id = self._config_manager.config.active_ai_profile_id
            for prof in self._profiles:
                tag = self._vision_suffix() if prof.supports_vision else ""
                menu.add_item(
                    f"{prof.name}{tag}",
                    callback=lambda pid=prof.id: self._select_profile(pid),
                    checkable=True,
                    checked=(prof.id == cur_id),
                    tooltip=prof.model,
                )
            menu.add_separator()
            menu.add_item(
                tr("ai.settings_btn_tip"),
                callback=self.open_ai_settings_requested.emit,
                icon=get_icon("settings", theme_manager.palette.text_secondary, 13, self),
            )

        PersistentMenu.toggle_for(self.profile_btn, _populate, prefer_above=False, min_width=210)

    def _select_profile(self, pid: str) -> None:
        self._config_manager.config.active_ai_profile_id = pid
        self._config_manager.save()
        self._refresh_profile_btn()
        self._update_vision_tooltip()

    def reload_skills(self) -> None:
        self._skills = self.skill_manager.list_skills()
        valid_ids = {s.id for s in self._skills}
        cur_ids = [sid for sid in self._config_manager.config.ai_active_skill_ids if sid in valid_ids]
        if cur_ids != self._config_manager.config.ai_active_skill_ids:
            self._config_manager.config.ai_active_skill_ids = cur_ids
            self._config_manager.save()
        self._refresh_skill_tags()

    def active_profile(self) -> Optional[AIProfile]:
        pid = self._config_manager.config.active_ai_profile_id
        for p in self._profiles:
            if p.id == pid:
                return p
        return self._profiles[0] if self._profiles else None

    def active_skills(self) -> List[AISkill]:
        by_id = {s.id: s for s in self._skills}
        return [by_id[sid] for sid in self._config_manager.config.ai_active_skill_ids if sid in by_id]

    def active_skill(self) -> Optional[AISkill]:
        items = self.active_skills()
        return items[0] if items else None

    def refresh_context_preview(self) -> None:
        project = self._get_project()
        storage = self._get_storage()
        active_bid = self._get_active_block_id()
        scope = self._config_manager.config.ai_context_scope
        if scope == "pin_scene" and self._pinned_scene_id:
            if not any(b.type == "scene" and b.id == self._pinned_scene_id for b in project.blocks):
                self._pinned_scene_id = None
                scope = "scene"
                self._config_manager.config.ai_context_scope = "scene"
                self._config_manager.save()

        summary = summarize_context_preview(
            project=project,
            storage=storage,
            active_block_id=active_bid,
            scope=scope,
            pinned_scene_id=self._pinned_scene_id,
            lang=i18n.language,
        )
        self.context_bar.update_display(
            badge_text=summary.badge_text,
            detail_text=summary.detail_text,
            char_count=summary.char_count,
            pinned=(summary.scope == "pin_scene"),
            tooltip=tr("ai.ctx_bar_tip"),
        )
        self.vision_chip.setText(f" {tr('ai.vision_chip_fmt', count=summary.candidate_image_count)}")

    def show_feedback_banner(self, text: str) -> None:
        self._warn_banner.setText(text)
        self._warn_banner.show()
        self._toast_timer.start()

    def reset_conversation(self) -> None:
        self.start_new_session()

    def dispose(self) -> None:
        self._stream_ui_timer.stop()
        self._toast_timer.stop()
        self.client.cancel_stream()

    # ---- Chat Feed Helpers ----

    def _clear_chat_widgets(self) -> None:
        while self._chat_layout.count() > 1:
            item = self._chat_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._empty_state_widget = None

    def _remove_empty_state(self) -> None:
        if self._empty_state_widget is not None:
            w = self._empty_state_widget
            self._empty_state_widget = None
            w.hide()
            self._chat_layout.removeWidget(w)
            w.setParent(None)
            w.deleteLater()

    def _append_chat_widget(self, widget: QWidget) -> None:
        insert_pos = max(0, self._chat_layout.count() - 1)
        self._chat_layout.insertWidget(insert_pos, widget)
        self._sync_chat_host_width()
        QTimer.singleShot(20, self._scroll_to_bottom)

    def _scroll_to_bottom(self) -> None:
        vbar = self._scroll.verticalScrollBar()
        vbar.setValue(vbar.maximum())

    def _show_empty_state(self) -> None:
        self._clear_chat_widgets()
        empty = QWidget(self._chat_host)
        empty.setObjectName("AIEmptyState")
        empty.setMinimumWidth(0)
        lay = QVBoxLayout(empty)
        lay.setContentsMargins(16, 48, 16, 16)
        lay.setSpacing(8)

        ic_sz = theme_manager.scaled(22, 18)
        icon_lbl = QLabel(empty)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setPixmap(get_icon("sparkles", theme_manager.palette.text_muted, ic_sz, empty).pixmap(QSize(ic_sz, ic_sz)))
        lay.addWidget(icon_lbl)

        hint_lbl = QLabel(tr("ai.empty_hint"), empty)
        hint_lbl.setObjectName("AIEmptyHint")
        hint_lbl.setWordWrap(True)
        hint_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint_lbl.setMinimumWidth(0)
        lay.addWidget(hint_lbl)

        self._empty_state_widget = empty
        self._append_chat_widget(empty)

    # ---- Vision / Context / Multi-Skill Controls ----

    def _update_vision_tooltip(self) -> None:
        prof = self.active_profile()
        if prof is not None and not prof.supports_vision:
            self.vision_chip.setToolTip(tr("ai.vision_off_tip"))
        else:
            self.vision_chip.setToolTip(tr("ai.vision_chip_tip"))

    def _on_vision_toggled(self, checked: bool) -> None:
        self._config_manager.config.ai_include_images = bool(checked)
        self._config_manager.save()
        p = theme_manager.palette
        ic_sm = theme_manager.scaled(12, 10)
        self.vision_chip.setIcon(get_icon("image", p.accent if checked else p.text_secondary, ic_sm, self))
        prof = self.active_profile()
        if checked and prof is not None and not prof.supports_vision:
            self.show_feedback_banner(tr("ai.vision_no_profile_warn", name=prof.name))

    def _show_scope_menu(self) -> None:
        def _populate(menu: PersistentMenu) -> None:
            project = self._get_project()
            cur_scope = self._config_manager.config.ai_context_scope
            auto_summary = summarize_context_preview(
                project, self._get_storage(), self._get_active_block_id(), scope="scene", lang=i18n.language
            )
            follow_label = auto_summary.scene_label or auto_summary.detail_text or "-"
            menu.add_item(
                tr("ai.ctx_follow_menu", scene=follow_label),
                callback=lambda: self._set_scope("scene"),
                checkable=True,
                checked=(cur_scope == "scene"),
            )

            menu.add_separator()
            menu.add_section(tr("ai.ctx_section_scenes"))
            scenes = list_project_scenes(project)
            if scenes:
                for sc in scenes:
                    fallback_loc = (
                        "未命名地点" if i18n.language == "zh" else ("無題の場所" if i18n.language == "ja" else "Untitled")
                    )
                    loc = sc.location.strip() or fallback_loc
                    t_part = f" · {sc.time_str.strip()}" if sc.time_str.strip() else ""
                    item_txt = tr(
                        "ai.ctx_scene_item_fmt",
                        code=sc.code,
                        loc=loc,
                        time=t_part,
                        count=sc.child_count,
                    )
                    menu.add_item(
                        item_txt,
                        callback=lambda sid=sc.block_id: self._select_pinned_scene(sid),
                        checkable=True,
                        checked=(cur_scope == "pin_scene" and self._pinned_scene_id == sc.block_id),
                    )
            else:
                menu.add_item(tr("ai.ctx_no_scenes"), enabled=False)

            menu.add_separator()
            blk_preview = describe_active_block(project, self._get_active_block_id(), i18n.language)
            blk_label = tr("ai.ctx_block_item_fmt", preview=blk_preview) if blk_preview else tr("ai.ctx_block_none")
            menu.add_item(
                blk_label,
                callback=lambda: self._set_scope("block"),
                checkable=True,
                checked=(cur_scope == "block"),
                enabled=bool(blk_preview),
            )
            menu.add_item(
                tr("ai.ctx_full_item_fmt", scenes=len(scenes), blocks=len(project.blocks)),
                callback=lambda: self._set_scope("full"),
                checkable=True,
                checked=(cur_scope == "full"),
            )
            menu.add_item(
                tr("ai.ctx_none_item"),
                callback=lambda: self._set_scope("none"),
                checkable=True,
                checked=(cur_scope == "none"),
            )

        PersistentMenu.toggle_for(
            self.context_bar,
            _populate,
            prefer_above=True,
            min_width=max(260, self.context_bar.width()),
            max_width=420,
        )

    def _set_scope(self, scope: str) -> None:
        if scope != "pin_scene":
            self._pinned_scene_id = None
        self._config_manager.config.ai_context_scope = scope
        self._config_manager.save()
        self.refresh_context_preview()

    def _select_pinned_scene(self, scene_block_id: str) -> None:
        self._pinned_scene_id = scene_block_id
        self._config_manager.config.ai_context_scope = "pin_scene"
        self._config_manager.save()
        self.refresh_context_preview()

    def _refresh_skill_tags(self) -> None:
        for pill in self._skill_tag_pills:
            pill.hide()
            self._skill_tags_layout.removeWidget(pill)
            pill.setParent(None)
            pill.deleteLater()
        self._skill_tag_pills.clear()

        selected = self.active_skills()
        for skill in selected:
            pill = _SkillTagPill(skill, self._skill_tags_host)
            pill.remove_requested.connect(self._remove_skill)
            self._skill_tags_layout.addWidget(pill)
            self._skill_tag_pills.append(pill)

        self._skill_tags_host.setVisible(bool(selected))
        self._skill_tags_layout.invalidate()
        self._composer_box.updateGeometry()

    def _toggle_skill(self, skill_id: str) -> None:
        cur = list(self._config_manager.config.ai_active_skill_ids)
        if skill_id in cur:
            cur.remove(skill_id)
        else:
            cur.append(skill_id)
            skill = next((s for s in self._skills if s.id == skill_id), None)
            prof = self.active_profile()
            if skill is not None and skill.suggest_vision and prof is not None and prof.supports_vision:
                if not self.vision_chip.isChecked():
                    self.vision_chip.setChecked(True)
        self._config_manager.config.ai_active_skill_ids = cur
        self._config_manager.save()
        self._refresh_skill_tags()
        self.chat_input.setFocus()

    def _remove_skill(self, skill_id: str) -> None:
        cur = [sid for sid in self._config_manager.config.ai_active_skill_ids if sid != skill_id]
        self._config_manager.config.ai_active_skill_ids = cur
        self._config_manager.save()
        self._refresh_skill_tags()

    def _clear_all_skills(self) -> None:
        if not self._config_manager.config.ai_active_skill_ids:
            return
        self._config_manager.config.ai_active_skill_ids = []
        self._config_manager.save()
        self._refresh_skill_tags()

    def _pop_last_skill(self) -> None:
        cur = list(self._config_manager.config.ai_active_skill_ids)
        if cur:
            cur.pop()
            self._config_manager.config.ai_active_skill_ids = cur
            self._config_manager.save()
            self._refresh_skill_tags()

    def _on_at_triggered(self, ch: str) -> None:
        if PersistentOverlay.is_open_for(self.add_skill_btn):
            PersistentOverlay.close_all()
            self.chat_input.insertPlainText(ch)
            return
        self._show_skill_menu(from_keyboard=True)

    def _show_skill_menu(self, from_keyboard: bool = False) -> None:
        def _populate(menu: PersistentMenu) -> None:
            selected_ids = set(self._config_manager.config.ai_active_skill_ids)
            for skill in self._skills:
                menu.add_item(
                    skill.name,
                    callback=lambda sid=skill.id: self._toggle_skill(sid),
                    checkable=True,
                    checked=(skill.id in selected_ids),
                    keep_open=False,
                    tooltip=skill.description,
                )
            menu.add_separator()
            if selected_ids:
                menu.add_item(tr("ai.skill_clear_all"), callback=self._clear_all_skills)
            menu.add_item(
                tr("ai.skill_import_action"),
                callback=self._import_skill_files,
                icon=get_icon("folder", theme_manager.palette.text_secondary, 13, self),
            )
            menu.add_item(
                tr("ai.skill_manage_action"),
                callback=self._open_skill_manager,
                icon=get_icon("wand", theme_manager.palette.accent, 13, self),
            )

        PersistentMenu.toggle_for(
            self.add_skill_btn,
            _populate,
            prefer_above=True,
            min_width=230,
            max_width=340,
            offset_y=6,
            position_anchor=self.context_bar,
            select_first=from_keyboard,
        )

    def _import_skill_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            tr("skill.import_dialog_title"),
            "",
            tr("skill.import_filter"),
        )
        if not paths:
            return
        imported: List[AISkill] = []
        failed: List[str] = []
        for raw in paths:
            try:
                imported.append(self.skill_manager.import_skill_file(raw))
            except (OSError, ValueError):
                failed.append(Path(raw).name)
        if imported:
            cur = list(self._config_manager.config.ai_active_skill_ids)
            for sk in imported:
                if sk.id not in cur:
                    cur.append(sk.id)
            self._config_manager.config.ai_active_skill_ids = cur
            self._config_manager.save()
            self.reload_skills()
            self.show_feedback_banner(tr("skill.import_done", count=len(imported)))
        if failed:
            StyledMessageDialog.warning(
                self,
                tr("common.warning"),
                tr("skill.import_failed_body", files="\n".join(failed)),
            )

    def _open_skill_manager(self) -> None:
        dlg = SkillManagerDialog(self.skill_manager, self)
        dlg.skills_changed.connect(self.reload_skills)
        dlg.exec()

    # ---- Sending & Streaming ----

    def _build_base_system_prompt(self, selected_skills: List[AISkill]) -> str:
        parts = [
            "你是《熙云剧本台》内置的创作与分镜 AI 助手。请严格遵循以下理解与表达原则：\n"
            "1. 剧本行格式：`[场景 Sxx]` 为场景头；`[台词] 说话人：某角色 | 台词：...` 中冒号后的角色就是该句台词的明确说话人（已绑定，绝不是未指定角色）；`[镜头 · 景别] 画面说明：...` 为镜头与机位；`[构图 · 构图方式] 画面构图：...` 为画面构图与视角排布；`[描写]` 为动作/环境；`[正文]` 为叙述。\n"
            "2. 在短剧、动画或视频分镜的镜头说明中，「看着我 / 面向我 / 朝我微笑」默认表示第一人称 POV（观众/镜头主观视角），不要将其误判为“漏写角色名或缺少人物设定”。\n"
            "3. **表达务必简洁、高密度、易扫读**：除非用户明确要求长篇详述，否则默认控制在 150~300 字或 3~5 条精炼要点内，直接给有用结论、示范或提示词；禁止写七八大章面面俱到的套话分析。"
        ]
        for idx, sk in enumerate(selected_skills, start=1):
            if sk.prompt.strip():
                parts.append(f"【已启用 Skill {idx}：{sk.name}】\n{sk.prompt.strip()}")
        return "\n\n".join(parts)

    def _on_send_clicked(self) -> None:
        if self.client.is_streaming:
            return
        user_text = self.chat_input.toPlainText().strip()
        selected_skills = self.active_skills()
        if not user_text:
            if selected_skills:
                joined = "、".join(s.name for s in selected_skills)
                user_text = tr("ai.default_multi_skill_prompt", skills=joined)
            else:
                return
        prof = self.active_profile()
        if prof is None:
            self.open_ai_settings_requested.emit()
            return

        self._remove_empty_state()
        if not self._active_session.messages:
            self._active_session.title = derive_session_title(user_text)

        self.chat_input.clear()
        bundle = build_script_context(
            project=self._get_project(),
            storage=self._get_storage(),
            active_block_id=self._get_active_block_id(),
            scope=self._config_manager.config.ai_context_scope,
            pinned_scene_id=self._pinned_scene_id,
            include_images=self.vision_chip.isChecked(),
            lang=i18n.language,
        )

        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": self._build_base_system_prompt(selected_skills)}
        ]
        for prev in self._active_session.messages[-8:]:
            if prev.content.strip():
                messages.append({"role": prev.role, "content": prev.content})

        text_payload = (
            f"{bundle.text_context}\n\n---\n【用户请求】\n{user_text}"
            if bundle.text_context
            else user_text
        )
        if bundle.attached_images:
            content_parts: List[Dict[str, Any]] = [{"type": "text", "text": text_payload}]
            for img in bundle.attached_images:
                content_parts.append({"type": "image_url", "image_url": {"url": img.data_url}})
            messages.append({"role": "user", "content": content_parts})
        else:
            messages.append({"role": "user", "content": text_payload})

        skill_names = [s.name for s in selected_skills]
        scene_hint = bundle.scene_label.split(" · ")[0] if bundle.scene_label else ""
        now = time.time()
        self._active_session.messages.append(
            ChatMessage(
                role="user",
                content=user_text,
                scope_label=bundle.scope_label,
                skill_names=skill_names,
                image_count=len(bundle.attached_images),
                scene_hint=scene_hint,
                timestamp=now,
            )
        )
        self._active_session.updated_at = now
        self._persist_sessions()

        bubble = _UserMessageBubble(
            user_text,
            scope_label=bundle.scope_label,
            skill_names=skill_names,
            image_count=len(bundle.attached_images),
            parent=self._chat_host,
        )
        self._append_chat_widget(bubble)

        msg_id = f"ai_{uuid.uuid4().hex[:10]}"
        card = _AssistantMessageCard(msg_id, scene_hint=scene_hint, parent=self._chat_host)
        card.export_txt_requested.connect(self._on_export_prompts_txt)
        card.insert_script_requested.connect(self.insert_text_requested.emit)
        self._assistant_cards[msg_id] = card
        self._active_stream_card = card
        self._pending_stream_meta[msg_id] = {"scene_hint": scene_hint}
        self._append_chat_widget(card)

        self.send_btn.hide()
        self.stop_btn.show()
        self._stream_ui_timer.start()
        self.client.start_chat_stream(msg_id, prof, messages)

    def _on_stop_clicked(self) -> None:
        self.client.cancel_stream()

    def _on_reasoning_delta(self, msg_id: str, delta: str) -> None:
        card = self._assistant_cards.get(msg_id)
        if card is not None:
            card.reasoning_text += delta

    def _on_content_delta(self, msg_id: str, delta: str) -> None:
        card = self._assistant_cards.get(msg_id)
        if card is not None:
            card.content_text += delta

    def _flush_stream_ui(self) -> None:
        if self._active_stream_card is not None:
            self._active_stream_card.refresh_streaming()
            self._scroll_to_bottom()

    def _on_stream_finished(self, msg_id: str, full_reasoning: str, full_content: str) -> None:
        self._stream_ui_timer.stop()
        self.stop_btn.hide()
        self.send_btn.show()
        card = self._assistant_cards.get(msg_id)
        meta = self._pending_stream_meta.pop(msg_id, {})
        if card is not None:
            card.set_finished(full_reasoning, full_content)
        if full_content.strip() or full_reasoning.strip():
            now = time.time()
            self._active_session.messages.append(
                ChatMessage(
                    role="assistant",
                    content=full_content,
                    reasoning=full_reasoning,
                    scene_hint=meta.get("scene_hint", ""),
                    timestamp=now,
                )
            )
            self._active_session.updated_at = now
            self._persist_sessions()
        self._active_stream_card = None
        QTimer.singleShot(30, self._scroll_to_bottom)

    def _on_stream_failed(self, msg_id: str, error_text: str) -> None:
        self._stream_ui_timer.stop()
        self.stop_btn.hide()
        self.send_btn.show()
        card = self._assistant_cards.get(msg_id)
        meta = self._pending_stream_meta.pop(msg_id, {})
        if card is not None:
            card.set_error(error_text)
        now = time.time()
        self._active_session.messages.append(
            ChatMessage(
                role="assistant",
                content=(card.content_text if card is not None else ""),
                reasoning=(card.reasoning_text if card is not None else ""),
                scene_hint=meta.get("scene_hint", ""),
                error_text=error_text,
                timestamp=now,
            )
        )
        self._active_session.updated_at = now
        self._persist_sessions()
        self._active_stream_card = None
        QTimer.singleShot(30, self._scroll_to_bottom)

    def _on_export_prompts_txt(self, full_content: str, scene_hint: str) -> None:
        blocks = extract_prompt_blocks(full_content)
        if not blocks:
            blocks = [PromptBlock(index=1, title=scene_hint or "Prompt", language="txt", text=full_content.strip())]
        proj_title = _SAFE_FILE_RE.sub("_", self._get_project().title).strip() or "script"
        scene_part = f"_{scene_hint}" if scene_hint else ""
        default_name = f"{proj_title}{scene_part}_prompts.txt"
        picked, _ = QFileDialog.getSaveFileName(
            self,
            tr("ai.export_prompts_title"),
            default_name,
            "Text Files (*.txt);;All Files (*)",
        )
        if not picked:
            return
        try:
            export_prompts_to_txt(Path(picked), blocks, include_headers=True)
            self.show_feedback_banner(tr("ai.export_prompts_done", count=len(blocks), path=picked))
        except OSError as exc:
            self.show_feedback_banner(tr("ai.export_prompts_fail", error=str(exc)))

    # ---- i18n & Theme ----

    def retranslate_ui(self, *_: object) -> None:
        self._title_lbl.setText(tr("ai.panel_title"))
        self.skills_btn.setToolTip(tr("ai.skills_btn_tip"))
        self.settings_btn.setToolTip(tr("ai.settings_btn_tip"))
        self.close_btn.setToolTip(tr("ai.close_panel_tip"))
        self.new_session_btn.setText(f" {tr('ai.session_new')}")
        self.new_session_btn.setToolTip(tr("ai.session_new_tip"))
        self.delete_session_btn.setToolTip(tr("ai.session_delete_tip"))
        self.add_skill_btn.setText(f" {tr('ai.add_skill_btn')}")
        self.add_skill_btn.setToolTip(tr("ai.add_skill_tip"))
        self._update_vision_tooltip()
        self.chat_input.setPlaceholderText(tr("ai.input_placeholder_v2"))
        self.send_btn.setToolTip(tr("ai.send_tip"))
        self.stop_btn.setToolTip(tr("ai.stop_tip"))
        self._refresh_session_bar()
        self._refresh_skill_tags()
        self.refresh_context_preview()
        if self._empty_state_widget is not None:
            self._show_empty_state()
        for card in self._assistant_cards.values():
            card.retranslate_ui()

    def apply_theme(self, *_: object) -> None:
        p = theme_manager.palette
        s = theme_manager.scaled
        ic_sm = s(12, 10)
        ic_md = s(15, 12)
        btn_sz = s(30, 24)

        self._header_icon.setPixmap(get_icon("sparkles", p.accent, ic_md, self).pixmap(QSize(ic_md, ic_md)))
        self.profile_btn.setIconSize(QSize(ic_sm, ic_sm))
        self.profile_btn.setIcon(get_icon("chevron_down", p.text_secondary, ic_sm, self))
        self._refresh_profile_btn()

        self.session_switcher_btn.setIconSize(QSize(ic_sm, ic_sm))
        self.session_switcher_btn.setIcon(get_icon("history", p.text_secondary, ic_sm, self))
        self.new_session_btn.setIconSize(QSize(ic_sm, ic_sm))
        self.new_session_btn.setIcon(get_icon("plus", p.text_secondary, ic_sm, self))
        self.delete_session_btn.refresh_icon()

        self.add_skill_btn.setIconSize(QSize(ic_sm, ic_sm))
        self.add_skill_btn.setIcon(get_icon("plus", p.text_secondary, ic_sm, self))
        self.vision_chip.setIconSize(QSize(ic_sm, ic_sm))
        self.vision_chip.setIcon(
            get_icon("image", p.accent if self.vision_chip.isChecked() else p.text_secondary, ic_sm, self)
        )

        self.send_btn.setFixedSize(btn_sz, btn_sz)
        self.send_btn.setIconSize(QSize(s(14, 11), s(14, 11)))
        self.send_btn.setIcon(get_icon("send", "#FFFFFF", s(14, 11), self))

        self.stop_btn.setFixedSize(btn_sz, btn_sz)
        self.stop_btn.setIconSize(QSize(ic_sm, ic_sm))
        self.stop_btn.setIcon(get_icon("stop_square", "#FFFFFF", ic_sm, self))

        self.context_bar.apply_theme()
        self.skills_btn.refresh_icon()
        self.settings_btn.refresh_icon()
        self.close_btn.refresh_icon()
        for pill in self._skill_tag_pills:
            pill.apply_theme()
        for card in self._assistant_cards.values():
            card.apply_theme()
        if self._empty_state_widget is not None:
            self._show_empty_state()
        self._sync_chat_host_width()
