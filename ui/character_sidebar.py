"""Left character library sidebar with hover-reactive buttons, drag-and-drop, and styled dialogs."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, List, Optional

from PySide6.QtCore import QMimeData, QPoint, QSize, Qt, Signal
from PySide6.QtGui import QDrag, QDragEnterEvent, QDragLeaveEvent, QDragMoveEvent, QDropEvent, QMouseEvent, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.i18n import i18n, tr
from core.models import SUPPORTED_IMAGE_EXTS, CharacterAsset
from ui.icons import get_icon
from ui.theme import CHARACTER_COLORS, get_character_color, theme_manager
from ui.widgets.avatar_crop_dialog import AvatarCropDialog
from ui.widgets.avatar_label import AvatarLabel
from ui.widgets.custom_dialogs import (
    BaseStyledDialog,
    StyledInputDialog,
    StyledMessageDialog,
)
from ui.widgets.hover_button import HoverIconButton
from ui.widgets.persistent_popup import PersistentMenu

CHAR_DRAG_MIME = "application/x-xiyun-char-id"


class ColorPickerDialog(BaseStyledDialog):
    """Unified frameless 12-swatch Morandi color picker dialog."""

    def __init__(self, current_color_key: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(tr("sidebar.dialog_color_title"), parent)
        self.selected_key = current_color_key
        self.setMinimumWidth(360)

        grid = QGridLayout()
        grid.setSpacing(8)
        for idx, (key, hex_color) in enumerate(CHARACTER_COLORS):
            btn = QPushButton(tr(f"color.{key}"), self._body_widget)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            border = theme_manager.palette.text_primary if key == current_color_key else "transparent"
            btn.setStyleSheet(
                f"QPushButton {{ background-color: {hex_color}; color: #FFFFFF; "
                f"font-weight: 600; border: 2px solid {border}; border-radius: 7px; "
                f"padding: 7px 10px; }}"
                f"QPushButton:hover {{ border-color: #FFFFFF; }}"
            )
            btn.clicked.connect(lambda _checked=False, k=key: self._choose(k))
            grid.addWidget(btn, idx // 3, idx % 3)

        self.content_layout.addLayout(grid)

        cancel_row = QHBoxLayout()
        cancel_row.addStretch(1)
        cancel_btn = QPushButton(tr("common.cancel"), self._body_widget)
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        cancel_row.addWidget(cancel_btn)
        self.content_layout.addLayout(cancel_row)

    def _choose(self, key: str) -> None:
        self.selected_key = key
        self.accept()


class CharacterItemWidget(QFrame):
    """Compact character row card with unmistakable hover/focus feedback on + and eye buttons."""

    insert_ref_requested = Signal(str)
    insert_requested = Signal(str)
    focus_toggled = Signal(str)
    rename_requested = Signal(str)
    alias_requested = Signal(str)
    color_requested = Signal(str)
    replace_image_requested = Signal(str)
    delete_requested = Signal(str)

    def __init__(
        self,
        character: CharacterAsset,
        image_path: Optional[Path],
        is_focused: bool,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.character = character
        self._is_focused = is_focused
        self._drag_start_pos: Optional[QPoint] = None
        self.setObjectName("CharacterCard")
        self.setProperty("focused", "true" if is_focused else "false")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 6, 0)
        outer.setSpacing(6)

        self.color_bar = QFrame(self)
        self.color_bar.setFixedWidth(4)
        self.color_bar.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        outer.addWidget(self.color_bar)

        content_row = QHBoxLayout()
        content_row.setContentsMargins(2, 5, 0, 5)
        content_row.setSpacing(7)

        self.avatar = AvatarLabel(size=32, radius=7, parent=self)
        self.avatar.set_avatar(
            image_path=image_path,
            fallback_color=get_character_color(character.color_key),
            fallback_char=character.name or character.alias or "?",
        )
        content_row.addWidget(self.avatar, 0, Qt.AlignmentFlag.AlignVCenter)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(1)

        self.name_label = QLabel(character.name, self)
        self.name_label.setStyleSheet("font-size: 12.5px; font-weight: 600;")
        self.name_label.setWordWrap(False)
        self.name_label.setToolTip(character.name)
        self.name_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        text_col.addWidget(self.name_label)

        self.alias_label = QLabel(self)
        self.alias_label.setObjectName("CharAliasBadge")
        if character.alias:
            self.alias_label.setText(character.alias)
            self.alias_label.setVisible(True)
        else:
            self.alias_label.setVisible(False)
        alias_row = QHBoxLayout()
        alias_row.setContentsMargins(0, 0, 0, 0)
        alias_row.addWidget(self.alias_label)
        alias_row.addStretch(1)
        text_col.addLayout(alias_row)

        content_row.addLayout(text_col, 1)

        self.focus_btn = HoverIconButton(
            "eye",
            size=14,
            normal_color_attr="text_secondary",
            hover_color_attr="accent",
            active_color_attr="accent",
            parent=self,
            object_name="CharActionBtn",
        )
        self.focus_btn.set_active_state(is_focused)
        self.focus_btn.clicked.connect(lambda: self.focus_toggled.emit(self.character.id))
        content_row.addWidget(self.focus_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self.add_btn = HoverIconButton(
            "plus",
            size=14,
            normal_color_attr="text_secondary",
            hover_color_attr="accent",
            parent=self,
            object_name="CharActionBtn",
        )
        self.add_btn.clicked.connect(lambda: self.insert_ref_requested.emit(self.character.id))
        content_row.addWidget(self.add_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        outer.addLayout(content_row, 1)
        self.apply_theme()
        self.retranslate_ui()

    def set_focused(self, focused: bool) -> None:
        focused = bool(focused)
        if self._is_focused == focused:
            return
        self._is_focused = focused
        self.focus_btn.set_active_state(focused)
        self.focus_btn.setToolTip(
            tr("sidebar.unfocus_tip" if focused else "sidebar.focus_tip")
        )

    def apply_theme(self) -> None:
        s = theme_manager.scaled
        scale = theme_manager.scale
        font_px = max(9.5, round(12.5 * scale, 1))
        hex_color = get_character_color(self.character.color_key)
        self.color_bar.setStyleSheet(
            f"background-color: {hex_color}; border-top-left-radius: {s(8, 5)}px; "
            f"border-bottom-left-radius: {s(8, 5)}px; border: none;"
        )
        self.avatar.set_avatar_size(s(32, 24), s(7, 5))
        self.name_label.setStyleSheet(f"font-size: {font_px:g}px; font-weight: 600;")
        self.focus_btn.refresh_icon()
        self.add_btn.refresh_icon()

    def retranslate_ui(self) -> None:
        self.add_btn.setToolTip(tr("sidebar.quick_add_tip"))
        self.focus_btn.setToolTip(
            tr("sidebar.unfocus_tip" if self._is_focused else "sidebar.focus_tip")
        )

    def _show_context_menu(self, pos) -> None:
        p = theme_manager.palette

        def _populate(menu: PersistentMenu) -> None:
            menu.add_item(
                tr("sidebar.menu_insert_ref"),
                callback=lambda: self.insert_ref_requested.emit(self.character.id),
                icon=get_icon("link", p.accent, 14, self),
            )
            menu.add_item(
                tr("sidebar.menu_insert"),
                callback=lambda: self.insert_requested.emit(self.character.id),
                icon=get_icon("message", p.text_primary, 14, self),
            )
            menu.add_item(
                tr("sidebar.menu_unfocus" if self._is_focused else "sidebar.menu_focus"),
                callback=lambda: self.focus_toggled.emit(self.character.id),
                icon=get_icon("eye_off" if self._is_focused else "eye", p.text_primary, 14, self),
            )
            menu.add_separator()
            menu.add_item(
                tr("sidebar.menu_rename"),
                callback=lambda: self.rename_requested.emit(self.character.id),
                icon=get_icon("edit", p.text_primary, 14, self),
            )
            menu.add_item(
                tr("sidebar.menu_alias"),
                callback=lambda: self.alias_requested.emit(self.character.id),
                icon=get_icon("user", p.text_primary, 14, self),
            )
            menu.add_item(
                tr("sidebar.menu_color"),
                callback=lambda: self.color_requested.emit(self.character.id),
                icon=get_icon("palette", p.text_primary, 14, self),
            )
            menu.add_item(
                tr("sidebar.menu_replace_image"),
                callback=lambda: self.replace_image_requested.emit(self.character.id),
                icon=get_icon("image", p.text_primary, 14, self),
            )
            menu.add_separator()
            menu.add_item(
                tr("sidebar.menu_delete"),
                callback=lambda: self.delete_requested.emit(self.character.id),
                icon=get_icon("trash", p.danger, 14, self),
                danger=True,
            )

        PersistentMenu.show_at(self, self.mapToGlobal(pos), _populate, min_width=190)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            hit = self.childAt(pos)
            if hit is not self.focus_btn and hit is not self.add_btn:
                self._drag_start_pos = pos
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if self._drag_start_pos is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        if (event.position().toPoint() - self._drag_start_pos).manhattanLength() < QApplication.startDragDistance():
            return
        self._drag_start_pos = None
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(CHAR_DRAG_MIME, self.character.id.encode("utf-8"))
        drag.setMimeData(mime)
        ghost = self.grab()
        if not ghost.isNull():
            pm = QPixmap(ghost.size())
            pm.setDevicePixelRatio(ghost.devicePixelRatio())
            pm.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pm)
            painter.setOpacity(0.84)
            painter.drawPixmap(0, 0, ghost)
            painter.end()
            drag.setPixmap(pm)
            drag.setHotSpot(QPoint(20, max(10, self.height() // 2)))
        drag.exec(Qt.DropAction.MoveAction)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        self._drag_start_pos = None
        super().mouseReleaseEvent(event)

    def dispose(self) -> None:
        self.focus_btn.dispose()
        self.add_btn.dispose()


class CharacterSidebar(QFrame):
    """Left character library accepting Explorer drag-and-drop image files."""

    images_imported = Signal(list)
    character_ref_insert_requested = Signal(str)   # inline pill @ cursor
    character_insert_requested = Signal(str)       # new dialogue block
    character_focus_toggled = Signal(str)
    character_renamed = Signal(str, str)
    character_alias_changed = Signal(str, str)
    character_color_changed = Signal(str, str)
    character_avatar_cropped = Signal(str, object, object)  # (char_id, QImage, Optional[Path])
    character_deleted = Signal(str)
    characters_reordered = Signal(list)  # List[str] new char_id order

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        resolve_image_path: Optional[Callable[[CharacterAsset], Optional[Path]]] = None,
        resolve_source_image_path: Optional[Callable[[CharacterAsset], Optional[Path]]] = None,
        count_dialogue_refs: Optional[Callable[[str], int]] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("CharacterSidebar")
        self.setMinimumWidth(210)
        self.setMaximumWidth(340)
        self.setAcceptDrops(True)

        self._characters: List[CharacterAsset] = []
        self._focused_id: Optional[str] = None
        self._drop_active = False
        self._resolve_image_path = resolve_image_path
        self._resolve_source_image_path = resolve_source_image_path
        self._count_dialogue_refs = count_dialogue_refs
        self._cards: List[CharacterItemWidget] = []

        self._build_ui()
        self.retranslate_ui()
        self.apply_theme()

        i18n.language_changed.connect(self.retranslate_ui)
        theme_manager.theme_changed.connect(self.apply_theme)
        theme_manager.scale_changed.connect(self.apply_theme)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QFrame(self)
        header.setObjectName("SidebarHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(12, 8, 8, 8)
        header_layout.setSpacing(6)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(0)
        self.title_label = QLabel(header)
        self.title_label.setObjectName("SidebarTitle")
        self.count_label = QLabel(header)
        self.count_label.setObjectName("SidebarCount")
        title_col.addWidget(self.title_label)
        title_col.addWidget(self.count_label)
        header_layout.addLayout(title_col, 1)

        self.import_btn = QToolButton(header)
        self.import_btn.setObjectName("SidebarImportBtn")
        self.import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.import_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.import_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.import_btn.setIconSize(QSize(14, 14))
        self.import_btn.clicked.connect(self._on_pick_images)
        header_layout.addWidget(self.import_btn)

        root.addWidget(header)

        body = QVBoxLayout()
        body.setContentsMargins(8, 8, 8, 8)
        body.setSpacing(6)

        self.drop_box = QFrame(self)
        self.drop_box.setObjectName("DropHintBox")
        self.drop_box.setProperty("dropActive", "false")
        drop_layout = QVBoxLayout(self.drop_box)
        drop_layout.setContentsMargins(12, 20, 12, 20)
        drop_layout.setSpacing(6)
        drop_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.drop_icon_label = QLabel(self.drop_box)
        self.drop_icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.drop_title_label = QLabel(self.drop_box)
        self.drop_title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.drop_title_label.setWordWrap(True)
        self.drop_title_label.setStyleSheet("font-size: 12.5px; font-weight: 600;")

        self.drop_hint_label = QLabel(self.drop_box)
        self.drop_hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.drop_hint_label.setWordWrap(True)
        self.drop_hint_label.setStyleSheet("font-size: 11px;")

        drop_layout.addWidget(self.drop_icon_label)
        drop_layout.addWidget(self.drop_title_label)
        drop_layout.addWidget(self.drop_hint_label)
        body.addWidget(self.drop_box)

        self.scroll_area = QScrollArea(self)
        self.scroll_area.setObjectName("CharacterScroll")
        self.scroll_area.setProperty("dropActive", "false")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.list_container = QWidget(self.scroll_area)
        self.list_container.setObjectName("TransparentHost")
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 0, 2, 0)
        self.list_layout.setSpacing(5)
        self.list_layout.addStretch(1)

        self._drop_indicator = QFrame(self.list_container)
        self._drop_indicator.setObjectName("CharDropIndicator")
        self._drop_indicator.setFixedHeight(2)
        self._drop_indicator.hide()

        self.scroll_area.setWidget(self.list_container)
        body.addWidget(self.scroll_area, 1)

        self.footer_drop_label = QLabel(self)
        self.footer_drop_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.footer_drop_label.setWordWrap(True)
        self.footer_drop_label.setStyleSheet("font-size: 11px; padding: 2px;")
        body.addWidget(self.footer_drop_label)

        root.addLayout(body, 1)

    def set_characters(
        self,
        characters: List[CharacterAsset],
        focused_id: Optional[str] = None,
    ) -> None:
        self._characters = list(characters)
        self._focused_id = focused_id
        self._rebuild_list()

    def set_focused_character(self, focused_id: Optional[str]) -> None:
        """Update focus highlight state in place without destroying sidebar widgets."""
        self._focused_id = focused_id
        for card in self._cards:
            card.set_focused(card.character.id == focused_id)

    def _rebuild_list(self) -> None:
        self.setUpdatesEnabled(False)
        try:
            for card in self._cards:
                card.dispose()
                card.hide()
                self.list_layout.removeWidget(card)
                card.setParent(None)
                card.deleteLater()
            self._cards.clear()

            has_chars = len(self._characters) > 0
            self.drop_box.setVisible(not has_chars)
            self.scroll_area.setVisible(has_chars)
            self.footer_drop_label.setVisible(has_chars)

            for idx, char in enumerate(self._characters):
                img_path = self._resolve_image_path(char) if self._resolve_image_path else None
                card = CharacterItemWidget(
                    character=char,
                    image_path=img_path,
                    is_focused=(self._focused_id == char.id),
                    parent=self.list_container,
                )
                card.insert_ref_requested.connect(self.character_ref_insert_requested.emit)
                card.insert_requested.connect(self.character_insert_requested.emit)
                card.focus_toggled.connect(self.character_focus_toggled.emit)
                card.rename_requested.connect(self._on_rename)
                card.alias_requested.connect(self._on_alias)
                card.color_requested.connect(self._on_color)
                card.replace_image_requested.connect(self._on_replace_image)
                card.delete_requested.connect(self._on_delete)
                self.list_layout.insertWidget(idx, card)
                self._cards.append(card)

            self.count_label.setText(tr("sidebar.count", count=len(self._characters)))
        finally:
            self.setUpdatesEnabled(True)

    def _find_char(self, char_id: str) -> Optional[CharacterAsset]:
        for c in self._characters:
            if c.id == char_id:
                return c
        return None

    def _on_pick_images(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            tr("sidebar.dialog_pick_images"),
            "",
            tr("sidebar.image_filter"),
        )
        if files:
            self.images_imported.emit(files)

    def _on_rename(self, char_id: str) -> None:
        char = self._find_char(char_id)
        if char is None:
            return
        name, ok = StyledInputDialog.get_text(
            self,
            tr("sidebar.dialog_rename_title"),
            tr("sidebar.dialog_rename_label"),
            text=char.name,
        )
        if ok and name.strip():
            self.character_renamed.emit(char_id, name.strip())

    def _on_alias(self, char_id: str) -> None:
        char = self._find_char(char_id)
        if char is None:
            return
        alias, ok = StyledInputDialog.get_text(
            self,
            tr("sidebar.dialog_alias_title"),
            tr("sidebar.dialog_alias_label"),
            text=char.alias,
        )
        if ok:
            self.character_alias_changed.emit(char_id, alias.strip())

    def _on_color(self, char_id: str) -> None:
        char = self._find_char(char_id)
        if char is None:
            return
        dialog = ColorPickerDialog(char.color_key, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.character_color_changed.emit(char_id, dialog.selected_key)

    def _on_replace_image(self, char_id: str) -> None:
        char = self._find_char(char_id)
        if char is None:
            return
        src_path: Optional[Path] = None
        if self._resolve_source_image_path is not None:
            src_path = self._resolve_source_image_path(char)
        if (src_path is None or not src_path.is_file()) and self._resolve_image_path is not None:
            src_path = self._resolve_image_path(char)
        dialog = AvatarCropDialog(char, initial_source_path=src_path, parent=self)
        if dialog.exec_crop() and dialog.cropped_image is not None:
            self.character_avatar_cropped.emit(
                char_id, dialog.cropped_image, dialog.new_source_path
            )

    def _on_delete(self, char_id: str) -> None:
        char = self._find_char(char_id)
        if char is None:
            return
        ref_count = self._count_dialogue_refs(char_id) if self._count_dialogue_refs else 0
        if ref_count > 0:
            body = tr("sidebar.delete_confirm_with_refs", name=char.name, count=ref_count)
        else:
            body = tr("sidebar.delete_confirm_body", name=char.name)
        if StyledMessageDialog.confirm(
            self,
            tr("sidebar.delete_confirm_title"),
            body,
            confirm_text=tr("sidebar.menu_delete"),
            danger=True,
        ):
            self.character_deleted.emit(char_id)

    def _extract_image_paths(self, event) -> List[str]:
        mime = event.mimeData()
        if not mime or not mime.hasUrls():
            return []
        result: List[str] = []
        for url in mime.urls():
            if url.isLocalFile():
                local = Path(url.toLocalFile())
                if local.is_file() and local.suffix.lower() in SUPPORTED_IMAGE_EXTS:
                    result.append(str(local))
        return result

    def _set_drop_active(self, active: bool) -> None:
        if self._drop_active == active:
            return
        self._drop_active = active
        val = "true" if active else "false"
        self.drop_box.setProperty("dropActive", val)
        self.scroll_area.setProperty("dropActive", val)
        self.drop_box.style().unpolish(self.drop_box)
        self.drop_box.style().polish(self.drop_box)
        self.scroll_area.style().unpolish(self.scroll_area)
        self.scroll_area.style().polish(self.scroll_area)
        self.drop_title_label.setText(
            tr("sidebar.drop_active" if active else "sidebar.drop_title")
        )

    def _extract_dragged_char_id(self, event) -> Optional[str]:
        mime = event.mimeData()
        if mime and mime.hasFormat(CHAR_DRAG_MIME):
            raw = bytes(mime.data(CHAR_DRAG_MIME)).decode("utf-8", errors="ignore").strip()
            return raw or None
        return None

    def _compute_char_drop_index(self, sidebar_pos: QPoint) -> int:
        if not self._cards:
            return 0
        pt_in_list = self.list_container.mapFrom(self, sidebar_pos)
        for idx, card in enumerate(self._cards):
            mid_y = card.y() + card.height() * 0.5
            if pt_in_list.y() < mid_y:
                return idx
        return len(self._cards)

    def _show_char_drop_indicator(self, drop_idx: int) -> None:
        if not self._cards:
            self._drop_indicator.hide()
            return
        if drop_idx <= 0:
            iy = max(0, self._cards[0].y() - 3)
        elif drop_idx >= len(self._cards):
            last = self._cards[-1]
            iy = last.y() + last.height() + 1
        else:
            prev_c = self._cards[drop_idx - 1]
            cur_c = self._cards[drop_idx]
            iy = int((prev_c.y() + prev_c.height() + cur_c.y()) * 0.5) - 1
        self._drop_indicator.setGeometry(4, max(0, iy), max(12, self.list_container.width() - 8), 2)
        self._drop_indicator.raise_()
        self._drop_indicator.show()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # type: ignore[override]
        if self._extract_dragged_char_id(event):
            event.acceptProposedAction()
            self._show_char_drop_indicator(self._compute_char_drop_index(event.position().toPoint()))
        elif self._extract_image_paths(event):
            event.acceptProposedAction()
            self._set_drop_active(True)
        else:
            event.ignore()

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:  # type: ignore[override]
        if self._extract_dragged_char_id(event):
            event.acceptProposedAction()
            self._show_char_drop_indicator(self._compute_char_drop_index(event.position().toPoint()))
        elif self._extract_image_paths(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:  # type: ignore[override]
        self._drop_indicator.hide()
        self._set_drop_active(False)
        event.accept()

    def dropEvent(self, event: QDropEvent) -> None:  # type: ignore[override]
        drag_cid = self._extract_dragged_char_id(event)
        self._drop_indicator.hide()
        if drag_cid:
            cur_ids = [c.id for c in self._characters]
            if drag_cid in cur_ids:
                old_idx = cur_ids.index(drag_cid)
                drop_idx = self._compute_char_drop_index(event.position().toPoint())
                new_ids = list(cur_ids)
                new_ids.pop(old_idx)
                insert_idx = drop_idx - 1 if drop_idx > old_idx else drop_idx
                insert_idx = max(0, min(len(new_ids), insert_idx))
                new_ids.insert(insert_idx, drag_cid)
                if new_ids != cur_ids:
                    self.characters_reordered.emit(new_ids)
            event.acceptProposedAction()
            return
        paths = self._extract_image_paths(event)
        self._set_drop_active(False)
        if paths:
            event.acceptProposedAction()
            self.images_imported.emit(paths)
        else:
            event.ignore()

    def retranslate_ui(self, *_: object) -> None:
        self.title_label.setText(tr("sidebar.title"))
        self.count_label.setText(tr("sidebar.count", count=len(self._characters)))
        self.import_btn.setText(tr("sidebar.add_btn"))
        self.import_btn.setToolTip(tr("sidebar.add_btn_tip"))
        self.drop_title_label.setText(
            tr("sidebar.drop_active" if self._drop_active else "sidebar.drop_title")
        )
        self.drop_hint_label.setText(tr("sidebar.drop_hint"))
        self.footer_drop_label.setText(tr("sidebar.drop_title"))
        self.scroll_area.setToolTip(tr("sidebar.drag_reorder_tip"))
        for card in self._cards:
            card.retranslate_ui()

    def apply_theme(self, *_: object) -> None:
        p = theme_manager.palette
        s = theme_manager.scaled
        scale = theme_manager.scale

        def sf(px: float, minimum: float = 9.0) -> str:
            return f"{max(minimum, round(px * scale, 1)):g}px"

        self.setMinimumWidth(s(210, 180))
        self.setMaximumWidth(s(360, 280))
        plus_sz = s(14, 11)
        self.import_btn.setIconSize(QSize(plus_sz, plus_sz))
        self.import_btn.setIcon(get_icon("plus", p.text_primary, plus_sz, self))
        img_sz = s(30, 22)
        self.drop_icon_label.setPixmap(
            get_icon("image", p.text_muted, img_sz, self).pixmap(QSize(img_sz, img_sz))
        )
        self.drop_title_label.setStyleSheet(f"font-size: {sf(12.5)}; font-weight: 600;")
        self.drop_hint_label.setStyleSheet(f"font-size: {sf(11)}; color: {p.text_secondary};")
        self.footer_drop_label.setStyleSheet(
            f"font-size: {sf(11)}; color: {p.text_muted}; padding: 2px;"
        )
        for card in self._cards:
            card.apply_theme()
