"""Screenshot-safe in-window overlays and toggleable menus (survive Ctrl+Alt+A).

Unlike Win32 Qt.WindowType.Popup / QMenu windows, PersistentOverlay widgets are
child frames raised inside the top-level QMainWindow/QDialog. Because they do not
rely on native popup grab semantics, ApplicationDeactivate / WindowDeactivate
events triggered by external screenshot tools (WeChat, QQ, Snipaste, Snipping
Tool) never dismiss them prematurely.
"""

from __future__ import annotations

import time
from typing import Any, Callable, List, Optional, Tuple

import shiboken6
from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QKeyEvent, QMouseEvent, QPainter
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

from ui.icons import get_icon
from ui.theme import theme_manager

_ACTIVE_OVERLAYS: List["PersistentOverlay"] = []


def _is_overlay_alive(ov: object) -> bool:
    try:
        return bool(shiboken6.isValid(ov))
    except Exception:
        return False


def _prune_dead_overlays() -> None:
    _ACTIVE_OVERLAYS[:] = [ov for ov in _ACTIVE_OVERLAYS if _is_overlay_alive(ov)]


def _is_same_or_descendant(widget: Optional[QWidget], ancestor: Optional[QWidget]) -> bool:
    if widget is None or ancestor is None:
        return False
    cur: Optional[QWidget] = widget
    while cur is not None:
        if cur is ancestor:
            return True
        cur = cur.parentWidget()
    return False


def _widget_at_global(global_pos: QPoint) -> Optional[QWidget]:
    app = QApplication.instance()
    if app is None:
        return None
    return app.widgetAt(global_pos)


