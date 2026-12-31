"""Standalone Master-Detail Project Manager Dialog with search, sorting, filters, and rich preview."""

from __future__ import annotations

import html
import os
import subprocess
import sys
import time
import zlib
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSizePolicy,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.i18n import tr
from core.models import CharacterAsset, ScriptProject
from core.storage import (
    CHARACTER_COLOR_KEYS,
    ProjectAssetDetail,
    ProjectDetail,
    ProjectSummary,
    StorageManager,
)
from ui.icons import get_icon
from ui.theme import get_character_color, theme_manager
from ui.widgets.asset_image_preview_dialog import AssetImagePreviewDialog
from ui.widgets.avatar_label import AvatarLabel
from ui.widgets.custom_dialogs import BaseStyledDialog
from ui.widgets.persistent_popup import PersistentMenu, StyledDropdownButton

PROJECT_FILTER_KEYS: Tuple[str, ...] = (
    "all",
    "recent_7d",
    "has_images",
    "has_3d",
    "has_dialogue",
)

PROJECT_SORT_KEYS: Tuple[str, ...] = (
    "updated_desc",
    "updated_asc",
    "title_asc",
    "scenes_desc",
    "blocks_desc",
    "images_desc",
)


def filter_and_sort_projects(
    projects: List[ProjectSummary],
    query: str = "",
    filter_key: str = "all",
    sort_key: str = "updated_desc",
    now_ts: Optional[float] = None,
) -> List[ProjectSummary]:
    """Pure filter + multi-token search + sort pipeline for ProjectSummary lists."""
    now = float(now_ts) if now_ts is not None else time.time()
    tokens = [tok.strip().lower() for tok in (query or "").split() if tok.strip()]

    out: List[ProjectSummary] = []
    for item in projects:
        if filter_key == "recent_7d":
            if item.updated_at <= 0.0 or (now - item.updated_at) > 7 * 86400.0:
                continue
        elif filter_key == "has_images":
            if item.image_count <= 0:
                continue
        elif filter_key == "has_3d":
            if item.comp_3d_count <= 0:
                continue
        elif filter_key == "has_dialogue":
            if item.dialogue_count <= 0:
                continue

        if tokens:
            haystack_parts = [
                item.title or "",
                item.description or "",
                item.preview_snippet or "",
                " ".join(item.scene_titles or []),
                " ".join(c[2] for c in (item.character_previews or [])),
            ]
            haystack = " ".join(haystack_parts).lower()
            if not all(tok in haystack for tok in tokens):
                continue

        out.append(item)

    if sort_key == "updated_asc":
        out.sort(key=lambda p: (p.updated_at, (p.title or "").lower()))
    elif sort_key == "title_asc":
        out.sort(key=lambda p: ((p.title or "").lower(), -p.updated_at))
    elif sort_key == "scenes_desc":
        out.sort(key=lambda p: (-p.scene_count, -p.block_count, -p.updated_at))
    elif sort_key == "blocks_desc":
        out.sort(key=lambda p: (-p.block_count, -p.dialogue_count, -p.updated_at))
    elif sort_key == "images_desc":
        out.sort(key=lambda p: (-p.image_count, -p.character_count, -p.updated_at))
    else:
        out.sort(key=lambda p: (-p.updated_at, (p.title or "").lower()))

    # Keep pinned projects grouped cleanly at the top while honoring chosen sort within each group
    out.sort(key=lambda p: 0 if p.pinned else 1)
    return out


