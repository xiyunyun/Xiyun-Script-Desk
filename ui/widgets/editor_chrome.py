"""Sticky editor chrome: asset strip, add-block bar, floating scroll nav & scene jump overlay."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QGuiApplication, QMouseEvent, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.i18n import asset_category_label, tr
from core.models import (
    ASSET_CATEGORY_ALL,
    BUILTIN_ASSET_CATEGORIES,
    BlockType,
    CharacterAsset,
)
from ui.icons import get_icon
from ui.theme import get_character_color, theme_manager
from ui.widgets.avatar_label import AvatarLabel
from ui.widgets.hover_button import HoverIconButton
from ui.widgets.persistent_popup import PersistentMenu, PersistentOverlay


class _AssetThumbButton(QFrame):
    """Clickable 44x44 rounded thumbnail card in the top asset strip."""

    clicked = Signal(str)  # character_id

    def __init__(
        self,
        char: CharacterAsset,
        image_path: Optional[Path],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.char_id = char.id
        self.setObjectName("AssetThumbCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(
            tr(
                "editor.asset_strip_click_tip_cat",
                name=char.name,
                cat=asset_category_label(char.category),
            )
        )
        self.setFixedSize(46, 46)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(0)

        self._avatar = AvatarLabel(size=40, radius=7, parent=self)
        self._avatar.set_avatar(
            image_path=image_path,
            fallback_color=get_character_color(char.color_key),
            fallback_char=char.name or char.alias or "?",
        )
        lay.addWidget(self._avatar, 0, Qt.AlignmentFlag.AlignCenter)

        # Tiny link badge overlay at bottom-right (echoing AI workbench reference bar)
        self._badge = QLabel(self)
        self._badge.setFixedSize(16, 16)
        self._badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._badge.setStyleSheet(
            "background-color: rgba(24, 24, 28, 0.78); border-radius: 8px; border: none;"
        )
        self._badge.setPixmap(get_icon("link", "#FFFFFF", 9, self).pixmap(QSize(9, 9)))
        self._badge.move(28, 28)
        self._badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def apply_scale(self) -> None:
        s = theme_manager.scaled
        outer_sz = s(46, 34)
        inner_sz = s(40, 28)
        badge_sz = s(16, 12)
        icon_sz = s(9, 7)
        self.setFixedSize(outer_sz, outer_sz)
        self._avatar.set_avatar_size(inner_sz, s(7, 4))
        self._badge.setFixedSize(badge_sz, badge_sz)
        self._badge.setStyleSheet(
            f"background-color: rgba(24, 24, 28, 0.78); border-radius: {badge_sz // 2}px; border: none;"
        )
        self._badge.setPixmap(get_icon("link", "#FFFFFF", icon_sz, self).pixmap(QSize(icon_sz, icon_sz)))
        self._badge.move(outer_sz - badge_sz - 2, outer_sz - badge_sz - 2)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.char_id)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class _AssetStrip(QFrame):
    """Compact horizontal reference strip echoing the AI-workbench screenshot."""

    asset_clicked = Signal(str)    # character_id
    add_clicked = Signal()

    def __init__(
        self,
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("AssetStrip")
        self._resolve_image_path = resolve_image_path
        self._thumbs: List[_AssetThumbButton] = []
        self._characters: List[CharacterAsset] = []
        self._categories: List[str] = list(BUILTIN_ASSET_CATEGORIES)
        self._active_category: str = ASSET_CATEGORY_ALL

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 4)
        outer.setSpacing(6)

        self._cat_btn = QToolButton(self)
        self._cat_btn.setObjectName("AssetStripCatBtn")
        self._cat_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._cat_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._cat_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._cat_btn.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._cat_btn.clicked.connect(self._open_category_menu)
        self._cat_btn.hide()
        outer.addWidget(self._cat_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self._thumbs_layout = QHBoxLayout()
        self._thumbs_layout.setContentsMargins(0, 0, 0, 0)
        self._thumbs_layout.setSpacing(6)
        outer.addLayout(self._thumbs_layout)

        self._add_btn = QToolButton(self)
        self._add_btn.setObjectName("AssetAddBtn")
        self._add_btn.setFixedSize(46, 46)
        self._add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._add_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._add_btn.setIconSize(QSize(18, 18))
        self._add_btn.clicked.connect(self.add_clicked.emit)
        outer.addWidget(self._add_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self._empty_lbl = QLabel(self)
        self._empty_lbl.setObjectName("AssetStripEmpty")
        outer.addWidget(self._empty_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        outer.addStretch(1)
        self.retranslate_ui()
        self.apply_theme()

    def set_characters(
        self,
        characters: List[CharacterAsset],
        categories: Optional[List[str]] = None,
    ) -> None:
        self._characters = list(characters)
        if categories is not None:
            self._categories = list(categories)
        if (
            self._active_category != ASSET_CATEGORY_ALL
            and self._active_category not in self._categories
        ):
            self._active_category = ASSET_CATEGORY_ALL
        self._rebuild_thumbs()

    def _open_category_menu(self) -> None:
        def _populate(menu: PersistentMenu) -> None:
            for key in [ASSET_CATEGORY_ALL] + list(self._categories):
                cnt = (
                    len(self._characters)
                    if key == ASSET_CATEGORY_ALL
                    else sum(1 for c in self._characters if c.category == key)
                )
                lbl = f"{asset_category_label(key)} ({cnt})"
                menu.add_item(
                    lbl,
                    callback=lambda k=key: self._select_category(k),
                    checkable=True,
                    checked=(self._active_category == key),
                )

        PersistentMenu.toggle_for(self._cat_btn, _populate, prefer_above=False, min_width=146)

    def _select_category(self, category: str) -> None:
        if self._active_category == category:
            return
        self._active_category = category
        self._rebuild_thumbs()

    def _rebuild_thumbs(self) -> None:
        for t in self._thumbs:
            t.hide()
            self._thumbs_layout.removeWidget(t)
            t.setParent(None)
            t.deleteLater()
        self._thumbs.clear()

        has_multi_cats = len({c.category for c in self._characters}) > 1 or len(self._categories) > len(BUILTIN_ASSET_CATEGORIES)
        self._cat_btn.setVisible(bool(self._characters) and has_multi_cats)
        self._cat_btn.setText(f" {asset_category_label(self._active_category)} ")

        visible_chars = (
            self._characters
            if self._active_category == ASSET_CATEGORY_ALL
            else [c for c in self._characters if c.category == self._active_category]
        )
        for char in visible_chars:
            thumb = _AssetThumbButton(char, self._resolve_image_path(char), self)
            thumb.apply_scale()
            thumb.clicked.connect(self.asset_clicked.emit)
            self._thumbs_layout.addWidget(thumb)
            self._thumbs.append(thumb)

        self._empty_lbl.setVisible(len(self._characters) == 0)

    def retranslate_ui(self) -> None:
        self._add_btn.setToolTip(tr("editor.asset_strip_add_tip"))
        self._empty_lbl.setText(tr("editor.asset_strip_empty"))
        self._cat_btn.setText(f" {asset_category_label(self._active_category)} ")
        self._cat_btn.setToolTip(tr("editor.asset_strip_cat_tip"))
        visible_chars = (
            self._characters
            if self._active_category == ASSET_CATEGORY_ALL
            else [c for c in self._characters if c.category == self._active_category]
        )
        for thumb, char in zip(self._thumbs, visible_chars):
            thumb.setToolTip(
                tr(
                    "editor.asset_strip_click_tip_cat",
                    name=char.name,
                    cat=asset_category_label(char.category),
                )
            )

    def apply_theme(self) -> None:
        p = theme_manager.palette
        s = theme_manager.scaled
        add_sz = s(46, 34)
        ic_sz = s(18, 12)
        self._add_btn.setFixedSize(add_sz, add_sz)
        self._add_btn.setIconSize(QSize(ic_sz, ic_sz))
        self._add_btn.setIcon(get_icon("plus", p.text_secondary, ic_sz, self))
        chev_sz = s(11, 9)
        self._cat_btn.setIconSize(QSize(chev_sz, chev_sz))
        self._cat_btn.setIcon(get_icon("chevron_down", p.text_secondary, chev_sz, self))
        self._cat_btn.setFixedHeight(s(28, 22))
        for thumb in self._thumbs:
            thumb.apply_scale()


class _AddBlockBar(QFrame):
    """Compact smart bar inserting below active line (or appending at end when deselected)."""

    add_requested = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("AddBlockBar")
        self._active_index_1based: Optional[int] = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(6)

        self._specs = (
            ("body", "align_left", "editor.add_body"),
            ("dialogue", "message", "editor.add_dialogue"),
            ("action", "feather", "editor.add_action"),
            ("camera", "camera", "editor.add_camera"),
            ("composition", "composition", "editor.add_composition"),
            ("scene", "clapperboard", "editor.add_scene"),
        )
        self._buttons: Dict[str, QToolButton] = {}
        for btype, _icon_name, _key in self._specs:
            btn = QToolButton(self)
            btn.setObjectName("AddBlockBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            btn.setIconSize(QSize(13, 13))
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.clicked.connect(lambda _checked=False, t=btype: self.add_requested.emit(t))
            layout.addWidget(btn)
            self._buttons[btype] = btn

        self._target_hint = QLabel(self)
        self._target_hint.setObjectName("AddTargetHint")
        layout.addWidget(self._target_hint, 0, Qt.AlignmentFlag.AlignVCenter)

        layout.addStretch(1)

        self.retranslate_ui()
        self.apply_theme()

    def set_insert_target(self, active_index_1based: Optional[int]) -> None:
        self._active_index_1based = active_index_1based
        self._refresh_target_hint()

    def _refresh_target_hint(self) -> None:
        if self._active_index_1based is not None:
            full_text = tr("editor.insert_after_hint", index=self._active_index_1based)
        else:
            full_text = tr("editor.append_end_hint")
        self._target_hint.setToolTip(full_text)
        btns_w = sum(b.sizeHint().width() for b in self._buttons.values()) + 6 * len(self._buttons)
        avail_w = self.width() - btns_w
        if self.width() > 0 and avail_w < 70:
            self._target_hint.hide()
        else:
            if self.width() > 0:
                text = self._target_hint.fontMetrics().elidedText(
                    full_text, Qt.TextElideMode.ElideRight, max(40, avail_w)
                )
            else:
                text = full_text
            self._target_hint.setText(text)
            self._target_hint.show()

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._refresh_target_hint()

    def retranslate_ui(self) -> None:
        for btype, _icon_name, key in self._specs:
            self._buttons[btype].setText(f"+ {tr(key)}")
        self._refresh_target_hint()

    def apply_theme(self) -> None:
        p = theme_manager.palette
        ic_sz = theme_manager.scaled(13, 10)
        for btype, icon_name, _key in self._specs:
            self._buttons[btype].setIconSize(QSize(ic_sz, ic_sz))
            self._buttons[btype].setIcon(get_icon(icon_name, p.text_secondary, ic_sz, self))


class _FloatingScrollNav(QWidget):
    """Smart bottom-right floating rail: Scene Jump, Fold/Unfold All, and scroll arrows."""

    scene_jump_requested = Signal()
    toggle_collapse_all_requested = Signal()
    scroll_top_requested = Signal()
    scroll_bottom_requested = Signal()

    def __init__(self, viewport: QWidget) -> None:
        super().__init__(viewport)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._all_collapsed = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self._layout = lay

        self.toc_btn = HoverIconButton(
            "scene_toc",
            size=15,
            normal_color_attr="text_secondary",
            hover_color_attr="accent",
            parent=self,
            object_name="FloatingScrollBtn",
        )
        self.toc_btn.clicked.connect(self.scene_jump_requested.emit)
        lay.addWidget(self.toc_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self.fold_btn = HoverIconButton(
            "fold_all",
            size=15,
            normal_color_attr="text_secondary",
            hover_color_attr="accent",
            parent=self,
            object_name="FloatingScrollBtn",
        )
        self.fold_btn.clicked.connect(self.toggle_collapse_all_requested.emit)
        lay.addWidget(self.fold_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self._divider = QFrame(self)
        self._divider.setObjectName("FloatingNavDivider")
        self._divider.setFixedSize(18, 1)
        lay.addWidget(self._divider, 0, Qt.AlignmentFlag.AlignHCenter)

        self.up_btn = HoverIconButton(
            "chevrons_up",
            size=15,
            normal_color_attr="text_secondary",
            hover_color_attr="accent",
            parent=self,
            object_name="FloatingScrollBtn",
        )
        self.up_btn.clicked.connect(self.scroll_top_requested.emit)
        lay.addWidget(self.up_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self.down_btn = HoverIconButton(
            "chevrons_down",
            size=15,
            normal_color_attr="text_secondary",
            hover_color_attr="accent",
            parent=self,
            object_name="FloatingScrollBtn",
        )
        self.down_btn.clicked.connect(self.scroll_bottom_requested.emit)
        lay.addWidget(self.down_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self.apply_theme()
        self.retranslate_ui()
        self.hide()

    def update_state(
        self,
        val: int,
        max_val: int,
        scene_count: int = 0,
        all_collapsed: bool = False,
    ) -> None:
        threshold = 12
        show_scene_ctrls = scene_count >= 1
        show_up = max_val > threshold and val > threshold
        show_down = max_val > threshold and val < max_val - threshold
        show_scroll = show_up or show_down

        self._all_collapsed = bool(all_collapsed)
        self.fold_btn.set_icon_name("unfold_all" if self._all_collapsed else "fold_all")
        self.fold_btn.setToolTip(
            tr("editor.expand_all_scenes_tip" if self._all_collapsed else "editor.collapse_all_scenes_tip")
        )

        self.toc_btn.setVisible(show_scene_ctrls)
        self.fold_btn.setVisible(show_scene_ctrls)
        self._divider.setVisible(show_scene_ctrls and show_scroll)
        self.up_btn.setVisible(show_up)
        self.down_btn.setVisible(show_down)

        self._layout.activate()
        self.adjustSize()
        self.setVisible(show_scene_ctrls or show_scroll)

    def reposition(self, viewport_size: QSize) -> None:
        if not self.isVisible():
            return
        self.adjustSize()
        mx = theme_manager.scaled(18, 12)
        my = theme_manager.scaled(18, 12)
        x = max(8, viewport_size.width() - self.width() - mx)
        y = max(8, viewport_size.height() - self.height() - my)
        self.move(x, y)
        self.raise_()

    def retranslate_ui(self) -> None:
        self.toc_btn.setToolTip(tr("editor.scene_jump_tip"))
        self.fold_btn.setToolTip(
            tr("editor.expand_all_scenes_tip" if self._all_collapsed else "editor.collapse_all_scenes_tip")
        )
        self.up_btn.setToolTip(tr("editor.scroll_top_tip"))
        self.down_btn.setToolTip(tr("editor.scroll_bottom_tip"))

    def apply_theme(self) -> None:
        sz = theme_manager.scaled(34, 28)
        self._layout.setSpacing(theme_manager.scaled(6, 4))
        self._divider.setFixedSize(theme_manager.scaled(18, 14), 1)
        for btn in (self.toc_btn, self.fold_btn, self.up_btn, self.down_btn):
            btn.setFixedSize(sz, sz)
            btn.refresh_icon()
        self.adjustSize()


class _SceneJumpRow(QFrame):
    """Clickable scene entry inside _SceneJumpOverlay."""

    clicked = Signal(str)

    def __init__(
        self,
        block_id: str,
        code: str,
        location: str,
        time_str: str,
        child_count: int,
        is_active: bool,
        is_collapsed: bool,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.block_id = block_id
        self.setObjectName("SceneJumpRow")
        self.setProperty("active", "true" if is_active else "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(7)

        code_lbl = QLabel(code, self)
        code_lbl.setObjectName("SceneJumpCode")
        code_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(code_lbl, 0)

        loc_disp = location.strip() or tr("editor.scene_jump_untitled")
        title_full = f"{loc_disp} · {time_str.strip()}" if time_str.strip() else loc_disp
        title_lbl = QLabel(title_full, self)
        title_lbl.setObjectName("SceneJumpTitle")
        title_lbl.setMinimumWidth(0)
        title_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        title_lbl.setToolTip(title_full)
        lay.addWidget(title_lbl, 1)

        if is_collapsed:
            col_lbl = QLabel(tr("editor.scene_jump_collapsed_tag"), self)
            col_lbl.setObjectName("SceneJumpCollapsedTag")
            lay.addWidget(col_lbl, 0)

        cnt_lbl = QLabel(tr("scene.block_count", count=child_count), self)
        cnt_lbl.setObjectName("SceneJumpMeta")
        lay.addWidget(cnt_lbl, 0)

        self._title_lbl = title_lbl
        self._title_full = title_full
        self._cnt_lbl = cnt_lbl

    def _update_elided_title(self) -> None:
        if self._title_lbl.width() > 0:
            elided = self._title_lbl.fontMetrics().elidedText(
                self._title_full, Qt.TextElideMode.ElideRight, max(24, self._title_lbl.width())
            )
            self._title_lbl.setText(elided)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._update_elided_title()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.block_id)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class _SceneJumpOverlay(PersistentOverlay):
    """Agent-style screenshot-safe floating scene directory & jump popover."""

    scene_selected = Signal(str)
    toggle_collapse_all_requested = Signal()

    def __init__(self, host_window: QWidget, anchor: QWidget) -> None:
        super().__init__(host_window, anchor=anchor)
        self._auto_destroy_on_close = True
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._items: List[Tuple[str, str, str, str, int, bool, bool]] = []
        self._rows: List[_SceneJumpRow] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 6, 8, 10)
        outer.setSpacing(0)

        self._surface = QFrame(self)
        self._surface.setObjectName("SceneJumpPopup")

        surf_lay = QVBoxLayout(self._surface)
        surf_lay.setContentsMargins(10, 9, 10, 9)
        surf_lay.setSpacing(7)

        hdr = QHBoxLayout()
        hdr.setContentsMargins(2, 0, 0, 0)
        hdr.setSpacing(6)
        self._title_lbl = QLabel(self._surface)
        self._title_lbl.setStyleSheet("font-size: 12.5px; font-weight: 700;")
        hdr.addWidget(self._title_lbl, 1)

        self._toggle_all_btn = QToolButton(self._surface)
        self._toggle_all_btn.setObjectName("SceneJumpToggleBtn")
        self._toggle_all_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._toggle_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_all_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._toggle_all_btn.clicked.connect(self.toggle_collapse_all_requested.emit)
        hdr.addWidget(self._toggle_all_btn, 0)
        surf_lay.addLayout(hdr)

        self.search_edit = QLineEdit(self._surface)
        self.search_edit.setObjectName("SceneJumpSearch")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._rebuild_rows)
        surf_lay.addWidget(self.search_edit)

        self._scroll = QScrollArea(self._surface)
        self._scroll.setObjectName("TransparentScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._host = QWidget(self._scroll)
        self._host.setObjectName("TransparentHost")
        self._rows_lay = QVBoxLayout(self._host)
        self._rows_lay.setContentsMargins(1, 1, 1, 1)
        self._rows_lay.setSpacing(4)
        self._rows_lay.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self._scroll.setWidget(self._host)
        surf_lay.addWidget(self._scroll, 1)

        outer.addWidget(self._surface)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        self._paint_soft_shadow(painter, self._surface, radius=float(theme_manager.scaled(12, 8)))
        painter.end()
        super().paintEvent(event)

    def populate(
        self,
        items: List[Tuple[str, str, str, str, int, bool, bool]],
        all_collapsed: bool,
        anchor: QWidget,
    ) -> None:
        self._items = list(items)
        self._title_lbl.setText(tr("editor.scene_jump_title", count=len(items)))
        self.search_edit.setPlaceholderText(tr("editor.scene_jump_search"))
        self.search_edit.setVisible(len(items) >= 5)

        p = theme_manager.palette
        ic_sz = theme_manager.scaled(12, 10)
        self._toggle_all_btn.setIconSize(QSize(ic_sz, ic_sz))
        self._toggle_all_btn.setIcon(
            get_icon("unfold_all" if all_collapsed else "fold_all", p.text_secondary, ic_sz, self)
        )
        self._toggle_all_btn.setText(
            f" {tr('editor.expand_all_scenes' if all_collapsed else 'editor.collapse_all_scenes')}"
        )

        self._rebuild_rows(self.search_edit.text(), anchor=anchor)

    def _clear_rows(self) -> None:
        while self._rows_lay.count():
            it = self._rows_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._rows.clear()

    def _rebuild_rows(self, query: str = "", anchor: Optional[QWidget] = None) -> None:
        self._clear_rows()
        q = (query or "").strip().lower()
        filtered = [
            item
            for item in self._items
            if not q
            or q in item[1].lower()
            or q in item[2].lower()
            or q in item[3].lower()
        ]
        if not filtered:
            empty = QLabel(tr("editor.scene_jump_empty"), self._host)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet(
                f"color: {theme_manager.palette.text_muted}; font-size: 12px; padding: 14px;"
            )
            empty.show()
            self._rows_lay.addWidget(empty)
        else:
            for bid, code, loc, tm, cnt, is_act, is_col in filtered:
                row = _SceneJumpRow(
                    bid, code, loc, tm, cnt, is_act, is_col, parent=self._host
                )
                row.clicked.connect(self._on_pick)
                row.show()
                self._rows_lay.addWidget(row)
                self._rows.append(row)

        self._rows_lay.invalidate()
        self._rows_lay.activate()
        self._host.adjustSize()

        target_w = theme_manager.scaled(420, 310)
        if self._host_window is not None and self._host_window.width() > 0:
            target_w = min(target_w, max(280, self._host_window.width() - 90))
        extra_h = theme_manager.scaled(86, 72) if self.search_edit.isVisible() else theme_manager.scaled(48, 40)
        row_h_est = theme_manager.scaled(36, 30)
        rows_h = sum(max(r.sizeHint().height(), row_h_est) for r in self._rows) + max(0, len(self._rows) - 1) * 4 + 8
        if not self._rows:
            rows_h = 54
        max_h = theme_manager.scaled(440, 340)
        target_h = max(124, min(max_h, rows_h + extra_h + 24))
        need_scroll = (rows_h + extra_h + 24) > max_h
        host_w = max(140, target_w - 22 - (12 if need_scroll else 2))
        self._host.setFixedWidth(host_w)
        self._surface.setFixedSize(target_w, target_h)
        self.adjustSize()
        self.position_beside_anchor(anchor or self._anchor_widget)
        for r in self._rows:
            r._update_elided_title()

    def position_beside_anchor(self, anchor: Optional[QWidget]) -> None:
        if anchor is None or self._host_window is None:
            return
        self._anchor_widget = anchor
        self._position_widget = anchor
        win_rect = self._host_window.rect()
        a_tl = anchor.mapTo(self._host_window, QPoint(0, 0))
        a_br = anchor.mapTo(self._host_window, QPoint(anchor.width(), anchor.height()))
        gap = theme_manager.scaled(10, 6)
        pad = 10

        x = a_tl.x() - self.width() - gap
        if x < pad:
            x = max(pad, min(win_rect.width() - self.width() - pad, a_br.x() - self.width()))
        y = a_br.y() - self.height() + 8
        y = max(pad, min(win_rect.height() - self.height() - pad, y))
        self.move(int(x), int(y))
        self._register_overlay()
        self.show()
        self.raise_()

    def _on_pick(self, block_id: str) -> None:
        self.dismiss_tree()
        self.scene_selected.emit(block_id)
