"""Unified frameless settings dialog: portable storage path, migration, language & theme."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QWidget,
)

from core.i18n import i18n, tr
from core.storage import StorageManager
from ui.icons import get_icon
from ui.theme import MAX_UI_SCALE, MIN_UI_SCALE, theme_manager
from ui.widgets.custom_dialogs import (
    BaseStyledDialog,
    StyledChoiceDialog,
    StyledMessageDialog,
)


class SettingsDialog(BaseStyledDialog):
    """Frameless settings modal with live language/theme switching and safe migration."""

    storage_dir_changed = Signal(str, bool)

    def __init__(
        self,
        storage_manager: StorageManager,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(tr("settings.title"), parent)
        self._storage = storage_manager
        self._syncing_combos = False
        self._syncing_scale = False
        self._pending_scale = theme_manager.scale
        self._scale_timer = QTimer(self)
        self._scale_timer.setSingleShot(True)
        self._scale_timer.setInterval(40)
        self._scale_timer.timeout.connect(lambda: theme_manager.set_scale(self._pending_scale))
        self.setMinimumWidth(520)

        self._build_ui()
        self.retranslate_ui()
        self.apply_theme()

        i18n.language_changed.connect(self.retranslate_ui)
        theme_manager.theme_changed.connect(self.apply_theme)
        theme_manager.scale_changed.connect(self._on_external_scale_changed)

    def _build_ui(self) -> None:
        self.storage_group = QGroupBox(self._body_widget)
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
        btn_row.addWidget(self.open_folder_btn)
        btn_row.addWidget(self.change_folder_btn)
        btn_row.addStretch(1)
        storage_layout.addLayout(btn_row)

        self.storage_note = QLabel(self.storage_group)
        self.storage_note.setWordWrap(True)
        storage_layout.addWidget(self.storage_note)
        self.content_layout.addWidget(self.storage_group)

        self.appearance_group = QGroupBox(self._body_widget)
        form = QFormLayout(self.appearance_group)
        form.setSpacing(10)

        self.lang_label = QLabel(self.appearance_group)
        self.lang_combo = QComboBox(self.appearance_group)
        self.lang_combo.currentIndexChanged.connect(self._on_lang_changed)
        form.addRow(self.lang_label, self.lang_combo)

        self.theme_label = QLabel(self.appearance_group)
        self.theme_combo = QComboBox(self.appearance_group)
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

        self.content_layout.addWidget(self.appearance_group)

        footer = QHBoxLayout()
        footer.addStretch(1)
        self.close_btn = QPushButton(self._body_widget)
        self.close_btn.setObjectName("PrimaryButton")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.accept)
        footer.addWidget(self.close_btn)
        self.content_layout.addLayout(footer)

    @staticmethod
    def _group_vbox(group: QGroupBox):
        from PySide6.QtWidgets import QVBoxLayout
        lay = QVBoxLayout(group)
        lay.setSpacing(10)
        return lay

    def _populate_combos(self) -> None:
        self._syncing_combos = True
        try:
            self.lang_combo.clear()
            self.lang_combo.addItem(tr("settings.lang_zh"), "zh")
            self.lang_combo.addItem(tr("settings.lang_en"), "en")
            self.lang_combo.setCurrentIndex(0 if i18n.language == "zh" else 1)

            self.theme_combo.clear()
            self.theme_combo.addItem(tr("settings.theme_light"), "light")
            self.theme_combo.addItem(tr("settings.theme_dark"), "dark")
            self.theme_combo.setCurrentIndex(0 if theme_manager.theme == "light" else 1)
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

    def _on_external_scale_changed(self, scale: float) -> None:
        pct = int(round(scale * 100))
        self.scale_value_lbl.setText(f"{pct}%")
        self._syncing_scale = True
        try:
            self.scale_slider.setValue(pct)
        finally:
            self._syncing_scale = False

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

    def retranslate_ui(self, *_: object) -> None:
        self.setWindowTitle(tr("settings.title"))
        self.storage_group.setTitle(tr("settings.group_storage"))
        self.storage_label.setText(tr("settings.storage_label"))
        self.open_folder_btn.setText(tr("settings.open_folder"))
        self.change_folder_btn.setText(tr("settings.change_folder"))
        self.storage_note.setText(tr("settings.storage_note"))
        self.appearance_group.setTitle(tr("settings.group_appearance"))
        self.lang_label.setText(tr("settings.language_label"))
        self.theme_label.setText(tr("settings.theme_label"))
        self.scale_label.setText(tr("scale.label"))
        self.scale_slider.setToolTip(tr("scale.tooltip"))
        self.scale_reset_btn.setText(tr("scale.reset"))
        self.scale_reset_btn.setToolTip(tr("scale.reset_tip"))
        self.close_btn.setText(tr("settings.close"))
        self._populate_combos()

    def apply_theme(self, *_: object) -> None:
        p = theme_manager.palette
        self.open_folder_btn.setIcon(get_icon("folder", p.text_primary, 15, self))
        self.storage_note.setStyleSheet(f"font-size: 11px; color: {p.text_secondary};")

    def done(self, result: int) -> None:  # type: ignore[override]
        self._scale_timer.stop()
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
