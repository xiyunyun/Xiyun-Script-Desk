"""Hover-zoom mini thumbnail widget and click-to-enlarge preview dialog for compositions."""

from __future__ import annotations

from collections import OrderedDict
import json
import os
from pathlib import Path
from typing import Callable, Dict, List, OrderedDict as OrderedDictType, Optional
import weakref

from PySide6.QtCore import QEasingCurve, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QKeyEvent, QKeySequence, QMouseEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from core.composition import extract_spec_character_ids, format_composition_summary, normalize_spec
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
_THUMB_CACHE_EPOCH = 0
_THUMBS_PER_TICK = 3


class _ThumbRenderScheduler:
    """Viewport-prioritized budgeted thumbnail renderer (max 3 renders per event-loop tick)."""

    def __init__(self) -> None:
        self._queue: List[weakref.ref[CompositionThumbWidget]] = []
        self._timer: Optional[QTimer] = None

    def _ensure_timer(self) -> QTimer:
        if self._timer is None:
            self._timer = QTimer()
            self._timer.setSingleShot(True)
            self._timer.setInterval(0)
            self._timer.timeout.connect(self._flush_tick)
        return self._timer

    def enqueue(self, widget: CompositionThumbWidget) -> None:
        if widget._render_queued:
            return
        widget._render_queued = True
        self._queue.append(weakref.ref(widget))
        timer = self._ensure_timer()
        if not timer.isActive():
            timer.start()

    def _flush_tick(self) -> None:
        if not self._queue:
            return
        alive: List[CompositionThumbWidget] = []
        for ref in self._queue:
            w = ref()
            if w is None or w._spec is None:
                continue
            try:
                if not w.isVisible() or w.visibleRegion().isEmpty():
                    w._render_queued = False
                    continue
            except RuntimeError:
                continue
            alive.append(w)

        rendered = 0
        remaining: List[weakref.ref[CompositionThumbWidget]] = []
        for w in alive:
            if rendered >= _THUMBS_PER_TICK:
                remaining.append(weakref.ref(w))
                continue
            w._render_queued = False
            try:
                dpr = max(1.0, float(w.devicePixelRatioF()))
                w._ensure_pixmap(dpr)
                w.update()
                rendered += 1
            except RuntimeError:
                continue

        self._queue = remaining
        if self._queue:
            timer = self._ensure_timer()
            if not timer.isActive():
                timer.start()


_THUMB_SCHEDULER = _ThumbRenderScheduler()


def clear_composition_thumb_cache() -> None:
    """Clear the shared module-level LRU cache for composition thumbnails."""
    global _THUMB_CACHE_EPOCH
    _THUMB_CACHE_EPOCH += 1
    _THUMB_PIXMAP_CACHE.clear()


