"""Responsive integrated title bar with rich Project Switcher button and window controls."""

from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractButton,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QWidget,
)

from PySide6.QtGui import QIcon

from core.i18n import i18n, tr
from core.paths import get_resource_path
from core.storage import ProjectSummary
from ui.icons import get_icon
from ui.theme import theme_manager
from ui.widgets.persistent_popup import PersistentOverlay
from ui.widgets.project_switcher import ProjectSwitcherPopup


class TopBar(QFrame):
    """Frameless integrated title bar with adaptive wide Project Switcher and window controls."""

    toggle_sidebar_clicked = Signal()
    project_selected = Signal(str)
    project_switcher_about_to_open = Signal()
    new_project_clicked = Signal()
    import_project_clicked = Signal()
    backups_project_clicked = Signal(str) # project_id
    duplicate_project_clicked = Signal(str) # project_id
    rename_project_clicked = Signal(str)    # project_id
    delete_project_clicked = Signal(str)    # project_id
    dialogue_only_toggled = Signal(bool)
    auto_alternate_toggled = Signal(bool)
    composition_desk_clicked = Signal()
    storyboard_clicked = Signal()
    toggle_ai_panel_clicked = Signal()
    settings_clicked = Signal()
    export_clicked = Signal()
    update_badge_clicked = Signal()
    minimize_clicked = Signal()
    maximize_clicked = Signal()
    close_clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("TopBar")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._compact = False
        self._ultra_compact = False
        self._maximized = False
        self._save_status_key = "topbar.saved"
        self._close_hovered = False
        self._projects: List[ProjectSummary] = []
        self._active_project_id: Optional[str] = None
        self._active_project_title: str = ""
        self._update_badge_text: str = ""
        self._update_badge_ready: bool = False

        self.switcher_popup = ProjectSwitcherPopup(self.window())
        self.switcher_popup.hide()
        self.switcher_popup.project_selected.connect(self.project_selected.emit)
        self.switcher_popup.new_project_requested.connect(self.new_project_clicked.emit)
        self.switcher_popup.import_project_requested.connect(self.import_project_clicked.emit)
        self.switcher_popup.backups_project_requested.connect(self.backups_project_clicked.emit)
        self.switcher_popup.duplicate_project_requested.connect(self.duplicate_project_clicked.emit)
        self.switcher_popup.rename_project_requested.connect(self.rename_project_clicked.emit)
        self.switcher_popup.delete_project_requested.connect(self.delete_project_clicked.emit)

        self._build_ui()
        self.retranslate_ui()
        self.apply_theme()

        i18n.language_changed.connect(self.retranslate_ui)
        theme_manager.theme_changed.connect(self.apply_theme)
        theme_manager.scale_changed.connect(self.apply_theme)

    def _make_tool_btn(
        self,
        checkable: bool = False,
        object_name: str = "",
        text_beside: bool = True,
    ) -> QToolButton:
        btn = QToolButton(self)
        if object_name:
            btn.setObjectName(object_name)
        btn.setCheckable(checkable)
        btn.setAutoRaise(False)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setIconSize(QSize(15, 15))
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
            if text_beside
            else Qt.ToolButtonStyle.ToolButtonIconOnly
        )
        btn.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        return btn

    def _build_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 5, 4)
        layout.setSpacing(5)

        self.brand_icon_label = QLabel(self)
        self.brand_icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.brand_icon_label)

        self.brand_label = QLabel(self)
        self.brand_label.setObjectName("AppBrandLabel")
        layout.addWidget(self.brand_label)

        self.sidebar_btn = self._make_tool_btn(checkable=True)
        self.sidebar_btn.setChecked(True)
        self.sidebar_btn.clicked.connect(self.toggle_sidebar_clicked.emit)
        layout.addWidget(self.sidebar_btn)

        # Wide adaptive Project Switcher button replacing cramped QComboBox
        self.project_btn = QPushButton(self)
        self.project_btn.setObjectName("ProjectSwitcherBtn")
        self.project_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.project_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.project_btn.setMinimumWidth(140)
        self.project_btn.setMaximumWidth(340)
        self.project_btn.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.project_btn.setIconSize(QSize(13, 13))
        self.project_btn.clicked.connect(self._open_project_switcher)
        layout.addWidget(self.project_btn)

        self.new_project_btn = self._make_tool_btn(text_beside=False)
        self.new_project_btn.clicked.connect(self.new_project_clicked.emit)
        layout.addWidget(self.new_project_btn)

        self.save_status_label = QLabel(self)
        self.save_status_label.setObjectName("SaveStatusLabel")
        layout.addWidget(self.save_status_label)

        self.update_badge_btn = self._make_tool_btn(object_name="UpdateBadgeBtn")
        self.update_badge_btn.setProperty("ready", "false")
        self.update_badge_btn.hide()
        self.update_badge_btn.clicked.connect(self.update_badge_clicked.emit)
        layout.addWidget(self.update_badge_btn)

        layout.addStretch(1)

        self.comp_desk_btn = self._make_tool_btn(object_name="CompDeskBtn")
        self.comp_desk_btn.setProperty("highlighted", "false")
        self.comp_desk_btn.setEnabled(False)
        self.comp_desk_btn.clicked.connect(self.composition_desk_clicked.emit)
        layout.addWidget(self.comp_desk_btn)

        self.storyboard_btn = self._make_tool_btn()
        self.storyboard_btn.clicked.connect(self.storyboard_clicked.emit)
        layout.addWidget(self.storyboard_btn)

        self.dialogue_only_btn = self._make_tool_btn(checkable=True)
        self.dialogue_only_btn.toggled.connect(self.dialogue_only_toggled.emit)
        layout.addWidget(self.dialogue_only_btn)

        self.auto_alternate_btn = self._make_tool_btn(checkable=True)
        self.auto_alternate_btn.setChecked(True)
        self.auto_alternate_btn.toggled.connect(self.auto_alternate_toggled.emit)
        layout.addWidget(self.auto_alternate_btn)

        self.ai_btn = self._make_tool_btn(checkable=True)
        self.ai_btn.clicked.connect(self.toggle_ai_panel_clicked.emit)
        layout.addWidget(self.ai_btn)

        self.settings_btn = self._make_tool_btn()
        self.settings_btn.clicked.connect(self.settings_clicked.emit)
        layout.addWidget(self.settings_btn)

        self.export_btn = self._make_tool_btn(object_name="ExportButton")
        self.export_btn.clicked.connect(self.export_clicked.emit)
        layout.addWidget(self.export_btn)

        self.ctrl_divider = QFrame(self)
        self.ctrl_divider.setObjectName("TopBarDivider")
        self.ctrl_divider.setFixedWidth(1)
        self.ctrl_divider.setFixedHeight(16)
        layout.addSpacing(2)
        layout.addWidget(self.ctrl_divider, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addSpacing(2)

        self.min_btn = self._make_tool_btn(object_name="WinCtrlBtn", text_beside=False)
        self.min_btn.setIconSize(QSize(13, 13))
        self.min_btn.clicked.connect(self.minimize_clicked.emit)
        layout.addWidget(self.min_btn)

        self.max_btn = self._make_tool_btn(object_name="WinCtrlBtn", text_beside=False)
        self.max_btn.setIconSize(QSize(13, 13))
        self.max_btn.clicked.connect(self.maximize_clicked.emit)
        layout.addWidget(self.max_btn)

        self.close_btn = self._make_tool_btn(object_name="WinCloseBtn", text_beside=False)
        self.close_btn.setIconSize(QSize(13, 13))
        self.close_btn.installEventFilter(self)
        self.close_btn.clicked.connect(self.close_clicked.emit)
        layout.addWidget(self.close_btn)

    def _open_project_switcher(self) -> None:
        if not self.switcher_popup.isVisible() and not PersistentOverlay.was_just_toggled_closed(
            self.project_btn
        ):
            self.project_switcher_about_to_open.emit()
        self.switcher_popup.toggle_for_anchor(
            self._projects, self._active_project_id, self.project_btn
        )

    def _refresh_project_btn_text(self) -> None:
        title = self._active_project_title or tr("app.untitled")
        s = theme_manager.scaled
        max_px = s(135, 90) if self._compact else s(290, 180)
        elided = self.project_btn.fontMetrics().elidedText(
            title, Qt.TextElideMode.ElideRight, max_px
        )
        self.project_btn.setText(f" {elided} ")
        self.project_btn.setToolTip(f"{title}\n{tr('project.switcher_tip')}")

    def eventFilter(self, watched, event) -> bool:  # type: ignore[override]
        if watched is self.close_btn:
            if event.type() == QEvent.Type.Enter:
                self._close_hovered = True
                self.close_btn.setIcon(get_icon("win_close", "#FFFFFF", 13, self))
            elif event.type() == QEvent.Type.Leave:
                self._close_hovered = False
                self.close_btn.setIcon(
                    get_icon("win_close", theme_manager.palette.text_primary, 13, self)
                )
        return super().eventFilter(watched, event)

    def is_draggable_at(self, local_pos: QPoint) -> bool:
        if not self.rect().contains(local_pos):
            return False
        widget = self.childAt(local_pos)
        while widget is not None and widget is not self:
            if isinstance(widget, (QAbstractButton, QComboBox, QLineEdit)):
                return False
            widget = widget.parentWidget()
        return True

    def set_maximized(self, maximized: bool) -> None:
        if self._maximized == maximized:
            return
        self._maximized = maximized
        self._update_window_ctrl_icons()
        self.max_btn.setToolTip(tr("win.restore" if maximized else "win.maximize"))

    def _update_window_ctrl_icons(self) -> None:
        p = theme_manager.palette
        self.min_btn.setIcon(get_icon("win_minimize", p.text_primary, 13, self))
        self.max_btn.setIcon(
            get_icon("win_restore" if self._maximized else "win_maximize", p.text_primary, 13, self)
        )
        close_color = "#FFFFFF" if self._close_hovered else p.text_primary
        self.close_btn.setIcon(get_icon("win_close", close_color, 13, self))

    def set_projects(self, projects: List[ProjectSummary], active_id: Optional[str]) -> None:
        self._projects = list(projects)
        self._active_project_id = active_id
        self._active_project_title = ""
        for proj in self._projects:
            if active_id and proj.id == active_id:
                self._active_project_title = proj.title
                break
        if not self._active_project_title and self._projects:
            self._active_project_title = self._projects[0].title
        self._refresh_project_btn_text()

    def update_active_project_summary(self, summary: ProjectSummary) -> None:
        """Update the cached active project entry in memory without scanning disk."""
        updated = False
        for i, proj in enumerate(self._projects):
            if proj.id == summary.id:
                self._projects[i] = summary
                updated = True
                break
        if not updated:
            self._projects.insert(0, summary)
        self._projects.sort(key=lambda item: item.updated_at, reverse=True)
        self._active_project_id = summary.id
        self._active_project_title = summary.title
        self._refresh_project_btn_text()

    def set_save_status(self, status_key: str) -> None:
        self._save_status_key = status_key
        self.save_status_label.setText(tr(status_key))

    def set_update_badge(self, visible: bool, text: str = "", ready: bool = False) -> None:
        self._update_badge_text = text
        self._update_badge_ready = bool(ready)
        self.update_badge_btn.setText(text)
        self.update_badge_btn.setProperty("ready", "true" if ready else "false")
        self.update_badge_btn.style().unpolish(self.update_badge_btn)
        self.update_badge_btn.style().polish(self.update_badge_btn)
        p = theme_manager.palette
        color = "#1F7A52" if ready else p.accent
        self.update_badge_btn.setIcon(
            get_icon("arrow_up_circle", color, theme_manager.scaled(13, 10), self)
        )
        self.update_badge_btn.setVisible(bool(visible))

    def set_sidebar_checked(self, visible: bool) -> None:
        self.sidebar_btn.blockSignals(True)
        self.sidebar_btn.setChecked(visible)
        self.sidebar_btn.blockSignals(False)

    def set_dialogue_only_checked(self, enabled: bool) -> None:
        self.dialogue_only_btn.blockSignals(True)
        self.dialogue_only_btn.setChecked(enabled)
        self.dialogue_only_btn.blockSignals(False)

    def set_composition_desk_enabled(self, enabled: bool, has_spec: bool = False) -> None:
        enabled = bool(enabled)
        self.comp_desk_btn.setEnabled(enabled)
        val = "true" if enabled else "false"
        spec_val = "true" if (enabled and has_spec) else "false"
        if (
            self.comp_desk_btn.property("highlighted") != val
            or self.comp_desk_btn.property("hasSpec") != spec_val
        ):
            self.comp_desk_btn.setProperty("highlighted", val)
            self.comp_desk_btn.setProperty("hasSpec", spec_val)
            self.comp_desk_btn.style().unpolish(self.comp_desk_btn)
            self.comp_desk_btn.style().polish(self.comp_desk_btn)
        p = theme_manager.palette
        color = p.comp_tag_text if enabled else p.text_muted
        self.comp_desk_btn.setIcon(get_icon("composition", color, theme_manager.scaled(14, 11), self))
        self.comp_desk_btn.setToolTip(
            tr("topbar.comp_desk_tip" if enabled else "topbar.comp_desk_disabled_tip")
        )

    def set_auto_alternate_checked(self, enabled: bool) -> None:
        self.auto_alternate_btn.blockSignals(True)
        self.auto_alternate_btn.setChecked(enabled)
        self.auto_alternate_btn.blockSignals(False)

    def set_ai_panel_checked(self, visible: bool) -> None:
        self.ai_btn.blockSignals(True)
        self.ai_btn.setChecked(visible)
        self.ai_btn.blockSignals(False)

    def set_compact_mode(self, compact: bool, ultra_compact: bool = False) -> None:
        if self._compact == compact and self._ultra_compact == ultra_compact:
            return
        self._compact = compact
        self._ultra_compact = ultra_compact
        style = (
            Qt.ToolButtonStyle.ToolButtonIconOnly
            if compact
            else Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        for btn in (
            self.sidebar_btn,
            self.comp_desk_btn,
            self.storyboard_btn,
            self.dialogue_only_btn,
            self.auto_alternate_btn,
            self.ai_btn,
            self.settings_btn,
            self.export_btn,
        ):
            btn.setToolButtonStyle(style)
        self.save_status_label.setVisible(not compact)
        self.brand_icon_label.setVisible(not ultra_compact)
        self.brand_label.setVisible(not ultra_compact)
        self.project_btn.setMinimumWidth(100 if compact else 140)
        self.project_btn.setMaximumWidth(175 if compact else 340)
        self._refresh_project_btn_text()

    def retranslate_ui(self, *_: object) -> None:
        self.brand_label.setText(tr("app.brand"))
        self.sidebar_btn.setText(tr("topbar.toggle_sidebar"))
        self.sidebar_btn.setToolTip(tr("topbar.toggle_sidebar_tip"))
        self._refresh_project_btn_text()
        self.new_project_btn.setToolTip(tr("topbar.new_project_tip"))
        self.save_status_label.setText(tr(self._save_status_key))

        self.comp_desk_btn.setText(tr("topbar.comp_desk"))
        self.comp_desk_btn.setToolTip(
            tr("topbar.comp_desk_tip" if self.comp_desk_btn.isEnabled() else "topbar.comp_desk_disabled_tip")
        )
        self.storyboard_btn.setText(tr("topbar.storyboard"))
        self.storyboard_btn.setToolTip(tr("topbar.storyboard_tip"))
        self.dialogue_only_btn.setText(tr("topbar.dialogue_only"))
        self.dialogue_only_btn.setToolTip(tr("topbar.dialogue_only_tip"))
        self.auto_alternate_btn.setText(tr("topbar.auto_alternate"))
        self.auto_alternate_btn.setToolTip(tr("topbar.auto_alternate_tip"))

        self.ai_btn.setText(tr("topbar.ai_assistant"))
        self.ai_btn.setToolTip(tr("topbar.ai_assistant_tip"))

        self.settings_btn.setText(tr("topbar.settings"))
        self.settings_btn.setToolTip(tr("topbar.settings_tip"))
        self.export_btn.setText(tr("topbar.export"))
        self.export_btn.setToolTip(tr("topbar.export_tip"))

        self.min_btn.setToolTip(tr("win.minimize"))
        self.max_btn.setToolTip(tr("win.restore" if self._maximized else "win.maximize"))
        self.close_btn.setToolTip(tr("win.close"))

    def apply_theme(self, *_: object) -> None:
        p = theme_manager.palette
        s = theme_manager.scaled
        sz_lg = s(15, 12)
        sz_md = s(14, 11)
        sz_sm = s(13, 10)
        for btn in (
            self.sidebar_btn,
            self.new_project_btn,
            self.comp_desk_btn,
            self.storyboard_btn,
            self.dialogue_only_btn,
            self.auto_alternate_btn,
            self.ai_btn,
            self.settings_btn,
            self.export_btn,
        ):
            btn.setIconSize(QSize(sz_lg if btn in (self.sidebar_btn, self.new_project_btn) else sz_md, sz_lg if btn in (self.sidebar_btn, self.new_project_btn) else sz_md))
        self.project_btn.setIconSize(QSize(sz_sm, sz_sm))
        self.project_btn.setMinimumWidth(s(100, 84) if self._compact else s(140, 110))
        self.project_btn.setMaximumWidth(s(175, 130) if self._compact else s(360, 220))
        self.ctrl_divider.setFixedHeight(s(16, 12))
        brand_sz = s(18, 14)
        self.brand_icon_label.setFixedSize(brand_sz, brand_sz)
        icon_path = get_resource_path("assets/app_icon.png")
        if icon_path.is_file():
            self.brand_icon_label.setPixmap(
                QIcon(str(icon_path)).pixmap(QSize(brand_sz, brand_sz))
            )
        for wb in (self.min_btn, self.max_btn, self.close_btn):
            wb.setIconSize(QSize(sz_sm, sz_sm))

        self.sidebar_btn.setIcon(get_icon("sidebar", p.text_primary, sz_lg, self))
        self.project_btn.setIcon(get_icon("chevron_down", p.text_secondary, sz_sm, self))
        self.new_project_btn.setIcon(get_icon("plus", p.text_primary, sz_lg, self))
        self.dialogue_only_btn.setIcon(get_icon("filter", p.text_primary, sz_md, self))
        self.comp_desk_btn.setIcon(
            get_icon("composition", p.comp_tag_text if self.comp_desk_btn.isEnabled() else p.text_muted, sz_md, self)
        )
        self.storyboard_btn.setIcon(get_icon("storyboard", p.text_primary, sz_md, self))
        self.auto_alternate_btn.setIcon(get_icon("repeat", p.text_primary, sz_md, self))
        self.ai_btn.setIcon(get_icon("sparkles", p.accent if self.ai_btn.isChecked() else p.text_primary, sz_md, self))
        self.settings_btn.setIcon(get_icon("settings", p.text_primary, sz_md, self))
        self.export_btn.setIcon(get_icon("download", "#FFFFFF", sz_md, self))
        if self.update_badge_btn.isVisible():
            self.set_update_badge(True, self._update_badge_text, self._update_badge_ready)
        self._refresh_project_btn_text()
        self._update_window_ctrl_icons()
