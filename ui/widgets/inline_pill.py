"""4K DPR inline [avatar + name] pills inside QTextEdit using QTextImageFormat."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

from PySide6.QtCore import QRectF, Qt, QUrl
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextImageFormat,
)
from PySide6.QtWidgets import QTextEdit

from core.i18n import tr
from core.models import CharacterAsset
from ui.theme import get_character_color, theme_manager
from ui.widgets.avatar_label import render_avatar_pixmap

REF_TOKEN_RE = re.compile(r"\[\[ref:([A-Za-z0-9_-]+)\]\]")
PILL_URL_PREFIX = "xiyun://pill/"
PILL_HEIGHT_LOGICAL = 22
PILL_AVATAR_SIZE = 16
PILL_MAX_LABEL_WIDTH = 160

_PILL_CACHE: Dict[Tuple[str, str, str, str, float, str, float], Tuple[QImage, int, int]] = {}


def clear_pill_cache() -> None:
    _PILL_CACHE.clear()


def _hex_to_qcolor(hex_color: str, alpha: int) -> QColor:
    c = QColor(hex_color)
    c.setAlpha(alpha)
    return c


def render_inline_pill_image(
    char_id: str,
    label: str,
    image_path: Optional[Path],
    color_hex: str,
    dpr: float,
    theme_name: str,
    ui_scale: Optional[float] = None,
) -> Tuple[QImage, int, int]:
    """Render a crisp 4K rounded pill [scaled avatar + elided name] as a DPR-scaled QImage."""
    safe_dpr = max(1.0, round(float(dpr), 2))
    scale = round(float(theme_manager.scale if ui_scale is None else ui_scale), 2)
    resolved_str = ""
    if image_path is not None:
        try:
            resolved_str = str(image_path.resolve())
        except OSError:
            resolved_str = str(image_path)

    display_raw = label.strip() or "?"
    cache_key = (char_id, display_raw, resolved_str, color_hex, safe_dpr, theme_name, scale)
    cached = _PILL_CACHE.get(cache_key)
    if cached is not None:
        return cached

    pill_h = max(18, int(round(PILL_HEIGHT_LOGICAL * scale)))
    av_size = max(12, int(round(PILL_AVATAR_SIZE * scale)))
    max_lbl_w = max(100, int(round(PILL_MAX_LABEL_WIDTH * scale)))
    font_px = max(10, int(round(12 * scale)))

    font = QFont()
    font.setFamilies(["Microsoft YaHei UI", "Segoe UI", "PingFang SC"])
    font.setPixelSize(font_px)
    font.setWeight(QFont.Weight.DemiBold)

    fm = QFontMetrics(font)
    elided = fm.elidedText(display_raw, Qt.TextElideMode.ElideRight, max_lbl_w)
    text_w = fm.horizontalAdvance(elided)

    pad_left = max(3, int(round(4 * scale)))
    pad_right = max(6, int(round(8 * scale)))
    gap = max(3, int(round(5 * scale)))
    logical_w = max(int(round(44 * scale)), pad_left + av_size + gap + text_w + pad_right)
    logical_h = pill_h

    px_w = int(round(logical_w * safe_dpr))
    px_h = int(round(logical_h * safe_dpr))

    image = QImage(px_w, px_h, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    image.setDevicePixelRatio(safe_dpr)

    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

    rect = QRectF(0.5, 0.5, logical_w - 1.0, logical_h - 1.0)
    radius = max(4.0, 6.0 * scale)
    if theme_name == "dark":
        bg = QColor("#2B2B34")
        border = _hex_to_qcolor(color_hex, 150)
        fg = QColor("#E8E8EC")
    else:
        bg = _hex_to_qcolor(color_hex, 32)
        border = _hex_to_qcolor(color_hex, 96)
        fg = QColor("#1C1917")

    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    painter.fillPath(path, bg)
    painter.setPen(QPen(border, 1.0))
    painter.drawPath(path)

    # Rounded top-aligned avatar
    avatar_pm = render_avatar_pixmap(
        image_path=image_path,
        size=av_size,
        radius=max(3, int(round(4 * scale))),
        dpr=safe_dpr,
        fallback_color=color_hex,
        fallback_char=display_raw[:1],
    )
    av_y = (logical_h - av_size) / 2.0
    painter.drawPixmap(QRectF(pad_left, av_y, av_size, av_size), avatar_pm, QRectF(avatar_pm.rect()))

    painter.setFont(font)
    painter.setPen(fg)
    text_rect = QRectF(pad_left + av_size + gap, 0, text_w + 2, logical_h)
    painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided)
    painter.end()

    if len(_PILL_CACHE) > 256:
        first_key = next(iter(_PILL_CACHE))
        _PILL_CACHE.pop(first_key, None)

    result = (image, logical_w, logical_h)
    _PILL_CACHE[cache_key] = result
    return result


def register_pill_resource(
    doc: QTextDocument,
    char: Optional[CharacterAsset],
    char_id: str,
    image_path: Optional[Path],
    dpr: float,
    theme_name: str,
) -> Tuple[str, int, int]:
    """Render and register pill QImage under xiyun://pill/<char_id> on doc."""
    if char is not None:
        label = char.name or char.alias or "?"
        color_hex = get_character_color(char.color_key)
    else:
        label = tr("block.unassigned")
        color_hex = theme_manager.palette.text_muted

    img, lw, lh = render_inline_pill_image(
        char_id=char_id,
        label=label,
        image_path=image_path,
        color_hex=color_hex,
        dpr=dpr,
        theme_name=theme_name,
    )
    url_str = f"{PILL_URL_PREFIX}{char_id}"
    doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(url_str), img)
    return (url_str, lw, lh)


