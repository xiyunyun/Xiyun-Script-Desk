"""Frameless Windows main window with native Aero Snap, compact workbench UI, and styled dialogs."""

from __future__ import annotations

from datetime import datetime
import hashlib
import os
from pathlib import Path
import sys
from typing import List, Optional, Tuple

from PySide6.QtCore import QEvent, QFileSystemWatcher, QRect, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QGuiApplication,
    QIcon,
    QKeySequence,
    QResizeEvent,
    QShortcut,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QSlider,
    QSplitter,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from core.agent_bridge import (
    align_block_ids,
    blocks_semantically_equal,
    compute_file_sha256,
    detect_offline_mirror_changes,
    parse_mirror_md_to_blocks,
    write_agent_guide_files,
)
from core.ai_parser import parse_ai_text_to_blocks, preserve_composition_specs
from core.config import ConfigManager
from core.director_prompts import resolve_director_prompt
from core.exporter import compute_script_stats
from core.history import HistoryEntry, HistoryStack
from core.i18n import i18n, reserved_asset_category_labels, tr
from core.models import CharacterAsset, ScriptProject
from core.paths import get_fallback_storage_dir, get_resource_path, is_dir_writable
from core.storage import StorageManager
from core.updater import CloudUpdater, UpdateState
from ui.ai_panel import AIAssistantPanel
from ui.character_sidebar import CharacterSidebar
from ui.composition_desk import CompositionDeskWindow
from ui.editor_canvas import EditorCanvas
from ui.export_dialog import ExportDialog
from ui.storyboard_dialog import StoryboardDialog
from ui.settings_dialog import SettingsDialog
from ui.theme import MAX_UI_SCALE, MIN_UI_SCALE, theme_manager
from ui.top_bar import TopBar
from ui.update_dialog import UpdateDialog
from ui.widgets.avatar_label import clear_avatar_cache
from ui.widgets.backdrop_overlay import WindowBackdropOverlay
from ui.widgets.backup_dialog import ProjectBackupsDialog
from ui.widgets.composition_thumb import clear_composition_thumb_cache
from ui.widgets.custom_dialogs import (
    DuplicateProjectDialog,
    StyledChoiceDialog,
    StyledInputDialog,
    StyledMessageDialog,
)
from ui.widgets.inline_pill import clear_pill_cache
from ui.widgets.persistent_popup import PersistentOverlay
from ui.widgets.project_manager_dialog import ProjectManagerDialog
from ui.widgets.script_convert_dialog import ScriptConvertDialog
from ui.win_frameless import (
    IS_WINDOWS,
    enable_win_frameless,
    handle_win_native_event,
    physical_to_widget_local,
)


