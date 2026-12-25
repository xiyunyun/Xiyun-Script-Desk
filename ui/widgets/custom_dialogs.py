"""Unified frameless styled dialogs matching XiyunScriptDesk's warm-paper / soft-dark aesthetic."""

from __future__ import annotations

from typing import List, Optional, Tuple

from PySide6.QtCore import QEvent, QPoint, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPainter
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.i18n import tr
from ui.icons import get_icon
from ui.theme import theme_manager


class BaseStyledDialog(QDialog):
    """Frameless rounded dialog with draggable header, crisp close button, and soft shadow."""

    def __init__(self, title: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._drag_offset: Optional[QPoint] = None
        self._close_hovered = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(0)

        self.surface = QFrame(self)
        self.surface.setObjectName("DialogSurface")

        surface_layout = QVBoxLayout(self.surface)
        surface_layout.setContentsMargins(0, 0, 0, 0)
        surface_layout.setSpacing(0)

        # Integrated draggable header
        self._header = QFrame(self.surface)
        self._header.setObjectName("DialogHeader")
        header_layout = QHBoxLayout(self._header)
        header_layout.setContentsMargins(16, 10, 8, 8)
        header_layout.setSpacing(8)

        self._title_label = QLabel(title, self._header)
        self._title_label.setObjectName("DialogTitle")
        header_layout.addWidget(self._title_label, 1)

        self._close_btn = QToolButton(self._header)
        self._close_btn.setObjectName("DialogCloseBtn")
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.setIconSize(QSize(13, 13))
        self._close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._close_btn.clicked.connect(self.reject)
        header_layout.addWidget(self._close_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        # Install event filters only after all referenced child attributes exist
        self._header.installEventFilter(self)
        self._title_label.installEventFilter(self)
        self._close_btn.installEventFilter(self)

        surface_layout.addWidget(self._header)

        # Content body layout for subclasses (styled via #DialogBody in theme QSS, NOT inline!)
        self._body_widget = QWidget(self.surface)
        self._body_widget.setObjectName("DialogBody")
        self.content_layout = QVBoxLayout(self._body_widget)
        self.content_layout.setContentsMargins(16, 8, 16, 16)
        self.content_layout.setSpacing(10)
        surface_layout.addWidget(self._body_widget, 1)

        outer.addWidget(self.surface)

        self._refresh_chrome_theme()
        theme_manager.theme_changed.connect(self._refresh_chrome_theme)

    def setWindowTitle(self, title: str) -> None:  # type: ignore[override]
        super().setWindowTitle(title)
        if hasattr(self, "_title_label"):
            self._title_label.setText(title)

    def _sync_close_icon(self, hovered: bool = False) -> None:
        try:
            self._close_hovered = bool(hovered)
            close_color = "#FFFFFF" if self._close_hovered else theme_manager.palette.text_secondary
            self._close_btn.setIcon(get_icon("win_close", close_color, 13, self))
        except RuntimeError:
            pass

    def paintEvent(self, event) -> None:  # type: ignore[override]
        # Lightweight multi-layer rounded drop shadow (avoids CPU QGraphicsDropShadowEffect blur lag)
        geo = self.surface.geometry()
        if geo.isValid():
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(Qt.PenStyle.NoPen)
            is_dark = theme_manager.theme == "dark"
            base_rect = QRectF(geo)
            layers = (
                (10.0, 4.0, 12 if is_dark else 7),
                (7.5, 3.0, 18 if is_dark else 10),
                (5.0, 2.0, 24 if is_dark else 13),
                (3.0, 1.5, 32 if is_dark else 16),
                (1.5, 1.0, 42 if is_dark else 20),
            )
            radius = float(theme_manager.scaled(12, 8))
            for pad, dy, alpha in layers:
                r = base_rect.adjusted(-pad, -pad + dy, pad, pad + dy)
                painter.setBrush(QColor(0, 0, 0, alpha))
                painter.drawRoundedRect(r, radius + pad * 0.5, radius + pad * 0.5)
            painter.end()
        super().paintEvent(event)

    def _refresh_chrome_theme(self, *_: object) -> None:
        try:
            hovered = self.isVisible() and self._close_btn.underMouse()
            self._sync_close_icon(hovered)
            self.update()
        except RuntimeError:
            pass

    def showEvent(self, event) -> None:  # type: ignore[override]
        self._sync_close_icon(False)
        super().showEvent(event)

    def hideEvent(self, event) -> None:  # type: ignore[override]
        self._sync_close_icon(False)
        super().hideEvent(event)

    def eventFilter(self, watched, event) -> bool:  # type: ignore[override]
        etype = event.type()
        if watched is self._close_btn:
            if etype == QEvent.Type.Enter:
                self._sync_close_icon(True)
            elif etype in (QEvent.Type.Leave, QEvent.Type.HoverLeave):
                self._sync_close_icon(False)
        elif watched in (self._header, self._title_label):
            if etype == QEvent.Type.MouseButtonPress and isinstance(event, QMouseEvent):
                if event.button() == Qt.MouseButton.LeftButton:
                    self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                    return True
            elif etype == QEvent.Type.MouseMove and isinstance(event, QMouseEvent):
                if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
                    self.move(event.globalPosition().toPoint() - self._drag_offset)
                    return True
            elif etype == QEvent.Type.MouseButtonRelease:
                self._drag_offset = None
                return True
        return super().eventFilter(watched, event)

    def done(self, result: int) -> None:  # type: ignore[override]
        from ui.widgets.persistent_popup import PersistentOverlay

        PersistentOverlay.close_all()
        try:
            theme_manager.theme_changed.disconnect(self._refresh_chrome_theme)
        except (RuntimeError, TypeError):
            pass
        super().done(result)


class StyledInputDialog(BaseStyledDialog):
    """Frameless single-line text input dialog with localized buttons."""

    def __init__(
        self,
        title: str,
        label: str,
        text: str = "",
        placeholder: str = "",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(title, parent)
        self.setMinimumWidth(400)

        msg = QLabel(label, self._body_widget)
        msg.setStyleSheet("font-size: 13px;")
        self.content_layout.addWidget(msg)

        self.input_edit = QLineEdit(self._body_widget)
        self.input_edit.setText(text)
        if placeholder:
            self.input_edit.setPlaceholderText(placeholder)
        self.input_edit.selectAll()
        self.input_edit.returnPressed.connect(self.accept)
        self.content_layout.addWidget(self.input_edit)

        self.content_layout.addSpacing(4)
        footer = QHBoxLayout()
        footer.setSpacing(8)
        footer.addStretch(1)

        cancel_btn = QPushButton(tr("common.cancel"), self._body_widget)
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        footer.addWidget(cancel_btn)

        ok_btn = QPushButton(tr("common.ok"), self._body_widget)
        ok_btn.setObjectName("PrimaryButton")
        ok_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ok_btn.clicked.connect(self.accept)
        footer.addWidget(ok_btn)

        self.content_layout.addLayout(footer)
        self.input_edit.setFocus()

    @staticmethod
    def get_text(
        parent: Optional[QWidget],
        title: str,
        label: str,
        text: str = "",
        placeholder: str = "",
    ) -> Tuple[str, bool]:
        dlg = StyledInputDialog(title, label, text=text, placeholder=placeholder, parent=parent)
        ok = dlg.exec() == QDialog.DialogCode.Accepted
        return (dlg.input_edit.text(), ok)


class StyledMessageDialog(BaseStyledDialog):
    """Frameless info / warning / confirm dialog replacing raw QMessageBox."""

    def __init__(
        self,
        title: str,
        body: str,
        confirm_text: Optional[str] = None,
        cancel_text: Optional[str] = None,
        danger: bool = False,
        show_cancel: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(title, parent)
        self.setMinimumWidth(380)
        self.setMaximumWidth(520)

        body_lbl = QLabel(body, self._body_widget)
        body_lbl.setWordWrap(True)
        body_lbl.setStyleSheet("font-size: 13px; line-height: 1.5;")
        self.content_layout.addWidget(body_lbl)

        self.content_layout.addSpacing(6)
        footer = QHBoxLayout()
        footer.setSpacing(8)
        footer.addStretch(1)

        if show_cancel:
            c_btn = QPushButton(cancel_text or tr("common.cancel"), self._body_widget)
            c_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            c_btn.clicked.connect(self.reject)
            footer.addWidget(c_btn)

        ok_btn = QPushButton(confirm_text or tr("common.ok"), self._body_widget)
        ok_btn.setObjectName("DangerButton" if danger else "PrimaryButton")
        ok_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ok_btn.setDefault(True)
        ok_btn.clicked.connect(self.accept)
        footer.addWidget(ok_btn)

        self.content_layout.addLayout(footer)

    @staticmethod
    def confirm(
        parent: Optional[QWidget],
        title: str,
        body: str,
        confirm_text: Optional[str] = None,
        cancel_text: Optional[str] = None,
        danger: bool = False,
    ) -> bool:
        dlg = StyledMessageDialog(
            title=title,
            body=body,
            confirm_text=confirm_text,
            cancel_text=cancel_text,
            danger=danger,
            show_cancel=True,
            parent=parent,
        )
        return dlg.exec() == QDialog.DialogCode.Accepted

    @staticmethod
    def info(parent: Optional[QWidget], title: str, body: str) -> None:
        StyledMessageDialog(title=title, body=body, show_cancel=False, parent=parent).exec()

    @staticmethod
    def warning(parent: Optional[QWidget], title: str, body: str) -> None:
        StyledMessageDialog(title=title, body=body, show_cancel=False, parent=parent).exec()


class StyledChoiceDialog(BaseStyledDialog):
    """Frameless multi-choice dialog for storage migration and unwritable warnings."""

    def __init__(
        self,
        title: str,
        body: str,
        options: List[Tuple[str, str, str]],  # (choice_id, label, role: primary|danger|normal)
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(title, parent)
        self.setMinimumWidth(420)
        self.setMaximumWidth(560)
        self.selected_choice: Optional[str] = None

        body_lbl = QLabel(body, self._body_widget)
        body_lbl.setWordWrap(True)
        body_lbl.setStyleSheet("font-size: 13px; line-height: 1.5;")
        self.content_layout.addWidget(body_lbl)

        self.content_layout.addSpacing(8)
        btn_col = QVBoxLayout()
        btn_col.setSpacing(6)
        for choice_id, label, role in options:
            btn = QPushButton(label, self._body_widget)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if role == "primary":
                btn.setObjectName("PrimaryButton")
            elif role == "danger":
                btn.setObjectName("DangerButton")
            btn.clicked.connect(lambda _checked=False, cid=choice_id: self._pick(cid))
            btn_col.addWidget(btn)
        self.content_layout.addLayout(btn_col)

    def _pick(self, choice_id: str) -> None:
        self.selected_choice = choice_id
        self.accept()

    @staticmethod
    def choose(
        parent: Optional[QWidget],
        title: str,
        body: str,
        options: List[Tuple[str, str, str]],
    ) -> Optional[str]:
        dlg = StyledChoiceDialog(title, body, options, parent=parent)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            return dlg.selected_choice
        return None


class _DupOptionCard(QFrame):
    """Selectable copy-mode card used inside DuplicateProjectDialog."""

    def __init__(
        self,
        title: str,
        desc: str,
        on_pick,
        selected: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("DupOptionCard")
        self.setProperty("selected", "true" if selected else "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._on_pick = on_pick

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(10)

        self._check_lbl = QLabel(self)
        self._check_lbl.setFixedSize(theme_manager.scaled(18, 15), theme_manager.scaled(18, 15))
        self._check_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._check_lbl, 0, Qt.AlignmentFlag.AlignTop)

        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        p = theme_manager.palette
        self._title_lbl = QLabel(title, self)
        self._title_lbl.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {p.text_primary};")
        self._title_lbl.setWordWrap(True)
        col.addWidget(self._title_lbl)

        self._desc_lbl = QLabel(desc, self)
        self._desc_lbl.setStyleSheet(f"font-size: 11.5px; color: {p.text_secondary};")
        self._desc_lbl.setWordWrap(True)
        col.addWidget(self._desc_lbl)
        lay.addLayout(col, 1)

        self.set_selected(selected)

    def set_selected(self, selected: bool) -> None:
        val = "true" if selected else "false"
        if self.property("selected") != val:
            self.setProperty("selected", val)
            self.style().unpolish(self)
            self.style().polish(self)
        p = theme_manager.palette
        ic_sz = theme_manager.scaled(13, 11)
        if selected:
            self._title_lbl.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {p.accent};")
            self._check_lbl.setStyleSheet(
                f"background-color: {p.accent}; border-radius: {theme_manager.scaled(9, 7)}px; border: none;"
            )
            self._check_lbl.setPixmap(get_icon("check", "#FFFFFF", ic_sz, self).pixmap(QSize(ic_sz, ic_sz)))
        else:
            self._title_lbl.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {p.text_primary};")
            self._check_lbl.setStyleSheet(
                f"background-color: transparent; border: 1.5px solid {p.divider}; border-radius: {theme_manager.scaled(9, 7)}px;"
            )
            self._check_lbl.clear()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._on_pick()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class DuplicateProjectDialog(BaseStyledDialog):
    """Frameless dialog letting user duplicate a full script or copy cast/assets into a blank script."""

    def __init__(
        self,
        source_title: str,
        char_count: int,
        block_count: int,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(tr("project.duplicate_title"), parent)
        self.setMinimumWidth(460)
        self.setMaximumWidth(540)
        self.include_script_blocks: bool = True

        name_lbl = QLabel(tr("project.duplicate_name_label"), self._body_widget)
        name_lbl.setStyleSheet("font-size: 12.5px; font-weight: 600;")
        self.content_layout.addWidget(name_lbl)

        self.name_edit = QLineEdit(self._body_widget)
        self.name_edit.setText(f"{source_title}{tr('project.duplicate_default_suffix')}")
        self.name_edit.selectAll()
        self.name_edit.textChanged.connect(self._sync_ok_state)
        self.name_edit.returnPressed.connect(self._on_confirm)
        self.content_layout.addWidget(self.name_edit)

        self.content_layout.addSpacing(6)
        mode_lbl = QLabel(tr("project.duplicate_mode_label"), self._body_widget)
        mode_lbl.setStyleSheet("font-size: 12.5px; font-weight: 600;")
        self.content_layout.addWidget(mode_lbl)

        self._full_card = _DupOptionCard(
            tr("project.duplicate_mode_full"),
            tr("project.duplicate_mode_full_desc", chars=char_count, blocks=block_count),
            on_pick=lambda: self._select_mode(True),
            selected=True,
            parent=self._body_widget,
        )
        self._assets_card = _DupOptionCard(
            tr("project.duplicate_mode_assets"),
            tr("project.duplicate_mode_assets_desc", chars=char_count),
            on_pick=lambda: self._select_mode(False),
            selected=False,
            parent=self._body_widget,
        )
        self.content_layout.addWidget(self._full_card)
        self.content_layout.addWidget(self._assets_card)

        self.content_layout.addSpacing(8)
        footer = QHBoxLayout()
        footer.setSpacing(8)
        footer.addStretch(1)

        cancel_btn = QPushButton(tr("common.cancel"), self._body_widget)
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        footer.addWidget(cancel_btn)

        self._ok_btn = QPushButton(tr("project.duplicate_confirm"), self._body_widget)
        self._ok_btn.setObjectName("PrimaryButton")
        self._ok_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._ok_btn.setDefault(True)
        self._ok_btn.clicked.connect(self._on_confirm)
        footer.addWidget(self._ok_btn)

        self.content_layout.addLayout(footer)
        self.name_edit.setFocus()
        self._sync_ok_state()

    def _select_mode(self, include_blocks: bool) -> None:
        self.include_script_blocks = bool(include_blocks)
        self._full_card.set_selected(self.include_script_blocks)
        self._assets_card.set_selected(not self.include_script_blocks)

    def _sync_ok_state(self) -> None:
        self._ok_btn.setEnabled(bool(self.name_edit.text().strip()))

    def _on_confirm(self) -> None:
        if not self.name_edit.text().strip():
            return
        self.accept()

    @staticmethod
    def prompt(
        parent: Optional[QWidget],
        source_title: str,
        char_count: int,
        block_count: int,
    ) -> Optional[Tuple[str, bool]]:
        dlg = DuplicateProjectDialog(source_title, char_count, block_count, parent=parent)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            return (dlg.name_edit.text().strip(), dlg.include_script_blocks)
        return None