def _make_pill_format(url_str: str, logical_w: int, logical_h: int) -> QTextImageFormat:
    fmt = QTextImageFormat()
    fmt.setName(url_str)
    fmt.setWidth(float(logical_w))
    fmt.setHeight(float(logical_h))
    fmt.setVerticalAlignment(QTextCharFormat.VerticalAlignment.AlignBottom)
    return fmt


def insert_pill_at_cursor(
    text_edit: QTextEdit,
    char: CharacterAsset,
    image_path: Optional[Path],
    dpr: float,
    theme_name: str,
    add_trailing_space: bool = True,
) -> None:
    """Insert an inline [avatar + name] pill cleanly at the current cursor position."""
    url_str, lw, lh = register_pill_resource(
        text_edit.document(), char, char.id, image_path, dpr, theme_name
    )
    cursor = text_edit.textCursor()
    cursor.beginEditBlock()
    cursor.insertImage(_make_pill_format(url_str, lw, lh))
    if add_trailing_space:
        cursor.insertText(" ")
    cursor.endEditBlock()
    text_edit.setTextCursor(cursor)


def hydrate_document_from_tokens(
    text_edit: QTextEdit,
    tokenized_text: str,
    characters_map: Dict[str, CharacterAsset],
    resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    dpr: float,
    theme_name: str,
) -> None:
    """Populate a QTextEdit document from text containing [[ref:<char_id>]] tokens."""
    doc = text_edit.document()
    doc.clear()
    cursor = QTextCursor(doc)
    pos = 0
    for match in REF_TOKEN_RE.finditer(tokenized_text):
        start, end = match.span()
        if start > pos:
            cursor.insertText(tokenized_text[pos:start])
        cid = match.group(1)
        char = characters_map.get(cid)
        img_path = resolve_image_path(char) if char is not None else None
        url_str, lw, lh = register_pill_resource(doc, char, cid, img_path, dpr, theme_name)
        cursor.insertImage(_make_pill_format(url_str, lw, lh))
        pos = end
    if pos < len(tokenized_text):
        cursor.insertText(tokenized_text[pos:])


def serialize_document_to_tokens(doc: QTextDocument) -> str:
    """Serialize a QTextDocument back to plain text with [[ref:<char_id>]] tokens."""
    lines = []
    block = doc.begin()
    while block.isValid():
        parts = []
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            cf = frag.charFormat()
            if cf.isImageFormat():
                name = cf.toImageFormat().name()
                if name.startswith(PILL_URL_PREFIX):
                    cid = name[len(PILL_URL_PREFIX) :]
                    parts.append(f"[[ref:{cid}]]")
                else:
                    parts.append(frag.text().replace("\ufffc", ""))
            else:
                parts.append(frag.text())
            it += 1
        lines.append("".join(parts))
        block = block.next()
    return "\n".join(lines)


def refresh_document_pills(
    text_edit: QTextEdit,
    characters_map: Dict[str, CharacterAsset],
    resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    dpr: float,
    theme_name: str,
) -> None:
    """Re-render and update sizes for all inline pills inside text_edit."""
    doc = text_edit.document()
    cursor = QTextCursor(doc)
    updates = []

    block = doc.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            cf = frag.charFormat()
            if cf.isImageFormat():
                name = cf.toImageFormat().name()
                if name.startswith(PILL_URL_PREFIX):
                    cid = name[len(PILL_URL_PREFIX) :]
                    updates.append((frag.position(), frag.length(), cid))
            it += 1
        block = block.next()

    if not updates:
        return

    cache_registered: Dict[str, Tuple[str, int, int]] = {}
    doc.blockSignals(True)
    text_edit.blockSignals(True)
    try:
        for pos, length, cid in reversed(updates):
            if cid not in cache_registered:
                char = characters_map.get(cid)
                img_path = resolve_image_path(char) if char is not None else None
                cache_registered[cid] = register_pill_resource(
                    doc, char, cid, img_path, dpr, theme_name
                )
            url_str, lw, lh = cache_registered[cid]
            cursor.setPosition(pos)
            cursor.setPosition(pos + length, QTextCursor.MoveMode.KeepAnchor)
            cursor.setCharFormat(_make_pill_format(url_str, lw, lh))
    finally:
        text_edit.blockSignals(False)
        doc.blockSignals(False)
    text_edit.viewport().update()