def _spec_character_signature(
    spec: dict,
    characters_map: Dict[str, CharacterAsset],
    resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
) -> tuple:
    norm = normalize_spec(spec)
    cids = extract_spec_character_ids(norm)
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
        self._cached_env_key: Optional[tuple] = None
        self._spec_json_cache: Optional[str] = None
        self._char_sig_cache: Optional[tuple] = None
        self._render_queued = False
        self._hovered = False
        self._pressed = False
        self._search_highlighted = False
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

    def set_search_highlighted(self, highlighted: bool) -> None:
        val = bool(highlighted)
        if self._search_highlighted == val:
            return
        self._search_highlighted = val
        self.update()

    def _on_anim_value(self, value) -> None:
        self._hover_scale = float(value)
        self.update()

    def apply_scale(self) -> None:
        s = theme_manager.scaled
        self.setFixedSize(s(82, 66), s(46, 38))
        self.setToolTip(tr("comp_desk.thumb_tip"))
        self._cached_pm = None
        self._cached_key = None
        self._cached_env_key = None
        self._render_queued = False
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
        self._cached_env_key = None
        self._spec_json_cache = None
        self._char_sig_cache = None
        self._render_queued = False
        self.update()

    def _env_key(self, dpr: float) -> tuple:
        return (
            self.width(),
            self.height(),
            round(dpr, 2),
            theme_manager.theme,
            i18n.language,
            _THUMB_CACHE_EPOCH,
        )

    def _fast_cached_pixmap(self, dpr: float) -> Optional[QPixmap]:
        if self._cached_pm is not None and self._cached_env_key == self._env_key(dpr):
            return self._cached_pm
        return None

    def _compute_cache_key(self, dpr: float) -> tuple:
        assert self._spec is not None
        if self._spec_json_cache is None:
            self._spec_json_cache = json.dumps(
                normalize_spec(self._spec), sort_keys=True, ensure_ascii=False
            )
        if self._char_sig_cache is None:
            self._char_sig_cache = _spec_character_signature(
                self._spec, self._characters_map, self._resolve_image_path
            )
        return (
            self._spec_json_cache,
            self.width(),
            self.height(),
            round(dpr, 2),
            theme_manager.theme,
            i18n.language,
            self._char_sig_cache,
        )

    def _ensure_pixmap(self, dpr: float) -> Optional[QPixmap]:
        if self._spec is None:
            return None
        fast = self._fast_cached_pixmap(dpr)
        if fast is not None:
            return fast
        key = self._compute_cache_key(dpr)
        env_key = self._env_key(dpr)
        shared = _THUMB_PIXMAP_CACHE.get(key)
        if shared is not None:
            _THUMB_PIXMAP_CACHE.move_to_end(key)
            self._cached_pm = shared
            self._cached_key = key
            self._cached_env_key = env_key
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
        self._cached_env_key = env_key
        return pm

    def paintEvent(self, event) -> None:  # type: ignore[override]
        if self._spec is None:
            return
        dpr = max(1.0, float(self.devicePixelRatioF()))
        pm = self._fast_cached_pixmap(dpr)
        if pm is None:
            key = self._compute_cache_key(dpr)
            shared = _THUMB_PIXMAP_CACHE.get(key)
            if shared is not None:
                _THUMB_PIXMAP_CACHE.move_to_end(key)
                self._cached_pm = shared
                self._cached_key = key
                self._cached_env_key = self._env_key(dpr)
                pm = shared
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        w, h = float(self.width()), float(self.height())
        sw = w * self._hover_scale
        sh = h * self._hover_scale
        target = QRectF((w - sw) * 0.5, (h - sh) * 0.5, sw, sh)
        if pm is None:
            p = theme_manager.palette
            norm = normalize_spec(self._spec)
            frame = fit_frame_rect(target.adjusted(1.5, 1.5, -1.5, -1.5), norm["aspect_ratio"])
            painter.setPen(QPen(QColor(p.surface_border), 1.0))
            painter.setBrush(QColor(p.surface_hover))
            painter.drawRoundedRect(frame, 4.0, 4.0)
            painter.end()
            _THUMB_SCHEDULER.enqueue(self)
            return

        painter.drawPixmap(target, pm, QRectF(0, 0, pm.width(), pm.height()))

        if self._search_highlighted or self._hovered:
            norm = normalize_spec(self._spec)
            frame = fit_frame_rect(
                target.adjusted(1.5, 1.5, -1.5, -1.5),
                norm["aspect_ratio"],
            )
            p = theme_manager.palette
            if self._search_highlighted:
                bd = QColor("#F5C451" if theme_manager.theme == "dark" else "#D98A16")
                painter.setPen(QPen(bd, 2.2))
            else:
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
        resolve_source_image_path: Optional[Callable[[CharacterAsset], Optional[Path]]] = None,
    ) -> None:
        super().__init__(parent)
        self._spec = spec
        self._characters_map = characters_map
        self._resolve_image_path = resolve_image_path
        self._resolve_source_image_path = resolve_source_image_path
        self._clean_mode = False
        self.setMinimumSize(640, 380)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_clean_mode(self, clean: bool) -> None:
        self._clean_mode = bool(clean)
        self.update()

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
            clean_mode=self._clean_mode,
            resolve_source_image_path=self._resolve_source_image_path,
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
        resolve_source_image_path: Optional[Callable[[CharacterAsset], Optional[Path]]] = None,
    ) -> None:
        super().__init__(tr("comp_desk.preview_title"), parent)
        self._spec = spec
        self._project = project
        self._characters_map = characters_map
        self._resolve_image_path = resolve_image_path
        self._resolve_source_image_path = resolve_source_image_path
        self.resize(860, 580)

        self._canvas = _LargeCompositionCanvas(
            spec,
            characters_map,
            resolve_image_path,
            self,
            resolve_source_image_path=resolve_source_image_path,
        )
        self.content_layout.addWidget(self._canvas, 1)

        summary_txt = format_composition_summary(spec, project, i18n.language) if project is not None else ""
        self._summary_lbl = QLabel(summary_txt, self)
        self._summary_lbl.setObjectName("CompSummaryLabel")
        self._summary_lbl.setWordWrap(True)
        self.content_layout.addWidget(self._summary_lbl)

        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(0, 4, 0, 0)
        btn_row.setSpacing(8)

        self._clean_chk = QCheckBox(tr("comp_desk.clean_export"), self)
        self._clean_chk.setToolTip(tr("comp_desk.clean_export_tip"))
        self._clean_chk.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._clean_chk.toggled.connect(self._canvas.set_clean_mode)
        btn_row.addWidget(self._clean_chk)
        btn_row.addStretch(1)

        self._copy_flash_timer = QTimer(self)
        self._copy_flash_timer.setSingleShot(True)
        self._copy_flash_timer.timeout.connect(self._restore_copy_btn_label)

        self._copy_btn = QPushButton(tr("comp_desk.copy_png"), self)
        self._copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._copy_btn.setToolTip(tr("comp_desk.copy_png_tip"))
        self._copy_btn.clicked.connect(self._on_copy_png)
        btn_row.addWidget(self._copy_btn)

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

    def _restore_copy_btn_label(self) -> None:
        self._copy_btn.setText(tr("comp_desk.copy_png"))

    def _on_copy_png(self) -> None:
        norm = normalize_spec(self._spec)
        img = render_composition_qimage(
            norm,
            self._characters_map,
            self._resolve_image_path,
            width=1280,
            show_labels=True,
            lang=i18n.language,
            clean_mode=self._clean_chk.isChecked(),
            resolve_source_image_path=self._resolve_source_image_path,
        )
        clipboard = QApplication.clipboard()
        if clipboard is not None and not img.isNull():
            clipboard.setImage(img)
            self._copy_btn.setText(tr("comp_desk.copied_png"))
            self._copy_flash_timer.start(1400)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        if event.matches(QKeySequence.StandardKey.Copy) or (
            bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            and event.key() == Qt.Key.Key_C
        ):
            self._on_copy_png()
            event.accept()
            return
        super().keyPressEvent(event)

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
            clean_mode=self._clean_chk.isChecked(),
            resolve_source_image_path=self._resolve_source_image_path,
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