class PersistentOverlay(QFrame):
    """In-window floating overlay immune to ApplicationDeactivate / screenshot focus loss."""

    def __init__(self, host_window: QWidget, anchor: Optional[QWidget] = None) -> None:
        super().__init__(host_window)
        self._host_window = host_window
        self._anchor_widget = anchor
        self._position_widget: Optional[QWidget] = None
        self._child_overlays: List["PersistentOverlay"] = []
        self._parent_overlay: Optional["PersistentOverlay"] = None
        self._installed_filter = False
        self._is_closing = False
        self._auto_destroy_on_close = False
        self._last_prefer_above = False
        self._last_offset_y = 4
        self._on_dismiss_cb: Optional[Callable[[], None]] = None
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    @classmethod
    def close_all(cls) -> None:
        _prune_dead_overlays()
        for ov in list(_ACTIVE_OVERLAYS):
            if _is_overlay_alive(ov):
                ov.dismiss()

    @classmethod
    def is_open_for(cls, anchor: QWidget) -> bool:
        _prune_dead_overlays()
        return any(
            _is_overlay_alive(ov) and ov.isVisible() and ov._anchor_widget is anchor
            for ov in _ACTIVE_OVERLAYS
        )

    @classmethod
    def was_just_toggled_closed(cls, anchor: QWidget, window_sec: float = 0.28) -> bool:
        # Kept for API compatibility; toggle-close now relies on swallowing the
        # anchor press event so rapid reopen clicks never hit a dead zone.
        return False

    def _register_overlay(self) -> None:
        if self not in _ACTIVE_OVERLAYS:
            _ACTIVE_OVERLAYS.append(self)
        app = QApplication.instance()
        if app is not None and not self._installed_filter:
            app.installEventFilter(self)
            self._installed_filter = True

    def _unregister_overlay(self) -> None:
        if self in _ACTIVE_OVERLAYS:
            _ACTIVE_OVERLAYS.remove(self)
        app = QApplication.instance()
        if app is not None and self._installed_filter:
            try:
                app.removeEventFilter(self)
            except RuntimeError:
                pass
            self._installed_filter = False

    def attach_child_overlay(self, child: "PersistentOverlay") -> None:
        child._parent_overlay = self
        if child not in self._child_overlays:
            self._child_overlays.append(child)

    def _contains_widget_in_tree(self, target: Optional[QWidget]) -> bool:
        if _is_same_or_descendant(target, self):
            return True
        return any(
            _is_overlay_alive(child) and child._contains_widget_in_tree(target)
            for child in self._child_overlays
        )

    def _contains_global_point_in_tree(self, global_pt: QPoint) -> bool:
        if _is_overlay_alive(self) and self.isVisible():
            surface = getattr(self, "_surface", self)
            if surface.isVisible() and surface.rect().contains(surface.mapFromGlobal(global_pt)):
                return True
        return any(
            _is_overlay_alive(child) and child._contains_global_point_in_tree(global_pt)
            for child in self._child_overlays
        )

    def _close_children(self) -> None:
        for child in list(self._child_overlays):
            if _is_overlay_alive(child):
                child.dismiss()
        self._child_overlays.clear()

    def root_overlay(self) -> "PersistentOverlay":
        cur: PersistentOverlay = self
        while cur._parent_overlay is not None and _is_overlay_alive(cur._parent_overlay):
            cur = cur._parent_overlay
        return cur

    def dismiss(self, from_anchor_click: bool = False) -> None:
        if not _is_overlay_alive(self) or self._is_closing:
            return
        self._is_closing = True
        try:
            self._close_children()
            self._unregister_overlay()
            self.hide()
            cb = self._on_dismiss_cb
            self._on_dismiss_cb = None
            if cb is not None:
                try:
                    cb()
                except RuntimeError:
                    pass
            if self._auto_destroy_on_close:
                self.setParent(None)
                self.deleteLater()
        finally:
            self._is_closing = False

    def dismiss_tree(self, from_anchor_click: bool = False) -> None:
        self.root_overlay().dismiss(from_anchor_click=from_anchor_click)

    def position_near(
        self,
        anchor: QWidget,
        prefer_above: bool = False,
        offset_y: int = 4,
        position_anchor: Optional[QWidget] = None,
    ) -> None:
        self._anchor_widget = anchor
        self._position_widget = position_anchor or anchor
        self._last_prefer_above = prefer_above
        self._last_offset_y = offset_y
        self.adjustSize()

        host = self._host_window
        host_rect = host.rect()
        ref = self._position_widget
        top_left_global = ref.mapToGlobal(QPoint(0, 0))
        top_left_host = host.mapFromGlobal(top_left_global)
        anchor_rect = QRect(top_left_host, ref.size())

        ov_w = self.width()
        ov_h = self.height()
        margin = 8

        x = anchor_rect.left()
        if x + ov_w > host_rect.right() - margin:
            x = anchor_rect.right() - ov_w
        x = max(host_rect.left() + margin, min(x, host_rect.right() - ov_w - margin))

        space_below = host_rect.bottom() - anchor_rect.bottom() - offset_y - margin
        space_above = anchor_rect.top() - host_rect.top() - offset_y - margin
        if prefer_above:
            if space_above >= ov_h or space_above >= space_below:
                y = anchor_rect.top() - ov_h - offset_y
            else:
                y = anchor_rect.bottom() + offset_y
        else:
            if space_below >= ov_h or space_below >= space_above:
                y = anchor_rect.bottom() + offset_y
            else:
                y = anchor_rect.top() - ov_h - offset_y

        y = max(host_rect.top() + margin, min(y, host_rect.bottom() - ov_h - margin))
        self.move(QPoint(x, y))
        self._register_overlay()
        self.show()
        self.raise_()

    def position_at_global(self, global_pos: QPoint) -> None:
        self.adjustSize()
        host = self._host_window
        host_rect = host.rect()
        pt = host.mapFromGlobal(global_pos)
        margin = 8
        x = max(host_rect.left() + margin, min(pt.x(), host_rect.right() - self.width() - margin))
        y = max(host_rect.top() + margin, min(pt.y(), host_rect.bottom() - self.height() - margin))
        self.move(QPoint(x, y))
        self._register_overlay()
        self.show()
        self.raise_()

    def position_beside_row(self, row_widget: QWidget) -> None:
        self.adjustSize()
        host = self._host_window
        host_rect = host.rect()
        tl = host.mapFromGlobal(row_widget.mapToGlobal(QPoint(0, 0)))
        row_rect = QRect(tl, row_widget.size())
        margin = 8
        x = row_rect.right() + 2
        if x + self.width() > host_rect.right() - margin:
            x = row_rect.left() - self.width() - 2
        x = max(host_rect.left() + margin, min(x, host_rect.right() - self.width() - margin))
        y = max(host_rect.top() + margin, min(row_rect.top() - 4, host_rect.bottom() - self.height() - margin))
        self.move(QPoint(x, y))
        self._register_overlay()
        self.show()
        self.raise_()

    def _paint_soft_shadow(self, painter: QPainter, target: QWidget, radius: float = 10.0) -> None:
        """Draw lightweight layered soft shadow around target without CPU Gaussian blur."""
        geo = target.geometry()
        if not geo.isValid():
            return
        alphas = (18, 10, 5) if theme_manager.theme == "light" else (45, 24, 10)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        for i, alpha in enumerate(alphas):
            spread = i + 1
            rect = QRectF(
                geo.x() - spread,
                geo.y() - spread + 1.5,
                geo.width() + spread * 2,
                geo.height() + spread * 2 + 1.0,
            )
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(rect, radius + spread, radius + spread)
        painter.restore()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        # Consume clicks on overlay background/padding so they never bubble up to host_window
        event.accept()

    def eventFilter(self, watched, event) -> bool:  # type: ignore[override]
        if not self.isVisible() or self._is_closing:
            return False
        etype = event.type()

        # Deliberately IGNORE ApplicationDeactivate / WindowDeactivate so screenshots keep menus open!
        if etype in (QEvent.Type.ApplicationDeactivate, QEvent.Type.WindowDeactivate):
            return False

        # Only root overlay manages global click/Escape dismissal
        if self._parent_overlay is not None:
            return False

        if etype == QEvent.Type.Resize and watched is self._host_window:
            if self._anchor_widget is not None and self._anchor_widget.isVisible():
                self.position_near(
                    self._anchor_widget,
                    prefer_above=self._last_prefer_above,
                    offset_y=self._last_offset_y,
                    position_anchor=self._position_widget,
                )
            else:
                self.dismiss_tree()
            return False

        if etype == QEvent.Type.KeyPress and isinstance(event, QKeyEvent):
            if event.key() == Qt.Key.Key_Escape:
                self.dismiss_tree()
                return True

        if etype in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick) and isinstance(
            event, QMouseEvent
        ):
            global_pt = event.globalPosition().toPoint()
            hit = _widget_at_global(global_pt)
            if self._contains_widget_in_tree(hit) or self._contains_global_point_in_tree(global_pt):
                return False
            # Also tolerate Qt dispatching to child window coordinates directly
            if isinstance(watched, QWidget) and self._contains_widget_in_tree(watched):
                return False
            if self._anchor_widget is not None and (
                _is_same_or_descendant(hit, self._anchor_widget)
                or (isinstance(watched, QWidget) and _is_same_or_descendant(watched, self._anchor_widget))
            ):
                # Toggle closed on second click; swallow press so unpaired release never reopens
                self.dismiss_tree(from_anchor_click=True)
                return True
            self.dismiss_tree(from_anchor_click=False)
            return False

        return False


