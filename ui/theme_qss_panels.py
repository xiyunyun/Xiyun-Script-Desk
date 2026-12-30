"""Composition Desk, Updater, AI Assistant Drawer, and About/Changelog QSS builders."""

from __future__ import annotations

from typing import Callable

from ui.theme_palettes import ThemePalette


def build_panels_qss(
    p: ThemePalette,
    s: Callable[..., int],
    sf: Callable[..., str],
    is_dark: bool,
    handle_inner: int,
    handle_outer: int,
    handle_radius: int,
    handle_margin: int,
    slider_min_h: int,
) -> str:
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
    /* Visual Composition Desk */
    #CompDeskSurface {{
        background-color: {"#22242B" if is_dark else "#FFFFFF"};
        border: 1px solid {"rgba(255, 255, 255, 0.14)" if is_dark else "rgba(31, 35, 41, 0.18)"};
        border-radius: {s(12, 8)}px;
    }}
    #CompDeskSurface[expanded="true"] {{
        border-radius: 0px;
    }}
    #CompDeskHeader {{
        background-color: {"#1B1D24" if is_dark else "#F7F5EF"};
        border-bottom: 1px solid {p.divider};
        border-top-left-radius: {s(11, 7)}px;
        border-top-right-radius: {s(11, 7)}px;
    }}
    #CompDeskHeader[expanded="true"] {{
        border-radius: 0px;
    }}
    #CompDeskStatusBar {{
        background-color: {"#1B1D24" if is_dark else "#F7F5EF"};
        border-top: 1px solid {p.divider};
        border-bottom-left-radius: {s(11, 7)}px;
        border-bottom-right-radius: {s(11, 7)}px;
    }}
    #CompDeskStatusBar[expanded="true"] {{
        border-radius: 0px;
    }}
    QToolButton#CompHeaderIconBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: {s(6, 4)}px;
        padding: {s(4, 3)}px;
    }}
    QToolButton#CompHeaderIconBtn:hover {{
        background-color: {p.surface_hover};
        border-color: {p.divider};
    }}
    QToolButton#CompHeaderIconBtn:pressed {{
        background-color: {p.comp_bg};
    }}
    QToolButton#CompHeaderIconBtn:disabled {{
        background-color: transparent;
        border-color: transparent;
    }}
    #CompNavBadge {{
        background-color: {p.surface_hover};
        color: {p.text_secondary};
        border: 1px solid {p.divider};
        border-radius: {s(6, 4)}px;
        padding: {s(1)}px {s(6, 4)}px;
        font-size: {sf(10.5)};
        font-weight: 600;
    }}
    #StoryboardCard {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(10, 6)}px;
    }}
    #StoryboardCard:hover {{
        border-color: {p.comp_border};
        background-color: {p.surface_hover};
    }}
    #StoryboardSceneHdr {{
        color: {p.text_primary};
        font-size: {sf(13)};
        font-weight: 700;
    }}
    #StoryboardShotBadge {{
        background-color: {p.comp_bg};
        color: {p.comp_tag_text};
        border: 1px solid {p.comp_border};
        border-radius: {s(5, 3)}px;
        padding: {s(1)}px {s(6, 4)}px;
        font-size: {sf(10.5)};
        font-weight: 700;
    }}
    #CharDropIndicator {{
        background-color: {p.accent};
        border: none;
        border-radius: 1px;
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
    #CompModeBadge {{
        background-color: {p.surface_hover};
        color: {p.text_secondary};
        border: 1px solid {p.divider};
        border-radius: {s(6, 4)}px;
        padding: {s(1)}px {s(7, 5)}px;
        font-size: {sf(10.5)};
        font-weight: 700;
    }}
    #CompModeBadge[mode="grab"],
    #CompModeBadge[mode="rotate"],
    #CompModeBadge[mode="scale"] {{
        background-color: {p.comp_bg};
        color: {p.comp_tag_text};
        border-color: {p.comp_border};
    }}
    #CompModeBadge[axis="x"] {{
        border-color: #EF4444;
        color: #EF4444;
    }}
    #CompModeBadge[axis="y"] {{
        border-color: #22C55E;
        color: #16A34A;
    }}
    #CompModeBadge[axis="z"] {{
        border-color: #3B82F6;
        color: #2563EB;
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
        border-radius: {s(7, 5)}px;
        padding: {s(2, 1)}px {s(7, 5)}px;
        font-size: {sf(11)};
        font-weight: 600;
        text-align: center;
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
    #CompSlotCard {{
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
    #CompSummarySubLabel {{
        color: {p.text_secondary};
        font-size: {sf(11)};
    }}
    #CompSummaryMeta {{
        color: {p.text_secondary};
        font-size: {sf(10.5)};
        font-weight: 600;
    }}
    #CompSummaryTag {{
        background-color: {p.surface_hover};
        color: {p.text_secondary};
        border: 1px solid {p.divider};
        border-radius: {s(4, 3)}px;
        padding: 0px {s(5, 4)}px;
        font-size: {sf(10)};
        font-weight: 600;
    }}
    #CompSectionCard {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(8, 5)}px;
    }}
    QPushButton#CompSectionHeader {{
        background-color: transparent;
        border: none;
        border-top-left-radius: {s(7, 4)}px;
        border-top-right-radius: {s(7, 4)}px;
        border-bottom-left-radius: {s(7, 4)}px;
        border-bottom-right-radius: {s(7, 4)}px;
        padding: 0px;
        text-align: left;
    }}
    QPushButton#CompSectionHeader[expanded="true"] {{
        border-bottom-left-radius: 0px;
        border-bottom-right-radius: 0px;
    }}
    QPushButton#CompSectionHeader:hover {{
        background-color: {p.surface_hover};
    }}
    QPushButton#CompSectionHeader:pressed {{
        background-color: {p.surface_active};
    }}
    #CompPropPaletteCard {{
        background-color: {p.canvas_bg};
        border: 1px dashed {p.divider};
        border-radius: {s(8, 5)}px;
    }}
    QToolButton#CompPropAddChip {{
        background-color: {p.surface_bg};
        color: {p.text_secondary};
        border: 1px dashed {p.divider};
        border-radius: {s(5, 3)}px;
        padding: {s(2)}px {s(4, 2)}px;
        font-size: {sf(10.5)};
        font-weight: 600;
    }}
    QToolButton#CompPropAddChip:hover {{
        background-color: {p.comp_bg};
        border: 1px solid {p.comp_border};
        color: {p.comp_tag_text};
    }}
    QToolButton#CompPropAddChip:disabled {{
        color: {p.text_muted};
        background-color: {p.surface_hover};
        border-color: {p.divider};
    }}
    #CompEntityListCard {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(8, 5)}px;
    }}
    #CompCountPill {{
        background-color: {p.surface_hover};
        color: {p.text_secondary};
        border: 1px solid {p.divider};
        border-radius: {s(5, 3)}px;
        padding: 0px {s(6, 4)}px;
        font-size: {sf(10)};
        font-weight: 700;
    }}
    QToolButton#CompEntityItemBtn {{
        background-color: {p.canvas_bg};
        color: {p.text_primary};
        border: 1px solid {p.divider};
        border-radius: {s(6, 4)}px;
        padding: {s(2)}px {s(5, 4)}px;
        font-size: {sf(10.5)};
        font-weight: 600;
        text-align: left;
    }}
    QToolButton#CompEntityItemBtn:hover {{
        background-color: {p.surface_hover};
        border-color: {p.comp_border};
        color: {p.comp_tag_text};
    }}
    QToolButton#CompEntityItemBtn:checked {{
        background-color: {p.comp_tag_bg};
        border: 1.5px solid {p.comp_tag_text};
        color: {p.comp_tag_text};
        font-weight: 700;
    }}
    #CompSectionTitle {{
        color: {p.text_primary};
        font-size: {sf(11.5)};
        font-weight: 700;
    }}
    #CompSectionBadge {{
        color: {p.text_muted};
        font-size: {sf(10.5)};
        font-weight: 500;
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
    #CompBlockingFrame {{
        background-color: transparent;
        border: none;
    }}
    #CompBlockingZoomSlider {{
        min-height: {max(18, slider_min_h - 2)}px;
        background: transparent;
    }}
    #CompBlockingZoomSlider::groove:horizontal {{
        height: 4px;
        background: {p.divider};
        border-radius: 2px;
    }}
    #CompBlockingZoomSlider::sub-page:horizontal {{
        background: {p.comp_tag_text};
        border-radius: 2px;
    }}
    #CompBlockingZoomSlider::handle:horizontal {{
        width: {max(8, handle_inner - 2)}px;
        height: {max(8, handle_inner - 2)}px;
        margin: {min(-2, handle_margin + 1)}px 0;
        border-radius: {max(6, handle_radius - 1)}px;
        background: {p.surface_bg};
        border: 2px solid {p.comp_tag_text};
    }}
    #CompBlockingZoomSlider::handle:horizontal:hover {{
        background: {p.comp_tag_text};
    }}
    #CompBlockingZoomBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: {s(5, 3)}px;
        padding: {s(1)}px {s(4, 2)}px;
        color: {p.text_secondary};
        font-size: {sf(10.5)};
        font-weight: 600;
    }}
    #CompBlockingZoomBtn:hover {{
        background-color: {p.comp_bg};
        border-color: {p.comp_border};
        color: {p.comp_tag_text};
    }}
    QToolButton#CompActorPill {{
        background-color: {p.surface_bg};
        color: {p.text_secondary};
        border: 1px solid {p.divider};
        border-radius: {s(6, 4)}px;
        padding: {s(2)}px {s(7, 5)}px;
        font-size: {sf(10.5)};
        font-weight: 600;
    }}
    QToolButton#CompActorPill:hover {{
        border-color: {p.comp_border};
        color: {p.comp_tag_text};
    }}
    QToolButton#CompActorPill:checked {{
        background-color: {p.comp_tag_bg};
        border-color: {p.comp_tag_text};
        color: {p.comp_tag_text};
        font-weight: 700;
    }}
    QToolButton#CompExprPill {{
        background-color: {p.surface_bg};
        color: {p.text_secondary};
        border: 1px solid {p.divider};
        border-radius: {s(6, 4)}px;
        padding: {s(2)}px {s(3, 2)}px;
        font-size: {sf(10.5)};
        font-weight: 600;
    }}
    QToolButton#CompExprPill:hover {{
        border-color: {p.comp_border};
        color: {p.comp_tag_text};
    }}
    QToolButton#CompExprPill:checked {{
        background-color: {p.comp_tag_bg};
        border-color: {p.comp_tag_text};
        color: {p.comp_tag_text};
        font-weight: 700;
    }}
    QToolButton#CompMiniBtn {{
        background-color: {p.surface_bg};
        color: {p.text_secondary};
        border: 1px solid {p.divider};
        border-radius: {s(5, 3)}px;
        padding: {s(2)}px {s(5, 3)}px;
        font-size: {sf(10.5)};
        font-weight: 600;
    }}
    QToolButton#CompMiniBtn:hover {{
        background-color: {p.comp_bg};
        border-color: {p.comp_border};
        color: {p.comp_tag_text};
    }}
    QToolButton#CompMiniBtn:disabled {{
        color: {p.text_muted};
        background-color: {p.surface_hover};
    }}
    QLineEdit#CompScrubEdit {{
        background-color: {p.surface_bg};
        color: {p.text_primary};
        border: 1.5px solid {p.comp_tag_text};
        border-radius: {s(5, 3)}px;
        padding: 0 {s(4, 2)}px;
        font-size: {sf(11)};
        font-weight: 600;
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
    #SidebarPasteBtn {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(6, 4)}px;
        padding: {s(3)}px;
    }}
    #SidebarPasteBtn:hover {{
        border-color: {p.accent};
        background-color: {p.accent_soft};
    }}
    #SidebarSearchBox {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(7, 4)}px;
    }}
    #SidebarSearchBox:hover {{
        border-color: {p.shadow_border};
    }}
    #SidebarSearchEdit {{
        background-color: transparent;
        border: none;
        color: {p.text_primary};
        font-size: {sf(11.5)};
        padding: 0;
    }}
    #SidebarSearchClearBtn {{
        background-color: transparent;
        border: none;
        border-radius: {s(4, 2)}px;
        padding: 2px;
    }}
    #SidebarSearchClearBtn:hover {{
        background-color: {p.surface_hover};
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
    #CharCatBadge {{
        background-color: {p.surface_hover};
        color: {p.text_secondary};
        border: 1px solid {p.divider};
        border-radius: {s(4, 3)}px;
        padding: 0px {s(5, 3)}px;
        font-size: {sf(9.5, 8.5)};
        font-weight: 600;
    }}
    #CharCatBadge[kind="character"] {{
        background-color: {p.accent_soft};
        color: {p.accent};
        border-color: transparent;
    }}
    #CharCatBadge[kind="scene"] {{
        background-color: {p.comp_bg};
        color: {p.comp_tag_text};
        border-color: {p.comp_border};
    }}
    QToolButton#SidebarCatChip {{
        background-color: {p.surface_bg};
        color: {p.text_secondary};
        border: 1px solid {p.divider};
        border-radius: {s(9, 6)}px;
        padding: {s(2, 1)}px {s(7, 5)}px;
        font-size: {sf(10.5)};
        font-weight: 600;
    }}
    QToolButton#SidebarCatChip:hover {{
        border-color: {p.accent};
        color: {p.accent};
        background-color: {p.accent_soft};
    }}
    QToolButton#SidebarCatChip:checked {{
        background-color: {p.accent};
        border-color: {p.accent};
        color: #FFFFFF;
        font-weight: 700;
    }}
    QToolButton#SidebarCatChip[dropTarget="true"] {{
        background-color: {p.drop_bg};
        border: 1.5px dashed {p.accent};
        color: {p.accent};
        font-weight: 700;
    }}
    QToolButton#SidebarCatAddBtn {{
        background-color: transparent;
        color: {p.text_muted};
        border: 1px dashed {p.divider};
        border-radius: {s(9, 6)}px;
        padding: {s(1, 1)}px {s(7, 5)}px;
        font-size: {sf(11)};
        font-weight: 700;
    }}
    QToolButton#SidebarCatAddBtn:hover {{
        border-color: {p.accent};
        color: {p.accent};
        background-color: {p.accent_soft};
    }}
    #SidebarCatEmpty {{
        color: {p.text_muted};
        font-size: {sf(11.5)};
        padding: {s(18, 12)}px {s(10, 6)}px;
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
    QToolButton#BlockDurationPill {{
        background-color: transparent;
        color: {p.text_muted};
        border: 1px solid transparent;
        border-radius: {s(6, 4)}px;
        padding: {s(2, 1)}px {s(5, 3)}px;
        font-size: {sf(10.5)};
        font-weight: 600;
    }}
    QToolButton#BlockDurationPill:hover {{
        background-color: {p.surface_hover};
        border-color: {p.divider};
        color: {p.text_primary};
    }}
    QToolButton#BlockDurationPill[hasDuration="true"] {{
        background-color: {p.camera_tag_bg};
        border: 1px solid {p.camera_border};
        color: {p.camera_bar};
    }}
    QToolButton#BlockDurationPill[hasDuration="true"]:hover {{
        border-color: {p.camera_bar};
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
    #AboutChangelogDivider {{
        background-color: {p.divider};
        border: none;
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

"""
