"""Core shell, navigation, editor, find/replace, backup, and widget QSS builders."""

from __future__ import annotations

from typing import Callable

from ui.theme_palettes import ThemePalette


def build_core_base_qss(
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

    /* Standalone Master-Detail Project Manager Dialog */
    #ProjectHeaderCount {{
        background-color: {p.surface_hover};
        color: {p.text_secondary};
        border: 1px solid {p.divider};
        border-radius: {s(9, 6)}px;
        padding: {s(1, 1)}px {s(8, 6)}px;
        font-size: {sf(11)};
        font-weight: 600;
    }}
    QPushButton#ProjectHeaderBtn {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(7, 5)}px;
        padding: {s(4, 3)}px {s(10, 7)}px;
        font-size: {sf(11.5)};
        font-weight: 600;
        color: {p.text_primary};
    }}
    QPushButton#ProjectHeaderBtn:hover {{
        background-color: {p.surface_hover};
        border-color: {p.accent};
        color: {p.accent};
    }}
    #ProjectHubSplitter::handle {{
        background-color: transparent;
    }}
    #ProjectSearchBox {{
        background-color: {p.input_bg};
        border: 1px solid {p.input_border};
        border-radius: {s(7, 5)}px;
        min-height: {s(29, 25)}px;
    }}
    #ProjectSearchBox:hover {{
        border-color: {p.shadow_border};
    }}
    QLineEdit#ProjectSearchEdit {{
        background-color: transparent;
        border: none;
        padding: 0px;
        font-size: {sf(12)};
        color: {p.text_primary};
    }}
    QToolButton#ProjectFilterChip {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(11, 8)}px;
        padding: {s(3, 2)}px {s(9, 6)}px;
        font-size: {sf(11)};
        font-weight: 600;
        color: {p.text_secondary};
    }}
    QToolButton#ProjectFilterChip:hover {{
        border-color: {p.accent};
        color: {p.accent};
        background-color: {p.accent_soft};
    }}
    QToolButton#ProjectFilterChip:checked {{
        background-color: {p.accent};
        border-color: {p.accent};
        color: #FFFFFF;
        font-weight: 700;
    }}
    #ProjectMatchCount {{
        font-size: {sf(10.5)};
        font-weight: 600;
        color: {p.text_muted};
    }}
    #ProjectListTray {{
        background-color: {p.canvas_bg};
        border: 1px solid {p.divider};
        border-radius: {s(10, 7)}px;
    }}
    #ProjectHubCard {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(10, 7)}px;
    }}
    #ProjectHubCard:hover {{
        background-color: {p.surface_hover};
        border-color: {p.shadow_border};
    }}
    #ProjectHubCard[selected="true"] {{
        background-color: {p.accent_soft};
        border: 1.5px solid {p.accent};
    }}
    #ProjectCardAccentBar {{
        background-color: transparent;
        border: none;
        border-top-left-radius: {s(9, 6)}px;
        border-bottom-left-radius: {s(9, 6)}px;
    }}
    #ProjectCardAccentBar[active="true"] {{
        background-color: {p.comp_tag_text};
    }}
    #ProjectCardAccentBar[selected="true"] {{
        background-color: {p.accent};
    }}
    #ProjectActiveBadge {{
        background-color: {p.comp_bg};
        color: {p.comp_tag_text};
        border: 1px solid {p.comp_border};
        border-radius: {s(5, 4)}px;
        padding: {s(1, 0)}px {s(5, 4)}px;
        font-size: {s(9, 9)}px;
        font-weight: 700;
    }}
    #ProjectCardTitle {{
        font-size: {s(13, 11)}px;
        font-weight: 700;
        color: {p.text_primary};
    }}
    #ProjectCardTitle[active="true"] {{
        color: {p.accent};
    }}
    #ProjectCardTime {{
        font-size: {s(10, 10)}px;
        font-weight: 500;
        color: {p.text_muted};
    }}
    #ProjectCardDesc {{
        font-size: {s(11, 10)}px;
        color: {p.text_secondary};
    }}
    #ProjectCardSnippet {{
        font-size: {s(11, 10)}px;
        color: {p.text_secondary};
    }}
    #ProjectCardSnippet[empty="true"] {{
        color: {p.text_muted};
    }}
    #ProjectCardMoreChip {{
        background-color: {p.surface_hover};
        color: {p.text_secondary};
        border: 1px solid {p.divider};
        border-radius: {s(5, 3)}px;
        padding: {s(1, 1)}px {s(5, 4)}px;
        font-size: {s(10, 9)}px;
        font-weight: 700;
    }}
    #ProjectCardMutedMeta, #ProjectCardStats {{
        font-size: {s(10, 10)}px;
        color: {p.text_muted};
    }}
    #ProjectHubDetailPane {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(10, 7)}px;
    }}
    #ProjectDetailTitle {{
        font-size: {s(16, 13)}px;
        font-weight: 700;
        color: {p.text_primary};
    }}
    #ProjectDetailMeta {{
        font-size: {s(11, 10)}px;
        color: {p.text_secondary};
    }}
    #ProjectDetailSubline {{
        font-size: {s(11, 10)}px;
        color: {p.text_muted};
    }}
    QLineEdit#ProjectDescriptionEdit {{
        background-color: {p.canvas_bg};
        border: 1px solid transparent;
        border-radius: {s(6, 4)}px;
        padding: {s(4, 3)}px {s(8, 6)}px;
        font-size: {s(11, 10)}px;
        color: {p.text_secondary};
    }}
    QLineEdit#ProjectDescriptionEdit:hover {{
        background-color: {p.surface_hover};
        border-color: {p.divider};
    }}
    QLineEdit#ProjectDescriptionEdit:focus {{
        background-color: {p.input_bg};
        border-color: {p.accent};
        color: {p.text_primary};
    }}
    QToolButton#ProjectFolderLinkBtn, QToolButton#ProjectPinBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: {s(5, 4)}px;
        padding: {s(2, 1)}px {s(6, 4)}px;
        font-size: {s(11, 10)}px;
        font-weight: 600;
        color: {p.text_secondary};
    }}
    QToolButton#ProjectFolderLinkBtn:hover, QToolButton#ProjectPinBtn:hover {{
        background-color: {p.surface_hover};
        border-color: {p.divider};
        color: {p.accent};
    }}
    QToolButton#ProjectPinBtn[pinned="true"] {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
        color: {p.accent};
    }}
    #ProjectStatTile {{
        background-color: {p.canvas_bg};
        border: 1px solid {p.divider};
        border-radius: {s(8, 6)}px;
    }}
    #ProjectStatLabel {{
        font-size: {sf(11)};
        font-weight: 600;
        color: {p.text_secondary};
    }}
    #ProjectStatValue {{
        font-size: {sf(18)};
        font-weight: 700;
        color: {p.text_primary};
    }}
    #ProjectStatSub {{
        font-size: {sf(10.5)};
        font-weight: 600;
        color: {p.comp_tag_text};
    }}
    #ProjectDetailSection {{
        background-color: {p.canvas_bg};
        border: 1px solid {p.divider};
        border-radius: {s(9, 6)}px;
    }}
    #ProjectDetailSecTitle {{
        font-size: {sf(12)};
        font-weight: 700;
        color: {p.text_primary};
    }}
    #ProjectDetailSecHint {{
        font-size: {sf(10.5)};
        color: {p.text_muted};
    }}
    #ProjectAssetTile {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(8, 5)}px;
    }}
    #ProjectAssetTile[clickable="true"]:hover {{
        border-color: {p.accent};
        background-color: {p.accent_soft};
    }}
    #ProjectAssetName {{
        font-size: {sf(11)};
        font-weight: 600;
        color: {p.text_primary};
    }}
    #ProjectAssetRefBadge {{
        font-size: {sf(9.5)};
        font-weight: 600;
        color: {p.text_muted};
        background-color: {p.surface_hover};
        border-radius: {s(4, 3)}px;
        padding: 0px {s(5, 3)}px;
    }}
    #ProjectAssetRefBadge[used="true"] {{
        background-color: {p.accent_soft};
        color: {p.accent};
    }}
    #ProjectSceneRow {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(7, 5)}px;
    }}
    #ProjectSceneRowTitle {{
        font-size: {s(12, 10)}px;
        font-weight: 600;
        color: {p.text_primary};
    }}
    #ProjectSceneRowMeta {{
        font-size: {s(10, 10)}px;
        color: {p.text_muted};
    }}
    #ProjectSceneRowSnippet {{
        font-size: {s(11, 10)}px;
        color: {p.text_secondary};
    }}
    #ProjectDetailFooter {{
        background-color: {p.canvas_bg};
        border-top: 1px solid {p.divider};
        border-bottom-left-radius: {s(9, 6)}px;
        border-bottom-right-radius: {s(9, 6)}px;
    }}
    QToolButton#ProjectDetailActionBtn {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(6, 4)}px;
        padding: {s(5, 4)}px {s(9, 6)}px;
        font-size: {sf(11.5)};
        font-weight: 600;
        color: {p.text_primary};
    }}
    QToolButton#ProjectDetailActionBtn:hover {{
        background-color: {p.surface_hover};
        border-color: {p.accent};
        color: {p.accent};
    }}
    QToolButton#ProjectDetailActionBtn:disabled {{
        color: {p.text_muted};
    }}
    QToolButton#ProjectDetailDangerBtn {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(6, 4)}px;
        padding: {s(5, 4)}px {s(7, 5)}px;
    }}
    QToolButton#ProjectDetailDangerBtn:hover {{
        background-color: {p.danger_soft};
        border-color: {p.danger};
    }}
    #ProjectEmptyLabel {{
        font-size: {sf(12)};
        color: {p.text_muted};
        padding: {s(6, 4)}px;
    }}
    #ProjectManagerHint {{
        font-size: {sf(10.5)};
        color: {p.text_muted};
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
    QToolButton#AssetStripCatBtn {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(7, 5)}px;
        padding: {s(2, 1)}px {s(8, 5)}px;
        color: {p.text_secondary};
        font-size: {sf(11)};
        font-weight: 600;
    }}
    QToolButton#AssetStripCatBtn:hover {{
        border-color: {p.accent};
        color: {p.accent};
        background-color: {p.accent_soft};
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
    #PopupSearchBox {{
        background-color: {p.input_bg};
        border: 1px solid {p.input_border};
        border-radius: {s(6, 4)}px;
        margin: {s(2, 1)}px {s(4, 3)}px;
        min-height: {s(24, 21)}px;
    }}
    #PopupSearchBox:hover {{
        border-color: {p.shadow_border};
    }}
    QLineEdit#PopupSearchEdit {{
        background-color: transparent;
        border: none;
        padding: 0px;
        font-size: {sf(11.5)};
        color: {p.text_primary};
    }}
    QToolButton#PopupCatChip {{
        background-color: {p.canvas_bg};
        border: 1px solid {p.divider};
        border-radius: {s(9, 6)}px;
        padding: {s(1, 1)}px {s(7, 5)}px;
        font-size: {sf(10.5)};
        font-weight: 600;
        color: {p.text_secondary};
    }}
    QToolButton#PopupCatChip:hover {{
        border-color: {p.accent};
        color: {p.accent};
        background-color: {p.accent_soft};
    }}
    QToolButton#PopupCatChip:checked {{
        background-color: {p.accent};
        border-color: {p.accent};
        color: #FFFFFF;
        font-weight: 700;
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

