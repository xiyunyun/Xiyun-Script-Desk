"""Right-side collapsible AI Assistant & ComfyUI Prompt Workflow drawer."""

from __future__ import annotations

import re
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import shiboken6
from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFocusEvent,
    QFontMetrics,
    QInputMethodEvent,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QShowEvent,
)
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

from core.agent_bridge import (
    MIRROR_FILENAME,
    build_local_agent_handoff_prompt,
    build_web_ai_clipboard_pack,
    write_agent_guide_files,
)
from core.ai_client import AIClientService, AIProfile
from core.ai_context import (
    ImageCandidates,
    _estimate_tokens,
    build_script_context,
    describe_active_block,
    list_project_image_candidates,
    list_project_scenes,
    summarize_context_preview,
)
from core.ai_markdown import render_markdown_to_html
from core.ai_parser import (
    PromptBlock,
    export_prompts_to_txt,
    extract_prompt_blocks,
    parse_ai_text_to_blocks,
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
from core.models import CharacterAsset, ScriptProject
from core.storage import StorageManager
from ui.icons import get_icon
from ui.skill_manager_dialog import SkillManagerDialog
from ui.theme import get_character_color, theme_manager
from ui.widgets.avatar_label import render_avatar_pixmap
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


class _RefImageTagPill(QFrame):
    """Numbered reference image pill (#1 雾宁) rendered inside the composer box."""

    clicked = Signal()
    remove_requested = Signal(str)

    def __init__(
        self,
        ref_key: str,
        index: int,
        label: str,
        avatar_path: Optional[Path] = None,
        fallback_color: str = "#6B9AC4",
        is_comp: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.ref_key = ref_key
        self._label_text = label
        self._avatar_path = avatar_path
        self._fallback_color = fallback_color
        self._is_comp = is_comp
        self.setObjectName("AIRefImagePill")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"#{index} {label}")

        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 2)
        lay.setSpacing(4)

        self._idx_lbl = QLabel(f"#{index}", self)
        self._idx_lbl.setObjectName("AIRefIndexBadge")
        self._idx_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._idx_lbl)

        self._thumb_lbl = QLabel(self)
        self._thumb_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._thumb_lbl)

        self._text_lbl = QLabel(label, self)
        self._text_lbl.setObjectName("AIRefImageLabel")
        lay.addWidget(self._text_lbl)

        self._rm_btn = QToolButton(self)
        self._rm_btn.setObjectName("AIRefImageRemove")
        self._rm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._rm_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._rm_btn.setToolTip(tr("ai.ref_remove_tip"))
        self._rm_btn.clicked.connect(lambda: self.remove_requested.emit(self.ref_key))
        lay.addWidget(self._rm_btn)

        self.apply_theme()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if child is not self._rm_btn:
                self.clicked.emit()
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def apply_theme(self) -> None:
        p = theme_manager.palette
        ic_sz = theme_manager.scaled(11, 9)
        thumb_sz = theme_manager.scaled(16, 13)
        rm_sz = theme_manager.scaled(16, 13)
        self._thumb_lbl.setFixedSize(thumb_sz, thumb_sz)
        if self._is_comp:
            fg = "#7EDBC0" if p.name == "dark" else "#1B6B55"
            self._thumb_lbl.setPixmap(get_icon("composition", fg, ic_sz + 1, self).pixmap(QSize(ic_sz + 1, ic_sz + 1)))
        else:
            dpr = max(1.0, float(self.devicePixelRatioF()))
            pm = render_avatar_pixmap(
                self._avatar_path,
                thumb_sz,
                max(3, thumb_sz // 4),
                dpr,
                fallback_color=self._fallback_color,
                fallback_char=(self._label_text[:1] or "?"),
            )
            self._thumb_lbl.setPixmap(pm)
        self._rm_btn.setFixedSize(rm_sz, rm_sz)
        self._rm_btn.setIconSize(QSize(max(8, ic_sz - 1), max(8, ic_sz - 1)))
        self._rm_btn.setIcon(get_icon("win_close", p.text_secondary, max(8, ic_sz - 1), self))


class _RefCandidateRow(QFrame):
    """Clickable character or composition blueprint row inside _RefImagePickerOverlay."""

    clicked = Signal(str)

    def __init__(
        self,
        ref_key: str,
        title: str,
        subtitle: str = "",
        avatar_path: Optional[Path] = None,
        fallback_color: str = "#6B9AC4",
        is_comp: bool = False,
        selected_index: int = 0,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.ref_key = ref_key
        self.setObjectName("AIRefPickerRow")
        self.setProperty("active", "true" if selected_index > 0 else "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        p = theme_manager.palette
        is_dark = p.name == "dark"
        lay = QHBoxLayout(self)
        lay.setContentsMargins(7, 5, 7, 5)
        lay.setSpacing(7)

        thumb_sz = theme_manager.scaled(22, 18)
        thumb = QLabel(self)
        thumb.setFixedSize(thumb_sz, thumb_sz)
        thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if is_comp:
            fg = "#7EDBC0" if (selected_index > 0 and is_dark) else ("#1B6B55" if selected_index > 0 else p.text_secondary)
            ic_s = theme_manager.scaled(14, 12)
            thumb.setPixmap(get_icon("composition", fg, ic_s, self).pixmap(QSize(ic_s, ic_s)))
        else:
            dpr = max(1.0, float(self.devicePixelRatioF()))
            thumb.setPixmap(
                render_avatar_pixmap(
                    avatar_path,
                    thumb_sz,
                    max(4, thumb_sz // 4),
                    dpr,
                    fallback_color=fallback_color,
                    fallback_char=(title[:1] or "?"),
                )
            )
        lay.addWidget(thumb, 0)

        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        t_lbl = QLabel(title, self)
        t_lbl.setMinimumWidth(0)
        t_color = ("#7EDBC0" if is_dark else "#1B6B55") if selected_index > 0 else p.text_primary
        t_lbl.setStyleSheet(f"font-size: 12px; font-weight: {'700' if selected_index > 0 else '500'}; color: {t_color};")
        col.addWidget(t_lbl)
        if subtitle:
            s_lbl = QLabel(subtitle, self)
            s_lbl.setMinimumWidth(0)
            s_lbl.setStyleSheet(f"font-size: 10.5px; color: {p.text_muted};")
            col.addWidget(s_lbl)
        lay.addLayout(col, 1)

        if selected_index > 0:
            badge = QLabel(f"#{selected_index}", self)
            badge.setObjectName("AIRefIndexBadge")
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(badge, 0)
        else:
            plus = QLabel("+", self)
            plus.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {p.text_muted}; padding: 0 3px;")
            lay.addWidget(plus, 0)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.ref_key)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class _RefImagePickerOverlay(PersistentOverlay):
    """Screenshot-safe ordered reference image selector overlay (#1, #2, ...)."""

    ref_toggled = Signal(str)
    ref_moved = Signal(str, int)
    ref_removed = Signal(str)
    fill_scene_requested = Signal()
    clear_all_requested = Signal()

    def __init__(self, host_window: QWidget, anchor: QWidget) -> None:
        super().__init__(host_window, anchor=anchor)
        self._auto_destroy_on_close = True
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 4, 6, 8)
        outer.setSpacing(0)

        self._surface = QFrame(self)
        self._surface.setObjectName("PersistentMenu")

        surf_lay = QVBoxLayout(self._surface)
        surf_lay.setContentsMargins(6, 6, 6, 6)
        surf_lay.setSpacing(4)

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
        self._lay.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self._scroll.setWidget(self._host)
        surf_lay.addWidget(self._scroll)
        outer.addWidget(self._surface)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        self._paint_soft_shadow(painter, self._surface, radius=float(theme_manager.scaled(10, 6)))
        painter.end()
        super().paintEvent(event)

    def _clear_rows(self) -> None:
        while self._lay.count():
            item = self._lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
            elif item.layout() is not None:
                sub = item.layout()
                while sub.count():
                    si = sub.takeAt(0)
                    sw = si.widget()
                    if sw is not None:
                        sw.hide()
                        sw.setParent(None)
                        sw.deleteLater()
                sub.deleteLater()

    def populate(
        self,
        candidates: ImageCandidates,
        selected_refs: List[str],
        resolve_char_thumb: Callable[[CharacterAsset], Optional[Path]],
        width: int = 340,
        anchor: Optional[QWidget] = None,
    ) -> None:
        self._clear_rows()
        p = theme_manager.palette
        is_dark = p.name == "dark"
        selected_pos = {rk: idx for idx, rk in enumerate(selected_refs, start=1)}
        char_by_id = {ch.id: (ch, src) for ch, src in candidates.all_chars}
        comp_by_id = {blk.id: (row_num, blk, summary) for row_num, blk, summary in candidates.comp_blocks}

        # Top header: Send Order + Quick actions
        hdr_row = QHBoxLayout()
        hdr_row.setContentsMargins(4, 2, 2, 2)
        hdr_row.setSpacing(5)
        hdr_lbl = QLabel(tr("ai.ref_picker_selected_hdr"), self._host)
        hdr_lbl.setObjectName("PersistentMenuSection")
        hdr_row.addWidget(hdr_lbl, 1)

        fill_btn = QToolButton(self._host)
        fill_btn.setObjectName("AIRefPickerActionBtn")
        fill_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        fill_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        fill_btn.setText(tr("ai.ref_picker_fill_scene"))
        fill_btn.setEnabled(bool(candidates.scene_char_ids))
        fill_btn.clicked.connect(self.fill_scene_requested.emit)
        hdr_row.addWidget(fill_btn, 0)

        if selected_refs:
            clr_btn = QToolButton(self._host)
            clr_btn.setObjectName("AIRefPickerActionBtn")
            clr_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            clr_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            clr_btn.setText(tr("ai.ref_picker_clear"))
            clr_btn.clicked.connect(self.clear_all_requested.emit)
            hdr_row.addWidget(clr_btn, 0)
        self._lay.addLayout(hdr_row)

        if not selected_refs:
            empty = QLabel(tr("ai.ref_picker_empty_hint"), self._host)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet(f"color: {p.text_muted}; font-size: 11px; padding: 8px 6px;")
            self._lay.addWidget(empty)
        else:
            total = len(selected_refs)
            thumb_sz = theme_manager.scaled(22, 18)
            ic_sm = theme_manager.scaled(12, 10)
            for idx, ref_key in enumerate(selected_refs, start=1):
                row_f = QFrame(self._host)
                row_f.setObjectName("AIRefPickerRow")
                row_f.setProperty("active", "true")
                rl = QHBoxLayout(row_f)
                rl.setContentsMargins(6, 4, 4, 4)
                rl.setSpacing(6)

                badge = QLabel(f"#{idx}", row_f)
                badge.setObjectName("AIRefIndexBadge")
                badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
                rl.addWidget(badge, 0)

                thumb = QLabel(row_f)
                thumb.setFixedSize(thumb_sz, thumb_sz)
                thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
                label_txt = ref_key
                if ref_key.startswith("char:"):
                    hit = char_by_id.get(ref_key[5:])
                    if hit is not None:
                        ch, src = hit
                        label_txt = ch.name or ch.alias or ch.id
                        dpr = max(1.0, float(self.devicePixelRatioF()))
                        thumb.setPixmap(
                            render_avatar_pixmap(
                                resolve_char_thumb(ch) or src,
                                thumb_sz,
                                max(4, thumb_sz // 4),
                                dpr,
                                fallback_color=get_character_color(ch.color_key),
                                fallback_char=(label_txt[:1] or "?"),
                            )
                        )
                elif ref_key.startswith("comp:"):
                    chit = comp_by_id.get(ref_key[5:])
                    if chit is not None:
                        rn, blk, _summ = chit
                        kl = (
                            ("Composition" if blk.type == "composition" else "Camera")
                            if i18n.language == "en"
                            else (
                                ("構図" if blk.type == "composition" else "カメラ")
                                if i18n.language == "ja"
                                else ("构图" if blk.type == "composition" else "镜头")
                            )
                        )
                        label_txt = f"#{rn} {kl}"
                    fg = "#7EDBC0" if is_dark else "#1B6B55"
                    thumb.setPixmap(get_icon("composition", fg, ic_sm + 2, row_f).pixmap(QSize(ic_sm + 2, ic_sm + 2)))
                rl.addWidget(thumb, 0)

                name_lbl = QLabel(label_txt, row_f)
                name_lbl.setMinimumWidth(0)
                fg = "#7EDBC0" if is_dark else "#1B6B55"
                name_lbl.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {fg};")
                rl.addWidget(name_lbl, 1)

                up_btn = HoverIconButton("chevron_up", size=12, parent=row_f)
                up_btn.setToolTip(tr("ai.ref_move_up_tip"))
                up_btn.setEnabled(idx > 1)
                up_btn.clicked.connect(lambda _c=False, rk=ref_key: self.ref_moved.emit(rk, -1))
                rl.addWidget(up_btn, 0)

                dn_btn = HoverIconButton("chevron_down", size=12, parent=row_f)
                dn_btn.setToolTip(tr("ai.ref_move_down_tip"))
                dn_btn.setEnabled(idx < total)
                dn_btn.clicked.connect(lambda _c=False, rk=ref_key: self.ref_moved.emit(rk, 1))
                rl.addWidget(dn_btn, 0)

                rm_btn = HoverIconButton("win_close", size=11, danger=True, parent=row_f)
                rm_btn.setToolTip(tr("ai.ref_remove_tip"))
                rm_btn.clicked.connect(lambda _c=False, rk=ref_key: self.ref_removed.emit(rk))
                rl.addWidget(rm_btn, 0)

                self._lay.addWidget(row_f)

        # Separator + Cast library section
        sep1 = QFrame(self._host)
        sep1.setFrameShape(QFrame.Shape.HLine)
        sep1.setFixedHeight(1)
        sep1.setStyleSheet(f"background-color: {p.divider}; border: none; margin: 3px 2px;")
        self._lay.addWidget(sep1)

        chars_hdr = QLabel(tr("ai.ref_picker_chars_hdr"), self._host)
        chars_hdr.setObjectName("PersistentMenuSection")
        self._lay.addWidget(chars_hdr)

        if not candidates.all_chars:
            no_ch = QLabel(tr("ai.ref_picker_no_chars"), self._host)
            no_ch.setStyleSheet(f"color: {p.text_muted}; font-size: 11px; padding: 6px 8px;")
            self._lay.addWidget(no_ch)
        else:
            for ch, src in candidates.all_chars:
                rk = f"char:{ch.id}"
                title = ch.name or ch.alias or ch.id
                sub = ch.alias.strip()
                row = _RefCandidateRow(
                    rk,
                    title=title,
                    subtitle=sub,
                    avatar_path=resolve_char_thumb(ch) or src,
                    fallback_color=get_character_color(ch.color_key),
                    is_comp=False,
                    selected_index=selected_pos.get(rk, 0),
                    parent=self._host,
                )
                row.clicked.connect(self.ref_toggled.emit)
                self._lay.addWidget(row)

        # Optional Composition blueprints section (ONLY shown if project has any)
        if candidates.comp_blocks:
            sep2 = QFrame(self._host)
            sep2.setFrameShape(QFrame.Shape.HLine)
            sep2.setFixedHeight(1)
            sep2.setStyleSheet(f"background-color: {p.divider}; border: none; margin: 3px 2px;")
            self._lay.addWidget(sep2)

            comps_hdr = QLabel(tr("ai.ref_picker_comps_hdr"), self._host)
            comps_hdr.setObjectName("PersistentMenuSection")
            self._lay.addWidget(comps_hdr)

            for row_num, blk, summary in candidates.comp_blocks:
                rk = f"comp:{blk.id}"
                kl = (
                    ("Composition" if blk.type == "composition" else "Camera")
                    if i18n.language == "en"
                    else (
                        ("構図" if blk.type == "composition" else "カメラ")
                        if i18n.language == "ja"
                        else ("构图" if blk.type == "composition" else "镜头")
                    )
                )
                short_sum = (summary[:30] + "…") if len(summary) > 31 else summary
                row = _RefCandidateRow(
                    rk,
                    title=f"#{row_num} {kl}",
                    subtitle=short_sum,
                    is_comp=True,
                    selected_index=selected_pos.get(rk, 0),
                    parent=self._host,
                )
                row.clicked.connect(self.ref_toggled.emit)
                self._lay.addWidget(row)

        # Ensure newly added children of an already-visible scroll host are shown BEFORE measuring.
        margins = self._lay.contentsMargins()
        spacing = max(0, self._lay.spacing())
        measured_sum = margins.top() + margins.bottom()
        count = self._lay.count()
        for idx_i in range(count):
            it = self._lay.itemAt(idx_i)
            w = it.widget()
            if w is not None:
                w.show()
                h = max(w.sizeHint().height(), w.minimumSizeHint().height(), w.minimumHeight())
            elif it.layout() is not None:
                sub = it.layout()
                for j in range(sub.count()):
                    sw = sub.itemAt(j).widget()
                    if sw is not None:
                        sw.show()
                h = max(sub.sizeHint().height(), sub.minimumSize().height())
            else:
                h = 0
            measured_sum += h + (spacing if idx_i < count - 1 else 0)

        self._lay.invalidate()
        self._lay.activate()
        self._host.updateGeometry()
        self._host.adjustSize()
        measured_h = max(
            measured_sum,
            self._lay.minimumSize().height(),
            self._lay.sizeHint().height(),
            self._host.minimumSizeHint().height(),
            self._host.sizeHint().height(),
        )
        target_w = max(310, min(370, width))
        target_h = max(120, min(430, measured_h + 20))
        self._surface.setFixedSize(target_w, target_h)
        self.adjustSize()
        if anchor is not None:
            self.position_near(anchor, prefer_above=True, offset_y=6)


class _SessionRow(QFrame):
    """Clickable saved conversation row inside _SessionHistoryOverlay with inline delete."""

    selected = Signal(str)
    delete_requested = Signal(str)

    def __init__(self, session: ChatSession, is_active: bool, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.session_id = session.id
        self.setObjectName("AISessionRow")
        self.setProperty("active", "true" if is_active else "false")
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
        self._lay.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self._scroll.setWidget(self._host)
        surf_lay.addWidget(self._scroll)
        outer.addWidget(self._surface)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        self._paint_soft_shadow(painter, self._surface, radius=float(theme_manager.scaled(10, 6)))
        painter.end()
        super().paintEvent(event)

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
        self._pressed = False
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

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            was_pressed = self._pressed
            self._pressed = False
            if was_pressed and self.rect().contains(event.position().toPoint()):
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
    convert_script_requested = Signal(str, str, str)
    hot_reload_toggled = Signal(bool)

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
        self._ref_image_pills: List[_RefImageTagPill] = []
        self._selected_image_refs: List[str] = []
        self._project_image_refs: Dict[str, List[str]] = {}
        self._active_ref_picker: Optional[_RefImagePickerOverlay] = None

        self._sessions: List[ChatSession] = []
        self._active_session: ChatSession = create_session(tr("ai.session_untitled"))
        self._loaded_project_id: Optional[str] = None
        self._assistant_cards: Dict[str, _AssistantMessageCard] = {}
        self._assistant_rows: List[_AssistantMessageRow] = []
        self._user_rows: List[_UserMessageRow] = []
        self._active_stream_card: Optional[_AssistantMessageCard] = None
        self._sticky_prompt_target: Optional[_PromptCard] = None
        self._quoted_text: str = ""
        self._pending_selection_quote: str = ""
        self._pending_selection_label: Optional[QLabel] = None
        self._selection_watcher = _ChatSelectionWatcher(self)
        self._selection_watcher.selection_ready.connect(self._on_chat_selection_ready)
        self._selection_watcher.selection_cleared.connect(self._hide_selection_quote_btn)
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
        self._chat_layout.setSpacing(12)
        self._chat_layout.addStretch(1)
        self._scroll.setWidget(self._chat_host)
        root.addWidget(self._scroll, 1)

        # Single viewport-pinned sticky Copy button for long _PromptCard blocks
        self._sticky_copy_btn = QToolButton(self._scroll.viewport())
        self._sticky_copy_btn.setObjectName("AIPromptFloatingCopyBtn")
        self._sticky_copy_btn.setProperty("copied", "false")
        self._sticky_copy_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._sticky_copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._sticky_copy_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._sticky_copy_shadow = QGraphicsDropShadowEffect(self._sticky_copy_btn)
        self._sticky_copy_shadow.setBlurRadius(12)
        self._sticky_copy_shadow.setOffset(0, 2)
        self._sticky_copy_btn.setGraphicsEffect(self._sticky_copy_shadow)
        self._sticky_copy_btn.clicked.connect(self._on_sticky_prompt_copy_clicked)
        self._sticky_copy_btn.hide()

        # Single viewport-pinned floating Quote button when user highlights chat text
        self._selection_quote_btn = QToolButton(self._scroll.viewport())
        self._selection_quote_btn.setObjectName("AISelectionQuoteBtn")
        self._selection_quote_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._selection_quote_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._selection_quote_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._selection_quote_shadow = QGraphicsDropShadowEffect(self._selection_quote_btn)
        self._selection_quote_shadow.setBlurRadius(12)
        self._selection_quote_shadow.setOffset(0, 2)
        self._selection_quote_btn.setGraphicsEffect(self._selection_quote_shadow)
        self._selection_quote_btn.clicked.connect(self._on_selection_quote_clicked)
        self._selection_quote_btn.hide()

        self._scroll.verticalScrollBar().valueChanged.connect(self._update_sticky_prompt_copy)
        self._scroll.verticalScrollBar().valueChanged.connect(lambda *_: self._hide_selection_quote_btn())
        self._scroll.verticalScrollBar().rangeChanged.connect(
            lambda _mn, _mx: QTimer.singleShot(0, self._update_sticky_prompt_copy)
        )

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

        # Quick controls above scene selector so Skill popup opens cleanly right above its trigger
        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(6)
        self._composer_top_row = top_row

        self.add_skill_btn = QToolButton(self._composer)
        self.add_skill_btn.setObjectName("AIComposerToolBtn")
        self.add_skill_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_skill_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.add_skill_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.add_skill_btn.clicked.connect(lambda _checked=False: self._show_skill_menu(from_keyboard=False))

        self.vision_chip = QToolButton(self._composer)
        self.vision_chip.setObjectName("AIVisionChip")
        self.vision_chip.setCheckable(False)
        self.vision_chip.setProperty("active", "false")
        self.vision_chip.setCursor(Qt.CursorShape.PointingHandCursor)
        self.vision_chip.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.vision_chip.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.vision_chip.clicked.connect(self._show_ref_image_picker)

        self.bridge_btn = QToolButton(self._composer)
        self.bridge_btn.setObjectName("AIBridgeBtn")
        self.bridge_btn.setProperty(
            "hotReload",
            "true" if self._config_manager.config.agent_mirror_hot_reload else "false",
        )
        self.bridge_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bridge_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.bridge_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.bridge_btn.clicked.connect(self._show_bridge_menu)

        self.script_edit_chip = QToolButton(self._composer)
        self.script_edit_chip.setObjectName("AIScriptEditChip")
        self.script_edit_chip.setCheckable(True)
        self.script_edit_chip.setCursor(Qt.CursorShape.PointingHandCursor)
        self.script_edit_chip.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.script_edit_chip.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.script_edit_chip.setChecked(self._config_manager.config.ai_script_edit_mode)
        self.script_edit_chip.toggled.connect(self._on_script_edit_toggled)

        top_row.addWidget(self.add_skill_btn)
        top_row.addWidget(self.vision_chip)
        top_row.addWidget(self.bridge_btn)
        top_row.addStretch(1)
        top_row.addWidget(self.script_edit_chip)
        c_lay.addLayout(top_row)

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

        self._quote_bar = QFrame(self._composer_box)
        self._quote_bar.setObjectName("AIQuotePreviewBar")
        qb_lay = QHBoxLayout(self._quote_bar)
        qb_lay.setContentsMargins(7, 4, 4, 4)
        qb_lay.setSpacing(6)
        self._quote_bar_icon = QLabel(self._quote_bar)
        self._quote_bar_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qb_lay.addWidget(self._quote_bar_icon, 0)
        self._quote_preview_lbl = QLabel(self._quote_bar)
        self._quote_preview_lbl.setObjectName("AIQuotePreviewText")
        self._quote_preview_lbl.setWordWrap(False)
        self._quote_preview_lbl.setMinimumWidth(0)
        qb_lay.addWidget(self._quote_preview_lbl, 1)
        self._quote_clear_btn = HoverIconButton("win_close", size=11, danger=True, parent=self._quote_bar)
        self._quote_clear_btn.clicked.connect(self._clear_quoted_text)
        qb_lay.addWidget(self._quote_clear_btn, 0)
        self._quote_bar.hide()
        box_lay.addWidget(self._quote_bar)

        input_row = QHBoxLayout()
        input_row.setContentsMargins(0, 0, 0, 0)
        input_row.setSpacing(6)

        self.chat_input = _ChatInputEdit(self._composer_box)
        self.chat_input.submit_requested.connect(self._on_send_clicked)
        self.chat_input.at_trigger_requested.connect(self._on_at_triggered)
        self.chat_input.backspace_empty_requested.connect(self._pop_last_skill)
        self.chat_input.focus_changed.connect(self._on_input_focus_changed)
        input_row.addWidget(self.chat_input, 1)

        send_col = QVBoxLayout()
        send_col.setContentsMargins(0, 0, 0, 0)
        send_col.setSpacing(0)
        send_col.addStretch(1)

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

        send_col.addWidget(self.send_btn, 0, Qt.AlignmentFlag.AlignRight)
        send_col.addWidget(self.stop_btn, 0, Qt.AlignmentFlag.AlignRight)
        input_row.addLayout(send_col)
        box_lay.addLayout(input_row)

        c_lay.addWidget(self._composer_box)
        root.addWidget(self._composer)

    # ---- Viewport clamping & resize hooks ----

    def _sync_chat_host_width(self) -> None:
        vp_w = self._scroll.viewport().width()
        if vp_w > 0:
            host_w = max(120, vp_w)
            self._chat_host.setFixedWidth(host_w)
            avail_w = max(180, host_w - 20)
            for urow in self._user_rows:
                if shiboken6.isValid(urow):
                    urow.update_width_limit(avail_w)

    def eventFilter(self, watched, event) -> bool:  # type: ignore[override]
        if watched is self._scroll.viewport() and event.type() == QEvent.Type.Resize:
            self._sync_chat_host_width()
            self._hide_selection_quote_btn()
            QTimer.singleShot(0, self._update_sticky_prompt_copy)
        return super().eventFilter(watched, event)

    def showEvent(self, event: QShowEvent) -> None:  # type: ignore[override]
        super().showEvent(event)
        QTimer.singleShot(0, self._sync_chat_host_width)
        QTimer.singleShot(0, self._refresh_profile_btn)
        QTimer.singleShot(0, self._refresh_session_bar)
        QTimer.singleShot(0, self._update_sticky_prompt_copy)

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
        if self._loaded_project_id:
            self._project_image_refs[self._loaded_project_id] = list(self._selected_image_refs)
        self._hide_sticky_prompt_copy()
        self._hide_selection_quote_btn()
        self._clear_quoted_text()
        self._assistant_cards.clear()
        self._assistant_rows.clear()
        self._user_rows.clear()
        self._active_stream_card = None
        project = self._get_project()
        self._loaded_project_id = project.id
        self._selected_image_refs = list(self._project_image_refs.get(project.id, []))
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
        self._prune_selected_image_refs()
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
        self._hide_sticky_prompt_copy()
        self._hide_selection_quote_btn()
        self._clear_quoted_text()
        self._assistant_cards.clear()
        self._assistant_rows.clear()
        self._user_rows.clear()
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
        self._assistant_rows.clear()
        self._user_rows.clear()
        self._active_stream_card = None
        if not session.messages:
            self._show_empty_state()
            return
        self._clear_chat_widgets()
        last_user_row: Optional[_UserMessageRow] = None
        for msg in session.messages:
            if msg.role == "user":
                urow = _UserMessageRow(
                    msg.content,
                    scope_label=msg.scope_label,
                    skill_names=msg.skill_names,
                    image_count=msg.image_count,
                    image_labels=msg.image_labels,
                    script_edit=bool(msg.script_edit),
                    quoted_text=msg.quoted_text,
                    parent=self._chat_host,
                )
                urow.message_obj = msg
                urow.install_selection_watcher(self._selection_watcher)
                urow.delete_requested.connect(self._on_delete_turn)
                urow.quote_requested.connect(self._on_quote_row)
                self._user_rows.append(urow)
                self._append_chat_widget(urow)
                last_user_row = urow
            else:
                mid = f"ai_{uuid.uuid4().hex[:10]}"
                card = _AssistantMessageCard(
                    mid,
                    scene_hint=msg.scene_hint,
                    show_convert_action=bool(msg.script_edit),
                )
                card.install_selection_watcher(self._selection_watcher)
                card.export_txt_requested.connect(self._on_export_prompts_txt)
                card.insert_script_requested.connect(self._emit_convert_request)
                card.prompt_copy_state_changed.connect(self._on_prompt_copy_state_changed)
                card.set_finished(msg.reasoning, msg.content)
                if msg.error_text:
                    card.set_error(msg.error_text)
                arow = _AssistantMessageRow(card, parent=self._chat_host)
                arow.message_obj = msg
                arow.delete_requested.connect(self._on_delete_turn)
                arow.quote_requested.connect(self._on_quote_row)
                if last_user_row is not None and last_user_row.paired_assistant_row is None:
                    arow.paired_user_row = last_user_row
                    last_user_row.paired_assistant_row = arow
                last_user_row = None
                self._assistant_cards[mid] = card
                self._assistant_rows.append(arow)
                self._append_chat_widget(arow)
        QTimer.singleShot(30, self._scroll_to_bottom)
        QTimer.singleShot(40, self._update_sticky_prompt_copy)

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
        self._prune_selected_image_refs()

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
        self._hide_sticky_prompt_copy()
        self._hide_selection_quote_btn()
        self._user_rows.clear()
        self._assistant_rows.clear()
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

    def _hide_sticky_prompt_copy(self) -> None:
        self._sticky_prompt_target = None
        if hasattr(self, "_sticky_copy_btn"):
            self._sticky_copy_btn.hide()

    def _hide_selection_quote_btn(self) -> None:
        self._pending_selection_quote = ""
        self._pending_selection_label = None
        if hasattr(self, "_selection_quote_btn"):
            self._selection_quote_btn.hide()

    def _on_chat_selection_ready(self, lbl: object, text: str, global_pos: QPoint) -> None:
        if not hasattr(self, "_selection_quote_btn") or not isinstance(lbl, QLabel) or not shiboken6.isValid(lbl):
            return
        self._pending_selection_quote = text
        self._pending_selection_label = lbl
        vp = self._scroll.viewport()
        vp_w, vp_h = vp.width(), vp.height()
        if vp_w <= 0 or vp_h <= 0:
            self._hide_selection_quote_btn()
            return
        btn_sz = self._selection_quote_btn.sizeHint()
        btn_w, btn_h = max(1, btn_sz.width()), max(1, btn_sz.height())
        pt = vp.mapFromGlobal(global_pos)
        x = max(8, min(vp_w - btn_w - 8, pt.x() - btn_w // 2))
        y = pt.y() - btn_h - 10
        if y < 8:
            y = min(max(8, vp_h - btn_h - 8), pt.y() + 14)
        self._selection_quote_btn.resize(btn_w, btn_h)
        self._selection_quote_btn.move(int(x), int(y))
        self._selection_quote_btn.show()
        self._selection_quote_btn.raise_()

    def _on_selection_quote_clicked(self) -> None:
        text = self._pending_selection_quote
        lbl = self._pending_selection_label
        self._hide_selection_quote_btn()
        if lbl is not None and shiboken6.isValid(lbl):
            try:
                lbl.setSelection(0, 0)
            except Exception:
                pass
        if text:
            self._set_quoted_text(text)

    def _set_quoted_text(self, text: str) -> None:
        cleaned = (text or "").strip()
        if not cleaned:
            self._clear_quoted_text()
            return
        self._quoted_text = cleaned
        preview = _collapse_preview(cleaned, 110)
        self._quote_preview_lbl.setText(f"{tr('ai.quote_bar_prefix')}：{preview}")
        self._quote_preview_lbl.setToolTip(cleaned)
        self._quote_bar.show()
        self._composer_box.updateGeometry()
        self.chat_input.setFocus()

    def _clear_quoted_text(self) -> None:
        self._quoted_text = ""
        if hasattr(self, "_quote_bar"):
            self._quote_preview_lbl.setText("")
            self._quote_preview_lbl.setToolTip("")
            self._quote_bar.hide()
            self._composer_box.updateGeometry()

    def _on_quote_row(self, row: object) -> None:
        text = ""
        if isinstance(row, _AssistantMessageRow):
            text = row.selected_text() or row.card.content_text.strip()
        elif isinstance(row, _UserMessageRow):
            text = row.selected_text() or row.bubble._raw_text.strip()
        if not text:
            return
        if len(text) > 600:
            text = text[:599].rstrip() + "…"
        self._hide_selection_quote_btn()
        self._set_quoted_text(text)

    def _on_delete_turn(self, row: object) -> None:
        urow: Optional[_UserMessageRow] = None
        arow: Optional[_AssistantMessageRow] = None
        if isinstance(row, _AssistantMessageRow):
            arow = row
            urow = row.paired_user_row
        elif isinstance(row, _UserMessageRow):
            urow = row
            arow = row.paired_assistant_row
        else:
            return

        if arow is not None and shiboken6.isValid(arow) and arow.card is self._active_stream_card and self.client.is_streaming:
            return

        to_remove_objs: List[ChatMessage] = []
        if urow is not None and shiboken6.isValid(urow) and urow.message_obj is not None:
            to_remove_objs.append(urow.message_obj)
        if arow is not None and shiboken6.isValid(arow) and arow.message_obj is not None:
            to_remove_objs.append(arow.message_obj)

        if to_remove_objs:
            remove_ids = {id(m) for m in to_remove_objs}
            self._active_session.messages = [
                m for m in self._active_session.messages if id(m) not in remove_ids
            ]

        for widget in (urow, arow):
            if widget is None or not shiboken6.isValid(widget):
                continue
            self._chat_layout.removeWidget(widget)
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()

        if urow is not None and urow in self._user_rows:
            self._user_rows.remove(urow)
        if arow is not None:
            if arow in self._assistant_rows:
                self._assistant_rows.remove(arow)
            if shiboken6.isValid(arow.card):
                self._assistant_cards.pop(arow.card.message_id, None)

        self._hide_selection_quote_btn()
        self._update_sticky_prompt_copy()

        if not self._active_session.messages:
            if self._active_session in self._sessions:
                self._sessions.remove(self._active_session)
            self._active_session.title = tr("ai.session_untitled")
            if self._loaded_project_id:
                self.session_store.save_sessions(
                    self._get_storage(), self._loaded_project_id, self._sessions
                )
            self._show_empty_state()
            self._refresh_session_bar()
        else:
            self._active_session.updated_at = time.time()
            self._persist_sessions()

        self.show_feedback_banner(tr("ai.turn_deleted_toast"))

    def _sync_sticky_prompt_copy_style(self) -> None:
        if not hasattr(self, "_sticky_copy_btn"):
            return
        target = self._sticky_prompt_target
        copied = bool(target is not None and shiboken6.isValid(target) and target.is_copied)
        copied_str = "true" if copied else "false"
        if self._sticky_copy_btn.property("copied") != copied_str:
            self._sticky_copy_btn.setProperty("copied", copied_str)
            self._sticky_copy_btn.style().unpolish(self._sticky_copy_btn)
            self._sticky_copy_btn.style().polish(self._sticky_copy_btn)
        p = theme_manager.palette
        is_dark = p.name == "dark"
        ic_sz = theme_manager.scaled(12, 10)
        self._sticky_copy_btn.setIconSize(QSize(ic_sz, ic_sz))
        if copied:
            check_color = "#6BE0AB" if is_dark else "#1F7A52"
            self._sticky_copy_btn.setText(f" {tr('ai.prompt_copied')}")
            self._sticky_copy_btn.setIcon(get_icon("check", check_color, ic_sz, self))
        else:
            self._sticky_copy_btn.setText(f" {tr('ai.prompt_copy')}")
            self._sticky_copy_btn.setIcon(get_icon("copy", p.text_primary, ic_sz, self))
        self._sticky_copy_shadow.setColor(
            QColor(0, 0, 0, 100) if is_dark else QColor(25, 28, 35, 36)
        )
        self._sticky_copy_btn.resize(self._sticky_copy_btn.sizeHint())

    def _on_prompt_copy_state_changed(self) -> None:
        self._sync_sticky_prompt_copy_style()
        self._update_sticky_prompt_copy()

    def _on_sticky_prompt_copy_clicked(self) -> None:
        target = self._sticky_prompt_target
        if target is not None and shiboken6.isValid(target):
            target.trigger_copy()

    def _update_sticky_prompt_copy(self, *_: object) -> None:
        if not hasattr(self, "_sticky_copy_btn"):
            return
        if not self.isVisible() or not self._assistant_cards:
            self._hide_sticky_prompt_copy()
            return
        vp = self._scroll.viewport()
        vp_w = vp.width()
        vp_h = vp.height()
        if vp_w <= 0 or vp_h <= 0:
            self._hide_sticky_prompt_copy()
            return

        s = theme_manager.scaled
        margin_top = s(8, 5)
        margin_right = s(8, 5)
        margin_bottom = s(8, 5)
        btn_sz = self._sticky_copy_btn.sizeHint()
        btn_w = max(1, btn_sz.width())
        btn_h = max(1, btn_sz.height())

        target: Optional[_PromptCard] = None
        target_x = 0
        target_bottom = 0

        for msg_card in self._assistant_cards.values():
            if not shiboken6.isValid(msg_card) or not msg_card.isVisible():
                continue
            for pcard in msg_card.prompt_cards():
                if not shiboken6.isValid(pcard) or not pcard.isVisible():
                    continue
                if not shiboken6.isValid(pcard._header):
                    continue
                body_h = pcard.height() - pcard._header.height()
                if body_h < btn_h + margin_top + margin_bottom:
                    continue
                card_top_left = pcard.mapTo(vp, QPoint(0, 0))
                card_x = card_top_left.x()
                card_bottom = card_top_left.y() + pcard.height()
                header_bottom = pcard._header.mapTo(vp, QPoint(0, pcard._header.height())).y()
                if header_bottom < 6 and card_bottom > margin_bottom + 6:
                    target = pcard
                    target_x = card_x
                    target_bottom = card_bottom
                    break
            if target is not None:
                break

        if target is None:
            self._hide_sticky_prompt_copy()
            return

        if target is not self._sticky_prompt_target:
            self._sticky_prompt_target = target
            self._sync_sticky_prompt_copy_style()
            btn_sz = self._sticky_copy_btn.sizeHint()
            btn_w = max(1, btn_sz.width())
            btn_h = max(1, btn_sz.height())

        card_right = target_x + target.width()
        x = min(vp_w - btn_w - margin_right, card_right - btn_w - margin_right)
        x = max(target_x + margin_right, x)
        y = min(margin_top, target_bottom - btn_h - margin_bottom)

        self._sticky_copy_btn.resize(btn_w, btn_h)
        self._sticky_copy_btn.move(int(x), int(y))
        if not self._sticky_copy_btn.isVisible():
            self._sticky_copy_btn.show()
        self._sticky_copy_btn.raise_()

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

    def _resolve_char_thumb_path(self, ch: CharacterAsset) -> Optional[Path]:
        storage = self._get_storage()
        project = self._get_project()
        for rel in (ch.image_rel_path, ch.source_image_rel_path):
            if rel:
                resolved = storage.resolve_asset_path(project.id, rel)
                if resolved is not None and resolved.is_file():
                    return resolved
        return None

    def _image_candidates(self) -> ImageCandidates:
        return list_project_image_candidates(
            project=self._get_project(),
            storage=self._get_storage(),
            active_block_id=self._get_active_block_id(),
            scope=self._config_manager.config.ai_context_scope,
            pinned_scene_id=self._pinned_scene_id,
            lang=i18n.language,
        )

    def _prune_selected_image_refs(self) -> None:
        cands = self._image_candidates()
        valid = {f"char:{ch.id}" for ch, _src in cands.all_chars}
        valid.update(f"comp:{blk.id}" for _rn, blk, _summ in cands.comp_blocks)
        cleaned: List[str] = []
        for rk in self._selected_image_refs:
            if rk in valid and rk not in cleaned:
                cleaned.append(rk)
        self._selected_image_refs = cleaned
        if self._loaded_project_id:
            self._project_image_refs[self._loaded_project_id] = list(cleaned)
        self._refresh_ref_image_ui(cands)

    def _refresh_ref_image_ui(self, cands: Optional[ImageCandidates] = None) -> None:
        count = len(self._selected_image_refs)
        active = count > 0
        if active:
            self.vision_chip.setText(f" {tr('ai.vision_chip_fmt', count=count)}")
        else:
            self.vision_chip.setText(f" {tr('ai.vision_chip_empty')}")
        active_str = "true" if active else "false"
        if self.vision_chip.property("active") != active_str:
            self.vision_chip.setProperty("active", active_str)
            self.vision_chip.style().unpolish(self.vision_chip)
            self.vision_chip.style().polish(self.vision_chip)
        p = theme_manager.palette
        ic_sm = theme_manager.scaled(12, 10)
        self.vision_chip.setIconSize(QSize(ic_sm, ic_sm))
        self.vision_chip.setIcon(get_icon("image", p.accent if active else p.text_secondary, ic_sm, self))
        self._refresh_composer_tags(cands)

    def _show_ref_image_picker(self) -> None:
        if PersistentOverlay.is_open_for(self.vision_chip):
            PersistentOverlay.close_all()
            return
        if PersistentOverlay.was_just_toggled_closed(self.vision_chip):
            return
        PersistentOverlay.close_all()
        self._prune_selected_image_refs()
        overlay = _RefImagePickerOverlay(self.vision_chip.window(), self.vision_chip)
        overlay.ref_toggled.connect(self._toggle_ref_image)
        overlay.ref_moved.connect(self._move_ref_image)
        overlay.ref_removed.connect(self._remove_ref_image)
        overlay.fill_scene_requested.connect(self._fill_scene_characters)
        overlay.clear_all_requested.connect(self._clear_all_ref_images)
        self._active_ref_picker = overlay
        overlay.populate(
            self._image_candidates(),
            list(self._selected_image_refs),
            self._resolve_char_thumb_path,
            width=max(320, min(370, self.width() - 28)),
            anchor=self.vision_chip,
        )

    def _schedule_ref_picker_refresh(self) -> None:
        ov = self._active_ref_picker
        if ov is None or not shiboken6.isValid(ov) or not ov.isVisible():
            return

        def _do_refresh() -> None:
            if not shiboken6.isValid(ov) or not ov.isVisible():
                return
            ov.populate(
                self._image_candidates(),
                list(self._selected_image_refs),
                self._resolve_char_thumb_path,
                width=max(320, min(370, self.width() - 28)),
                anchor=self.vision_chip,
            )

        QTimer.singleShot(0, _do_refresh)

    def _toggle_ref_image(self, ref_key: str) -> None:
        if ref_key in self._selected_image_refs:
            self._selected_image_refs.remove(ref_key)
        else:
            self._selected_image_refs.append(ref_key)
            prof = self.active_profile()
            if prof is not None and not prof.supports_vision:
                self.show_feedback_banner(tr("ai.vision_no_profile_warn", name=prof.name))
        self._prune_selected_image_refs()
        self._schedule_ref_picker_refresh()

    def _move_ref_image(self, ref_key: str, delta: int) -> None:
        if ref_key not in self._selected_image_refs:
            return
        idx = self._selected_image_refs.index(ref_key)
        new_idx = idx + int(delta)
        if 0 <= new_idx < len(self._selected_image_refs):
            self._selected_image_refs[idx], self._selected_image_refs[new_idx] = (
                self._selected_image_refs[new_idx],
                self._selected_image_refs[idx],
            )
            self._prune_selected_image_refs()
            self._schedule_ref_picker_refresh()

    def _remove_ref_image(self, ref_key: str) -> None:
        if ref_key in self._selected_image_refs:
            self._selected_image_refs.remove(ref_key)
            self._prune_selected_image_refs()
            self._schedule_ref_picker_refresh()

    def _fill_scene_characters(self) -> None:
        cands = self._image_candidates()
        added = False
        for cid in cands.scene_char_ids:
            rk = f"char:{cid}"
            if rk not in self._selected_image_refs:
                self._selected_image_refs.append(rk)
                added = True
        if added:
            prof = self.active_profile()
            if prof is not None and not prof.supports_vision:
                self.show_feedback_banner(tr("ai.vision_no_profile_warn", name=prof.name))
        self._prune_selected_image_refs()
        self._schedule_ref_picker_refresh()

    def _clear_all_ref_images(self) -> None:
        if not self._selected_image_refs:
            return
        self._selected_image_refs.clear()
        self._prune_selected_image_refs()
        self._schedule_ref_picker_refresh()

    def _on_script_edit_toggled(self, checked: bool) -> None:
        self._config_manager.config.ai_script_edit_mode = bool(checked)
        self._config_manager.save()
        p = theme_manager.palette
        ic_sm = theme_manager.scaled(12, 10)
        self.script_edit_chip.setIcon(
            get_icon("edit", p.comp_tag_text if checked else p.text_secondary, ic_sm, self)
        )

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
        self._refresh_composer_tags()

    def _refresh_composer_tags(self, cands: Optional[ImageCandidates] = None) -> None:
        for pill in self._skill_tag_pills:
            pill.hide()
            self._skill_tags_layout.removeWidget(pill)
            pill.setParent(None)
            pill.deleteLater()
        self._skill_tag_pills.clear()

        for rpill in self._ref_image_pills:
            rpill.hide()
            self._skill_tags_layout.removeWidget(rpill)
            rpill.setParent(None)
            rpill.deleteLater()
        self._ref_image_pills.clear()

        selected_skills = self.active_skills()
        for skill in selected_skills:
            pill = _SkillTagPill(skill, self._skill_tags_host)
            pill.remove_requested.connect(self._remove_skill)
            self._skill_tags_layout.addWidget(pill)
            self._skill_tag_pills.append(pill)

        if self._selected_image_refs:
            if cands is None:
                cands = self._image_candidates()
            char_map = {ch.id: (ch, src) for ch, src in cands.all_chars}
            comp_map = {blk.id: (rn, blk, summ) for rn, blk, summ in cands.comp_blocks}
            for idx, rk in enumerate(self._selected_image_refs, start=1):
                if rk.startswith("char:"):
                    hit = char_map.get(rk[5:])
                    if hit is None:
                        continue
                    ch, src = hit
                    rpill = _RefImageTagPill(
                        rk,
                        idx,
                        ch.name or ch.alias or ch.id,
                        avatar_path=self._resolve_char_thumb_path(ch) or src,
                        fallback_color=get_character_color(ch.color_key),
                        is_comp=False,
                        parent=self._skill_tags_host,
                    )
                elif rk.startswith("comp:"):
                    chit = comp_map.get(rk[5:])
                    if chit is None:
                        continue
                    rn, blk, _summ = chit
                    kl = (
                        ("Composition" if blk.type == "composition" else "Camera")
                        if i18n.language == "en"
                        else (
                            ("構図" if blk.type == "composition" else "カメラ")
                            if i18n.language == "ja"
                            else ("构图" if blk.type == "composition" else "镜头")
                        )
                    )
                    rpill = _RefImageTagPill(
                        rk,
                        idx,
                        f"#{rn} {kl}",
                        is_comp=True,
                        parent=self._skill_tags_host,
                    )
                else:
                    continue
                rpill.clicked.connect(self._show_ref_image_picker)
                rpill.remove_requested.connect(self._remove_ref_image)
                self._skill_tags_layout.addWidget(rpill)
                self._ref_image_pills.append(rpill)

        self._skill_tags_host.setVisible(bool(selected_skills) or bool(self._ref_image_pills))
        self._skill_tags_layout.invalidate()
        self._composer_box.updateGeometry()

    def _toggle_skill(self, skill_id: str) -> None:
        cur = list(self._config_manager.config.ai_active_skill_ids)
        if skill_id in cur:
            cur.remove(skill_id)
        else:
            cur.append(skill_id)
            skill = next((s for s in self._skills if s.id == skill_id), None)
            if skill is not None and skill.suggest_vision and not self._selected_image_refs:
                self._fill_scene_characters()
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
            position_anchor=None,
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

    # ---- Subscription AI / External Agent Bridge (Plan A + Plan B) ----

    def _refresh_bridge_btn_style(self) -> None:
        enabled = bool(self._config_manager.config.agent_mirror_hot_reload)
        val = "true" if enabled else "false"
        if self.bridge_btn.property("hotReload") != val:
            self.bridge_btn.setProperty("hotReload", val)
            self.bridge_btn.style().unpolish(self.bridge_btn)
            self.bridge_btn.style().polish(self.bridge_btn)
        p = theme_manager.palette
        ic_sm = theme_manager.scaled(12, 10)
        self.bridge_btn.setIconSize(QSize(ic_sm, ic_sm))
        self.bridge_btn.setIcon(
            get_icon("link", p.accent if enabled else p.text_secondary, ic_sm, self)
        )

    def _show_bridge_menu(self) -> None:
        def _populate(menu: PersistentMenu) -> None:
            p = theme_manager.palette
            ic_sz = theme_manager.scaled(13, 11)
            menu.add_section(tr("bridge.section_web"))
            menu.add_item(
                tr("bridge.copy_web_pack"),
                callback=self._on_copy_web_ai_pack,
                icon=get_icon("copy", p.text_secondary, ic_sz, self),
                tooltip=tr("bridge.copy_web_pack_tip"),
            )
            menu.add_item(
                tr("bridge.sync_from_clipboard"),
                callback=self._on_sync_from_clipboard,
                icon=get_icon("insert_below", p.accent, ic_sz, self),
                tooltip=tr("bridge.sync_from_clipboard_tip"),
            )
            menu.add_item(
                tr("bridge.open_assets_folder"),
                callback=self._on_open_assets_folder,
                icon=get_icon("folder", p.text_secondary, ic_sz, self),
            )
            menu.add_separator()
            menu.add_section(tr("bridge.section_local_agent"))
            menu.add_item(
                tr("bridge.copy_local_agent_prompt"),
                callback=self._on_copy_local_agent_handoff,
                icon=get_icon("sparkles", p.accent, ic_sz, self),
                tooltip=tr("bridge.copy_local_agent_prompt_tip"),
            )
            menu.add_item(
                tr("bridge.open_mirror_folder"),
                callback=self._on_open_mirror_folder,
                icon=get_icon("external_link", p.text_secondary, ic_sz, self),
            )
            menu.add_item(
                tr("bridge.toggle_hot_reload"),
                callback=self._on_toggle_hot_reload,
                checkable=True,
                checked=bool(self._config_manager.config.agent_mirror_hot_reload),
            )

        PersistentMenu.toggle_for(
            self.bridge_btn,
            _populate,
            prefer_above=True,
            min_width=270,
            max_width=360,
            offset_y=6,
        )

    def _on_copy_web_ai_pack(self) -> None:
        self._prune_selected_image_refs()
        prof = self.active_profile()
        pack_text, meta = build_web_ai_clipboard_pack(
            project=self._get_project(),
            storage=self._get_storage(),
            active_block_id=self._get_active_block_id(),
            scope=self._config_manager.config.ai_context_scope,
            pinned_scene_id=self._pinned_scene_id,
            selected_skills=self.active_skills(),
            selected_image_refs=list(self._selected_image_refs) or None,
            user_draft=self.chat_input.toPlainText().strip(),
            quoted_text=self._quoted_text,
            script_edit=self.script_edit_chip.isChecked(),
            extra_system_prompt=(prof.system_prompt_extra if prof is not None else ""),
            lang=i18n.language,
        )
        QApplication.clipboard().setText(pack_text)
        self.show_feedback_banner(
            tr(
                "bridge.copied_web_pack_toast",
                chars=meta["char_count"],
                skills=meta["skill_count"],
                refs=meta["ref_count"],
            )
        )

    def _on_sync_from_clipboard(self) -> None:
        raw = QApplication.clipboard().text() or ""
        if not raw.strip() or not parse_ai_text_to_blocks(raw, self._get_project()):
            self.show_feedback_banner(tr("bridge.clipboard_empty_warn"))
            return
        self._emit_convert_request(raw)

    def _on_open_assets_folder(self) -> None:
        storage = self._get_storage()
        project = self._get_project()
        assets_dir = storage.assets_dir(project.id)
        assets_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(assets_dir)))

    def _on_copy_local_agent_handoff(self) -> None:
        storage = self._get_storage()
        project = self._get_project()
        try:
            write_agent_guide_files(storage.storage_root)
            storage.sync_project_mirror(project)
        except OSError:
            pass
        self._prune_selected_image_refs()
        prompt = build_local_agent_handoff_prompt(
            project=project,
            storage=storage,
            active_block_id=self._get_active_block_id(),
            scope=self._config_manager.config.ai_context_scope,
            pinned_scene_id=self._pinned_scene_id,
            selected_skills=self.active_skills(),
            selected_image_refs=list(self._selected_image_refs) or None,
            user_draft=self.chat_input.toPlainText().strip(),
            quoted_text=self._quoted_text,
            script_edit=self.script_edit_chip.isChecked(),
            lang=i18n.language,
            all_skills=self._skills,
        )
        QApplication.clipboard().setText(prompt)
        self.show_feedback_banner(tr("bridge.copied_local_agent_toast", file=MIRROR_FILENAME))

    def _on_open_mirror_folder(self) -> None:
        storage = self._get_storage()
        project = self._get_project()
        try:
            write_agent_guide_files(storage.storage_root)
            storage.sync_project_mirror(project)
        except OSError:
            pass
        proj_dir = storage.project_dir(project.id)
        proj_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(proj_dir)))

    def _on_toggle_hot_reload(self) -> None:
        new_val = not bool(self._config_manager.config.agent_mirror_hot_reload)
        self._config_manager.config.agent_mirror_hot_reload = new_val
        self._config_manager.save()
        self._refresh_bridge_btn_style()
        self.hot_reload_toggled.emit(new_val)
        self.show_feedback_banner(
            tr("bridge.hot_reload_on_toast" if new_val else "bridge.hot_reload_off_toast")
        )

    # ---- Sending & Streaming ----

    def _emit_convert_request(self, raw_text: str) -> None:
        self.convert_script_requested.emit(
            raw_text,
            self._config_manager.config.ai_context_scope,
            self._pinned_scene_id or "",
        )

    def _build_base_system_prompt(
        self,
        selected_skills: List[AISkill],
        script_edit: bool = False,
        extra_prompt: str = "",
    ) -> str:
        rules = (
            "你是《熙云剧本台》内置的创作与分镜 AI 助手。请严格遵循以下理解与表达原则：\n"
            "1. 剧本行格式：`[场景 Sxx]` 为场景头；`[台词] 说话人：某角色 | 台词：...` 中冒号后的角色就是该句台词的明确说话人（已绑定，绝不是未指定角色）；`[镜头 · 景别] 画面说明：...` 为镜头与机位；`[构图 · 构图方式] 画面构图：...` 为画面构图与视角排布；`[描写]` 为动作/环境；`[正文]` 为叙述。\n"
            "2. 在短剧、动画或视频分镜的镜头说明中，「看着我 / 面向我 / 朝我微笑」默认表示第一人称 POV（观众/镜头主观视角），不要将其误判为“漏写角色名或缺少人物设定”。\n"
            "3. **表达务必简洁、高密度、易扫读**：除非用户明确要求长篇详述，否则默认控制在 150~300 字或 3~5 条精炼要点内，直接给有用结论、示范或提示词；禁止写七八大章面面俱到的套话分析。\n"
            "4. **生图/生视频提示词严禁写入自定义角色名，且严禁把构图示意图当成视频参考图**：剧本中的角色名或简称（如“雾宁”“林川”）仅供理解剧情使用，任何生图/视频模型都不识别自定义名字，写入反而分散注意力。编写 ` ```prompt ` 或任何英文/中文生成提示词时，一律改用客观外貌/性别/身份代词 + `<Picture N>` / `<图片N>` 指代（例如：**禁止**写 `<Subject 1> is 雾宁 from <Picture 1>`，**应写** `<Subject 1> is the young woman from <Picture 1>`）。同时，严禁把文字版 `可视化构图[...]` 或构图示意图当成视频/生图输入参考图写进提示词或 `retention_analysis`（如 `weak_reference`）；若用户指定了参考图，必须严格按用户编号 `#1`=`<Picture 1>`、`#2`=`<Picture 2>` 引用。"
        )
        if script_edit:
            rules += (
                "\n5. **已开启【编辑剧本】模式 — 必须输出可直接转换的结构化剧本**：请把可直接应用到编辑器的剧本正文放进独立的 ` ```script ` 代码块内，每行一条软件原生标记（不要加数字序号、列表符或 `地点：/画面说明：/画面构图：` 等冗余前缀）：\n"
                "   - `[场景] 地点 | 时间`\n"
                "   - `[镜头 · 景别] 镜头与画面说明`\n"
                "   - `[构图 · 构图方式] 构图说明`\n"
                "   - `[描写] 动作、环境或氛围描写`\n"
                "   - `[台词] 角色名（神态）：台词内容`\n"
                "   - `[正文] 叙述段落`\n"
                "   正文中提及角色时写 `@角色名`；简短改动说明放在 ` ```script ` 代码块之外。\n"
                "   **编排节奏建议**：充分发挥 6 类块的各自优势交替排布（即便是纯视觉/无台词戏，也可省略 `[台词]` 后自然穿插 `[镜头]` 交代运镜、`[构图]` 锚定关键空间、`[描写]` 刻画微动作/光影与声效、`[正文]` 做情绪留白），`[构图台]` 优先配在关键调度画面下，使节奏有主次和呼吸感。\n"
                "6. **`[构图台]` 自动同步规则（重要）**：每当你新增或改写 `[镜头 · ...]` / `[构图 · ...]` 行，并且剧本里涉及可视化构图、人物站位、入镜占比、多人同框或前景/背景设计时，请紧跟在该行正下方输出一行单行 JSON `[构图台] {...}`，软件会自动据此生成/同步构图台画面！\n"
                "   字段说明：\n"
                "   - `template`: `rule_of_thirds | center | symmetry | foreground_frame | over_shoulder | negative_space | low_angle | high_angle | pov | diagonal`\n"
                "   - `aspect`: `16:9 | 9:16 | 2.39:1 | 4:3 | 1:1`\n"
                "   - `params`: 按模板选填 `anchor`(`left_third|center|right_third`), `vertical`/`horizon`(`upper|middle|lower`), `fg_ratio`(0-55), `frame_shape`(`doorway|window|arch|foliage|sides`), `fg_blur`(`sharp|soft|heavy|silhouette`), `shoulder_side`(`left|right`), `space_side`(`left|right|top`), `space_ratio`(40-75), `sym_mode`(`vertical_axis|corridor|reflection`), `vignette`(`none|soft|strong`), `tilt`(`mild|dramatic`), `pov_frame`(`clean|hands|viewfinder`), `diag_dir`(`bl_tr|tl_br`)\n"
                "   - `A`(背景): `{\"visual\":\"mountains|city_street|classroom|hallway|sea_horizon|neon_night|forest|interior\",\"text\":\"简述\"}`\n"
                "   - `B`(主体人物): `{\"character\":\"角色名\",\"framing\":\"full_body|knees|half_body|bust|head_closeup\",\"facing\":\"front|three_quarter_left|three_quarter_right|left|right|back|over_shoulder_look\",\"pose\":\"可选\",\"extras\":[{\"character\":\"角色2\",\"position\":\"left|center|right|back_left|back_right\",\"framing\":\"...\",\"facing\":\"...\"}]}`\n"
                "   - `C`(前景): `{\"visual\":\"roadside_tree|door_frame|window_frame|blurred_crowd|branches|table_cup|railing|rain_bokeh\",\"text\":\"简述\"}` 或过肩人物 `{\"character\":\"角色名\",\"framing\":\"bust\",\"facing\":\"back\"}`\n"
                "   示例（必须与紧邻的上一行剧本描述严格一致）：\n"
                "   `[构图 · 前景框式] 透过虚化的玻璃窗框望向黄昏街道上的 @雾宁，半身侧朝左`\n"
                "   `[构图台] {\"template\":\"foreground_frame\",\"aspect\":\"16:9\",\"params\":{\"frame_shape\":\"window\",\"fg_ratio\":32,\"fg_blur\":\"soft\",\"anchor\":\"center\"},\"A\":{\"visual\":\"city_street\",\"text\":\"黄昏街道\"},\"B\":{\"character\":\"雾宁\",\"framing\":\"half_body\",\"facing\":\"left\"},\"C\":{\"visual\":\"window_frame\",\"text\":\"玻璃窗框\"}}`"
            )
        parts = [rules]
        for idx, sk in enumerate(selected_skills, start=1):
            if sk.prompt.strip():
                parts.append(f"【已启用 Skill {idx}：{sk.name}】\n{sk.prompt.strip()}")
        extra = (extra_prompt or "").strip()
        if extra:
            parts.append(f"【用户附加系统指令】\n{extra}")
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
        quoted_text = self._quoted_text.strip()
        self._clear_quoted_text()
        self._hide_selection_quote_btn()
        self._prune_selected_image_refs()
        ordered_refs = list(self._selected_image_refs)
        bundle = build_script_context(
            project=self._get_project(),
            storage=self._get_storage(),
            active_block_id=self._get_active_block_id(),
            scope=self._config_manager.config.ai_context_scope,
            pinned_scene_id=self._pinned_scene_id,
            include_images=bool(ordered_refs),
            selected_image_refs=ordered_refs,
            lang=i18n.language,
        )

        script_edit = self.script_edit_chip.isChecked()
        sys_prompt = self._build_base_system_prompt(
            selected_skills,
            script_edit=script_edit,
            extra_prompt=prof.system_prompt_extra,
        )
        messages: List[Dict[str, Any]] = [{"role": "system", "content": sys_prompt}]

        if quoted_text:
            quoted_lines = "\n".join(f"> {ln}" for ln in quoted_text.splitlines())
            user_turn_text = (
                f"【用户引用的内容】\n{quoted_lines}\n\n"
                f"【针对上述引用的提问 / 要求】\n{user_text}"
            )
        else:
            user_turn_text = user_text

        text_payload = (
            f"{bundle.text_context}\n\n---\n【用户请求】\n{user_turn_text}"
            if bundle.text_context
            else user_turn_text
        )

        # Slice history by profile.history_turns AND fit within ~85% of profile.context_length
        max_hist = max(0, int(prof.history_turns))
        cand_hist = (
            [m for m in self._active_session.messages[-max_hist:] if m.content.strip()]
            if max_hist > 0
            else []
        )
        if int(prof.context_length) > 0 and cand_hist:
            base_tokens = _estimate_tokens(sys_prompt) + _estimate_tokens(text_payload)
            budget = max(0, int(int(prof.context_length) * 0.85) - base_tokens)
            kept: List[ChatMessage] = []
            used = 0
            for prev in reversed(cand_hist):
                cost = _estimate_tokens(prev.content)
                if kept and used + cost > budget:
                    break
                if not kept and cost > budget:
                    break
                kept.append(prev)
                used += cost
            kept.reverse()
            cand_hist = kept

        for prev in cand_hist:
            hist_content = prev.content
            if prev.quoted_text.strip():
                hist_content = f"> {prev.quoted_text.strip()}\n\n{hist_content}"
            messages.append({"role": prev.role, "content": hist_content})

        if bundle.attached_images:
            content_parts: List[Dict[str, Any]] = [{"type": "text", "text": text_payload}]
            for img in bundle.attached_images:
                content_parts.append({"type": "image_url", "image_url": {"url": img.data_url}})
            messages.append({"role": "user", "content": content_parts})
        else:
            messages.append({"role": "user", "content": text_payload})

        skill_names = [s.name for s in selected_skills]
        image_labels = [f"#{img.index} {img.char_name}" for img in bundle.attached_images]
        scene_hint = bundle.scene_label.split(" · ")[0] if bundle.scene_label else ""
        now = time.time()
        user_msg = ChatMessage(
            role="user",
            content=user_text,
            scope_label=bundle.scope_label,
            skill_names=skill_names,
            image_count=len(bundle.attached_images),
            image_labels=image_labels,
            scene_hint=scene_hint,
            script_edit=script_edit,
            quoted_text=quoted_text,
            timestamp=now,
        )
        self._active_session.messages.append(user_msg)
        self._active_session.updated_at = now
        self._persist_sessions()

        urow = _UserMessageRow(
            user_text,
            scope_label=bundle.scope_label,
            skill_names=skill_names,
            image_count=len(bundle.attached_images),
            image_labels=image_labels,
            script_edit=script_edit,
            quoted_text=quoted_text,
            parent=self._chat_host,
        )
        urow.message_obj = user_msg
        urow.install_selection_watcher(self._selection_watcher)
        urow.delete_requested.connect(self._on_delete_turn)
        urow.quote_requested.connect(self._on_quote_row)
        self._user_rows.append(urow)
        self._append_chat_widget(urow)

        msg_id = f"ai_{uuid.uuid4().hex[:10]}"
        card = _AssistantMessageCard(
            msg_id,
            scene_hint=scene_hint,
            show_convert_action=script_edit,
        )
        card.install_selection_watcher(self._selection_watcher)
        card.export_txt_requested.connect(self._on_export_prompts_txt)
        card.insert_script_requested.connect(self._emit_convert_request)
        card.prompt_copy_state_changed.connect(self._on_prompt_copy_state_changed)
        arow = _AssistantMessageRow(card, parent=self._chat_host)
        arow.paired_user_row = urow
        urow.paired_assistant_row = arow
        arow.delete_requested.connect(self._on_delete_turn)
        arow.quote_requested.connect(self._on_quote_row)
        arow.set_streaming(True)
        self._assistant_cards[msg_id] = card
        self._assistant_rows.append(arow)
        self._active_stream_card = card
        self._pending_stream_meta[msg_id] = {
            "scene_hint": scene_hint,
            "script_edit": script_edit,
            "assistant_row": arow,
        }
        self._append_chat_widget(arow)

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
        arow: Optional[_AssistantMessageRow] = meta.get("assistant_row")
        if card is not None:
            card.set_finished(full_reasoning, full_content)
        if full_content.strip() or full_reasoning.strip():
            now = time.time()
            ai_msg = ChatMessage(
                role="assistant",
                content=full_content,
                reasoning=full_reasoning,
                scene_hint=meta.get("scene_hint", ""),
                script_edit=bool(meta.get("script_edit", False)),
                timestamp=now,
            )
            self._active_session.messages.append(ai_msg)
            if arow is not None and shiboken6.isValid(arow):
                arow.message_obj = ai_msg
            self._active_session.updated_at = now
            self._persist_sessions()
        if arow is not None and shiboken6.isValid(arow):
            arow.set_streaming(False)
        self._active_stream_card = None
        QTimer.singleShot(30, self._scroll_to_bottom)
        QTimer.singleShot(40, self._update_sticky_prompt_copy)

    def _on_stream_failed(self, msg_id: str, error_text: str) -> None:
        self._stream_ui_timer.stop()
        self.stop_btn.hide()
        self.send_btn.show()
        card = self._assistant_cards.get(msg_id)
        meta = self._pending_stream_meta.pop(msg_id, {})
        arow: Optional[_AssistantMessageRow] = meta.get("assistant_row")
        if card is not None:
            card.set_error(error_text)
        now = time.time()
        ai_msg = ChatMessage(
            role="assistant",
            content=(card.content_text if card is not None else ""),
            reasoning=(card.reasoning_text if card is not None else ""),
            scene_hint=meta.get("scene_hint", ""),
            error_text=error_text,
            timestamp=now,
        )
        self._active_session.messages.append(ai_msg)
        if arow is not None and shiboken6.isValid(arow):
            arow.message_obj = ai_msg
            arow.set_streaming(False)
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
            export_prompts_to_txt(Path(picked), blocks, include_headers=(len(blocks) > 1))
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
        self.bridge_btn.setText(f" {tr('bridge.btn_label')}")
        self.bridge_btn.setToolTip(tr("bridge.btn_tip"))
        self.script_edit_chip.setText(f" {tr('ai.script_edit_chip')}")
        self.script_edit_chip.setToolTip(tr("ai.script_edit_tip"))
        self._update_vision_tooltip()
        self.chat_input.setPlaceholderText(tr("ai.input_placeholder_v2"))
        self.send_btn.setToolTip(tr("ai.send_tip"))
        self.stop_btn.setToolTip(tr("ai.stop_tip"))
        self._refresh_session_bar()
        self._refresh_ref_image_ui()
        self.refresh_context_preview()
        self._selection_quote_btn.setText(f" {tr('ai.quote_selection_btn')}")
        self._quote_clear_btn.setToolTip(tr("ai.quote_clear_tip"))
        if self._quoted_text:
            self._quote_preview_lbl.setText(f"{tr('ai.quote_bar_prefix')}：{_collapse_preview(self._quoted_text, 110)}")
        if self._empty_state_widget is not None:
            self._show_empty_state()
        for urow in self._user_rows:
            if shiboken6.isValid(urow):
                urow.retranslate_ui()
        for arow in self._assistant_rows:
            if shiboken6.isValid(arow):
                arow.retranslate_ui()
        self._sync_sticky_prompt_copy_style()
        self._update_sticky_prompt_copy()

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
        self._refresh_ref_image_ui()
        self._refresh_bridge_btn_style()
        self.script_edit_chip.setIconSize(QSize(ic_sm, ic_sm))
        self.script_edit_chip.setIcon(
            get_icon("edit", p.comp_tag_text if self.script_edit_chip.isChecked() else p.text_secondary, ic_sm, self)
        )

        self.send_btn.setFixedSize(btn_sz, btn_sz)
        self.send_btn.setIconSize(QSize(s(14, 11), s(14, 11)))
        self.send_btn.setIcon(get_icon("send", "#FFFFFF", s(14, 11), self))

        self.stop_btn.setFixedSize(btn_sz, btn_sz)
        self.stop_btn.setIconSize(QSize(ic_sm, ic_sm))
        self.stop_btn.setIcon(get_icon("stop_square", "#FFFFFF", ic_sm, self))

        self._selection_quote_btn.setIconSize(QSize(ic_sm, ic_sm))
        self._selection_quote_btn.setIcon(get_icon("quote", p.accent, ic_sm, self))
        self._selection_quote_shadow.setColor(
            QColor(0, 0, 0, 110) if p.name == "dark" else QColor(25, 28, 35, 42)
        )
        self._quote_bar_icon.setPixmap(get_icon("quote", p.accent, ic_sm, self).pixmap(QSize(ic_sm, ic_sm)))
        self._quote_clear_btn.refresh_icon()

        self.context_bar.apply_theme()
        self.skills_btn.refresh_icon()
        self.settings_btn.refresh_icon()
        self.close_btn.refresh_icon()
        for pill in self._skill_tag_pills:
            pill.apply_theme()
        for rpill in self._ref_image_pills:
            rpill.apply_theme()
        for urow in self._user_rows:
            if shiboken6.isValid(urow):
                urow.apply_theme()
        for arow in self._assistant_rows:
            if shiboken6.isValid(arow):
                arow.apply_theme()
        if self._empty_state_widget is not None:
            self._show_empty_state()
        self._sync_chat_host_width()
        self._sync_sticky_prompt_copy_style()
        QTimer.singleShot(0, self._update_sticky_prompt_copy)
