"""Non-focus-stealing, screen-clamped floating popups for @ mentions and / block commands."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, List, Optional

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QGuiApplication, QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.i18n import tr
from core.models import VALID_BLOCK_TYPES, CharacterAsset
from ui.icons import get_icon
from ui.theme import get_character_color, theme_manager
from ui.widgets.avatar_label import AvatarLabel

_CMD_ICON_MAP = {
    "body": "align_left",
    "dialogue": "message",
    "action": "feather",
    "camera": "camera",
    "composition": "composition",
    "scene": "clapperboard",
}

_CMD_KEYWORDS = {
    "body": ("body", "text", "prose", "plain", "b", "t", "正文", "文本", "zhengwen"),
    "dialogue": ("dialogue", "dial", "d", "台词", "taici"),
    "action": (
        "action", "act", "a", "direction", "dir", "desc", "description", "narration", "note",
        "动作", "描写", "旁白", "环境", "氛围", "补充", "音效", "声音", "dongzuo", "miaoxie", "pangbai", "sfx",
    ),
    "camera": ("camera", "cam", "c", "镜头", "摇镜", "跟镜", "jingtou"),
    "composition": ("composition", "comp", "frame", "framing", "g", "构图", "構図", "画面", "goutu"),
    "scene": ("scene", "sc", "s", "场景", "changjing"),
}


class _PopupRow(QFrame):
    """Selectable row item inside a floating mention/command popup."""

    clicked = Signal(int)
    hovered = Signal(int)

    def __init__(self, index: int, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.index = index
        self.setObjectName("PopupItem")
        self.setProperty("selected", "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    def set_selected(self, selected: bool) -> None:
        val = "true" if selected else "false"
        if self.property("selected") == val:
            return
        self.setProperty("selected", val)
        self.style().unpolish(self)
        self.style().polish(self)

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self.hovered.emit(self.index)
        super().enterEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.index)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class _BaseFloatingPopup(QFrame):
    """Tool popup that never steals focus so IME and typing continue seamlessly."""

    MIN_WIDTH = 240
    MAX_WIDTH = 320
    MAX_HEIGHT = 280

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setObjectName("FloatingPopup")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMinimumWidth(self.MIN_WIDTH)
        self.setMaximumWidth(self.MAX_WIDTH)

        self._rows: List[_PopupRow] = []
        self._selected_index = -1
        self._payloads: List[str] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(4, 2, 4, 4)
        root.setSpacing(2)

        self._header = QLabel(self)
        self._header.setObjectName("PopupHeader")
        root.addWidget(self._header)

        self._scroll = QScrollArea(self)
        self._scroll.setObjectName("TransparentScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._list_host = QWidget(self._scroll)
        self._list_host.setObjectName("TransparentHost")
        self._list_layout = QVBoxLayout(self._list_host)
        self._list_layout.setContentsMargins(2, 2, 2, 2)
        self._list_layout.setSpacing(2)
        self._scroll.setWidget(self._list_host)
        root.addWidget(self._scroll, 1)

        self._empty_label = QLabel(self)
        self._empty_label.setObjectName("PopupEmptyLabel")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.hide()
        root.addWidget(self._empty_label)

    @property
    def selected_index(self) -> int:
        return self._selected_index

    @property
    def item_count(self) -> int:
        return len(self._payloads)

    def _clear_rows(self) -> None:
        for row in self._rows:
            row.hide()
            self._list_layout.removeWidget(row)
            row.setParent(None)
            row.deleteLater()
        self._rows.clear()
        self._payloads.clear()
        self._selected_index = -1

    def _add_row(self, row: _PopupRow, payload: str) -> None:
        row.hovered.connect(self.set_selected_index)
        row.clicked.connect(self._on_row_clicked)
        self._list_layout.addWidget(row)
        self._rows.append(row)
        self._payloads.append(payload)

    def _finalize_rows(self, empty_text: str) -> None:
        has_items = bool(self._rows)
        self._scroll.setVisible(has_items)
        self._empty_label.setVisible(not has_items)
        self._empty_label.setText(empty_text)
        if has_items:
            self.set_selected_index(0)
        self._fit_size()

    def _fit_size(self) -> None:
        header_h = self._header.sizeHint().height()
        if self._rows:
            rows_h = sum(r.sizeHint().height() for r in self._rows) + max(0, len(self._rows) - 1) * 2 + 8
        else:
            rows_h = self._empty_label.sizeHint().height() + 4
        target_h = min(self.MAX_HEIGHT, header_h + rows_h + 10)
        target_w = self.MIN_WIDTH
        self.setFixedSize(target_w, max(64, target_h))

    def set_selected_index(self, index: int) -> None:
        if not self._rows:
            self._selected_index = -1
            return
        index = max(0, min(index, len(self._rows) - 1))
        if self._selected_index == index:
            return
        if 0 <= self._selected_index < len(self._rows):
            self._rows[self._selected_index].set_selected(False)
        self._selected_index = index
        self._rows[index].set_selected(True)
        self._scroll.ensureWidgetVisible(self._rows[index], 0, 8)

    def move_selection(self, delta: int) -> None:
        if not self._rows:
            return
        next_idx = (self._selected_index + delta) % len(self._rows)
        self.set_selected_index(next_idx)

    def confirm_selection(self) -> bool:
        if 0 <= self._selected_index < len(self._payloads):
            self._emit_payload(self._payloads[self._selected_index])
            return True
        return False

    def _on_row_clicked(self, index: int) -> None:
        if 0 <= index < len(self._payloads):
            self._emit_payload(self._payloads[index])

    def _emit_payload(self, payload: str) -> None:
        raise NotImplementedError

    def show_at_rect(self, anchor_global_rect: QRect) -> None:
        self._fit_size()
        w, h = self.width(), self.height()

        center = anchor_global_rect.center()
        screen = QGuiApplication.screenAt(center) or QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
        else:
            avail = QRect(0, 0, 1920, 1080)

        x = anchor_global_rect.left()
        y = anchor_global_rect.bottom() + 4

        # Flip above cursor if overflowing bottom edge
        if y + h > avail.bottom() - 4:
            above_y = anchor_global_rect.top() - h - 4
            if above_y >= avail.top() + 4:
                y = above_y
            else:
                y = max(avail.top() + 4, avail.bottom() - h - 4)

        # Clamp horizontally inside screen bounds
        if x + w > avail.right() - 4:
            x = avail.right() - w - 4
        if x < avail.left() + 4:
            x = avail.left() + 4

        self.move(QPoint(x, y))
        if not self.isVisible():
            self.show()
        self.raise_()


class CharacterMentionPopup(_BaseFloatingPopup):
    """Floating @ / ＠ character picker filtered by name and alias."""

    character_selected = Signal(str)  # character_id

    def update_items(
        self,
        characters: List[CharacterAsset],
        query: str,
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    ) -> None:
        self._header.setText(tr("popup.mention_title"))
        self._clear_rows()
        q = query.strip().lower()
        p = theme_manager.palette

        matched = [
            c
            for c in characters
            if not q or q in c.name.lower() or (c.alias and q in c.alias.lower())
        ]

        for idx, char in enumerate(matched):
            row = _PopupRow(idx, self._list_host)
            lay = QHBoxLayout(row)
            lay.setContentsMargins(8, 5, 8, 5)
            lay.setSpacing(8)

            hex_color = get_character_color(char.color_key)
            avatar = AvatarLabel(size=24, radius=6, parent=row)
            avatar.set_avatar(
                image_path=resolve_image_path(char),
                fallback_color=hex_color,
                fallback_char=char.name or char.alias or "?",
            )
            lay.addWidget(avatar, 0, Qt.AlignmentFlag.AlignVCenter)

            dot = QFrame(row)
            dot.setFixedSize(8, 8)
            dot.setStyleSheet(f"background-color: {hex_color}; border-radius: 4px; border: none;")
            lay.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)

            name_lbl = QLabel(char.name, row)
            name_lbl.setStyleSheet(f"font-size: 13px; font-weight: 600; color: {p.text_primary};")
            name_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            lay.addWidget(name_lbl, 1)

            if char.alias:
                alias_lbl = QLabel(char.alias, row)
                alias_lbl.setObjectName("CharAliasBadge")
                lay.addWidget(alias_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

            self._add_row(row, char.id)

        self._finalize_rows(tr("popup.mention_empty"))

    def _emit_payload(self, payload: str) -> None:
        self.hide()
        self.character_selected.emit(payload)


class BlockTypePopup(_BaseFloatingPopup):
    """Floating / or 、 block-type switcher menu."""

    type_selected = Signal(str)  # block_type

    def update_items(self, query: str) -> None:
        self._header.setText(tr("popup.command_title"))
        self._clear_rows()
        q = query.strip().lower()
        p = theme_manager.palette

        matched = []
        for btype in VALID_BLOCK_TYPES:
            label = tr(f"block.{btype}")
            keywords = _CMD_KEYWORDS.get(btype, ())
            if not q or q in label.lower() or any(q in kw for kw in keywords):
                matched.append(btype)

        for idx, btype in enumerate(matched):
            row = _PopupRow(idx, self._list_host)
            lay = QHBoxLayout(row)
            lay.setContentsMargins(8, 6, 8, 6)
            lay.setSpacing(8)

            icon_lbl = QLabel(row)
            icon_lbl.setPixmap(get_icon(_CMD_ICON_MAP[btype], p.accent, 16, row).pixmap(QSize(16, 16)))
            lay.addWidget(icon_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

            text_col = QVBoxLayout()
            text_col.setContentsMargins(0, 0, 0, 0)
            text_col.setSpacing(1)
            title = QLabel(tr(f"block.{btype}"), row)
            title.setStyleSheet(f"font-size: 13px; font-weight: 600; color: {p.text_primary};")
            hint = QLabel(tr(f"popup.cmd_hint.{btype}"), row)
            hint.setStyleSheet(f"font-size: 11px; color: {p.text_secondary};")
            text_col.addWidget(title)
            text_col.addWidget(hint)
            lay.addLayout(text_col, 1)

            self._add_row(row, btype)

        self._finalize_rows(tr("popup.command_empty"))

    def _emit_payload(self, payload: str) -> None:
        self.hide()
        self.type_selected.emit(payload)
