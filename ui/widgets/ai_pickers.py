"""Reusable AI drawer picker overlays, composer pills, session history & input widgets."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Dict, List, Optional

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import (
    QFocusEvent,
    QFontMetrics,
    QGuiApplication,
    QInputMethodEvent,
    QKeyEvent,
    QMouseEvent,
    QPainter,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.ai_context import ImageCandidates
from core.ai_sessions import ChatSession
from core.ai_skills import AISkill
from core.i18n import asset_category_label, i18n, tr
from core.models import BUILTIN_ASSET_CATEGORIES, CharacterAsset
from ui.icons import get_icon
from ui.theme import get_character_color, theme_manager
from ui.widgets.avatar_label import render_avatar_pixmap
from ui.widgets.hover_button import HoverIconButton
from ui.widgets.persistent_popup import PersistentOverlay


class _FlowLayout(QLayout):
    """Minimal wrapping flow layout for multi-select Skill tag pills inside the composer."""

    def __init__(self, parent: Optional[QWidget] = None, spacing: int = 5) -> None:
        super().__init__(parent)
        self._items: List[QLayoutItem] = []
        self._h_space = spacing
        self._v_space = spacing

    def addItem(self, item: QLayoutItem) -> None:  # type: ignore[override]
        self._items.append(item)

    def count(self) -> int:  # type: ignore[override]
        return len(self._items)

    def itemAt(self, index: int) -> Optional[QLayoutItem]:  # type: ignore[override]
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int) -> Optional[QLayoutItem]:  # type: ignore[override]
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self) -> Qt.Orientation:  # type: ignore[override]
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # type: ignore[override]
        return True

    def heightForWidth(self, width: int) -> int:  # type: ignore[override]
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:  # type: ignore[override]
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:  # type: ignore[override]
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # type: ignore[override]
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        size += QSize(m.left() + m.right(), m.top() + m.bottom())
        return size

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        m = self.contentsMargins()
        eff = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x = eff.x()
        y = eff.y()
        line_h = 0
        for item in self._items:
            sz = item.sizeHint()
            next_x = x + sz.width()
            if line_h > 0 and next_x > eff.right() + 1:
                x = eff.x()
                y = y + line_h + self._v_space
                next_x = x + sz.width()
                line_h = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), sz))
            x = next_x + self._h_space
            line_h = max(line_h, sz.height())
        return y + line_h - rect.y() + m.bottom()


class _SkillTagPill(QFrame):
    """Removable Skill tag pill rendered directly inside the composer input box."""

    remove_requested = Signal(str)

    def __init__(self, skill: AISkill, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.skill_id = skill.id
        self.setObjectName("AISkillTagPill")
        self.setToolTip(skill.description or skill.name)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(7, 2, 4, 2)
        lay.setSpacing(4)

        self._icon_lbl = QLabel(self)
        self._icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._icon_lbl)

        self._text_lbl = QLabel(skill.name, self)
        self._text_lbl.setObjectName("AISkillTagLabel")
        lay.addWidget(self._text_lbl)

        self._rm_btn = QToolButton(self)
        self._rm_btn.setObjectName("AISkillTagRemove")
        self._rm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._rm_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._rm_btn.setFixedSize(16, 16)
        self._rm_btn.clicked.connect(lambda: self.remove_requested.emit(self.skill_id))
        lay.addWidget(self._rm_btn)

        self.apply_theme()

    def apply_theme(self) -> None:
        p = theme_manager.palette
        ic_sz = theme_manager.scaled(11, 9)
        rm_sz = theme_manager.scaled(16, 13)
        self._icon_lbl.setPixmap(get_icon("wand", p.accent, ic_sz, self).pixmap(QSize(ic_sz, ic_sz)))
        self._rm_btn.setFixedSize(rm_sz, rm_sz)
        self._rm_btn.setIconSize(QSize(max(8, ic_sz - 1), max(8, ic_sz - 1)))
        self._rm_btn.setIcon(get_icon("win_close", p.text_secondary, max(8, ic_sz - 1), self))


class _RefImageTagPill(QFrame):
    """Numbered reference image pill (#1 雾宁) rendered inside the composer box."""

    clicked = Signal()
    remove_requested = Signal(str)

    def __init__(
        self,
        ref_key: str,
        index: int,
        label: str,
        avatar_path: Optional[Path] = None,
        fallback_color: str = "#6B9AC4",
        is_comp: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.ref_key = ref_key
        self._label_text = label
        self._avatar_path = avatar_path
        self._fallback_color = fallback_color
        self._is_comp = is_comp
        self.setObjectName("AIRefImagePill")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"#{index} {label}")

        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 2)
        lay.setSpacing(4)

        self._idx_lbl = QLabel(f"#{index}", self)
        self._idx_lbl.setObjectName("AIRefIndexBadge")
        self._idx_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._idx_lbl)

        self._thumb_lbl = QLabel(self)
        self._thumb_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._thumb_lbl)

        self._text_lbl = QLabel(label, self)
        self._text_lbl.setObjectName("AIRefImageLabel")
        lay.addWidget(self._text_lbl)

        self._rm_btn = QToolButton(self)
        self._rm_btn.setObjectName("AIRefImageRemove")
        self._rm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._rm_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._rm_btn.setToolTip(tr("ai.ref_remove_tip"))
        self._rm_btn.clicked.connect(lambda: self.remove_requested.emit(self.ref_key))
        lay.addWidget(self._rm_btn)

        self.apply_theme()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if child is not self._rm_btn:
                self.clicked.emit()
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def apply_theme(self) -> None:
        p = theme_manager.palette
        ic_sz = theme_manager.scaled(11, 9)
        thumb_sz = theme_manager.scaled(16, 13)
        rm_sz = theme_manager.scaled(16, 13)
        self._thumb_lbl.setFixedSize(thumb_sz, thumb_sz)
        if self._is_comp:
            fg = "#7EDBC0" if p.name == "dark" else "#1B6B55"
            self._thumb_lbl.setPixmap(get_icon("composition", fg, ic_sz + 1, self).pixmap(QSize(ic_sz + 1, ic_sz + 1)))
        else:
            dpr = max(1.0, float(self.devicePixelRatioF()))
            pm = render_avatar_pixmap(
                self._avatar_path,
                thumb_sz,
                max(3, thumb_sz // 4),
                dpr,
                fallback_color=self._fallback_color,
                fallback_char=(self._label_text[:1] or "?"),
            )
            self._thumb_lbl.setPixmap(pm)
        self._rm_btn.setFixedSize(rm_sz, rm_sz)
        self._rm_btn.setIconSize(QSize(max(8, ic_sz - 1), max(8, ic_sz - 1)))
        self._rm_btn.setIcon(get_icon("win_close", p.text_secondary, max(8, ic_sz - 1), self))


class _RefCandidateRow(QFrame):
    """Clickable character or composition blueprint row inside _RefImagePickerOverlay."""

    clicked = Signal(str)

    def __init__(
        self,
        ref_key: str,
        title: str,
        subtitle: str = "",
        avatar_path: Optional[Path] = None,
        fallback_color: str = "#6B9AC4",
        is_comp: bool = False,
        selected_index: int = 0,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.ref_key = ref_key
        self.setObjectName("AIRefPickerRow")
        self.setProperty("active", "true" if selected_index > 0 else "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        p = theme_manager.palette
        is_dark = p.name == "dark"
        lay = QHBoxLayout(self)
        lay.setContentsMargins(7, 5, 7, 5)
        lay.setSpacing(7)

        thumb_sz = theme_manager.scaled(22, 18)
        thumb = QLabel(self)
        thumb.setFixedSize(thumb_sz, thumb_sz)
        thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if is_comp:
            fg = "#7EDBC0" if (selected_index > 0 and is_dark) else ("#1B6B55" if selected_index > 0 else p.text_secondary)
            ic_s = theme_manager.scaled(14, 12)
            thumb.setPixmap(get_icon("composition", fg, ic_s, self).pixmap(QSize(ic_s, ic_s)))
        else:
            dpr = max(1.0, float(self.devicePixelRatioF()))
            thumb.setPixmap(
                render_avatar_pixmap(
                    avatar_path,
                    thumb_sz,
                    max(4, thumb_sz // 4),
                    dpr,
                    fallback_color=fallback_color,
                    fallback_char=(title[:1] or "?"),
                )
            )
        lay.addWidget(thumb, 0)

        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        t_lbl = QLabel(title, self)
        t_lbl.setMinimumWidth(0)
        t_color = ("#7EDBC0" if is_dark else "#1B6B55") if selected_index > 0 else p.text_primary
        t_lbl.setStyleSheet(f"font-size: 12px; font-weight: {'700' if selected_index > 0 else '500'}; color: {t_color};")
        col.addWidget(t_lbl)
        if subtitle:
            s_lbl = QLabel(subtitle, self)
            s_lbl.setMinimumWidth(0)
            s_lbl.setStyleSheet(f"font-size: 10.5px; color: {p.text_muted};")
            col.addWidget(s_lbl)
        lay.addLayout(col, 1)

        if selected_index > 0:
            badge = QLabel(f"#{selected_index}", self)
            badge.setObjectName("AIRefIndexBadge")
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(badge, 0)
        else:
            plus = QLabel("+", self)
            plus.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {p.text_muted}; padding: 0 3px;")
            lay.addWidget(plus, 0)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.ref_key)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class _RefImagePickerOverlay(PersistentOverlay):
    """Screenshot-safe ordered reference image selector overlay (#1, #2, ...)."""

    ref_toggled = Signal(str)
    ref_moved = Signal(str, int)
    ref_removed = Signal(str)
    fill_scene_requested = Signal()
    clear_all_requested = Signal()

    def __init__(self, host_window: QWidget, anchor: QWidget) -> None:
        super().__init__(host_window, anchor=anchor)
        self._auto_destroy_on_close = True
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 4, 6, 8)
        outer.setSpacing(0)

        self._surface = QFrame(self)
        self._surface.setObjectName("PersistentMenu")

        surf_lay = QVBoxLayout(self._surface)
        surf_lay.setContentsMargins(6, 6, 6, 6)
        surf_lay.setSpacing(4)

        self._scroll = QScrollArea(self._surface)
        self._scroll.setObjectName("TransparentScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._host = QWidget(self._scroll)
        self._host.setObjectName("TransparentHost")
        self._lay = QVBoxLayout(self._host)
        self._lay.setContentsMargins(1, 1, 1, 1)
        self._lay.setSpacing(3)
        self._lay.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self._scroll.setWidget(self._host)
        surf_lay.addWidget(self._scroll)
        outer.addWidget(self._surface)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        self._paint_soft_shadow(painter, self._surface, radius=float(theme_manager.scaled(10, 6)))
        painter.end()
        super().paintEvent(event)

    def _clear_rows(self) -> None:
        while self._lay.count():
            item = self._lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
            elif item.layout() is not None:
                sub = item.layout()
                while sub.count():
                    si = sub.takeAt(0)
                    sw = si.widget()
                    if sw is not None:
                        sw.hide()
                        sw.setParent(None)
                        sw.deleteLater()
                sub.deleteLater()

    def populate(
        self,
        candidates: ImageCandidates,
        selected_refs: List[str],
        resolve_char_thumb: Callable[[CharacterAsset], Optional[Path]],
        width: int = 340,
        anchor: Optional[QWidget] = None,
    ) -> None:
        self._clear_rows()
        p = theme_manager.palette
        is_dark = p.name == "dark"
        selected_pos = {rk: idx for idx, rk in enumerate(selected_refs, start=1)}
        char_by_id = {ch.id: (ch, src) for ch, src in candidates.all_chars}
        comp_by_id = {blk.id: (row_num, blk, summary) for row_num, blk, summary in candidates.comp_blocks}

        # Top header: Send Order + Quick actions
        hdr_row = QHBoxLayout()
        hdr_row.setContentsMargins(4, 2, 2, 2)
        hdr_row.setSpacing(5)
        hdr_lbl = QLabel(tr("ai.ref_picker_selected_hdr"), self._host)
        hdr_lbl.setObjectName("PersistentMenuSection")
        hdr_row.addWidget(hdr_lbl, 1)

        fill_btn = QToolButton(self._host)
        fill_btn.setObjectName("AIRefPickerActionBtn")
        fill_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        fill_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        fill_btn.setText(tr("ai.ref_picker_fill_scene"))
        fill_btn.setEnabled(bool(candidates.scene_char_ids))
        fill_btn.clicked.connect(self.fill_scene_requested.emit)
        hdr_row.addWidget(fill_btn, 0)

        if selected_refs:
            clr_btn = QToolButton(self._host)
            clr_btn.setObjectName("AIRefPickerActionBtn")
            clr_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            clr_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            clr_btn.setText(tr("ai.ref_picker_clear"))
            clr_btn.clicked.connect(self.clear_all_requested.emit)
            hdr_row.addWidget(clr_btn, 0)
        self._lay.addLayout(hdr_row)

        if not selected_refs:
            empty = QLabel(tr("ai.ref_picker_empty_hint"), self._host)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet(f"color: {p.text_muted}; font-size: 11px; padding: 8px 6px;")
            self._lay.addWidget(empty)
        else:
            total = len(selected_refs)
            thumb_sz = theme_manager.scaled(22, 18)
            ic_sm = theme_manager.scaled(12, 10)
            for idx, ref_key in enumerate(selected_refs, start=1):
                row_f = QFrame(self._host)
                row_f.setObjectName("AIRefPickerRow")
                row_f.setProperty("active", "true")
                rl = QHBoxLayout(row_f)
                rl.setContentsMargins(6, 4, 4, 4)
                rl.setSpacing(6)

                badge = QLabel(f"#{idx}", row_f)
                badge.setObjectName("AIRefIndexBadge")
                badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
                rl.addWidget(badge, 0)

                thumb = QLabel(row_f)
                thumb.setFixedSize(thumb_sz, thumb_sz)
                thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
                label_txt = ref_key
                if ref_key.startswith("char:"):
                    hit = char_by_id.get(ref_key[5:])
                    if hit is not None:
                        ch, src = hit
                        label_txt = ch.name or ch.alias or ch.id
                        dpr = max(1.0, float(self.devicePixelRatioF()))
                        thumb.setPixmap(
                            render_avatar_pixmap(
                                resolve_char_thumb(ch) or src,
                                thumb_sz,
                                max(4, thumb_sz // 4),
                                dpr,
                                fallback_color=get_character_color(ch.color_key),
                                fallback_char=(label_txt[:1] or "?"),
                            )
                        )
                elif ref_key.startswith("comp:"):
                    chit = comp_by_id.get(ref_key[5:])
                    if chit is not None:
                        rn, blk, _summ = chit
                        kl = (
                            ("Composition" if blk.type == "composition" else "Camera")
                            if i18n.language == "en"
                            else (
                                ("構図" if blk.type == "composition" else "カメラ")
                                if i18n.language == "ja"
                                else ("构图" if blk.type == "composition" else "镜头")
                            )
                        )
                        label_txt = f"#{rn} {kl}"
                    fg = "#7EDBC0" if is_dark else "#1B6B55"
                    thumb.setPixmap(get_icon("composition", fg, ic_sm + 2, row_f).pixmap(QSize(ic_sm + 2, ic_sm + 2)))
                rl.addWidget(thumb, 0)

                name_lbl = QLabel(label_txt, row_f)
                name_lbl.setMinimumWidth(0)
                fg = "#7EDBC0" if is_dark else "#1B6B55"
                name_lbl.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {fg};")
                rl.addWidget(name_lbl, 1)

                up_btn = HoverIconButton("chevron_up", size=12, parent=row_f)
                up_btn.setToolTip(tr("ai.ref_move_up_tip"))
                up_btn.setEnabled(idx > 1)
                up_btn.clicked.connect(lambda _c=False, rk=ref_key: self.ref_moved.emit(rk, -1))
                rl.addWidget(up_btn, 0)

                dn_btn = HoverIconButton("chevron_down", size=12, parent=row_f)
                dn_btn.setToolTip(tr("ai.ref_move_down_tip"))
                dn_btn.setEnabled(idx < total)
                dn_btn.clicked.connect(lambda _c=False, rk=ref_key: self.ref_moved.emit(rk, 1))
                rl.addWidget(dn_btn, 0)

                rm_btn = HoverIconButton("win_close", size=11, danger=True, parent=row_f)
                rm_btn.setToolTip(tr("ai.ref_remove_tip"))
                rm_btn.clicked.connect(lambda _c=False, rk=ref_key: self.ref_removed.emit(rk))
                rl.addWidget(rm_btn, 0)

                self._lay.addWidget(row_f)

        # Separator + Cast library section
        sep1 = QFrame(self._host)
        sep1.setFrameShape(QFrame.Shape.HLine)
        sep1.setFixedHeight(1)
        sep1.setStyleSheet(f"background-color: {p.divider}; border: none; margin: 3px 2px;")
        self._lay.addWidget(sep1)

        chars_hdr = QLabel(tr("ai.ref_picker_chars_hdr"), self._host)
        chars_hdr.setObjectName("PersistentMenuSection")
        self._lay.addWidget(chars_hdr)

        if not candidates.all_chars:
            no_ch = QLabel(tr("ai.ref_picker_no_chars"), self._host)
            no_ch.setStyleSheet(f"color: {p.text_muted}; font-size: 11px; padding: 6px 8px;")
            self._lay.addWidget(no_ch)
        else:
            grouped: Dict[str, List[tuple]] = {}
            for pair in candidates.all_chars:
                grouped.setdefault(pair[0].category, []).append(pair)
            ordered_cats = [c for c in BUILTIN_ASSET_CATEGORIES if c in grouped] + [
                c for c in grouped.keys() if c not in BUILTIN_ASSET_CATEGORIES
            ]
            show_groups = len(ordered_cats) > 1
            for cat in ordered_cats:
                if show_groups:
                    cat_hdr = QLabel(f"{asset_category_label(cat)} ({len(grouped[cat])})", self._host)
                    cat_hdr.setStyleSheet(
                        f"color: {p.text_muted}; font-size: 10.5px; font-weight: 700; padding: 4px 6px 1px 6px;"
                    )
                    self._lay.addWidget(cat_hdr)
                for ch, src in grouped[cat]:
                    rk = f"char:{ch.id}"
                    title = ch.name or ch.alias or ch.id
                    sub = ch.alias.strip()
                    row = _RefCandidateRow(
                        rk,
                        title=title,
                        subtitle=sub,
                        avatar_path=resolve_char_thumb(ch) or src,
                        fallback_color=get_character_color(ch.color_key),
                        is_comp=False,
                        selected_index=selected_pos.get(rk, 0),
                        parent=self._host,
                    )
                    row.clicked.connect(self.ref_toggled.emit)
                    self._lay.addWidget(row)

        # Optional Composition blueprints section (ONLY shown if project has any)
        if candidates.comp_blocks:
            sep2 = QFrame(self._host)
            sep2.setFrameShape(QFrame.Shape.HLine)
            sep2.setFixedHeight(1)
            sep2.setStyleSheet(f"background-color: {p.divider}; border: none; margin: 3px 2px;")
            self._lay.addWidget(sep2)

            comps_hdr = QLabel(tr("ai.ref_picker_comps_hdr"), self._host)
            comps_hdr.setObjectName("PersistentMenuSection")
            self._lay.addWidget(comps_hdr)

            for row_num, blk, summary in candidates.comp_blocks:
                rk = f"comp:{blk.id}"
                kl = (
                    ("Composition" if blk.type == "composition" else "Camera")
                    if i18n.language == "en"
                    else (
                        ("構図" if blk.type == "composition" else "カメラ")
                        if i18n.language == "ja"
                        else ("构图" if blk.type == "composition" else "镜头")
                    )
                )
                short_sum = (summary[:30] + "…") if len(summary) > 31 else summary
                row = _RefCandidateRow(
                    rk,
                    title=f"#{row_num} {kl}",
                    subtitle=short_sum,
                    is_comp=True,
                    selected_index=selected_pos.get(rk, 0),
                    parent=self._host,
                )
                row.clicked.connect(self.ref_toggled.emit)
                self._lay.addWidget(row)

        # Ensure newly added children of an already-visible scroll host are shown BEFORE measuring.
        margins = self._lay.contentsMargins()
        spacing = max(0, self._lay.spacing())
        measured_sum = margins.top() + margins.bottom()
        count = self._lay.count()
        for idx_i in range(count):
            it = self._lay.itemAt(idx_i)
            w = it.widget()
            if w is not None:
                w.show()
                h = max(w.sizeHint().height(), w.minimumSizeHint().height(), w.minimumHeight())
            elif it.layout() is not None:
                sub = it.layout()
                for j in range(sub.count()):
                    sw = sub.itemAt(j).widget()
                    if sw is not None:
                        sw.show()
                h = max(sub.sizeHint().height(), sub.minimumSize().height())
            else:
                h = 0
            measured_sum += h + (spacing if idx_i < count - 1 else 0)

        self._lay.invalidate()
        self._lay.activate()
        self._host.updateGeometry()
        self._host.adjustSize()
        measured_h = max(
            measured_sum,
            self._lay.minimumSize().height(),
            self._lay.sizeHint().height(),
            self._host.minimumSizeHint().height(),
            self._host.sizeHint().height(),
        )
        target_w = max(310, min(370, width))
        target_h = max(120, min(430, measured_h + 20))
        self._surface.setFixedSize(target_w, target_h)
        self.adjustSize()
        if anchor is not None:
            self.position_near(anchor, prefer_above=True, offset_y=6)


class _SessionRow(QFrame):
    """Clickable saved conversation row inside _SessionHistoryOverlay with inline delete."""

    selected = Signal(str)
    delete_requested = Signal(str)

    def __init__(self, session: ChatSession, is_active: bool, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.session_id = session.id
        self.setObjectName("AISessionRow")
        self.setProperty("active", "true" if is_active else "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 6, 5, 6)
        lay.setSpacing(6)

        p = theme_manager.palette
        if is_active:
            chk = QLabel(self)
            chk.setFixedSize(14, 14)
            chk.setPixmap(get_icon("check", p.accent, 13, self).pixmap(QSize(13, 13)))
            lay.addWidget(chk, 0)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(1)
        title_lbl = QLabel(session.title, self)
        title_lbl.setStyleSheet(
            f"font-size: 12px; font-weight: {'700' if is_active else '600'}; "
            f"color: {p.accent if is_active else p.text_primary};"
        )
        title_lbl.setMinimumWidth(0)
        meta_lbl = QLabel(tr("ai.session_msg_count", count=len(session.messages)), self)
        meta_lbl.setStyleSheet(f"font-size: 10.5px; color: {p.text_muted};")
        text_col.addWidget(title_lbl)
        text_col.addWidget(meta_lbl)
        lay.addLayout(text_col, 1)

        self._del_btn = HoverIconButton(
            "trash", size=12, normal_color_attr="text_muted", danger=True, parent=self
        )
        self._del_btn.setToolTip(tr("ai.session_delete_title"))
        self._del_btn.clicked.connect(lambda: self.delete_requested.emit(self.session_id))
        lay.addWidget(self._del_btn, 0)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if child is not self._del_btn:
                self.selected.emit(self.session_id)
                event.accept()
                return
        super().mouseReleaseEvent(event)


class _SessionHistoryOverlay(PersistentOverlay):
    """Screenshot-safe floating history list showing saved project conversations."""

    session_selected = Signal(str)
    session_delete_requested = Signal(str)

    def __init__(self, host_window: QWidget, anchor: QWidget) -> None:
        super().__init__(host_window, anchor=anchor)
        self._auto_destroy_on_close = True
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 4, 6, 8)
        outer.setSpacing(0)

        self._surface = QFrame(self)
        self._surface.setObjectName("PersistentMenu")

        surf_lay = QVBoxLayout(self._surface)
        surf_lay.setContentsMargins(6, 6, 6, 6)
        surf_lay.setSpacing(4)

        hdr = QLabel(tr("ai.session_history_section"), self._surface)
        hdr.setObjectName("PersistentMenuSection")
        surf_lay.addWidget(hdr)

        self._scroll = QScrollArea(self._surface)
        self._scroll.setObjectName("TransparentScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._host = QWidget(self._scroll)
        self._host.setObjectName("TransparentHost")
        self._lay = QVBoxLayout(self._host)
        self._lay.setContentsMargins(1, 1, 1, 1)
        self._lay.setSpacing(3)
        self._lay.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self._scroll.setWidget(self._host)
        surf_lay.addWidget(self._scroll)
        outer.addWidget(self._surface)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        self._paint_soft_shadow(painter, self._surface, radius=float(theme_manager.scaled(10, 6)))
        painter.end()
        super().paintEvent(event)

    def populate(self, sessions: List[ChatSession], active_id: str, width: int) -> None:
        saved = [s for s in sessions if s.messages]
        if not saved:
            empty = QLabel(tr("ai.session_empty_history"), self._host)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet(f"color: {theme_manager.palette.text_muted}; padding: 14px;")
            self._lay.addWidget(empty)
        else:
            for sess in sorted(saved, key=lambda s: s.updated_at, reverse=True):
                row = _SessionRow(sess, is_active=(sess.id == active_id), parent=self._host)
                row.selected.connect(self._on_pick)
                row.delete_requested.connect(self._on_delete)
                self._lay.addWidget(row)
        self._lay.activate()
        self._host.adjustSize()
        target_w = max(250, min(380, width))
        target_h = max(72, min(340, self._host.sizeHint().height() + 44))
        self._surface.setFixedSize(target_w, target_h)
        self.adjustSize()

    def _on_pick(self, sid: str) -> None:
        self.dismiss_tree()
        self.session_selected.emit(sid)

    def _on_delete(self, sid: str) -> None:
        self.dismiss_tree()
        self.session_delete_requested.emit(sid)


class _ContextSelectorBar(QFrame):
    """High-readability full-width bar clearly showing the active/pinned scene read by AI."""

    clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("AIContextBar")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(0)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(7, 5, 8, 5)
        lay.setSpacing(7)

        self._badge_lbl = QLabel(self)
        self._badge_lbl.setObjectName("AIContextBadge")
        self._badge_lbl.setProperty("pinned", "false")
        lay.addWidget(self._badge_lbl, 0)

        self._title_lbl = QLabel(self)
        self._title_lbl.setObjectName("AIContextTitle")
        self._title_lbl.setMinimumWidth(0)
        lay.addWidget(self._title_lbl, 1)

        self._meta_lbl = QLabel(self)
        self._meta_lbl.setObjectName("AIContextMeta")
        lay.addWidget(self._meta_lbl, 0)

        self._chevron_lbl = QLabel(self)
        self._chevron_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._chevron_lbl, 0)

        self._full_title = ""
        self._pressed = False
        self.apply_theme()

    def update_display(
        self,
        badge_text: str,
        detail_text: str,
        char_count: int,
        pinned: bool,
        tooltip: str,
    ) -> None:
        self._badge_lbl.setText(badge_text)
        p_val = "true" if pinned else "false"
        if self._badge_lbl.property("pinned") != p_val:
            self._badge_lbl.setProperty("pinned", p_val)
            self._badge_lbl.style().unpolish(self._badge_lbl)
            self._badge_lbl.style().polish(self._badge_lbl)
        self._full_title = detail_text
        self._meta_lbl.setText(tr("ai.ctx_chars_fmt", chars=char_count) if char_count > 0 else "")
        self.setToolTip(tooltip)
        self._refresh_elided_title()

    def _refresh_elided_title(self) -> None:
        if self._title_lbl.width() <= 0:
            self._title_lbl.setText(self._full_title)
        else:
            avail = max(40, self._title_lbl.width())
            elided = self._title_lbl.fontMetrics().elidedText(
                self._full_title, Qt.TextElideMode.ElideRight, avail
            )
            self._title_lbl.setText(elided)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._refresh_elided_title()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            was_pressed = self._pressed
            self._pressed = False
            if was_pressed and self.rect().contains(event.position().toPoint()):
                self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def apply_theme(self) -> None:
        p = theme_manager.palette
        sz = theme_manager.scaled(12, 10)
        self._chevron_lbl.setPixmap(get_icon("chevron_down", p.text_secondary, sz, self).pixmap(QSize(sz, sz)))


class _ChatInputEdit(QPlainTextEdit):
    """Borderless composer input inside #AIComposerBox supporting Enter, @/＠, and Backspace-pop."""

    submit_requested = Signal()
    at_trigger_requested = Signal(str)
    backspace_empty_requested = Signal()
    focus_changed = Signal(bool)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("AIChatInputInner")
        self.setMinimumHeight(46)
        self.setMaximumHeight(118)
        self.setTabChangesFocus(True)

    def focusInEvent(self, event: QFocusEvent) -> None:  # type: ignore[override]
        self.focus_changed.emit(True)
        super().focusInEvent(event)

    def focusOutEvent(self, event: QFocusEvent) -> None:  # type: ignore[override]
        self.focus_changed.emit(False)
        super().focusOutEvent(event)

    def inputMethodEvent(self, event: QInputMethodEvent) -> None:  # type: ignore[override]
        committed = event.commitString()
        if committed in ("@", "＠") and not event.preeditString():
            self.at_trigger_requested.emit(committed)
            event.accept()
            return
        super().inputMethodEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
                self.submit_requested.emit()
                event.accept()
                return
        if event.key() == Qt.Key.Key_Backspace and not self.toPlainText():
            self.backspace_empty_requested.emit()
            event.accept()
            return
        if event.text() in ("@", "＠"):
            self.at_trigger_requested.emit(event.text())
            event.accept()
            return
        super().keyPressEvent(event)
