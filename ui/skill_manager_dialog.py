"""Frameless local Markdown Skill Manager dialog for AI prompts and ComfyUI styles."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.ai_skills import SUPPORTED_SKILL_EXTS, AISkill, SkillManager
from core.i18n import i18n, tr
from ui.theme import theme_manager
from ui.widgets.custom_dialogs import BaseStyledDialog, StyledMessageDialog
from ui.widgets.persistent_popup import StyledDropdownButton


class SkillManagerDialog(BaseStyledDialog):
    """Manage local pluggable .md Skill templates inside ScriptData/skills/."""

    skills_changed = Signal()

    def __init__(self, skill_manager: SkillManager, parent: Optional[QWidget] = None) -> None:
        super().__init__(tr("skill.title"), parent)
        self._manager = skill_manager
        self._skills: List[AISkill] = []
        self._current_skill: Optional[AISkill] = None
        self._syncing = False
        self.setMinimumSize(760, 520)
        self.resize(820, 560)
        self.setAcceptDrops(True)

        self._build_ui()
        self._reload_list()
        self.retranslate_ui()
        self.apply_theme()

        i18n.language_changed.connect(self.retranslate_ui)
        theme_manager.theme_changed.connect(self.apply_theme)

    def _build_ui(self) -> None:
        main_row = QHBoxLayout()
        main_row.setSpacing(14)

        # Left column: skill list + quick actions
        left_col = QVBoxLayout()
        left_col.setSpacing(8)
        self.skill_list = QListWidget(self._body_widget)
        self.skill_list.setObjectName("SkillListWidget")
        self.skill_list.setMinimumWidth(245)
        self.skill_list.setMaximumWidth(285)
        self.skill_list.currentRowChanged.connect(self._on_row_selected)
        left_col.addWidget(self.skill_list, 1)

        self.drop_hint_lbl = QLabel(self._body_widget)
        self.drop_hint_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.drop_hint_lbl.setWordWrap(True)
        left_col.addWidget(self.drop_hint_lbl)

        left_btns_top = QHBoxLayout()
        left_btns_top.setSpacing(6)
        self.new_btn = QPushButton(self._body_widget)
        self.new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_btn.clicked.connect(self._on_new_skill)
        self.import_btn = QPushButton(self._body_widget)
        self.import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.import_btn.clicked.connect(self._on_import_skills)
        self.delete_btn = QPushButton(self._body_widget)
        self.delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_btn.clicked.connect(self._on_delete_skill)
        left_btns_top.addWidget(self.new_btn, 1)
        left_btns_top.addWidget(self.import_btn, 1)
        left_btns_top.addWidget(self.delete_btn)
        left_col.addLayout(left_btns_top)

        left_btns_bot = QHBoxLayout()
        left_btns_bot.setSpacing(6)
        self.open_dir_btn = QPushButton(self._body_widget)
        self.open_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_dir_btn.clicked.connect(self._on_open_dir)
        self.restore_btn = QPushButton(self._body_widget)
        self.restore_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.restore_btn.clicked.connect(self._on_restore_builtins)
        left_btns_bot.addWidget(self.open_dir_btn, 1)
        left_btns_bot.addWidget(self.restore_btn, 1)
        left_col.addLayout(left_btns_bot)

        main_row.addLayout(left_col, 0)

        # Right column: skill editor form
        right_col = QVBoxLayout()
        right_col.setSpacing(9)

        form = QFormLayout()
        form.setSpacing(8)
        self.name_lbl = QLabel(self._body_widget)
        self.name_edit = QLineEdit(self._body_widget)
        form.addRow(self.name_lbl, self.name_edit)

        self.desc_lbl = QLabel(self._body_widget)
        self.desc_edit = QLineEdit(self._body_widget)
        form.addRow(self.desc_lbl, self.desc_edit)

        self.scope_lbl = QLabel(self._body_widget)
        self.scope_combo = StyledDropdownButton(self._body_widget, min_menu_width=220)
        form.addRow(self.scope_lbl, self.scope_combo)
        right_col.addLayout(form)

        self.vision_cb = QCheckBox(self._body_widget)
        right_col.addWidget(self.vision_cb)

        self.prompt_lbl = QLabel(self._body_widget)
        right_col.addWidget(self.prompt_lbl)

        self.prompt_edit = QPlainTextEdit(self._body_widget)
        self.prompt_edit.setObjectName("SkillPromptEdit")
        right_col.addWidget(self.prompt_edit, 1)

        self.status_lbl = QLabel(self._body_widget)
        self.status_lbl.setWordWrap(True)
        right_col.addWidget(self.status_lbl)

        right_footer = QHBoxLayout()
        right_footer.setSpacing(8)
        right_footer.addStretch(1)
        self.save_btn = QPushButton(self._body_widget)
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self._on_save_skill)
        self.close_btn = QPushButton(self._body_widget)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.accept)
        right_footer.addWidget(self.save_btn)
        right_footer.addWidget(self.close_btn)
        right_col.addLayout(right_footer)

        main_row.addLayout(right_col, 1)
        self.content_layout.addLayout(main_row, 1)

    def _populate_scope_combo(self) -> None:
        current = self.scope_combo.currentData() or "scene"
        self._syncing = True
        try:
            self.scope_combo.clear()
            self.scope_combo.addItem(tr("ai.scope_scene"), "scene")
            self.scope_combo.addItem(tr("ai.scope_block"), "block")
            self.scope_combo.addItem(tr("ai.scope_full"), "full")
            self.scope_combo.addItem(tr("ai.scope_none"), "none")
            idx = self.scope_combo.findData(current)
            self.scope_combo.setCurrentIndex(max(0, idx))
        finally:
            self._syncing = False

    def _reload_list(self, select_id: Optional[str] = None) -> None:
        self._skills = self._manager.list_skills()
        self._syncing = True
        try:
            self.skill_list.clear()
            target_row = 0
            for idx, skill in enumerate(self._skills):
                label = f"{skill.name}"
                if skill.is_builtin:
                    label = f"{skill.name}  [{tr('skill.builtin_tag')}]"
                item = QListWidgetItem(label)
                item.setData(Qt.ItemDataRole.UserRole, skill.id)
                self.skill_list.addItem(item)
                if select_id and skill.id == select_id:
                    target_row = idx
        finally:
            self._syncing = False

        if self._skills:
            self.skill_list.setCurrentRow(target_row)
            self._load_skill_into_form(self._skills[target_row])
        else:
            self._current_skill = None
            self._clear_form()

    def _clear_form(self) -> None:
        self.name_edit.clear()
        self.desc_edit.clear()
        self.scope_combo.setCurrentIndex(0)
        self.vision_cb.setChecked(False)
        self.prompt_edit.clear()
        self.status_lbl.clear()

    def _load_skill_into_form(self, skill: AISkill) -> None:
        self._current_skill = skill
        self.name_edit.setText(skill.name)
        self.name_edit.setCursorPosition(0)
        self.desc_edit.setText(skill.description)
        self.desc_edit.setCursorPosition(0)
        idx = self.scope_combo.findData(skill.default_scope)
        self.scope_combo.setCurrentIndex(max(0, idx))
        self.vision_cb.setChecked(skill.suggest_vision)
        self.prompt_edit.setPlainText(skill.prompt)
        self.delete_btn.setEnabled(True)
        self._set_elided_status(str(skill.file_path) if skill.file_path else "")

    def _set_elided_status(self, text: str) -> None:
        self.status_lbl.setToolTip(text)
        max_w = max(240, self.width() - 310)
        elided = self.status_lbl.fontMetrics().elidedText(text, Qt.TextElideMode.ElideMiddle, max_w)
        self.status_lbl.setText(elided)

    def _on_row_selected(self, row: int) -> None:
        if self._syncing or row < 0 or row >= len(self._skills):
            return
        self._load_skill_into_form(self._skills[row])

    def _on_import_skills(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            tr("skill.import_dialog_title"),
            "",
            tr("skill.import_filter"),
        )
        if paths:
            self._import_paths(paths)

    def _import_paths(self, paths: List[str]) -> None:
        imported: List[AISkill] = []
        failed: List[str] = []
        for raw in paths:
            try:
                imported.append(self._manager.import_skill_file(raw))
            except (OSError, ValueError):
                failed.append(Path(raw).name)
        if imported:
            self._reload_list(select_id=imported[-1].id)
            self._set_elided_status(tr("skill.import_done", count=len(imported)))
            self.skills_changed.emit()
        if failed:
            StyledMessageDialog.warning(
                self,
                tr("common.warning"),
                tr("skill.import_failed_body", files="\n".join(failed)),
            )

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # type: ignore[override]
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in SUPPORTED_SKILL_EXTS:
                    event.acceptProposedAction()
                    return
        super().dragEnterEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:  # type: ignore[override]
        if event.mimeData().hasUrls():
            paths = [
                url.toLocalFile()
                for url in event.mimeData().urls()
                if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in SUPPORTED_SKILL_EXTS
            ]
            if paths:
                event.acceptProposedAction()
                self._import_paths(paths)
                return
        super().dropEvent(event)

    def _on_new_skill(self) -> None:
        new_skill = AISkill(
            id=f"custom_{uuid.uuid4().hex[:8]}",
            name=tr("skill.new_default_name"),
            description="",
            prompt=tr("skill.new_default_prompt"),
            default_scope="scene",
            suggest_vision=True,
            file_path=None,
            is_builtin=False,
        )
        saved = self._manager.save_skill(new_skill)
        self._reload_list(select_id=saved.id)
        self.name_edit.selectAll()
        self.name_edit.setFocus()
        self.skills_changed.emit()

    def _on_save_skill(self) -> None:
        name = self.name_edit.text().strip() or tr("skill.new_default_name")
        prompt = self.prompt_edit.toPlainText().strip()
        if not prompt:
            return
        base_id = self._current_skill.id if self._current_skill else f"custom_{uuid.uuid4().hex[:8]}"
        file_path = self._current_skill.file_path if self._current_skill else None
        skill = AISkill(
            id=base_id,
            name=name,
            description=self.desc_edit.text().strip(),
            prompt=prompt,
            default_scope=str(self.scope_combo.currentData() or "scene"),
            suggest_vision=self.vision_cb.isChecked(),
            file_path=file_path,
        )
        saved = self._manager.save_skill(skill)
        self._reload_list(select_id=saved.id)
        self.status_lbl.setText(tr("skill.saved_tip", path=str(saved.file_path)))
        self.skills_changed.emit()

    def _on_delete_skill(self) -> None:
        if self._current_skill is None:
            return
        if not StyledMessageDialog.confirm(
            self,
            tr("skill.delete_btn"),
            tr("skill.delete_confirm", name=self._current_skill.name),
            confirm_text=tr("skill.delete_btn"),
            danger=True,
        ):
            return
        self._manager.delete_skill(self._current_skill.id)
        self._reload_list()
        self.skills_changed.emit()

    def _on_open_dir(self) -> None:
        self._manager.skills_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._manager.skills_dir)))

    def _on_restore_builtins(self) -> None:
        count = self._manager.restore_builtin_skills()
        self._reload_list()
        self.status_lbl.setText(tr("skill.restore_done", count=count))
        self.skills_changed.emit()

    def retranslate_ui(self, *_: object) -> None:
        self.setWindowTitle(tr("skill.title"))
        self.new_btn.setText(tr("skill.new_btn"))
        self.import_btn.setText(tr("skill.import_btn"))
        self.delete_btn.setText(tr("skill.delete_btn"))
        self.drop_hint_lbl.setText(tr("skill.drop_hint"))
        self.open_dir_btn.setText(tr("skill.open_dir_btn"))
        self.restore_btn.setText(tr("skill.restore_btn"))
        self.name_lbl.setText(tr("skill.name_label"))
        self.desc_lbl.setText(tr("skill.desc_label"))
        self.scope_lbl.setText(tr("skill.scope_label"))
        self.vision_cb.setText(tr("skill.vision_check"))
        self.prompt_lbl.setText(tr("skill.prompt_label"))
        self.save_btn.setText(tr("skill.save_btn"))
        self.close_btn.setText(tr("skill.close_btn"))
        self._populate_scope_combo()

    def apply_theme(self, *_: object) -> None:
        p = theme_manager.palette
        self.status_lbl.setStyleSheet(f"font-size: 11px; color: {p.text_muted};")
        self.drop_hint_lbl.setStyleSheet(f"font-size: 10.5px; color: {p.text_muted};")

    def done(self, result: int) -> None:  # type: ignore[override]
        try:
            i18n.language_changed.disconnect(self.retranslate_ui)
        except (RuntimeError, TypeError):
            pass
        try:
            theme_manager.theme_changed.disconnect(self.apply_theme)
        except (RuntimeError, TypeError):
            pass
        super().done(result)
