"""4K High-DPI rounded top-aligned avatar with shared cache, EXIF transform, and fallback."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional, Tuple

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
_AVATAR_CACHE: Dict[CacheKey, QPixmap] = {}


def clear_avatar_cache(path_prefix: Optional[str] = None) -> None:
    """Clear the shared avatar pixmap cache (optionally scoped to one file path)."""
    if path_prefix is None:
        _AVATAR_CACHE.clear()
        return
    normalized = str(Path(path_prefix).resolve()) if path_prefix else ""
    to_remove = [k for k in _AVATAR_CACHE if k[0] == normalized]
    for key in to_remove:
        _AVATAR_CACHE.pop(key, None)


def _load_image_with_exif(image_path: Path) -> Optional[QImage]:
    if not image_path.is_file():
        return None
    reader = QImageReader(str(image_path))
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        return None
    return image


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
    resolved_str = ""
    if image_path is not None:
        try:
            resolved_str = str(image_path.resolve())
        except OSError:
            resolved_str = str(image_path)

    initial = (fallback_char.strip()[:1] or "?").upper()
    key: CacheKey = (resolved_str, size, radius, safe_dpr, fallback_color, initial)
    cached = _AVATAR_CACHE.get(key)
    if cached is not None:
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

    image = _load_image_with_exif(image_path) if image_path is not None else None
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

    # Evict oldest entry if cache grows unexpectedly large
    if len(_AVATAR_CACHE) > 256:
        first_key = next(iter(_AVATAR_CACHE))
        _AVATAR_CACHE.pop(first_key, None)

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
        painter.drawPixmap(0, 0, pixmap)
        painter.end()