class _PersistentMenuItem(QFrame):
    """Single clickable row inside a PersistentMenu."""

    def __init__(
        self,
        menu: "PersistentMenu",
        text: str,
        callback: Optional[Callable[[], None]] = None,
        icon: Optional[QIcon] = None,
        checkable: bool = False,
        checked: bool = False,
        enabled: bool = True,
        danger: bool = False,
        keep_open: bool = False,
        tooltip: str = "",
        submenu: Optional["PersistentMenu"] = None,
    ) -> None:
        super().__init__(menu._list_host)
        self._menu = menu
        self._callback = callback
        self._checkable = checkable
        self._checked = checked
        self._enabled = enabled
        self._danger = danger
        self._hovered = False
        self._kb_focused = False
        self._pressed = False
        self._keep_open = keep_open
        self._submenu = submenu

        self.setObjectName("PersistentMenuItem")
        self.setProperty("danger", "true" if danger else "false")
        self.setProperty("enabled_state", "true" if enabled else "false")
        if tooltip:
            self.setToolTip(tooltip)
        if enabled:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(7)

        self._check_lbl = QLabel(self)
        self._check_lbl.setFixedSize(14, 14)
        self._check_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if not checkable:
            self._check_lbl.hide()
        lay.addWidget(self._check_lbl, 0)

        self._icon_lbl = QLabel(self)
        self._icon_lbl.setFixedSize(16, 16)
        self._icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if icon is not None and not icon.isNull():
            self._icon_lbl.setPixmap(icon.pixmap(QSize(15, 15)))
        else:
            self._icon_lbl.hide()
        lay.addWidget(self._icon_lbl, 0)

        self._text_lbl = QLabel(text, self)
        self._text_lbl.setObjectName("PersistentMenuItemText")
        self._text_lbl.setProperty("danger", "true" if danger else "false")
        self._text_lbl.setProperty("enabled_state", "true" if enabled else "false")
        lay.addWidget(self._text_lbl, 1)

        if submenu is not None:
            chev = QLabel(self)
            chev.setFixedSize(12, 12)
            chev.setAlignment(Qt.AlignmentFlag.AlignCenter)
            chev.setPixmap(
                get_icon("chevron_right", theme_manager.palette.text_secondary, 12, self).pixmap(QSize(12, 12))
            )
            lay.addWidget(chev, 0)

        self._refresh_check_icon()

    def _refresh_check_icon(self) -> None:
        if not self._checkable:
            return
        if self._checked:
            self._check_lbl.setPixmap(
                get_icon("check", theme_manager.palette.accent, 13, self).pixmap(QSize(13, 13))
            )
        else:
            self._check_lbl.clear()

    def set_kb_focused(self, focused: bool) -> None:
        focused = bool(focused)
        if self._kb_focused == focused:
            return
        self._kb_focused = focused
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        if self._enabled and (self._hovered or self._kb_focused):
            p = theme_manager.palette
            fill = QColor(p.danger_soft if self._danger else p.accent_soft)
            radius = float(theme_manager.scaled(6, 4))
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(QRectF(self.rect()), radius, radius)
            painter.end()
        super().paintEvent(event)

    def enterEvent(self, event) -> None:  # type: ignore[override]
        if self._enabled:
            self._hovered = True
            self.update()
            if self._submenu is not None:
                self._menu._open_submenu_for_row(self, self._submenu)
            else:
                self._menu._close_children()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        if self._hovered:
            self._hovered = False
            self.update()
        super().leaveEvent(event)

    def _paint_soft_shadow(self, painter: QPainter, target: QWidget, radius: float = 10.0) -> None:
        """Draw lightweight layered soft shadow around target without CPU Gaussian blur."""
        geo = target.geometry()
        if not geo.isValid():
            return
        alphas = (18, 10, 5) if theme_manager.theme == "light" else (45, 24, 10)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        for i, alpha in enumerate(alphas):
            spread = i + 1
            rect = QRectF(
                geo.x() - spread,
                geo.y() - spread + 1.5,
                geo.width() + spread * 2,
                geo.height() + spread * 2 + 1.0,
            )
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(rect, radius + spread, radius + spread)
        painter.restore()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self._enabled:
            self._pressed = True
        event.accept()

    def trigger(self) -> None:
        if not self._enabled:
            return
        if self._submenu is not None:
            self._menu._open_submenu_for_row(self, self._submenu)
            return
        if self._checkable:
            self._checked = not self._checked
            self._refresh_check_icon()
        cb = self._callback
        if self._keep_open:
            if cb is not None:
                cb()
        else:
            self._menu.dismiss_tree(from_anchor_click=False)
            if cb is not None:
                cb()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() != Qt.MouseButton.LeftButton or not self._enabled:
            self._pressed = False
            return
        was_pressed = self._pressed
        self._pressed = False
        if was_pressed and self.rect().contains(event.position().toPoint()):
            self.trigger()
        event.accept()


