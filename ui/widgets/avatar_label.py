"""4K High-DPI rounded top-aligned avatar with shared cache, EXIF transform, and fallback."""

from __future__ import annotations

from collections import OrderedDict
import os
from pathlib import Path
from typing import OrderedDict as OrderedDictType, Optional, Tuple

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QImageReader,
    QPainter,
    QPainterPath,
    QPixmap,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

CacheKey = Tuple[str, int, int, float, str, str]
_MAX_AVATAR_CACHE_ENTRIES = 512
_MAX_BASE_CACHE_ENTRIES = 128
_AVATAR_CACHE: OrderedDictType[CacheKey, QPixmap] = OrderedDict()
_BASE_IMAGE_CACHE: OrderedDictType[str, Optional[QImage]] = OrderedDict()


def _norm_path_key(image_path: Optional[Path]) -> str:
    if image_path is None:
        return ""
    return os.path.normcase(os.path.normpath(str(image_path)))


def clear_avatar_cache(path_prefix: Optional[str] = None) -> None:
    """Clear both rendered avatar pixmaps and base thumbnail caches."""
    if path_prefix is None:
        _AVATAR_CACHE.clear()
        _BASE_IMAGE_CACHE.clear()
        return
    normalized = os.path.normcase(os.path.normpath(path_prefix)) if path_prefix else ""
    to_remove = [k for k in _AVATAR_CACHE if k[0] == normalized]
    for key in to_remove:
        _AVATAR_CACHE.pop(key, None)
    _BASE_IMAGE_CACHE.pop(normalized, None)


def _load_base_thumbnail(
    image_path: Path, norm_key: str, max_dim: int = 192
) -> Optional[QImage]:
    if norm_key in _BASE_IMAGE_CACHE:
        _BASE_IMAGE_CACHE.move_to_end(norm_key)
        return _BASE_IMAGE_CACHE[norm_key]
    if not image_path.is_file():
        if len(_BASE_IMAGE_CACHE) >= _MAX_BASE_CACHE_ENTRIES:
            _BASE_IMAGE_CACHE.popitem(last=False)
        _BASE_IMAGE_CACHE[norm_key] = None
        return None
    reader = QImageReader(str(image_path))
    reader.setAutoTransform(True)
    orig = reader.size()
    if orig.isValid() and orig.width() > 0 and orig.height() > 0:
        ow, oh = orig.width(), orig.height()
        short_side = min(ow, oh)
        if short_side > max_dim:
            ratio = max_dim / float(short_side)
            sw = max(1, int(round(ow * ratio)))
            sh = max(1, int(round(oh * ratio)))
            max_long = max_dim * 4
            if max(sw, sh) > max_long:
                cap_ratio = max_long / float(max(sw, sh))
                sw = max(1, int(round(sw * cap_ratio)))
                sh = max(1, int(round(sh * cap_ratio)))
            reader.setScaledSize(QSize(sw, sh))
    image = reader.read()
    cached_img: Optional[QImage] = None if image.isNull() else image
    if len(_BASE_IMAGE_CACHE) >= _MAX_BASE_CACHE_ENTRIES:
        _BASE_IMAGE_CACHE.popitem(last=False)
    _BASE_IMAGE_CACHE[norm_key] = cached_img
    return cached_img


def render_avatar_pixmap(
    image_path: Optional[Path],
    size: int,
    radius: int,
    dpr: float,
    fallback_color: str = "#6B9AC4",
    fallback_char: str = "?",
) -> QPixmap:
    """Render a crisp DPR-aware rounded avatar, top-aligned horizontally centered.

    Falls back gracefully to a solid character-colored badge with the first
    character glyph if the image file is missing or unreadable.
    """
    safe_dpr = max(1.0, round(float(dpr), 2))
    resolved_str = _norm_path_key(image_path)

    initial = (fallback_char.strip()[:1] or "?").upper()
    key: CacheKey = (resolved_str, size, radius, safe_dpr, fallback_color, initial)
    cached = _AVATAR_CACHE.get(key)
    if cached is not None:
        _AVATAR_CACHE.move_to_end(key)
        return cached

    px_size = max(1, int(round(size * safe_dpr)))
    px_radius = float(radius) * safe_dpr

    pixmap = QPixmap(px_size, px_size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    clip_path = QPainterPath()
    clip_path.addRoundedRect(QRectF(0, 0, px_size, px_size), px_radius, px_radius)
    painter.setClipPath(clip_path)

    image = (
        _load_base_thumbnail(image_path, resolved_str)
        if image_path is not None and resolved_str
        else None
    )
    if image is not None:
        scaled = image.scaled(
            px_size,
            px_size,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        # Horizontal center, vertical top alignment (y = 0) to avoid cutting faces
        crop_x = max(0, (scaled.width() - px_size) // 2)
        crop_y = 0
        painter.drawImage(
            QRectF(0, 0, px_size, px_size),
            scaled,
            QRectF(crop_x, crop_y, px_size, px_size),
        )
    else:
        painter.fillRect(QRectF(0, 0, px_size, px_size), QColor(fallback_color))
        font = QFont()
        font.setFamilies(["Microsoft YaHei UI", "Segoe UI", "PingFang SC"])
        font.setPixelSize(max(12, int(px_size * 0.46)))
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(QRectF(0, 0, px_size, px_size), Qt.AlignmentFlag.AlignCenter, initial)

    painter.end()
    pixmap.setDevicePixelRatio(safe_dpr)

    # Evict least-recently-used entry when cache reaches cap
    if len(_AVATAR_CACHE) >= _MAX_AVATAR_CACHE_ENTRIES:
        _AVATAR_CACHE.popitem(last=False)

    _AVATAR_CACHE[key] = pixmap
    return pixmap


class AvatarLabel(QWidget):
    """DPR-reactive rounded avatar widget keeping faces unclipped across monitors."""

    def __init__(
        self,
        size: int = 48,
        radius: int = 10,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._avatar_size = size
        self._radius = radius
        self._image_path: Optional[Path] = None
        self._fallback_color = "#6B9AC4"
        self._fallback_char = "?"
        self._dimmed = False
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setMinimumSize(size, size)
        self.setMaximumSize(size, size)

    def sizeHint(self) -> QSize:
        return QSize(self._avatar_size, self._avatar_size)

    def set_avatar(
        self,
        image_path: Optional[Path],
        fallback_color: str = "#6B9AC4",
        fallback_char: str = "?",
    ) -> None:
        self._image_path = image_path
        self._fallback_color = fallback_color
        self._fallback_char = fallback_char
        self.update()

    def set_avatar_size(self, size: int, radius: Optional[int] = None) -> None:
        self._avatar_size = size
        if radius is not None:
            self._radius = radius
        self.setMinimumSize(size, size)
        self.setMaximumSize(size, size)
        self.updateGeometry()
        self.update()

    def set_dimmed(self, dimmed: bool) -> None:
        dimmed = bool(dimmed)
        if self._dimmed == dimmed:
            return
        self._dimmed = dimmed
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        dpr = max(1.0, float(self.devicePixelRatioF()))
        pixmap = render_avatar_pixmap(
            image_path=self._image_path,
            size=self._avatar_size,
            radius=self._radius,
            dpr=dpr,
            fallback_color=self._fallback_color,
            fallback_char=self._fallback_char,
        )
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        if self._dimmed:
            painter.setOpacity(0.30)
        painter.drawPixmap(0, 0, pixmap)
        painter.end()
