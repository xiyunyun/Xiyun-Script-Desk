"""Hover-zoom mini thumbnail widget and click-to-enlarge preview dialog for compositions."""

from __future__ import annotations

from collections import OrderedDict
import json
import os
from pathlib import Path
from typing import Callable, Dict, List, OrderedDict as OrderedDictType, Optional

from PySide6.QtCore import QEasingCurve, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from core.composition import format_composition_summary, normalize_spec
from core.i18n import i18n, tr
from core.models import CharacterAsset, ScriptProject
from ui.theme import theme_manager
from ui.widgets.composition_renderer import (
    fit_frame_rect,
    paint_composition,
    render_composition_qimage,
)
from ui.widgets.custom_dialogs import BaseStyledDialog, StyledMessageDialog


_MAX_THUMB_CACHE_ENTRIES = 256
_THUMB_PIXMAP_CACHE: OrderedDictType[tuple, QPixmap] = OrderedDict()


def clear_composition_thumb_cache() -> None:
    """Clear the shared module-level LRU cache for composition thumbnails."""
    _THUMB_PIXMAP_CACHE.clear()


def _spec_character_signature(
    spec: dict,
    characters_map: Dict[str, CharacterAsset],
    resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
) -> tuple:
    norm = normalize_spec(spec)
    cids: List[str] = []
    slots = norm.get("slots", {})
    if isinstance(slots, dict):
        for slot_key in ("background", "subject", "foreground"):
            slot = slots.get(slot_key)
            if isinstance(slot, dict):
                cid = str(slot.get("character_id", "") or "")
                if cid and cid not in cids:
                    cids.append(cid)
                for ex in slot.get("extras", []) or []:
                    if isinstance(ex, dict):
                        ecid = str(ex.get("character_id", "") or "")
                        if ecid and ecid not in cids:
                            cids.append(ecid)
    sig_parts = []
    for cid in cids:
        ch = characters_map.get(cid)
        if ch is None:
            sig_parts.append((cid, "", "", "", 0))
            continue
        img_p = resolve_image_path(ch)
        img_str = ""
        mtime_ns = 0
        if img_p is not None:
            img_str = os.path.normcase(os.path.normpath(str(img_p)))
            try:
                mtime_ns = img_p.stat().st_mtime_ns
            except OSError:
                mtime_ns = 0
        sig_parts.append((cid, ch.name, ch.color_key, img_str, mtime_ns))
    return tuple(sig_parts)