class PersistentMenu(PersistentOverlay):
    """Themed, scrollable, screenshot-safe in-window menu with optional flyout submenus."""

    MAX_HEIGHT = 420

    def __init__(
        self,
        host_window: QWidget,
        anchor: Optional[QWidget] = None,
        min_width: int = 190,
        max_width: int = 380,
    ) -> None:
        super().__init__(host_window, anchor=anchor)
        self._auto_destroy_on_close = True
        self._min_width = min_width
        self._max_width = max_width
        self._active_submenu: Optional[PersistentMenu] = None
        self._nav_items: List[_PersistentMenuItem] = []
        self._focused_index: int = -1
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 4, 6, 8)
        outer.setSpacing(0)

        self._surface = QFrame(self)
        self._surface.setObjectName("PersistentMenu")

        surf_lay = QVBoxLayout(self._surface)
        surf_lay.setContentsMargins(4, 4, 4, 4)
        surf_lay.setSpacing(0)

        self._scroll = QScrollArea(self._surface)
        self._scroll.setObjectName("TransparentScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._list_host = QWidget(self._scroll)
        self._list_host.setObjectName("TransparentHost")
        self._list_layout = QVBoxLayout(self._list_host)
        self._list_layout.setContentsMargins(1, 1, 1, 1)
        self._list_layout.setSpacing(2)
        self._scroll.setWidget(self._list_host)
        surf_lay.addWidget(self._scroll)
        outer.addWidget(self._surface)

    def add_item(
        self,
        text: str,
        callback: Optional[Callable[[], None]] = None,
        icon: Optional[QIcon] = None,
        checkable: bool = False,
        checked: bool = False,
        enabled: bool = True,
        danger: bool = False,
        keep_open: bool = False,
        tooltip: str = "",
    ) -> _PersistentMenuItem:
        row = _PersistentMenuItem(
            self,
            text=text,
            callback=callback,
            icon=icon,
            checkable=checkable,
            checked=checked,
            enabled=enabled,
            danger=danger,
            keep_open=keep_open,
            tooltip=tooltip,
        )
        self._list_layout.addWidget(row)
        if enabled:
            self._nav_items.append(row)
        return row

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        self._paint_soft_shadow(painter, self._surface, radius=float(theme_manager.scaled(10, 6)))
        painter.end()
        super().paintEvent(event)

    def _set_focused_index(self, idx: int) -> None:
        if not self._nav_items:
            return
        if 0 <= self._focused_index < len(self._nav_items):
            self._nav_items[self._focused_index].set_kb_focused(False)
        self._focused_index = idx
        cur = self._nav_items[idx]
        cur.set_kb_focused(True)
        self._scroll.ensureWidgetVisible(cur)

    def eventFilter(self, watched, event) -> bool:  # type: ignore[override]
        if (
            self.isVisible()
            and not self._is_closing
            and self._parent_overlay is None
            and event.type() == QEvent.Type.KeyPress
            and isinstance(event, QKeyEvent)
        ):
            mods = event.modifiers()
            if not (mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)):
                key = event.key()
                if key == Qt.Key.Key_Down and self._nav_items:
                    nxt = (self._focused_index + 1) % len(self._nav_items)
                    self._set_focused_index(nxt)
                    return True
                if key == Qt.Key.Key_Up and self._nav_items:
                    nxt = (
                        (self._focused_index - 1) % len(self._nav_items)
                        if self._focused_index >= 0
                        else len(self._nav_items) - 1
                    )
                    self._set_focused_index(nxt)
                    return True
                if (
                    key in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                    and 0 <= self._focused_index < len(self._nav_items)
                ):
                    self._nav_items[self._focused_index].trigger()
                    return True
        return super().eventFilter(watched, event)

    def add_section(self, title: str) -> QLabel:
        lbl = QLabel(title, self._list_host)
        lbl.setObjectName("PersistentMenuSection")
        self._list_layout.addWidget(lbl)
        return lbl

    def add_separator(self) -> QFrame:
        line = QFrame(self._list_host)
        line.setObjectName("PersistentMenuDivider")
        line.setFixedHeight(1)
        self._list_layout.addWidget(line)
        return line

    def add_submenu(self, title: str, icon: Optional[QIcon] = None) -> "PersistentMenu":
        sub = PersistentMenu(self._host_window, anchor=None, min_width=165, max_width=280)
        sub._auto_destroy_on_close = False
        sub.hide()
        self.attach_child_overlay(sub)
        row = _PersistentMenuItem(self, text=title, icon=icon, submenu=sub)
        self._list_layout.addWidget(row)
        return sub

    def _open_submenu_for_row(self, row: _PersistentMenuItem, submenu: "PersistentMenu") -> None:
        if self._active_submenu is submenu and submenu.isVisible():
            return
        if self._active_submenu is not None and self._active_submenu is not submenu:
            self._active_submenu.hide()
        self._active_submenu = submenu
        submenu._prepare_geometry()
        submenu.position_beside_row(row)

    def _close_children(self) -> None:
        for child in list(self._child_overlays):
            if _is_overlay_alive(child):
                child._unregister_overlay()
                child.hide()
        self._active_submenu = None

    def dismiss(self, from_anchor_click: bool = False) -> None:
        for child in list(self._child_overlays):
            if _is_overlay_alive(child):
                child._auto_destroy_on_close = True
                child.dismiss(from_anchor_click=False)
        self._child_overlays.clear()
        self._active_submenu = None
        super().dismiss(from_anchor_click=from_anchor_click)

    def _prepare_geometry(self) -> None:
        self._list_layout.activate()
        self._list_host.adjustSize()
        natural_w = max(self._min_width, min(self._max_width, self._list_host.sizeHint().width() + 24))
        natural_h = self._list_host.sizeHint().height() + 12
        clamped_h = min(self.MAX_HEIGHT, max(40, natural_h))
        self._surface.setFixedWidth(natural_w)
        self._surface.setFixedHeight(clamped_h)
        self.adjustSize()

    @classmethod
    def toggle_for(
        cls,
        anchor: QWidget,
        populate_fn: Callable[["PersistentMenu"], None],
        prefer_above: bool = False,
        min_width: int = 190,
        max_width: int = 380,
        offset_y: int = 4,
        position_anchor: Optional[QWidget] = None,
        select_first: bool = False,
    ) -> Optional["PersistentMenu"]:
        _prune_dead_overlays()
        # If menu is already open for this anchor, close cleanly!
        for ov in list(_ACTIVE_OVERLAYS):
            if _is_overlay_alive(ov) and ov.isVisible() and ov._anchor_widget is anchor:
                ov.dismiss_tree(from_anchor_click=True)
                return None

        cls.close_all()
        host = anchor.window()
        menu = cls(host, anchor=anchor, min_width=min_width, max_width=max_width)
        populate_fn(menu)
        menu._prepare_geometry()
        menu.position_near(
            anchor,
            prefer_above=prefer_above,
            offset_y=offset_y,
            position_anchor=position_anchor,
        )
        if select_first and menu._nav_items:
            menu._set_focused_index(0)
        return menu

    @classmethod
    def show_at(
        cls,
        context_widget: QWidget,
        global_pos: QPoint,
        populate_fn: Callable[["PersistentMenu"], None],
        min_width: int = 180,
        max_width: int = 320,
    ) -> "PersistentMenu":
        cls.close_all()
        host = context_widget.window()
        menu = cls(host, anchor=None, min_width=min_width, max_width=max_width)
        populate_fn(menu)
        menu._prepare_geometry()
        menu.position_at_global(global_pos)
        return menu


