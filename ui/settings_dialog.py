"""Unified frameless settings dialog: general/storage/updates and AI API presets."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QMouseEvent
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.ai_client import AIClientService, AIProfile, default_ai_profiles
from core.changelog_data import ChangelogEntry, get_changelog_entries
from core.config import ConfigManager
from core.director_prompts import (
    DIRECTOR_PRESET_IDS,
    VALID_DIRECTOR_PRESET_IDS,
    director_preset_title_key,
    get_preset_prompt_text,
)
from core.i18n import i18n, tr
from core.paths import get_resource_path
from core.storage import StorageManager
from core.updater import (
    CloudUpdater,
    UpdateState,
    clear_all_update_cache,
    format_file_size,
    get_update_cache_summary,
    get_updates_dir,
)
from core.version import (
    APP_VERSION,
    AUTHOR_BILIBILI_URL,
    AUTHOR_HANDLE,
    AUTHOR_NAME,
    GITHUB_RELEASES_URL,
    GITHUB_REPO_URL,
)
from ui.icons import get_icon
from ui.theme import MAX_UI_SCALE, MIN_UI_SCALE, theme_manager
from ui.widgets.avatar_label import AvatarLabel
from ui.widgets.custom_dialogs import (
    BaseStyledDialog,
    StyledChoiceDialog,
    StyledMessageDialog,
)
from ui.widgets.persistent_popup import PersistentMenu, StyledDropdownButton


class _ChangelogVersionCard(QFrame):
    """Collapsible multi-level changelog card for a single release."""

    toggled = Signal(str, bool)

    def __init__(
        self,
        entry: ChangelogEntry,
        expanded: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.version = entry.version
        self._entry = entry
        self._expanded = bool(expanded)
        self.setObjectName("AboutChangelogCard")
        self.setProperty("latest", "true" if entry.is_latest else "false")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Level 1: clickable header bar (chevron + version badge + date + headline)
        self.header = QFrame(self)
        self.header.setObjectName("AboutChangelogHeader")
        self.header.setCursor(Qt.CursorShape.PointingHandCursor)
        self.header.installEventFilter(self)

        hdr_lay = QVBoxLayout(self.header)
        hdr_lay.setContentsMargins(14, 11, 14, 11)
        hdr_lay.setSpacing(5)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        self.chevron_lbl = QLabel(self.header)
        self.chevron_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top_row.addWidget(self.chevron_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        self.ver_badge = QLabel(f"v{entry.version}", self.header)
        self.ver_badge.setObjectName("AboutChangelogVerBadge")
        self.ver_badge.setProperty("latest", "true" if entry.is_latest else "false")
        top_row.addWidget(self.ver_badge, 0, Qt.AlignmentFlag.AlignVCenter)

        self.date_lbl = QLabel(entry.date, self.header)
        self.date_lbl.setObjectName("AboutChangelogDate")
        top_row.addWidget(self.date_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        if entry.is_latest:
            self.latest_pill = QLabel(tr("about.changelog_latest"), self.header)
            self.latest_pill.setObjectName("AboutChangelogLatestPill")
            top_row.addWidget(self.latest_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        else:
            self.latest_pill = None

        top_row.addStretch(1)
        hdr_lay.addLayout(top_row)

        self.headline_lbl = QLabel(entry.headline, self.header)
        self.headline_lbl.setObjectName("AboutChangelogHeadline")
        self.headline_lbl.setWordWrap(True)
        self.headline_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.headline_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        hdr_lay.addWidget(self.headline_lbl)

        for child in (self.chevron_lbl, self.ver_badge, self.date_lbl):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        if self.latest_pill is not None:
            self.latest_pill.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        root.addWidget(self.header)

        # Level 2 & 3: collapsible body holding a 1px divider, tinted category sub-cards & bullets
        self.body = QWidget(self)
        self.body.setObjectName("AboutChangelogBody")
        body_outer = QVBoxLayout(self.body)
        body_outer.setContentsMargins(0, 0, 0, 0)
        body_outer.setSpacing(0)

        self._body_divider = QFrame(self.body)
        self._body_divider.setObjectName("AboutChangelogDivider")
        self._body_divider.setFixedHeight(1)
        body_outer.addWidget(self._body_divider)

        groups_wrap = QWidget(self.body)
        groups_wrap.setObjectName("TransparentHost")
        body_lay = QVBoxLayout(groups_wrap)
        body_lay.setContentsMargins(12, 10, 12, 12)
        body_lay.setSpacing(8)
        body_outer.addWidget(groups_wrap)

        self._dot_labels: List[QLabel] = []
        for group in entry.groups:
            group_card = QFrame(self.body)
            group_card.setObjectName("AboutChangelogGroup")
            g_lay = QVBoxLayout(group_card)
            g_lay.setContentsMargins(11, 9, 11, 10)
            g_lay.setSpacing(6)

            cat_row = QHBoxLayout()
            cat_row.setSpacing(6)
            cat_pill = QLabel(tr(f"about.changelog_cat_{group.kind}"), group_card)
            cat_pill.setObjectName("AboutChangelogCatPill")
            cat_pill.setProperty("kind", group.kind)
            cat_row.addWidget(cat_pill, 0, Qt.AlignmentFlag.AlignLeft)
            cat_row.addStretch(1)
            g_lay.addLayout(cat_row)

            for text in group.items:
                row = QHBoxLayout()
                row.setContentsMargins(2, 0, 0, 0)
                row.setSpacing(8)

                dot_wrap = QVBoxLayout()
                dot_wrap.setContentsMargins(0, 6, 0, 0)
                dot_wrap.setSpacing(0)
                dot = QLabel(group_card)
                dot.setObjectName("AboutChangelogDot")
                dot.setProperty("kind", group.kind)
                dot_wrap.addWidget(dot, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
                dot_wrap.addStretch(1)
                self._dot_labels.append(dot)
                row.addLayout(dot_wrap, 0)

                bullet_lbl = QLabel(text, group_card)
                bullet_lbl.setObjectName("AboutChangelogBullet")
                bullet_lbl.setWordWrap(True)
                bullet_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
                row.addWidget(bullet_lbl, 1)
                g_lay.addLayout(row)

            body_lay.addWidget(group_card)

        self.body.setVisible(self._expanded)
        root.addWidget(self.body)
        self.apply_theme()

    @property
    def is_expanded(self) -> bool:
        return self._expanded

    def set_expanded(self, expanded: bool, emit_signal: bool = False) -> None:
        target = bool(expanded)
        if target == self._expanded:
            return
        self._expanded = target
        host = self.parentWidget()
        prev_updates = host.updatesEnabled() if host is not None else True
        if host is not None and prev_updates:
            host.setUpdatesEnabled(False)
        try:
            self.body.setVisible(target)
            self._refresh_chevron()
        finally:
            if host is not None and prev_updates:
                host.setUpdatesEnabled(True)
        if emit_signal:
            self.toggled.emit(self.version, target)

    def _refresh_chevron(self) -> None:
        p = theme_manager.palette
        ic_sz = theme_manager.scaled(14, 12)
        self.chevron_lbl.setFixedSize(ic_sz, ic_sz)
        icon_name = "chevron_down" if self._expanded else "chevron_right"
        color = p.accent if self._entry.is_latest else p.text_secondary
        self.chevron_lbl.setPixmap(get_icon(icon_name, color, ic_sz, self).pixmap(QSize(ic_sz, ic_sz)))

    def apply_theme(self) -> None:
        self._refresh_chevron()
        dot_sz = theme_manager.scaled(5, 4)
        for dot in self._dot_labels:
            dot.setFixedSize(dot_sz, dot_sz)

    def eventFilter(self, watched, event) -> bool:  # type: ignore[override]
        if (
            watched is self.header
            and event.type() == QEvent.Type.MouseButtonRelease
            and isinstance(event, QMouseEvent)
            and event.button() == Qt.MouseButton.LeftButton
            and self.header.rect().contains(event.position().toPoint())
        ):
            self.set_expanded(not self._expanded, emit_signal=True)
            return True
        return super().eventFilter(watched, event)


class SettingsDialog(BaseStyledDialog):
    """Frameless settings modal with General/Updates tab and AI API configuration tab."""

    storage_dir_changed = Signal(str, bool)
    open_update_modal_requested = Signal()
    open_backups_requested = Signal()
    ai_config_changed = Signal()
    director_prompt_changed = Signal()

    def __init__(
        self,
        storage_manager: StorageManager,
        config_manager: Optional[ConfigManager] = None,
        updater: Optional[CloudUpdater] = None,
        initial_tab: str = "general",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(tr("settings.title"), parent)
        self._storage = storage_manager
        self._config_manager = config_manager
        self._updater = updater
        self._initial_tab = initial_tab
        self._syncing_combos = False
        self._syncing_scale = False
        self._syncing_ai = False
        self._syncing_director = False
        self._pending_scale = theme_manager.scale
        self._scale_timer = QTimer(self)
        self._scale_timer.setSingleShot(True)
        self._scale_timer.setInterval(40)
        self._scale_timer.timeout.connect(lambda: theme_manager.set_scale(self._pending_scale))

        self._ai_client = AIClientService(self)
        self._ai_client.test_connection_finished.connect(self._on_ai_test_finished)
        self._ai_profiles: List[AIProfile] = []
        if self._config_manager is not None:
            self._ai_profiles = [
                AIProfile.from_dict(p) for p in self._config_manager.config.ai_profiles
            ]
        if not self._ai_profiles:
            self._ai_profiles = default_ai_profiles()
        self._key_visible = False
        self._changelog_cards: List[_ChangelogVersionCard] = []
        self._changelog_expanded: Dict[str, bool] = {}

        self.setMinimumWidth(640)
        self.resize(660, 680)

        self._build_ui()
        self._load_ai_profiles_into_combo()
        self.retranslate_ui()
        self.apply_theme()

        if self._initial_tab == "ai":
            self.tabs.setCurrentIndex(1)
        elif self._initial_tab == "about":
            self.tabs.setCurrentIndex(2)

        i18n.language_changed.connect(self.retranslate_ui)
        theme_manager.theme_changed.connect(self.apply_theme)
        theme_manager.scale_changed.connect(self._on_external_scale_changed)
        if self._updater is not None:
            self._updater.state_changed.connect(self._render_update_status)
            self._render_update_status(self._updater.get_state())

    def _build_ui(self) -> None:
        self.tabs = QTabWidget(self._body_widget)
        self.tabs.setObjectName("SettingsTabs")

        # ---- Tab 0: General & Updates ----
        general_page = QWidget(self.tabs)
        gen_layout = QVBoxLayout(general_page)
        gen_layout.setContentsMargins(0, 4, 0, 0)
        gen_layout.setSpacing(10)

        self.storage_group = QGroupBox(general_page)
        storage_layout = self._group_vbox(self.storage_group)

        self.storage_label = QLabel(self.storage_group)
        storage_layout.addWidget(self.storage_label)

        self.path_edit = QLineEdit(self.storage_group)
        self.path_edit.setReadOnly(True)
        self.path_edit.setText(str(self._storage.storage_root))
        storage_layout.addWidget(self.path_edit)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.open_folder_btn = QPushButton(self.storage_group)
        self.open_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_folder_btn.setIconSize(QSize(15, 15))
        self.open_folder_btn.clicked.connect(self._on_open_folder)
        self.change_folder_btn = QPushButton(self.storage_group)
        self.change_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.change_folder_btn.clicked.connect(self._on_change_folder)
        self.open_backups_btn = QPushButton(self.storage_group)
        self.open_backups_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_backups_btn.setIconSize(QSize(14, 14))
        self.open_backups_btn.clicked.connect(self.open_backups_requested.emit)
        btn_row.addWidget(self.open_folder_btn)
        btn_row.addWidget(self.change_folder_btn)
        btn_row.addWidget(self.open_backups_btn)
        btn_row.addStretch(1)
        storage_layout.addLayout(btn_row)

        self.storage_note = QLabel(self.storage_group)
        self.storage_note.setWordWrap(True)
        storage_layout.addWidget(self.storage_note)
        gen_layout.addWidget(self.storage_group)

        self.appearance_group = QGroupBox(general_page)
        form = QFormLayout(self.appearance_group)
        form.setSpacing(10)

        self.lang_label = QLabel(self.appearance_group)
        self.lang_combo = StyledDropdownButton(self.appearance_group, min_menu_width=220)
        self.lang_combo.currentIndexChanged.connect(self._on_lang_changed)
        form.addRow(self.lang_label, self.lang_combo)

        self.theme_label = QLabel(self.appearance_group)
        self.theme_combo = StyledDropdownButton(self.appearance_group, min_menu_width=220)
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        form.addRow(self.theme_label, self.theme_combo)

        self.scale_label = QLabel(self.appearance_group)
        scale_row = QHBoxLayout()
        scale_row.setSpacing(8)
        self.scale_slider = QSlider(Qt.Orientation.Horizontal, self.appearance_group)
        self.scale_slider.setObjectName("ScaleSlider")
        self.scale_slider.setRange(int(round(MIN_UI_SCALE * 100)), int(round(MAX_UI_SCALE * 100)))
        self.scale_slider.setSingleStep(5)
        self.scale_slider.setPageStep(10)
        self.scale_slider.setValue(int(round(theme_manager.scale * 100)))
        self.scale_slider.valueChanged.connect(self._on_scale_slider_changed)
        scale_row.addWidget(self.scale_slider, 1)

        self.scale_value_lbl = QLabel(
            f"{int(round(theme_manager.scale * 100))}%", self.appearance_group
        )
        self.scale_value_lbl.setMinimumWidth(42)
        self.scale_value_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        scale_row.addWidget(self.scale_value_lbl)

        self.scale_reset_btn = QPushButton(self.appearance_group)
        self.scale_reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.scale_reset_btn.clicked.connect(lambda: theme_manager.set_scale(1.0))
        scale_row.addWidget(self.scale_reset_btn)
        form.addRow(self.scale_label, scale_row)

        self.close_to_tray_cb = QCheckBox(self.appearance_group)
        if self._config_manager is not None:
            self.close_to_tray_cb.setChecked(self._config_manager.config.close_to_tray)
        else:
            self.close_to_tray_cb.setChecked(True)
        self.close_to_tray_cb.toggled.connect(self._on_close_to_tray_toggled)
        form.addRow("", self.close_to_tray_cb)
        gen_layout.addWidget(self.appearance_group)

        self.update_group = QGroupBox(general_page)
        upd_layout = self._group_vbox(self.update_group)

        self.version_lbl = QLabel(self.update_group)
        self.version_lbl.setStyleSheet("font-weight: 600;")
        upd_layout.addWidget(self.version_lbl)

        self.auto_check_cb = QCheckBox(self.update_group)
        if self._config_manager is not None:
            self.auto_check_cb.setChecked(self._config_manager.config.auto_check_update)
        self.auto_check_cb.toggled.connect(self._on_auto_check_toggled)
        upd_layout.addWidget(self.auto_check_cb)

        mirror_row = QHBoxLayout()
        mirror_row.setSpacing(8)
        self.mirror_lbl = QLabel(self.update_group)
        self.mirror_edit = QLineEdit(self.update_group)
        if self._config_manager is not None:
            self.mirror_edit.setText(self._config_manager.config.update_mirror_url)
        self.mirror_edit.editingFinished.connect(self._on_mirror_changed)
        mirror_row.addWidget(self.mirror_lbl)
        mirror_row.addWidget(self.mirror_edit, 1)
        upd_layout.addLayout(mirror_row)

        upd_btn_row = QHBoxLayout()
        upd_btn_row.setSpacing(8)
        self.check_update_btn = QPushButton(self.update_group)
        self.check_update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.check_update_btn.clicked.connect(self._on_check_update_clicked)
        self.releases_btn = QPushButton(self.update_group)
        self.releases_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.releases_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(GITHUB_RELEASES_URL))
        )
        self.update_status_lbl = QLabel(self.update_group)
        self.update_status_lbl.setWordWrap(True)
        upd_btn_row.addWidget(self.check_update_btn)
        upd_btn_row.addWidget(self.releases_btn)
        upd_btn_row.addWidget(self.update_status_lbl, 1)
        upd_layout.addLayout(upd_btn_row)

        cache_row = QHBoxLayout()
        cache_row.setSpacing(8)
        self.update_cache_lbl = QLabel(self.update_group)
        self.update_cache_lbl.setWordWrap(True)
        self.clear_cache_btn = QPushButton(self.update_group)
        self.clear_cache_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_cache_btn.clicked.connect(self._on_clear_update_cache_clicked)
        cache_row.addWidget(self.update_cache_lbl, 1)
        cache_row.addWidget(self.clear_cache_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        upd_layout.addLayout(cache_row)

        gen_layout.addWidget(self.update_group)
        gen_layout.addStretch(1)

        # ---- Tab 1: AI API & Director Prompt ----
        ai_page = QWidget(self.tabs)
        ai_outer = QVBoxLayout(ai_page)
        ai_outer.setContentsMargins(0, 4, 0, 0)
        ai_outer.setSpacing(0)

        self.ai_scroll = QScrollArea(ai_page)
        self.ai_scroll.setObjectName("TransparentScroll")
        self.ai_scroll.setWidgetResizable(True)
        self.ai_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.ai_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.ai_scroll.viewport().installEventFilter(self)

        self._ai_host = QWidget(self.ai_scroll)
        self._ai_host.setObjectName("TransparentHost")
        ai_layout = QVBoxLayout(self._ai_host)
        ai_layout.setContentsMargins(2, 2, 8, 8)
        ai_layout.setSpacing(10)

        self.ai_group = QGroupBox(self._ai_host)
        ai_inner = self._group_vbox(self.ai_group)

        sel_row = QHBoxLayout()
        sel_row.setSpacing(8)
        self.ai_profile_lbl = QLabel(self.ai_group)
        self.ai_profile_combo = StyledDropdownButton(self.ai_group, min_menu_width=240)
        self.ai_profile_combo.currentIndexChanged.connect(self._on_ai_profile_selected)
        self.ai_add_btn = QPushButton(self.ai_group)
        self.ai_add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ai_add_btn.clicked.connect(self._show_add_preset_menu)
        self.ai_del_btn = QPushButton(self.ai_group)
        self.ai_del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ai_del_btn.clicked.connect(self._on_delete_ai_profile)
        sel_row.addWidget(self.ai_profile_lbl)
        sel_row.addWidget(self.ai_profile_combo, 1)
        sel_row.addWidget(self.ai_add_btn)
        sel_row.addWidget(self.ai_del_btn)
        ai_inner.addLayout(sel_row)

        ai_form = QFormLayout()
        ai_form.setSpacing(9)

        self.ai_name_lbl = QLabel(self.ai_group)
        self.ai_name_edit = QLineEdit(self.ai_group)
        self.ai_name_edit.textChanged.connect(self._on_ai_field_changed)
        ai_form.addRow(self.ai_name_lbl, self.ai_name_edit)

        self.ai_url_lbl = QLabel(self.ai_group)
        self.ai_url_edit = QLineEdit(self.ai_group)
        self.ai_url_edit.textChanged.connect(self._on_ai_field_changed)
        ai_form.addRow(self.ai_url_lbl, self.ai_url_edit)

        self.ai_key_lbl = QLabel(self.ai_group)
        key_row = QHBoxLayout()
        key_row.setSpacing(6)
        self.ai_key_edit = QLineEdit(self.ai_group)
        self.ai_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.ai_key_edit.textChanged.connect(self._on_ai_field_changed)
        self.ai_key_toggle_btn = QPushButton(self.ai_group)
        self.ai_key_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ai_key_toggle_btn.clicked.connect(self._toggle_api_key_visibility)
        key_row.addWidget(self.ai_key_edit, 1)
        key_row.addWidget(self.ai_key_toggle_btn)
        ai_form.addRow(self.ai_key_lbl, key_row)

        self.ai_model_lbl = QLabel(self.ai_group)
        self.ai_model_edit = QLineEdit(self.ai_group)
        self.ai_model_edit.textChanged.connect(self._on_ai_field_changed)
        ai_form.addRow(self.ai_model_lbl, self.ai_model_edit)
        ai_inner.addLayout(ai_form)

        # General API parameters in a tidy 2-column grid
        params_grid = QGridLayout()
        params_grid.setHorizontalSpacing(14)
        params_grid.setVerticalSpacing(8)

        self.ai_ctx_lbl = QLabel(self.ai_group)
        self.ai_ctx_spin = QSpinBox(self.ai_group)
        self.ai_ctx_spin.setRange(0, 262144)
        self.ai_ctx_spin.setSingleStep(1024)
        self.ai_ctx_spin.valueChanged.connect(self._on_ai_field_changed)
        params_grid.addWidget(self.ai_ctx_lbl, 0, 0)
        params_grid.addWidget(self.ai_ctx_spin, 0, 1)

        self.ai_max_tokens_lbl = QLabel(self.ai_group)
        self.ai_max_tokens_spin = QSpinBox(self.ai_group)
        self.ai_max_tokens_spin.setRange(0, 65536)
        self.ai_max_tokens_spin.setSingleStep(256)
        self.ai_max_tokens_spin.valueChanged.connect(self._on_ai_field_changed)
        params_grid.addWidget(self.ai_max_tokens_lbl, 0, 2)
        params_grid.addWidget(self.ai_max_tokens_spin, 0, 3)

        self.ai_temp_lbl = QLabel(self.ai_group)
        self.ai_temp_spin = QDoubleSpinBox(self.ai_group)
        self.ai_temp_spin.setRange(0.0, 2.0)
        self.ai_temp_spin.setSingleStep(0.1)
        self.ai_temp_spin.setDecimals(2)
        self.ai_temp_spin.valueChanged.connect(self._on_ai_field_changed)
        params_grid.addWidget(self.ai_temp_lbl, 1, 0)
        params_grid.addWidget(self.ai_temp_spin, 1, 1)

        self.ai_top_p_lbl = QLabel(self.ai_group)
        self.ai_top_p_spin = QDoubleSpinBox(self.ai_group)
        self.ai_top_p_spin.setRange(0.05, 1.0)
        self.ai_top_p_spin.setSingleStep(0.05)
        self.ai_top_p_spin.setDecimals(2)
        self.ai_top_p_spin.valueChanged.connect(self._on_ai_field_changed)
        params_grid.addWidget(self.ai_top_p_lbl, 1, 2)
        params_grid.addWidget(self.ai_top_p_spin, 1, 3)

        self.ai_history_lbl = QLabel(self.ai_group)
        self.ai_history_spin = QSpinBox(self.ai_group)
        self.ai_history_spin.setRange(0, 40)
        self.ai_history_spin.valueChanged.connect(self._on_ai_field_changed)
        params_grid.addWidget(self.ai_history_lbl, 2, 0)
        params_grid.addWidget(self.ai_history_spin, 2, 1)

        self.ai_timeout_lbl = QLabel(self.ai_group)
        self.ai_timeout_spin = QSpinBox(self.ai_group)
        self.ai_timeout_spin.setRange(15, 600)
        self.ai_timeout_spin.setSingleStep(15)
        self.ai_timeout_spin.valueChanged.connect(self._on_ai_field_changed)
        params_grid.addWidget(self.ai_timeout_lbl, 2, 2)
        params_grid.addWidget(self.ai_timeout_spin, 2, 3)

        params_grid.setColumnStretch(1, 1)
        params_grid.setColumnStretch(3, 1)
        for sp in (
            self.ai_ctx_spin,
            self.ai_max_tokens_spin,
            self.ai_temp_spin,
            self.ai_top_p_spin,
            self.ai_history_spin,
            self.ai_timeout_spin,
        ):
            sp.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        ai_inner.addLayout(params_grid)

        self.ai_vision_cb = QCheckBox(self.ai_group)
        self.ai_vision_cb.toggled.connect(self._on_ai_field_changed)
        ai_inner.addWidget(self.ai_vision_cb)

        extra_sys_form = QFormLayout()
        extra_sys_form.setSpacing(6)
        self.ai_extra_sys_lbl = QLabel(self.ai_group)
        self.ai_extra_sys_edit = QLineEdit(self.ai_group)
        self.ai_extra_sys_edit.textChanged.connect(self._on_ai_field_changed)
        extra_sys_form.addRow(self.ai_extra_sys_lbl, self.ai_extra_sys_edit)
        ai_inner.addLayout(extra_sys_form)

        test_row = QHBoxLayout()
        test_row.setSpacing(8)
        self.ai_test_btn = QPushButton(self.ai_group)
        self.ai_test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ai_test_btn.clicked.connect(self._on_test_ai_connection)
        self.ai_test_status_lbl = QLabel(self.ai_group)
        self.ai_test_status_lbl.setWordWrap(True)
        test_row.addWidget(self.ai_test_btn)
        test_row.addWidget(self.ai_test_status_lbl, 1)
        ai_inner.addLayout(test_row)

        self.ai_note_lbl = QLabel(self.ai_group)
        self.ai_note_lbl.setWordWrap(True)
        ai_inner.addWidget(self.ai_note_lbl)

        ai_layout.addWidget(self.ai_group)

        self.director_group = QGroupBox(self._ai_host)
        dir_inner = self._group_vbox(self.director_group)
        dir_row = QHBoxLayout()
        dir_row.setSpacing(8)
        self.director_preset_lbl = QLabel(self.director_group)
        self.director_preset_combo = StyledDropdownButton(
            self.director_group, prefer_above=True, min_menu_width=240
        )
        self.director_preset_combo.currentIndexChanged.connect(self._on_director_preset_changed)
        self.director_reset_btn = QPushButton(self.director_group)
        self.director_reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.director_reset_btn.clicked.connect(self._on_reset_director_prompt)
        dir_row.addWidget(self.director_preset_lbl)
        dir_row.addWidget(self.director_preset_combo, 1)
        dir_row.addWidget(self.director_reset_btn)
        dir_inner.addLayout(dir_row)

        self.director_prompt_edit = QPlainTextEdit(self.director_group)
        self.director_prompt_edit.setObjectName("SkillPromptEdit")
        self.director_prompt_edit.setMinimumHeight(110)
        self.director_prompt_edit.setMaximumHeight(165)
        self.director_prompt_edit.textChanged.connect(self._on_director_prompt_edited)
        dir_inner.addWidget(self.director_prompt_edit)

        self.director_note_lbl = QLabel(self.director_group)
        self.director_note_lbl.setWordWrap(True)
        dir_inner.addWidget(self.director_note_lbl)

        ai_layout.addWidget(self.director_group)
        ai_layout.addStretch(1)
        self.ai_scroll.setWidget(self._ai_host)
        ai_outer.addWidget(self.ai_scroll, 1)

        # ---- Tab 2: About ----
        about_page = QWidget(self.tabs)
        about_outer = QVBoxLayout(about_page)
        about_outer.setContentsMargins(0, 4, 0, 0)
        about_outer.setSpacing(0)

        self.about_scroll = QScrollArea(about_page)
        self.about_scroll.setObjectName("TransparentScroll")
        self.about_scroll.setWidgetResizable(True)
        self.about_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.about_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.about_scroll.viewport().installEventFilter(self)

        self._about_host = QWidget(self.about_scroll)
        self._about_host.setObjectName("TransparentHost")
        about_layout = QVBoxLayout(self._about_host)
        about_layout.setContentsMargins(2, 4, 8, 8)
        about_layout.setSpacing(12)

        app_card = QFrame(self._about_host)
        app_card.setObjectName("AboutAppCard")
        app_card_lay = QVBoxLayout(app_card)
        app_card_lay.setContentsMargins(18, 16, 18, 16)
        app_card_lay.setSpacing(10)

        app_hdr = QHBoxLayout()
        app_hdr.setSpacing(14)

        self.about_app_icon = QLabel(app_card)
        self.about_app_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        app_hdr.addWidget(self.about_app_icon, 0, Qt.AlignmentFlag.AlignVCenter)

        app_meta = QVBoxLayout()
        app_meta.setSpacing(3)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        self.about_app_title = QLabel(app_card)
        self.about_app_title.setObjectName("AboutAppTitle")
        self.about_brand_en = QLabel("XiyunScriptDesk", app_card)
        self.about_brand_en.setObjectName("AboutAuthorHandle")
        self.about_badge = QLabel(app_card)
        self.about_badge.setObjectName("AboutBadge")
        title_row.addWidget(self.about_app_title)
        title_row.addWidget(self.about_brand_en)
        title_row.addStretch(1)
        title_row.addWidget(self.about_badge)
        app_meta.addLayout(title_row)

        self.about_app_subtitle = QLabel(app_card)
        self.about_app_subtitle.setObjectName("AboutSubtitle")
        self.about_app_subtitle.setWordWrap(True)
        app_meta.addWidget(self.about_app_subtitle)
        app_hdr.addLayout(app_meta, 1)
        app_card_lay.addLayout(app_hdr)

        self.about_intro_lbl = QLabel(app_card)
        self.about_intro_lbl.setObjectName("AboutIntro")
        self.about_intro_lbl.setWordWrap(True)
        self.about_intro_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        app_card_lay.addWidget(self.about_intro_lbl)
        about_layout.addWidget(app_card)

        author_card = QFrame(self._about_host)
        author_card.setObjectName("AboutAuthorCard")
        author_lay = QHBoxLayout(author_card)
        author_lay.setContentsMargins(18, 16, 18, 16)
        author_lay.setSpacing(16)

        self.about_author_avatar = AvatarLabel(size=64, radius=32, parent=author_card)
        avatar_path = get_resource_path("assets/author_avatar.png")
        self.about_author_avatar.set_avatar(
            image_path=avatar_path if avatar_path.is_file() else None,
            fallback_color="#4A6FA5",
            fallback_char="熙",
        )
        author_lay.addWidget(self.about_author_avatar, 0, Qt.AlignmentFlag.AlignTop)

        author_info = QVBoxLayout()
        author_info.setSpacing(6)
        self.about_author_role = QLabel(author_card)
        self.about_author_role.setObjectName("AboutAuthorRole")
        author_info.addWidget(self.about_author_role)

        name_row = QHBoxLayout()
        name_row.setSpacing(8)
        self.about_author_name = QLabel(AUTHOR_NAME, author_card)
        self.about_author_name.setObjectName("AboutAuthorName")
        self.about_author_handle = QLabel(AUTHOR_HANDLE, author_card)
        self.about_author_handle.setObjectName("AboutAuthorHandle")
        name_row.addWidget(self.about_author_name)
        name_row.addWidget(self.about_author_handle)
        name_row.addStretch(1)
        author_info.addLayout(name_row)

        self.about_bilibili_btn = QPushButton(author_card)
        self.about_bilibili_btn.setObjectName("AboutLinkBtn")
        self.about_bilibili_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.about_bilibili_btn.setToolTip(AUTHOR_BILIBILI_URL)
        self.about_bilibili_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(AUTHOR_BILIBILI_URL))
        )
        author_info.addWidget(self.about_bilibili_btn)

        self.about_github_btn = QPushButton(author_card)
        self.about_github_btn.setObjectName("AboutLinkBtn")
        self.about_github_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.about_github_btn.setToolTip(GITHUB_REPO_URL)
        self.about_github_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(GITHUB_REPO_URL))
        )
        author_info.addWidget(self.about_github_btn)

        author_lay.addLayout(author_info, 1)
        about_layout.addWidget(author_card)

        # Development Changelog section (directly below Developer card)
        changelog_hdr = QHBoxLayout()
        changelog_hdr.setContentsMargins(2, 6, 2, 0)
        changelog_hdr.setSpacing(8)

        self.about_changelog_icon = QLabel(self._about_host)
        self.about_changelog_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        changelog_hdr.addWidget(self.about_changelog_icon, 0, Qt.AlignmentFlag.AlignVCenter)

        self.about_changelog_title = QLabel(self._about_host)
        self.about_changelog_title.setObjectName("AboutChangelogSectionTitle")
        changelog_hdr.addWidget(self.about_changelog_title, 0, Qt.AlignmentFlag.AlignVCenter)

        self.about_changelog_count = QLabel(self._about_host)
        self.about_changelog_count.setObjectName("AboutChangelogCountPill")
        changelog_hdr.addWidget(self.about_changelog_count, 0, Qt.AlignmentFlag.AlignVCenter)

        changelog_hdr.addStretch(1)

        self.about_changelog_toggle_all_btn = QToolButton(self._about_host)
        self.about_changelog_toggle_all_btn.setObjectName("AboutChangelogToggleAllBtn")
        self.about_changelog_toggle_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.about_changelog_toggle_all_btn.clicked.connect(self._on_toggle_all_changelog)
        changelog_hdr.addWidget(self.about_changelog_toggle_all_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        about_layout.addLayout(changelog_hdr)

        self._changelog_container = QWidget(self._about_host)
        self._changelog_container.setObjectName("TransparentHost")
        self._changelog_layout = QVBoxLayout(self._changelog_container)
        self._changelog_layout.setContentsMargins(0, 0, 0, 0)
        self._changelog_layout.setSpacing(10)
        about_layout.addWidget(self._changelog_container)

        about_layout.addStretch(1)
        self.about_scroll.setWidget(self._about_host)
        about_outer.addWidget(self.about_scroll, 1)

        self.tabs.addTab(general_page, "")
        self.tabs.addTab(ai_page, "")
        self.tabs.addTab(about_page, "")
        self.content_layout.addWidget(self.tabs, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        self.close_btn = QPushButton(self._body_widget)
        self.close_btn.setObjectName("PrimaryButton")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.accept)
        footer.addWidget(self.close_btn)
        self.content_layout.addLayout(footer)

    @staticmethod
    def _group_vbox(group: QGroupBox) -> QVBoxLayout:
        lay = QVBoxLayout(group)
        lay.setSpacing(10)
        return lay

    # ---- General / Appearance / Updates ----

    def _populate_combos(self) -> None:
        self._syncing_combos = True
        try:
            self.lang_combo.clear()
            self.lang_combo.addItem(tr("settings.lang_auto"), "auto")
            self.lang_combo.addItem(tr("settings.lang_zh"), "zh")
            self.lang_combo.addItem(tr("settings.lang_en"), "en")
            self.lang_combo.addItem(tr("settings.lang_ja"), "ja")
            lang_idx = self.lang_combo.findData(i18n.mode)
            self.lang_combo.setCurrentIndex(lang_idx if lang_idx >= 0 else 0)

            self.theme_combo.clear()
            self.theme_combo.addItem(tr("settings.theme_auto"), "auto")
            self.theme_combo.addItem(tr("settings.theme_light"), "light")
            self.theme_combo.addItem(tr("settings.theme_dark"), "dark")
            theme_idx = self.theme_combo.findData(theme_manager.mode)
            self.theme_combo.setCurrentIndex(theme_idx if theme_idx >= 0 else 0)
        finally:
            self._syncing_combos = False

    def _on_lang_changed(self, index: int) -> None:
        if self._syncing_combos or index < 0:
            return
        code = self.lang_combo.itemData(index)
        if isinstance(code, str):
            i18n.set_language(code)

    def _on_theme_changed(self, index: int) -> None:
        if self._syncing_combos or index < 0:
            return
        name = self.theme_combo.itemData(index)
        if isinstance(name, str):
            theme_manager.set_theme(name)

    def _on_scale_slider_changed(self, value: int) -> None:
        self.scale_value_lbl.setText(f"{value}%")
        if self._syncing_scale:
            return
        self._pending_scale = value / 100.0
        self._scale_timer.start()

    def _on_close_to_tray_toggled(self, checked: bool) -> None:
        if self._config_manager is not None:
            self._config_manager.config.close_to_tray = bool(checked)
            self._config_manager.save()

    def _on_auto_check_toggled(self, checked: bool) -> None:
        if self._config_manager is not None:
            self._config_manager.config.auto_check_update = bool(checked)
            self._config_manager.save()

    def _on_mirror_changed(self) -> None:
        if self._config_manager is not None:
            self._config_manager.config.update_mirror_url = self.mirror_edit.text().strip()
            self._config_manager.save()

    def _on_check_update_clicked(self) -> None:
        self._on_mirror_changed()
        if self._updater is None:
            return
        cur = self._updater.get_state()
        if cur.status in ("available", "downloading", "downloaded"):
            self.open_update_modal_requested.emit()
            return
        self._updater.check_for_updates_async(silent=False)

    def _render_update_status(self, state: object) -> None:
        if not isinstance(state, UpdateState):
            return
        p = theme_manager.palette
        mode_key = f"updater.mode_{state.install_type}"
        self.version_lbl.setText(
            tr("updater.current_version", version=APP_VERSION, mode=tr(mode_key))
        )
        if state.status == "checking":
            self.update_status_lbl.setText(tr("updater.checking"))
            self.update_status_lbl.setStyleSheet(f"font-size: 11.5px; color: {p.accent};")
            self.check_update_btn.setEnabled(False)
        elif state.status == "up-to-date":
            self.update_status_lbl.setText(tr("updater.up_to_date", version=APP_VERSION))
            self.update_status_lbl.setStyleSheet("font-size: 11.5px; color: #258A5D;")
            self.check_update_btn.setEnabled(True)
        elif state.status in ("available", "downloading", "downloaded") and state.release is not None:
            txt = (
                tr("updater.badge_ready")
                if state.status == "downloaded"
                else tr("updater.new_available", version=state.release.version)
            )
            self.update_status_lbl.setText(txt)
            self.update_status_lbl.setStyleSheet(f"font-size: 11.5px; font-weight: 600; color: {p.accent};")
            self.check_update_btn.setEnabled(True)
        elif state.status == "error" and state.error:
            self.update_status_lbl.setText(state.error)
            self.update_status_lbl.setStyleSheet(f"font-size: 11.5px; color: {p.danger};")
            self.check_update_btn.setEnabled(True)
        else:
            self.update_status_lbl.setText("")
            self.check_update_btn.setEnabled(True)
        self._refresh_update_cache_ui()

    def _refresh_update_cache_ui(
        self,
        cleared_bytes: Optional[int] = None,
        notice: Optional[str] = None,
        notice_is_warn: bool = False,
    ) -> None:
        if not hasattr(self, "update_cache_lbl"):
            return
        p = theme_manager.palette
        summary = get_update_cache_summary()
        is_downloading = (
            self._updater is not None and self._updater.get_state().status == "downloading"
        )
        dir_paths = (
            " / ".join(str(d) for d in summary.dirs)
            if summary.dirs
            else str(get_updates_dir(create=False))
        )
        self.update_cache_lbl.setToolTip(tr("updater.cache_dir_tip", path=dir_paths))
        self.clear_cache_btn.setText(tr("updater.cache_clear_btn"))
        self.clear_cache_btn.setEnabled(summary.file_count > 0 and not is_downloading)

        if notice:
            self.update_cache_lbl.setText(notice)
            color = p.danger if notice_is_warn else "#258A5D"
            self.update_cache_lbl.setStyleSheet(f"font-size: 11px; color: {color};")
        elif cleared_bytes is not None and cleared_bytes > 0 and summary.file_count == 0:
            self.update_cache_lbl.setText(
                tr("updater.cache_cleared", size=format_file_size(cleared_bytes))
            )
            self.update_cache_lbl.setStyleSheet("font-size: 11px; color: #258A5D;")
        elif summary.file_count > 0:
            self.update_cache_lbl.setText(
                tr(
                    "updater.cache_used",
                    count=summary.file_count,
                    size=format_file_size(summary.total_bytes),
                )
            )
            self.update_cache_lbl.setStyleSheet(f"font-size: 11px; color: {p.text_secondary};")
        else:
            self.update_cache_lbl.setText(tr("updater.cache_empty"))
            self.update_cache_lbl.setStyleSheet(f"font-size: 11px; color: {p.text_muted};")

    def _on_clear_update_cache_clicked(self) -> None:
        if self._updater is not None and self._updater.get_state().status == "downloading":
            self._refresh_update_cache_ui(
                notice=tr("updater.cache_clear_busy"),
                notice_is_warn=True,
            )
            return
        if self._updater is not None:
            deleted, freed, failed = self._updater.clear_update_cache()
        else:
            deleted, freed, failed = clear_all_update_cache()
        if failed > 0:
            self._refresh_update_cache_ui(
                notice=tr("updater.cache_clear_locked"),
                notice_is_warn=True,
            )
        elif deleted > 0:
            self._refresh_update_cache_ui(cleared_bytes=freed)
        else:
            self._refresh_update_cache_ui()

    def _on_external_scale_changed(self, scale: float) -> None:
        pct = int(round(scale * 100))
        self.scale_value_lbl.setText(f"{pct}%")
        self._syncing_scale = True
        try:
            self.scale_slider.setValue(pct)
        finally:
            self._syncing_scale = False
        self.apply_theme()

    def _on_open_folder(self) -> None:
        target = self._storage.storage_root
        target.mkdir(parents=True, exist_ok=True)
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(target))):
            StyledMessageDialog.warning(
                self,
                tr("common.warning"),
                tr("settings.open_folder_failed", path=str(target)),
            )

    def _on_change_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            tr("settings.pick_storage_title"),
            str(self._storage.storage_root),
        )
        if not chosen:
            return

        old_root = self._storage.storage_root
        new_root = Path(chosen).resolve()
        error_key = StorageManager.validate_new_storage_dir(old_root, new_root)
        if error_key is not None:
            StyledMessageDialog.warning(self, tr("settings.invalid_dir_title"), tr(error_key))
            return

        existing = self._storage.list_projects()
        migrated = False
        if existing:
            choice = StyledChoiceDialog.choose(
                self,
                tr("settings.migrate_title"),
                tr("settings.migrate_body", count=len(existing), new_dir=str(new_root)),
                [
                    ("copy", tr("settings.migrate_copy"), "primary"),
                    ("switch", tr("settings.migrate_switch_only"), "normal"),
                    ("cancel", tr("settings.migrate_cancel"), "normal"),
                ],
            )
            if choice in (None, "cancel"):
                return
            if choice == "copy":
                try:
                    StorageManager.migrate_storage(old_root, new_root)
                    migrated = True
                except OSError as exc:
                    StyledMessageDialog.warning(
                        self,
                        tr("settings.migrate_failed_title"),
                        tr("settings.migrate_failed_body", error=str(exc)),
                    )
                    return

        self.path_edit.setText(str(new_root))
        self.storage_dir_changed.emit(str(new_root), migrated)
        if migrated:
            StyledMessageDialog.info(
                self,
                tr("settings.migrate_done_title"),
                tr("settings.migrate_done_body"),
            )

    # ---- AI API Presets ----

    def _current_ai_profile(self) -> Optional[AIProfile]:
        idx = self.ai_profile_combo.currentIndex()
        if 0 <= idx < len(self._ai_profiles):
            return self._ai_profiles[idx]
        return None

    def _load_ai_profiles_into_combo(self, select_id: Optional[str] = None) -> None:
        target_id = select_id or (
            self._config_manager.config.active_ai_profile_id if self._config_manager else ""
        )
        self._syncing_ai = True
        try:
            self.ai_profile_combo.clear()
            target_idx = 0
            for idx, prof in enumerate(self._ai_profiles):
                self.ai_profile_combo.addItem(prof.name, prof.id)
                if prof.id == target_id:
                    target_idx = idx
            if self._ai_profiles:
                self.ai_profile_combo.setCurrentIndex(target_idx)
        finally:
            self._syncing_ai = False
        self._populate_ai_form()

    def _populate_ai_form(self) -> None:
        prof = self._current_ai_profile()
        self._syncing_ai = True
        try:
            if prof is None:
                return
            self.ai_name_edit.setText(prof.name)
            self.ai_url_edit.setText(prof.base_url)
            self.ai_key_edit.setText(prof.api_key)
            self.ai_model_edit.setText(prof.model)
            self.ai_ctx_spin.setValue(int(prof.context_length))
            self.ai_max_tokens_spin.setValue(int(prof.max_tokens))
            self.ai_temp_spin.setValue(float(prof.temperature))
            self.ai_top_p_spin.setValue(float(prof.top_p))
            self.ai_history_spin.setValue(int(prof.history_turns))
            self.ai_timeout_spin.setValue(int(prof.timeout_sec))
            self.ai_vision_cb.setChecked(bool(prof.supports_vision))
            self.ai_extra_sys_edit.setText(prof.system_prompt_extra)
            self.ai_del_btn.setEnabled(len(self._ai_profiles) > 1)
            self.ai_test_status_lbl.clear()
        finally:
            self._syncing_ai = False

    def _on_ai_profile_selected(self, index: int) -> None:
        if self._syncing_ai or index < 0 or index >= len(self._ai_profiles):
            return
        self._populate_ai_form()
        self._persist_ai_profiles(active_id=self._ai_profiles[index].id)

    def _on_ai_field_changed(self, *_: object) -> None:
        if self._syncing_ai:
            return
        prof = self._current_ai_profile()
        if prof is None:
            return
        prof.name = self.ai_name_edit.text().strip() or prof.id
        prof.base_url = self.ai_url_edit.text().strip()
        prof.api_key = self.ai_key_edit.text().strip()
        prof.model = self.ai_model_edit.text().strip()
        prof.context_length = int(self.ai_ctx_spin.value())
        prof.max_tokens = int(self.ai_max_tokens_spin.value())
        prof.temperature = round(float(self.ai_temp_spin.value()), 2)
        prof.top_p = round(float(self.ai_top_p_spin.value()), 2)
        prof.history_turns = int(self.ai_history_spin.value())
        prof.timeout_sec = int(self.ai_timeout_spin.value())
        prof.supports_vision = bool(self.ai_vision_cb.isChecked())
        prof.system_prompt_extra = self.ai_extra_sys_edit.text().strip()
        idx = self.ai_profile_combo.currentIndex()
        if idx >= 0:
            self._syncing_ai = True
            self.ai_profile_combo.setItemText(idx, prof.name)
            self._syncing_ai = False
        self._persist_ai_profiles(active_id=prof.id)

    def _persist_ai_profiles(self, active_id: Optional[str] = None) -> None:
        if self._config_manager is None:
            return
        self._config_manager.config.ai_profiles = [p.to_dict() for p in self._ai_profiles]
        if active_id:
            self._config_manager.config.active_ai_profile_id = active_id
        self._config_manager.save()
        self.ai_config_changed.emit()

    def _show_add_preset_menu(self) -> None:
        templates = [
            ("ai.cfg_add_deepseek", "DeepSeek Chat", "https://api.deepseek.com/v1", "deepseek-chat", False),
            ("ai.cfg_add_ollama", "Ollama 本地模型", "http://127.0.0.1:11434/v1", "qwen2.5vl:7b", True),
            ("ai.cfg_add_lmstudio", "LM Studio 本地模型", "http://127.0.0.1:1234/v1", "local-model", True),
            ("ai.cfg_add_custom", "Custom OpenAI API", "https://api.openai.com/v1", "", False),
        ]

        def _populate(menu: PersistentMenu) -> None:
            for key, name, url, model, vision in templates:
                menu.add_item(
                    tr(key),
                    callback=lambda n=name, u=url, m=model, v=vision: self._add_ai_preset(n, u, m, v),
                )

        PersistentMenu.toggle_for(self.ai_add_btn, _populate, prefer_above=False, min_width=210)

    def _add_ai_preset(self, name: str, base_url: str, model: str, vision: bool) -> None:
        new_prof = AIProfile(
            id=f"prof_{uuid.uuid4().hex[:8]}",
            name=name,
            base_url=base_url,
            api_key="",
            model=model,
            supports_vision=vision,
            temperature=0.7,
        )
        self._ai_profiles.append(new_prof)
        self._load_ai_profiles_into_combo(select_id=new_prof.id)
        self._persist_ai_profiles(active_id=new_prof.id)

    def _on_delete_ai_profile(self) -> None:
        if len(self._ai_profiles) <= 1:
            return
        prof = self._current_ai_profile()
        if prof is None:
            return
        if not StyledMessageDialog.confirm(
            self,
            tr("ai.cfg_delete_preset"),
            tr("ai.cfg_delete_confirm", name=prof.name),
            confirm_text=tr("ai.cfg_delete_preset"),
            danger=True,
        ):
            return
        self._ai_profiles = [p for p in self._ai_profiles if p.id != prof.id]
        next_id = self._ai_profiles[0].id
        self._load_ai_profiles_into_combo(select_id=next_id)
        self._persist_ai_profiles(active_id=next_id)

    def _toggle_api_key_visibility(self) -> None:
        self._key_visible = not self._key_visible
        self.ai_key_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if self._key_visible else QLineEdit.EchoMode.Password
        )
        self.ai_key_toggle_btn.setText(tr("ai.cfg_hide_key" if self._key_visible else "ai.cfg_show_key"))

    def _on_test_ai_connection(self) -> None:
        prof = self._current_ai_profile()
        if prof is None:
            return
        p = theme_manager.palette
        self.ai_test_btn.setEnabled(False)
        self.ai_test_status_lbl.setText(tr("ai.cfg_testing"))
        self.ai_test_status_lbl.setStyleSheet(f"font-size: 11.5px; color: {p.accent};")
        self._ai_client.test_connection_async(prof)

    def _on_ai_test_finished(self, ok: bool, message: str) -> None:
        p = theme_manager.palette
        self.ai_test_btn.setEnabled(True)
        self.ai_test_status_lbl.setText(message)
        color = "#258A5D" if ok else p.danger
        self.ai_test_status_lbl.setStyleSheet(f"font-size: 11.5px; color: {color};")

    def _sync_about_host_width(self) -> None:
        if hasattr(self, "about_scroll"):
            vw = self.about_scroll.viewport().width()
            if vw > 40:
                self._about_host.setMaximumWidth(vw)
        if hasattr(self, "ai_scroll"):
            avw = self.ai_scroll.viewport().width()
            if avw > 40:
                self._ai_host.setMaximumWidth(avw)

    def _populate_director_controls(self) -> None:
        if not hasattr(self, "director_preset_combo"):
            return
        preset_id = (
            self._config_manager.config.director_preset_id
            if self._config_manager is not None
            else "default"
        )
        custom_text = (
            self._config_manager.config.director_custom_prompt
            if self._config_manager is not None
            else ""
        )
        if preset_id not in VALID_DIRECTOR_PRESET_IDS:
            preset_id = "default"
        self._syncing_director = True
        try:
            self.director_preset_combo.clear()
            for pid in (*DIRECTOR_PRESET_IDS, "custom"):
                self.director_preset_combo.addItem(tr(director_preset_title_key(pid)), pid)
            idx = self.director_preset_combo.findData(preset_id)
            self.director_preset_combo.setCurrentIndex(idx if idx >= 0 else 0)
            target_text = (
                custom_text
                if preset_id == "custom"
                else get_preset_prompt_text(preset_id)
            )
            if self.director_prompt_edit.toPlainText() != target_text:
                self.director_prompt_edit.setPlainText(target_text)
        finally:
            self._syncing_director = False

    def _on_director_preset_changed(self, index: int) -> None:
        if self._syncing_director or index < 0:
            return
        pid = self.director_preset_combo.itemData(index)
        if not isinstance(pid, str):
            return
        self._syncing_director = True
        try:
            if pid == "custom":
                text = self.director_prompt_edit.toPlainText()
                if self._config_manager is not None:
                    self._config_manager.config.director_preset_id = "custom"
                    self._config_manager.config.director_custom_prompt = text
                    self._config_manager.save()
            else:
                text = get_preset_prompt_text(pid)
                self.director_prompt_edit.setPlainText(text)
                if self._config_manager is not None:
                    self._config_manager.config.director_preset_id = pid
                    self._config_manager.config.director_custom_prompt = ""
                    self._config_manager.save()
        finally:
            self._syncing_director = False
        self.director_prompt_changed.emit()

    def _on_director_prompt_edited(self) -> None:
        if self._syncing_director:
            return
        text = self.director_prompt_edit.toPlainText()
        if self._config_manager is not None:
            self._config_manager.config.director_preset_id = "custom"
            self._config_manager.config.director_custom_prompt = text
            self._config_manager.save()
        custom_idx = self.director_preset_combo.findData("custom")
        if custom_idx >= 0 and self.director_preset_combo.currentIndex() != custom_idx:
            self._syncing_director = True
            try:
                self.director_preset_combo.setCurrentIndex(custom_idx)
            finally:
                self._syncing_director = False
        self.director_prompt_changed.emit()

    def _on_reset_director_prompt(self) -> None:
        self._syncing_director = True
        try:
            default_txt = get_preset_prompt_text("default")
            self.director_prompt_edit.setPlainText(default_txt)
            idx = self.director_preset_combo.findData("default")
            if idx >= 0:
                self.director_preset_combo.setCurrentIndex(idx)
            if self._config_manager is not None:
                self._config_manager.config.director_preset_id = "default"
                self._config_manager.config.director_custom_prompt = ""
                self._config_manager.save()
        finally:
            self._syncing_director = False
        self.director_prompt_changed.emit()

    def _rebuild_changelog_cards(self) -> None:
        while self._changelog_layout.count():
            item = self._changelog_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._changelog_cards.clear()

        entries = get_changelog_entries(i18n.language)
        for entry in entries:
            if entry.version not in self._changelog_expanded:
                self._changelog_expanded[entry.version] = False
            card = _ChangelogVersionCard(
                entry,
                expanded=self._changelog_expanded[entry.version],
                parent=self._changelog_container,
            )
            card.toggled.connect(self._on_changelog_card_toggled)
            self._changelog_layout.addWidget(card)
            self._changelog_cards.append(card)

        self.about_changelog_count.setText(tr("about.changelog_count", count=len(entries)))
        self._sync_changelog_toggle_all_label()
        self._sync_about_host_width()

    def _on_changelog_card_toggled(self, version: str, expanded: bool) -> None:
        self._changelog_expanded[version] = bool(expanded)
        self._sync_changelog_toggle_all_label()

    def _on_toggle_all_changelog(self) -> None:
        any_expanded = any(c.is_expanded for c in self._changelog_cards)
        target = not any_expanded
        self._about_host.setUpdatesEnabled(False)
        try:
            for card in self._changelog_cards:
                self._changelog_expanded[card.version] = target
                card.set_expanded(target, emit_signal=False)
        finally:
            self._about_host.setUpdatesEnabled(True)
        self._sync_changelog_toggle_all_label()

    def _sync_changelog_toggle_all_label(self) -> None:
        any_expanded = any(c.is_expanded for c in self._changelog_cards)
        self.about_changelog_toggle_all_btn.setText(
            tr("about.changelog_collapse_all" if any_expanded else "about.changelog_expand_all")
        )

    def eventFilter(self, watched, event) -> bool:  # type: ignore[override]
        if event.type() == QEvent.Type.Resize and (
            (hasattr(self, "about_scroll") and watched is self.about_scroll.viewport())
            or (hasattr(self, "ai_scroll") and watched is self.ai_scroll.viewport())
        ):
            self._sync_about_host_width()
        return super().eventFilter(watched, event)

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self._sync_about_host_width()

    def retranslate_ui(self, *_: object) -> None:
        self.setWindowTitle(tr("settings.title"))
        self.tabs.setTabText(0, tr("settings.tab_general"))
        self.tabs.setTabText(1, tr("settings.tab_ai"))
        self.tabs.setTabText(2, tr("settings.tab_about"))

        self.storage_group.setTitle(tr("settings.group_storage"))
        self.storage_label.setText(tr("settings.storage_label"))
        self.open_folder_btn.setText(tr("settings.open_folder"))
        self.change_folder_btn.setText(tr("settings.change_folder"))
        self.open_backups_btn.setText(tr("settings.open_backups"))
        self.storage_note.setText(tr("settings.storage_note"))
        self.appearance_group.setTitle(tr("settings.group_appearance"))
        self.lang_label.setText(tr("settings.language_label"))
        self.theme_label.setText(tr("settings.theme_label"))
        self.scale_label.setText(tr("scale.label"))
        self.scale_slider.setToolTip(tr("scale.tooltip"))
        self.scale_reset_btn.setText(tr("scale.reset"))
        self.scale_reset_btn.setToolTip(tr("scale.reset_tip"))
        self.close_to_tray_cb.setText(tr("settings.close_to_tray"))
        self.update_group.setTitle(tr("settings.group_update"))
        self.auto_check_cb.setText(tr("updater.auto_check"))
        self.mirror_lbl.setText(tr("updater.mirror_label"))
        self.mirror_edit.setPlaceholderText(tr("updater.mirror_placeholder"))
        self.check_update_btn.setText(tr("updater.check_now"))
        self.releases_btn.setText(tr("updater.open_releases"))
        if self._updater is not None:
            self._render_update_status(self._updater.get_state())
        else:
            self.version_lbl.setText(
                tr("updater.current_version", version=APP_VERSION, mode=tr("updater.mode_dev"))
            )
            self._refresh_update_cache_ui()

        self.ai_group.setTitle(tr("ai.cfg_group_profile"))
        self.ai_profile_lbl.setText(tr("ai.cfg_profile_label"))
        self.ai_add_btn.setText(tr("ai.cfg_add_preset"))
        self.ai_del_btn.setText(tr("ai.cfg_delete_preset"))
        self.ai_name_lbl.setText(tr("ai.cfg_name_label"))
        self.ai_url_lbl.setText(tr("ai.cfg_base_url_label"))
        self.ai_url_edit.setPlaceholderText(tr("ai.cfg_base_url_tip"))
        self.ai_key_lbl.setText(tr("ai.cfg_api_key_label"))
        self.ai_key_edit.setPlaceholderText(tr("ai.cfg_api_key_placeholder"))
        self.ai_key_toggle_btn.setText(tr("ai.cfg_hide_key" if self._key_visible else "ai.cfg_show_key"))
        self.ai_model_lbl.setText(tr("ai.cfg_model_label"))
        self.ai_model_edit.setPlaceholderText(tr("ai.cfg_model_placeholder"))
        self.ai_ctx_lbl.setText(tr("ai.cfg_context_length"))
        self.ai_ctx_spin.setSpecialValueText(tr("ai.cfg_auto_default"))
        self.ai_max_tokens_lbl.setText(tr("ai.cfg_max_tokens"))
        self.ai_max_tokens_spin.setSpecialValueText(tr("ai.cfg_auto_default"))
        self.ai_temp_lbl.setText(tr("ai.cfg_temp_label").rstrip(":："))
        self.ai_top_p_lbl.setText(tr("ai.cfg_top_p"))
        self.ai_history_lbl.setText(tr("ai.cfg_history_turns"))
        self.ai_history_spin.setSuffix(tr("ai.cfg_unit_msgs"))
        self.ai_timeout_lbl.setText(tr("ai.cfg_timeout"))
        self.ai_timeout_spin.setSuffix(tr("ai.cfg_unit_sec"))
        self.ai_vision_cb.setText(tr("ai.cfg_vision_check"))
        self.ai_extra_sys_lbl.setText(tr("ai.cfg_extra_sys"))
        self.ai_extra_sys_edit.setPlaceholderText(tr("ai.cfg_extra_sys_placeholder"))
        self.ai_test_btn.setText(tr("ai.cfg_test_btn"))
        self.ai_note_lbl.setText(tr("ai.cfg_note"))
        self.director_group.setTitle(tr("director.group_title"))
        self.director_preset_lbl.setText(tr("director.preset_label"))
        self.director_reset_btn.setText(tr("director.reset_btn"))
        self.director_note_lbl.setText(tr("director.note"))
        self._populate_director_controls()

        self.about_app_title.setText(tr("app.brand"))
        self.about_badge.setText(f"v{APP_VERSION} · {tr('about.license_badge')}")
        self.about_app_subtitle.setText(tr("about.app_subtitle"))
        self.about_intro_lbl.setText(tr("about.app_intro"))
        self.about_author_role.setText(tr("about.author_section"))
        bili_short = AUTHOR_BILIBILI_URL.removeprefix("https://")
        gh_short = GITHUB_REPO_URL.removeprefix("https://")
        self.about_bilibili_btn.setText(f"  {tr('about.link_bilibili')}   ·   {bili_short}")
        self.about_github_btn.setText(f"  {tr('about.link_github')}   ·   {gh_short}")
        self.about_changelog_title.setText(tr("about.changelog_title"))
        self._rebuild_changelog_cards()

        self.close_btn.setText(tr("settings.close"))
        self._populate_combos()

    def apply_theme(self, *_: object) -> None:
        p = theme_manager.palette
        s = theme_manager.scaled
        self.open_folder_btn.setIcon(get_icon("folder", p.text_primary, 15, self))
        self.open_backups_btn.setIcon(get_icon("history", p.text_primary, 14, self))
        self.check_update_btn.setIcon(get_icon("refresh", p.text_primary, 14, self))
        self.releases_btn.setIcon(get_icon("external_link", p.text_secondary, 14, self))
        self.clear_cache_btn.setIcon(get_icon("trash", p.text_secondary, 13, self))
        self._refresh_update_cache_ui()
        self.ai_test_btn.setIcon(get_icon("sparkles", p.accent, 14, self))
        self.storage_note.setStyleSheet(f"font-size: 11px; color: {p.text_secondary};")
        self.ai_note_lbl.setStyleSheet(f"font-size: 11px; color: {p.text_secondary};")
        self.director_note_lbl.setStyleSheet(f"font-size: 11px; color: {p.text_secondary};")

        app_icon_sz = s(56, 44)
        self.about_app_icon.setFixedSize(app_icon_sz, app_icon_sz)
        icon_path = get_resource_path("assets/app_icon.png")
        if icon_path.is_file():
            self.about_app_icon.setPixmap(QIcon(str(icon_path)).pixmap(QSize(app_icon_sz, app_icon_sz)))
        av_sz = s(64, 52)
        self.about_author_avatar.set_avatar_size(av_sz, av_sz // 2)
        ic_link = s(16, 13)
        self.about_bilibili_btn.setIconSize(QSize(ic_link, ic_link))
        self.about_bilibili_btn.setIcon(get_icon("bilibili", p.accent, ic_link, self))
        self.about_github_btn.setIconSize(QSize(ic_link, ic_link))
        self.about_github_btn.setIcon(get_icon("github", p.text_primary, ic_link, self))
        ic_hist = s(15, 13)
        self.about_changelog_icon.setFixedSize(ic_hist, ic_hist)
        self.about_changelog_icon.setPixmap(
            get_icon("history", p.accent, ic_hist, self).pixmap(QSize(ic_hist, ic_hist))
        )
        for card in self._changelog_cards:
            card.apply_theme()
        self._sync_about_host_width()

    def done(self, result: int) -> None:  # type: ignore[override]
        self._scale_timer.stop()
        self._on_mirror_changed()
        if self._updater is not None:
            try:
                self._updater.state_changed.disconnect(self._render_update_status)
            except (RuntimeError, TypeError):
                pass
        try:
            i18n.language_changed.disconnect(self.retranslate_ui)
        except (RuntimeError, TypeError):
            pass
        try:
            theme_manager.theme_changed.disconnect(self.apply_theme)
        except (RuntimeError, TypeError):
            pass
        try:
            theme_manager.scale_changed.disconnect(self._on_external_scale_changed)
        except (RuntimeError, TypeError):
            pass
        super().done(result)
