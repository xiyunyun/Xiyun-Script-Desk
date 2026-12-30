"""Shared lightweight UI widgets and helpers for the 3D Composition Desk."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, List, Optional, Tuple

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.i18n import asset_category_label, tr
from core.models import ASSET_CATEGORY_CHARACTER, CharacterAsset
from ui.icons import get_icon
from ui.theme import get_character_color, theme_manager
from ui.widgets.avatar_label import render_avatar_pixmap
from ui.widgets.persistent_popup import PersistentMenu


def make_divider(parent: QWidget) -> QFrame:
    line = QFrame(parent)
    line.setObjectName("CompDivider")
    line.setFixedHeight(1)
    line.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    return line


def make_color_dot_icon(hex_color: str, filled: bool = True, size: int = 8) -> QIcon:
    dpr = 2.0
    px = int(round(size * dpr))
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    col = QColor(hex_color)
    r = QRectF(1.0 * dpr, 1.0 * dpr, (size - 2.0) * dpr, (size - 2.0) * dpr)
    if filled:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(col)
    else:
        pen = painter.pen()
        pen.setColor(col)
        pen.setWidthF(1.2 * dpr)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(r)
    painter.end()
    pm.setDevicePixelRatio(dpr)
    return QIcon(pm)


def make_seg_track(parent: QWidget) -> Tuple[QFrame, QHBoxLayout]:
    track = QFrame(parent)
    track.setObjectName("CompSegTrack")
    track.setMinimumWidth(0)
    track.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    lay = QHBoxLayout(track)
    lay.setContentsMargins(2, 2, 2, 2)
    lay.setSpacing(2)
    return track, lay


def make_track_btn(
    text: str,
    parent: QWidget,
    checked: bool = False,
    equal_ignore: bool = True,
    min_h: int = 23,
) -> QToolButton:
    btn = QToolButton(parent)
    btn.setObjectName("CompTrackBtn")
    btn.setText(text)
    btn.setCheckable(True)
    btn.setChecked(checked)
    btn.setMinimumHeight(theme_manager.scaled(min_h, max(18, min_h - 4)))
    if equal_ignore:
        btn.setMinimumWidth(0)
        btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    else:
        btn.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return btn


def refresh_char_button(
    btn: QPushButton,
    char_id: Optional[str],
    characters: List[CharacterAsset],
    resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    owner: QWidget,
) -> None:
    char = next((c for c in characters if c.id == char_id), None) if char_id else None
    dpr = max(1.0, float(owner.devicePixelRatioF()))
    if char is not None:
        pm = render_avatar_pixmap(
            resolve_image_path(char),
            size=20,
            radius=10,
            dpr=dpr,
            fallback_color=get_character_color(char.color_key),
            fallback_char=char.name or char.alias or "?",
        )
        btn.setIcon(QIcon(pm))
        btn.setText(f"  {char.name}" + (f" ({char.alias})" if char.alias else ""))
    else:
        btn.setIcon(get_icon("user", theme_manager.palette.text_secondary, 15, owner))
        btn.setText(f"  {tr('comp_desk.char_generic')}")


def popup_char_picker(
    anchor_btn: QPushButton,
    current_id: Optional[str],
    characters: List[CharacterAsset],
    resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    on_pick: Callable[[Optional[str]], None],
    owner: QWidget,
) -> None:
    def _add_char(menu: PersistentMenu, char: CharacterAsset, dpr: float) -> None:
        pm = render_avatar_pixmap(
            resolve_image_path(char),
            size=18,
            radius=9,
            dpr=dpr,
            fallback_color=get_character_color(char.color_key),
            fallback_char=char.name or char.alias or "?",
        )
        lbl = f"{char.name} ({char.alias})" if char.alias else char.name
        menu.add_item(
            lbl,
            callback=lambda cid=char.id: on_pick(cid),
            icon=QIcon(pm),
            checkable=True,
            checked=(current_id == char.id),
        )

    def _populate(menu: PersistentMenu) -> None:
        dpr = max(1.0, float(owner.devicePixelRatioF()))
        primary = [c for c in characters if c.category == ASSET_CATEGORY_CHARACTER]
        others_by_cat: dict[str, List[CharacterAsset]] = {}
        for c in characters:
            if c.category != ASSET_CATEGORY_CHARACTER:
                others_by_cat.setdefault(c.category, []).append(c)

        for char in primary:
            _add_char(menu, char, dpr)

        if others_by_cat:
            if primary:
                menu.add_separator()
            for cat, items in others_by_cat.items():
                sub = menu.add_submenu(
                    f"{asset_category_label(cat)} ({len(items)})",
                    icon=get_icon("folder", theme_manager.palette.text_secondary, 13, owner),
                )
                for char in items:
                    _add_char(sub, char, dpr)

        if characters:
            menu.add_separator()
        menu.add_item(
            tr("comp_desk.char_generic"),
            callback=lambda: on_pick(None),
            icon=get_icon("user", theme_manager.palette.text_secondary, 14, owner),
            checkable=True,
            checked=(current_id is None),
        )

    PersistentMenu.toggle_for(anchor_btn, _populate, prefer_above=False, min_width=210)


class _ElidedSingleLineLabel(QLabel):
    """Fixed-height single-line label that elides with '...' and never triggers layout jitter."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__("", parent)
        self._full_text = ""
        self.setWordWrap(False)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.set_full_text(text)

    def full_text(self) -> str:
        return self._full_text

    def set_full_text(self, text: str) -> None:
        val = str(text or "")
        if val == self._full_text and self.text():
            return
        self._full_text = val
        self._apply_elide()

    def _apply_elide(self) -> None:
        avail = max(16, self.width() - 2)
        if not self._full_text:
            super().setText("")
            return
        elided = self.fontMetrics().elidedText(self._full_text, Qt.TextElideMode.ElideRight, avail)
        super().setText(elided)

    def sizeHint(self) -> QSize:  # type: ignore[override]
        return QSize(0, max(16, self.fontMetrics().height() + 2))

    def minimumSizeHint(self) -> QSize:  # type: ignore[override]
        return QSize(0, max(16, self.fontMetrics().height() + 2))

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._apply_elide()

    def changeEvent(self, event) -> None:  # type: ignore[override]
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self.updateGeometry()
            self._apply_elide()