class StyledDropdownButton(QPushButton):
    """In-window screenshot-safe dropdown replacing QComboBox inside frameless dialogs.

    Avoids the Win32 Qt.Popup / WA_TranslucentBackground transparent-dropdown glitch
    by rendering options inside a child PersistentMenu frame.
    """

    currentIndexChanged = Signal(int)

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        placeholder: str = "",
        prefer_above: bool = False,
        min_menu_width: int = 180,
        icon_size: int = 16,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("StyledDropdownBtn")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setProperty("menuOpen", "false")
        self._items: List[Tuple[str, Any, Optional[QIcon]]] = []
        self._current_index: int = -1
        self._placeholder = placeholder
        self._prefer_above = prefer_above
        self._min_menu_width = min_menu_width
        self._icon_size = icon_size

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 4, 8, 4)
        lay.setSpacing(6)

        self._lead_icon_lbl = QLabel(self)
        self._lead_icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lead_icon_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._lead_icon_lbl.hide()
        lay.addWidget(self._lead_icon_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        self._text_lbl = QLabel(self)
        self._text_lbl.setObjectName("StyledDropdownText")
        self._text_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._text_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay.addWidget(self._text_lbl, 1, Qt.AlignmentFlag.AlignVCenter)

        self._chevron_lbl = QLabel(self)
        self._chevron_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._chevron_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay.addWidget(self._chevron_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        self.clicked.connect(self._on_clicked)
        theme_manager.theme_changed.connect(self._refresh_visuals)
        theme_manager.scale_changed.connect(self._refresh_visuals)
        self._refresh_visuals()

    def sizeHint(self) -> QSize:  # type: ignore[override]
        s = theme_manager.scaled
        fm = self.fontMetrics()
        max_w = fm.horizontalAdvance(self._placeholder) if self._placeholder else 80
        for txt, _data, ic in self._items:
            w = fm.horizontalAdvance(txt) + (self._icon_size + 6 if ic and not ic.isNull() else 0)
            if w > max_w:
                max_w = w
        return QSize(max(s(110, 88), min(s(360, 260), max_w + s(46, 36))), s(31, 26))

    def minimumSizeHint(self) -> QSize:  # type: ignore[override]
        s = theme_manager.scaled
        return QSize(s(88, 72), s(29, 25))

    def set_placeholder(self, text: str) -> None:
        self._placeholder = text
        self._refresh_visuals()

    def clear(self) -> None:
        self._items.clear()
        self._current_index = -1
        self._refresh_visuals()

    def addItem(self, text: str, userData: Any = None, icon: Optional[QIcon] = None) -> None:
        self._items.append((str(text), userData, icon))
        if self._current_index == -1:
            self._current_index = 0
        self._refresh_visuals()

    def count(self) -> int:
        return len(self._items)

    def currentIndex(self) -> int:
        return self._current_index

    def currentData(self) -> Any:
        if 0 <= self._current_index < len(self._items):
            return self._items[self._current_index][1]
        return None

    def currentText(self) -> str:
        if 0 <= self._current_index < len(self._items):
            return self._items[self._current_index][0]
        return ""

    def itemData(self, index: int) -> Any:
        if 0 <= index < len(self._items):
            return self._items[index][1]
        return None

    def itemText(self, index: int) -> str:
        if 0 <= index < len(self._items):
            return self._items[index][0]
        return ""

    def setItemText(self, index: int, text: str) -> None:
        if 0 <= index < len(self._items):
            _old, data, icon = self._items[index]
            self._items[index] = (str(text), data, icon)
            if index == self._current_index:
                self._refresh_visuals()

    def findData(self, value: Any) -> int:
        for idx, (_t, data, _ic) in enumerate(self._items):
            if data == value:
                return idx
        return -1

    def setCurrentIndex(self, index: int) -> None:
        if not self._items:
            changed = self._current_index != -1
            self._current_index = -1
            self._refresh_visuals()
            if changed and not self.signalsBlocked():
                self.currentIndexChanged.emit(-1)
            return
        if index < 0 or index >= len(self._items):
            return
        changed = self._current_index != index
        self._current_index = index
        self._refresh_visuals()
        if changed and not self.signalsBlocked():
            self.currentIndexChanged.emit(index)

    def _set_menu_open(self, is_open: bool) -> None:
        val = "true" if is_open else "false"
        if self.property("menuOpen") != val:
            self.setProperty("menuOpen", val)
            self.style().unpolish(self)
            self.style().polish(self)

    def _refresh_visuals(self, *_: object) -> None:
        try:
            p = theme_manager.palette
            s = theme_manager.scaled
            ic_sz = s(13, 11)
            self._chevron_lbl.setFixedSize(ic_sz, ic_sz)
            self._chevron_lbl.setPixmap(
                get_icon("chevron_down", p.text_secondary, ic_sz, self).pixmap(QSize(ic_sz, ic_sz))
            )

            lead_sz = s(self._icon_size, 14)
            if 0 <= self._current_index < len(self._items):
                raw_txt, _data, icon = self._items[self._current_index]
                self._text_lbl.setStyleSheet(f"color: {p.text_primary}; background: transparent;")
                if icon is not None and not icon.isNull():
                    self._lead_icon_lbl.setFixedSize(lead_sz, lead_sz)
                    self._lead_icon_lbl.setPixmap(icon.pixmap(QSize(lead_sz, lead_sz)))
                    self._lead_icon_lbl.show()
                else:
                    self._lead_icon_lbl.clear()
                    self._lead_icon_lbl.hide()
            else:
                raw_txt = self._placeholder
                self._text_lbl.setStyleSheet(f"color: {p.text_muted}; background: transparent;")
                self._lead_icon_lbl.clear()
                self._lead_icon_lbl.hide()

            avail = max(40, self._text_lbl.width() or (self.width() - s(46, 36)))
            elided = self._text_lbl.fontMetrics().elidedText(
                raw_txt, Qt.TextElideMode.ElideRight, avail
            )
            self._text_lbl.setText(elided)
            self.setToolTip(raw_txt)
        except RuntimeError:
            pass

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._refresh_visuals()

    def _on_clicked(self) -> None:
        if not self._items:
            return
        self.open_menu()

    def open_menu(self) -> Optional[PersistentMenu]:
        if not self._items:
            return None

        def _populate(menu: PersistentMenu) -> None:
            for idx, (txt, _data, icon) in enumerate(self._items):
                menu.add_item(
                    txt,
                    callback=lambda i=idx: self.setCurrentIndex(i),
                    icon=icon,
                    checkable=True,
                    checked=(idx == self._current_index),
                )

        min_w = max(self._min_menu_width, self.width())
        max_w = max(min_w + 60, 380)
        menu = PersistentMenu.toggle_for(
            self,
            _populate,
            prefer_above=self._prefer_above,
            min_width=min_w,
            max_width=max_w,
            offset_y=4,
        )
        if menu is not None:
            self._set_menu_open(True)
            menu._on_dismiss_cb = lambda: self._set_menu_open(False)
        else:
            self._set_menu_open(False)
        return menu

    def deleteLater(self) -> None:  # type: ignore[override]
        try:
            theme_manager.theme_changed.disconnect(self._refresh_visuals)
        except (RuntimeError, TypeError):
            pass
        try:
            theme_manager.scale_changed.disconnect(self._refresh_visuals)
        except (RuntimeError, TypeError):
            pass
        super().deleteLater()
