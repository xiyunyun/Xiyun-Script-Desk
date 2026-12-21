"""Interactive 1:1 social-media-style avatar crop dialog with pan, zoom, and live previews."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QImageReader,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.i18n import tr
from core.models import CharacterAsset
from core.storage import validate_image_file
from ui.icons import get_icon
from ui.theme import get_character_color, theme_manager
from ui.widgets.custom_dialogs import BaseStyledDialog, StyledMessageDialog


def _load_exif_image(image_path: Path) -> Optional[QImage]:
    if not image_path.is_file():
        return None
    reader = QImageReader(str(image_path))
    reader.setAutoTransform(True)
    img = reader.read()
    if img.isNull():
        return None
    return img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)


class _AvatarCropCanvas(QWidget):
    """Interactive 1:1 square viewport supporting drag-to-pan, wheel zoom, and 3x3 drag grid."""

    CANVAS_SIZE = 320
    CROP_SIZE = 240
    MIN_ZOOM = 1.0
    MAX_ZOOM = 5.0

    crop_changed = Signal()
    zoom_changed = Signal(float)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(self.CANVAS_SIZE, self.CANVAS_SIZE)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setMouseTracking(True)

        self._image: Optional[QImage] = None
        self._zoom: float = 1.0
        self._offset_x: float = 0.0
        self._offset_y: float = 0.0
        self._dragging: bool = False
        self._last_drag_pos = QPointF()

    @property
    def zoom(self) -> float:
        return self._zoom

    def has_image(self) -> bool:
        return self._image is not None and not self._image.isNull()

    def _base_scale(self) -> float:
        if not self.has_image():
            return 1.0
        assert self._image is not None
        iw = max(1, self._image.width())
        ih = max(1, self._image.height())
        return max(self.CROP_SIZE / iw, self.CROP_SIZE / ih)

    def _clamp_offsets(self) -> None:
        if not self.has_image():
            self._offset_x = 0.0
            self._offset_y = 0.0
            return
        assert self._image is not None
        scale = self._base_scale() * self._zoom
        draw_w = self._image.width() * scale
        draw_h = self._image.height() * scale
        max_dx = max(0.0, (draw_w - self.CROP_SIZE) / 2.0)
        max_dy = max(0.0, (draw_h - self.CROP_SIZE) / 2.0)
        self._offset_x = max(-max_dx, min(max_dx, self._offset_x))
        self._offset_y = max(-max_dy, min(max_dy, self._offset_y))

    def load_image(self, image_path: Path) -> bool:
        img = _load_exif_image(image_path)
        if img is None:
            return False
        self._image = img
        self.reset_view()
        return True

    def set_qimage(self, image: QImage) -> None:
        self._image = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        self.reset_view()

    def reset_view(self) -> None:
        self._zoom = 1.0
        self._offset_x = 0.0
        self._offset_y = 0.0
        if self.has_image():
            assert self._image is not None
            scale = self._base_scale()
            draw_h = self._image.height() * scale
            max_dy = max(0.0, (draw_h - self.CROP_SIZE) / 2.0)
            # Bias portrait/tall images slightly toward the top so faces stay centered
            self._offset_y = max_dy * 0.85
        self._clamp_offsets()
        self.update()
        self.zoom_changed.emit(self._zoom)
        self.crop_changed.emit()

    def set_zoom(self, zoom: float) -> None:
        new_zoom = max(self.MIN_ZOOM, min(self.MAX_ZOOM, float(zoom)))
        if abs(new_zoom - self._zoom) < 1e-4:
            return
        ratio = new_zoom / max(self._zoom, 1e-4)
        self._zoom = new_zoom
        self._offset_x *= ratio
        self._offset_y *= ratio
        self._clamp_offsets()
        self.update()
        self.zoom_changed.emit(self._zoom)
        self.crop_changed.emit()

    def set_offset(self, dx: float, dy: float) -> None:
        self._offset_x = float(dx)
        self._offset_y = float(dy)
        self._clamp_offsets()
        self.update()
        self.crop_changed.emit()

    def _crop_rect(self) -> QRectF:
        left = (self.CANVAS_SIZE - self.CROP_SIZE) / 2.0
        top = (self.CANVAS_SIZE - self.CROP_SIZE) / 2.0
        return QRectF(left, top, float(self.CROP_SIZE), float(self.CROP_SIZE))

    def _image_draw_rect(self) -> QRectF:
        assert self._image is not None
        scale = self._base_scale() * self._zoom
        draw_w = self._image.width() * scale
        draw_h = self._image.height() * scale
        cx = self.CANVAS_SIZE / 2.0
        cy = self.CANVAS_SIZE / 2.0
        return QRectF(
            cx - draw_w / 2.0 + self._offset_x,
            cy - draw_h / 2.0 + self._offset_y,
            draw_w,
            draw_h,
        )

    def render_cropped_qimage(self, output_size: int = 512) -> Optional[QImage]:
        if not self.has_image():
            return None
        assert self._image is not None
        crop = self._crop_rect()
        draw_rect = self._image_draw_rect()
        scale = self._base_scale() * self._zoom

        src_x = (crop.left() - draw_rect.left()) / scale
        src_y = (crop.top() - draw_rect.top()) / scale
        src_w = crop.width() / scale
        src_h = crop.height() / scale

        # Clamp strictly within source image bounds
        img_w = float(self._image.width())
        img_h = float(self._image.height())
        src_x = max(0.0, min(img_w - src_w, src_x))
        src_y = max(0.0, min(img_h - src_h, src_y))
        src_rect = QRectF(src_x, src_y, max(1.0, src_w), max(1.0, src_h))

        out = QImage(output_size, output_size, QImage.Format.Format_ARGB32_Premultiplied)
        out.fill(Qt.GlobalColor.transparent)
        painter = QPainter(out)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.drawImage(QRectF(0.0, 0.0, float(output_size), float(output_size)), self._image, src_rect)
        painter.end()
        return out

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self.has_image():
            self._dragging = True
            self._last_drag_pos = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if self._dragging and self.has_image():
            pos = event.position()
            delta = pos - self._last_drag_pos
            self._last_drag_pos = pos
            self._offset_x += delta.x()
            self._offset_y += delta.y()
            self._clamp_offsets()
            self.update()
            self.crop_changed.emit()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if self._dragging:
            self._dragging = False
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:  # type: ignore[override]
        if not self.has_image():
            super().wheelEvent(event)
            return
        delta = event.angleDelta().y()
        if delta != 0:
            step = 1.12 if delta > 0 else (1.0 / 1.12)
            self.set_zoom(self._zoom * step)
            event.accept()
            return
        super().wheelEvent(event)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        # Dark neutral backdrop for clean cropping contrast
        bg_path = QPainterPath()
        bg_path.addRoundedRect(QRectF(0, 0, self.width(), self.height()), 10.0, 10.0)
        painter.setClipPath(bg_path)
        painter.fillRect(self.rect(), QColor("#18181C"))

        crop = self._crop_rect()
        if self.has_image():
            assert self._image is not None
            draw_rect = self._image_draw_rect()
            painter.drawImage(draw_rect, self._image)
        else:
            painter.setPen(QColor("#A1A1AA"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, tr("crop.no_image"))

        # Even-odd dark translucent mask outside 1:1 square
        mask_path = QPainterPath()
        mask_path.setFillRule(Qt.FillRule.OddEvenFill)
        mask_path.addRect(QRectF(0, 0, float(self.width()), float(self.height())))
        mask_path.addRoundedRect(crop, 8.0, 8.0)
        painter.fillPath(mask_path, QColor(0, 0, 0, 148))

        # Rule-of-thirds grid while dragging
        if self._dragging and self.has_image():
            grid_pen = QPen(QColor(255, 255, 255, 130), 1.0, Qt.PenStyle.DashLine)
            painter.setPen(grid_pen)
            for frac in (1.0 / 3.0, 2.0 / 3.0):
                gx = crop.left() + crop.width() * frac
                gy = crop.top() + crop.height() * frac
                painter.drawLine(QPointF(gx, crop.top()), QPointF(gx, crop.bottom()))
                painter.drawLine(QPointF(crop.left(), gy), QPointF(crop.right(), gy))

        # Crisp 1:1 frame outline + smooth rounded corner accents hugging the frame
        painter.setPen(QPen(QColor(255, 255, 255, 230), 1.6))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(crop, 8.0, 8.0)

        corner_pen = QPen(QColor(theme_manager.palette.accent), 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(corner_pen)
        r_arc = 8.0
        seg = 12.0
        l, t, r, b = crop.left(), crop.top(), crop.right(), crop.bottom()
        # Top-left
        p_tl = QPainterPath()
        p_tl.moveTo(l, t + r_arc + seg)
        p_tl.lineTo(l, t + r_arc)
        p_tl.arcTo(QRectF(l, t, r_arc * 2, r_arc * 2), 180.0, -90.0)
        p_tl.lineTo(l + r_arc + seg, t)
        painter.drawPath(p_tl)
        # Top-right
        p_tr = QPainterPath()
        p_tr.moveTo(r - r_arc - seg, t)
        p_tr.lineTo(r - r_arc, t)
        p_tr.arcTo(QRectF(r - r_arc * 2, t, r_arc * 2, r_arc * 2), 90.0, -90.0)
        p_tr.lineTo(r, t + r_arc + seg)
        painter.drawPath(p_tr)
        # Bottom-left
        p_bl = QPainterPath()
        p_bl.moveTo(l, b - r_arc - seg)
        p_bl.lineTo(l, b - r_arc)
        p_bl.arcTo(QRectF(l, b - r_arc * 2, r_arc * 2, r_arc * 2), 180.0, 90.0)
        p_bl.lineTo(l + r_arc + seg, b)
        painter.drawPath(p_bl)
        # Bottom-right
        p_br = QPainterPath()
        p_br.moveTo(r - r_arc - seg, b)
        p_br.lineTo(r - r_arc, b)
        p_br.arcTo(QRectF(r - r_arc * 2, b - r_arc * 2, r_arc * 2, r_arc * 2), 270.0, 90.0)
        p_br.lineTo(r, b - r_arc - seg)
        painter.drawPath(p_br)
        painter.end()


class _LiveAvatarPreview(QWidget):
    """Renders an in-memory cropped QImage as a rounded avatar preview without disk I/O."""

    def __init__(self, size: int, radius: int, color_hex: str, initial: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._size = size
        self._radius = radius
        self._color_hex = color_hex
        self._initial = (initial.strip()[:1] or "?").upper()
        self._image: Optional[QImage] = None
        self.setFixedSize(size, size)

    def set_image(self, image: Optional[QImage]) -> None:
        self._image = image
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        rect = QRectF(0, 0, float(self._size), float(self._size))
        path = QPainterPath()
        path.addRoundedRect(rect, float(self._radius), float(self._radius))
        painter.setClipPath(path)

        if self._image is not None and not self._image.isNull():
            painter.drawImage(rect, self._image)
        else:
            painter.fillRect(rect, QColor(self._color_hex))
            font = QFont()
            font.setFamilies(["Microsoft YaHei UI", "Segoe UI", "PingFang SC"])
            font.setPixelSize(max(11, int(self._size * 0.44)))
            font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(font)
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._initial)
        painter.end()


class _LivePillPreview(QWidget):
    """Renders an in-memory inline [avatar + name] pill matching the editor appearance."""

    def __init__(self, name: str, color_hex: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._name = name.strip() or "?"
        self._color_hex = color_hex
        self._image: Optional[QImage] = None
        self.setFixedHeight(26)
        self.setMinimumWidth(84)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def set_image(self, image: Optional[QImage]) -> None:
        self._image = image
        self.update()

    def sizeHint(self) -> QSize:
        font = QFont()
        font.setFamilies(["Microsoft YaHei UI", "Segoe UI", "PingFang SC"])
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.DemiBold)
        fm = QFontMetrics(font)
        elided = fm.elidedText(self._name, Qt.TextElideMode.ElideRight, 130)
        return QSize(4 + 18 + 5 + fm.horizontalAdvance(elided) + 10, 26)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        font = QFont()
        font.setFamilies(["Microsoft YaHei UI", "Segoe UI", "PingFang SC"])
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.DemiBold)
        fm = QFontMetrics(font)
        elided = fm.elidedText(self._name, Qt.TextElideMode.ElideRight, 130)
        text_w = fm.horizontalAdvance(elided)

        pill_w = min(self.width(), 4 + 18 + 5 + text_w + 10)
        pill_h = 24.0
        y0 = (self.height() - pill_h) / 2.0
        rect = QRectF(0.5, y0, pill_w - 1.0, pill_h)

        base_c = QColor(self._color_hex)
        if theme_manager.theme == "dark":
            bg = QColor("#2B2B34")
            border = QColor(base_c.red(), base_c.green(), base_c.blue(), 150)
            fg = QColor("#E8E8EC")
        else:
            bg = QColor(base_c.red(), base_c.green(), base_c.blue(), 32)
            border = QColor(base_c.red(), base_c.green(), base_c.blue(), 96)
            fg = QColor("#1C1917")

        path = QPainterPath()
        path.addRoundedRect(rect, 6.0, 6.0)
        painter.fillPath(path, bg)
        painter.setPen(QPen(border, 1.0))
        painter.drawPath(path)

        av_rect = QRectF(4.0, y0 + 3.0, 18.0, 18.0)
        av_clip = QPainterPath()
        av_clip.addRoundedRect(av_rect, 4.0, 4.0)
        painter.save()
        painter.setClipPath(av_clip)
        if self._image is not None and not self._image.isNull():
            painter.drawImage(av_rect, self._image)
        else:
            painter.fillRect(av_rect, base_c)
        painter.restore()

        painter.setFont(font)
        painter.setPen(fg)
        painter.drawText(
            QRectF(27.0, y0, text_w + 2, pill_h),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            elided,
        )
        painter.end()


class AvatarCropDialog(BaseStyledDialog):
    """Social-media-style 1:1 avatar framing & zoom dialog preserving original image source."""

    def __init__(
        self,
        character: CharacterAsset,
        initial_source_path: Optional[Path] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(tr("crop.title"), parent)
        self.character = character
        self.cropped_image: Optional[QImage] = None
        self.new_source_path: Optional[Path] = None
        self._color_hex = get_character_color(character.color_key)
        self._syncing_slider = False

        self._build_ui()
        if initial_source_path is not None and initial_source_path.is_file():
            self.canvas.load_image(initial_source_path)
        self._refresh_apply_state()
        self._update_previews()

    def _build_ui(self) -> None:
        main_row = QHBoxLayout()
        main_row.setSpacing(16)

        # Left column: 1:1 interactive canvas + zoom slider + hint
        left_col = QVBoxLayout()
        left_col.setSpacing(8)

        self.canvas = _AvatarCropCanvas(self._body_widget)
        self.canvas.crop_changed.connect(self._update_previews)
        self.canvas.zoom_changed.connect(self._on_canvas_zoom_changed)
        left_col.addWidget(self.canvas, 0, Qt.AlignmentFlag.AlignCenter)

        zoom_row = QHBoxLayout()
        zoom_row.setSpacing(6)

        self._zoom_out_btn = QToolButton(self._body_widget)
        self._zoom_out_btn.setObjectName("BlockActionBtn")
        self._zoom_out_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._zoom_out_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._zoom_out_btn.setIconSize(QSize(15, 15))
        self._zoom_out_btn.clicked.connect(lambda: self.canvas.set_zoom(self.canvas.zoom - 0.25))
        zoom_row.addWidget(self._zoom_out_btn)

        self.zoom_slider = QSlider(Qt.Orientation.Horizontal, self._body_widget)
        self.zoom_slider.setObjectName("CropZoomSlider")
        self.zoom_slider.setRange(100, 500)
        self.zoom_slider.setSingleStep(5)
        self.zoom_slider.setPageStep(25)
        self.zoom_slider.setValue(100)
        self.zoom_slider.valueChanged.connect(self._on_slider_changed)
        zoom_row.addWidget(self.zoom_slider, 1)

        self._zoom_in_btn = QToolButton(self._body_widget)
        self._zoom_in_btn.setObjectName("BlockActionBtn")
        self._zoom_in_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._zoom_in_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._zoom_in_btn.setIconSize(QSize(15, 15))
        self._zoom_in_btn.clicked.connect(lambda: self.canvas.set_zoom(self.canvas.zoom + 0.25))
        zoom_row.addWidget(self._zoom_in_btn)

        self._zoom_lbl = QLabel("100%", self._body_widget)
        self._zoom_lbl.setMinimumWidth(42)
        self._zoom_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._zoom_lbl.setStyleSheet(f"color: {theme_manager.palette.text_secondary}; font-weight: 600;")
        zoom_row.addWidget(self._zoom_lbl)

        self._reset_btn = QPushButton(tr("crop.reset"), self._body_widget)
        self._reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._reset_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._reset_btn.clicked.connect(self.canvas.reset_view)
        zoom_row.addWidget(self._reset_btn)

        left_col.addLayout(zoom_row)

        hint_lbl = QLabel(tr("crop.hint"), self._body_widget)
        hint_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint_lbl.setStyleSheet(f"color: {theme_manager.palette.text_muted}; font-size: 11.5px;")
        left_col.addWidget(hint_lbl)

        main_row.addLayout(left_col)

        # Right column: live multi-size previews
        preview_box = QFrame(self._body_widget)
        preview_box.setObjectName("CropPreviewBox")
        preview_box.setMinimumWidth(168)
        prev_layout = QVBoxLayout(preview_box)
        prev_layout.setContentsMargins(14, 14, 14, 14)
        prev_layout.setSpacing(12)

        prev_title = QLabel(tr("crop.preview_title"), preview_box)
        prev_title.setStyleSheet("font-weight: 700;")
        prev_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        prev_layout.addWidget(prev_title)

        initial = self.character.name or self.character.alias or "?"
        self._preview_lg = _LiveAvatarPreview(72, 14, self._color_hex, initial, preview_box)
        prev_layout.addWidget(self._preview_lg, 0, Qt.AlignmentFlag.AlignCenter)

        lg_cap = QLabel("72 × 72", preview_box)
        lg_cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lg_cap.setStyleSheet(f"color: {theme_manager.palette.text_muted}; font-size: 11px;")
        prev_layout.addWidget(lg_cap)

        sm_row = QHBoxLayout()
        sm_row.setSpacing(8)
        sm_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview_sm = _LiveAvatarPreview(32, 7, self._color_hex, initial, preview_box)
        sm_row.addWidget(self._preview_sm)
        sm_cap = QLabel(f"{tr('crop.preview_avatar')}\n32 × 32", preview_box)
        sm_cap.setStyleSheet(f"color: {theme_manager.palette.text_secondary}; font-size: 11px;")
        sm_row.addWidget(sm_cap)
        prev_layout.addLayout(sm_row)

        pill_cap = QLabel(tr("crop.preview_pill"), preview_box)
        pill_cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pill_cap.setStyleSheet(f"color: {theme_manager.palette.text_secondary}; font-size: 11px;")
        prev_layout.addWidget(pill_cap)

        self._preview_pill = _LivePillPreview(self.character.name or "?", self._color_hex, preview_box)
        prev_layout.addWidget(self._preview_pill, 0, Qt.AlignmentFlag.AlignCenter)

        prev_layout.addStretch(1)
        main_row.addWidget(preview_box)
        self.content_layout.addLayout(main_row)

        # Footer buttons (no inline transparent style on parent!)
        footer = QHBoxLayout()
        footer.setSpacing(8)

        self.pick_new_btn = QPushButton(tr("crop.pick_new"), self._body_widget)
        self.pick_new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pick_new_btn.clicked.connect(self._on_pick_new_image)
        footer.addWidget(self.pick_new_btn)

        footer.addStretch(1)

        cancel_btn = QPushButton(tr("common.cancel"), self._body_widget)
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        footer.addWidget(cancel_btn)

        self.apply_btn = QPushButton(tr("crop.apply"), self._body_widget)
        self.apply_btn.setObjectName("PrimaryButton")
        self.apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.apply_btn.clicked.connect(self._on_apply)
        footer.addWidget(self.apply_btn)

        self.content_layout.addLayout(footer)
        self._refresh_icons()

    def _refresh_icons(self) -> None:
        p = theme_manager.palette
        self._zoom_out_btn.setIcon(get_icon("zoom_out", p.text_secondary, 15, self))
        self._zoom_in_btn.setIcon(get_icon("zoom_in", p.text_secondary, 15, self))

    def _refresh_apply_state(self) -> None:
        self.apply_btn.setEnabled(self.canvas.has_image())

    def _on_slider_changed(self, value: int) -> None:
        if self._syncing_slider:
            return
        self.canvas.set_zoom(value / 100.0)

    def _on_canvas_zoom_changed(self, zoom: float) -> None:
        pct = int(round(zoom * 100))
        self._zoom_lbl.setText(f"{pct}%")
        self._syncing_slider = True
        try:
            self.zoom_slider.setValue(max(100, min(500, pct)))
        finally:
            self._syncing_slider = False

    def _update_previews(self) -> None:
        preview = self.canvas.render_cropped_qimage(output_size=144)
        self._preview_lg.set_image(preview)
        self._preview_sm.set_image(preview)
        self._preview_pill.set_image(preview)

    def _on_pick_new_image(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            tr("sidebar.dialog_pick_single_image"),
            "",
            tr("sidebar.image_filter"),
        )
        if not file_path:
            return
        path = Path(file_path)
        if not validate_image_file(path) or not self.canvas.load_image(path):
            StyledMessageDialog.warning(
                self,
                tr("common.warning"),
                tr("crop.load_failed"),
            )
            return
        self.new_source_path = path
        self._refresh_apply_state()
        self._update_previews()

    def _on_apply(self) -> None:
        cropped = self.canvas.render_cropped_qimage(output_size=512)
        if cropped is None:
            self.reject()
            return
        self.cropped_image = cropped
        self.accept()

    def exec_crop(self) -> bool:
        return self.exec() == QDialog.DialogCode.Accepted
