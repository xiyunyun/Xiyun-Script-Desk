"""Frameless High-DPI original image lightbox viewer for imported character/asset images."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Callable, List, Optional

from PySide6.QtCore import QMimeData, QPointF, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QImage,
    QImageReader,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizeGrip,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.i18n import tr
from core.models import CharacterAsset
from ui.icons import get_icon
from ui.theme import theme_manager
from ui.widgets.custom_dialogs import BaseStyledDialog


def _load_preview_image(image_path: Optional[Path]) -> Optional[QImage]:
    if image_path is None or not image_path.is_file():
        return None
    reader = QImageReader(str(image_path))
    reader.setAutoTransform(True)
    img = reader.read()
    if img.isNull():
        return None
    return img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)


def copy_image_to_clipboard(
    image: Optional[QImage],
    file_path: Optional[Path] = None,
) -> bool:
    """Copy a full-resolution image (and local file URL when available) to system clipboard."""
    img = image
    if (img is None or img.isNull()) and file_path is not None:
        img = _load_preview_image(file_path)
    if (img is None or img.isNull()) and (file_path is None or not file_path.is_file()):
        return False
    clipboard = QApplication.clipboard()
    if clipboard is None:
        return False
    mime = QMimeData()
    if img is not None and not img.isNull():
        mime.setImageData(img)
    if file_path is not None and file_path.is_file():
        mime.setUrls([QUrl.fromLocalFile(str(file_path.resolve()))])
    clipboard.setMimeData(mime)
    return True


def _format_file_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    kb = num_bytes / 1024.0
    if kb < 1024.0:
        return f"{kb:.0f} KB" if kb >= 100 else f"{kb:.1f} KB"
    mb = kb / 1024.0
    return f"{mb:.2f} MB" if mb < 10 else f"{mb:.1f} MB"


class _AssetImageCanvas(QWidget):
    """Zoomable, pannable High-DPI image stage with subtle alpha checkerboard."""

    zoom_changed = Signal(float, bool)  # (scale_ratio, is_fit)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._image: Optional[QImage] = None
        self._has_alpha: bool = False
        self._fit_mode: bool = True
        self._scale: float = 1.0
        self._offset_x: float = 0.0
        self._offset_y: float = 0.0
        self._dragging: bool = False
        self._last_pos = QPointF()
        self._empty_text: str = ""

        self.setMouseTracking(True)
        self.setMinimumSize(460, 320)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_empty_text(self, text: str) -> None:
        self._empty_text = text
        self.update()

    def set_image(self, image: Optional[QImage]) -> None:
        self._image = image
        self._has_alpha = bool(image is not None and not image.isNull() and image.hasAlphaChannel())
        self._dragging = False
        self.reset_fit()

    def has_image(self) -> bool:
        return self._image is not None and not self._image.isNull()

    def _fit_scale(self) -> float:
        if not self.has_image():
            return 1.0
        assert self._image is not None
        avail_w = max(40.0, float(self.width()) - 24.0)
        avail_h = max(40.0, float(self.height()) - 24.0)
        iw = max(1.0, float(self._image.width()))
        ih = max(1.0, float(self._image.height()))
        # Fit inside viewport without needlessly blowing up tiny icons beyond 100% by default
        return min(1.0, avail_w / iw, avail_h / ih) if (iw <= avail_w and ih <= avail_h) else min(avail_w / iw, avail_h / ih)

    def _min_scale(self) -> float:
        return min(0.1, self._fit_scale() * 0.25)

    def _max_scale(self) -> float:
        return max(8.0, self._fit_scale() * 8.0)

    def _clamp_pan(self) -> None:
        if not self.has_image():
            self._offset_x = 0.0
            self._offset_y = 0.0
            return
        assert self._image is not None
        draw_w = self._image.width() * self._scale
        draw_h = self._image.height() * self._scale
        max_dx = max(0.0, (draw_w - self.width() + 24.0) * 0.5)
        max_dy = max(0.0, (draw_h - self.height() + 24.0) * 0.5)
        self._offset_x = max(-max_dx, min(max_dx, self._offset_x))
        self._offset_y = max(-max_dy, min(max_dy, self._offset_y))

    def _can_pan(self) -> bool:
        if not self.has_image():
            return False
        assert self._image is not None
        return (
            self._image.width() * self._scale > self.width() - 20
            or self._image.height() * self._scale > self.height() - 20
        )

    def _sync_cursor(self) -> None:
        if self._dragging:
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        elif self._can_pan():
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def reset_fit(self) -> None:
        self._fit_mode = True
        self._scale = self._fit_scale()
        self._offset_x = 0.0
        self._offset_y = 0.0
        self._sync_cursor()
        self.update()
        self.zoom_changed.emit(self._scale, True)

    def step_zoom(self, factor: float, anchor: Optional[QPointF] = None) -> None:
        if not self.has_image():
            return
        old_scale = max(1e-4, self._scale)
        new_scale = max(self._min_scale(), min(self._max_scale(), old_scale * factor))
        if abs(new_scale - old_scale) < 1e-5:
            return
        cx = self.width() * 0.5
        cy = self.height() * 0.5
        ax = float(anchor.x()) if anchor is not None else cx
        ay = float(anchor.y()) if anchor is not None else cy
        # Keep image point under anchor stationary
        img_dx = (ax - (cx + self._offset_x)) / old_scale
        img_dy = (ay - (cy + self._offset_y)) / old_scale
        self._fit_mode = False
        self._scale = new_scale
        self._offset_x = ax - cx - img_dx * new_scale
        self._offset_y = ay - cy - img_dy * new_scale
        self._clamp_pan()
        self._sync_cursor()
        self.update()
        self.zoom_changed.emit(self._scale, False)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        if self._fit_mode:
            self._scale = self._fit_scale()
            self._offset_x = 0.0
            self._offset_y = 0.0
            self.zoom_changed.emit(self._scale, True)
        else:
            self._clamp_pan()
        self._sync_cursor()

    def wheelEvent(self, event: QWheelEvent) -> None:  # type: ignore[override]
        delta_y = event.angleDelta().y()
        if delta_y == 0 or not self.has_image():
            super().wheelEvent(event)
            return
        factor = 1.18 ** (delta_y / 120.0)
        self.step_zoom(factor, anchor=event.position())
        event.accept()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self._can_pan():
            self._dragging = True
            self._last_pos = event.position()
            self._sync_cursor()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if self._dragging:
            pos = event.position()
            self._offset_x += float(pos.x() - self._last_pos.x())
            self._offset_y += float(pos.y() - self._last_pos.y())
            self._last_pos = pos
            self._clamp_pan()
            self.update()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if self._dragging and event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            self._sync_cursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self.has_image():
            if self._fit_mode:
                fit = self._fit_scale()
                target = 1.0 if fit < 0.92 else min(2.0, fit * 2.0)
                self.step_zoom(target / max(1e-4, self._scale), anchor=event.position())
            else:
                self.reset_fit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        is_dark = theme_manager.theme == "dark"
        p = theme_manager.palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        outer_rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        bg = QColor("#15181E" if is_dark else "#ECEAE4")
        border = QColor(255, 255, 255, 24) if is_dark else QColor(31, 35, 41, 28)
        painter.setPen(QPen(border, 1.0))
        painter.setBrush(bg)
        painter.drawRoundedRect(outer_rect, 10.0, 10.0)

        clip_path = QPainterPath()
        clip_path.addRoundedRect(QRectF(2.0, 2.0, self.width() - 4.0, self.height() - 4.0), 8.5, 8.5)
        painter.setClipPath(clip_path)

        if not self.has_image():
            painter.setPen(QColor(p.text_muted))
            painter.drawText(outer_rect, Qt.AlignmentFlag.AlignCenter, self._empty_text)
            painter.end()
            return

        assert self._image is not None
        draw_w = self._image.width() * self._scale
        draw_h = self._image.height() * self._scale
        x0 = (self.width() - draw_w) * 0.5 + self._offset_x
        y0 = (self.height() - draw_h) * 0.5 + self._offset_y
        target_rect = QRectF(x0, y0, draw_w, draw_h)

        # Subtle transparency checkerboard strictly behind images with an alpha channel
        if self._has_alpha:
            painter.save()
            painter.setClipRect(target_rect.intersected(QRectF(2.0, 2.0, self.width() - 4.0, self.height() - 4.0)))
            tile = 10.0
            c1 = QColor("#232730" if is_dark else "#F8F8F6")
            c2 = QColor("#1C2028" if is_dark else "#E3E1DA")
            painter.fillRect(target_rect, c1)
            start_x = int(max(0.0, target_rect.left()) // tile) * tile
            start_y = int(max(0.0, target_rect.top()) // tile) * tile
            end_x = min(float(self.width()), target_rect.right())
            end_y = min(float(self.height()), target_rect.bottom())
            y = start_y
            while y < end_y:
                x = start_x
                row_idx = int(round(y / tile))
                while x < end_x:
                    col_idx = int(round(x / tile))
                    if (row_idx + col_idx) % 2 == 1:
                        painter.fillRect(QRectF(x, y, tile, tile), c2)
                    x += tile
                y += tile
            painter.restore()

        painter.drawImage(target_rect, self._image)
        painter.end()


class AssetImagePreviewDialog(BaseStyledDialog):
    """Lightbox modal to view original full-resolution character/reference images."""

    edit_avatar_requested = Signal(str)  # char_id

    def __init__(
        self,
        characters: List[CharacterAsset],
        initial_index: int,
        resolve_source_image_path: Callable[[CharacterAsset], Optional[Path]],
        resolve_fallback_image_path: Callable[[CharacterAsset], Optional[Path]],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__("", parent)
        self._characters = list(characters)
        self._index = max(0, min(len(self._characters) - 1, int(initial_index)))
        self._resolve_source = resolve_source_image_path
        self._resolve_fallback = resolve_fallback_image_path
        self._current_path: Optional[Path] = None
        self._current_img_size: Optional[QSize] = None
        self._copy_flash_timer = QTimer(self)
        self._copy_flash_timer.setSingleShot(True)
        self._copy_flash_timer.timeout.connect(self._restore_copy_btn_label)

        # Fit comfortably within available screen size
        scr = (parent.screen() if parent is not None else None) or QApplication.primaryScreen()
        if scr is not None:
            av = scr.availableGeometry()
            w = min(920, max(720, int(av.width() * 0.72)))
            h = min(680, max(500, int(av.height() * 0.76)))
            self.resize(w, h)
        else:
            self.resize(860, 620)
        self.setMinimumSize(680, 460)

        self._canvas = _AssetImageCanvas(self._body_widget)
        self._canvas.set_empty_text(tr("sidebar.preview_missing"))
        self._canvas.zoom_changed.connect(self._on_zoom_changed)
        self.content_layout.addWidget(self._canvas, 1)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 2, 0, 0)
        footer.setSpacing(6)

        self._prev_btn = QToolButton(self._body_widget)
        self._prev_btn.setObjectName("BlockActionBtn")
        self._prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._prev_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._prev_btn.setIconSize(QSize(14, 14))
        self._prev_btn.setToolTip(tr("sidebar.preview_prev"))
        self._prev_btn.clicked.connect(lambda: self._step_index(-1))
        footer.addWidget(self._prev_btn)

        self._idx_lbl = QLabel("", self._body_widget)
        self._idx_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer.addWidget(self._idx_lbl)

        self._next_btn = QToolButton(self._body_widget)
        self._next_btn.setObjectName("BlockActionBtn")
        self._next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._next_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._next_btn.setIconSize(QSize(14, 14))
        self._next_btn.setToolTip(tr("sidebar.preview_next"))
        self._next_btn.clicked.connect(lambda: self._step_index(1))
        footer.addWidget(self._next_btn)

        self._zoom_out_btn = QToolButton(self._body_widget)
        self._zoom_out_btn.setObjectName("BlockActionBtn")
        self._zoom_out_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._zoom_out_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._zoom_out_btn.setIconSize(QSize(14, 14))
        self._zoom_out_btn.setToolTip(tr("sidebar.preview_zoom_out"))
        self._zoom_out_btn.clicked.connect(lambda: self._canvas.step_zoom(1.0 / 1.25))
        footer.addWidget(self._zoom_out_btn)

        self._zoom_btn = QPushButton("100%", self._body_widget)
        self._zoom_btn.setObjectName("ScaleValueBtn")
        self._zoom_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._zoom_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._zoom_btn.setToolTip(tr("sidebar.preview_zoom_reset"))
        self._zoom_btn.clicked.connect(self._canvas.reset_fit)
        footer.addWidget(self._zoom_btn)

        self._zoom_in_btn = QToolButton(self._body_widget)
        self._zoom_in_btn.setObjectName("BlockActionBtn")
        self._zoom_in_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._zoom_in_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._zoom_in_btn.setIconSize(QSize(14, 14))
        self._zoom_in_btn.setToolTip(tr("sidebar.preview_zoom_in"))
        self._zoom_in_btn.clicked.connect(lambda: self._canvas.step_zoom(1.25))
        footer.addWidget(self._zoom_in_btn)

        self._meta_lbl = QLabel("", self._body_widget)
        self._meta_lbl.setMinimumWidth(0)
        self._meta_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        footer.addWidget(self._meta_lbl, 1)

        self._copy_btn = QPushButton(tr("sidebar.preview_copy_image"), self._body_widget)
        self._copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._copy_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._copy_btn.setToolTip(tr("sidebar.preview_copy_image_tip"))
        self._copy_btn.clicked.connect(self._on_copy_image)
        footer.addWidget(self._copy_btn)

        self._crop_btn = QPushButton(tr("sidebar.preview_edit_avatar"), self._body_widget)
        self._crop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._crop_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._crop_btn.clicked.connect(self._on_edit_avatar)
        footer.addWidget(self._crop_btn)

        self._reveal_btn = QPushButton(tr("sidebar.preview_open_folder"), self._body_widget)
        self._reveal_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._reveal_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._reveal_btn.clicked.connect(self._on_reveal_file)
        footer.addWidget(self._reveal_btn)

        self._close_footer_btn = QPushButton(tr("sidebar.preview_close"), self._body_widget)
        self._close_footer_btn.setObjectName("PrimaryButton")
        self._close_footer_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_footer_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._close_footer_btn.clicked.connect(self.accept)
        footer.addWidget(self._close_footer_btn)

        self._size_grip = QSizeGrip(self._body_widget)
        footer.addWidget(self._size_grip, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)

        self.content_layout.addLayout(footer)

        self._refresh_icons_and_styles()
        self._load_current()

    def _refresh_icons_and_styles(self) -> None:
        p = theme_manager.palette
        self._prev_btn.setIcon(get_icon("chevron_left", p.text_secondary, 14, self))
        self._next_btn.setIcon(get_icon("chevron_right", p.text_secondary, 14, self))
        self._zoom_out_btn.setIcon(get_icon("zoom_out", p.text_secondary, 14, self))
        self._zoom_in_btn.setIcon(get_icon("zoom_in", p.text_secondary, 14, self))
        self._idx_lbl.setStyleSheet(f"color: {p.text_secondary}; font-size: 11.5px; font-weight: 600;")
        self._meta_lbl.setStyleSheet(f"color: {p.text_muted}; font-size: 11.5px; padding-left: 4px;")

    def _current_character(self) -> Optional[CharacterAsset]:
        if 0 <= self._index < len(self._characters):
            return self._characters[self._index]
        return None

    def _resolve_best_path(self, char: CharacterAsset) -> Optional[Path]:
        src = self._resolve_source(char)
        if src is not None and src.is_file():
            return src
        fb = self._resolve_fallback(char)
        if fb is not None and fb.is_file():
            return fb
        return None

    def _load_current(self) -> None:
        char = self._current_character()
        if char is None:
            return
        title = f"{char.name}" + (f" ({char.alias})" if char.alias else "")
        self.setWindowTitle(tr("sidebar.preview_title", name=title))

        multi = len(self._characters) > 1
        self._prev_btn.setVisible(multi)
        self._next_btn.setVisible(multi)
        self._idx_lbl.setVisible(multi)
        if multi:
            self._idx_lbl.setText(f"{self._index + 1} / {len(self._characters)}")

        path = self._resolve_best_path(char)
        self._current_path = path
        img = _load_preview_image(path)
        self._current_img_size = img.size() if img is not None else None
        self._canvas.set_image(img)
        self._copy_flash_timer.stop()
        self._copy_btn.setText(tr("sidebar.preview_copy_image"))
        self._copy_btn.setEnabled(img is not None)
        self._reveal_btn.setEnabled(path is not None and path.is_file())
        self._zoom_in_btn.setEnabled(img is not None)
        self._zoom_out_btn.setEnabled(img is not None)
        self._zoom_btn.setEnabled(img is not None)

        meta_parts: List[str] = []
        if img is not None:
            meta_parts.append(f"{img.width()} × {img.height()}")
        if path is not None and path.is_file():
            ext = path.suffix.lstrip(".").upper()
            if ext:
                meta_parts.append(ext)
            try:
                meta_parts.append(_format_file_size(path.stat().st_size))
            except OSError:
                pass
        self._meta_lbl.setText(" · ".join(meta_parts))

    def _on_zoom_changed(self, scale: float, is_fit: bool) -> None:
        pct = max(1, int(round(scale * 100)))
        self._zoom_btn.setText(f"{pct}%")

    def _step_index(self, delta: int) -> None:
        if len(self._characters) <= 1:
            return
        self._index = (self._index + delta) % len(self._characters)
        self._load_current()

    def _restore_copy_btn_label(self) -> None:
        self._copy_btn.setText(tr("sidebar.preview_copy_image"))

    def _on_copy_image(self) -> None:
        if copy_image_to_clipboard(self._canvas._image, self._current_path):
            self._copy_btn.setText(tr("sidebar.preview_copied"))
            self._copy_flash_timer.start(1400)

    def _on_edit_avatar(self) -> None:
        char = self._current_character()
        if char is None:
            return
        cid = char.id
        self.accept()
        self.edit_avatar_requested.emit(cid)

    def _on_reveal_file(self) -> None:
        if self._current_path is None or not self._current_path.is_file():
            return
        try:
            if sys.platform == "win32":
                subprocess.Popen(["explorer", f"/select,{str(self._current_path)}"])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-R", str(self._current_path)])
            else:
                subprocess.Popen(["xdg-open", str(self._current_path.parent)])
        except OSError:
            pass

    def keyPressEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        k = event.key()
        if event.matches(QKeySequence.StandardKey.Copy) or (
            bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier) and k == Qt.Key.Key_C
        ):
            self._on_copy_image()
            event.accept()
            return
        if k == Qt.Key.Key_Left:
            self._step_index(-1)
            event.accept()
            return
        if k == Qt.Key.Key_Right:
            self._step_index(1)
            event.accept()
            return
        if k in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self._canvas.step_zoom(1.25)
            event.accept()
            return
        if k == Qt.Key.Key_Minus:
            self._canvas.step_zoom(1.0 / 1.25)
            event.accept()
            return
        if k == Qt.Key.Key_0:
            self._canvas.reset_fit()
            event.accept()
            return
        if k == Qt.Key.Key_Space:
            self.accept()
            event.accept()
            return
        super().keyPressEvent(event)
