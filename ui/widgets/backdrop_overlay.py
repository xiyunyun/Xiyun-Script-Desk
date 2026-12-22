"""Lightweight frosted-glass backdrop overlay (Pillow Gaussian blur + soft scrim, zero QGraphicsEffect)."""

from __future__ import annotations

from typing import Optional

from PIL import Image, ImageFilter
from PySide6.QtCore import QEasingCurve, QVariantAnimation, Qt, Signal
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPixmap
from PySide6.QtWidgets import QWidget

from ui.theme import theme_manager


def _qimage_to_blurred_pixmap(qimg: QImage, max_width: int = 420, radius: float = 4.5) -> Optional[QPixmap]:
    if qimg.isNull() or qimg.width() <= 0 or qimg.height() <= 0:
        return None
    rgb = qimg.convertToFormat(QImage.Format.Format_RGB888)
    w, h = rgb.width(), rgb.height()
    bpl = rgb.bytesPerLine()
    raw = bytes(rgb.bits())
    pil = Image.frombytes("RGB", (w, h), raw, "raw", "RGB", bpl, 1)

    if w > max_width:
        nh = max(1, int(round(h * (max_width / float(w)))))
        pil = pil.resize((max_width, nh), Image.Resampling.BILINEAR)

    blurred = pil.filter(ImageFilter.GaussianBlur(radius=radius))
    bw, bh = blurred.size
    data = blurred.tobytes("raw", "RGB")
    out_qimg = QImage(data, bw, bh, bw * 3, QImage.Format.Format_RGB888).copy()
    return QPixmap.fromImage(out_qimg)


class WindowBackdropOverlay(QWidget):
    """Modal-feeling frosted-glass blur + dim scrim over MainWindow while Composition Desk is open."""

    clicked = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._blurred_pm: Optional[QPixmap] = None
        self._opacity = 0.0
        self._active = False

        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.hide()

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim_value)
        self._anim.finished.connect(self._on_anim_finished)

    def is_active(self) -> bool:
        return self._active

    def sync_geometry(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        self.setGeometry(parent.rect())
        if self.isVisible():
            self.raise_()

    def capture_from_parent(self) -> None:
        parent = self.parentWidget()
        if parent is None or parent.width() <= 0 or parent.height() <= 0:
            return
        was_visible = self.isVisible()
        if was_visible:
            self.hide()
        pm = parent.grab()
        if was_visible:
            self.show()
            self.raise_()
        if not pm.isNull():
            self._blurred_pm = _qimage_to_blurred_pixmap(pm.toImage(), max_width=420, radius=4.5)

    def refresh_snapshot(self) -> None:
        if not self._active:
            return
        self.sync_geometry()
        self.capture_from_parent()
        self.update()

    def set_active(self, active: bool) -> None:
        target_active = bool(active)
        if target_active == self._active and (
            (target_active and self.isVisible()) or (not target_active and not self.isVisible())
        ):
            return
        self._active = target_active
        self._anim.stop()
        if target_active:
            self.sync_geometry()
            self.capture_from_parent()
            self.show()
            self.raise_()
            self._anim.setStartValue(self._opacity)
            self._anim.setEndValue(1.0)
            self._anim.start()
        else:
            if not self.isVisible():
                self._opacity = 0.0
                return
            self._anim.setStartValue(self._opacity)
            self._anim.setEndValue(0.0)
            self._anim.start()

    def _on_anim_value(self, value) -> None:
        self._opacity = max(0.0, min(1.0, float(value)))
        self.update()

    def _on_anim_finished(self) -> None:
        if not self._active and self._opacity <= 0.01:
            self._opacity = 0.0
            self.hide()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        event.accept()
        self.clicked.emit()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        if self._opacity <= 0.005:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.setOpacity(self._opacity)
        if self._blurred_pm is not None and not self._blurred_pm.isNull():
            painter.drawPixmap(self.rect(), self._blurred_pm)
        scrim = QColor(5, 7, 12, 120) if theme_manager.theme == "dark" else QColor(20, 24, 34, 58)
        painter.fillRect(self.rect(), scrim)
        painter.end()