def _format_relative_time(ts: float, now_ts: Optional[float] = None) -> str:
    if not ts or ts <= 0.0:
        return "—"
    now = float(now_ts) if now_ts is not None else time.time()
    delta = max(0.0, now - ts)
    try:
        dt = datetime.fromtimestamp(ts)
        now_dt = datetime.fromtimestamp(now)
    except (OSError, ValueError, OverflowError):
        return "—"

    if delta < 90:
        return tr("project.time_just_now")
    if delta < 3600:
        return tr("project.time_mins_ago", n=max(1, int(delta // 60)))
    if dt.date() == now_dt.date():
        return tr("project.time_today", hm=dt.strftime("%H:%M"))
    day_diff = (now_dt.date() - dt.date()).days
    if day_diff == 1:
        return tr("project.time_yesterday", hm=dt.strftime("%H:%M"))
    if 1 < day_diff <= 7:
        return tr("project.time_days_ago", n=day_diff)
    if dt.year == now_dt.year:
        return dt.strftime("%m-%d")
    return dt.strftime("%Y-%m-%d")


def _format_full_time(ts: float) -> str:
    if not ts or ts <= 0.0:
        return "—"
    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")
    except (OSError, ValueError, OverflowError):
        return "—"


def _format_duration(sec: float) -> str:
    val = float(sec or 0.0)
    if val <= 0.0:
        return "—"
    if val < 60.0:
        return f"{int(round(val))}s" if abs(val - round(val)) < 1e-4 else f"{val:.1f}s"
    mins = int(val // 60)
    rem = int(round(val - mins * 60))
    if rem == 60:
        mins += 1
        rem = 0
    return f"{mins}m {rem}s" if rem > 0 else f"{mins}m"


def _open_folder_in_explorer(folder: Path) -> None:
    if not folder.exists():
        return
    try:
        if sys.platform == "win32":
            os.startfile(str(folder))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(folder)])
        else:
            subprocess.Popen(["xdg-open", str(folder)])
    except OSError:
        pass


class _ElidedLabel(QLabel):
    """Single-line label that dynamically elides text with '…' to prevent clipping."""

    def __init__(
        self,
        text: str = "",
        parent: Optional[QWidget] = None,
        *,
        elide_mode: Qt.TextElideMode = Qt.TextElideMode.ElideRight,
        auto_tooltip: bool = True,
    ) -> None:
        super().__init__(parent)
        self._full_text = str(text or "")
        self._elide_mode = elide_mode
        self._auto_tooltip = auto_tooltip
        self._base_tooltip = ""
        self.setWordWrap(False)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._update_elided()

    def full_text(self) -> str:
        return self._full_text

    def setText(self, text: str) -> None:  # type: ignore[override]
        self._full_text = str(text or "")
        self._update_elided()

    def setToolTip(self, tip: str) -> None:  # type: ignore[override]
        self._base_tooltip = tip
        super().setToolTip(tip)

    def _update_elided(self) -> None:
        if not self._full_text:
            super().setText("")
            if self._auto_tooltip:
                super().setToolTip(self._base_tooltip)
            return
        avail = self.contentsRect().width()
        if avail <= 4:
            super().setText(self._full_text)
            if self._auto_tooltip:
                super().setToolTip(self._base_tooltip or self._full_text)
            return
        elided = self.fontMetrics().elidedText(self._full_text, self._elide_mode, avail)
        super().setText(elided)
        if self._auto_tooltip:
            if elided != self._full_text:
                super().setToolTip(self._full_text)
            else:
                super().setToolTip(self._base_tooltip)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._update_elided()

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self._update_elided()

    def changeEvent(self, event) -> None:  # type: ignore[override]
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._update_elided()


def _format_card_stats(summary: ProjectSummary) -> str:
    parts: List[str] = []
    if summary.scene_count > 0:
        parts.append(tr("project.chip_scenes", n=summary.scene_count))
    if summary.dialogue_count > 0:
        parts.append(tr("project.chip_dialogue", n=summary.dialogue_count))
    if summary.comp_3d_count > 0:
        parts.append(tr("project.chip_3d", n=summary.comp_3d_count))
    if summary.image_count > 0:
        parts.append(tr("project.chip_images", n=summary.image_count))
    if not parts:
        parts.append(tr("project.chip_blocks", n=summary.block_count))
    return " · ".join(parts)


class _ProjectCardWidget(QFrame):
    """Compact cover-led selectable card in the left Project Library list."""

    clicked = Signal(str)
    double_clicked = Signal(str)
    context_menu_requested = Signal(str, object)  # (project_id, anchor_widget)

    def __init__(
        self,
        summary: ProjectSummary,
        is_active: bool,
        is_selected: bool,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.summary = summary
        self._is_active = is_active
        self._is_selected = is_selected
        self.setObjectName("ProjectHubCard")
        self.setProperty("active", "true" if is_active else "false")
        self.setProperty("selected", "true" if is_selected else "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        p = theme_manager.palette
        s = theme_manager.scaled

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Left accent indicator bar (visible when selected or active)
        self._accent_bar = QFrame(self)
        self._accent_bar.setObjectName("ProjectCardAccentBar")
        self._accent_bar.setFixedWidth(4)
        self._accent_bar.setProperty("selected", "true" if is_selected else "false")
        self._accent_bar.setProperty("active", "true" if is_active else "false")
        outer.addWidget(self._accent_bar)

        body = QWidget(self)
        body.setObjectName("TransparentHost")
        body_lay = QHBoxLayout(body)
        body_lay.setContentsMargins(s(10, 8), s(9, 7), s(12, 9), s(9, 7))
        body_lay.setSpacing(s(11, 8))

        # Representative square cover thumbnail (first valid reference image, or color initial fallback)
        cover_sz = s(48, 42)
        cover_path = Path(summary.cover_image_path) if summary.cover_image_path else None
        if summary.character_previews:
            fallback_color_key = summary.character_previews[0][1]
            fallback_char = (summary.character_previews[0][2] or summary.title or "?")[:1]
        else:
            color_idx = zlib.crc32((summary.id or summary.title).encode("utf-8")) % len(CHARACTER_COLOR_KEYS)
            fallback_color_key = CHARACTER_COLOR_KEYS[color_idx]
            fallback_char = (summary.title.lstrip("【[(《「 ") or summary.title or "?")[:1]
        cover = AvatarLabel(size=cover_sz, radius=s(8, 6), parent=body)
        cover.set_avatar(
            image_path=cover_path,
            fallback_color=get_character_color(fallback_color_key),
            fallback_char=fallback_char or "?",
        )
        body_lay.addWidget(cover, 0, Qt.AlignmentFlag.AlignVCenter)

        # Right column: 2 crisp rows (or 3 compact rows when user set a 1-line summary)
        info_host = QWidget(body)
        info_host.setObjectName("TransparentHost")
        info = QVBoxLayout(info_host)
        info.setContentsMargins(0, 0, 0, 0)
        info.setSpacing(s(3, 2))
        info.addStretch(1)

        # Row 1: optional pin + active badge + single-line elided title + relative timestamp
        hdr = QHBoxLayout()
        hdr.setContentsMargins(0, 0, 0, 0)
        hdr.setSpacing(s(5, 4))

        if summary.pinned:
            pin_sz = s(12, 11)
            pin_lbl = QLabel(info_host)
            pin_lbl.setPixmap(get_icon("pin", p.accent, pin_sz, self).pixmap(QSize(pin_sz, pin_sz)))
            pin_lbl.setFixedSize(pin_sz, pin_sz)
            pin_lbl.setToolTip(tr("project.unpin_short"))
            hdr.addWidget(pin_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        if is_active:
            badge = QLabel(tr("project.active_badge"), info_host)
            badge.setObjectName("ProjectActiveBadge")
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hdr.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)

        self._title_lbl = _ElidedLabel(summary.title, info_host)
        self._title_lbl.setObjectName("ProjectCardTitle")
        self._title_lbl.setProperty("active", "true" if is_active else "false")
        hdr.addWidget(self._title_lbl, 1, Qt.AlignmentFlag.AlignVCenter)

        time_lbl = QLabel(_format_relative_time(summary.updated_at), info_host)
        time_lbl.setObjectName("ProjectCardTime")
        time_lbl.setToolTip(_format_full_time(summary.updated_at))
        time_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        hdr.addWidget(time_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        info.addLayout(hdr)

        # Optional custom 1-line summary written by user
        if summary.description:
            desc_lbl = _ElidedLabel(summary.description, info_host)
            desc_lbl.setObjectName("ProjectCardDesc")
            info.addWidget(desc_lbl)

        # Compact stats row
        meta_lbl = _ElidedLabel(_format_card_stats(summary), info_host)
        meta_lbl.setObjectName("ProjectCardStats")
        meta_lbl.setStyleSheet(f"color: {p.text_muted};")
        info.addWidget(meta_lbl)

        info.addStretch(1)
        body_lay.addWidget(info_host, 1)
        outer.addWidget(body, 1)

    def set_selected(self, selected: bool) -> None:
        val = bool(selected)
        if val == self._is_selected:
            return
        self._is_selected = val
        prop = "true" if val else "false"
        self.setProperty("selected", prop)
        self._accent_bar.setProperty("selected", prop)
        for w in (self, self._accent_bar):
            st = w.style()
            if st is not None:
                st.unpolish(w)
                st.polish(w)
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.summary.id)
            event.accept()
            return
        if event.button() == Qt.MouseButton.RightButton:
            self.clicked.emit(self.summary.id)
            self.context_menu_requested.emit(self.summary.id, self)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.double_clicked.emit(self.summary.id)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class _AssetGalleryTile(QFrame):
    """Clickable thumbnail card in the right Project Detail reference image gallery."""

    preview_requested = Signal(str)  # asset_id

    def __init__(
        self,
        asset: ProjectAssetDetail,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.asset = asset
        self._has_image = (asset.source_path is not None and asset.source_path.is_file()) or (
            asset.thumb_path is not None and asset.thumb_path.is_file()
        )
        self.setObjectName("ProjectAssetTile")
        self.setProperty("clickable", "true" if self._has_image else "false")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        if self._has_image:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setToolTip(f"{asset.name}\n{tr('project.detail_click_preview')}")
        else:
            self.setToolTip(asset.name)

        s = theme_manager.scaled
        lay = QVBoxLayout(self)
        lay.setContentsMargins(s(6, 4), s(6, 4), s(6, 4), s(5, 4))
        lay.setSpacing(4)
        lay.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        av = AvatarLabel(size=s(54, 44), radius=7, parent=self)
        av.set_avatar(
            image_path=asset.thumb_path,
            fallback_color=get_character_color(asset.color_key),
            fallback_char=asset.name[:1] or "?",
        )
        lay.addWidget(av, 0, Qt.AlignmentFlag.AlignHCenter)

        name_lbl = QLabel(asset.name, self)
        name_lbl.setObjectName("ProjectAssetName")
        name_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name_lbl.setMaximumWidth(s(76, 60))
        fm = name_lbl.fontMetrics()
        name_lbl.setText(fm.elidedText(asset.name, Qt.TextElideMode.ElideRight, s(74, 58)))
        lay.addWidget(name_lbl, 0, Qt.AlignmentFlag.AlignHCenter)

        ref_txt = (
            tr("project.detail_asset_refs", n=asset.ref_count)
            if asset.ref_count > 0
            else tr("project.detail_asset_unused")
        )
        ref_lbl = QLabel(ref_txt, self)
        ref_lbl.setObjectName("ProjectAssetRefBadge")
        ref_lbl.setProperty("used", "true" if asset.ref_count > 0 else "false")
        ref_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(ref_lbl, 0, Qt.AlignmentFlag.AlignHCenter)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self._has_image:
            self.preview_requested.emit(self.asset.id)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class ProjectManagerDialog(BaseStyledDialog):
    """Standalone Master-Detail Project Hub: filterable card library on left, rich inspector on right."""

    def __init__(
        self,
        storage: StorageManager,
        active_project_id: Optional[str],
        active_project: Optional[ScriptProject] = None,
        active_project_provider: Optional[Callable[[], Optional[ScriptProject]]] = None,
        on_open_project: Optional[Callable[[str], None]] = None,
        on_new_project: Optional[Callable[[], bool]] = None,
        on_import_project: Optional[Callable[[], bool]] = None,
        on_backups_project: Optional[Callable[[str], None]] = None,
        on_duplicate_project: Optional[Callable[[str], bool]] = None,
        on_rename_project: Optional[Callable[[str], Optional[str]]] = None,
        on_delete_project: Optional[Callable[[str], Tuple[bool, Optional[str]]]] = None,
        on_update_project_meta: Optional[Callable[[str, Optional[str], Optional[bool]], bool]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(tr("project.manager_title"), parent)
        self._storage = storage
        self._active_project_id = active_project_id
        self._active_project = active_project
        self._active_project_provider = active_project_provider
        self._on_open_cb = on_open_project
        self._on_new_cb = on_new_project
        self._on_import_cb = on_import_project
        self._on_backups_cb = on_backups_project
        self._on_duplicate_cb = on_duplicate_project
        self._on_rename_cb = on_rename_project
        self._on_delete_cb = on_delete_project
        self._on_update_meta_cb = on_update_project_meta

        self._all_projects: List[ProjectSummary] = []
        self._filtered_projects: List[ProjectSummary] = []
        self._cards: Dict[str, _ProjectCardWidget] = {}
        self._selected_id: Optional[str] = active_project_id
        self._detail_cache: Dict[str, ProjectDetail] = {}
        self._current_detail: Optional[ProjectDetail] = None
        self._desc_edit: Optional[QLineEdit] = None
        self._active_filter: str = "all"
        self._active_sort: str = "updated_desc"

        s = theme_manager.scaled
        self.setMinimumSize(s(820, 740), s(520, 480))
        self.resize(s(980, 860), s(640, 560))

        self._build_header_actions()
        self._build_body()
        self.reload_projects(preferred_selected_id=active_project_id)

    def _refresh_chrome_theme(self, *_: object) -> None:
        super()._refresh_chrome_theme()
        if not hasattr(self, "_detail_layout"):
            return
        try:
            p = theme_manager.palette
            self._import_btn.setIcon(get_icon("download", p.text_secondary, 13, self))
            self._search_icon.setPixmap(get_icon("search", p.text_muted, 14, self).pixmap(QSize(14, 14)))
            self._search_clear_btn.setIcon(get_icon("win_close", p.text_muted, 11, self))
            self._act_backups_btn.setIcon(get_icon("history", p.text_secondary, 13, self))
            self._act_dup_btn.setIcon(get_icon("copy", p.text_secondary, 13, self))
            self._act_rename_btn.setIcon(get_icon("edit", p.text_secondary, 13, self))
            self._act_delete_btn.setIcon(get_icon("trash", p.danger, 14, self))
            self._rebuild_cards()
            self._render_detail_pane(self._selected_id)
        except RuntimeError:
            pass

    def _build_header_actions(self) -> None:
        header_lay = self._header.layout()
        if not isinstance(header_lay, QHBoxLayout):
            return
        # Insert count pill, Import, and + New right before the close button
        close_idx = max(0, header_lay.count() - 1)
        p = theme_manager.palette

        self._total_badge = QLabel("", self._header)
        self._total_badge.setObjectName("ProjectHeaderCount")
        header_lay.insertWidget(1, self._total_badge, 0, Qt.AlignmentFlag.AlignVCenter)

        close_idx = max(0, header_lay.count() - 1)
        self._import_btn = QPushButton(tr("topbar.import_project"), self._header)
        self._import_btn.setObjectName("ProjectHeaderBtn")
        self._import_btn.setIcon(get_icon("download", p.text_secondary, 13, self))
        self._import_btn.setIconSize(QSize(13, 13))
        self._import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._import_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._import_btn.clicked.connect(self._handle_import)
        header_lay.insertWidget(close_idx, self._import_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        close_idx = max(0, header_lay.count() - 1)
        self._new_btn = QPushButton(f"+ {tr('topbar.new_project')}", self._header)
        self._new_btn.setObjectName("PrimaryButton")
        self._new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._new_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._new_btn.clicked.connect(self._handle_new)
        header_lay.insertWidget(close_idx, self._new_btn, 0, Qt.AlignmentFlag.AlignVCenter)

    def _build_body(self) -> None:
        p = theme_manager.palette
        s = theme_manager.scaled
        self.content_layout.setContentsMargins(s(14, 10), s(10, 8), s(14, 10), s(10, 8))
        self.content_layout.setSpacing(s(8, 6))

        splitter = QSplitter(Qt.Orientation.Horizontal, self._body_widget)
        splitter.setObjectName("ProjectHubSplitter")
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(s(10, 8))

        # ==================== LEFT PANE: Search, Sort, Filter, Card List ====================
        left_pane = QWidget(splitter)
        left_pane.setObjectName("ProjectHubLeftPane")
        left_pane.setMinimumWidth(s(360, 310))
        left_lay = QVBoxLayout(left_pane)
        left_lay.setContentsMargins(0, 0, s(4, 2), 0)
        left_lay.setSpacing(s(8, 6))

        # Search + Sort Row
        ctrl_row = QHBoxLayout()
        ctrl_row.setContentsMargins(0, 0, 0, 0)
        ctrl_row.setSpacing(6)

        search_box = QFrame(left_pane)
        search_box.setObjectName("ProjectSearchBox")
        sb_lay = QHBoxLayout(search_box)
        sb_lay.setContentsMargins(s(9, 7), s(3, 2), s(6, 4), s(3, 2))
        sb_lay.setSpacing(6)

        self._search_icon = QLabel(search_box)
        self._search_icon.setPixmap(get_icon("search", p.text_muted, 14, self).pixmap(QSize(14, 14)))
        sb_lay.addWidget(self._search_icon, 0, Qt.AlignmentFlag.AlignVCenter)

        self._search_edit = QLineEdit(search_box)
        self._search_edit.setObjectName("ProjectSearchEdit")
        self._search_edit.setPlaceholderText(tr("project.search_placeholder"))
        self._search_edit.textChanged.connect(self._apply_filters)
        sb_lay.addWidget(self._search_edit, 1)

        self._search_clear_btn = QToolButton(search_box)
        self._search_clear_btn.setObjectName("SidebarSearchClearBtn")
        self._search_clear_btn.setIcon(get_icon("win_close", p.text_muted, 11, self))
        self._search_clear_btn.setIconSize(QSize(11, 11))
        self._search_clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._search_clear_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._search_clear_btn.hide()
        self._search_clear_btn.clicked.connect(self._search_edit.clear)
        sb_lay.addWidget(self._search_clear_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        ctrl_row.addWidget(search_box, 1)

        self._sort_combo = StyledDropdownButton(
            parent=left_pane,
            min_menu_width=s(160, 140),
        )
        self._sort_combo.setMinimumWidth(s(132, 114))
        for sk in PROJECT_SORT_KEYS:
            self._sort_combo.addItem(tr(f"project.sort.{sk}"), userData=sk)
        self._sort_combo.currentIndexChanged.connect(self._on_sort_changed)
        ctrl_row.addWidget(self._sort_combo, 0)
        left_lay.addLayout(ctrl_row)

        # Smart Filter Chips Row
        filter_row = QHBoxLayout()
        filter_row.setContentsMargins(0, 0, 0, 0)
        filter_row.setSpacing(5)
        self._filter_btns: Dict[str, QToolButton] = {}
        for fk in PROJECT_FILTER_KEYS:
            fb = QToolButton(left_pane)
            fb.setObjectName("ProjectFilterChip")
            fb.setText(tr(f"project.filter.{fk}"))
            fb.setCheckable(True)
            fb.setChecked(fk == self._active_filter)
            fb.setCursor(Qt.CursorShape.PointingHandCursor)
            fb.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            fb.clicked.connect(lambda _c=False, k=fk: self._set_filter(k))
            filter_row.addWidget(fb, 0)
            self._filter_btns[fk] = fb
        filter_row.addStretch(1)
        self._match_lbl = QLabel("", left_pane)
        self._match_lbl.setObjectName("ProjectMatchCount")
        filter_row.addWidget(self._match_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        left_lay.addLayout(filter_row)

        # Scrollable Recessed Card Tray
        self._list_frame = QFrame(left_pane)
        self._list_frame.setObjectName("ProjectListTray")
        tray_lay = QVBoxLayout(self._list_frame)
        tray_lay.setContentsMargins(s(6, 5), s(6, 5), s(4, 3), s(6, 5))
        tray_lay.setSpacing(0)

        self._list_scroll = QScrollArea(self._list_frame)
        self._list_scroll.setObjectName("TransparentScroll")
        self._list_scroll.setWidgetResizable(True)
        self._list_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._list_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._list_host = QWidget(self._list_scroll)
        self._list_host.setObjectName("TransparentHost")
        self._list_layout = QVBoxLayout(self._list_host)
        self._list_layout.setContentsMargins(2, 2, 4, 4)
        self._list_layout.setSpacing(s(8, 6))
        self._list_scroll.setWidget(self._list_host)
        tray_lay.addWidget(self._list_scroll, 1)

        left_lay.addWidget(self._list_frame, 1)
        splitter.addWidget(left_pane)

        # ==================== RIGHT PANE: Selected Project Detail Inspector ====================
        right_pane = QFrame(splitter)
        right_pane.setObjectName("ProjectHubDetailPane")
        right_pane.setMinimumWidth(s(360, 320))
        right_lay = QVBoxLayout(right_pane)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(0)

        self._detail_scroll = QScrollArea(right_pane)
        self._detail_scroll.setObjectName("TransparentScroll")
        self._detail_scroll.setWidgetResizable(True)
        self._detail_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._detail_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._detail_host = QWidget(self._detail_scroll)
        self._detail_host.setObjectName("TransparentHost")
        self._detail_layout = QVBoxLayout(self._detail_host)
        self._detail_layout.setContentsMargins(s(16, 12), s(14, 10), s(14, 10), s(14, 10))
        self._detail_layout.setSpacing(s(12, 9))
        self._detail_scroll.setWidget(self._detail_host)
        right_lay.addWidget(self._detail_scroll, 1)

        # Pinned Bottom Action Bar
        self._detail_footer = QFrame(right_pane)
        self._detail_footer.setObjectName("ProjectDetailFooter")
        f_lay = QHBoxLayout(self._detail_footer)
        f_lay.setContentsMargins(s(14, 10), s(10, 8), s(14, 10), s(10, 8))
        f_lay.setSpacing(6)

        self._act_backups_btn = QToolButton(self._detail_footer)
        self._act_backups_btn.setObjectName("ProjectDetailActionBtn")
        self._act_backups_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._act_backups_btn.setIcon(get_icon("history", p.text_secondary, 13, self))
        self._act_backups_btn.setIconSize(QSize(13, 13))
        self._act_backups_btn.setText(tr("project.action_backups"))
        self._act_backups_btn.setToolTip(tr("backup.tooltip"))
        self._act_backups_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._act_backups_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._act_backups_btn.clicked.connect(self._handle_backups)
        f_lay.addWidget(self._act_backups_btn)

        self._act_dup_btn = QToolButton(self._detail_footer)
        self._act_dup_btn.setObjectName("ProjectDetailActionBtn")
        self._act_dup_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._act_dup_btn.setIcon(get_icon("copy", p.text_secondary, 13, self))
        self._act_dup_btn.setIconSize(QSize(13, 13))
        self._act_dup_btn.setText(tr("project.action_duplicate"))
        self._act_dup_btn.setToolTip(tr("project.duplicate"))
        self._act_dup_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._act_dup_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._act_dup_btn.clicked.connect(self._handle_duplicate)
        f_lay.addWidget(self._act_dup_btn)

        self._act_rename_btn = QToolButton(self._detail_footer)
        self._act_rename_btn.setObjectName("ProjectDetailActionBtn")
        self._act_rename_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._act_rename_btn.setIcon(get_icon("edit", p.text_secondary, 13, self))
        self._act_rename_btn.setIconSize(QSize(13, 13))
        self._act_rename_btn.setText(tr("project.action_rename"))
        self._act_rename_btn.setToolTip(tr("project.rename"))
        self._act_rename_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._act_rename_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._act_rename_btn.clicked.connect(self._handle_rename)
        f_lay.addWidget(self._act_rename_btn)

        self._act_delete_btn = QToolButton(self._detail_footer)
        self._act_delete_btn.setObjectName("ProjectDetailDangerBtn")
        self._act_delete_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self._act_delete_btn.setIcon(get_icon("trash", p.danger, 14, self))
        self._act_delete_btn.setIconSize(QSize(14, 14))
        self._act_delete_btn.setToolTip(tr("project.delete"))
        self._act_delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._act_delete_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._act_delete_btn.clicked.connect(self._handle_delete)
        f_lay.addWidget(self._act_delete_btn)

        f_lay.addStretch(1)

        self._open_btn = QPushButton(tr("project.open_script"), self._detail_footer)
        self._open_btn.setObjectName("PrimaryButton")
        self._open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._open_btn.clicked.connect(self._handle_open_selected)
        f_lay.addWidget(self._open_btn)

        right_lay.addWidget(self._detail_footer, 0)
        splitter.addWidget(right_pane)
        splitter.setStretchFactor(0, 10)
        splitter.setStretchFactor(1, 11)
        splitter.setSizes([s(440, 390), s(510, 440)])

        self.content_layout.addWidget(splitter, 1)

        # Subtle bottom hint + resize grip
        bottom_bar = QHBoxLayout()
        bottom_bar.setContentsMargins(2, 0, 0, 0)
        bottom_bar.setSpacing(8)
        hint_lbl = QLabel(tr("project.manager_hint"), self._body_widget)
        hint_lbl.setObjectName("ProjectManagerHint")
        bottom_bar.addWidget(hint_lbl, 1, Qt.AlignmentFlag.AlignVCenter)
        grip = QSizeGrip(self._body_widget)
        bottom_bar.addWidget(grip, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)
        self.content_layout.addLayout(bottom_bar)

    # ---- Data Loading, Filtering & Rendering ----
    def reload_projects(
        self,
        preferred_selected_id: Optional[str] = None,
        active_project: Optional[ScriptProject] = None,
        active_project_id: Optional[str] = None,
    ) -> None:
        if active_project is not None:
            self._active_project = active_project
        elif self._active_project_provider is not None:
            self._active_project = self._active_project_provider()
        if active_project_id is not None:
            self._active_project_id = active_project_id
        elif self._active_project is not None:
            self._active_project_id = self._active_project.id

        self._detail_cache.clear()
        self._all_projects = self._storage.list_projects()
        if self._active_project is not None:
            live_sum = self._storage.build_project_summary(self._active_project)
            replaced = False
            for idx, item in enumerate(self._all_projects):
                if item.id == live_sum.id:
                    self._all_projects[idx] = live_sum
                    replaced = True
                    break
            if not replaced:
                self._all_projects.insert(0, live_sum)

        self._total_badge.setText(tr("project.total_count", n=len(self._all_projects)))
        if preferred_selected_id is not None:
            self._selected_id = preferred_selected_id
        self._apply_filters()

    def _set_filter(self, filter_key: str) -> None:
        self._active_filter = filter_key
        for fk, btn in self._filter_btns.items():
            btn.setChecked(fk == filter_key)
        self._apply_filters()

    def _on_sort_changed(self, _index: int) -> None:
        data = self._sort_combo.currentData()
        if data:
            self._active_sort = str(data)
        self._apply_filters()

    def _reset_filters(self) -> None:
        self._search_edit.blockSignals(True)
        self._search_edit.clear()
        self._search_edit.blockSignals(False)
        self._active_filter = "all"
        for fk, btn in self._filter_btns.items():
            btn.setChecked(fk == "all")
        self._apply_filters()

    def _create_list_host(self) -> QWidget:
        s = theme_manager.scaled
        host = QWidget()
        host.setObjectName("TransparentHost")
        lay = QVBoxLayout(host)
        lay.setContentsMargins(2, 2, 4, 4)
        lay.setSpacing(s(8, 6))
        lay.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self._list_host = host
        self._list_layout = lay
        return host

    def _attach_list_host(self, host: QWidget) -> None:
        self._list_layout.activate()
        host.adjustSize()
        old = self._list_scroll.takeWidget()
        if old is not None:
            old.hide()
            old.deleteLater()
        self._list_scroll.setWidget(host)

    def _create_detail_host(self) -> QWidget:
        s = theme_manager.scaled
        host = QWidget()
        host.setObjectName("TransparentHost")
        lay = QVBoxLayout(host)
        lay.setContentsMargins(s(16, 12), s(14, 10), s(14, 10), s(14, 10))
        lay.setSpacing(s(12, 9))
        lay.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self._detail_host = host
        self._detail_layout = lay
        return host

    def _attach_detail_host(self, host: QWidget) -> None:
        self._detail_layout.activate()
        host.adjustSize()
        old = self._detail_scroll.takeWidget()
        if old is not None:
            old.hide()
            old.deleteLater()
        self._detail_scroll.setWidget(host)

    def _apply_filters(self) -> None:
        query = self._search_edit.text().strip()
        self._search_clear_btn.setVisible(bool(query))

        self._filtered_projects = filter_and_sort_projects(
            self._all_projects,
            query=query,
            filter_key=self._active_filter,
            sort_key=self._active_sort,
        )

        total_n = len(self._all_projects)
        shown_n = len(self._filtered_projects)
        if query or self._active_filter != "all":
            self._match_lbl.setText(tr("project.match_count", shown=shown_n, total=total_n))
            self._match_lbl.show()
        else:
            self._match_lbl.hide()

        # Keep selection valid if still visible; else select active or first filtered
        visible_ids = [item.id for item in self._filtered_projects]
        if self._selected_id not in visible_ids:
            if self._active_project_id in visible_ids:
                self._selected_id = self._active_project_id
            elif visible_ids:
                self._selected_id = visible_ids[0]
            else:
                self._selected_id = None

        self._rebuild_cards()
        self._render_detail_pane(self._selected_id)
        if self._selected_id and self._selected_id in self._cards:
            target_id = self._selected_id
            QTimer.singleShot(0, lambda tid=target_id: self._scroll_card_into_view(tid))

    def _scroll_card_into_view(self, project_id: str) -> None:
        try:
            card = self._cards.get(project_id)
            if card is not None:
                self._list_scroll.ensureWidgetVisible(card, 0, 12)
        except RuntimeError:
            pass

    def _rebuild_cards(self) -> None:
        self._cards.clear()
        host = self._create_list_host()

        if not self._filtered_projects:
            empty_box = QWidget(host)
            e_lay = QVBoxLayout(empty_box)
            e_lay.setContentsMargins(20, 48, 20, 24)
            e_lay.setSpacing(10)
            e_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

            ico = QLabel(empty_box)
            ico.setPixmap(get_icon("folder", theme_manager.palette.text_muted, 28, self).pixmap(QSize(28, 28)))
            e_lay.addWidget(ico, 0, Qt.AlignmentFlag.AlignHCenter)

            msg = QLabel(
                tr("project.empty_filtered") if self._all_projects else tr("project.empty_all"),
                empty_box,
            )
            msg.setObjectName("ProjectEmptyLabel")
            msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
            msg.setWordWrap(True)
            e_lay.addWidget(msg)

            if self._all_projects and (self._search_edit.text().strip() or self._active_filter != "all"):
                reset_btn = QPushButton(tr("project.reset_filters"), empty_box)
                reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                reset_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                reset_btn.clicked.connect(self._reset_filters)
                e_lay.addWidget(reset_btn, 0, Qt.AlignmentFlag.AlignHCenter)

            self._list_layout.addWidget(empty_box)
            self._list_layout.addStretch(1)
            self._attach_list_host(host)
            return

        for summary in self._filtered_projects:
            card = _ProjectCardWidget(
                summary=summary,
                is_active=(summary.id == self._active_project_id),
                is_selected=(summary.id == self._selected_id),
                parent=host,
            )
            card.clicked.connect(self._on_card_selected)
            card.double_clicked.connect(self._on_card_double_clicked)
            card.context_menu_requested.connect(self._open_card_context_menu)
            self._list_layout.addWidget(card)
            self._cards[summary.id] = card

        self._list_layout.addStretch(1)
        self._attach_list_host(host)

    def _on_card_selected(self, project_id: str) -> None:
        if project_id == self._selected_id and self._current_detail is not None and self._current_detail.id == project_id:
            return
        old_id = self._selected_id
        self._selected_id = project_id
        if old_id and old_id in self._cards:
            self._cards[old_id].set_selected(False)
        if project_id in self._cards:
            self._cards[project_id].set_selected(True)
            self._list_scroll.ensureWidgetVisible(self._cards[project_id], 0, 24)
        self._render_detail_pane(project_id)

    def _on_card_double_clicked(self, project_id: str) -> None:
        self._selected_id = project_id
        self._handle_open_selected()

    def _open_card_context_menu(self, project_id: str, anchor: QWidget) -> None:
        p = theme_manager.palette

        def _populate(menu: PersistentMenu) -> None:
            is_cur = (project_id == self._active_project_id)
            target_sum = next((x for x in self._all_projects if x.id == project_id), None)
            is_pinned = bool(target_sum.pinned) if target_sum is not None else False
            if not is_cur:
                menu.add_item(
                    tr("project.open_script"),
                    callback=lambda: self._open_project_id(project_id),
                    icon=get_icon("external_link", p.accent, 13, self),
                )
                menu.add_separator()
            menu.add_item(
                tr("project.unpin") if is_pinned else tr("project.pin"),
                callback=lambda: self._handle_toggle_pin(project_id),
                icon=get_icon("pin", p.accent if is_pinned else p.text_secondary, 13, self),
            )
            menu.add_item(
                tr("backup.tooltip"),
                callback=lambda: self._handle_backups(project_id),
                icon=get_icon("history", p.text_secondary, 13, self),
            )
            menu.add_item(
                tr("project.duplicate"),
                callback=lambda: self._handle_duplicate(project_id),
                icon=get_icon("copy", p.text_secondary, 13, self),
            )
            menu.add_item(
                tr("project.rename"),
                callback=lambda: self._handle_rename(project_id),
                icon=get_icon("edit", p.text_secondary, 13, self),
            )
            menu.add_item(
                tr("project.open_folder"),
                callback=lambda: _open_folder_in_explorer(self._storage.project_dir(project_id)),
                icon=get_icon("folder", p.text_secondary, 13, self),
            )
            menu.add_separator()
            menu.add_item(
                tr("project.delete"),
                callback=lambda: self._handle_delete(project_id),
                icon=get_icon("trash", p.danger, 13, self),
                danger=True,
            )

        PersistentMenu.toggle_for(anchor, _populate, prefer_above=False, min_width=176)

    def _get_project_detail(self, project_id: str) -> Optional[ProjectDetail]:
        cached = self._detail_cache.get(project_id)
        if cached is not None:
            return cached
        if self._active_project is not None and self._active_project.id == project_id:
            detail = self._storage.build_project_detail(self._active_project)
        else:
            detail = self._storage.load_project_detail(project_id)
        if detail is not None:
            self._detail_cache[project_id] = detail
        return detail

    def _make_stat_tile(
        self,
        icon_name: str,
        value_text: str,
        label_text: str,
        sub_text: str = "",
    ) -> QFrame:
        p = theme_manager.palette
        s = theme_manager.scaled
        tile = QFrame(self._detail_host)
        tile.setObjectName("ProjectStatTile")
        tile.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        t_lay = QVBoxLayout(tile)
        t_lay.setContentsMargins(s(10, 8), s(8, 6), s(10, 8), s(8, 6))
        t_lay.setSpacing(2)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(5)
        ico = QLabel(tile)
        ico.setPixmap(get_icon(icon_name, p.accent, 13, self).pixmap(QSize(13, 13)))
        top.addWidget(ico, 0, Qt.AlignmentFlag.AlignVCenter)
        lbl = QLabel(label_text, tile)
        lbl.setObjectName("ProjectStatLabel")
        top.addWidget(lbl, 1, Qt.AlignmentFlag.AlignVCenter)
        t_lay.addLayout(top)

        val_row = QHBoxLayout()
        val_row.setContentsMargins(0, 2, 0, 0)
        val_row.setSpacing(5)
        val = QLabel(value_text, tile)
        val.setObjectName("ProjectStatValue")
        val_row.addWidget(val, 0, Qt.AlignmentFlag.AlignBaseline)
        if sub_text:
            sub = QLabel(sub_text, tile)
            sub.setObjectName("ProjectStatSub")
            val_row.addWidget(sub, 1, Qt.AlignmentFlag.AlignBaseline)
        else:
            val_row.addStretch(1)
        t_lay.addLayout(val_row)
        return tile

    def _render_detail_pane(self, project_id: Optional[str]) -> None:
        host = self._create_detail_host()
        self._current_detail = None
        self._desc_edit = None

        detail = self._get_project_detail(project_id) if project_id else None
        self._current_detail = detail

        for btn in (self._act_backups_btn, self._act_dup_btn, self._act_rename_btn, self._act_delete_btn, self._open_btn):
            btn.setEnabled(detail is not None)

        if detail is None:
            empty = QLabel(tr("project.detail_empty"), host)
            empty.setObjectName("ProjectEmptyLabel")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setWordWrap(True)
            self._detail_layout.addStretch(1)
            self._detail_layout.addWidget(empty)
            self._detail_layout.addStretch(1)
            self._open_btn.setText(tr("project.open_script"))
            self._attach_detail_host(host)
            return

        p = theme_manager.palette
        s = theme_manager.scaled
        is_active = (detail.id == self._active_project_id)

        self._open_btn.setText(
            tr("project.return_to_editor") if is_active else tr("project.open_script")
        )

        # ---- 1. Hero Header ----
        hero = QVBoxLayout()
        hero.setSpacing(4)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)

        title_lbl = QLabel(detail.title, self._detail_host)
        title_lbl.setObjectName("ProjectDetailTitle")
        title_lbl.setWordWrap(True)
        title_row.addWidget(title_lbl, 1)

        if is_active:
            act_pill = QLabel(tr("project.active_editing"), self._detail_host)
            act_pill.setObjectName("ProjectActiveBadge")
            title_row.addWidget(act_pill, 0, Qt.AlignmentFlag.AlignTop)
        hero.addLayout(title_row)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(6)
        time_str = tr("project.detail_updated", time=_format_full_time(detail.updated_at))
        bk_str = tr("project.detail_backups", n=detail.backup_count)
        meta_lbl = QLabel(f"{time_str}  ·  {bk_str}", self._detail_host)
        meta_lbl.setObjectName("ProjectDetailMeta")
        meta_row.addWidget(meta_lbl, 1)

        pin_btn = QToolButton(self._detail_host)
        pin_btn.setObjectName("ProjectPinBtn")
        pin_btn.setProperty("pinned", "true" if detail.pinned else "false")
        pin_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        pin_btn.setIcon(get_icon("pin", p.accent if detail.pinned else p.text_secondary, 12, self))
        pin_btn.setIconSize(QSize(12, 12))
        pin_btn.setText(tr("project.unpin_short") if detail.pinned else tr("project.pinned_short"))
        pin_btn.setToolTip(tr("project.unpin") if detail.pinned else tr("project.pin"))
        pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        pin_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        pin_btn.clicked.connect(lambda _c=False, pid=detail.id: self._handle_toggle_pin(pid))
        meta_row.addWidget(pin_btn, 0)

        folder_btn = QToolButton(self._detail_host)
        folder_btn.setObjectName("ProjectFolderLinkBtn")
        folder_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        folder_btn.setIcon(get_icon("folder", p.text_secondary, 12, self))
        folder_btn.setIconSize(QSize(12, 12))
        folder_btn.setText(tr("project.open_folder"))
        folder_btn.setToolTip(str(detail.folder_path))
        folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        folder_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        folder_btn.clicked.connect(lambda _c=False, fp=detail.folder_path: _open_folder_in_explorer(fp))
        meta_row.addWidget(folder_btn, 0)
        hero.addLayout(meta_row)

        desc_edit = QLineEdit(self._detail_host)
        desc_edit.setObjectName("ProjectDescriptionEdit")
        desc_edit.setMaxLength(160)
        desc_edit.setClearButtonEnabled(True)
        desc_edit.setPlaceholderText(tr("project.description_placeholder"))
        desc_edit.setText(detail.description)
        desc_edit.editingFinished.connect(
            lambda pid=detail.id, ed=desc_edit: self._handle_description_committed(pid, ed)
        )
        self._desc_edit = desc_edit
        hero.addWidget(desc_edit)

        self._detail_layout.addLayout(hero)

        # ---- 2. Metrics Grid (2x2) + Secondary Summary ----
        stats_grid = QGridLayout()
        stats_grid.setContentsMargins(0, 0, 0, 0)
        stats_grid.setHorizontalSpacing(s(8, 6))
        stats_grid.setVerticalSpacing(s(8, 6))
        stats_grid.setColumnStretch(0, 1)
        stats_grid.setColumnStretch(1, 1)

        shot_sub = tr("project.detail_3d_sub", n=detail.comp_3d_count) if detail.comp_3d_count > 0 else ""
        stats_grid.addWidget(
            self._make_stat_tile("clapperboard", str(detail.scene_count), tr("project.stat_scenes")),
            0, 0,
        )
        stats_grid.addWidget(
            self._make_stat_tile("message", str(detail.dialogue_count), tr("project.stat_dialogue")),
            0, 1,
        )
        stats_grid.addWidget(
            self._make_stat_tile("composition", str(detail.shot_count), tr("project.stat_shots"), shot_sub),
            1, 0,
        )
        stats_grid.addWidget(
            self._make_stat_tile("clock", _format_duration(detail.total_duration_sec), tr("project.stat_duration")),
            1, 1,
        )
        self._detail_layout.addLayout(stats_grid)

        img_n = sum(1 for a in detail.assets if a.thumb_path is not None)
        summary_line = QLabel(
            tr(
                "project.detail_breakdown",
                blocks=detail.block_count,
                words=detail.text_char_count,
                assets=len(detail.assets),
                images=img_n,
            ),
            self._detail_host,
        )
        summary_line.setObjectName("ProjectDetailSubline")
        self._detail_layout.addWidget(summary_line)

        # ---- 3. Reference Images & Cast Gallery ----
        asset_sec = QFrame(self._detail_host)
        asset_sec.setObjectName("ProjectDetailSection")
        asset_sec.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        as_lay = QVBoxLayout(asset_sec)
        as_lay.setContentsMargins(s(12, 9), s(10, 8), s(12, 9), s(10, 8))
        as_lay.setSpacing(s(8, 6))

        as_hdr = QHBoxLayout()
        as_hdr.setSpacing(6)
        as_title = QLabel(
            tr("project.detail_assets_title", n=len(detail.assets)),
            asset_sec,
        )
        as_title.setObjectName("ProjectDetailSecTitle")
        as_hdr.addWidget(as_title, 1)
        if img_n > 0:
            as_hint = QLabel(tr("project.detail_click_preview"), asset_sec)
            as_hint.setObjectName("ProjectDetailSecHint")
            as_hdr.addWidget(as_hint, 0)
        as_lay.addLayout(as_hdr)

        if detail.assets:
            gal_grid = QGridLayout()
            gal_grid.setContentsMargins(0, 0, 0, 0)
            gal_grid.setHorizontalSpacing(s(6, 5))
            gal_grid.setVerticalSpacing(s(6, 5))
            cols = 4
            for c in range(cols):
                gal_grid.setColumnStretch(c, 1)
            for idx, asset in enumerate(detail.assets[:16]):
                tile = _AssetGalleryTile(asset, asset_sec)
                tile.preview_requested.connect(self._on_preview_asset)
                gal_grid.addWidget(tile, idx // cols, idx % cols)
            as_lay.addLayout(gal_grid)
            if len(detail.assets) > 16:
                more_as = QLabel(
                    tr("project.detail_assets_more", n=len(detail.assets) - 16),
                    asset_sec,
                )
                more_as.setObjectName("ProjectDetailSecHint")
                more_as.setAlignment(Qt.AlignmentFlag.AlignRight)
                as_lay.addWidget(more_as)
        else:
            no_as = QLabel(tr("project.detail_no_assets"), asset_sec)
            no_as.setObjectName("ProjectEmptyLabel")
            as_lay.addWidget(no_as)

        self._detail_layout.addWidget(asset_sec)

        # ---- 4. Scene Outline / Script Preview ----
        outline_sec = QFrame(self._detail_host)
        outline_sec.setObjectName("ProjectDetailSection")
        outline_sec.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        ol_lay = QVBoxLayout(outline_sec)
        ol_lay.setContentsMargins(s(12, 9), s(10, 8), s(12, 9), s(10, 8))
        ol_lay.setSpacing(s(6, 5))

        if detail.scenes:
            ol_title = QLabel(
                tr("project.detail_scenes_title", n=len(detail.scenes)),
                outline_sec,
            )
            ol_title.setObjectName("ProjectDetailSecTitle")
            ol_lay.addWidget(ol_title)

            for sc in detail.scenes[:12]:
                row_card = QFrame(outline_sec)
                row_card.setObjectName("ProjectSceneRow")
                row_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                rc_lay = QVBoxLayout(row_card)
                rc_lay.setContentsMargins(s(8, 6), s(6, 5), s(8, 6), s(6, 5))
                rc_lay.setSpacing(3)

                r_top = QHBoxLayout()
                r_top.setSpacing(6)
                code_lbl = QLabel(sc.code, row_card)
                code_lbl.setObjectName("SceneJumpCode")
                r_top.addWidget(code_lbl, 0)

                st_lbl = _ElidedLabel(sc.title or tr("block.scene"), row_card)
                st_lbl.setObjectName("ProjectSceneRowTitle")
                r_top.addWidget(st_lbl, 1)

                sc_bits = [tr("project.chip_blocks", n=sc.block_count)]
                if sc.shot_count > 0:
                    sc_bits.append(tr("project.chip_shots", n=sc.shot_count))
                if sc.duration_sec > 0.0:
                    sc_bits.append(_format_duration(sc.duration_sec))
                sc_meta = QLabel(" · ".join(sc_bits), row_card)
                sc_meta.setObjectName("ProjectSceneRowMeta")
                r_top.addWidget(sc_meta, 0)
                rc_lay.addLayout(r_top)

                if sc.first_line:
                    ex_lbl = _ElidedLabel(sc.first_line, row_card)
                    ex_lbl.setObjectName("ProjectSceneRowSnippet")
                    rc_lay.addWidget(ex_lbl)

                ol_lay.addWidget(row_card)

            if len(detail.scenes) > 12:
                more_sc = QLabel(
                    tr("project.detail_scenes_more", n=len(detail.scenes) - 12),
                    outline_sec,
                )
                more_sc.setObjectName("ProjectDetailSecHint")
                more_sc.setAlignment(Qt.AlignmentFlag.AlignRight)
                ol_lay.addWidget(more_sc)
        elif detail.excerpt_lines:
            ol_title = QLabel(tr("project.detail_excerpt_title"), outline_sec)
            ol_title.setObjectName("ProjectDetailSecTitle")
            ol_lay.addWidget(ol_title)
            for tag, line in detail.excerpt_lines:
                safe_line = html.escape(line)
                if tag not in ("body", "action", "camera", "composition"):
                    txt = f"<b>{html.escape(tag)}</b>：{safe_line}"
                else:
                    txt = safe_line
                line_lbl = QLabel(txt, outline_sec)
                line_lbl.setObjectName("ProjectSceneRowSnippet")
                line_lbl.setWordWrap(True)
                ol_lay.addWidget(line_lbl)
        else:
            ol_title = QLabel(tr("project.detail_excerpt_title"), outline_sec)
            ol_title.setObjectName("ProjectDetailSecTitle")
            ol_lay.addWidget(ol_title)
            empty_ex = QLabel(tr("project.detail_empty_script"), outline_sec)
            empty_ex.setObjectName("ProjectEmptyLabel")
            ol_lay.addWidget(empty_ex)

        self._detail_layout.addWidget(outline_sec)
        self._detail_layout.addStretch(1)
        self._attach_detail_host(host)
        self._detail_scroll.verticalScrollBar().setValue(0)

    def _on_preview_asset(self, asset_id: str) -> None:
        detail = self._current_detail
        if detail is None:
            return
        viewable = [a for a in detail.assets if (a.source_path and a.source_path.is_file()) or (a.thumb_path and a.thumb_path.is_file())]
        if not viewable:
            return
        # Build lightweight CharacterAsset adapter objects so we reuse AssetImagePreviewDialog with ←/→ gallery support
        path_by_id: Dict[str, Optional[Path]] = {}
        fake_chars: List[CharacterAsset] = []
        start_idx = 0
        for idx, a in enumerate(viewable):
            if a.id == asset_id:
                start_idx = idx
            p = a.source_path if (a.source_path and a.source_path.is_file()) else a.thumb_path
            path_by_id[a.id] = p
            fake_chars.append(
                CharacterAsset(
                    id=a.id,
                    name=a.name,
                    alias=a.alias,
                    color_key=a.color_key,
                    image_rel_path="",
                    source_image_rel_path="",
                )
            )
        dlg = AssetImagePreviewDialog(
            characters=fake_chars,
            current_index=start_idx,
            resolve_source_image_path=lambda c: path_by_id.get(c.id),
            parent=self,
        )
        dlg.exec()

    # ---- Action Handlers ----
    def _open_project_id(self, project_id: str) -> None:
        if project_id and project_id != self._active_project_id and self._on_open_cb is not None:
            self._on_open_cb(project_id)
        self.accept()

    def _handle_open_selected(self) -> None:
        if self._selected_id:
            self._open_project_id(self._selected_id)

    def _handle_new(self) -> None:
        if self._on_new_cb is not None and self._on_new_cb():
            self.accept()

    def _handle_import(self) -> None:
        if self._on_import_cb is not None and self._on_import_cb():
            self.accept()

    def _handle_backups(self, project_id: Optional[str] = None) -> None:
        pid = project_id or self._selected_id
        if not pid or self._on_backups_cb is None:
            return
        self._on_backups_cb(pid)
        self._detail_cache.pop(pid, None)
        self.reload_projects(preferred_selected_id=pid)

    def _handle_duplicate(self, project_id: Optional[str] = None) -> None:
        pid = project_id or self._selected_id
        if not pid or self._on_duplicate_cb is None:
            return
        if self._on_duplicate_cb(pid):
            self.accept()

    def _handle_rename(self, project_id: Optional[str] = None) -> None:
        pid = project_id or self._selected_id
        if not pid or self._on_rename_cb is None:
            return
        new_id = self._on_rename_cb(pid)
        if new_id:
            self.reload_projects(preferred_selected_id=new_id)

    def _persist_project_meta(
        self,
        project_id: str,
        *,
        description: Optional[str] = None,
        pinned: Optional[bool] = None,
    ) -> bool:
        if self._on_update_meta_cb is not None:
            ok = bool(self._on_update_meta_cb(project_id, description, pinned))
        else:
            ok = self._storage.update_project_metadata(
                project_id, description=description, pinned=pinned
            )
        if not ok:
            return False
        if self._active_project is not None and self._active_project.id == project_id:
            if description is not None:
                self._active_project.description = " ".join(str(description).split()).strip()[:160]
            if pinned is not None:
                self._active_project.pinned = bool(pinned)
        for item in self._all_projects:
            if item.id == project_id:
                if description is not None:
                    clean_d = " ".join(str(description).split()).strip()[:160]
                    item.description = clean_d
                    if clean_d:
                        item.preview_snippet = clean_d
                if pinned is not None:
                    item.pinned = bool(pinned)
                break
        cached = self._detail_cache.get(project_id)
        if cached is not None:
            if description is not None:
                cached.description = " ".join(str(description).split()).strip()[:160]
            if pinned is not None:
                cached.pinned = bool(pinned)
        return True

    def _handle_toggle_pin(self, project_id: Optional[str] = None) -> None:
        pid = project_id or self._selected_id
        if not pid:
            return
        cur = next((x.pinned for x in self._all_projects if x.id == pid), False)
        if not self._persist_project_meta(pid, pinned=not cur):
            return
        v_scroll = self._detail_scroll.verticalScrollBar().value()
        self._apply_filters()
        if pid in self._cards:
            self._list_scroll.ensureWidgetVisible(self._cards[pid], 0, 24)
        self._detail_scroll.verticalScrollBar().setValue(v_scroll)

    def _handle_description_committed(self, project_id: str, edit: QLineEdit) -> None:
        try:
            new_desc = " ".join(edit.text().split()).strip()[:160]
        except RuntimeError:
            return
        target = next((x for x in self._all_projects if x.id == project_id), None)
        old_desc = target.description if target is not None else ""
        if new_desc == old_desc:
            return
        if not self._persist_project_meta(project_id, description=new_desc):
            return
        # Re-render cards smoothly without resetting the active detail host/focus
        self._filtered_projects = filter_and_sort_projects(
            self._all_projects,
            query=self._search_edit.text().strip(),
            filter_key=self._active_filter,
            sort_key=self._active_sort,
        )
        list_pos = self._list_scroll.verticalScrollBar().value()
        self._rebuild_cards()
        self._list_scroll.verticalScrollBar().setValue(list_pos)

    def _handle_delete(self, project_id: Optional[str] = None) -> None:
        pid = project_id or self._selected_id
        if not pid or self._on_delete_cb is None:
            return
        deleted, new_active_id = self._on_delete_cb(pid)
        if deleted:
            self.reload_projects(
                preferred_selected_id=new_active_id,
                active_project_id=new_active_id,
            )

    def keyPressEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        key = event.key()
        mods = event.modifiers()
        if (mods & Qt.KeyboardModifier.ControlModifier) and key == Qt.Key.Key_F:
            self._search_edit.setFocus()
            self._search_edit.selectAll()
            event.accept()
            return
        in_text_input = self._search_edit.hasFocus() or (
            self._desc_edit is not None and self._desc_edit.hasFocus()
        )
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down) and self._filtered_projects and not (
            self._desc_edit is not None and self._desc_edit.hasFocus()
        ):
            ids = [item.id for item in self._filtered_projects]
            cur_idx = ids.index(self._selected_id) if self._selected_id in ids else 0
            nxt_idx = max(0, min(len(ids) - 1, cur_idx + (-1 if key == Qt.Key.Key_Up else 1)))
            self._on_card_selected(ids[nxt_idx])
            event.accept()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not in_text_input:
            if self._selected_id:
                self._handle_open_selected()
                event.accept()
                return
        super().keyPressEvent(event)
