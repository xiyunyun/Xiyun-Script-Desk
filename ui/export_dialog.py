"""Unified frameless export dialog for Markdown (.md), plain text (.txt), and shareable (.xiyun.md)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QWidget,
)

from core.exporter import (
    export_to_markdown,
    export_to_text,
    export_to_xiyun_format,
    write_export_file,
)
from core.i18n import i18n, tr
from core.models import ScriptProject
from core.storage import sanitize_filename_stem
from ui.widgets.custom_dialogs import BaseStyledDialog, StyledChoiceDialog, StyledMessageDialog
from ui.widgets.persistent_popup import StyledDropdownButton


class ExportDialog(BaseStyledDialog):
    """Frameless modal export dialog with live preview, copy, and atomic save."""

    def __init__(
        self,
        project: ScriptProject,
        dialogue_only: bool = False,
        focused_char_id: Optional[str] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(tr("export.title"), parent)
        self._project = project
        self._focused_char_id = (
            focused_char_id if project.get_character(focused_char_id) is not None else None
        )
        self._initial_dialogue_only = bool(dialogue_only)
        self._syncing = False

        self.setMinimumSize(600, 490)
        self._build_ui()
        self.retranslate_ui()
        self._update_preview()

        i18n.language_changed.connect(self.retranslate_ui)

    def _build_ui(self) -> None:
        form = QFormLayout()
        form.setSpacing(8)

        self.format_label = QLabel(self._body_widget)
        self.format_combo = StyledDropdownButton(self._body_widget, min_menu_width=240)
        self.format_combo.currentIndexChanged.connect(self._on_option_changed)
        form.addRow(self.format_label, self.format_combo)

        self.scope_label = QLabel(self._body_widget)
        self.scope_combo = StyledDropdownButton(self._body_widget, min_menu_width=240)
        self.scope_combo.currentIndexChanged.connect(self._on_option_changed)
        form.addRow(self.scope_label, self.scope_combo)

        self.content_layout.addLayout(form)

        self.preview_label = QLabel(self._body_widget)
        self.content_layout.addWidget(self.preview_label)

        self.preview_edit = QPlainTextEdit(self._body_widget)
        self.preview_edit.setObjectName("ExportPreview")
        self.preview_edit.setReadOnly(True)
        self.content_layout.addWidget(self.preview_edit, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)

        self.copy_btn = QPushButton(self._body_widget)
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.clicked.connect(self._on_copy)
        footer.addWidget(self.copy_btn)

        self.copied_label = QLabel(self._body_widget)
        self.copied_label.setStyleSheet("font-size: 12px; font-weight: 600;")
        self.copied_label.hide()
        footer.addWidget(self.copied_label)

        footer.addStretch(1)

        self.close_btn = QPushButton(self._body_widget)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.reject)
        footer.addWidget(self.close_btn)

        self.save_btn = QPushButton(self._body_widget)
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self._on_save)
        footer.addWidget(self.save_btn)

        self.content_layout.addLayout(footer)

    def _populate_combos(self, keep_format: str = "md", keep_scope: Optional[str] = None) -> None:
        self._syncing = True
        try:
            self.format_combo.clear()
            self.format_combo.addItem(tr("export.format_md"), "md")
            self.format_combo.addItem(tr("export.format_txt"), "txt")
            self.format_combo.addItem(tr("export.format_xiyun"), "xiyun")
            fmt_idx = self.format_combo.findData(keep_format)
            self.format_combo.setCurrentIndex(max(0, fmt_idx))

            self.scope_combo.clear()
            self.scope_combo.addItem(tr("export.scope_all"), "all")
            self.scope_combo.addItem(tr("export.scope_dialogue_only"), "dialogue_only")
            if self._focused_char_id is not None:
                char = self._project.get_character(self._focused_char_id)
                if char is not None:
                    self.scope_combo.addItem(
                        tr("export.scope_focused", name=char.name), "focused"
                    )
            if keep_scope is None:
                if self._focused_char_id is not None:
                    keep_scope = "focused"
                elif self._initial_dialogue_only:
                    keep_scope = "dialogue_only"
                else:
                    keep_scope = "all"
            scope_idx = self.scope_combo.findData(keep_scope)
            self.scope_combo.setCurrentIndex(max(0, scope_idx))
        finally:
            self._syncing = False

    def _current_format(self) -> str:
        data = self.format_combo.currentData()
        return data if data in ("md", "txt", "xiyun") else "md"

    def _current_scope(self) -> str:
        data = self.scope_combo.currentData()
        return data if isinstance(data, str) else "all"

    def _render_output(self) -> str:
        fmt = self._current_format()
        scope = self._current_scope()
        dialogue_only = scope == "dialogue_only"
        focused_id = self._focused_char_id if scope == "focused" else None
        if fmt == "xiyun":
            return export_to_xiyun_format(
                self._project,
                dialogue_only=dialogue_only,
                focused_char_id=focused_id,
            )
        if fmt == "txt":
            return export_to_text(
                self._project,
                lang=i18n.language,
                dialogue_only=dialogue_only,
                focused_char_id=focused_id,
            )
        return export_to_markdown(
            self._project,
            lang=i18n.language,
            dialogue_only=dialogue_only,
            focused_char_id=focused_id,
        )

    def _update_preview(self) -> None:
        self.preview_edit.setPlainText(self._render_output())

    def _on_option_changed(self) -> None:
        if self._syncing:
            return
        self._update_preview()

    def _on_copy(self) -> None:
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self.preview_edit.toPlainText())
        self.copied_label.setText(tr("export.copied_notice"))
        self.copied_label.show()
        QTimer.singleShot(1800, self.copied_label.hide)

    def _on_save(self) -> None:
        fmt = self._current_format()
        if fmt == "xiyun":
            ext = ".xiyun.md"
            file_filter = "XiyunScriptDesk (*.xiyun.md);;Markdown (*.md);;All Files (*)"
        elif fmt == "txt":
            ext = ".txt"
            file_filter = "Text (*.txt);;All Files (*)"
        else:
            ext = ".md"
            file_filter = "Markdown (*.md);;All Files (*)"
        default_name = f"{sanitize_filename_stem(self._project.title)}{ext}"
        chosen, _ = QFileDialog.getSaveFileName(
            self,
            tr("export.save_dialog_title"),
            default_name,
            file_filter,
        )
        if not chosen:
            return
        try:
            write_export_file(Path(chosen), self.preview_edit.toPlainText())
            choice = StyledChoiceDialog.choose(
                self,
                tr("export.save_success_title"),
                tr("export.save_success_body", path=chosen),
                [
                    ("open_folder", tr("export.open_folder_btn"), "normal"),
                    ("ok", tr("common.ok"), "primary"),
                ],
            )
            if choice == "open_folder":
                QDesktopServices.openUrl(
                    QUrl.fromLocalFile(str(Path(chosen).resolve().parent))
                )
            self.accept()
        except OSError as exc:
            StyledMessageDialog.warning(
                self,
                tr("common.error"),
                tr("export.save_failed_body", error=str(exc)),
            )

    def retranslate_ui(self, *_: object) -> None:
        cur_fmt = self._current_format() if self.format_combo.count() else "md"
        cur_scope = self._current_scope() if self.scope_combo.count() else None
        self.setWindowTitle(tr("export.title"))
        self.format_label.setText(tr("export.format_label"))
        self.scope_label.setText(tr("export.scope_label"))
        self.preview_label.setText(tr("export.preview_label"))
        self.copy_btn.setText(tr("export.copy_btn"))
        self.save_btn.setText(tr("export.save_btn"))
        self.close_btn.setText(tr("settings.close"))
        self._populate_combos(keep_format=cur_fmt, keep_scope=cur_scope)
        self._update_preview()

    def done(self, result: int) -> None:  # type: ignore[override]
        try:
            i18n.language_changed.disconnect(self.retranslate_ui)
        except (RuntimeError, TypeError):
            pass
        super().done(result)
