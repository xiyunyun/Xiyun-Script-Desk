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
    fp_copied_bg = "#1D352B" if is_dark else "#E6F5EE"
    fp_copied_border = "#2E8B63" if is_dark else "#6EC19A"
    fp_copied_fg = "#6BE0AB" if is_dark else "#1F7A52"
    user_bubble_bg = "#1E324C" if is_dark else "#E6F0FD"
    user_bubble_border = "#35547D" if is_dark else "#C2D7F5"
    ref_pill_bg = "#182D29" if is_dark else "#ECF7F3"
    ref_pill_border = "#2D5E52" if is_dark else "#A7D7C7"
    ref_pill_fg = "#7EDBC0" if is_dark else "#1B6B55"
    ref_badge_bg = "#2A6F5E" if is_dark else "#1F7A62"
    user_quote_bg = "rgba(255, 255, 255, 0.06)" if is_dark else "rgba(0, 0, 0, 0.05)"

    return f"""
    * {{
        outline: none;
    }}
    QMainWindow, QDialog {{
        background-color: {p.window_bg};
        color: {p.text_primary};
    }}
    QWidget {{
        color: {p.text_primary};
    }}
    QLabel {{
        background: transparent;
    }}
    QSplitter::handle {{
        background-color: {p.divider};
    }}
    QSplitter::handle:horizontal {{
        width: 1px;
    }}
    QSplitter::handle:hover {{
        background-color: {p.accent};
    }}

    /* Unified Frameless Dialog Surface */
    #DialogBody, #TransparentHost, #TransparentScroll {{
        background-color: transparent;
        border: none;
    }}
    #DialogSurface {{
        background-color: {p.window_bg};
        border: 1px solid {p.divider};
        border-radius: {s(12, 6)}px;
    }}
    #DialogHeader {{
        background-color: transparent;
        border-bottom: 1px solid {p.divider};
    }}
    #DialogTitle {{
        font-size: {sf(13.5)};
        font-weight: 700;
        color: {p.text_primary};
    }}
    #DialogCloseBtn {{
        background-color: transparent;
        border: none;
        border-radius: {s(6, 4)}px;
        padding: {s(5)}px;
    }}
    #DialogCloseBtn:hover {{
        background-color: #E81123;
    }}
    QPushButton#DangerButton {{
        background-color: {p.danger};
        border: 1px solid {p.danger};
        color: #FFFFFF;
        font-weight: 600;
    }}
    QPushButton#DangerButton:hover {{
        background-color: #B43E3E;
        border-color: #B43E3E;
    }}

    /* Project Switcher Button & Rich Preview Popup */
    #ProjectSwitcherBtn {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(7, 4)}px;
        padding: {s(4)}px {s(10)}px;
        color: {p.text_primary};
        font-size: {sf(12.5)};
        font-weight: 600;
        text-align: left;
    }}
    #ProjectSwitcherBtn:hover {{
        background-color: {p.surface_hover};
        border-color: {p.accent};
    }}
    #ProjectSwitcherPopup {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(12, 6)}px;
    }}
    #ProjectPreviewCard {{
        background-color: {p.window_bg};
        border: 1px solid {p.divider};
        border-radius: {s(9, 5)}px;
    }}
    #ProjectPreviewCard:hover {{
        background-color: {p.surface_hover};
        border-color: {p.accent};
    }}
    #ProjectPreviewCard[active="true"] {{
        background-color: {p.accent_soft};
        border: 1.5px solid {p.accent};
    }}

    /* HoverIconButton (unmistakable interactive feedback) */
    #HoverIconBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: {s(5, 3)}px;
        padding: {s(3)}px;
    }}
    #HoverIconBtn:hover {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
    }}
    #HoverIconBtn[danger="true"]:hover {{
        background-color: {p.danger_soft};
        border-color: {p.danger};
    }}
    #HoverIconBtn[active="true"] {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
    }}
    #FloatingScrollBtn {{
        background-color: {p.surface_bg};
        border: 1px solid {p.surface_border};
        border-radius: {s(17, 14)}px;
        padding: 0px;
    }}
    #FloatingScrollBtn:hover {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
    }}
    #FloatingScrollBtn:pressed {{
        background-color: {p.surface_active};
    }}
    #FloatingNavDivider {{
        background-color: {p.divider};
        border: none;
    }}
    #SceneJumpPopup {{
        background-color: {p.surface_bg};
        border: 1px solid {p.shadow_border};
        border-radius: {s(12, 8)}px;
    }}
    QLineEdit#SceneJumpSearch {{
        background-color: {p.input_bg};
        border: 1px solid {p.input_border};
        border-radius: {s(7, 4)}px;
        padding: {s(4, 3)}px {s(8, 5)}px;
        font-size: {sf(11.5)};
        color: {p.text_primary};
    }}
    QLineEdit#SceneJumpSearch:focus {{
        border-color: {p.accent};
    }}
    QToolButton#SceneJumpToggleBtn {{
        background-color: {p.window_bg};
        border: 1px solid {p.divider};
        border-radius: {s(6, 4)}px;
        padding: {s(2, 2)}px {s(7, 5)}px;
        font-size: {sf(11)};
        font-weight: 600;
        color: {p.text_secondary};
    }}
    QToolButton#SceneJumpToggleBtn:hover {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
        color: {p.accent};
    }}
    #SceneJumpRow {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: {s(7, 4)}px;
    }}
    #SceneJumpRow:hover {{
        background-color: {p.surface_hover};
        border-color: {p.divider};
    }}
    #SceneJumpRow[active="true"] {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
    }}
    #SceneJumpCode {{
        background-color: {p.scene_pill_bg};
        color: {p.scene_pill_text};
        border-radius: {s(5, 3)}px;
        padding: {s(1, 1)}px {s(6, 4)}px;
        font-size: {sf(10.5, 9)};
        font-weight: 700;
    }}
    #SceneJumpTitle {{
        font-size: {sf(12)};
        font-weight: 600;
        color: {p.text_primary};
    }}
    #SceneJumpMeta {{
        font-size: {sf(10.5, 9)};
        color: {p.text_muted};
    }}
    #SceneJumpCollapsedTag {{
        background-color: {p.surface_hover};
        color: {p.text_muted};
        border: 1px solid {p.divider};
        border-radius: {s(4, 3)}px;
        padding: 0px {s(4, 3)}px;
        font-size: {sf(9.5, 8.5)};
        font-weight: 600;
    }}
    #DupOptionCard {{
        background-color: {p.window_bg};
        border: 1.5px solid {p.divider};
        border-radius: {s(9, 5)}px;
    }}
    #DupOptionCard:hover {{
        border-color: {p.accent};
        background-color: {p.surface_hover};
    }}
    #DupOptionCard[selected="true"] {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
    }}

    /* Asset Reference Thumbnail Strip */
    #AssetStrip {{
        background: transparent;
        border-bottom: 1px solid {p.divider};
        padding-bottom: {s(6)}px;
    }}
    #AssetThumbCard {{
        background-color: {p.surface_bg};
        border: 1.5px solid {p.divider};
        border-radius: {s(9, 5)}px;
    }}
    #AssetThumbCard:hover {{
        border-color: {p.accent};
        background-color: {p.accent_soft};
    }}
    #AssetAddBtn {{
        background-color: transparent;
        border: 1.5px dashed {p.divider};
        border-radius: {s(9, 5)}px;
    }}
    #AssetAddBtn:hover {{
        border-color: {p.accent};
        background-color: {p.accent_soft};
    }}
    #AssetStripEmpty {{
        color: {p.text_muted};
        font-size: {sf(11.5)};
        padding-left: {s(4)}px;
    }}

    /* Frameless Window Root Frame & Controls */
    #MainWindowRoot {{
        background-color: {p.window_bg};
        border: 1px solid {p.divider};
    }}
    #MainWindowRoot[maximized="true"] {{
        border: none;
    }}
    #AppBrandLabel {{
        font-size: {sf(12)};
        font-weight: 700;
        color: {p.text_secondary};
        padding: 0 {s(4)}px 0 {s(2)}px;
    }}
    #TopBarDivider {{
        background-color: {p.divider};
        border: none;
    }}
    #TopBar QToolButton#WinCtrlBtn {{
        background-color: transparent;
        border: none;
        border-radius: {s(6, 4)}px;
        padding: {s(6)}px {s(9)}px;
    }}
    #TopBar QToolButton#WinCtrlBtn:hover {{
        background-color: {p.surface_hover};
        border: none;
    }}
    #TopBar QToolButton#WinCtrlBtn:pressed {{
        background-color: {p.surface_active};
    }}
    #TopBar QToolButton#WinCloseBtn {{
        background-color: transparent;
        border: none;
        border-radius: {s(6, 4)}px;
        padding: {s(6)}px {s(9)}px;
    }}
    #TopBar QToolButton#WinCloseBtn:hover {{
        background-color: #E81123;
        border: none;
    }}
    #TopBar QToolButton#WinCloseBtn:pressed {{
        background-color: #C50F1F;
    }}

    /* Floating Popups (@ Mention / / Command) */
    #FloatingPopup {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(10, 6)}px;
    }}
    #PopupHeader {{
        color: {p.text_muted};
        font-size: {sf(11)};
        font-weight: 600;
        padding: {s(6)}px {s(10)}px {s(4)}px {s(10)}px;
        border-bottom: 1px solid {p.divider};
    }}
    #PopupItem {{
        background-color: transparent;
        border: none;
        border-radius: {s(7, 4)}px;
    }}
    #PopupItem:hover {{
        background-color: {p.surface_hover};
    }}
    #PopupItem[selected="true"] {{
        background-color: {p.accent_soft};
    }}
    #PopupEmptyLabel {{
        color: {p.text_muted};
        font-size: {sf(12)};
        padding: {s(14)}px {s(12)}px;
    }}

    /* Top Bar */
    #TopBar {{
        background-color: {p.topbar_bg};
        border-bottom: 1px solid {p.divider};
    }}
    #TopBar QToolButton, #TopBar QPushButton {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: {s(7, 4)}px;
        padding: {s(5)}px {s(8)}px;
        color: {p.text_primary};
        font-size: {sf(12)};
    }}
    #TopBar QToolButton:hover, #TopBar QPushButton:hover {{
        background-color: {p.surface_hover};
        border-color: {p.divider};
    }}
    #TopBar QToolButton:pressed, #TopBar QPushButton:pressed {{
        background-color: {p.surface_active};
    }}
    #TopBar QToolButton:checked {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
        color: {p.accent};
    }}
    #TopBar QToolButton#LangButton {{
        border: 1px solid {p.divider};
        background-color: {p.surface_bg};
        font-weight: 600;
        padding: {s(5)}px {s(10)}px;
    }}
    #TopBar QToolButton#LangButton:hover {{
        border-color: {p.accent};
        color: {p.accent};
    }}
    #TopBar QToolButton#ExportButton {{
        background-color: {p.accent};
        border-color: {p.accent};
        color: #FFFFFF;
        font-weight: 600;
        padding: {s(5)}px {s(12)}px;
    }}
    #TopBar QToolButton#ExportButton:hover {{
        background-color: {p.accent_hover};
        border-color: {p.accent_hover};
    }}
    #TopBar QToolButton#CompDeskBtn {{
        border: 1px solid transparent;
        background-color: transparent;
        color: {p.text_muted};
        font-weight: 600;
        padding: {s(5)}px {s(10)}px;
    }}
    #TopBar QToolButton#CompDeskBtn:disabled {{
        color: {p.text_muted};
        background-color: transparent;
        border-color: transparent;
    }}
    #TopBar QToolButton#CompDeskBtn[highlighted="true"] {{
        background-color: {p.comp_bg};
        border: 1px solid {p.comp_border};
        color: {p.comp_tag_text};
    }}
    #TopBar QToolButton#CompDeskBtn[highlighted="true"]:hover {{
        border-color: {p.comp_tag_text};
        background-color: {p.comp_tag_bg};
    }}

    /* Visual Composition Desk */
    #CompDeskSurface {{
        background-color: {"#22242B" if is_dark else "#FFFFFF"};
        border: 1px solid {"rgba(255, 255, 255, 0.14)" if is_dark else "rgba(31, 35, 41, 0.18)"};
        border-radius: {s(12, 8)}px;
    }}
    #CompDeskHeader {{
        background-color: {"#1B1D24" if is_dark else "#F7F5EF"};
        border-bottom: 1px solid {p.divider};
        border-top-left-radius: {s(11, 7)}px;
        border-top-right-radius: {s(11, 7)}px;
    }}
    #CompSavedBadge {{
        background-color: {p.comp_bg};
        color: {p.comp_tag_text};
        border: 1px solid {p.comp_border};
        border-radius: {s(9, 6)}px;
        padding: {s(1)}px {s(8)}px;
        font-size: {sf(10.5)};
        font-weight: 600;
    }}
    #CompViewfinderFrame {{
        background-color: {p.canvas_bg};
        border: 1px solid {p.divider};
        border-radius: {s(10, 6)}px;
    }}
    #CompInspectorPane {{
        background-color: {p.canvas_bg};
        border: 1px solid {p.divider};
        border-radius: {s(10, 6)}px;
    }}
    #CompTabTrack {{
        background-color: {p.surface_hover};
        border: 1px solid {p.divider};
        border-radius: {s(8, 5)}px;
    }}
    QToolButton#CompTabBtn {{
        background-color: transparent;
        color: {p.text_secondary};
        border: 1px solid transparent;
        border-radius: {s(6, 4)}px;
        padding: {s(4, 3)}px {s(4, 2)}px;
        font-size: {sf(11.5)};
        font-weight: 600;
    }}
    QToolButton#CompTabBtn:hover {{
        color: {p.text_primary};
    }}
    QToolButton#CompTabBtn:checked {{
        background-color: {p.surface_bg};
        border-color: {p.comp_border};
        color: {p.comp_tag_text};
        font-weight: 700;
    }}
    #CompSegTrack {{
        background-color: {p.surface_hover};
        border: 1px solid {p.divider};
        border-radius: {s(7, 5)}px;
    }}
    QToolButton#CompTrackBtn {{
        background-color: transparent;
        color: {p.text_secondary};
        border: 1px solid transparent;
        border-radius: {s(5, 3)}px;
        padding: {s(3, 2)}px {s(5, 3)}px;
        font-size: {sf(11)};
        font-weight: 600;
    }}
    QToolButton#CompTrackBtn:hover {{
        color: {p.comp_tag_text};
    }}
    QToolButton#CompTrackBtn:checked {{
        background-color: {p.comp_tag_bg};
        border-color: {p.comp_tag_text};
        color: {p.comp_tag_text};
        font-weight: 700;
    }}
    QToolButton#CompTemplateTile {{
        background-color: {p.surface_bg};
        color: {p.text_secondary};
        border: 1px solid {p.divider};
        border-radius: {s(8, 5)}px;
        padding: {s(6, 4)}px {s(9, 6)}px;
        font-size: {sf(11.5)};
        font-weight: 600;
        text-align: left;
    }}
    QToolButton#CompTemplateTile:hover {{
        border-color: {p.comp_border};
        background-color: {p.comp_bg};
        color: {p.comp_tag_text};
    }}
    QToolButton#CompTemplateTile:checked {{
        background-color: {p.comp_bg};
        border: 1.5px solid {p.comp_tag_text};
        color: {p.comp_tag_text};
        font-weight: 700;
    }}
    QToolButton#CompPresetTile {{
        background-color: {p.surface_bg};
        color: {p.text_secondary};
        border: 1px solid {p.divider};
        border-radius: {s(7, 5)}px;
        padding: {s(5, 3)}px {s(8, 5)}px;
        font-size: {sf(11)};
        font-weight: 500;
        text-align: left;
    }}
    QToolButton#CompPresetTile:hover {{
        background-color: {p.comp_bg};
        border-color: {p.comp_border};
        color: {p.comp_tag_text};
    }}
    QToolButton#CompPresetTile:checked {{
        background-color: {p.comp_tag_bg};
        border: 1px solid {p.comp_tag_text};
        color: {p.comp_tag_text};
        font-weight: 700;
    }}
    #CompDivider {{
        background-color: {p.divider};
        border: none;
    }}
    #CompSubPanel {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(8, 5)}px;
    }}
    #CompSectionCard, #CompSlotCard {{
        background-color: transparent;
        border: none;
    }}
    #CompSubCharCard {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(8, 5)}px;
    }}
    #CompSummaryBox {{
        background-color: {p.canvas_bg};
        border: 1px solid {p.divider};
        border-radius: {s(8, 5)}px;
    }}
    #CompGroupTitle {{
        color: {p.text_primary};
        font-size: {sf(12.5)};
        font-weight: 700;
    }}
    #CompSlotTitle {{
        color: {p.text_primary};
        font-size: {sf(12)};
        font-weight: 700;
    }}
    #CompFieldLabel, #CompSubLabel {{
        color: {p.text_secondary};
        font-size: {sf(11)};
        font-weight: 600;
    }}
    #CompValueBadge {{
        background-color: {p.comp_bg};
        color: {p.comp_tag_text};
        border: 1px solid {p.comp_border};
        border-radius: {s(5, 3)}px;
        padding: {s(1)}px {s(6, 4)}px;
        font-size: {sf(11)};
        font-weight: 700;
    }}
    #CompHintLabel {{
        color: {p.text_muted};
        font-size: {sf(10.5)};
    }}
    #CompSummaryLabel {{
        color: {p.text_primary};
        font-size: {sf(11.5)};
    }}
    QToolButton#CompSegBtn {{
        background-color: {p.surface_bg};
        color: {p.text_secondary};
        border: 1px solid {p.divider};
        border-radius: {s(6, 4)}px;
        padding: {s(3, 2)}px {s(5, 3)}px;
        font-size: {sf(11)};
        font-weight: 600;
    }}
    QToolButton#CompSegBtn:hover {{
        border-color: {p.comp_tag_text};
        color: {p.comp_tag_text};
    }}
    QToolButton#CompSegBtn:checked {{
        background-color: {p.comp_tag_bg};
        border-color: {p.comp_tag_text};
        color: {p.comp_tag_text};
    }}
    QToolButton#CompQuickChip {{
        background-color: {p.surface_hover};
        color: {p.text_secondary};
        border: 1px solid transparent;
        border-radius: {s(10, 6)}px;
        padding: {s(2)}px {s(7)}px;
        font-size: {sf(10.5)};
    }}
    QToolButton#CompQuickChip:hover {{
        background-color: {p.comp_bg};
        border-color: {p.comp_border};
        color: {p.comp_tag_text};
    }}
    QToolButton#CompQuickChip:checked {{
        background-color: {p.comp_tag_bg};
        border-color: {p.comp_tag_text};
        color: {p.comp_tag_text};
        font-weight: 600;
    }}
    QPushButton#CompCharPickBtn {{
        background-color: {p.surface_bg};
        color: {p.text_primary};
        border: 1px solid {p.divider};
        border-radius: {s(8, 5)}px;
        padding: {s(6, 4)}px {s(10, 6)}px;
        font-size: {sf(11.5)};
        font-weight: 600;
        text-align: left;
    }}
    QPushButton#CompCharPickBtn:hover {{
        border-color: {p.comp_tag_text};
    }}
    #SaveStatusLabel {{
        color: {p.text_secondary};
        font-size: {sf(11)};
        padding: 0 {s(4)}px;
    }}

    /* Character Sidebar */
    #CharacterSidebar {{
        background-color: {p.sidebar_bg};
        border: none;
    }}
    #SidebarHeader {{
        background-color: transparent;
        border-bottom: 1px solid {p.divider};
    }}
    #SidebarTitle {{
        font-size: {sf(13)};
        font-weight: 700;
        color: {p.text_primary};
    }}
    #SidebarCount {{
        font-size: {sf(11)};
        color: {p.text_secondary};
    }}
    #DropHintBox {{
        background-color: transparent;
        border: 1.5px dashed {p.divider};
        border-radius: {s(10, 6)}px;
    }}
    #DropHintBox[dropActive="true"] {{
        background-color: {p.drop_bg};
        border: 1.5px dashed {p.drop_border};
    }}
    #CharacterScroll {{
        background-color: transparent;
        border: none;
    }}
    #CharacterScroll[dropActive="true"] {{
        background-color: {p.drop_bg};
        border: 1.5px dashed {p.drop_border};
        border-radius: {s(8, 5)}px;
    }}
    #CharacterCard {{
        background-color: {p.surface_bg};
        border: 1px solid {p.surface_border};
        border-radius: {s(9, 5)}px;
    }}
    #CharacterCard:hover {{
        background-color: {p.surface_hover};
        border-color: {p.shadow_border};
    }}
    #CharacterCard[focused="true"] {{
        border-color: {p.accent};
        background-color: {p.accent_soft};
    }}
    #SidebarImportBtn {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(6, 4)}px;
        padding: {s(4)}px {s(8)}px;
        font-size: {sf(11.5)};
        font-weight: 600;
        color: {p.text_primary};
    }}
    #SidebarImportBtn:hover {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
        color: {p.accent};
    }}
    #SidebarImportBtn:pressed {{
        background-color: {p.surface_active};
    }}
    #CharActionBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: {s(6, 4)}px;
        padding: {s(4)}px;
    }}
    #CharActionBtn:hover {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
    }}
    #CharActionBtn[active="true"] {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
    }}
    #CharActionBtn:pressed {{
        background-color: {p.surface_active};
    }}
    #CharAliasBadge {{
        background-color: {p.sidebar_bg};
        color: {p.text_secondary};
        border-radius: {s(4, 3)}px;
        padding: {s(1)}px {s(5)}px;
        font-size: {sf(10, 8.5)};
        font-weight: 600;
    }}

    /* Floating Scene Group Card (elevates S01/S02/S03 hierarchy) */
    #SceneGroupCard {{
        background-color: {p.scene_card_bg};
        border: 1.5px solid {p.scene_card_border};
        border-radius: {s(13, 8)}px;
    }}
    #SceneGroupCard[active="true"] {{
        border-color: {p.accent};
    }}
    #SceneGroupHeader {{
        background-color: {p.scene_card_header_bg};
        border-top-left-radius: {s(11, 7)}px;
        border-top-right-radius: {s(11, 7)}px;
        border-bottom-left-radius: 0px;
        border-bottom-right-radius: 0px;
        border-bottom: 1px solid {p.scene_card_border};
    }}
    #SceneGroupHeader[collapsed="true"] {{
        border-bottom-left-radius: {s(11, 7)}px;
        border-bottom-right-radius: {s(11, 7)}px;
        border-bottom: none;
    }}
    #SceneGroupCount {{
        background-color: {p.surface_bg};
        color: {p.text_secondary};
        border: 1px solid {p.divider};
        border-radius: {s(10, 6)}px;
        padding: {s(1)}px {s(8)}px;
        font-size: {sf(11)};
        font-weight: 600;
    }}
    #SceneGroupEmpty {{
        color: {p.text_muted};
        font-size: {sf(12)};
        padding: {s(12)}px {s(10)}px;
        border: 1px dashed {p.divider};
        border-radius: {s(7, 4)}px;
        background-color: transparent;
    }}
    #SceneQuickAddBar {{
        background: transparent;
        border: none;
    }}
    #SceneQuickAddBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: {s(6, 4)}px;
        padding: {s(2)}px {s(8)}px;
        color: {p.text_muted};
        font-size: {sf(11)};
        font-weight: 600;
    }}
    #SceneQuickAddBtn:hover {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
        color: {p.accent};
    }}

    /* Editor Canvas & Script Blocks */
    #EditorScrollArea, #EditorViewportHost, #EditorFlowContainer {{
        background-color: {p.canvas_bg};
        border: none;
    }}
    #DropIndicatorLine {{
        background-color: {p.accent};
        border-radius: 2px;
        border: none;
    }}
    #EditorEmptyHint {{
        color: {p.text_muted};
        font-size: {sf(13)};
        padding: 4px 8px;
    }}
    #BlockCardBody {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: {s(7, 4)}px;
    }}
    #BlockCardBody:hover {{
        background-color: {p.surface_hover};
        border-color: {p.divider};
    }}
    #BlockCardBody[active="true"] {{
        background-color: {p.surface_bg};
        border-color: {p.accent};
    }}
    #BlockCardDialogue {{
        background-color: {p.dialogue_bg};
        border: 1px solid {p.dialogue_border};
        border-radius: {s(7, 4)}px;
    }}
    #SceneGroupCard #BlockCardDialogue {{
        background-color: transparent;
        border: 1px solid transparent;
    }}
    #BlockCardDialogue:hover, #SceneGroupCard #BlockCardDialogue:hover {{
        background-color: {p.surface_hover};
        border-color: {p.divider};
    }}
    #BlockCardDialogue[active="true"], #SceneGroupCard #BlockCardDialogue[active="true"] {{
        background-color: {p.dialogue_in_scene_bg};
        border-color: {p.accent};
    }}
    #BlockCardDialogue[focusedSpeaker="true"], #SceneGroupCard #BlockCardDialogue[focusedSpeaker="true"] {{
        background-color: {p.dialogue_in_scene_bg};
        border: 1.5px solid {p.accent};
    }}
    #BlockCardAction {{
        background-color: {p.action_bg};
        border: 1px solid transparent;
        border-radius: {s(7, 4)}px;
    }}
    #BlockCardAction:hover {{
        border-color: {p.action_border};
    }}
    #BlockCardAction[active="true"] {{
        border-color: {p.accent};
    }}
    #BlockCardCamera {{
        background-color: {p.camera_bg};
        border: 1px solid transparent;
        border-radius: {s(7, 4)}px;
    }}
    #BlockCardCamera:hover {{
        border-color: {p.camera_border};
    }}
    #BlockCardCamera[active="true"] {{
        border-color: {p.accent};
    }}
    #BlockCardComposition {{
        background-color: {p.comp_bg};
        border: 1px solid transparent;
        border-radius: {s(7, 4)}px;
    }}
    #BlockCardComposition:hover {{
        border-color: {p.comp_border};
    }}
    #BlockCardComposition[active="true"] {{
        border-color: {p.accent};
    }}
    #BlockCardScene {{
        background-color: transparent;
        border: none;
        border-radius: {s(7, 4)}px;
    }}
    #BlockTextEdit {{
        background: transparent;
        border: none;
        padding: 0px;
        selection-background-color: {p.accent};
        selection-color: #FFFFFF;
    }}
    #BlockCardBody #BlockTextEdit {{
        color: {p.text_primary};
        font-size: {sf(14)};
    }}
    #BlockCardDialogue #BlockTextEdit {{
        color: {p.text_primary};
        font-size: {sf(13.5)};
    }}
    #BlockCardAction #BlockTextEdit {{
        color: {p.action_text};
        font-size: {sf(13)};
    }}
    #BlockCardCamera #BlockTextEdit {{
        color: {p.camera_text};
        font-size: {sf(13)};
    }}
    #BlockCardComposition #BlockTextEdit {{
        color: {p.comp_text};
        font-size: {sf(13)};
    }}
    #BlockCardBody[dimmed="true"],
    #BlockCardDialogue[dimmed="true"],
    #SceneGroupCard #BlockCardDialogue[dimmed="true"],
    #BlockCardAction[dimmed="true"],
    #BlockCardCamera[dimmed="true"],
    #BlockCardComposition[dimmed="true"],
    #BlockCardScene[dimmed="true"] {{
        background-color: transparent;
        border-color: transparent;
    }}
    #BlockCardBody[dimmed="true"] #BlockTextEdit,
    #BlockCardDialogue[dimmed="true"] #BlockTextEdit,
    #BlockCardAction[dimmed="true"] #BlockTextEdit,
    #BlockCardCamera[dimmed="true"] #BlockTextEdit,
    #BlockCardComposition[dimmed="true"] #BlockTextEdit,
    #BlockCardAction[dimmed="true"] #BlockTypePill,
    #BlockCardCamera[dimmed="true"] #BlockTypePill,
    #BlockCardComposition[dimmed="true"] #BlockTypePill,
    #BlockCardScene[dimmed="true"] #SceneLocationEdit,
    #BlockCardScene[dimmed="true"] #SceneTimeEdit,
    #BlockCardScene[dimmed="true"] #ScenePill,
    #BlockCardCamera[dimmed="true"] #CameraTagPill,
    #BlockCardComposition[dimmed="true"] #CompTagPill,
    #BlockCardDialogue[dimmed="true"] #BlockEmotionEdit {{
        color: {p.text_muted};
    }}
    #BlockCharBtn {{
        border: none;
        border-radius: {s(6, 4)}px;
        padding: {s(2)}px {s(9)}px;
        font-size: {sf(12)};
        font-weight: 600;
    }}
    #EmotionAddBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: {s(6, 4)}px;
        padding: {s(3)}px;
    }}
    #EmotionAddBtn:hover {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
    }}
    #BlockEmotionEdit {{
        background-color: {p.surface_hover};
        border: 1px solid transparent;
        border-radius: {s(9, 5)}px;
        padding: {s(1)}px {s(8)}px;
        font-size: {sf(11.5)};
        color: {p.text_secondary};
    }}
    #BlockEmotionEdit[hasText="true"] {{
        background-color: {p.surface_hover};
        border-color: {p.divider};
    }}
    #BlockEmotionEdit:hover {{
        background-color: {p.surface_bg};
        border-color: {p.accent};
    }}
    #BlockEmotionEdit:focus {{
        background-color: {p.input_bg};
        border-color: {p.input_focus};
        color: {p.text_primary};
    }}
    #AddTargetHint {{
        color: {p.text_muted};
        font-size: {sf(11)};
        padding-left: {s(6)}px;
    }}
    #BlockTypePill {{
        background: transparent;
        border: none;
        border-radius: {s(5, 3)}px;
        padding: {s(2)}px {s(7)}px;
        font-size: {sf(11)};
        font-weight: 600;
    }}
    #BlockTypePill:hover {{
        background-color: {p.surface_hover};
    }}
    #CameraTagPill {{
        background-color: {p.camera_tag_bg};
        border: 1px solid {p.camera_border};
        border-radius: {s(7, 4)}px;
    }}
    #CameraTagPill:hover {{
        border-color: {p.camera_bar};
    }}
    #CameraTagPill[focused="true"] {{
        background-color: {p.input_bg};
        border-color: {p.camera_bar};
    }}
    #CameraTagInput {{
        background: transparent;
        border: none;
        padding: 0px;
        color: {p.camera_tag_text};
        font-size: {sf(12)};
        font-weight: 600;
    }}
    QToolButton#CameraTagDropBtn {{
        background: transparent;
        border: none;
        border-radius: {s(4, 3)}px;
        padding: {s(2, 1)}px;
    }}
    QToolButton#CameraTagDropBtn:hover {{
        background-color: rgba(61, 108, 179, 0.14);
    }}
    #CompTagPill {{
        background-color: {p.comp_tag_bg};
        border: 1px solid {p.comp_border};
        border-radius: {s(7, 4)}px;
    }}
    #CompTagPill:hover {{
        border-color: {p.comp_bar};
    }}
    #CompTagPill[focused="true"] {{
        background-color: {p.input_bg};
        border-color: {p.comp_bar};
    }}
    #CompTagInput {{
        background: transparent;
        border: none;
        padding: 0px;
        color: {p.comp_tag_text};
        font-size: {sf(12)};
        font-weight: 600;
    }}
    QToolButton#CompTagDropBtn {{
        background: transparent;
        border: none;
        border-radius: {s(4, 3)}px;
        padding: {s(2, 1)}px;
    }}
    QToolButton#CompTagDropBtn:hover {{
        background-color: rgba(58, 155, 126, 0.16);
    }}
    #SceneNumberPill {{
        background-color: {p.scene_pill_bg};
        color: {p.scene_pill_text};
        border-radius: {s(6, 4)}px;
        padding: {s(3)}px {s(10)}px;
        font-size: {sf(12.5)};
        font-weight: 700;
    }}
    #SceneDividerLine {{
        background-color: {p.scene_line};
        border: none;
    }}
    #SceneMetaInput {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: {s(5, 3)}px;
        padding: {s(3)}px {s(7)}px;
        font-size: {sf(13.5)};
        font-weight: 700;
        color: {p.text_primary};
    }}
    #SceneMetaInput:hover {{
        border-color: {p.divider};
        background-color: {p.surface_bg};
    }}
    #SceneMetaInput:focus {{
        border-color: {p.input_focus};
        background-color: {p.input_bg};
    }}
    #BlockActionBtn, #DragHandle {{
        background-color: transparent;
        border: none;
        border-radius: {s(5, 3)}px;
        padding: {s(4)}px;
    }}
    #BlockActionBtn:hover, #DragHandle:hover {{
        background-color: {p.surface_hover};
    }}
    #BlockDeleteBtn {{
        background-color: transparent;
        border: none;
        border-radius: {s(5, 3)}px;
        padding: {s(4)}px;
    }}
    #BlockDeleteBtn:hover {{
        background-color: {p.danger_soft};
    }}
    #AddBlockBar {{
        background: transparent;
        border: none;
    }}
    #AddBlockBtn {{
        background-color: {p.surface_bg};
        border: 1px dashed {p.divider};
        border-radius: {s(8, 5)}px;
        padding: {s(6)}px {s(12)}px;
        color: {p.text_secondary};
        font-size: {sf(12)};
        font-weight: 600;
    }}
    #AddBlockBtn:hover {{
        border-color: {p.accent};
        color: {p.accent};
        background-color: {p.accent_soft};
    }}
    #FilterBanner {{
        background-color: {p.accent_soft};
        border: 1px solid {p.accent};
        border-radius: {s(8, 5)}px;
    }}
    #FilterBannerLabel {{
        color: {p.accent};
        font-size: {sf(12)};
        font-weight: 600;
    }}
    #FilterClearBtn {{
        background-color: transparent;
        border: 1px solid {p.accent};
        border-radius: {s(5, 3)}px;
        padding: {s(2)}px {s(9)}px;
        color: {p.accent};
        font-size: {sf(11)};
        font-weight: 600;
    }}
    #FilterClearBtn:hover {{
        background-color: {p.accent};
        color: #FFFFFF;
    }}
    #StatusBar {{
        background-color: {p.topbar_bg};
        border-top: 1px solid {p.divider};
    }}
    #StatusStatsLabel {{
        color: {p.text_secondary};
        font-size: {sf(11)};
    }}
    #StatusHintLabel {{
        color: {p.text_muted};
        font-size: {sf(11)};
    }}
    #ScaleSlider, #CropZoomSlider {{
        min-height: {slider_min_h}px;
        background: transparent;
    }}
    #ScaleSlider::groove:horizontal, #CropZoomSlider::groove:horizontal {{
        height: 4px;
        background: {p.divider};
        border-radius: 2px;
    }}
    #ScaleSlider::sub-page:horizontal, #CropZoomSlider::sub-page:horizontal {{
        background: {p.accent};
        border-radius: 2px;
    }}
    #ScaleSlider::handle:horizontal, #CropZoomSlider::handle:horizontal {{
        width: {handle_inner}px;
        height: {handle_inner}px;
        margin: {handle_margin}px 0;
        border-radius: {handle_radius}px;
        background: {p.surface_bg};
        border: 2px solid {p.accent};
    }}
    #ScaleSlider::handle:horizontal:hover, #CropZoomSlider::handle:horizontal:hover {{
        background: {p.accent};
    }}
    #ScaleValueBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: {s(5, 3)}px;
        padding: {s(1)}px {s(6)}px;
        color: {p.text_secondary};
        font-size: {sf(11)};
        font-weight: 600;
    }}
    #ScaleValueBtn:hover {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
        color: {p.accent};
    }}
    #CropPreviewBox {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(10, 6)}px;
    }}
    #ExportPreview {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(8, 5)}px;
        padding: {s(10)}px;
        color: {p.text_primary};
        font-size: {sf(13)};
        selection-background-color: {p.accent};
        selection-color: #FFFFFF;
    }}

    /* Cloud Updater Badge, Dialog & Progress */
    #TopBar QToolButton#UpdateBadgeBtn {{
        background-color: {p.accent_soft};
        border: 1px solid {p.accent};
        border-radius: {s(10, 6)}px;
        padding: {s(3)}px {s(9)}px;
        color: {p.accent};
        font-size: {sf(11.5)};
        font-weight: 700;
    }}
    #TopBar QToolButton#UpdateBadgeBtn:hover {{
        background-color: {p.accent};
        color: #FFFFFF;
    }}
    #TopBar QToolButton#UpdateBadgeBtn[ready="true"] {{
        background-color: #E6F6EE;
        border-color: #2E9B6B;
        color: #1F7A52;
    }}
    #UpdateVersionBadge {{
        background-color: {p.accent_soft};
        color: {p.accent};
        border-radius: {s(9, 5)}px;
        padding: {s(2)}px {s(8)}px;
        font-size: {sf(11.5)};
        font-weight: 700;
    }}
    #UpdateVersionBadge[ready="true"] {{
        background-color: rgba(46, 155, 107, 0.16);
        color: #258A5D;
    }}
    #UpdateMetaBar {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(8, 5)}px;
    }}
    #UpdateNotesView {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(9, 5)}px;
        padding: {s(8)}px;
        color: {p.text_primary};
        font-size: {sf(12.5)};
        selection-background-color: {p.accent};
        selection-color: #FFFFFF;
    }}
    #UpdateCard {{
        background-color: {p.surface_bg};
        border: 1px solid {p.accent};
        border-radius: {s(9, 5)}px;
    }}
    #UpdateReadyCard {{
        background-color: rgba(46, 155, 107, 0.10);
        border: 1px solid rgba(46, 155, 107, 0.40);
        border-radius: {s(9, 5)}px;
    }}
    #UpdateErrorCard {{
        background-color: {p.danger_soft};
        border: 1px solid {p.danger};
        border-radius: {s(9, 5)}px;
    }}
    #UpdateShaBadge {{
        background-color: rgba(46, 155, 107, 0.18);
        color: #1F7A52;
        border-radius: {s(5, 3)}px;
        padding: {s(1)}px {s(6)}px;
        font-size: {sf(10.5)};
        font-weight: 700;
    }}
    #UpdateProgressBar {{
        background-color: {p.divider};
        border: none;
        border-radius: {s(4, 3)}px;
        min-height: {s(8, 6)}px;
        max-height: {s(8, 6)}px;
    }}
    #UpdateProgressBar::chunk {{
        background-color: {p.accent};
        border-radius: {s(4, 3)}px;
    }}
    QCheckBox {{
        spacing: {s(7, 5)}px;
        color: {p.text_primary};
    }}

    /* Settings Tabs */
    #SettingsTabs::pane {{
        border: none;
        background: transparent;
        margin-top: {s(8, 5)}px;
    }}
    #SettingsTabs QTabBar::tab {{
        background-color: transparent;
        border: 1px solid transparent;
        border-bottom: 2px solid transparent;
        padding: {s(6, 4)}px {s(14, 10)}px;
        margin-right: {s(4, 2)}px;
        color: {p.text_secondary};
        font-size: {sf(12.5)};
        font-weight: 600;
        border-top-left-radius: {s(7, 4)}px;
        border-top-right-radius: {s(7, 4)}px;
    }}
    #SettingsTabs QTabBar::tab:hover {{
        background-color: {p.surface_hover};
        color: {p.text_primary};
    }}
    #SettingsTabs QTabBar::tab:selected {{
        color: {p.accent};
        border-bottom: 2px solid {p.accent};
        background-color: {p.accent_soft};
    }}

    /* AI Assistant Drawer */
    #AIPanel {{
        background-color: {p.sidebar_bg};
        border-left: 1px solid {p.divider};
    }}
    #AIPanelHeader {{
        background-color: {p.topbar_bg};
        border-bottom: 1px solid {p.divider};
    }}
    #AIPanelTitle {{
        font-size: {sf(13)};
        font-weight: 700;
        color: {p.text_primary};
    }}
    #AIProfileCombo {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(7, 4)}px;
        padding: {s(2)}px {s(8)}px;
        font-size: {sf(11.5)};
        color: {p.text_primary};
    }}
    #AIProfileCombo:hover {{
        border-color: {p.accent};
    }}
    #AIChatScroll {{
        background-color: {p.sidebar_bg};
        border: none;
    }}
    #AIChatHost {{
        background-color: {p.sidebar_bg};
    }}
    #AIWelcomeCard {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(12, 8)}px;
    }}
    #AIWelcomeTitle {{
        font-size: {sf(13.5)};
        font-weight: 700;
        color: {p.text_primary};
    }}
    #AIWelcomeDesc {{
        font-size: {sf(11.5)};
        color: {p.text_secondary};
    }}
    QPushButton#AIQuickSkillBtn {{
        background-color: {p.canvas_bg};
        border: 1px solid {p.divider};
        border-radius: {s(9, 6)}px;
        padding: {s(8, 5)}px {s(10, 7)}px;
        text-align: left;
        color: {p.text_primary};
        font-size: {sf(12)};
    }}
    QPushButton#AIQuickSkillBtn:hover {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
        color: {p.accent};
    }}
    #AIQuickSkillCard {{
        background-color: {p.canvas_bg};
        border: 1px solid {p.divider};
        border-radius: {s(9, 6)}px;
    }}
    #AIQuickSkillCard:hover {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
    }}
    #AIQuickSkillCard[selected="true"] {{
        background-color: {p.accent_soft};
        border: 1px solid {p.accent};
    }}
    #AIQuickSkillTitle {{
        font-size: {sf(12)};
        font-weight: 700;
        color: {p.text_primary};
    }}
    #AIQuickSkillDesc {{
        font-size: {sf(11)};
        color: {p.text_secondary};
    }}
    #AIQuickSkillBadge {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(8, 5)}px;
        padding: {s(1)}px {s(6)}px;
        font-size: {sf(10.5)};
        color: {p.text_secondary};
        font-weight: 600;
    }}
    #AIQuickSkillBadge[selected="true"] {{
        background-color: {p.accent};
        border-color: {p.accent};
        color: #FFFFFF;
    }}
    #AIEmptyHint {{
        color: {p.text_muted};
        font-size: {sf(12)};
    }}
    #AIContextBar {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(9, 6)}px;
    }}
    #AIContextBar:hover {{
        border-color: {p.accent};
        background-color: {p.surface_hover};
    }}
    #AIContextBadge {{
        background-color: {p.accent_soft};
        color: {p.accent};
        border: 1px solid {p.accent};
        border-radius: {s(6, 4)}px;
        padding: {s(1)}px {s(6)}px;
        font-size: {sf(10.5)};
        font-weight: 700;
    }}
    #AIContextBadge[pinned="true"] {{
        background-color: {p.accent};
        color: #FFFFFF;
    }}
    #AIContextTitle {{
        font-size: {sf(11.5)};
        font-weight: 600;
        color: {p.text_primary};
    }}
    #AIContextMeta {{
        font-size: {sf(10.5)};
        color: {p.text_muted};
    }}
    #AIComposerBox {{
        background-color: {p.input_bg};
        border: 1px solid {p.input_border};
        border-radius: {s(11, 7)}px;
    }}
    #AIComposerBox[focused="true"] {{
        border-color: {p.input_focus};
    }}
    #AIChatInputInner {{
        background-color: transparent;
        border: none;
        padding: {s(2)}px {s(4)}px;
        color: {p.text_primary};
        font-size: {sf(12.5)};
        selection-background-color: {p.accent};
        selection-color: #FFFFFF;
    }}
    #AISkillTagPill {{
        background-color: {p.accent_soft};
        border: 1px solid {p.accent};
        border-radius: {s(8, 5)}px;
    }}
    #AISkillTagLabel {{
        color: {p.accent};
        font-size: {sf(11)};
        font-weight: 600;
    }}
    QToolButton#AISkillTagRemove {{
        background-color: transparent;
        border: none;
        border-radius: {s(6, 4)}px;
        padding: 0px;
    }}
    QToolButton#AISkillTagRemove:hover {{
        background-color: rgba(217, 83, 79, 0.16);
    }}
    QToolButton#AIComposerToolBtn {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(8, 5)}px;
        padding: {s(2, 2)}px {s(8, 5)}px;
        color: {p.text_secondary};
        font-size: {sf(11)};
        font-weight: 600;
    }}
    QToolButton#AIComposerToolBtn:hover {{
        border-color: {p.accent};
        color: {p.accent};
        background-color: {p.accent_soft};
    }}
    #AIRefImagePill {{
        background-color: {ref_pill_bg};
        border: 1px solid {ref_pill_border};
        border-radius: {s(8, 5)}px;
    }}
    #AIRefImagePill:hover {{
        border-color: {ref_badge_bg};
    }}
    #AIRefIndexBadge {{
        background-color: {ref_badge_bg};
        color: #FFFFFF;
        border-radius: {s(5, 3)}px;
        padding: 0px {s(4, 3)}px;
        font-size: {sf(10)};
        font-weight: 700;
    }}
    #AIRefImageLabel {{
        color: {ref_pill_fg};
        font-size: {sf(11)};
        font-weight: 600;
    }}
    QToolButton#AIRefImageRemove {{
        background-color: transparent;
        border: none;
        border-radius: {s(6, 4)}px;
        padding: 0px;
    }}
    QToolButton#AIRefImageRemove:hover {{
        background-color: rgba(217, 83, 79, 0.16);
    }}
    #AIRefPickerRow {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: {s(7, 5)}px;
    }}
    #AIRefPickerRow[active="true"] {{
        background-color: {ref_pill_bg};
        border-color: {ref_pill_border};
    }}
    #AIRefPickerRow:hover {{
        background-color: {p.surface_hover};
        border-color: {p.divider};
    }}
    #AIRefPickerRow[active="true"]:hover {{
        background-color: {ref_pill_bg};
        border-color: {ref_badge_bg};
    }}
    QToolButton#AIRefPickerActionBtn {{
        background-color: {p.canvas_bg};
        border: 1px solid {p.divider};
        border-radius: {s(6, 4)}px;
        padding: {s(2, 1)}px {s(7, 5)}px;
        color: {p.text_secondary};
        font-size: {sf(10.5)};
        font-weight: 600;
    }}
    QToolButton#AIRefPickerActionBtn:hover {{
        border-color: {p.accent};
        color: {p.accent};
        background-color: {p.accent_soft};
    }}
    QToolButton#AIRefPickerActionBtn:disabled {{
        color: {p.text_muted};
        background-color: transparent;
    }}
    #AIUserBubble {{
        background-color: {user_bubble_bg};
        border: 1px solid {user_bubble_border};
        border-radius: {s(12, 8)}px;
        border-bottom-right-radius: {s(4, 3)}px;
    }}
    #AIUserMeta {{
        font-size: {sf(10.5)};
        color: {p.text_secondary};
    }}
    #AIUserText {{
        font-size: {sf(12.5)};
        color: {p.text_primary};
    }}
    #AIUserQuoteBox {{
        background-color: {user_quote_bg};
        border: none;
        border-left: 3px solid {p.accent};
        border-top-left-radius: 1px;
        border-bottom-left-radius: 1px;
        border-top-right-radius: {s(5, 3)}px;
        border-bottom-right-radius: {s(5, 3)}px;
    }}
    #AIUserQuoteText {{
        font-size: {sf(11)};
        color: {p.text_secondary};
    }}
    #AIQuotePreviewBar {{
        background-color: {p.canvas_bg};
        border: 1px solid {p.divider};
        border-left: 3px solid {p.accent};
        border-top-left-radius: 1px;
        border-bottom-left-radius: 1px;
        border-top-right-radius: {s(6, 4)}px;
        border-bottom-right-radius: {s(6, 4)}px;
    }}
    #AIQuotePreviewText {{
        font-size: {sf(11)};
        color: {p.text_secondary};
    }}
    QToolButton#AISelectionQuoteBtn {{
        background-color: {p.surface_bg};
        border: 1px solid {p.accent};
        border-radius: {s(8, 5)}px;
        padding: {s(4, 3)}px {s(10, 6)}px;
        color: {p.accent};
        font-size: {sf(11.5)};
        font-weight: 600;
    }}
    QToolButton#AISelectionQuoteBtn:hover {{
        background-color: {p.accent};
        color: #FFFFFF;
    }}
    #AIAssistantAvatar {{
        background-color: {p.accent_soft};
        border: 1px solid {p.divider};
        border-radius: {s(9, 6)}px;
    }}
    #AIAssistantRoleLbl {{
        font-size: {sf(11)};
        font-weight: 700;
        color: {p.text_secondary};
    }}
    #AIAssistantCard {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(12, 8)}px;
        border-top-left-radius: {s(4, 3)}px;
    }}
    #AIReasoningToggle {{
        background-color: transparent;
        border: none;
        padding: {s(2)}px {s(4)}px;
        color: {p.text_secondary};
        font-size: {sf(11.5)};
        font-weight: 600;
        text-align: left;
    }}
    #AIReasoningToggle:hover {{
        color: {p.accent};
    }}
    #AIReasoningBox {{
        background-color: {p.canvas_bg};
        border: 1px solid {p.divider};
        border-left: 3px solid {p.accent};
        border-radius: {s(6, 4)}px;
        padding: {s(6, 4)}px {s(8, 6)}px;
        color: {p.text_secondary};
        font-size: {sf(11.5)};
    }}
    #AIAssistantText {{
        color: {p.text_primary};
        font-size: {sf(12.5)};
    }}
    #AIErrorCard {{
        background-color: {p.danger_soft};
        border: 1px solid {p.danger};
        border-radius: {s(8, 5)}px;
        padding: {s(6, 4)}px {s(9, 6)}px;
        color: {p.danger};
        font-size: {sf(11.5)};
    }}
    #AIPromptCard {{
        background-color: {p.canvas_bg};
        border: 1px solid {p.scene_card_border};
        border-radius: {s(9, 6)}px;
    }}
    #AIPromptHeader {{
        background-color: {p.scene_card_header_bg};
        border-bottom: 1px solid {p.divider};
        border-top-left-radius: {s(8, 5)}px;
        border-top-right-radius: {s(8, 5)}px;
    }}
    #AIPromptTitle {{
        font-size: {sf(11.5)};
        font-weight: 700;
        color: {p.text_primary};
    }}
    #AIPromptText {{
        background-color: transparent;
        border: none;
        padding: {s(7, 5)}px {s(9, 6)}px;
        color: {p.text_primary};
        font-family: "Consolas", "Cascadia Mono", "Microsoft YaHei UI", monospace;
        font-size: {sf(11.5)};
    }}
    QToolButton#AIPromptCopyBtn, QToolButton#AIMsgActionBtn {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(6, 4)}px;
        padding: {s(3, 2)}px {s(8, 5)}px;
        color: {p.text_secondary};
        font-size: {sf(11)};
        font-weight: 600;
    }}
    QToolButton#AIPromptCopyBtn:hover, QToolButton#AIMsgActionBtn:hover {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
        color: {p.accent};
    }}
    QToolButton#AIPromptCopyBtn[copied="true"] {{
        background-color: rgba(46, 155, 107, 0.16);
        border-color: rgba(46, 155, 107, 0.45);
        color: #1F7A52;
    }}
    QToolButton#AIPromptFloatingCopyBtn {{
        background-color: {p.surface_bg};
        border: 1px solid {p.scene_card_border};
        border-radius: {s(7, 5)}px;
        padding: {s(4, 3)}px {s(9, 6)}px;
        color: {p.text_primary};
        font-size: {sf(11)};
        font-weight: 600;
    }}
    QToolButton#AIPromptFloatingCopyBtn:hover {{
        background-color: {p.surface_hover};
        border-color: {p.accent};
        color: {p.accent};
    }}
    QToolButton#AIPromptFloatingCopyBtn[copied="true"],
    QToolButton#AIPromptFloatingCopyBtn[copied="true"]:hover {{
        background-color: {fp_copied_bg};
        border-color: {fp_copied_border};
        color: {fp_copied_fg};
    }}
    #AIComposer {{
        background-color: {p.topbar_bg};
        border-top: 1px solid {p.divider};
    }}
    QToolButton#AIContextChip, QToolButton#AIVisionChip, QToolButton#AISkillChip, QToolButton#AIBridgeBtn, QToolButton#AIScriptEditChip {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(10, 6)}px;
        padding: {s(2, 2)}px {s(7, 5)}px;
        color: {p.text_secondary};
        font-size: {sf(11)};
    }}
    QToolButton#AIContextChip:hover, QToolButton#AIVisionChip:hover, QToolButton#AISkillChip:hover, QToolButton#AIBridgeBtn:hover {{
        border-color: {p.accent};
        color: {p.accent};
        background-color: {p.accent_soft};
    }}
    QToolButton#AIBridgeBtn[hotReload="true"] {{
        border-color: {p.accent};
        color: {p.accent};
        font-weight: 600;
    }}
    QToolButton#AIScriptEditChip:hover {{
        border-color: {p.comp_tag_text};
        color: {p.comp_tag_text};
        background-color: {p.comp_bg};
    }}
    QToolButton#AIVisionChip:checked, QToolButton#AIVisionChip[active="true"], QToolButton#AISkillChip[active="true"] {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
        color: {p.accent};
        font-weight: 600;
    }}
    QToolButton#AIScriptEditChip:checked {{
        background-color: {p.comp_bg};
        border-color: {p.comp_tag_text};
        color: {p.comp_tag_text};
        font-weight: 600;
    }}
    #AIWarnBanner {{
        background-color: rgba(217, 155, 82, 0.14);
        border: 1px solid rgba(217, 155, 82, 0.45);
        border-radius: {s(7, 4)}px;
        padding: {s(4, 3)}px {s(8, 5)}px;
        font-size: {sf(11)};
        color: {p.text_primary};
    }}
    #AIChatInput {{
        background-color: {p.input_bg};
        border: 1px solid {p.input_border};
        border-radius: {s(9, 6)}px;
        padding: {s(6, 4)}px {s(9, 6)}px;
        color: {p.text_primary};
        font-size: {sf(12.5)};
        selection-background-color: {p.accent};
        selection-color: #FFFFFF;
    }}
    #AIChatInput:focus {{
        border-color: {p.input_focus};
    }}
    QToolButton#AISendBtn {{
        background-color: {p.accent};
        border: 1px solid {p.accent};
        border-radius: {s(8, 5)}px;
        padding: {s(6, 4)}px;
    }}
    QToolButton#AISendBtn:hover {{
        background-color: {p.accent_hover};
        border-color: {p.accent_hover};
    }}
    QToolButton#AISendBtn:disabled {{
        background-color: {p.divider};
        border-color: {p.divider};
    }}
    QToolButton#AIStopBtn {{
        background-color: {p.danger};
        border: 1px solid {p.danger};
        border-radius: {s(8, 5)}px;
        padding: {s(6, 4)}px;
    }}
    QToolButton#AIStopBtn:hover {{
        background-color: #C84D4D;
    }}
    #SkillListWidget {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(8, 5)}px;
        padding: {s(4, 3)}px;
        color: {p.text_primary};
    }}
    #SkillListWidget::item {{
        padding: {s(7, 5)}px {s(9, 6)}px;
        border-radius: {s(6, 4)}px;
    }}
    #SkillListWidget::item:selected {{
        background-color: {p.accent_soft};
        color: {p.accent};
    }}
    #SkillPromptEdit {{
        background-color: {p.input_bg};
        border: 1px solid {p.input_border};
        border-radius: {s(8, 5)}px;
        padding: {s(7, 5)}px;
        color: {p.text_primary};
        font-size: {sf(12)};
    }}
    #SkillPromptEdit:focus {{
        border-color: {p.input_focus};
    }}

    /* Sticky Top Add-Block Header */
    #EditorStickyHeader {{
        background-color: {p.canvas_bg};
        border-bottom: 1px solid {p.divider};
    }}

    /* Screenshot-Safe In-Window Persistent Menus */
    #PersistentMenu {{
        background-color: {p.surface_bg};
        border: 1px solid {p.surface_border};
        border-radius: {s(10, 6)}px;
    }}
    #PersistentMenuItem {{
        background-color: transparent;
        border-radius: {s(6, 4)}px;
    }}
    #PersistentMenuItemText {{
        color: {p.text_primary};
        font-size: {sf(12)};
    }}
    #PersistentMenuItemText[danger="true"] {{
        color: {p.danger};
    }}
    #PersistentMenuItemText[enabled_state="false"] {{
        color: {p.text_muted};
    }}
    #PersistentMenuSection {{
        color: {p.text_muted};
        font-size: {sf(10.5)};
        font-weight: 700;
        padding: {s(4, 3)}px {s(8, 5)}px {s(2, 1)}px {s(8, 5)}px;
    }}
    #PersistentMenuDivider {{
        background-color: {p.divider};
        margin: {s(3, 2)}px {s(6, 4)}px;
    }}

    /* AI Profile Toggle Button (replaces QComboBox for toggle + screenshot persistence) */
    QPushButton#AIProfileBtn {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(7, 4)}px;
        padding: {s(3, 2)}px {s(9, 6)}px;
        font-size: {sf(11.5)};
        color: {p.text_primary};
        text-align: left;
    }}
    QPushButton#AIProfileBtn:hover {{
        border-color: {p.accent};
        background-color: {p.surface_hover};
    }}

    /* AI Multi-Session History Bar */
    #AISessionBar {{
        background-color: {p.canvas_bg};
        border-bottom: 1px solid {p.divider};
    }}
    QPushButton#AISessionSwitcherBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: {s(6, 4)}px;
        padding: {s(2, 2)}px {s(7, 5)}px;
        color: {p.text_primary};
        font-size: {sf(11.5)};
        font-weight: 600;
        text-align: left;
    }}
    QPushButton#AISessionSwitcherBtn:hover {{
        background-color: {p.surface_hover};
        border-color: {p.divider};
    }}
    QToolButton#AISessionNewBtn {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(6, 4)}px;
        padding: {s(2, 2)}px {s(7, 5)}px;
        color: {p.text_secondary};
        font-size: {sf(11)};
        font-weight: 600;
    }}
    QToolButton#AISessionNewBtn:hover {{
        border-color: {p.accent};
        color: {p.accent};
        background-color: {p.accent_soft};
    }}
    #AISessionRow {{
        background-color: transparent;
        border-radius: {s(7, 4)}px;
    }}
    #AISessionRow:hover {{
        background-color: {p.accent_soft};
    }}
    #AISessionRow[active="true"] {{
        background-color: {p.surface_hover};
    }}

    /* About Tab Cards */
    #AboutAppCard, #AboutAuthorCard {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(12, 8)}px;
    }}
    #AboutAppTitle {{
        font-size: {sf(16)};
        font-weight: 700;
        color: {p.text_primary};
    }}
    #AboutBadge {{
        background-color: {p.accent_soft};
        color: {p.accent};
        border: 1px solid {p.accent};
        border-radius: {s(6, 4)}px;
        padding: {s(1)}px {s(7)}px;
        font-size: {sf(10.5)};
        font-weight: 600;
    }}
    #AboutSubtitle {{
        font-size: {sf(11.5)};
        font-weight: 600;
        color: {p.text_secondary};
    }}
    #AboutIntro {{
        font-size: {sf(12)};
        color: {p.text_secondary};
    }}
    #AboutAuthorRole {{
        font-size: {sf(10.5)};
        font-weight: 600;
        color: {p.text_muted};
    }}
    #AboutAuthorName {{
        font-size: {sf(15)};
        font-weight: 700;
        color: {p.text_primary};
    }}
    #AboutAuthorHandle {{
        font-size: {sf(11.5)};
        color: {p.text_muted};
    }}
    QPushButton#AboutLinkBtn {{
        background-color: {p.canvas_bg};
        border: 1px solid {p.divider};
        border-radius: {s(8, 5)}px;
        padding: {s(7, 5)}px {s(12, 8)}px;
        color: {p.text_primary};
        font-size: {sf(12)};
        font-weight: 600;
        text-align: left;
    }}
    QPushButton#AboutLinkBtn:hover {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
        color: {p.accent};
    }}

    /* About Tab Multi-Level Changelog Cards */
    #AboutChangelogSectionTitle {{
        font-size: {sf(13.5)};
        font-weight: 700;
        color: {p.text_primary};
    }}
    #AboutChangelogCountPill {{
        background-color: {p.surface_hover};
        color: {p.text_secondary};
        border: 1px solid {p.divider};
        border-radius: {s(8, 5)}px;
        padding: {s(1, 1)}px {s(7, 5)}px;
        font-size: {sf(10.5)};
        font-weight: 600;
    }}
    QToolButton#AboutChangelogToggleAllBtn {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(7, 4)}px;
        padding: {s(3, 2)}px {s(9, 6)}px;
        color: {p.text_secondary};
        font-size: {sf(11)};
        font-weight: 600;
    }}
    QToolButton#AboutChangelogToggleAllBtn:hover {{
        border-color: {p.accent};
        color: {p.accent};
        background-color: {p.accent_soft};
    }}
    #AboutChangelogCard {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(12, 8)}px;
    }}
    #AboutChangelogCard[latest="true"] {{
        border: 1px solid {p.accent};
    }}
    #AboutChangelogHeader {{
        background-color: transparent;
        border: none;
        border-radius: {s(11, 7)}px;
    }}
    #AboutChangelogHeader:hover {{
        background-color: {p.surface_hover};
    }}
    #AboutChangelogHeader[expanded="true"] {{
        border-bottom: 1px solid {p.divider};
        border-bottom-left-radius: 0px;
        border-bottom-right-radius: 0px;
    }}
    #AboutChangelogVerBadge {{
        background-color: {p.surface_hover};
        color: {p.text_primary};
        border: 1px solid {p.divider};
        border-radius: {s(6, 4)}px;
        padding: {s(2, 1)}px {s(8, 5)}px;
        font-size: {sf(11.5)};
        font-weight: 700;
    }}
    #AboutChangelogVerBadge[latest="true"] {{
        background-color: {p.accent};
        color: #FFFFFF;
        border-color: {p.accent};
    }}
    #AboutChangelogDate {{
        font-size: {sf(11)};
        color: {p.text_muted};
        font-weight: 600;
    }}
    #AboutChangelogHeadline {{
        font-size: {sf(12)};
        font-weight: 600;
        color: {p.text_primary};
    }}
    #AboutChangelogLatestPill {{
        background-color: {p.accent_soft};
        color: {p.accent};
        border: 1px solid {p.accent};
        border-radius: {s(6, 4)}px;
        padding: {s(1, 1)}px {s(6, 4)}px;
        font-size: {sf(10)};
        font-weight: 700;
    }}
    #AboutChangelogBody {{
        background-color: transparent;
    }}
    #AboutChangelogGroup {{
        background-color: {p.canvas_bg};
        border: 1px solid {p.divider};
        border-radius: {s(8, 6)}px;
    }}
    #AboutChangelogCatPill {{
        border-radius: {s(5, 4)}px;
        padding: {s(1, 1)}px {s(7, 5)}px;
        font-size: {sf(10.5)};
        font-weight: 700;
    }}
    #AboutChangelogCatPill[kind="added"] {{
        background-color: {"#17312A" if is_dark else "#E7F6F0"};
        color: {"#6EDCB5" if is_dark else "#1C7557"};
        border: 1px solid {"#2A5F50" if is_dark else "#B6E2D2"};
    }}
    #AboutChangelogCatPill[kind="improved"] {{
        background-color: {"#1D2E45" if is_dark else "#E9F1FC"};
        color: {"#7BB4F8" if is_dark else "#2B62A8"};
        border: 1px solid {"#314D72" if is_dark else "#C1D8F6"};
    }}
    #AboutChangelogCatPill[kind="fixed"] {{
        background-color: {"#382B1B" if is_dark else "#FDF2E3"};
        color: {"#F1B86C" if is_dark else "#9E6316"};
        border: 1px solid {"#614726" if is_dark else "#EDD2AA"};
    }}
    #AboutChangelogDot {{
        background-color: {p.text_muted};
        border-radius: {s(2, 2)}px;
    }}
    #AboutChangelogDot[kind="added"] {{
        background-color: {"#5AD0A6" if is_dark else "#248A67"};
    }}
    #AboutChangelogDot[kind="improved"] {{
        background-color: {"#6BA9F5" if is_dark else "#3572BE"};
    }}
    #AboutChangelogDot[kind="fixed"] {{
        background-color: {"#E6A856" if is_dark else "#BD781C"};
    }}
    #AboutChangelogBullet {{
        font-size: {sf(11.5)};
        color: {p.text_secondary};
    }}

    /* Phase 1 Central Placeholder (kept harmlessly for compat) */
    #CanvasArea {{
        background-color: {p.canvas_bg};
    }}
    #PlaceholderCard {{
        background-color: {p.dialogue_bg};
        border: 1px solid {p.dialogue_border};
        border-radius: 12px;
    }}

    /* Inputs & Combos */
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        background-color: {p.input_bg};
        border: 1px solid {p.input_border};
        border-radius: 7px;
        padding: 5px 10px;
        color: {p.text_primary};
        selection-background-color: {p.accent};
        selection-color: #FFFFFF;
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border-color: {p.input_focus};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 22px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {p.surface_bg};
        border: 1px solid {p.surface_border};
        border-radius: 6px;
        padding: 4px;
        selection-background-color: {p.accent_soft};
        selection-color: {p.text_primary};
    }}

    /* Generic Buttons */
    QPushButton {{
        background-color: {p.surface_bg};
        border: 1px solid {p.surface_border};
        border-radius: 7px;
        padding: 6px 14px;
        color: {p.text_primary};
    }}
    QPushButton:hover {{
        background-color: {p.surface_hover};
    }}
    QPushButton:pressed {{
        background-color: {p.surface_active};
    }}
    QPushButton#PrimaryButton {{
        background-color: {p.accent};
        border: 1px solid {p.accent};
        color: #FFFFFF;
        font-weight: 600;
    }}
    QPushButton#PrimaryButton:hover {{
        background-color: {p.accent_hover};
        border-color: {p.accent_hover};
    }}

    /* GroupBox */
    QGroupBox {{
        border: 1px solid {p.divider};
        border-radius: 10px;
        margin-top: 12px;
        padding: 14px 14px 12px 14px;
        font-weight: 600;
        background-color: {p.surface_bg};
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        subcontrol-position: top left;
        left: 12px;
        padding: 0 6px;
        color: {p.text_secondary};
    }}

    /* Menus */
    QMenu {{
        background-color: {p.surface_bg};
        border: 1px solid {p.surface_border};
        border-radius: 8px;
        padding: 5px;
    }}
    QMenu::item {{
        padding: 6px 18px 6px 10px;
        border-radius: 5px;
        color: {p.text_primary};
    }}
    QMenu::item:selected {{
        background-color: {p.accent_soft};
        color: {p.accent};
    }}
    QMenu::separator {{
        height: 1px;
        background: {p.divider};
        margin: 4px 8px;
    }}

    /* Tooltips */
    QToolTip {{
        background-color: {p.scene_pill_bg};
        color: {p.scene_pill_text};
        border: none;
        border-radius: 5px;
        padding: 4px 8px;
        font-size: 11px;
    }}

    /* Scrollbars (6px thin rounded semi-transparent) */
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 2px 1px 2px 1px;
    }}
    QScrollBar::handle:vertical {{
        background: {p.scrollbar};
        min-height: 28px;
        border-radius: 3px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {p.scrollbar_hover};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
        height: 0px;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 8px;
        margin: 1px 2px 1px 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: {p.scrollbar};
        min-width: 28px;
        border-radius: 3px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background: {p.scrollbar_hover};
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        background: transparent;
        width: 0px;
    }}
    """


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
