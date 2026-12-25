"""Themes (Warm Paper Light / Soft Gray Dark), palettes, QSS facade, and ThemeManager."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from ui.theme_palettes import (
    CHARACTER_COLORS,
    DARK_PALETTE,
    LIGHT_PALETTE,
    MAX_UI_SCALE,
    MIN_UI_SCALE,
    PALETTES,
    THEME_MODES,
    ThemePalette,
    detect_system_theme,
    get_character_color,
    next_color_key,
)
from ui.theme_qss_core import build_core_base_qss, build_core_tail_qss
from ui.theme_qss_panels import build_panels_qss

__all__ = [
    "CHARACTER_COLORS",
    "DARK_PALETTE",
    "LIGHT_PALETTE",
    "MAX_UI_SCALE",
    "MIN_UI_SCALE",
    "PALETTES",
    "THEME_MODES",
    "ThemeManager",
    "ThemePalette",
    "build_stylesheet",
    "detect_system_theme",
    "get_character_color",
    "next_color_key",
    "theme_manager",
]


def build_stylesheet(theme_name: str, scale: float = 1.0) -> str:
    p = PALETTES.get(theme_name, LIGHT_PALETTE)
    clamped = round(max(MIN_UI_SCALE, min(MAX_UI_SCALE, float(scale))), 2)

    def s(px: float, minimum: int = 1) -> int:
        return max(minimum, int(round(px * clamped)))

    def sf(px: float, minimum: float = 9.0) -> str:
        val = max(minimum, round(px * clamped, 1))
        return f"{val:g}px"

    # Guaranteed circular slider handle at every scale (radius == outer_size / 2)
    handle_inner = max(10, (s(10, 10) // 2) * 2)
    handle_outer = handle_inner + 4  # 2px border on each side
    handle_radius = handle_outer // 2
    handle_margin = -(handle_outer - 4) // 2
    slider_min_h = max(18, handle_outer + 4)
    is_dark = p.name == "dark"

    return (
        build_core_base_qss(
            p, s, sf, is_dark, handle_inner, handle_outer, handle_radius, handle_margin, slider_min_h
        )
        + build_panels_qss(
            p, s, sf, is_dark, handle_inner, handle_outer, handle_radius, handle_margin, slider_min_h
        )
        + build_core_tail_qss(p, s, sf, is_dark)
    )


class ThemeManager(QObject):
    """Global theme & UI scale manager emitting signals on live switch."""

    theme_changed = Signal(str)
    scale_changed = Signal(float)

    def __init__(self, initial_theme: str = "auto", initial_scale: float = 1.0) -> None:
        super().__init__()
        self._mode = initial_theme if initial_theme in THEME_MODES else "auto"
        self._theme = detect_system_theme() if self._mode == "auto" else self._mode
        self._scale = round(max(MIN_UI_SCALE, min(MAX_UI_SCALE, float(initial_scale))), 2)

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def theme(self) -> str:
        return self._theme

    @property
    def scale(self) -> float:
        return self._scale

    def scaled(self, px: float, minimum: int = 1) -> int:
        return max(minimum, int(round(px * self._scale)))

    @property
    def palette(self) -> ThemePalette:
        return PALETTES.get(self._theme, LIGHT_PALETTE)

    def set_theme(self, theme_name: str) -> None:
        mode = theme_name if theme_name in THEME_MODES else "auto"
        resolved = detect_system_theme() if mode == "auto" else mode
        if mode == self._mode and resolved == self._theme:
            return
        self._mode = mode
        self._theme = resolved
        self.theme_changed.emit(self._theme)

    def refresh_system_theme(self) -> None:
        if self._mode != "auto":
            return
        resolved = detect_system_theme()
        if resolved != self._theme:
            self._theme = resolved
            self.theme_changed.emit(self._theme)

    def toggle_theme(self) -> str:
        next_theme = "dark" if self._theme == "light" else "light"
        self.set_theme(next_theme)
        return next_theme

    def set_scale(self, value: float) -> None:
        clamped = round(max(MIN_UI_SCALE, min(MAX_UI_SCALE, float(value))), 2)
        if abs(clamped - self._scale) < 0.005:
            return
        self._scale = clamped
        self.scale_changed.emit(self._scale)

    def stylesheet(self) -> str:
        return build_stylesheet(self._theme, self._scale)


theme_manager = ThemeManager("light", 1.0)