class MainWindow(QMainWindow):
    """True Windows frameless QMainWindow retaining Aero Snap and 8-direction resize."""

    AUTO_COLLAPSE_WIDTH = 820
    COMPACT_TOPBAR_WIDTH = 1020
    ULTRA_COMPACT_TOPBAR_WIDTH = 740
    TYPING_COALESCE_MS = 800

    def __init__(self, config_manager: ConfigManager) -> None:
        super().__init__()
        self.config_manager = config_manager
        self.cfg = config_manager.config

        if IS_WINDOWS:
            self.setWindowFlags(
                Qt.WindowType.Window
                | Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowMinMaxButtonsHint
                | Qt.WindowType.WindowSystemMenuHint
            )
        self._win_style_applied = False

        storage_root = self._ensure_writable_storage_root(
            config_manager.resolved_storage_dir()
        )
        self.storage = StorageManager(storage_root)
        self.storage.ensure_ready()
        try:
            write_agent_guide_files(
                self.storage.storage_root,
                director_prompt=self._current_director_prompt(),
            )
        except OSError:
            pass

        migrated_map = self.storage.migrate_legacy_project_dirs()
        if self.cfg.last_project_id and self.cfg.last_project_id in migrated_map:
            self.cfg.last_project_id = migrated_map[self.cfg.last_project_id]
            self.config_manager.save()

        app_icon = QApplication.windowIcon()
        if not app_icon.isNull():
            self.setWindowIcon(app_icon)

        self.project: ScriptProject = self._load_or_create_initial_project()
        self._focused_char_id: Optional[str] = None
        self._dialogue_only: bool = False
        self._user_collapsed_sidebar: bool = self.cfg.sidebar_collapsed
        self._auto_collapsed_by_width: bool = False
        self._dirty: bool = False
        self._user_sidebar_width: int = max(210, min(340, int(self.cfg.splitter_sizes[0])))
        self._user_ai_panel_width: int = max(280, int(self.cfg.ai_panel_width))
        self._applying_splitter_lock: bool = False

        self.history = HistoryStack(max_steps=80)
        self._committed_entry = HistoryEntry(project_snapshot=self.project.clone())
        self._typing_active_key: Optional[Tuple[str, str]] = None
        self._typing_timer = QTimer(self)
        self._typing_timer.setSingleShot(True)
        self._typing_timer.setInterval(self.TYPING_COALESCE_MS)
        self._typing_timer.timeout.connect(self._commit_pending_typing)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(800)
        self._save_timer.timeout.connect(self.flush_save)

        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.setInterval(40)
        self._resize_timer.timeout.connect(self._apply_responsive_layout)

        self._syncing_scale = False
        self._pending_scale = theme_manager.scale
        self._scale_timer = QTimer(self)
        self._scale_timer.setSingleShot(True)
        self._scale_timer.setInterval(40)
        self._scale_timer.timeout.connect(lambda: theme_manager.set_scale(self._pending_scale))

        self._project_list_dirty = False
        self._ai_ctx_timer = QTimer(self)
        self._ai_ctx_timer.setSingleShot(True)
        self._ai_ctx_timer.setInterval(250)
        self._ai_ctx_timer.timeout.connect(self._refresh_ai_context_if_visible)

        self._splitter_save_timer = QTimer(self)
        self._splitter_save_timer.setSingleShot(True)
        self._splitter_save_timer.setInterval(300)
        self._splitter_save_timer.timeout.connect(self.config_manager.save)

        self._stats_timer = QTimer(self)
        self._stats_timer.setSingleShot(True)
        self._stats_timer.setInterval(150)
        self._stats_timer.timeout.connect(self._update_status_bar)

        self._force_quit: bool = False
        self._was_maximized_before_tray: bool = False
        self._tray_notified_once: bool = False
        self._tray_icon: Optional[QSystemTrayIcon] = None
        self._tray_menu: Optional[QMenu] = None
        self._tray_show_action: Optional[QAction] = None
        self._tray_quit_action: Optional[QAction] = None

        self._mirror_watcher = QFileSystemWatcher(self)
        self._mirror_watcher.fileChanged.connect(self._schedule_mirror_reload_check)
        self._mirror_watcher.directoryChanged.connect(self._schedule_mirror_reload_check)
        self._mirror_reload_timer = QTimer(self)
        self._mirror_reload_timer.setSingleShot(True)
        self._mirror_reload_timer.setInterval(380)
        self._mirror_reload_timer.timeout.connect(self._check_external_mirror_change)

        self._external_status_timer = QTimer(self)
        self._external_status_timer.setSingleShot(True)
        self._external_status_timer.setInterval(4000)
        self._external_status_timer.timeout.connect(self._restore_saved_status_after_sync)

        self._status_notice_timer = QTimer(self)
        self._status_notice_timer.setSingleShot(True)
        self._status_notice_timer.timeout.connect(self._clear_status_notice)
        self._active_status_notice: str = ""

        self.setMinimumSize(640, 480)
        self._build_ui()
        self._setup_system_tray()
        self._setup_shortcuts()
        self._restore_window_geometry()
        self._reload_project_ui(reset_history=True)

        self.updater = CloudUpdater(
            get_mirror_url=lambda: self.cfg.update_mirror_url,
            parent=self,
        )
        self.updater.state_changed.connect(self._on_update_state_changed)
        self._update_dialog: Optional[UpdateDialog] = None
        self._comp_desk: Optional[CompositionDeskWindow] = None
        self._backdrop_overlay = WindowBackdropOverlay(self)
        self._backdrop_overlay.clicked.connect(self._on_backdrop_clicked)
        self._backdrop_refresh_timer = QTimer(self)
        self._backdrop_refresh_timer.setSingleShot(True)
        self._backdrop_refresh_timer.setInterval(60)
        self._backdrop_refresh_timer.timeout.connect(self._backdrop_overlay.refresh_snapshot)

        i18n.language_changed.connect(self._on_language_changed)
        theme_manager.theme_changed.connect(self._on_theme_changed)
        theme_manager.scale_changed.connect(self._on_scale_changed)

        # Silent startup update check (deferred 3s so launch stays instant)
        if os.environ.get("XIYUN_AUTOCLOSE_MS", "").strip() == "":
            QTimer.singleShot(2500, self._run_startup_update_cleanup)
        if self.cfg.auto_check_update and os.environ.get("XIYUN_AUTOCLOSE_MS", "").strip() == "":
            QTimer.singleShot(3000, lambda: self.updater.check_for_updates_async(silent=True))
        if os.environ.get("XIYUN_AUTOCLOSE_MS", "").strip() == "":
            QTimer.singleShot(250, self._check_offline_mirror_diff)

    def _run_startup_update_cleanup(self, retry_remaining: int = 2) -> None:
        _deleted, _freed, locked = self.updater.cleanup_obsolete_cache()
        if locked > 0 and retry_remaining > 0:
            QTimer.singleShot(
                6000, lambda: self._run_startup_update_cleanup(retry_remaining - 1)
            )

    def _current_director_prompt(self) -> str:
        return resolve_director_prompt(
            self.cfg.director_preset_id,
            self.cfg.director_custom_prompt,
        )

    def _sync_agent_guide_file(self) -> None:
        try:
            write_agent_guide_files(
                self.storage.storage_root,
                director_prompt=self._current_director_prompt(),
            )
        except OSError:
            pass

    def _ensure_writable_storage_root(self, candidate: Path) -> Path:
        if is_dir_writable(candidate):
            return candidate
        fallback = get_fallback_storage_dir()
        choice = StyledChoiceDialog.choose(
            self,
            tr("startup.unwritable_title"),
            tr("startup.unwritable_body", path=str(candidate), fallback=str(fallback)),
            [
                ("choose", tr("startup.unwritable_choose"), "primary"),
                ("fallback", tr("startup.unwritable_fallback"), "normal"),
            ],
        )
        if choice == "choose":
            picked = QFileDialog.getExistingDirectory(
                self, tr("settings.pick_storage_title"), str(Path.home())
            )
            if picked and is_dir_writable(Path(picked)):
                resolved = Path(picked).resolve()
                self.cfg.storage_dir = str(resolved)
                self.config_manager.save()
                return resolved
        fallback.mkdir(parents=True, exist_ok=True)
        self.cfg.storage_dir = str(fallback.resolve())
        self.config_manager.save()
        return fallback.resolve()

    def _load_or_create_initial_project(self) -> ScriptProject:
        if self.cfg.last_project_id:
            loaded = self.storage.load_project(self.cfg.last_project_id)
            if loaded is not None:
                return loaded
        summaries = self.storage.list_projects()
        if summaries:
            loaded = self.storage.load_project(summaries[0].id)
            if loaded is not None:
                self.cfg.last_project_id = loaded.id
                self.config_manager.save()
                return loaded
        proj = self.storage.create_project(tr("app.default_project_title"))
        self.cfg.last_project_id = proj.id
        self.config_manager.save()
        return proj

    def _build_ui(self) -> None:
        self._root_frame = QFrame(self)
        self._root_frame.setObjectName("MainWindowRoot")
        self._root_frame.setProperty("maximized", "false")
        root = QVBoxLayout(self._root_frame)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.top_bar = TopBar(self._root_frame)
        self.top_bar.set_auto_alternate_checked(self.cfg.auto_alternate_speaker)
        self.top_bar.toggle_sidebar_clicked.connect(self._on_toggle_sidebar_clicked)
        self.top_bar.open_project_manager_clicked.connect(self._on_open_project_manager)
        self.top_bar.project_selected.connect(self._on_project_selected)
        self.top_bar.project_switcher_about_to_open.connect(self._ensure_project_list_fresh)
        self.top_bar.new_project_clicked.connect(self._on_new_project)
        self.top_bar.import_project_clicked.connect(self._on_import_project)
        self.top_bar.backups_project_clicked.connect(self._on_open_project_backups)
        self.top_bar.duplicate_project_clicked.connect(self._on_duplicate_project)
        self.top_bar.rename_project_clicked.connect(self._on_rename_project)
        self.top_bar.delete_project_clicked.connect(self._on_delete_project)
        self.top_bar.composition_desk_clicked.connect(lambda: self._on_open_composition_desk(""))
        self.top_bar.storyboard_clicked.connect(self._on_open_storyboard)
        self.top_bar.dialogue_only_toggled.connect(self._on_dialogue_only_toggled)
        self.top_bar.auto_alternate_toggled.connect(self._on_auto_alternate_toggled)
        self.top_bar.toggle_ai_panel_clicked.connect(self._on_toggle_ai_panel)
        self.top_bar.settings_clicked.connect(lambda: self._on_open_settings("general"))
        self.top_bar.export_clicked.connect(self._on_export_clicked)
        self.top_bar.update_badge_clicked.connect(self.show_update_dialog)
        self.top_bar.minimize_clicked.connect(self.showMinimized)
        self.top_bar.maximize_clicked.connect(self._toggle_maximize_restore)
        self.top_bar.close_clicked.connect(self.close)
        root.addWidget(self.top_bar)

        self.splitter = QSplitter(Qt.Orientation.Horizontal, self._root_frame)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(1)

        self.sidebar = CharacterSidebar(
            parent=self.splitter,
            resolve_image_path=self._resolve_character_image,
            resolve_source_image_path=self._resolve_character_source_image,
            count_dialogue_refs=self._count_dialogue_refs,
        )
        self.sidebar.images_imported.connect(self._on_images_imported)
        self.sidebar.character_ref_insert_requested.connect(self._on_char_ref_insert_requested)
        self.sidebar.character_insert_requested.connect(self._on_char_insert_requested)
        self.sidebar.character_focus_toggled.connect(self._on_char_focus_toggled)
        self.sidebar.character_find_refs_requested.connect(
            lambda cid: self.editor_canvas.open_find_for_character(cid)
        )
        self.sidebar.status_notice.connect(self.show_status_notice)
        self.sidebar.character_category_changed.connect(self._on_char_category_changed)
        self.sidebar.category_added.connect(self._on_asset_category_added)
        self.sidebar.category_renamed.connect(self._on_asset_category_renamed)
        self.sidebar.category_deleted.connect(self._on_asset_category_deleted)
        self.sidebar.character_renamed.connect(self._on_char_renamed)
        self.sidebar.character_alias_changed.connect(self._on_char_alias_changed)
        self.sidebar.character_color_changed.connect(self._on_char_color_changed)
        self.sidebar.character_avatar_cropped.connect(self._on_char_avatar_cropped)
        self.sidebar.character_deleted.connect(self._on_char_deleted)
        self.sidebar.characters_reordered.connect(self._on_characters_reordered)

        self.editor_canvas = EditorCanvas(
            resolve_image_path=self._resolve_character_image,
            parent=self.splitter,
        )
        self.editor_canvas.set_auto_alternate_speaker(self.cfg.auto_alternate_speaker)
        self.editor_canvas.project_modified.connect(self.mark_dirty)
        self.editor_canvas.before_structural_change.connect(self._record_structural_before)
        self.editor_canvas.typing_activity.connect(self._on_typing_activity)
        self.editor_canvas.undo_requested.connect(self.perform_undo)
        self.editor_canvas.redo_requested.connect(self.perform_redo)
        self.editor_canvas.clear_filters_requested.connect(self._on_clear_filters)
        self.editor_canvas.import_images_requested.connect(self.sidebar._on_pick_images)
        self.editor_canvas.composition_edit_requested.connect(self._on_open_composition_desk)
        self.editor_canvas.active_block_changed.connect(
            self._on_active_block_changed
        )
        self.editor_canvas.project_modified.connect(self._schedule_ai_context_refresh)

        self.ai_panel = AIAssistantPanel(
            config_manager=self.config_manager,
            get_project=lambda: self.project,
            get_storage=lambda: self.storage,
            get_active_block_id=self.editor_canvas.get_active_block_id,
            parent=self.splitter,
        )
        self.ai_panel.open_ai_settings_requested.connect(lambda: self._on_open_settings("ai"))
        self.ai_panel.close_requested.connect(self._on_close_ai_panel)
        self.ai_panel.insert_text_requested.connect(self._on_ai_insert_text)
        self.ai_panel.convert_script_requested.connect(self._on_ai_convert_to_script)
        self.ai_panel.hot_reload_toggled.connect(self._on_hot_reload_toggled)

        self.splitter.addWidget(self.sidebar)
        self.splitter.addWidget(self.editor_canvas)
        self.splitter.addWidget(self.ai_panel)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 0)
        self.splitter.splitterMoved.connect(self._on_splitter_moved)

        root.addWidget(self.splitter, 1)

        self.status_bar_frame = QFrame(self._root_frame)
        self.status_bar_frame.setObjectName("StatusBar")
        sb_layout = QHBoxLayout(self.status_bar_frame)
        sb_layout.setContentsMargins(14, 3, 14, 3)
        sb_layout.setSpacing(10)
        self.status_stats_label = QLabel(self.status_bar_frame)
        self.status_stats_label.setObjectName("StatusStatsLabel")
        self.status_hint_label = QLabel(self.status_bar_frame)
        self.status_hint_label.setObjectName("StatusHintLabel")

        self._status_divider = QFrame(self.status_bar_frame)
        self._status_divider.setObjectName("TopBarDivider")
        self._status_divider.setFixedWidth(1)
        self._status_divider.setFixedHeight(13)

        self.scale_slider = QSlider(Qt.Orientation.Horizontal, self.status_bar_frame)
        self.scale_slider.setObjectName("ScaleSlider")
        self.scale_slider.setRange(int(round(MIN_UI_SCALE * 100)), int(round(MAX_UI_SCALE * 100)))
        self.scale_slider.setSingleStep(5)
        self.scale_slider.setPageStep(10)
        self.scale_slider.setFixedWidth(104)
        self.scale_slider.setValue(int(round(theme_manager.scale * 100)))
        self.scale_slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.scale_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scale_slider.valueChanged.connect(self._on_status_scale_slider_changed)

        self.scale_value_btn = QPushButton(
            f"{int(round(theme_manager.scale * 100))}%", self.status_bar_frame
        )
        self.scale_value_btn.setObjectName("ScaleValueBtn")
        self.scale_value_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.scale_value_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scale_value_btn.clicked.connect(lambda: theme_manager.set_scale(1.0))

        sb_layout.addWidget(self.status_stats_label)
        sb_layout.addStretch(1)
        sb_layout.addWidget(self.status_hint_label)
        sb_layout.addWidget(self._status_divider)
        sb_layout.addWidget(self.scale_slider)
        sb_layout.addWidget(self.scale_value_btn)
        root.addWidget(self.status_bar_frame)

        self.setCentralWidget(self._root_frame)

    def _setup_shortcuts(self) -> None:
        self._save_shortcut = QShortcut(QKeySequence.StandardKey.Save, self)
        self._save_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._save_shortcut.activated.connect(self.flush_save)

        self._undo_shortcut = QShortcut(QKeySequence("Ctrl+Z"), self)
        self._undo_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._undo_shortcut.activated.connect(self.perform_undo)

        self._redo_shortcut_y = QShortcut(QKeySequence("Ctrl+Y"), self)
        self._redo_shortcut_y.setContext(Qt.ShortcutContext.WindowShortcut)
        self._redo_shortcut_y.activated.connect(self.perform_redo)

        self._redo_shortcut_z = QShortcut(QKeySequence("Ctrl+Shift+Z"), self)
        self._redo_shortcut_z.setContext(Qt.ShortcutContext.WindowShortcut)
        self._redo_shortcut_z.activated.connect(self.perform_redo)

        self._zoom_in_eq = QShortcut(QKeySequence("Ctrl+="), self)
        self._zoom_in_eq.setContext(Qt.ShortcutContext.WindowShortcut)
        self._zoom_in_eq.activated.connect(lambda: self._step_ui_scale(0.05))

        self._zoom_in_plus = QShortcut(QKeySequence("Ctrl++"), self)
        self._zoom_in_plus.setContext(Qt.ShortcutContext.WindowShortcut)
        self._zoom_in_plus.activated.connect(lambda: self._step_ui_scale(0.05))

        self._zoom_out = QShortcut(QKeySequence("Ctrl+-"), self)
        self._zoom_out.setContext(Qt.ShortcutContext.WindowShortcut)
        self._zoom_out.activated.connect(lambda: self._step_ui_scale(-0.05))

        self._zoom_reset = QShortcut(QKeySequence("Ctrl+0"), self)
        self._zoom_reset.setContext(Qt.ShortcutContext.WindowShortcut)
        self._zoom_reset.activated.connect(lambda: theme_manager.set_scale(1.0))

        self._ai_toggle_shortcut = QShortcut(QKeySequence("Ctrl+Shift+A"), self)
        self._ai_toggle_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._ai_toggle_shortcut.activated.connect(self._on_toggle_ai_panel)

        self._find_shortcut = QShortcut(QKeySequence("Ctrl+F"), self)
        self._find_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._find_shortcut.activated.connect(
            lambda: self.editor_canvas.open_find_bar(with_replace=False)
        )

        self._replace_shortcut = QShortcut(QKeySequence("Ctrl+H"), self)
        self._replace_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._replace_shortcut.activated.connect(
            lambda: self.editor_canvas.open_find_bar(with_replace=True)
        )

        self._duplicate_block_shortcut = QShortcut(QKeySequence("Ctrl+D"), self)
        self._duplicate_block_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._duplicate_block_shortcut.activated.connect(self._on_shortcut_duplicate_block)

        self._move_block_up_shortcut = QShortcut(QKeySequence("Alt+Up"), self)
        self._move_block_up_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._move_block_up_shortcut.activated.connect(lambda: self._on_shortcut_move_block(-1))

        self._move_block_down_shortcut = QShortcut(QKeySequence("Alt+Down"), self)
        self._move_block_down_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._move_block_down_shortcut.activated.connect(lambda: self._on_shortcut_move_block(1))

        self._paste_asset_shortcut = QShortcut(QKeySequence("Ctrl+Shift+V"), self)
        self._paste_asset_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._paste_asset_shortcut.activated.connect(self.sidebar.paste_from_clipboard)

        self._open_projects_shortcut = QShortcut(QKeySequence("Ctrl+O"), self)
        self._open_projects_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._open_projects_shortcut.activated.connect(self._on_open_project_manager)

    def _is_focus_in_non_editor_input(self) -> bool:
        fw = QApplication.focusWidget()
        if fw is None:
            return False
        if self.sidebar.isAncestorOf(fw):
            return True
        if hasattr(self, "ai_panel") and self.ai_panel.isAncestorOf(fw):
            return True
        if hasattr(self.editor_canvas, "_find_bar") and self.editor_canvas._find_bar.isAncestorOf(fw):
            return True
        return False

    def _on_shortcut_duplicate_block(self) -> None:
        if self._is_focus_in_non_editor_input():
            return
        self.editor_canvas.duplicate_block()

    def _on_shortcut_move_block(self, delta: int) -> None:
        if self._is_focus_in_non_editor_input():
            return
        self.editor_canvas.move_active_block(delta)

    def show_status_notice(self, message: str, duration_ms: int = 2600) -> None:
        msg = (message or "").strip()
        if not msg:
            return
        self._active_status_notice = msg
        self.status_hint_label.setText(msg)
        self.status_hint_label.setVisible(True)
        self._status_notice_timer.start(max(800, int(duration_ms)))

    def _clear_status_notice(self) -> None:
        self._active_status_notice = ""
        self.status_hint_label.setText(tr("stats.shortcuts_hint"))
        self.status_hint_label.setToolTip(tr("stats.shortcuts_tooltip"))
        s = theme_manager.scaled
        self.status_hint_label.setVisible(self.width() >= s(1060, 880))

    def _toggle_maximize_restore(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _sync_maximized_state(self) -> None:
        is_max = self.isMaximized()
        self.top_bar.set_maximized(is_max)
        val = "true" if is_max else "false"
        if self._root_frame.property("maximized") != val:
            self._root_frame.setProperty("maximized", val)
            self._root_frame.style().unpolish(self._root_frame)
            self._root_frame.style().polish(self._root_frame)

    def showEvent(self, event: QShowEvent) -> None:  # type: ignore[override]
        super().showEvent(event)
        if (
            IS_WINDOWS
            and not self._win_style_applied
            and os.environ.get("QT_QPA_PLATFORM") != "offscreen"
        ):
            self._win_style_applied = enable_win_frameless(self)
        self._apply_locked_splitter_sizes()
        self._sync_maximized_state()

    def _on_backdrop_clicked(self) -> None:
        if self._comp_desk is not None and self._comp_desk.isVisible():
            self._comp_desk.raise_()
            self._comp_desk.activateWindow()
        else:
            self.set_backdrop_blur(False)

    def set_backdrop_blur(self, active: bool) -> None:
        if not hasattr(self, "_backdrop_overlay"):
            return
        self._backdrop_overlay.sync_geometry()
        self._backdrop_overlay.set_active(active)

    def changeEvent(self, event: QEvent) -> None:  # type: ignore[override]
        if event.type() == QEvent.Type.WindowStateChange:
            self._sync_maximized_state()
        super().changeEvent(event)

    def _is_caption_point(self, phys_x: int, phys_y: int) -> bool:
        win_local = physical_to_widget_local(self, phys_x, phys_y)
        top_local = self.top_bar.mapFrom(self, win_local)
        return self.top_bar.is_draggable_at(top_local)

    def nativeEvent(self, eventType, message):  # type: ignore[override]
        if IS_WINDOWS and self._win_style_applied:
            handled, result = handle_win_native_event(
                self, eventType, message, self._is_caption_point
            )
            if handled:
                return (True, result)
        return super().nativeEvent(eventType, message)

    # ---- Global Undo/Redo with 800ms typing coalescing ----

    def _current_history_entry(self) -> HistoryEntry:
        block_id, field_name, cursor_pos = self.editor_canvas.get_active_focus_state()
        return HistoryEntry(
            project_snapshot=self.project.clone(),
            active_block_id=block_id,
            field_name=field_name,
            cursor_pos=cursor_pos,
        )

    def _reset_history_baseline(self) -> None:
        self._typing_timer.stop()
        self._typing_active_key = None
        self.history.clear()
        self._committed_entry = self._current_history_entry()

    def _commit_pending_typing(self) -> None:
        self._typing_timer.stop()
        if self._typing_active_key is None:
            return
        self._typing_active_key = None
        self.history.push(self._committed_entry)
        self._committed_entry = self._current_history_entry()

    def _on_typing_activity(self, block_id: str, field_name: str) -> None:
        key = (block_id, field_name)
        if self._typing_active_key is not None and self._typing_active_key != key:
            self._commit_pending_typing()
        if self._typing_active_key is None:
            self._typing_active_key = key
        self._typing_timer.start()

    def _record_structural_before(self) -> None:
        self._commit_pending_typing()
        self.history.push(self._current_history_entry())

    def _sync_committed_after_structural(self) -> None:
        self._committed_entry = self._current_history_entry()

    def perform_undo(self) -> bool:
        self._commit_pending_typing()
        if not self.history.can_undo:
            return False
        current = self._current_history_entry()
        target = self.history.undo(current)
        if target is None:
            return False
        self._apply_history_entry(target)
        return True

    def perform_redo(self) -> bool:
        self._commit_pending_typing()
        if not self.history.can_redo:
            return False
        current = self._current_history_entry()
        target = self.history.redo(current)
        if target is None:
            return False
        self._apply_history_entry(target)
        return True

    def _apply_history_entry(self, entry: HistoryEntry) -> None:
        self.project = entry.project_snapshot.clone()
        if (
            self._focused_char_id
            and self.project.get_character(self._focused_char_id) is None
        ):
            self._focused_char_id = None
            self.editor_canvas.set_focused_character(None)

        clear_avatar_cache()
        clear_pill_cache()
        clear_composition_thumb_cache()
        self.sidebar.set_characters(
            self.project.characters,
            self._focused_char_id,
            categories=self.project.all_asset_categories(),
        )
        self.editor_canvas.load_project(self.project)
        self._committed_entry = entry.clone()
        self._typing_active_key = None

        if entry.active_block_id:
            QTimer.singleShot(
                0,
                lambda bid=entry.active_block_id, fn=entry.field_name, cp=entry.cursor_pos: (
                    self.editor_canvas.restore_focus_state(bid, fn, cp)
                ),
            )
        self.mark_dirty()

    # ---- Window geometry & responsiveness ----

    def _restore_window_geometry(self) -> None:
        primary = QGuiApplication.primaryScreen()
        avail = primary.availableGeometry() if primary else QRect(0, 0, 1440, 900)

        default_w = int(min(1280, avail.width() * 0.85, max(760, avail.width() * 0.72)))
        default_h = int(min(840, avail.height() * 0.85, max(540, avail.height() * 0.80)))

        w = self.cfg.window_width or default_w
        h = self.cfg.window_height or default_h
        w = max(self.minimumWidth(), min(w, avail.width()))
        h = max(self.minimumHeight(), min(h, avail.height()))

        if self.cfg.window_x is not None and self.cfg.window_y is not None:
            rect = QRect(self.cfg.window_x, self.cfg.window_y, w, h)
            visible_on_any = any(
                screen.availableGeometry().intersects(rect)
                for screen in QGuiApplication.screens()
            )
            if visible_on_any:
                self.setGeometry(rect)
            else:
                self._center_on_rect(avail, w, h)
        else:
            self._center_on_rect(avail, w, h)

        sizes = self.cfg.splitter_sizes
        self._user_sidebar_width = max(210, min(340, int(sizes[0])))
        self._user_ai_panel_width = max(280, int(self.cfg.ai_panel_width))

        if self.cfg.sidebar_collapsed:
            self.sidebar.setVisible(False)
            self.top_bar.set_sidebar_checked(False)

        self.ai_panel.setVisible(bool(self.cfg.ai_panel_open))
        self.top_bar.set_ai_panel_checked(bool(self.cfg.ai_panel_open))
        self._apply_locked_splitter_sizes()

        if self.cfg.window_maximized:
            self.showMaximized()

        self._apply_responsive_layout()

    def _center_on_rect(self, avail: QRect, w: int, h: int) -> None:
        x = avail.x() + max(0, (avail.width() - w) // 2)
        y = avail.y() + max(0, (avail.height() - h) // 2)
        self.setGeometry(x, y, w, h)

    def _on_splitter_moved(self, _pos: int, _idx: int) -> None:
        if self._applying_splitter_lock:
            return
        cur = self.splitter.sizes()
        if self.sidebar.isVisible() and len(cur) >= 1 and cur[0] >= 180:
            self._user_sidebar_width = int(cur[0])
            self.cfg.splitter_sizes = [self._user_sidebar_width, max(320, cur[1])]
        if self.ai_panel.isVisible() and len(cur) >= 3 and cur[2] >= 280:
            self._user_ai_panel_width = int(cur[2])
            self.cfg.ai_panel_width = self._user_ai_panel_width
        self._splitter_save_timer.start()
        self.editor_canvas.schedule_reflow()

    def _apply_locked_splitter_sizes(self) -> None:
        if self._applying_splitter_lock:
            return
        total_w = max(self.splitter.width(), self.width())
        if total_w <= 0:
            return
        self._applying_splitter_lock = True
        try:
            sidebar_shown = not self.sidebar.isHidden()
            ai_shown = not self.ai_panel.isHidden()
            left_w = self._user_sidebar_width if sidebar_shown else 0
            if ai_shown:
                # Lock AI panel to user's chosen width; center canvas absorbs window resize
                max_ai = max(280, total_w - left_w - 320)
                ai_w = max(280, min(self._user_ai_panel_width, max_ai))
                mid_w = max(320, total_w - left_w - ai_w)
                self.splitter.setSizes([left_w, mid_w, ai_w])
            else:
                mid_w = max(320, total_w - left_w)
                self.splitter.setSizes([left_w, mid_w, 0])
        finally:
            self._applying_splitter_lock = False

    def _persist_window_geometry(self) -> None:
        self.cfg.window_maximized = self.isMaximized()
        if not self.isMaximized():
            geo = self.geometry()
            self.cfg.window_x = geo.x()
            self.cfg.window_y = geo.y()
            self.cfg.window_width = geo.width()
            self.cfg.window_height = geo.height()
        cur_sizes = self.splitter.sizes()
        if self.sidebar.isVisible() and len(cur_sizes) >= 2:
            self.cfg.splitter_sizes = [cur_sizes[0], cur_sizes[1]]
        if self.ai_panel.isVisible() and len(cur_sizes) >= 3 and cur_sizes[2] >= 280:
            self.cfg.ai_panel_width = int(cur_sizes[2])
        self.cfg.ai_panel_open = bool(self.ai_panel.isVisible())
        self.cfg.sidebar_collapsed = self._user_collapsed_sidebar
        self.config_manager.save()

    def _apply_responsive_layout(self) -> None:
        width = self.width()
        s = theme_manager.scaled
        self.top_bar.set_compact_mode(
            compact=(width < s(self.COMPACT_TOPBAR_WIDTH, 820)),
            ultra_compact=(width < s(self.ULTRA_COMPACT_TOPBAR_WIDTH, 620)),
        )
        self.status_hint_label.setVisible(bool(self._active_status_notice) or width >= s(1060, 880))
        sidebar_changed = False

        if width < self.AUTO_COLLAPSE_WIDTH:
            if self.sidebar.isVisible():
                self.sidebar.setVisible(False)
                self._auto_collapsed_by_width = True
                self.top_bar.set_sidebar_checked(False)
                sidebar_changed = True
        else:
            if self._auto_collapsed_by_width and not self._user_collapsed_sidebar:
                self.sidebar.setVisible(True)
                self._auto_collapsed_by_width = False
                self.top_bar.set_sidebar_checked(True)
                sidebar_changed = True

        if sidebar_changed:
            self._apply_locked_splitter_sizes()
            self.editor_canvas.schedule_reflow()

    def resizeEvent(self, event: QResizeEvent) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._apply_locked_splitter_sizes()
        self._resize_timer.start()
        if hasattr(self, "_backdrop_overlay"):
            self._backdrop_overlay.sync_geometry()
            if self._backdrop_overlay.is_active():
                self._backdrop_refresh_timer.start()

    def _resolve_character_image(self, char: CharacterAsset) -> Optional[Path]:
        if not char.image_rel_path:
            return None
        return self.storage.resolve_asset_path(self.project.id, char.image_rel_path)

    def _resolve_character_source_image(self, char: CharacterAsset) -> Optional[Path]:
        rel = char.source_image_rel_path or char.image_rel_path
        if not rel:
            return None
        resolved = self.storage.resolve_asset_path(self.project.id, rel)
        if resolved is not None and resolved.is_file():
            return resolved
        return self._resolve_character_image(char)

    def _count_dialogue_refs(self, char_id: str) -> int:
        return sum(
            1 for b in self.project.blocks if b.type == "dialogue" and b.character_id == char_id
        )

    def _refresh_window_title(self) -> None:
        self.setWindowTitle(tr("app.window_title", title=self.project.title))

    def _refresh_project_list(self) -> None:
        self.top_bar.set_projects(self.storage.list_projects(), self.project.id)
        self._project_list_dirty = False

    def _ensure_project_list_fresh(self) -> None:
        if self._project_list_dirty:
            self._refresh_project_list()

    def _schedule_ai_context_refresh(self) -> None:
        if hasattr(self, "ai_panel") and self.ai_panel.isVisible():
            self._ai_ctx_timer.start()

    def _refresh_ai_context_if_visible(self) -> None:
        if hasattr(self, "ai_panel") and self.ai_panel.isVisible():
            self.ai_panel.refresh_context_preview()

    def _update_status_bar(self) -> None:
        stats = compute_script_stats(self.project, self._focused_char_id)
        focus_char = (
            self.project.get_character(self._focused_char_id)
            if self._focused_char_id
            else None
        )
        summary = tr(
            "stats.summary",
            lines=stats.dialogue_blocks,
            scenes=stats.scene_blocks,
            chars=stats.total_chars,
        )
        total_dur = sum(
            float(b.duration_sec or 0.0)
            for b in self.project.blocks
            if b.type in ("camera", "composition")
        )
        if total_dur > 0.0:
            dur_txt = (
                f"{int(round(total_dur))}s"
                if abs(total_dur - round(total_dur)) < 1e-4
                else f"{total_dur:.1f}s"
            )
            summary += tr("stats.duration_suffix", dur=dur_txt)
        if focus_char is not None:
            focus_part = tr(
                "stats.focus_summary",
                name=focus_char.name,
                lines=stats.focused_lines,
                chars=stats.focused_chars,
            )
            self.status_stats_label.setText(f"{summary}  |  {focus_part}")
        else:
            self.status_stats_label.setText(summary)
        if self._active_status_notice:
            self.status_hint_label.setText(self._active_status_notice)
        else:
            self.status_hint_label.setText(tr("stats.shortcuts_hint"))
        self.status_hint_label.setToolTip(tr("stats.shortcuts_tooltip"))
        self.scale_slider.setToolTip(tr("scale.tooltip"))
        self.scale_value_btn.setToolTip(tr("scale.reset_tip"))
        self.scale_value_btn.setText(f"{int(round(theme_manager.scale * 100))}%")

    def _on_active_block_changed(self, block_id: object) -> None:
        self._schedule_ai_context_refresh()
        bid = str(block_id) if block_id else None
        self._sync_comp_desk_btn(bid)
        if self._comp_desk is not None and self._comp_desk.isVisible() and bid:
            for idx, blk in enumerate(self.project.blocks):
                if blk.id == bid and blk.type in ("camera", "composition"):
                    if self._comp_desk.current_block_id() != bid:
                        self._comp_desk.open_for_block(self.project, blk, idx + 1)
                    break

    def _sync_comp_desk_btn(self, active_bid: Optional[str] = None) -> None:
        if not hasattr(self, "top_bar"):
            return
        if hasattr(self, "_comp_desk") and self._comp_desk is not None and self._comp_desk.isVisible():
            desk_bid = self._comp_desk.current_block_id()
            if desk_bid and not any(b.id == desk_bid for b in self.project.blocks):
                self._comp_desk.close()
        bid = active_bid if active_bid is not None else self.editor_canvas.get_active_block_id()
        blk = next((b for b in self.project.blocks if b.id == bid), None) if bid else None
        enabled = blk is not None and blk.type in ("camera", "composition")
        self.top_bar.set_composition_desk_enabled(
            enabled,
            has_spec=bool(enabled and blk is not None and blk.composition_spec is not None),
        )

    def _on_open_composition_desk(self, block_id: str = "") -> None:
        bid = block_id or self.editor_canvas.get_active_block_id()
        if not bid:
            return
        match = next(
            ((idx, blk) for idx, blk in enumerate(self.project.blocks) if blk.id == bid),
            None,
        )
        if match is None:
            return
        idx, blk = match
        if blk.type not in ("camera", "composition"):
            return
        self.editor_canvas.set_active_block(bid)
        if self._comp_desk is None:
            self._comp_desk = CompositionDeskWindow(
                self._resolve_character_image,
                parent=self,
                presets_path_provider=lambda: self.storage.storage_root / "comp_presets.json",
                resolve_source_image_path=self._resolve_character_source_image,
            )
            self._comp_desk.before_first_edit_for_block.connect(
                lambda _b: self._record_structural_before()
            )
            self._comp_desk.spec_updated.connect(self._on_comp_spec_updated)
            self._comp_desk.spec_cleared.connect(self._on_comp_spec_cleared)
            self._comp_desk.backdrop_focus_changed.connect(self.set_backdrop_blur)
            self._comp_desk.expanded_changed.connect(self._on_comp_desk_expanded_changed)
            self._comp_desk.sections_state_changed.connect(self._on_comp_desk_sections_changed)
            self._comp_desk.blocking_zoom_changed.connect(self._on_comp_desk_blocking_zoom_changed)
            self._comp_desk.shot_navigated.connect(self._on_comp_desk_shot_navigated)
            self._comp_desk.duration_updated.connect(self._on_comp_spec_updated)
            self._comp_desk.set_expanded(self.cfg.comp_desk_expanded, emit_signal=False)
            self._comp_desk.apply_sections_state(self.cfg.comp_desk_sections)
            self._comp_desk.set_blocking_zoom(self.cfg.comp_desk_blocking_zoom, emit_signal=False)
        self._comp_desk.open_for_block(self.project, blk, idx + 1)
        self._sync_comp_desk_btn(bid)

    def _on_comp_desk_shot_navigated(self, block_id: str) -> None:
        self.editor_canvas.set_active_block(block_id)
        if hasattr(self.editor_canvas, "scroll_to_block"):
            self.editor_canvas.scroll_to_block(block_id)
        self._sync_comp_desk_btn(block_id)

    def _on_comp_desk_expanded_changed(self, expanded: bool) -> None:
        self.cfg.comp_desk_expanded = bool(expanded)
        self.config_manager.save()

    def _on_comp_desk_sections_changed(self, state: Dict[str, bool]) -> None:
        self.cfg.comp_desk_sections = {str(k): bool(v) for k, v in state.items()}
        self.config_manager.save()

    def _on_comp_desk_blocking_zoom_changed(self, zoom: float) -> None:
        self.cfg.comp_desk_blocking_zoom = round(max(0.50, min(4.00, float(zoom))), 2)
        self.config_manager.save()

    def _on_comp_spec_updated(self, block_id: str) -> None:
        self.editor_canvas.refresh_block_composition(block_id)
        self._sync_comp_desk_btn()
        self.mark_dirty()
        self._schedule_ai_context_refresh()

    def _on_comp_spec_cleared(self, block_id: str) -> None:
        self.editor_canvas.refresh_block_composition(block_id)
        self._sync_comp_desk_btn()
        self.mark_dirty()
        self._schedule_ai_context_refresh()
        self._sync_committed_after_structural()

    def _reload_project_ui(self, reset_history: bool = False) -> None:
        if hasattr(self, "_comp_desk") and self._comp_desk is not None and self._comp_desk.isVisible():
            self._comp_desk.close()
        self._refresh_window_title()
        self._refresh_project_list()
        self.sidebar.set_characters(
            self.project.characters,
            self._focused_char_id,
            categories=self.project.all_asset_categories(),
        )
        self.editor_canvas.set_focused_character(self._focused_char_id)
        self.editor_canvas.set_dialogue_only(self._dialogue_only)
        self.editor_canvas.load_project(self.project)
        self._sync_comp_desk_btn()
        self._update_status_bar()
        if hasattr(self, "ai_panel"):
            self.ai_panel.load_project_sessions()
            if self.ai_panel.isVisible():
                self.ai_panel.refresh_context_preview()
        if reset_history:
            self._reset_history_baseline()
        self._ensure_and_watch_project_mirror()

    def _restore_saved_status_after_sync(self) -> None:
        if not self._dirty:
            self.top_bar.set_save_status("topbar.saved")

    def _ensure_and_watch_project_mirror(self) -> None:
        mirror_path = self.storage.mirror_script_path(self.project.id)
        if not mirror_path.is_file():
            try:
                self.storage.sync_project_mirror(self.project)
            except OSError:
                pass
        self._update_mirror_watcher()

    def _update_mirror_watcher(self) -> None:
        if not hasattr(self, "_mirror_watcher"):
            return
        self._mirror_reload_timer.stop()
        old_files = self._mirror_watcher.files()
        if old_files:
            self._mirror_watcher.removePaths(old_files)
        old_dirs = self._mirror_watcher.directories()
        if old_dirs:
            self._mirror_watcher.removePaths(old_dirs)
        if not self.cfg.agent_mirror_hot_reload:
            return
        proj_dir = self.storage.project_dir(self.project.id)
        mirror_path = self.storage.mirror_script_path(self.project.id)
        if proj_dir.is_dir():
            self._mirror_watcher.addPath(str(proj_dir))
        if mirror_path.is_file():
            self._mirror_watcher.addPath(str(mirror_path))
            if self.storage.last_mirror_hash(self.project.id) is None:
                digest = compute_file_sha256(mirror_path)
                if digest is not None:
                    self.storage.set_last_mirror_hash(self.project.id, digest)

    def _on_hot_reload_toggled(self, enabled: bool) -> None:
        self.cfg.agent_mirror_hot_reload = bool(enabled)
        self.config_manager.save()
        if enabled:
            self._ensure_and_watch_project_mirror()
        else:
            self._update_mirror_watcher()

    def _schedule_mirror_reload_check(self, _path: str = "") -> None:
        if not self.cfg.agent_mirror_hot_reload:
            return
        self._mirror_reload_timer.start()

    def _check_external_mirror_change(self) -> bool:
        if not self.cfg.agent_mirror_hot_reload:
            return False
        mirror_path = self.storage.mirror_script_path(self.project.id)
        if mirror_path.is_file():
            m_str = str(mirror_path)
            if m_str not in self._mirror_watcher.files():
                self._mirror_watcher.addPath(m_str)
        else:
            return False

        try:
            raw_bytes = mirror_path.read_bytes()
        except OSError:
            # File briefly locked by an external Agent; retry once
            QTimer.singleShot(250, self._check_external_mirror_change)
            return False

        digest = hashlib.sha256(raw_bytes).hexdigest()
        if digest == self.storage.last_mirror_hash(self.project.id):
            return False

        text = raw_bytes.decode("utf-8", errors="replace")
        if not text.strip():
            # Guard against empty file mid-write
            return False

        new_blocks = parse_mirror_md_to_blocks(text, self.project)
        if not new_blocks:
            return False

        if blocks_semantically_equal(self.project.blocks, new_blocks):
            self.storage.set_last_mirror_hash(self.project.id, digest)
            return False

        self._save_timer.stop()
        try:
            self.storage.create_project_backup(
                self.project.id, reason="before_sync", force=True
            )
        except OSError:
            pass
        self._record_structural_before()
        align_block_ids(self.project.blocks, new_blocks)
        prev_active_id = self.editor_canvas.get_active_block_id()
        prev_scroll = self.editor_canvas.verticalScrollBar().value()

        self.project.blocks = new_blocks
        try:
            self.storage.save_project(self.project, sync_mirror=False, create_backup=False)
            self.storage.set_last_mirror_hash(self.project.id, digest)
            self._dirty = False
        except OSError:
            self.top_bar.set_save_status("topbar.save_failed")
            return False

        self.editor_canvas.load_project(self.project)
        if prev_active_id and any(b.id == prev_active_id for b in self.project.blocks):
            self.editor_canvas.set_active_block(prev_active_id)
        QTimer.singleShot(
            0,
            lambda v=prev_scroll: self.editor_canvas.verticalScrollBar().setValue(
                min(v, self.editor_canvas.verticalScrollBar().maximum())
            ),
        )

        if self._comp_desk is not None and self._comp_desk.isVisible():
            cur_bid = self._comp_desk.current_block_id()
            matched = next(
                ((idx, blk) for idx, blk in enumerate(self.project.blocks) if blk.id == cur_bid),
                None,
            )
            if matched is not None and matched[1].type in ("camera", "composition"):
                self._comp_desk.open_for_block(self.project, matched[1], matched[0] + 1)
            else:
                self._comp_desk.close()

        self._sync_comp_desk_btn()
        self._update_status_bar()
        self._sync_committed_after_structural()
        self.top_bar.update_active_project_summary(
            self.storage.build_project_summary(self.project)
        )
        self._project_list_dirty = True
        self._refresh_ai_context_if_visible()

        self.top_bar.set_save_status("topbar.synced_external")
        self._external_status_timer.start()
        if hasattr(self, "ai_panel") and self.ai_panel.isVisible():
            self.ai_panel.show_feedback_banner(
                tr("bridge.hot_reloaded_toast", count=len(new_blocks))
            )
        return True

    def _refresh_sidebar_and_bindings(self) -> None:
        self.sidebar.set_characters(
            self.project.characters,
            self._focused_char_id,
            categories=self.project.all_asset_categories(),
        )
        self.editor_canvas.refresh_character_bindings()
        if hasattr(self, "_comp_desk") and self._comp_desk is not None and self._comp_desk.isVisible():
            self._comp_desk.refresh_characters(self.project)
        self._update_status_bar()
        self._sync_committed_after_structural()

    def mark_dirty(self) -> None:
        self._dirty = True
        self._external_status_timer.stop()
        self.top_bar.set_save_status("topbar.saving")
        if hasattr(self, "_comp_desk") and self._comp_desk is not None and self._comp_desk.isVisible():
            desk_bid = self._comp_desk.current_block_id()
            if desk_bid and not any(b.id == desk_bid for b in self.project.blocks):
                self._comp_desk.close()
        self._stats_timer.start()
        self._save_timer.start()

    def flush_save(self) -> None:
        self._save_timer.stop()
        try:
            self.storage.save_project(self.project)
            self._dirty = False
            self.top_bar.set_save_status("topbar.saved")
            self.top_bar.update_active_project_summary(
                self.storage.build_project_summary(self.project)
            )
            self._project_list_dirty = True
        except OSError:
            self.top_bar.set_save_status("topbar.save_failed")

    def _setup_system_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        icon_ico = get_resource_path("assets/app_icon.ico")
        icon_png = get_resource_path("assets/app_icon.png")
        if icon_ico.is_file():
            tray_img = QIcon(str(icon_ico))
        elif icon_png.is_file():
            tray_img = QIcon(str(icon_png))
        else:
            tray_img = self.windowIcon()

        tray = QSystemTrayIcon(tray_img, self)
        menu = QMenu(self)
        show_act = QAction(menu)
        show_act.triggered.connect(self.restore_from_tray)
        quit_act = QAction(menu)
        quit_act.triggered.connect(self.quit_application)
        menu.addAction(show_act)
        menu.addSeparator()
        menu.addAction(quit_act)

        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)

        self._tray_icon = tray
        self._tray_menu = menu
        self._tray_show_action = show_act
        self._tray_quit_action = quit_act
        self._retranslate_tray()
        tray.show()

    def _retranslate_tray(self) -> None:
        if self._tray_icon is not None:
            self._tray_icon.setToolTip(tr("app.brand"))
        if self._tray_show_action is not None:
            self._tray_show_action.setText(tr("tray.show_window"))
        if self._tray_quit_action is not None:
            self._tray_quit_action.setText(tr("tray.quit"))

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.restore_from_tray()

    def bring_to_front(self) -> None:
        """Restore window from tray/minimized state and reliably bring it to foreground."""
        if not self.isVisible():
            if self._was_maximized_before_tray:
                self.showMaximized()
            else:
                self.showNormal()
        elif self.isMinimized():
            was_max = bool(self.windowState() & Qt.WindowState.WindowMaximized)
            self.setWindowState(
                (self.windowState() & ~Qt.WindowState.WindowMinimized)
                | Qt.WindowState.WindowActive
            )
            if was_max:
                self.showMaximized()
            else:
                self.showNormal()
        else:
            self.show()

        self.raise_()
        self.activateWindow()

        if sys.platform == "win32":
            try:
                import ctypes
                from ctypes import wintypes

                hwnd = int(self.winId())
                user32 = ctypes.WinDLL("user32", use_last_error=True)
                user32.IsIconic.argtypes = [wintypes.HWND]
                user32.IsIconic.restype = wintypes.BOOL
                user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
                user32.ShowWindow.restype = wintypes.BOOL
                user32.SetForegroundWindow.argtypes = [wintypes.HWND]
                user32.SetForegroundWindow.restype = wintypes.BOOL
                user32.GetForegroundWindow.argtypes = []
                user32.GetForegroundWindow.restype = wintypes.HWND
                user32.SetWindowPos.argtypes = [
                    wintypes.HWND,
                    wintypes.HWND,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_int,
                    wintypes.UINT,
                ]
                user32.SetWindowPos.restype = wintypes.BOOL

                if user32.IsIconic(hwnd):
                    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                user32.SetForegroundWindow(hwnd)
                if user32.GetForegroundWindow() != hwnd:
                    flags = 0x0001 | 0x0002 | 0x0040  # SWP_NOSIZE | SWP_NOMOVE | SWP_SHOWWINDOW
                    user32.SetWindowPos(hwnd, wintypes.HWND(-1), 0, 0, 0, 0, flags)
                    user32.SetWindowPos(hwnd, wintypes.HWND(-2), 0, 0, 0, 0, flags)
                    user32.SetForegroundWindow(hwnd)
            except Exception:
                pass

        if self._comp_desk is not None and self._comp_desk.isVisible():
            self._comp_desk.raise_()
            self._comp_desk.activateWindow()

    def restore_from_tray(self) -> None:
        self.bring_to_front()

    def quit_application(self) -> None:
        self._force_quit = True
        self.close()

    def _on_language_changed(self, _lang: str) -> None:
        self.cfg.language = i18n.mode
        self.config_manager.save()
        self._refresh_window_title()
        self._update_status_bar()
        self._retranslate_tray()

    def _on_theme_changed(self, _theme_name: str) -> None:
        self.cfg.theme = theme_manager.mode
        self.config_manager.save()
        if hasattr(self, "_backdrop_overlay") and self._backdrop_overlay.is_active():
            QTimer.singleShot(25, self._backdrop_overlay.refresh_snapshot)

    def _step_ui_scale(self, delta: float) -> None:
        theme_manager.set_scale(theme_manager.scale + delta)

    def _on_status_scale_slider_changed(self, value: int) -> None:
        self.scale_value_btn.setText(f"{value}%")
        if self._syncing_scale:
            return
        self._pending_scale = value / 100.0
        self._scale_timer.start()

    def _on_scale_changed(self, scale: float) -> None:
        self.cfg.ui_scale = round(scale, 2)
        self.config_manager.save()
        pct = int(round(scale * 100))
        self.scale_value_btn.setText(f"{pct}%")
        self._syncing_scale = True
        try:
            self.scale_slider.setValue(pct)
        finally:
            self._syncing_scale = False
        self._apply_responsive_layout()
        self.editor_canvas.schedule_reflow()

    def _on_toggle_sidebar_clicked(self) -> None:
        new_visible = not self.sidebar.isVisible()
        self.sidebar.setVisible(new_visible)
        self.top_bar.set_sidebar_checked(new_visible)
        self._user_collapsed_sidebar = not new_visible
        self._auto_collapsed_by_width = False
        self.editor_canvas.schedule_reflow()

    def _on_open_project_manager(self) -> None:
        PersistentOverlay.close_all()
        self._commit_pending_typing()
        if self._dirty:
            self.flush_save()
        dlg = ProjectManagerDialog(
            storage=self.storage,
            active_project_id=self.project.id,
            active_project=self.project,
            active_project_provider=lambda: self.project,
            on_open_project=self._on_project_selected,
            on_new_project=self._on_new_project,
            on_import_project=self._on_import_project,
            on_backups_project=self._on_open_project_backups,
            on_duplicate_project=self._on_duplicate_project,
            on_rename_project=self._on_rename_project,
            on_delete_project=self._on_delete_project,
            on_update_project_meta=self._on_update_project_meta,
            parent=self,
        )
        self.set_backdrop_blur(True)
        try:
            dlg.exec()
        finally:
            desk_vis = self._comp_desk is not None and self._comp_desk.isVisible()
            if not desk_vis:
                self.set_backdrop_blur(False)

    def _on_update_project_meta(
        self,
        project_id: str,
        description: Optional[str] = None,
        pinned: Optional[bool] = None,
    ) -> bool:
        if project_id == self.project.id:
            if description is not None:
                self.project.description = " ".join(str(description).split()).strip()[:160]
            if pinned is not None:
                self.project.pinned = bool(pinned)
            self.top_bar.update_active_project_summary(
                self.storage.build_project_summary(self.project)
            )
        return self.storage.update_project_metadata(
            project_id, description=description, pinned=pinned
        )

    def _on_project_selected(self, project_id: str) -> None:
        if project_id == self.project.id:
            return
        PersistentOverlay.close_all()
        self._commit_pending_typing()
        self.flush_save()
        self.storage.cleanup_orphan_assets(self.project)
        loaded = self.storage.load_project(project_id)
        if loaded is None:
            return
        self.project = loaded
        self._focused_char_id = None
        self.cfg.last_project_id = project_id
        self.config_manager.save()
        clear_composition_thumb_cache()
        self._reload_project_ui(reset_history=True)
        if os.environ.get("XIYUN_AUTOCLOSE_MS", "").strip() == "":
            self._check_offline_mirror_diff()

    def _check_offline_mirror_diff(self) -> bool:
        if not self.cfg.agent_mirror_hot_reload:
            return False
        diff = detect_offline_mirror_changes(self.project, self.storage)
        if diff is None:
            return False
        new_blocks, digest, mirror_mtime = diff
        try:
            time_str = datetime.fromtimestamp(mirror_mtime).strftime("%Y-%m-%d %H:%M:%S")
        except (OSError, ValueError, OverflowError):
            time_str = "-"
        choice = StyledChoiceDialog.choose(
            self,
            tr("mirror.offline_title"),
            tr("mirror.offline_body", time=time_str),
            [
                ("import", tr("mirror.offline_import"), "primary"),
                ("keep_local", tr("mirror.offline_keep_local"), "normal"),
                ("later", tr("mirror.offline_later"), "normal"),
            ],
        )
        if choice == "import":
            self._save_timer.stop()
            self.storage.create_project_backup(
                self.project.id, reason="before_sync", force=True
            )
            self._record_structural_before()
            align_block_ids(self.project.blocks, new_blocks)
            self.project.blocks = new_blocks
            try:
                self.storage.save_project(self.project, sync_mirror=False, create_backup=False)
                self.storage.set_last_mirror_hash(self.project.id, digest)
                self._dirty = False
            except OSError:
                self.top_bar.set_save_status("topbar.save_failed")
                return False
            self.editor_canvas.load_project(self.project)
            self._sync_comp_desk_btn()
            self._update_status_bar()
            self._sync_committed_after_structural()
            self.top_bar.update_active_project_summary(
                self.storage.build_project_summary(self.project)
            )
            self._project_list_dirty = True
            self._refresh_ai_context_if_visible()
            self.top_bar.set_save_status("topbar.synced_external")
            self._external_status_timer.start()
            return True
        if choice == "keep_local":
            try:
                self.storage.sync_project_mirror(self.project)
            except OSError:
                pass
            return False
        self.storage.set_last_mirror_hash(self.project.id, digest)
        return False

    def _on_open_project_backups(self, project_id: str = "") -> None:
        target_id = project_id or self.project.id
        is_active = target_id == self.project.id
        if is_active:
            self._commit_pending_typing()
            self.flush_save()
            title = self.project.title
            save_cb = self.flush_save
        else:
            loaded = self.storage.load_project(target_id)
            if loaded is None:
                return
            title = loaded.title
            save_cb = None

        dlg = ProjectBackupsDialog(
            storage=self.storage,
            project_id=target_id,
            project_title=title,
            save_before_snapshot=save_cb,
            parent=self,
        )
        if dlg.exec() and dlg.restored_project is not None and is_active:
            self._save_timer.stop()
            self._record_structural_before()
            self.project = dlg.restored_project
            if (
                self._focused_char_id
                and self.project.get_character(self._focused_char_id) is None
            ):
                self._focused_char_id = None
                self.editor_canvas.set_focused_character(None)
            clear_avatar_cache()
            clear_pill_cache()
            clear_composition_thumb_cache()
            self.sidebar.set_characters(
                self.project.characters,
                self._focused_char_id,
                categories=self.project.all_asset_categories(),
            )
            self.editor_canvas.load_project(self.project)
            self._sync_comp_desk_btn()
            self._update_status_bar()
            self._sync_committed_after_structural()
            self.top_bar.update_active_project_summary(
                self.storage.build_project_summary(self.project)
            )
            self._project_list_dirty = True
            self._refresh_ai_context_if_visible()
            self.top_bar.set_save_status("topbar.saved")

    def _on_new_project(self) -> bool:
        title, ok = StyledInputDialog.get_text(
            self,
            tr("project.new_title"),
            tr("project.new_label"),
            text=tr("app.default_project_title"),
        )
        if not ok:
            return False
        self._commit_pending_typing()
        PersistentOverlay.close_all()
        self.flush_save()
        self.storage.cleanup_orphan_assets(self.project)
        self.project = self.storage.create_project(
            title.strip() or tr("app.default_project_title")
        )
        self._focused_char_id = None
        self.cfg.last_project_id = self.project.id
        self.config_manager.save()
        self._reload_project_ui(reset_history=True)
        return True

    def _on_import_project(self) -> bool:
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            tr("project.import_title"),
            str(self.storage.storage_root),
            "XiyunScriptDesk (*.xiyun.md *.md);;All Files (*)",
        )
        if not chosen:
            return False
        self._commit_pending_typing()
        PersistentOverlay.close_all()
        self.flush_save()
        self.storage.cleanup_orphan_assets(self.project)
        try:
            imported = self.storage.import_xiyun_script(Path(chosen))
        except ValueError as exc:
            msg_key = "project.import_empty" if str(exc) == "empty_script" else "project.import_failed"
            StyledMessageDialog.warning(self, tr("common.warning"), tr(msg_key))
            return False
        except (OSError, UnicodeDecodeError):
            StyledMessageDialog.warning(self, tr("common.warning"), tr("project.import_failed"))
            return False
        clear_avatar_cache()
        clear_pill_cache()
        clear_composition_thumb_cache()
        self.project = imported
        self._focused_char_id = None
        self.cfg.last_project_id = imported.id
        self.config_manager.save()
        self._reload_project_ui(reset_history=True)
        return True

    def _sync_project_id_in_history(self, new_id: str) -> None:
        self._committed_entry.project_snapshot.id = new_id
        for entry in self.history._undo_stack:
            if entry.project_snapshot.id != new_id:
                entry.project_snapshot.id = new_id
        for entry in self.history._redo_stack:
            if entry.project_snapshot.id != new_id:
                entry.project_snapshot.id = new_id

    def _on_duplicate_project(self, project_id: str = "") -> bool:
        target_id = project_id or self.project.id
        if target_id == self.project.id:
            self._commit_pending_typing()
            self.flush_save()
            target_proj = self.project
        else:
            loaded = self.storage.load_project(target_id)
            if loaded is None:
                return False
            target_proj = loaded

        res = DuplicateProjectDialog.prompt(
            self,
            source_title=target_proj.title,
            char_count=len(target_proj.characters),
            block_count=len(target_proj.blocks),
        )
        if res is None:
            return False
        new_title, include_blocks = res
        try:
            created = self.storage.duplicate_project(
                target_id,
                new_title,
                include_script_blocks=include_blocks,
            )
        except OSError:
            created = None
        if created is None:
            StyledMessageDialog.warning(
                self,
                tr("common.warning"),
                tr("project.duplicate_failed"),
            )
            return False

        PersistentOverlay.close_all()
        self.storage.cleanup_orphan_assets(self.project)
        clear_avatar_cache()
        clear_pill_cache()
        clear_composition_thumb_cache()
        self.project = created
        self._focused_char_id = None
        self.cfg.last_project_id = created.id
        self.config_manager.save()
        self._reload_project_ui(reset_history=True)
        return True

    def _on_rename_project(self, project_id: str = "") -> Optional[str]:
        target_id = project_id or self.project.id
        target_proj = self.project if target_id == self.project.id else self.storage.load_project(target_id)
        if target_proj is None:
            return None
        new_title, ok = StyledInputDialog.get_text(
            self,
            tr("project.rename_title"),
            tr("project.rename_label"),
            text=target_proj.title,
        )
        if not ok or not new_title.strip():
            return None
        self._commit_pending_typing()
        if target_id == self.project.id:
            self.flush_save()
            old_id, new_id = self.storage.rename_project(self.project, new_title.strip())
            if new_id != old_id:
                self.cfg.last_project_id = new_id
                self.config_manager.save()
                self._sync_project_id_in_history(new_id)
                clear_avatar_cache()
                clear_pill_cache()
                self.sidebar.set_characters(
                    self.project.characters,
                    self._focused_char_id,
                    categories=self.project.all_asset_categories(),
                )
                self.editor_canvas.refresh_character_bindings()
                self._update_mirror_watcher()
            self._dirty = False
            self.top_bar.set_save_status("topbar.saved")
            self._refresh_window_title()
            self._refresh_project_list()
            return new_id
        else:
            _old_id, new_id = self.storage.rename_project(target_proj, new_title.strip())
            self._refresh_project_list()
            return new_id

    def _on_delete_project(self, project_id: str = "") -> Tuple[bool, Optional[str]]:
        target_id = project_id or self.project.id
        target_proj = self.project if target_id == self.project.id else self.storage.load_project(target_id)
        if target_proj is None:
            return (False, None)
        if not StyledMessageDialog.confirm(
            self,
            tr("project.delete_confirm_title"),
            tr("project.delete_confirm_body", title=target_proj.title),
            confirm_text=tr("project.delete"),
            danger=True,
        ):
            return (False, None)

        if target_id != self.project.id:
            self.storage.delete_project(target_id)
            self._refresh_project_list()
            return (True, self.project.id)

        self._typing_timer.stop()
        self._save_timer.stop()
        self._mirror_reload_timer.stop()
        self._typing_active_key = None
        PersistentOverlay.close_all()
        self.editor_canvas.hide_popups()
        clear_avatar_cache()
        clear_pill_cache()

        self.storage.delete_project(target_id)

        next_proj = None
        summaries = self.storage.list_projects()
        if summaries:
            next_proj = self.storage.load_project(summaries[0].id)
        if next_proj is None:
            next_proj = self.storage.create_project(tr("app.default_project_title"))

        self.project = next_proj
        self._focused_char_id = None
        self.cfg.last_project_id = self.project.id
        self.config_manager.save()
        self._reload_project_ui(reset_history=True)
        return (True, self.project.id)

    def _on_dialogue_only_toggled(self, checked: bool) -> None:
        self._dialogue_only = bool(checked)
        self.editor_canvas.set_dialogue_only(self._dialogue_only)

    def _on_clear_filters(self) -> None:
        self._dialogue_only = False
        self._focused_char_id = None
        self.top_bar.set_dialogue_only_checked(False)
        self.sidebar.set_focused_character(None)
        self.editor_canvas.set_focused_character(None)
        self.editor_canvas.set_dialogue_only(False)
        self._update_status_bar()

    def _on_auto_alternate_toggled(self, checked: bool) -> None:
        self.cfg.auto_alternate_speaker = checked
        self.editor_canvas.set_auto_alternate_speaker(checked)
        self.config_manager.save()

    def _on_toggle_ai_panel(self) -> None:
        new_visible = not self.ai_panel.isVisible()
        self.ai_panel.setVisible(new_visible)
        self.top_bar.set_ai_panel_checked(new_visible)
        self.top_bar.apply_theme()
        self.cfg.ai_panel_open = new_visible
        self._apply_locked_splitter_sizes()
        if new_visible:
            self.ai_panel.refresh_context_preview()
        self.config_manager.save()
        self.editor_canvas.schedule_reflow()

    def _on_close_ai_panel(self) -> None:
        if self.ai_panel.isVisible():
            self._on_toggle_ai_panel()

    def _on_ai_insert_text(self, raw_text: str) -> None:
        self._on_ai_convert_to_script(
            raw_text,
            self.cfg.ai_context_scope,
            "",
        )

    def _on_ai_convert_to_script(
        self,
        raw_text: str,
        scope: str = "scene",
        pinned_scene_id: str = "",
    ) -> None:
        blocks = parse_ai_text_to_blocks(raw_text, self.project)
        if not blocks:
            self.ai_panel.show_feedback_banner(tr("ai.insert_empty_warn"))
            return

        active_id = self.editor_canvas.get_active_block_id()
        active_idx: Optional[int] = None
        if active_id:
            for i, b in enumerate(self.project.blocks):
                if b.id == active_id:
                    active_id_match = i
                    active_idx = active_id_match
                    break

        scene_range = self.editor_canvas.get_scene_range_for_target(
            active_id, pinned_scene_id or None
        )
        dlg = ScriptConvertDialog(
            project=self.project,
            parsed_blocks=blocks,
            scope=scope,
            scene_range=scene_range,
            active_block_idx=active_idx,
            resolve_image_path=self._resolve_character_image,
            parent=self,
        )
        if not dlg.exec():
            return

        mode = dlg.selected_mode
        if mode == "replace_scene" and scene_range is not None:
            s_start, s_end, _s_title = scene_range
            preserve_composition_specs(self.project.blocks[s_start:s_end], blocks)
            total_comp = sum(1 for b in blocks if b.composition_spec is not None)
            count = self.editor_canvas.replace_blocks_range(s_start, s_end, blocks, focus_first=True)
            if count > 0:
                self._sync_comp_desk_btn()
                self._sync_committed_after_structural()
                self._refresh_ai_context_if_visible()
                if self._comp_desk is not None and self._comp_desk.isVisible():
                    self._comp_desk.close()
                msg = (
                    tr("ai.converted_replace_scene_comp_toast", count=count, comp=total_comp)
                    if total_comp > 0
                    else tr("ai.converted_replace_scene_toast", count=count)
                )
                self.ai_panel.show_feedback_banner(msg)
        elif mode == "replace_active" and active_idx is not None:
            preserve_composition_specs([self.project.blocks[active_idx]], blocks)
            count = self.editor_canvas.replace_blocks_range(active_idx, active_idx + 1, blocks, focus_first=True)
            if count > 0:
                self._sync_comp_desk_btn()
                self._sync_committed_after_structural()
                self._refresh_ai_context_if_visible()
                if self._comp_desk is not None and self._comp_desk.isVisible():
                    self._comp_desk.close()
                msg = tr("ai.converted_replace_active_toast", count=count)
                self.ai_panel.show_feedback_banner(msg)
        else:
            ai_comp = sum(1 for b in blocks if b.composition_spec is not None)
            count = self.editor_canvas.insert_blocks_batch(blocks, after_active=True, focus_first=True)
            if count > 0:
                self._sync_comp_desk_btn()
                self._sync_committed_after_structural()
                self._refresh_ai_context_if_visible()
                msg = (
                    tr("ai.converted_insert_comp_toast", count=count, comp=ai_comp)
                    if ai_comp > 0
                    else tr("ai.inserted_toast", count=count)
                )
                self.ai_panel.show_feedback_banner(msg)

    def _on_open_settings(self, initial_tab: str = "general") -> None:
        dialog = SettingsDialog(
            self.storage,
            config_manager=self.config_manager,
            updater=self.updater,
            initial_tab=initial_tab,
            parent=self,
        )
        dialog.storage_dir_changed.connect(self._on_storage_dir_changed)
        dialog.open_update_modal_requested.connect(lambda: (dialog.accept(), self.show_update_dialog()))
        dialog.open_backups_requested.connect(lambda: self._on_open_project_backups(self.project.id))
        dialog.ai_config_changed.connect(self.ai_panel.reload_profiles)
        dialog.director_prompt_changed.connect(self._sync_agent_guide_file)
        dialog.exec()

    def show_update_dialog(self) -> None:
        if self._update_dialog is None:
            self._update_dialog = UpdateDialog(self.updater, self)
            self._update_dialog.open_settings_requested.connect(self._on_open_settings)
            self._update_dialog.quit_for_install_requested.connect(self._quit_for_update_install)
        self._update_dialog.show()
        self._update_dialog.raise_()
        self._update_dialog.activateWindow()

    def _on_update_state_changed(self, state: object) -> None:
        if not isinstance(state, UpdateState):
            return
        if state.status == "available" and state.release is not None:
            self.top_bar.set_update_badge(
                True, tr("updater.badge_available", version=state.release.version), ready=False
            )
            if not state.silent:
                self.show_update_dialog()
        elif state.status == "downloading" and state.download is not None:
            self.top_bar.set_update_badge(
                True, tr("updater.badge_downloading", pct=state.download.percent), ready=False
            )
        elif state.status == "downloaded":
            self.top_bar.set_update_badge(True, tr("updater.badge_ready"), ready=True)
            if not state.silent:
                self.show_update_dialog()
        else:
            self.top_bar.set_update_badge(False)

    def _quit_for_update_install(self) -> None:
        self._commit_pending_typing()
        self.flush_save()
        self._force_quit = True
        QTimer.singleShot(450, self.quit_application)

    def _on_storage_dir_changed(self, new_dir_str: str, migrated: bool) -> None:
        self._commit_pending_typing()
        self.flush_save()
        new_root = Path(new_dir_str).resolve()
        self.storage.storage_root = new_root
        self.storage.ensure_ready()
        try:
            write_agent_guide_files(
                new_root,
                director_prompt=self._current_director_prompt(),
            )
        except OSError:
            pass
        migrated_map = self.storage.migrate_legacy_project_dirs()
        self.cfg.storage_dir = str(new_root)
        clear_avatar_cache()
        clear_pill_cache()
        clear_composition_thumb_cache()

        target_proj = None
        if migrated:
            lookup_id = migrated_map.get(self.project.id, self.project.id)
            target_proj = self.storage.load_project(lookup_id)
        if target_proj is None:
            summaries = self.storage.list_projects()
            if summaries:
                target_proj = self.storage.load_project(summaries[0].id)
        if target_proj is None:
            target_proj = self.storage.create_project(tr("app.default_project_title"))

        self.project = target_proj
        self._focused_char_id = None
        self.cfg.last_project_id = self.project.id
        self.config_manager.save()
        self.ai_panel.set_storage_root(new_root)
        self._reload_project_ui(reset_history=True)

    def _on_export_clicked(self) -> None:
        self._commit_pending_typing()
        dialog = ExportDialog(
            self.project,
            dialogue_only=self._dialogue_only,
            focused_char_id=self._focused_char_id,
            parent=self,
        )
        dialog.exec()

    def _on_images_imported(self, paths: List[str]) -> None:
        self._record_structural_before()
        failed: List[str] = []
        imported_any = False
        target_cat = self.sidebar.active_import_category()
        for raw_path in paths:
            try:
                self.storage.import_character_image(self.project, raw_path, category=target_cat)
                imported_any = True
            except (ValueError, OSError):
                failed.append(Path(raw_path).name)

        if imported_any:
            self.mark_dirty()
            self._refresh_sidebar_and_bindings()
            self._refresh_project_list()
        else:
            if self.history.can_undo:
                self.history._undo_stack.pop()
        if failed:
            StyledMessageDialog.warning(
                self,
                tr("sidebar.import_failed_title"),
                tr("sidebar.import_failed_body", files="\n".join(failed)),
            )

    def _on_char_ref_insert_requested(self, char_id: str) -> None:
        if self.project.get_character(char_id) is None:
            return
        self.editor_canvas.insert_inline_reference(char_id)

    def _on_char_insert_requested(self, char_id: str) -> None:
        if self.project.get_character(char_id) is None:
            return
        self.editor_canvas.add_block(
            "dialogue",
            character_id=char_id,
            after_active=True,
            focus=True,
        )

    def _on_char_focus_toggled(self, char_id: str) -> None:
        if self.project.get_character(char_id) is None:
            return
        self._focused_char_id = None if self._focused_char_id == char_id else char_id
        self.sidebar.set_focused_character(self._focused_char_id)
        self.editor_canvas.set_focused_character(self._focused_char_id)
        self._update_status_bar()

    def _on_open_storyboard(self) -> None:
        dlg = StoryboardDialog(self.project, self._resolve_character_image, parent=self)
        opened_desk = False

        def _launch_desk(bid: str) -> None:
            nonlocal opened_desk
            opened_desk = True
            self._on_open_composition_desk(bid)

        dlg.jump_to_block_requested.connect(self.editor_canvas.scroll_to_block)
        dlg.open_comp_desk_requested.connect(_launch_desk)
        self.set_backdrop_blur(True)
        try:
            dlg.exec()
        finally:
            desk_vis = self._comp_desk is not None and self._comp_desk.isVisible()
            if not opened_desk and not desk_vis:
                self.set_backdrop_blur(False)

    def _on_characters_reordered(self, new_ids: List[str]) -> None:
        by_id = {c.id: c for c in self.project.characters}
        reordered = [by_id.pop(cid) for cid in new_ids if cid in by_id]
        reordered.extend(by_id.values())
        if [c.id for c in reordered] == [c.id for c in self.project.characters]:
            return
        self._record_structural_before()
        self.project.characters = reordered
        self.mark_dirty()
        self._refresh_sidebar_and_bindings()
        if hasattr(self, "_comp_desk") and self._comp_desk is not None and self._comp_desk.isVisible():
            self._comp_desk.refresh_characters(self.project)
        self._refresh_ai_context_if_visible()
        self._sync_committed_after_structural()

    def _on_char_category_changed(self, char_id: str, new_category: str) -> None:
        char = self.project.get_character(char_id)
        if char is None or char.category == new_category:
            return
        self._record_structural_before()
        if new_category not in self.project.all_asset_categories():
            self.project.add_asset_category(new_category, reserved_asset_category_labels())
        char.category = new_category
        self.mark_dirty()
        self._refresh_sidebar_and_bindings()
        self._refresh_ai_context_if_visible()
        self._sync_committed_after_structural()

    def _on_asset_category_added(self, name: str) -> None:
        clean = name.strip()[:24]
        if not clean:
            return
        self._record_structural_before()
        added = self.project.add_asset_category(clean, reserved_asset_category_labels())
        if not added:
            if self.history.can_undo:
                self.history._undo_stack.pop()
            return
        self.mark_dirty()
        self._refresh_sidebar_and_bindings()
        self._sync_committed_after_structural()

    def _on_asset_category_renamed(self, old_name: str, new_name: str) -> None:
        self._record_structural_before()
        renamed = self.project.rename_asset_category(
            old_name, new_name, reserved_asset_category_labels()
        )
        if not renamed:
            if self.history.can_undo:
                self.history._undo_stack.pop()
            return
        self.mark_dirty()
        self._refresh_sidebar_and_bindings()
        self._refresh_ai_context_if_visible()
        self._sync_committed_after_structural()

    def _on_asset_category_deleted(self, name: str) -> None:
        self._record_structural_before()
        if name not in self.project.asset_categories:
            if self.history.can_undo:
                self.history._undo_stack.pop()
            return
        self.project.delete_asset_category(name)
        self.mark_dirty()
        self._refresh_sidebar_and_bindings()
        self._refresh_ai_context_if_visible()
        self._sync_committed_after_structural()

    def _on_char_renamed(self, char_id: str, new_name: str) -> None:
        char = self.project.get_character(char_id)
        if char is None:
            return
        self._record_structural_before()
        char.name = new_name
        clear_pill_cache()
        self.mark_dirty()
        self._refresh_sidebar_and_bindings()

    def _on_char_alias_changed(self, char_id: str, new_alias: str) -> None:
        char = self.project.get_character(char_id)
        if char is None:
            return
        self._record_structural_before()
        char.alias = new_alias
        clear_pill_cache()
        self.mark_dirty()
        self._refresh_sidebar_and_bindings()

    def _on_char_color_changed(self, char_id: str, color_key: str) -> None:
        char = self.project.get_character(char_id)
        if char is None:
            return
        self._record_structural_before()
        char.color_key = color_key
        clear_pill_cache()
        self.mark_dirty()
        self._refresh_sidebar_and_bindings()

    def _on_char_avatar_cropped(
        self,
        char_id: str,
        cropped_qimage: object,
        new_source_path: Optional[Path],
    ) -> None:
        char = self.project.get_character(char_id)
        if char is None or cropped_qimage is None:
            return
        self._record_structural_before()
        try:
            self.storage.save_cropped_character_avatar(
                self.project,
                char,
                cropped_qimage,
                new_source_path=new_source_path,
            )
            clear_avatar_cache()
            clear_pill_cache()
            clear_composition_thumb_cache()
            self.mark_dirty()
            self._refresh_sidebar_and_bindings()
            self._refresh_project_list()
        except (ValueError, OSError):
            if self.history.can_undo:
                self.history._undo_stack.pop()
            StyledMessageDialog.warning(
                self,
                tr("common.warning"),
                tr("crop.load_failed"),
            )

    def _on_char_deleted(self, char_id: str) -> None:
        if self.project.get_character(char_id) is None:
            return
        self._record_structural_before()
        self.project.characters = [c for c in self.project.characters if c.id != char_id]
        for block in self.project.blocks:
            if block.type == "dialogue" and block.character_id == char_id:
                block.character_id = None
        if self._focused_char_id == char_id:
            self._focused_char_id = None
            self.editor_canvas.set_focused_character(None)
        clear_pill_cache()
        self.mark_dirty()
        self._refresh_sidebar_and_bindings()
        self._refresh_project_list()

    def closeEvent(self, event: QCloseEvent) -> None:  # type: ignore[override]
        if (
            self.cfg.close_to_tray
            and not self._force_quit
            and self._tray_icon is not None
            and QSystemTrayIcon.isSystemTrayAvailable()
        ):
            PersistentOverlay.close_all()
            self._commit_pending_typing()
            self.editor_canvas.hide_popups()
            self.flush_save()
            self._persist_window_geometry()
            self._was_maximized_before_tray = self.isMaximized()
            self._tray_icon.show()
            self.hide()
            event.ignore()
            if (
                not self._tray_notified_once
                and os.environ.get("XIYUN_SUPPRESS_TRAY_NOTIFY", "").strip() != "1"
            ):
                self._tray_notified_once = True
                self._tray_icon.showMessage(
                    tr("app.brand"),
                    tr("tray.minimized_notice"),
                    self._tray_icon.icon(),
                    2600,
                )
            return

        if self._tray_icon is not None:
            self._tray_icon.hide()
        self._scale_timer.stop()
        self._ai_ctx_timer.stop()
        self._splitter_save_timer.stop()
        self._stats_timer.stop()
        self._mirror_reload_timer.stop()
        self._external_status_timer.stop()
        self._status_notice_timer.stop()
        PersistentOverlay.close_all()
        if hasattr(self, "ai_panel"):
            self.ai_panel.dispose()
        if self._update_dialog is not None:
            self._update_dialog.dispose()
            self._update_dialog.deleteLater()
            self._update_dialog = None
        if self._comp_desk is not None:
            self._comp_desk.dispose()
            self._comp_desk.deleteLater()
            self._comp_desk = None
        self._commit_pending_typing()
        self.editor_canvas.hide_popups()
        self.flush_save()
        self.storage.cleanup_orphan_assets(self.project)
        self._persist_window_geometry()
        event.accept()
        app = QApplication.instance()
        if app is not None and not app.quitOnLastWindowClosed():
            app.quit()
