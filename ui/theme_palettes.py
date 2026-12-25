"""Themes (Warm Paper Light / Soft Gray Dark), 12 Morandi character colors, and QSS."""

from __future__ import annotations

from dataclasses import dataclass
import sys
from typing import Dict, Tuple

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QGuiApplication

THEME_MODES = ("auto", "light", "dark")


def detect_system_theme() -> str:
    """Detect OS light/dark preference on Windows (registry) or Qt colorScheme."""
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            ) as key:
                val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
                return "light" if int(val) else "dark"
        except OSError:
            pass
    try:
        hints = QGuiApplication.styleHints()
        if hasattr(hints, "colorScheme") and hints.colorScheme() == Qt.ColorScheme.Dark:
            return "dark"
    except Exception:
        pass
    return "light"

CHARACTER_COLORS: Tuple[Tuple[str, str], ...] = (
    ("coral", "#E07A7A"),
    ("haze_blue", "#6B9AC4"),
    ("sage", "#73A580"),
    ("amber", "#D99B52"),
    ("lavender", "#9B89C9"),
    ("teal", "#5AA9A4"),
    ("peach", "#E59876"),
    ("dusty_rose", "#C97A9B"),
    ("indigo", "#6884B5"),
    ("olive_gold", "#B5A65B"),
    ("warm_brown", "#A88267"),
    ("mauve_gray", "#8B85A6"),
)

_CHARACTER_COLOR_MAP: Dict[str, str] = dict(CHARACTER_COLORS)


def get_character_color(color_key: str) -> str:
    return _CHARACTER_COLOR_MAP.get(color_key, "#E07A7A")


def next_color_key(index: int) -> str:
    return CHARACTER_COLORS[index % len(CHARACTER_COLORS)][0]


@dataclass(frozen=True)
class ThemePalette:
    name: str
    window_bg: str
    canvas_bg: str
    sidebar_bg: str
    topbar_bg: str
    divider: str
    surface_bg: str
    surface_hover: str
    surface_active: str
    surface_border: str
    dialogue_bg: str
    dialogue_border: str
    action_bg: str
    action_border: str
    action_bar: str
    action_text: str
    camera_bg: str
    camera_border: str
    camera_bar: str
    camera_tag_bg: str
    camera_tag_text: str
    camera_text: str
    comp_bg: str
    comp_border: str
    comp_bar: str
    comp_tag_bg: str
    comp_tag_text: str
    comp_text: str
    scene_line: str
    scene_pill_bg: str
    scene_pill_text: str
    scene_card_bg: str
    scene_card_header_bg: str
    scene_card_border: str
    dialogue_in_scene_bg: str
    text_primary: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_soft: str
    danger: str
    danger_soft: str
    scrollbar: str
    scrollbar_hover: str
    drop_bg: str
    drop_border: str
    input_bg: str
    input_border: str
    input_focus: str
    shadow_border: str


LIGHT_PALETTE = ThemePalette(
    name="light",
    window_bg="#F6F5F0",
    canvas_bg="#F6F5F0",
    sidebar_bg="#EEEDE6",
    topbar_bg="#F2F1EB",
    divider="#E2E0D8",
    surface_bg="#FFFFFF",
    surface_hover="#EAE8DF",
    surface_active="#E1DED3",
    surface_border="#E2E0D8",
    dialogue_bg="#FFFFFF",
    dialogue_border="#E6E4DC",
    action_bg="#ECEAE3",
    action_border="#E3E0D7",
    action_bar="#B8B3A8",
    action_text="#57534E",
    camera_bg="#ECF1F8",
    camera_border="#D6E1F0",
    camera_bar="#5B8DEF",
    camera_tag_bg="#DCE8FA",
    camera_tag_text="#2563EB",
    camera_text="#334155",
    comp_bg="#EAF4F0",
    comp_border="#CCE3DA",
    comp_bar="#3A9B7E",
    comp_tag_bg="#D7EDE5",
    comp_tag_text="#1D6F57",
    comp_text="#2B403A",
    scene_line="#D6D3CB",
    scene_pill_bg="#292524",
    scene_pill_text="#FAF9F6",
    scene_card_bg="#FFFFFF",
    scene_card_header_bg="#EFECE3",
    scene_card_border="#D5D0C5",
    dialogue_in_scene_bg="#F9F8F4",
    text_primary="#1C1917",
    text_secondary="#78716C",
    text_muted="#A8A29E",
    accent="#4F6FA8",
    accent_hover="#3F5D93",
    accent_soft="#E6EDF8",
    danger="#C84B4B",
    danger_soft="#FBEAEA",
    scrollbar="rgba(28, 25, 23, 0.22)",
    scrollbar_hover="rgba(28, 25, 23, 0.38)",
    drop_bg="#E8F0FA",
    drop_border="#5B8DEF",
    input_bg="#FFFFFF",
    input_border="#DBD8CE",
    input_focus="#6B9AC4",
    shadow_border="#DFDDD5",
)

DARK_PALETTE = ThemePalette(
    name="dark",
    window_bg="#17171A",
    canvas_bg="#17171A",
    sidebar_bg="#1D1D21",
    topbar_bg="#1B1B1F",
    divider="#2A2A30",
    surface_bg="#232328",
    surface_hover="#2A2A31",
    surface_active="#34343D",
    surface_border="#303038",
    dialogue_bg="#232328",
    dialogue_border="#303038",
    action_bg="#1C1C20",
    action_border="#28282E",
    action_bar="#52525B",
    action_text="#A1A1AA",
    camera_bg="#1C2330",
    camera_border="#2A364B",
    camera_bar="#60A5FA",
    camera_tag_bg="#24344D",
    camera_tag_text="#93C5FD",
    camera_text="#CBD5E1",
    comp_bg="#182522",
    comp_border="#263D37",
    comp_bar="#4CC3A1",
    comp_tag_bg="#1F3831",
    comp_tag_text="#82DEC2",
    comp_text="#CBE0D9",
    scene_line="#33333C",
    scene_pill_bg="#E4E4E7",
    scene_pill_text="#18181B",
    scene_card_bg="#1F1F25",
    scene_card_header_bg="#282832",
    scene_card_border="#363643",
    dialogue_in_scene_bg="#26262F",
    text_primary="#E4E4E7",
    text_secondary="#71717A",
    text_muted="#52525B",
    accent="#60A5FA",
    accent_hover="#7BB6FC",
    accent_soft="#24344D",
    danger="#EF6B6B",
    danger_soft="#3A2326",
    scrollbar="rgba(228, 228, 231, 0.22)",
    scrollbar_hover="rgba(228, 228, 231, 0.38)",
    drop_bg="#1D283A",
    drop_border="#60A5FA",
    input_bg="#232328",
    input_border="#35353E",
    input_focus="#60A5FA",
    shadow_border="#2A2A31",
)

PALETTES: Dict[str, ThemePalette] = {
    "light": LIGHT_PALETTE,
    "dark": DARK_PALETTE,
}


MIN_UI_SCALE = 0.80
MAX_UI_SCALE = 1.60

