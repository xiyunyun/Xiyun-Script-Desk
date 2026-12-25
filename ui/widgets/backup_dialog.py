"""Frameless dialog listing rolling JSON snapshots for a project with one-click restore."""

from __future__ import annotations

from datetime import datetime
from typing import Callable, Optional

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.i18n import tr
from core.models import ScriptProject
from core.storage import MAX_PROJECT_BACKUPS, ProjectBackupInfo, StorageManager
from ui.icons import get_icon
from ui.theme import theme_manager
from ui.widgets.custom_dialogs import BaseStyledDialog, StyledMessageDialog


def _fmt_time(ts: float) -> str:
    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    except (OSError, ValueError, OverflowError):
        return "-"


class ProjectBackupsDialog(BaseStyledDialog):
    """View, manually create, and safely restore rolling JSON snapshots for a project."""

    backup_restored = Signal(str, object)

    def __init__(
        self,
        storage: StorageManager,
        project_id: str,
        project_title: str,
        save_before_snapshot: Optional[Callable[[], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(tr("backup.title"), parent)
        self._storage = storage
        self._project_id = project_id
        self._project_title = project_title
        self._save_before_snapshot = save_before_snapshot
        self.restored_project: Optional[ScriptProject] = None

        self.setMinimumWidth(560)
        self.resize(580, 460)
        self._build_ui()
        self._reload_list()

    def _build_ui(self) -> None:
        top_row = QHBoxLayout()
        top_row.setSpacing(10)

        self._subtitle = QLabel(
            tr("backup.subtitle", title=self._project_title, max_count=MAX_PROJECT_BACKUPS),
            self._body_widget,
        )
        self._subtitle.setObjectName("BackupSubtitle")
        self._subtitle.setWordWrap(True)
        top_row.addWidget(self._subtitle, 1)

        self._create_btn = QPushButton(tr("backup.create_now"), self._body_widget)
        self._create_btn.setObjectName("PrimaryButton")
        self._create_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._create_btn.clicked.connect(self._on_create_snapshot)
        top_row.addWidget(self._create_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self.content_layout.addLayout(top_row)

        self._status_lbl = QLabel("", self._body_widget)
        self._status_lbl.setObjectName("BackupStatusLabel")
        self._status_lbl.hide()
        self.content_layout.addWidget(self._status_lbl)

        self._scroll = QScrollArea(self._body_widget)
        self._scroll.setObjectName("TransparentScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._list_host = QWidget(self._scroll)
        self._list_host.setObjectName("TransparentHost")
        self._list_layout = QVBoxLayout(self._list_host)
        self._list_layout.setContentsMargins(0, 2, 4, 2)
        self._list_layout.setSpacing(7)
        self._scroll.setWidget(self._list_host)
        self.content_layout.addWidget(self._scroll, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        self._done_btn = QPushButton(tr("settings.close"), self._body_widget)
        self._done_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._done_btn.clicked.connect(self.accept)
        footer.addWidget(self._done_btn)
        self.content_layout.addLayout(footer)

    def _clear_rows(self) -> None:
        while self._list_layout.count():
            item = self._list_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _reload_list(self) -> None:
        self._clear_rows()
        backups = self._storage.list_project_backups(self._project_id)
        if not backups:
            empty = QLabel(tr("backup.empty"), self._list_host)
            empty.setObjectName("BackupEmptyLabel")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setWordWrap(True)
            empty.setMinimumHeight(140)
            self._list_layout.addWidget(empty)
            self._list_layout.addStretch(1)
            return

        p = theme_manager.palette
        for info in backups:
            row = QFrame(self._list_host)
            row.setObjectName("BackupRowCard")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(12, 9, 10, 9)
            rl.setSpacing(10)

            ic = QLabel(row)
            ic.setPixmap(get_icon("history", p.text_secondary, 15, row).pixmap(QSize(15, 15)))
            rl.addWidget(ic, 0, Qt.AlignmentFlag.AlignVCenter)

            meta_col = QVBoxLayout()
            meta_col.setSpacing(3)

            head = QHBoxLayout()
            head.setSpacing(7)
            ts_lbl = QLabel(_fmt_time(info.created_at), row)
            ts_lbl.setObjectName("BackupTimeLabel")
            head.addWidget(ts_lbl)

            reason_key = f"backup.reason_{info.reason}"
            reason_txt = tr(reason_key)
            if reason_txt == reason_key:
                reason_txt = tr("backup.reason_auto")
            pill = QLabel(reason_txt, row)
            pill.setObjectName("BackupReasonPill")
            pill.setProperty("reason", info.reason)
            head.addWidget(pill)
            head.addStretch(1)
            meta_col.addLayout(head)

            detail = QLabel(
                tr(
                    "backup.meta",
                    blocks=info.block_count,
                    chars=info.character_count,
                    size_kb=info.size_bytes / 1024.0,
                ),
                row,
            )
            detail.setObjectName("BackupMetaLabel")
            meta_col.addWidget(detail)
            rl.addLayout(meta_col, 1)

            restore_btn = QPushButton(tr("backup.restore"), row)
            restore_btn.setObjectName("BackupRestoreBtn")
            restore_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            restore_btn.clicked.connect(lambda _c=False, bi=info: self._on_restore(bi))
            rl.addWidget(restore_btn, 0, Qt.AlignmentFlag.AlignVCenter)

            self._list_layout.addWidget(row)

        self._list_layout.addStretch(1)

    def _on_create_snapshot(self) -> None:
        if self._save_before_snapshot is not None:
            self._save_before_snapshot()
        created = self._storage.create_project_backup(
            self._project_id, reason="manual", force=True
        )
        if created is not None:
            self._status_lbl.setText(tr("backup.created_toast"))
            self._status_lbl.show()
        self._reload_list()

    def _on_restore(self, info: ProjectBackupInfo) -> None:
        if not StyledMessageDialog.confirm(
            self,
            tr("backup.restore_confirm_title"),
            tr(
                "backup.restore_confirm_body",
                title=self._project_title,
                time=_fmt_time(info.created_at),
            ),
            confirm_text=tr("backup.restore"),
            danger=False,
        ):
            return
        if self._save_before_snapshot is not None:
            self._save_before_snapshot()
        restored = self._storage.restore_project_backup(self._project_id, info.path)
        if restored is None:
            StyledMessageDialog.warning(
                self,
                tr("common.warning"),
                tr("backup.restore_failed"),
            )
            return
        self.restored_project = restored
        self.backup_restored.emit(self._project_id, restored)
        self.accept()
