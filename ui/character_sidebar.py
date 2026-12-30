"""Left character library sidebar with hover-reactive buttons, drag-and-drop, and styled dialogs."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import tempfile
from typing import Callable, List, Optional

from PySide6.QtCore import QEvent, QMimeData, QPoint, QSize, Qt, Signal
from PySide6.QtGui import QDrag, QDragEnterEvent, QDragLeaveEvent, QDragMoveEvent, QDropEvent, QKeyEvent, QKeySequence, QMouseEvent, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.i18n import asset_category_label, i18n, reserved_asset_category_labels, tr
from core.models import (
    ASSET_CATEGORY_ALL,
    ASSET_CATEGORY_CHARACTER,
    ASSET_CATEGORY_SCENE,
    BUILTIN_ASSET_CATEGORIES,
    SUPPORTED_IMAGE_EXTS,
    CharacterAsset,
)
from core.storage import sanitize_filename_stem
from ui.icons import get_icon
from ui.theme import CHARACTER_COLORS, get_character_color, theme_manager
from ui.widgets.ai_pickers import _FlowLayout
from ui.widgets.asset_image_preview_dialog import AssetImagePreviewDialog, copy_image_to_clipboard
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


class _CategoryChipButton(QToolButton):
    """Checkable category filter chip that also accepts asset card drops & custom tag context menu."""

    category_selected = Signal(str)
    character_dropped = Signal(str, str)  # (char_id, target_category)
    rename_requested = Signal(str)
    delete_requested = Signal(str)

    def __init__(
        self,
        category_key: str,
        label: str,
        is_custom: bool = False,
        checked: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.category_key = category_key
        self._is_custom = bool(is_custom)
        self.setObjectName("SidebarCatChip")
        self.setProperty("dropTarget", "false")
        self.setText(label)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAcceptDrops(category_key != ASSET_CATEGORY_ALL)
        self.clicked.connect(lambda _c=False: self.category_selected.emit(self.category_key))
        if self._is_custom:
            self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            self.customContextMenuRequested.connect(self._show_menu)

    def _set_drop_target(self, active: bool) -> None:
        val = "true" if active else "false"
        if self.property("dropTarget") == val:
            return
        self.setProperty("dropTarget", val)
        st = self.style()
        if st is not None:
            st.unpolish(self)
            st.polish(self)

    def _show_menu(self, pos: QPoint) -> None:
        p = theme_manager.palette

        def _populate(menu: PersistentMenu) -> None:
            menu.add_item(
                tr("sidebar.cat_rename"),
                callback=lambda: self.rename_requested.emit(self.category_key),
                icon=get_icon("edit", p.text_primary, 13, self),
            )
            menu.add_separator()
            menu.add_item(
                tr("sidebar.cat_delete"),
                callback=lambda: self.delete_requested.emit(self.category_key),
                icon=get_icon("trash", p.danger, 13, self),
                danger=True,
            )

        PersistentMenu.show_at(self, self.mapToGlobal(pos), _populate, min_width=150)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # type: ignore[override]
        mime = event.mimeData()
        if self.category_key != ASSET_CATEGORY_ALL and mime and mime.hasFormat(CHAR_DRAG_MIME):
            self._set_drop_target(True)
            event.acceptProposedAction()
            return
        event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:  # type: ignore[override]
        self._set_drop_target(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:  # type: ignore[override]
        self._set_drop_target(False)
        mime = event.mimeData()
        if self.category_key != ASSET_CATEGORY_ALL and mime and mime.hasFormat(CHAR_DRAG_MIME):
            cid = bytes(mime.data(CHAR_DRAG_MIME)).decode("utf-8", errors="ignore").strip()
            if cid:
                self.character_dropped.emit(cid, self.category_key)
                event.acceptProposedAction()
                return
        event.ignore()


class CharacterItemWidget(QFrame):
    """Compact character/asset row card with category badge, drag-to-categorize, and quick actions."""

    insert_ref_requested = Signal(str)
    insert_requested = Signal(str)
    focus_toggled = Signal(str)
    preview_image_requested = Signal(str)
    copy_image_requested = Signal(str)
    find_refs_requested = Signal(str)
    category_change_requested = Signal(str, str)  # (char_id, new_category)
    new_category_and_move_requested = Signal(str)  # (char_id)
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
        categories_provider: Optional[Callable[[], List[str]]] = None,
        show_category_badge: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.character = character
        self._is_focused = is_focused
        self._categories_provider = categories_provider
        self._show_category_badge = bool(show_category_badge)
        self._drag_enabled = True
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
        self.name_label.setToolTip(f"{character.name} · {asset_category_label(character.category)}")
        self.name_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        text_col.addWidget(self.name_label)

        self.alias_label = QLabel(self)
        self.alias_label.setObjectName("CharAliasBadge")
        if character.alias:
            self.alias_label.setText(character.alias)
            self.alias_label.setVisible(True)
        else:
            self.alias_label.setVisible(False)

        self.cat_badge = QLabel(self)
        self.cat_badge.setObjectName("CharCatBadge")
        self.cat_badge.setProperty(
            "kind",
            character.category if character.category in BUILTIN_ASSET_CATEGORIES else "custom",
        )
        self.cat_badge.setText(asset_category_label(character.category))
        self.cat_badge.setVisible(self._show_category_badge)

        alias_row = QHBoxLayout()
        alias_row.setContentsMargins(0, 0, 0, 0)
        alias_row.setSpacing(4)
        alias_row.addWidget(self.alias_label)
        alias_row.addWidget(self.cat_badge)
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

    def set_drag_enabled(self, enabled: bool) -> None:
        self._drag_enabled = bool(enabled)
        self.setCursor(Qt.CursorShape.OpenHandCursor if self._drag_enabled else Qt.CursorShape.PointingHandCursor)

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

    def set_category_badge_visible(self, visible: bool) -> None:
        self._show_category_badge = bool(visible)
        self.cat_badge.setText(asset_category_label(self.character.category))
        self.cat_badge.setVisible(self._show_category_badge)

    def retranslate_ui(self) -> None:
        self.add_btn.setToolTip(tr("sidebar.quick_add_tip"))
        self.focus_btn.setToolTip(
            tr("sidebar.unfocus_tip" if self._is_focused else "sidebar.focus_tip")
        )
        self.cat_badge.setText(asset_category_label(self.character.category))
        self.name_label.setToolTip(f"{self.character.name} · {asset_category_label(self.character.category)}")

    def _show_context_menu(self, pos) -> None:
        p = theme_manager.palette

        def _populate(menu: PersistentMenu) -> None:
            menu.add_item(
                tr("sidebar.menu_view_image"),
                callback=lambda: self.preview_image_requested.emit(self.character.id),
                icon=get_icon("image", p.accent, 14, self),
            )
            menu.add_item(
                tr("sidebar.menu_copy_image"),
                callback=lambda: self.copy_image_requested.emit(self.character.id),
                icon=get_icon("copy", p.text_primary, 14, self),
            )
            menu.add_separator()
            menu.add_item(
                tr("sidebar.menu_insert_ref"),
                callback=lambda: self.insert_ref_requested.emit(self.character.id),
                icon=get_icon("link", p.accent, 14, self),
            )
            if self.character.category == ASSET_CATEGORY_CHARACTER:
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
            menu.add_item(
                tr("sidebar.menu_find_refs"),
                callback=lambda: self.find_refs_requested.emit(self.character.id),
                icon=get_icon("search", p.text_primary, 14, self),
            )
            menu.add_separator()
            cat_menu = menu.add_submenu(
                tr("sidebar.menu_move_category"),
                icon=get_icon("folder", p.text_primary, 14, self),
            )
            cats = self._categories_provider() if self._categories_provider else list(BUILTIN_ASSET_CATEGORIES)
            for cat in cats:
                cat_menu.add_item(
                    asset_category_label(cat),
                    callback=lambda target=cat: self.category_change_requested.emit(self.character.id, target),
                    checkable=True,
                    checked=(self.character.category == cat),
                )
            cat_menu.add_separator()
            cat_menu.add_item(
                tr("sidebar.cat_add_and_move"),
                callback=lambda: self.new_category_and_move_requested.emit(self.character.id),
                icon=get_icon("plus", p.accent, 13, self),
            )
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
        if event.button() == Qt.MouseButton.LeftButton and self._drag_enabled:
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

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            hit = self.childAt(pos)
            if hit is not self.focus_btn and hit is not self.add_btn:
                self._drag_start_pos = None
                self.preview_image_requested.emit(self.character.id)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def dispose(self) -> None:
        self.focus_btn.dispose()
        self.add_btn.dispose()


class CharacterSidebar(QFrame):
    """Left character library accepting Explorer drag-and-drop image files."""

    images_imported = Signal(list)
    character_ref_insert_requested = Signal(str)   # inline pill @ cursor
    character_insert_requested = Signal(str)       # new dialogue block
    character_focus_toggled = Signal(str)
    character_find_refs_requested = Signal(str)
    character_category_changed = Signal(str, str)  # (char_id, new_category)
    category_added = Signal(str)                   # (category_name)
    category_renamed = Signal(str, str)            # (old_name, new_name)
    category_deleted = Signal(str)                 # (category_name)
    character_renamed = Signal(str, str)
    character_alias_changed = Signal(str, str)
    character_color_changed = Signal(str, str)
    character_avatar_cropped = Signal(str, object, object)  # (char_id, QImage, Optional[Path])
    character_deleted = Signal(str)
    characters_reordered = Signal(list)  # List[str] new char_id order
    status_notice = Signal(str)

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
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_sidebar_context_menu)

        self._characters: List[CharacterAsset] = []
        self._categories: List[str] = list(BUILTIN_ASSET_CATEGORIES)
        self._active_category: str = ASSET_CATEGORY_ALL
        self._cat_chips: List[_CategoryChipButton] = []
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

        self.paste_btn = QToolButton(header)
        self.paste_btn.setObjectName("SidebarPasteBtn")
        self.paste_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.paste_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.paste_btn.setIconSize(QSize(14, 14))
        self.paste_btn.clicked.connect(self.paste_from_clipboard)
        header_layout.addWidget(self.paste_btn)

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
        body.setContentsMargins(8, 6, 8, 8)
        body.setSpacing(5)

        self.search_box = QFrame(self)
        self.search_box.setObjectName("SidebarSearchBox")
        sb_lay = QHBoxLayout(self.search_box)
        sb_lay.setContentsMargins(7, 2, 4, 2)
        sb_lay.setSpacing(5)
        self.search_icon_label = QLabel(self.search_box)
        self.search_icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sb_lay.addWidget(self.search_icon_label, 0)
        self.search_edit = QLineEdit(self.search_box)
        self.search_edit.setObjectName("SidebarSearchEdit")
        self.search_edit.setFrame(False)
        self.search_edit.textChanged.connect(self._on_filter_text_changed)
        self.search_edit.installEventFilter(self)
        sb_lay.addWidget(self.search_edit, 1)
        self.search_clear_btn = QToolButton(self.search_box)
        self.search_clear_btn.setObjectName("SidebarSearchClearBtn")
        self.search_clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.search_clear_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.search_clear_btn.setIconSize(QSize(11, 11))
        self.search_clear_btn.clicked.connect(self._clear_filter)
        self.search_clear_btn.hide()
        sb_lay.addWidget(self.search_clear_btn, 0)
        self.search_box.hide()
        body.addWidget(self.search_box)

        # Category filter tag bar (All + built-in Character/Scene + user custom tags + '+')
        self.cat_bar_host = QWidget(self)
        self.cat_bar_host.setObjectName("SidebarCatBar")
        self.cat_bar_layout = _FlowLayout(self.cat_bar_host, spacing=4)
        self.cat_bar_layout.setContentsMargins(0, 1, 0, 2)
        body.addWidget(self.cat_bar_host)

        self.usage_hint_label = QLabel(self)
        self.usage_hint_label.setObjectName("SidebarUsageHint")
        self.usage_hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.usage_hint_label.setWordWrap(True)
        self.usage_hint_label.hide()
        body.addWidget(self.usage_hint_label)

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

        self.cat_empty_label = QLabel(self.list_container)
        self.cat_empty_label.setObjectName("SidebarCatEmpty")
        self.cat_empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cat_empty_label.setWordWrap(True)
        self.cat_empty_label.hide()
        self.list_layout.insertWidget(0, self.cat_empty_label)

        self.scroll_area.setWidget(self.list_container)
        body.addWidget(self.scroll_area, 1)

        self.footer_drop_label = QLabel(self)
        self.footer_drop_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.footer_drop_label.setWordWrap(True)
        self.footer_drop_label.setStyleSheet("font-size: 11px; padding: 2px;")
        body.addWidget(self.footer_drop_label)

        root.addLayout(body, 1)
        self._rebuild_category_bar()

    def active_import_category(self) -> str:
        """Return target category for newly imported images based on active filter tab."""
        if self._active_category != ASSET_CATEGORY_ALL and self._active_category in self._categories:
            return self._active_category
        return ASSET_CATEGORY_CHARACTER

    def set_characters(
        self,
        characters: List[CharacterAsset],
        focused_id: Optional[str] = None,
        categories: Optional[List[str]] = None,
    ) -> None:
        self._characters = list(characters)
        self._focused_id = focused_id
        if categories is not None:
            cats = list(BUILTIN_ASSET_CATEGORIES)
            seen = {ASSET_CATEGORY_ALL, *BUILTIN_ASSET_CATEGORIES}
            for c in categories:
                clean = str(c or "").strip()
                if clean and clean.lower() not in seen:
                    seen.add(clean.lower())
                    cats.append(clean)
            self._categories = cats
        if self._active_category != ASSET_CATEGORY_ALL and self._active_category not in self._categories:
            self._active_category = ASSET_CATEGORY_ALL
        self._rebuild_category_bar()
        self._rebuild_list()

    def set_focused_character(self, focused_id: Optional[str]) -> None:
        """Update focus highlight state in place without destroying sidebar widgets."""
        self._focused_id = focused_id
        for card in self._cards:
            card.set_focused(card.character.id == focused_id)

    def _clear_category_bar(self) -> None:
        self._cat_chips.clear()
        while self.cat_bar_layout.count():
            item = self.cat_bar_layout.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _rebuild_category_bar(self) -> None:
        self._clear_category_bar()
        counts = {ASSET_CATEGORY_ALL: len(self._characters)}
        for cat in self._categories:
            counts[cat] = 0
        for ch in self._characters:
            counts[ch.category] = counts.get(ch.category, 0) + 1

        all_keys = [ASSET_CATEGORY_ALL] + list(self._categories)
        for key in all_keys:
            base = asset_category_label(key)
            cnt = counts.get(key, 0)
            text = f"{base} {cnt}" if (key != ASSET_CATEGORY_ALL and cnt > 0) else base
            is_custom = key not in (ASSET_CATEGORY_ALL, *BUILTIN_ASSET_CATEGORIES)
            chip = _CategoryChipButton(
                category_key=key,
                label=text,
                is_custom=is_custom,
                checked=(key == self._active_category),
                parent=self.cat_bar_host,
            )
            if key == ASSET_CATEGORY_CHARACTER:
                chip.setToolTip(tr("sidebar.cat_character_tip"))
            elif key == ASSET_CATEGORY_SCENE:
                chip.setToolTip(tr("sidebar.cat_scene_tip"))
            elif is_custom:
                chip.setToolTip(tr("sidebar.cat_custom_tip"))
            else:
                chip.setToolTip(tr("sidebar.cat_all_tip"))
            chip.category_selected.connect(self._on_category_selected)
            chip.character_dropped.connect(self.character_category_changed.emit)
            chip.rename_requested.connect(self._on_rename_category)
            chip.delete_requested.connect(self._on_delete_category)
            self.cat_bar_layout.addWidget(chip)
            self._cat_chips.append(chip)

        add_btn = QToolButton(self.cat_bar_host)
        add_btn.setObjectName("SidebarCatAddBtn")
        add_btn.setText("+")
        add_btn.setToolTip(tr("sidebar.cat_add_tip"))
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        add_btn.clicked.connect(self._on_add_category)
        self.cat_bar_layout.addWidget(add_btn)
        self._cat_add_btn = add_btn
        self.cat_bar_host.updateGeometry()

    def _on_category_selected(self, cat_key: str) -> None:
        if self._active_category == cat_key:
            for chip in self._cat_chips:
                chip.setChecked(chip.category_key == cat_key)
            return
        self._active_category = cat_key
        for chip in self._cat_chips:
            chip.setChecked(chip.category_key == cat_key)
        self._apply_filter()

    def _on_add_category(self) -> Optional[str]:
        name, ok = StyledInputDialog.get_text(
            self,
            tr("sidebar.cat_add_title"),
            tr("sidebar.cat_add_label"),
            placeholder=tr("sidebar.cat_add_placeholder"),
        )
        if not ok:
            return None
        clean = name.strip()[:24]
        if not clean:
            return None
        reserved = reserved_asset_category_labels()
        existing_l = {c.lower() for c in self._categories}
        if clean.lower() in reserved or clean.lower() in existing_l:
            StyledMessageDialog.warning(
                self,
                tr("common.warning"),
                tr("sidebar.cat_duplicate_warn", name=clean),
            )
            return None
        self.category_added.emit(clean)
        return clean

    def _on_add_category_and_move(self, char_id: str) -> None:
        created = self._on_add_category()
        if created:
            self.character_category_changed.emit(char_id, created)

    def _on_rename_category(self, old_name: str) -> None:
        if old_name in BUILTIN_ASSET_CATEGORIES:
            return
        new_name, ok = StyledInputDialog.get_text(
            self,
            tr("sidebar.cat_rename_title"),
            tr("sidebar.cat_rename_label"),
            text=old_name,
        )
        if not ok:
            return
        clean = new_name.strip()[:24]
        if not clean or clean == old_name:
            return
        reserved = reserved_asset_category_labels()
        existing_l = {c.lower() for c in self._categories if c != old_name}
        if clean.lower() in reserved or clean.lower() in existing_l:
            StyledMessageDialog.warning(
                self,
                tr("common.warning"),
                tr("sidebar.cat_duplicate_warn", name=clean),
            )
            return
        if self._active_category == old_name:
            self._active_category = clean
        self.category_renamed.emit(old_name, clean)

    def _on_delete_category(self, cat_name: str) -> None:
        if cat_name in BUILTIN_ASSET_CATEGORIES:
            return
        cnt = sum(1 for c in self._characters if c.category == cat_name)
        body = (
            tr("sidebar.cat_delete_body_with_items", name=cat_name, count=cnt)
            if cnt > 0
            else tr("sidebar.cat_delete_body", name=cat_name)
        )
        if not StyledMessageDialog.confirm(
            self,
            tr("sidebar.cat_delete_title"),
            body,
            confirm_text=tr("sidebar.cat_delete"),
            danger=True,
        ):
            return
        if self._active_category == cat_name:
            self._active_category = ASSET_CATEGORY_ALL
        self.category_deleted.emit(cat_name)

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
            self.search_box.setVisible(has_chars)
            self.usage_hint_label.setVisible(has_chars)
            self.drop_box.setVisible(not has_chars)
            self.scroll_area.setVisible(has_chars)
            self.footer_drop_label.setVisible(has_chars)

            has_multi_cats = len({c.category for c in self._characters}) > 1
            for idx, char in enumerate(self._characters):
                img_path = self._resolve_image_path(char) if self._resolve_image_path else None
                show_badge = (
                    self._active_category == ASSET_CATEGORY_ALL
                    and (char.category != ASSET_CATEGORY_CHARACTER or has_multi_cats)
                )
                card = CharacterItemWidget(
                    character=char,
                    image_path=img_path,
                    is_focused=(self._focused_id == char.id),
                    categories_provider=lambda: list(self._categories),
                    show_category_badge=show_badge,
                    parent=self.list_container,
                )
                card.insert_ref_requested.connect(self.character_ref_insert_requested.emit)
                card.insert_requested.connect(self.character_insert_requested.emit)
                card.focus_toggled.connect(self.character_focus_toggled.emit)
                card.preview_image_requested.connect(self._on_view_image)
                card.copy_image_requested.connect(self._on_copy_image)
                card.find_refs_requested.connect(self.character_find_refs_requested.emit)
                card.category_change_requested.connect(self.character_category_changed.emit)
                card.new_category_and_move_requested.connect(self._on_add_category_and_move)
                card.rename_requested.connect(self._on_rename)
                card.alias_requested.connect(self._on_alias)
                card.color_requested.connect(self._on_color)
                card.replace_image_requested.connect(self._on_replace_image)
                card.delete_requested.connect(self._on_delete)
                self.list_layout.insertWidget(idx, card)
                self._cards.append(card)

            self._apply_filter()
        finally:
            self.setUpdatesEnabled(True)

    def _on_filter_text_changed(self, text: str) -> None:
        self.search_clear_btn.setVisible(bool(text))
        self._apply_filter()

    def _clear_filter(self) -> None:
        self.search_edit.clear()
        self.search_edit.clearFocus()

    def _apply_filter(self) -> None:
        query = self.search_edit.text().strip().lower()
        cat_filter = self._active_category
        has_text = bool(query)
        is_cat_filtered = (cat_filter != ASSET_CATEGORY_ALL)
        has_multi_cats = len({c.category for c in self._characters}) > 1
        shown = 0
        for card in self._cards:
            ch = card.character
            cat_ok = (not is_cat_filtered) or (ch.category == cat_filter)
            if not has_text:
                text_ok = True
            else:
                name_l = (ch.name or "").lower()
                alias_l = (ch.alias or "").lower()
                cat_l = asset_category_label(ch.category).lower()
                text_ok = (query in name_l) or (query in alias_l) or (query in cat_l)
            match = cat_ok and text_ok
            card.setVisible(match)
            card.set_category_badge_visible(
                (not is_cat_filtered) and (ch.category != ASSET_CATEGORY_CHARACTER or has_multi_cats)
            )
            # Keep drag enabled so user can always drag cards onto category pills!
            card.set_drag_enabled(not has_text)
            if match:
                shown += 1

        total = len(self._characters)
        if (has_text or is_cat_filtered) and total > 0:
            self.count_label.setText(tr("sidebar.count_filtered", shown=shown, total=total))
        else:
            self.count_label.setText(tr("sidebar.count", count=total))

        if total > 0 and shown == 0:
            if has_text:
                self.cat_empty_label.setText(tr("sidebar.filter_empty"))
            else:
                self.cat_empty_label.setText(
                    tr("sidebar.cat_empty", cat=asset_category_label(cat_filter))
                )
            self.cat_empty_label.show()
        else:
            self.cat_empty_label.hide()

    def eventFilter(self, watched, event) -> bool:  # type: ignore[override]
        if watched is self.search_edit and event.type() == QEvent.Type.KeyPress:
            if isinstance(event, QKeyEvent) and event.key() == Qt.Key.Key_Escape:
                if self.search_edit.text():
                    self.search_edit.clear()
                self.search_edit.clearFocus()
                return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        if event.matches(QKeySequence.StandardKey.Paste) or (
            bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            and event.key() == Qt.Key.Key_V
        ):
            if self.paste_from_clipboard():
                event.accept()
                return
        super().keyPressEvent(event)

    def _show_sidebar_context_menu(self, pos: QPoint) -> None:
        child = self.childAt(pos)
        cur = child
        while cur is not None and cur is not self:
            if isinstance(cur, CharacterItemWidget):
                return
            cur = cur.parentWidget()
        p = theme_manager.palette

        def _populate(menu: PersistentMenu) -> None:
            menu.add_item(
                tr("sidebar.menu_paste_image"),
                callback=self.paste_from_clipboard,
                icon=get_icon("clipboard", p.accent, 14, self),
            )
            menu.add_item(
                tr("sidebar.add_btn"),
                callback=self._on_pick_images,
                icon=get_icon("plus", p.text_primary, 14, self),
            )

        PersistentMenu.show_at(self, self.mapToGlobal(pos), _populate, min_width=190)

    def paste_from_clipboard(self) -> bool:
        """Import image file URLs or raw bitmap image from system clipboard."""
        clipboard = QApplication.clipboard()
        if clipboard is None:
            return False
        mime = clipboard.mimeData()
        if mime is not None and mime.hasUrls():
            file_paths: List[str] = []
            for url in mime.urls():
                if url.isLocalFile():
                    local = Path(url.toLocalFile())
                    if local.is_file() and local.suffix.lower() in SUPPORTED_IMAGE_EXTS:
                        file_paths.append(str(local))
            if file_paths:
                self.images_imported.emit(file_paths)
                return True

        img = clipboard.image()
        if img.isNull():
            self.status_notice.emit(tr("sidebar.paste_no_image"))
            return False

        default_name = tr("sidebar.paste_default_name", ts=datetime.now().strftime("%H%M%S"))
        name, ok = StyledInputDialog.get_text(
            self,
            tr("sidebar.dialog_paste_title"),
            tr("sidebar.dialog_paste_label"),
            text=default_name,
        )
        if not ok:
            return False
        clean_name = name.strip() or default_name
        stem = sanitize_filename_stem(clean_name)
        with tempfile.TemporaryDirectory(prefix="xiyun_clip_") as td:
            tmp_path = Path(td) / f"{stem}.png"
            if not img.save(str(tmp_path), "PNG"):
                self.status_notice.emit(tr("sidebar.paste_no_image"))
                return False
            self.images_imported.emit([str(tmp_path)])
        if self._characters and self._characters[-1].name != clean_name:
            self.character_renamed.emit(self._characters[-1].id, clean_name)
        return True

    def _on_copy_image(self, char_id: str) -> None:
        char = self._find_char(char_id)
        if char is None:
            return
        src_path = self._resolve_source_image_path(char) if self._resolve_source_image_path else None
        if src_path is None or not src_path.is_file():
            src_path = self._resolve_image_path(char) if self._resolve_image_path else None
        if copy_image_to_clipboard(None, src_path):
            self.status_notice.emit(tr("sidebar.copied_image_notice", name=char.name))
        else:
            self.status_notice.emit(tr("sidebar.preview_missing"))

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

    def _on_view_image(self, char_id: str) -> None:
        idx = next((i for i, c in enumerate(self._characters) if c.id == char_id), -1)
        if idx < 0:
            return
        win = self.window()
        resolve_src = self._resolve_source_image_path or (lambda _c: None)
        resolve_fb = self._resolve_image_path or (lambda _c: None)
        dlg = AssetImagePreviewDialog(
            characters=self._characters,
            initial_index=idx,
            resolve_source_image_path=resolve_src,
            resolve_fallback_image_path=resolve_fb,
            parent=win if isinstance(win, QWidget) else self,
        )
        edit_char_id: Optional[str] = None

        def _on_edit_avatar(cid: str) -> None:
            nonlocal edit_char_id
            edit_char_id = cid

        dlg.edit_avatar_requested.connect(_on_edit_avatar)
        has_blur = win is not None and hasattr(win, "set_backdrop_blur")
        if has_blur:
            win.set_backdrop_blur(True)
        try:
            dlg.exec()
        finally:
            if has_blur:
                desk = getattr(win, "_comp_desk", None)
                if not (desk is not None and desk.isVisible()):
                    win.set_backdrop_blur(False)
        if edit_char_id:
            self._on_replace_image(edit_char_id)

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

    def _visible_cards(self) -> List[CharacterItemWidget]:
        return [c for c in self._cards if c.isVisible()]

    def _compute_char_drop_index(self, sidebar_pos: QPoint) -> int:
        vis = self._visible_cards()
        if not vis:
            return 0
        pt_in_list = self.list_container.mapFrom(self, sidebar_pos)
        for idx, card in enumerate(vis):
            mid_y = card.y() + card.height() * 0.5
            if pt_in_list.y() < mid_y:
                return idx
        return len(vis)

    def _show_char_drop_indicator(self, drop_idx: int) -> None:
        vis = self._visible_cards()
        if not vis:
            self._drop_indicator.hide()
            return
        if drop_idx <= 0:
            iy = max(0, vis[0].y() - 3)
        elif drop_idx >= len(vis):
            last = vis[-1]
            iy = last.y() + last.height() + 1
        else:
            prev_c = vis[drop_idx - 1]
            cur_c = vis[drop_idx]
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
            vis = self._visible_cards()
            vis_ids = [c.character.id for c in vis]
            cur_ids = [c.id for c in self._characters]
            if drag_cid in vis_ids:
                old_v = vis_ids.index(drag_cid)
                drop_v = self._compute_char_drop_index(event.position().toPoint())
                new_vis = list(vis_ids)
                new_vis.pop(old_v)
                ins_v = drop_v - 1 if drop_v > old_v else drop_v
                ins_v = max(0, min(len(new_vis), ins_v))
                new_vis.insert(ins_v, drag_cid)
                if new_vis != vis_ids:
                    vis_set = set(vis_ids)
                    it = iter(new_vis)
                    new_ids = [next(it) if cid in vis_set else cid for cid in cur_ids]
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
        self._rebuild_category_bar()
        self._apply_filter()
        self.paste_btn.setToolTip(tr("sidebar.paste_btn_tip"))
        self.import_btn.setText(tr("sidebar.add_btn"))
        self.import_btn.setToolTip(tr("sidebar.add_btn_tip"))
        self.search_edit.setPlaceholderText(tr("sidebar.search_placeholder"))
        self.search_clear_btn.setToolTip(tr("sidebar.search_clear_tip"))
        self.drop_title_label.setText(
            tr("sidebar.drop_active" if self._drop_active else "sidebar.drop_title")
        )
        self.drop_hint_label.setText(tr("sidebar.drop_hint"))
        self.usage_hint_label.setText(tr("sidebar.usage_hint"))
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
        self.paste_btn.setIconSize(QSize(plus_sz, plus_sz))
        self.paste_btn.setIcon(get_icon("clipboard", p.text_secondary, plus_sz, self))
        self.paste_btn.setFixedSize(s(26, 22), s(26, 22))
        self.import_btn.setIconSize(QSize(plus_sz, plus_sz))
        self.import_btn.setIcon(get_icon("plus", p.text_primary, plus_sz, self))
        srch_sz = s(12, 10)
        self.search_icon_label.setPixmap(
            get_icon("search", p.text_muted, srch_sz, self).pixmap(QSize(srch_sz, srch_sz))
        )
        clr_sz = s(10, 9)
        self.search_clear_btn.setIconSize(QSize(clr_sz, clr_sz))
        self.search_clear_btn.setIcon(get_icon("win_close", p.text_muted, clr_sz, self))
        self.search_box.setFixedHeight(s(26, 22))
        img_sz = s(30, 22)
        self.drop_icon_label.setPixmap(
            get_icon("image", p.text_muted, img_sz, self).pixmap(QSize(img_sz, img_sz))
        )
        self.drop_title_label.setStyleSheet(f"font-size: {sf(12.5)}; font-weight: 600;")
        self.drop_hint_label.setStyleSheet(f"font-size: {sf(11)}; color: {p.text_secondary};")
        self.usage_hint_label.setStyleSheet(
            f"font-size: {sf(10.5)}; color: {p.text_muted}; padding: 1px 2px 2px 2px;"
        )
        self.footer_drop_label.setStyleSheet(
            f"font-size: {sf(11)}; color: {p.text_muted}; padding: 2px;"
        )
        for card in self._cards:
            card.apply_theme()
