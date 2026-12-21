"""Interactive icon button with unmistakable hover, pressed, and active states."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QToolButton, QWidget

from ui.icons import get_icon
from ui.theme import theme_manager


class HoverIconButton(QToolButton):
    """Icon button that shifts both QSS surface fill/border and SVG icon color on hover."""

    def __init__(
        self,
        icon_name: str,
        size: int = 15,
        normal_color_attr: str = "text_secondary",
        hover_color_attr: str = "accent",
        active_color_attr: str = "accent",
        danger: bool = False,
        parent: Optional[QWidget] = None,
        object_name: str = "HoverIconBtn",
    ) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._base_icon_size = size
        self._icon_size = max(10, theme_manager.scaled(size, 10))
        self._normal_color_attr = normal_color_attr
        self._hover_color_attr = "danger" if danger else hover_color_attr
        self._active_color_attr = active_color_attr
        self._danger = danger
        self._hovered = False
        self._pressed = False
        self._active = False

        self.setObjectName(object_name)
        self.setProperty("danger", "true" if danger else "false")
        self.setProperty("hovered", "false")
        self.setProperty("active", "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setIconSize(QSize(self._icon_size, self._icon_size))
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

        self.refresh_icon()
        theme_manager.theme_changed.connect(self.refresh_icon)
        theme_manager.scale_changed.connect(self.refresh_icon)

    def set_icon_name(self, name: str) -> None:
        self._icon_name = name
        self.refresh_icon()

    def set_active_state(self, active: bool) -> None:
        active = bool(active)
        if self._active == active:
            return
        self._active = active
        self.setProperty("active", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self.refresh_icon()

    def refresh_icon(self, *_: object) -> None:
        try:
            p = theme_manager.palette
            cur_size = max(10, theme_manager.scaled(self._base_icon_size, 10))
            if cur_size != self._icon_size:
                self._icon_size = cur_size
                self.setIconSize(QSize(cur_size, cur_size))
            if self._hovered or self._pressed:
                color = getattr(p, self._hover_color_attr, p.accent)
            elif self._active:
                color = getattr(p, self._active_color_attr, p.accent)
            else:
                color = getattr(p, self._normal_color_attr, p.text_secondary)
            self.setIcon(get_icon(self._icon_name, color, self._icon_size, self))
        except RuntimeError:
            pass

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self._hovered = True
        self.setProperty("hovered", "true")
        self.style().unpolish(self)
        self.style().polish(self)
        self.refresh_icon()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hovered = False
        self._pressed = False
        self.setProperty("hovered", "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self.refresh_icon()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        self._pressed = True
        self.refresh_icon()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        self._pressed = False
        self.refresh_icon()
        super().mouseReleaseEvent(event)

    def dispose(self) -> None:
        try:
            theme_manager.theme_changed.disconnect(self.refresh_icon)
        except (RuntimeError, TypeError):
            pass
        try:
            theme_manager.scale_changed.disconnect(self.refresh_icon)
        except (RuntimeError, TypeError):
            pass