class CompositionThumbWidget(QWidget):
    """Fixed-footprint mini preview that zooms smoothly on hover without shifting layout."""

    clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._spec: Optional[dict] = None
        self._characters_map: Dict[str, CharacterAsset] = {}
        self._resolve_image_path: Callable[[CharacterAsset], Optional[Path]] = lambda _c: None
        self._cached_pm: Optional[QPixmap] = None
        self._cached_key: Optional[tuple] = None
        self._hovered = False
        self._pressed = False
        self._hover_scale = 0.86

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setToolTip(tr("comp_desk.thumb_tip"))

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(130)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim_value)

        self.apply_scale()

    def _on_anim_value(self, value) -> None:
        self._hover_scale = float(value)
        self.update()

    def apply_scale(self) -> None:
        s = theme_manager.scaled
        self.setFixedSize(s(82, 66), s(46, 38))
        self.setToolTip(tr("comp_desk.thumb_tip"))
        self._cached_pm = None
        self._cached_key = None
        self.update()

    def set_data(
        self,
        spec: Optional[dict],
        characters_map: Dict[str, CharacterAsset],
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    ) -> None:
        self._spec = spec
        self._characters_map = characters_map
        self._resolve_image_path = resolve_image_path
        self._cached_pm = None
        self._cached_key = None
        self.update()

    def _ensure_pixmap(self, dpr: float) -> Optional[QPixmap]:
        if self._spec is None:
            return None
        spec_json = json.dumps(normalize_spec(self._spec), sort_keys=True, ensure_ascii=False)
        char_sig = _spec_character_signature(
            self._spec, self._characters_map, self._resolve_image_path
        )
        key = (
            spec_json,
            self.width(),
            self.height(),
            round(dpr, 2),
            theme_manager.theme,
            i18n.language,
            char_sig,
        )
        if self._cached_pm is not None and self._cached_key == key:
            if key in _THUMB_PIXMAP_CACHE:
                _THUMB_PIXMAP_CACHE.move_to_end(key)
            return self._cached_pm
        shared = _THUMB_PIXMAP_CACHE.get(key)
        if shared is not None:
            _THUMB_PIXMAP_CACHE.move_to_end(key)
            self._cached_pm = shared
            self._cached_key = key
            return shared

        pw = max(1, int(round(self.width() * dpr)))
        ph = max(1, int(round(self.height() * dpr)))
        pm = QPixmap(pw, ph)
        pm.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pm)
        paint_composition(
            painter,
            QRectF(2, 2, pw - 4, ph - 4),
            self._spec,
            self._characters_map,
            self._resolve_image_path,
            show_labels=False,
            dpr=1.0,
            lang=i18n.language,
        )
        painter.end()
        pm.setDevicePixelRatio(dpr)
        if len(_THUMB_PIXMAP_CACHE) >= _MAX_THUMB_CACHE_ENTRIES:
            _THUMB_PIXMAP_CACHE.popitem(last=False)
        _THUMB_PIXMAP_CACHE[key] = pm
        self._cached_pm = pm
        self._cached_key = key
        return pm

    def paintEvent(self, event) -> None:  # type: ignore[override]
        if self._spec is None:
            return
        dpr = max(1.0, float(self.devicePixelRatioF()))
        pm = self._ensure_pixmap(dpr)
        if pm is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        w, h = float(self.width()), float(self.height())
        sw = w * self._hover_scale
        sh = h * self._hover_scale
        target = QRectF((w - sw) * 0.5, (h - sh) * 0.5, sw, sh)
        painter.drawPixmap(target, pm, QRectF(0, 0, pm.width(), pm.height()))

        if self._hovered:
            norm = normalize_spec(self._spec)
            frame = fit_frame_rect(
                target.adjusted(1.5, 1.5, -1.5, -1.5),
                norm["aspect_ratio"],
            )
            p = theme_manager.palette
            painter.setPen(QPen(QColor(p.comp_tag_text), 1.6))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(frame, 4.5, 4.5)
        painter.end()

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self._hovered = True
        self._anim.stop()
        self._anim.setStartValue(self._hover_scale)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hovered = False
        self._pressed = False
        self._anim.stop()
        self._anim.setStartValue(self._hover_scale)
        self._anim.setEndValue(0.86)
        self._anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            was = self._pressed
            self._pressed = False
            if was and self.rect().contains(event.position().toPoint()):
                self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class _LargeCompositionCanvas(QWidget):
    """High-DPI full diagram canvas used inside CompositionPreviewDialog."""

    def __init__(
        self,
        spec: dict,
        characters_map: Dict[str, CharacterAsset],
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._spec = spec
        self._characters_map = characters_map
        self._resolve_image_path = resolve_image_path
        self.setMinimumSize(640, 380)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        dpr = max(1.0, float(self.devicePixelRatioF()))
        bounds = QRectF(4, 4, self.width() - 8, self.height() - 8)
        paint_composition(
            painter,
            bounds,
            self._spec,
            self._characters_map,
            self._resolve_image_path,
            show_labels=True,
            dpr=dpr,
            lang=i18n.language,
        )
        painter.end()


class CompositionPreviewDialog(BaseStyledDialog):
    """Lightbox modal displaying the full-size composition diagram with Export & Edit actions."""

    edit_requested = Signal()

    def __init__(
        self,
        spec: dict,
        project: Optional[ScriptProject],
        characters_map: Dict[str, CharacterAsset],
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(tr("comp_desk.preview_title"), parent)
        self._spec = spec
        self._project = project
        self._characters_map = characters_map
        self._resolve_image_path = resolve_image_path
        self.resize(860, 580)

        self._canvas = _LargeCompositionCanvas(spec, characters_map, resolve_image_path, self)
        self.content_layout.addWidget(self._canvas, 1)

        summary_txt = format_composition_summary(spec, project, i18n.language) if project is not None else ""
        self._summary_lbl = QLabel(summary_txt, self)
        self._summary_lbl.setObjectName("CompSummaryLabel")
        self._summary_lbl.setWordWrap(True)
        self.content_layout.addWidget(self._summary_lbl)

        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(0, 4, 0, 0)
        btn_row.setSpacing(8)
        btn_row.addStretch(1)

        self._export_btn = QPushButton(tr("comp_desk.export_png"), self)
        self._export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._export_btn.clicked.connect(self._on_export_png)
        btn_row.addWidget(self._export_btn)

        self._edit_btn = QPushButton(tr("comp_desk.edit_in_desk"), self)
        self._edit_btn.setObjectName("PrimaryButton")
        self._edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._edit_btn.clicked.connect(self._on_edit)
        btn_row.addWidget(self._edit_btn)

        self._close_btn_footer = QPushButton(tr("comp_desk.close"), self)
        self._close_btn_footer.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn_footer.clicked.connect(self.reject)
        btn_row.addWidget(self._close_btn_footer)

        self.content_layout.addLayout(btn_row)

    def _on_edit(self) -> None:
        self.accept()
        self.edit_requested.emit()

    def _on_export_png(self) -> None:
        norm = normalize_spec(self._spec)
        default_name = f"composition_{norm['template']}.png"
        path_str, _ = QFileDialog.getSaveFileName(
            self,
            tr("comp_desk.export_title"),
            default_name,
            "PNG Image (*.png)",
        )
        if not path_str:
            return
        if not path_str.lower().endswith(".png"):
            path_str += ".png"
        img = render_composition_qimage(
            norm,
            self._characters_map,
            self._resolve_image_path,
            width=1280,
            show_labels=True,
            lang=i18n.language,
        )
        if img.save(path_str, "PNG"):
            StyledMessageDialog.info(
                self,
                tr("comp_desk.export_title"),
                tr("comp_desk.export_done", path=path_str),
            )
        else:
            StyledMessageDialog.warning(
                self,
                tr("common.warning"),
                tr("comp_desk.export_failed"),
            )