"""


def build_core_tail_qss(
    p: ThemePalette,
    s: Callable[..., int],
    sf: Callable[..., str],
    is_dark: bool,
) -> str:
    return f"""
    /* Script-Wide Find & Replace Bar */
    #FindReplaceBar {{
        background-color: {p.surface_bg};
        border-bottom: 1px solid {p.divider};
    }}
    #FindModeTrack {{
        background-color: {p.canvas_bg};
        border: 1px solid {p.divider};
        border-radius: {s(7, 5)}px;
    }}
    QToolButton#FindModeBtn {{
        background-color: transparent;
        border: none;
        border-radius: {s(5, 3)}px;
        padding: {s(2, 1)}px {s(8, 5)}px;
        font-size: {sf(11)};
        font-weight: 600;
        color: {p.text_secondary};
    }}
    QToolButton#FindModeBtn:hover {{
        color: {p.text_primary};
    }}
    QToolButton#FindModeBtn:checked {{
        background-color: {p.surface_bg};
        color: {p.accent};
        font-weight: 700;
    }}
    QPushButton#StyledDropdownBtn {{
        background-color: {p.input_bg};
        border: 1px solid {p.input_border};
        border-radius: {s(7, 5)}px;
        padding: 0px;
        text-align: left;
    }}
    QPushButton#StyledDropdownBtn:hover {{
        border-color: {p.accent};
    }}
    QPushButton#StyledDropdownBtn[menuOpen="true"],
    QPushButton#StyledDropdownBtn:focus {{
        border-color: {p.input_focus};
    }}
    QPushButton#StyledDropdownBtn:disabled {{
        background-color: {p.canvas_bg};
        color: {p.text_muted};
    }}
    #StyledDropdownText {{
        font-size: {sf(12)};
        color: {p.text_primary};
        background: transparent;
    }}
    QLineEdit#FindInput, QLineEdit#ReplaceInput {{
        background-color: {p.input_bg};
        border: 1px solid {p.input_border};
        border-radius: {s(6, 4)}px;
        padding: {s(3, 2)}px {s(9, 6)}px;
        font-size: {sf(12)};
        color: {p.text_primary};
    }}
    QLineEdit#FindInput:focus, QLineEdit#ReplaceInput:focus {{
        border-color: {p.input_focus};
    }}
    #FindCountLabel {{
        font-size: {sf(11)};
        font-weight: 600;
        color: {p.text_secondary};
        padding: 0px {s(4, 2)}px;
    }}
    #FindCountLabel[empty="true"] {{
        color: {p.danger};
    }}
    QToolButton#FindOptionBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: {s(5, 4)}px;
        padding: {s(2, 1)}px {s(6, 4)}px;
        font-size: {sf(11)};
        font-weight: 700;
        color: {p.text_secondary};
    }}
    QToolButton#FindOptionBtn:hover {{
        background-color: {p.surface_hover};
        color: {p.text_primary};
    }}
    QToolButton#FindOptionBtn:checked {{
        background-color: {p.accent_soft};
        border-color: {p.accent};
        color: {p.accent};
    }}
    QToolButton#FindIconBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: {s(5, 4)}px;
        padding: {s(3, 2)}px;
    }}
    QToolButton#FindIconBtn:hover {{
        background-color: {p.surface_hover};
    }}
    QToolButton#FindIconBtn:disabled {{
        opacity: 0.4;
    }}
    QPushButton#FindActionBtn {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(6, 4)}px;
        padding: {s(3, 2)}px {s(10, 6)}px;
        font-size: {sf(11.5)};
        font-weight: 600;
        color: {p.text_primary};
    }}
    QPushButton#FindActionBtn:hover {{
        border-color: {p.accent};
        color: {p.accent};
        background-color: {p.accent_soft};
    }}
    QPushButton#FindActionBtn:disabled {{
        color: {p.text_muted};
    }}

    /* Project Rolling Snapshots Dialog */
    #BackupSubtitle {{
        font-size: {sf(11.5)};
        color: {p.text_secondary};
    }}
    #BackupStatusLabel {{
        font-size: {sf(11.5)};
        font-weight: 600;
        color: {"#5AD0A6" if is_dark else "#1C7557"};
    }}
    #BackupEmptyLabel {{
        font-size: {sf(12)};
        color: {p.text_muted};
    }}
    #BackupRowCard {{
        background-color: {p.surface_bg};
        border: 1px solid {p.divider};
        border-radius: {s(9, 6)}px;
    }}
    #BackupRowCard:hover {{
        border-color: {p.accent};
        background-color: {p.surface_hover};
    }}
    #BackupTimeLabel {{
        font-size: {sf(12.5)};
        font-weight: 700;
        color: {p.text_primary};
    }}
    #BackupMetaLabel {{
        font-size: {sf(11)};
        color: {p.text_secondary};
    }}
    #BackupReasonPill {{
        border-radius: {s(5, 4)}px;
        padding: {s(1, 1)}px {s(6, 4)}px;
        font-size: {sf(10)};
        font-weight: 700;
        background-color: {p.surface_hover};
        color: {p.text_secondary};
        border: 1px solid {p.divider};
    }}
    #BackupReasonPill[reason="manual"] {{
        background-color: {"#17312A" if is_dark else "#E7F6F0"};
        color: {"#6EDCB5" if is_dark else "#1C7557"};
        border: 1px solid {"#2A5F50" if is_dark else "#B6E2D2"};
    }}
    #BackupReasonPill[reason="before_sync"] {{
        background-color: {"#1D2E45" if is_dark else "#E9F1FC"};
        color: {"#7BB4F8" if is_dark else "#2B62A8"};
        border: 1px solid {"#314D72" if is_dark else "#C1D8F6"};
    }}
    #BackupReasonPill[reason="before_restore"] {{
        background-color: {"#382B1B" if is_dark else "#FDF2E3"};
        color: {"#F1B86C" if is_dark else "#9E6316"};
        border: 1px solid {"#614726" if is_dark else "#EDD2AA"};
    }}
    QPushButton#BackupRestoreBtn {{
        background-color: {p.canvas_bg};
        border: 1px solid {p.divider};
        border-radius: {s(6, 4)}px;
        padding: {s(4, 3)}px {s(12, 8)}px;
        font-size: {sf(11.5)};
        font-weight: 600;
        color: {p.text_primary};
    }}
    QPushButton#BackupRestoreBtn:hover {{
        border-color: {p.accent};
        color: {p.accent};
        background-color: {p.accent_soft};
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