class _BlenderSectionCard(QFrame):
    """Collapsible Blender-style inspector section card with chevron, title & live right badge."""

    toggled = Signal(str, bool)

    def __init__(
        self,
        key: str,
        title: str,
        expanded: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.key = key
        self._expanded = bool(expanded)
        self.setObjectName("CompSectionCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._header_btn = QPushButton(self)
        self._header_btn.setObjectName("CompSectionHeader")
        self._header_btn.setProperty("expanded", "true" if self._expanded else "false")
        self._header_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._header_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._header_btn.setMinimumHeight(theme_manager.scaled(28, 24))
        self._header_btn.clicked.connect(lambda: self.set_expanded(not self._expanded, emit_signal=True))

        h_lay = QHBoxLayout(self._header_btn)
        h_lay.setContentsMargins(8, 3, 9, 3)
        h_lay.setSpacing(5)
        self._chevron_lbl = QLabel(self._header_btn)
        self._chevron_lbl.setFixedSize(12, 12)
        self._chevron_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        h_lay.addWidget(self._chevron_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        self._title_lbl = QLabel(title, self._header_btn)
        self._title_lbl.setObjectName("CompSectionTitle")
        self._title_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        h_lay.addWidget(self._title_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        self._badge_lbl = _ElidedSingleLineLabel("", self._header_btn)
        self._badge_lbl.setObjectName("CompSectionBadge")
        self._badge_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._badge_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        h_lay.addWidget(self._badge_lbl, 1, Qt.AlignmentFlag.AlignVCenter)

        outer.addWidget(self._header_btn)

        self._body = QWidget(self)
        body_outer = QVBoxLayout(self._body)
        body_outer.setContentsMargins(0, 0, 0, 0)
        body_outer.setSpacing(0)
        body_outer.addWidget(make_divider(self._body))

        content = QWidget(self._body)
        self.body_layout = QVBoxLayout(content)
        self.body_layout.setContentsMargins(8, 7, 8, 8)
        self.body_layout.setSpacing(6)
        body_outer.addWidget(content)

        outer.addWidget(self._body)
        self._body.setVisible(self._expanded)
        self._sync_chevron()

    def is_expanded(self) -> bool:
        return self._expanded

    def set_expanded(self, expanded: bool, emit_signal: bool = True) -> None:
        target = bool(expanded)
        changed = (target != self._expanded)
        self._expanded = target
        self._body.setVisible(target)
        self._header_btn.setProperty("expanded", "true" if target else "false")
        st = self._header_btn.style()
        if st is not None:
            st.unpolish(self._header_btn)
            st.polish(self._header_btn)
        self._sync_chevron()
        self.updateGeometry()
        if emit_signal and changed:
            self.toggled.emit(self.key, target)

    def set_title(self, title: str) -> None:
        self._title_lbl.setText(title)

    def set_badge(self, text: str) -> None:
        self._badge_lbl.set_full_text(text)

    def _sync_chevron(self) -> None:
        p = theme_manager.palette
        ic = "chevron_down" if self._expanded else "chevron_right"
        self._chevron_lbl.setPixmap(get_icon(ic, p.text_secondary, 11, self).pixmap(QSize(11, 11)))

    def apply_theme(self) -> None:
        self._header_btn.setMinimumHeight(theme_manager.scaled(28, 24))
        self._sync_chevron()
        self._badge_lbl._apply_elide()


# Backward-compatible underscore aliases
_make_divider = make_divider
_make_color_dot_icon = make_color_dot_icon
_make_seg_track = make_seg_track
_make_track_btn = make_track_btn
_refresh_char_button = refresh_char_button
_popup_char_picker = popup_char_picker
