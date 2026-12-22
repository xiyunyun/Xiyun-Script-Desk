"""Unified frameless styled dialogs matching XiyunScriptDesk's warm-paper / soft-dark aesthetic."""

from __future__ import annotations

from typing import List, Optional, Tuple

from PySide6.QtCore import QEvent, QPoint, QSize, Qt
from PySide6.QtGui import QColor, QMouseEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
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

        shadow = QGraphicsDropShadowEffect(self.surface)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 56 if theme_manager.theme == "light" else 130))
        self.surface.setGraphicsEffect(shadow)
        self._shadow = shadow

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

    def _refresh_chrome_theme(self, *_: object) -> None:
        try:
            hovered = self.isVisible() and self._close_btn.underMouse()
            self._sync_close_icon(hovered)
            self._shadow.setColor(QColor(0, 0, 0, 56 if theme_manager.theme == "light" else 130))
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
