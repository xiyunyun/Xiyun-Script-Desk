"""Rich Project Switcher popup with full titles, text snippet preview, and image thumbnails."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QMouseEvent, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.i18n import tr
from core.storage import ProjectSummary
from ui.icons import get_icon
from ui.theme import get_character_color, theme_manager
from ui.widgets.avatar_label import AvatarLabel
from ui.widgets.hover_button import HoverIconButton
from ui.widgets.persistent_popup import PersistentOverlay


class _ProjectPreviewCard(QFrame):
    """Clickable project item showing full title, snippet preview, used images, rename & delete."""

    selected = Signal(str)
    backups_clicked = Signal(str)
    duplicate_clicked = Signal(str)
    rename_clicked = Signal(str)
    delete_clicked = Signal(str)

    def __init__(
        self,
        summary: ProjectSummary,
        is_active: bool,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.summary = summary
        self.setObjectName("ProjectPreviewCard")
        self.setProperty("active", "true" if is_active else "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 8, 8)
        root.setSpacing(5)

        # Header row: active dot + full wrapped title + inline rename/delete buttons
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(6)

        p = theme_manager.palette
        if is_active:
            dot = QFrame(self)
            dot.setFixedSize(7, 7)
            dot.setStyleSheet(f"background-color: {p.accent}; border-radius: 3px; border: none;")
            header.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)

        title_lbl = QLabel(summary.title, self)
        title_lbl.setWordWrap(True)
        title_lbl.setStyleSheet(
            f"font-size: 13px; font-weight: 700; color: {p.accent if is_active else p.text_primary};"
        )
        title_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        header.addWidget(title_lbl, 1)

        self.backups_btn = HoverIconButton(
            "history", size=13, normal_color_attr="text_muted", hover_color_attr="accent", parent=self
        )
        self.backups_btn.setToolTip(tr("backup.tooltip"))
        self.backups_btn.clicked.connect(lambda: self.backups_clicked.emit(self.summary.id))
        header.addWidget(self.backups_btn, 0, Qt.AlignmentFlag.AlignTop)

        self.duplicate_btn = HoverIconButton(
            "copy", size=13, normal_color_attr="text_muted", hover_color_attr="accent", parent=self
        )
        self.duplicate_btn.setToolTip(tr("project.duplicate"))
        self.duplicate_btn.clicked.connect(lambda: self.duplicate_clicked.emit(self.summary.id))
        header.addWidget(self.duplicate_btn, 0, Qt.AlignmentFlag.AlignTop)

        self.rename_btn = HoverIconButton(
            "edit", size=13, normal_color_attr="text_muted", hover_color_attr="accent", parent=self
        )
        self.rename_btn.setToolTip(tr("project.rename"))
        self.rename_btn.clicked.connect(lambda: self.rename_clicked.emit(self.summary.id))
        header.addWidget(self.rename_btn, 0, Qt.AlignmentFlag.AlignTop)

        self.delete_btn = HoverIconButton(
            "trash", size=13, normal_color_attr="text_muted", danger=True, parent=self
        )
        self.delete_btn.setToolTip(tr("project.delete"))
        self.delete_btn.clicked.connect(lambda: self.delete_clicked.emit(self.summary.id))
        header.addWidget(self.delete_btn, 0, Qt.AlignmentFlag.AlignTop)

        root.addLayout(header)

        # Snippet preview (1-2 lines)
        snippet_text = summary.preview_snippet or tr("project.no_preview")
        snippet_lbl = QLabel(snippet_text, self)
        snippet_lbl.setWordWrap(True)
        snippet_lbl.setMaximumHeight(42)
        snippet_lbl.setContentsMargins(2, 0, 2, 0)
        snippet_lbl.setStyleSheet(
            f"font-size: 11.5px; color: {p.text_secondary if summary.preview_snippet else p.text_muted};"
        )
        root.addWidget(snippet_lbl)

        # Bottom row: used image thumbnails + stats meta
        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 2, 0, 0)
        bottom.setSpacing(5)

        if summary.character_previews:
            max_thumbs = 6
            for img_str, color_key, char_name in summary.character_previews[:max_thumbs]:
                av = AvatarLabel(size=24, radius=5, parent=self)
                av.set_avatar(
                    image_path=Path(img_str) if img_str else None,
                    fallback_color=get_character_color(color_key),
                    fallback_char=char_name[:1] or "?",
                )
                av.setToolTip(char_name)
                bottom.addWidget(av)
            extra = len(summary.character_previews) - max_thumbs
            if extra > 0:
                more_lbl = QLabel(f"+{extra}", self)
                more_lbl.setStyleSheet(
                    f"background-color: {p.surface_hover}; color: {p.text_secondary}; "
                    f"border-radius: 5px; padding: 2px 5px; font-size: 10px; font-weight: 600;"
                )
                bottom.addWidget(more_lbl)
        else:
            no_img = QLabel(tr("project.no_images"), self)
            no_img.setStyleSheet(f"font-size: 10px; color: {p.text_muted};")
            bottom.addWidget(no_img)

        bottom.addStretch(1)
        meta = QLabel(
            tr("project.meta_line", blocks=summary.block_count, chars=summary.character_count),
            self,
        )
        meta.setStyleSheet(f"font-size: 10px; color: {p.text_muted};")
        bottom.addWidget(meta)

        root.addLayout(bottom)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if child not in (self.backups_btn, self.duplicate_btn, self.rename_btn, self.delete_btn):
                self.selected.emit(self.summary.id)
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def dispose(self) -> None:
        self.backups_btn.dispose()
        self.duplicate_btn.dispose()
        self.rename_btn.dispose()
        self.delete_btn.dispose()


class ProjectSwitcherPopup(PersistentOverlay):
    """Screenshot-safe in-window popup listing all scripts with previews & quick actions."""

    project_selected = Signal(str)
    new_project_requested = Signal()
    import_project_requested = Signal()
    backups_project_requested = Signal(str)
    duplicate_project_requested = Signal(str)
    rename_project_requested = Signal(str)
    delete_project_requested = Signal(str)

    POPUP_WIDTH = 390
    MAX_HEIGHT = 480

    def __init__(self, host_window: QWidget) -> None:
        super().__init__(host_window, anchor=None)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._cards: List[_ProjectPreviewCard] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 6, 8, 10)
        outer.setSpacing(0)

        self._surface = QFrame(self)
        self._surface.setObjectName("ProjectSwitcherPopup")
        self._surface.setFixedWidth(self.POPUP_WIDTH)

        lay = QVBoxLayout(self._surface)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)

        # Header
        header = QHBoxLayout()
        header.setContentsMargins(2, 0, 0, 2)
        header.setSpacing(6)
        self._title_lbl = QLabel(tr("project.switcher_title"), self._surface)
        self._title_lbl.setStyleSheet("font-size: 12px; font-weight: 700;")
        header.addWidget(self._title_lbl, 1)

        self._import_btn = QPushButton(tr("topbar.import_project"), self._surface)
        self._import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._import_btn.clicked.connect(self._on_import)
        header.addWidget(self._import_btn)

        self._new_btn = QPushButton(f"+ {tr('topbar.new_project')}", self._surface)
        self._new_btn.setObjectName("PrimaryButton")
        self._new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._new_btn.clicked.connect(self._on_new)
        header.addWidget(self._new_btn)

        lay.addLayout(header)

        self._scroll = QScrollArea(self._surface)
        self._scroll.setObjectName("TransparentScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._list_host = QWidget(self._scroll)
        self._list_host.setObjectName("TransparentHost")
        self._list_layout = QVBoxLayout(self._list_host)
        self._list_layout.setContentsMargins(0, 0, 2, 0)
        self._list_layout.setSpacing(6)
        self._scroll.setWidget(self._list_host)
        lay.addWidget(self._scroll, 1)

        outer.addWidget(self._surface)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        self._paint_soft_shadow(painter, self._surface, radius=float(theme_manager.scaled(12, 8)))
        painter.end()
        super().paintEvent(event)

    def _on_new(self) -> None:
        self.dismiss_tree()
        self.new_project_requested.emit()

    def _on_import(self) -> None:
        self.dismiss_tree()
        self.import_project_requested.emit()

    def _on_select(self, project_id: str) -> None:
        self.dismiss_tree()
        self.project_selected.emit(project_id)

    def _on_backups(self, project_id: str) -> None:
        self.dismiss_tree()
        self.backups_project_requested.emit(project_id)

    def _on_duplicate(self, project_id: str) -> None:
        self.dismiss_tree()
        self.duplicate_project_requested.emit(project_id)

    def _on_rename(self, project_id: str) -> None:
        self.dismiss_tree()
        self.rename_project_requested.emit(project_id)

    def _on_delete(self, project_id: str) -> None:
        self.dismiss_tree()
        self.delete_project_requested.emit(project_id)

    def toggle_for_anchor(
        self,
        projects: List[ProjectSummary],
        active_id: Optional[str],
        anchor: QWidget,
    ) -> None:
        if self.isVisible() and self._anchor_widget is anchor:
            self.dismiss_tree(from_anchor_click=True)
            return
        if PersistentOverlay.was_just_toggled_closed(anchor):
            return
        PersistentOverlay.close_all()
        self._host_window = anchor.window()
        if self.parentWidget() is not self._host_window:
            self.setParent(self._host_window)
        self.populate_and_show(projects, active_id, anchor)

    def populate_and_show(
        self,
        projects: List[ProjectSummary],
        active_id: Optional[str],
        anchor: QWidget,
    ) -> None:
        for card in self._cards:
            card.dispose()
            card.hide()
            self._list_layout.removeWidget(card)
            card.setParent(None)
            card.deleteLater()
        self._cards.clear()

        self._title_lbl.setText(tr("project.switcher_title"))
        self._import_btn.setText(tr("topbar.import_project"))
        self._new_btn.setText(f"+ {tr('topbar.new_project')}")
        self.update()

        for summary in projects:
            card = _ProjectPreviewCard(summary, is_active=(summary.id == active_id), parent=self._list_host)
            card.selected.connect(self._on_select)
            card.backups_clicked.connect(self._on_backups)
            card.duplicate_clicked.connect(self._on_duplicate)
            card.rename_clicked.connect(self._on_rename)
            card.delete_clicked.connect(self._on_delete)
            self._list_layout.addWidget(card)
            self._cards.append(card)

        self._list_layout.activate()
        self._list_host.adjustSize()
        cards_h = sum(c.sizeHint().height() for c in self._cards) + max(0, len(self._cards) - 1) * 6 + 8
        content_h = max(self._list_host.sizeHint().height(), cards_h) + 74
        target_h = max(160, min(self.MAX_HEIGHT, content_h))
        self._surface.setFixedHeight(target_h)
        self.adjustSize()
        self.position_near(anchor, prefer_above=False, offset_y=4)
