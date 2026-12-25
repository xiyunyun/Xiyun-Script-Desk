"""Blender-style compact drag-to-scrub / click-to-type numeric pill widget."""

from __future__ import annotations

import re
from typing import Callable, Optional

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QKeyEvent, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import QFrame, QLineEdit, QSizePolicy, QWidget

from ui.theme import theme_manager

_UNIT_STRIP_RE = re.compile(r"[^\d.\-+]+$")


class ScrubNumberField(QFrame):
    """Hold-and-drag horizontally to scrub, single-click to type exact value, right-click to reset."""

    value_changed = Signal(float)
    interaction_started = Signal()
    interaction_finished = Signal()

    def __init__(
        self,
        label: str,
        lo: float,
        hi: float,
        value: float = 0.0,
        step: float = 0.05,
        sensitivity: float = 0.02,
        unit: str = "",
        decimals: int = 2,
        signed: bool = False,
        default_value: Optional[float] = None,
        fmt: Optional[Callable[[float], str]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._label = label
        self._lo = float(lo)
        self._hi = float(hi)
        self._value = max(self._lo, min(self._hi, float(value)))
        self._step = float(step)
        self._sensitivity = float(sensitivity)
        self._unit = unit
        self._decimals = int(decimals)
        self._signed = bool(signed)
        self._default_value = default_value
        self._fmt = fmt

        self._hovered = False
        self._pressing = False
        self._dragging = False
        self._press_x = 0.0
        self._drag_start_val = self._value

        self._edit = QLineEdit(self)
        self._edit.setObjectName("CompScrubEdit")
        self._edit.hide()
        self._edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._edit.installEventFilter(self)
        self._edit.returnPressed.connect(self._commit_edit)

        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(0)
        self.apply_scale()

    def apply_scale(self) -> None:
        h = theme_manager.scaled(24, 21)
        self.setFixedHeight(h)
        self._edit.setGeometry(1, 1, max(10, self.width() - 2), max(10, h - 2))
        self.update()

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        if self._edit.isVisible():
            self._edit.setGeometry(1, 1, max(10, self.width() - 2), max(10, self.height() - 2))

    def set_label(self, label: str) -> None:
        self._label = label
        self.update()

    def value(self) -> float:
        return self._value

    def set_value(self, val: float, emit: bool = False) -> None:
        clamped = max(self._lo, min(self._hi, float(val)))
        self._value = clamped
        self.update()
        if emit:
            self.value_changed.emit(clamped)

    def _format_value(self, val: float) -> str:
        if self._fmt is not None:
            return self._fmt(val)
        if self._decimals <= 0:
            s = f"{int(round(val)):+d}" if self._signed else f"{int(round(val))}"
        else:
            s = f"{val:+.{self._decimals}f}" if self._signed else f"{val:.{self._decimals}f}"
        return f"{s}{self._unit}"

    def _open_edit(self) -> None:
        if self._decimals <= 0:
            raw = str(int(round(self._value)))
        else:
            raw = f"{self._value:.{self._decimals}f}"
        self._edit.setText(raw)
        self._edit.setGeometry(1, 1, max(10, self.width() - 2), max(10, self.height() - 2))
        self._edit.show()
        self._edit.setFocus(Qt.FocusReason.MouseFocusReason)
        self._edit.selectAll()

    def _commit_edit(self) -> None:
        if not self._edit.isVisible():
            return
        txt = self._edit.text().strip()
        txt = _UNIT_STRIP_RE.sub("", txt).strip()
        self._edit.hide()
        if not txt:
            self.update()
            return
        try:
            parsed = float(txt)
        except ValueError:
            self.update()
            return
        clamped = max(self._lo, min(self._hi, parsed))
        if abs(clamped - self._value) > 1e-6:
            self.interaction_started.emit()
            self._value = clamped
            self.value_changed.emit(clamped)
            self.interaction_finished.emit()
        self.update()

    def _cancel_edit(self) -> None:
        if self._edit.isVisible():
            self._edit.hide()
            self.update()

    def eventFilter(self, watched, event) -> bool:  # type: ignore[override]
        if watched is self._edit:
            etype = event.type()
            if etype == QEvent.Type.KeyPress and isinstance(event, QKeyEvent):
                if event.key() == Qt.Key.Key_Escape:
                    self._cancel_edit()
                    return True
            elif etype == QEvent.Type.FocusOut:
                self._commit_edit()
                return False
        return super().eventFilter(watched, event)

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if self._edit.isVisible():
            return
        if event.button() == Qt.MouseButton.RightButton:
            if self._default_value is not None:
                clamped = max(self._lo, min(self._hi, float(self._default_value)))
                if abs(clamped - self._value) > 1e-6:
                    self.interaction_started.emit()
                    self.set_value(clamped, emit=True)
                    self.interaction_finished.emit()
                event.accept()
                return
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressing = True
            self._dragging = False
            self._press_x = float(event.globalPosition().x())
            self._drag_start_val = self._value
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if not self._pressing:
            super().mouseMoveEvent(event)
            return
        dx = float(event.globalPosition().x()) - self._press_x
        if not self._dragging and abs(dx) > 3.0:
            self._dragging = True
            self.interaction_started.emit()
        if self._dragging:
            mods = event.modifiers()
            sens = self._sensitivity
            if mods & Qt.KeyboardModifier.ShiftModifier:
                sens *= 0.15
            new_val = self._drag_start_val + dx * sens
            if mods & Qt.KeyboardModifier.ControlModifier and self._step > 0:
                new_val = round(new_val / self._step) * self._step
            clamped = max(self._lo, min(self._hi, new_val))
            if self._decimals <= 0:
                clamped = round(clamped)
            else:
                clamped = round(clamped, self._decimals + 1)
            if abs(clamped - self._value) > 1e-6:
                self._value = clamped
                self.value_changed.emit(clamped)
            self.update()
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if self._pressing and event.button() == Qt.MouseButton.LeftButton:
            was_drag = self._dragging
            self._pressing = False
            self._dragging = False
            if not was_drag:
                self._open_edit()
            else:
                self.interaction_finished.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        if self._edit.isVisible():
            return
        p = theme_manager.palette
        is_dark = (theme_manager.theme == "dark")
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        rad = min(6.0, h * 0.25)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        bg = QColor("#2A2F38" if is_dark else "#F4F2EC")
        if self._hovered or self._dragging:
            bg = QColor("#323844" if is_dark else "#ECE9E0")
        border = QColor(p.comp_tag_text if (self._dragging or self._hovered) else p.divider)
        painter.setPen(QPen(border, 1.1 if self._dragging else 0.9))
        painter.setBrush(bg)
        painter.drawRoundedRect(rect, rad, rad)

        # Subtle Blender-style horizontal fill bar showing relative position in [lo, hi]
        span = self._hi - self._lo
        if span > 1e-6:
            frac = max(0.0, min(1.0, (self._value - self._lo) / span))
            fill_w = max(0.0, (w - 3.0) * frac)
            if fill_w > 1.5:
                fill_col = QColor(p.comp_tag_text)
                fill_col.setAlpha(46 if is_dark else 34)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(fill_col)
                painter.drawRoundedRect(QRectF(1.5, 1.5, fill_w, h - 3.0), max(2.0, rad - 1.0), max(2.0, rad - 1.0))

        font_px = max(9.5, min(11.5, 10.5 * theme_manager.scale))
        f = QFont()
        f.setFamilies(["Microsoft YaHei UI", "Yu Gothic UI", "Segoe UI"])
        f.setPixelSize(int(round(font_px)))
        f.setWeight(QFont.Weight.DemiBold)
        painter.setFont(f)

        pad = max(5.0, 6.0 * theme_manager.scale)
        val_txt = self._format_value(self._value)
        fm = painter.fontMetrics()
        val_w = fm.horizontalAdvance(val_txt)

        if self._label:
            lbl_rect = QRectF(pad, 0.0, max(12.0, w - val_w - pad * 2.5), h)
            painter.setPen(QColor(p.text_secondary))
            painter.drawText(
                lbl_rect,
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                fm.elidedText(self._label, Qt.TextElideMode.ElideRight, int(lbl_rect.width())),
            )
            val_rect = QRectF(w - val_w - pad - 2.0, 0.0, val_w + 2.0, h)
            painter.setPen(QColor(p.text_primary))
            painter.drawText(val_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, val_txt)
        else:
            painter.setPen(QColor(p.text_primary))
            painter.drawText(QRectF(0.0, 0.0, w, h), Qt.AlignmentFlag.AlignCenter, val_txt)

        painter.end()
