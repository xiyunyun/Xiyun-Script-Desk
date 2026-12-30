"""Floating script-wide Find & Replace bar with Text+Capsule and Character Swap modes."""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QKeyEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.i18n import asset_category_label, tr
from core.models import ASSET_CATEGORY_CHARACTER, CharacterAsset
from ui.icons import get_icon
from ui.theme import get_character_color, theme_manager
from ui.widgets.avatar_label import render_avatar_pixmap
from ui.widgets.persistent_popup import StyledDropdownButton

_INLINE_REF_TOKEN_RE = re.compile(r"\[\[ref:([A-Za-z0-9_-]+)\]\]")
_COMP_SLOT_KEYS = ("background", "subject", "foreground")


def find_text_matches_safe(
    raw_text: str,
    query: str,
    case_sensitive: bool = False,
) -> List[Tuple[int, int]]:
    """Return `(start, end)` spans matching *query* strictly outside `[[ref:...]]` tokens."""
    if not query or not raw_text:
        return []
    flags = 0 if case_sensitive else re.IGNORECASE
    pat = re.compile(re.escape(query), flags)
    matches: List[Tuple[int, int]] = []
    pos = 0
    for tok in _INLINE_REF_TOKEN_RE.finditer(raw_text):
        if tok.start() > pos:
            seg = raw_text[pos:tok.start()]
            for m in pat.finditer(seg):
                matches.append((pos + m.start(), pos + m.end()))
        pos = tok.end()
    if pos < len(raw_text):
        seg = raw_text[pos:]
        for m in pat.finditer(seg):
            matches.append((pos + m.start(), pos + m.end()))
    return matches


def find_text_and_pill_matches(
    raw_text: str,
    query: str,
    case_sensitive: bool = False,
    characters_map: Optional[Dict[str, CharacterAsset]] = None,
) -> List[Tuple[int, int, str]]:
    """Find plain text spans (`"text"`) AND matching inline mention pills (`"pill"`).

    Never matches internal `char_id` UUIDs; strips a leading `@` / `＠` when matching
    against character display names or aliases.
    """
    if not query or not raw_text:
        return []
    flags = 0 if case_sensitive else re.IGNORECASE
    pat = re.compile(re.escape(query), flags)
    pill_query = query.lstrip("@＠").strip()
    pq_cmp = pill_query if case_sensitive else pill_query.lower()

    results: List[Tuple[int, int, str]] = []
    pos = 0
    cmap = characters_map or {}
    for tok in _INLINE_REF_TOKEN_RE.finditer(raw_text):
        if tok.start() > pos:
            seg = raw_text[pos:tok.start()]
            for m in pat.finditer(seg):
                results.append((pos + m.start(), pos + m.end(), "text"))
        if pq_cmp:
            cid = tok.group(1)
            ch = cmap.get(cid)
            if ch is not None:
                candidates = [c for c in (ch.name, ch.alias) if c]
                matched = False
                for cand in candidates:
                    c_cmp = cand if case_sensitive else cand.lower()
                    if pq_cmp in c_cmp:
                        matched = True
                        break
                if matched:
                    results.append((tok.start(), tok.end(), "pill"))
        pos = tok.end()
    if pos < len(raw_text):
        seg = raw_text[pos:]
        for m in pat.finditer(seg):
            results.append((pos + m.start(), pos + m.end(), "text"))
    results.sort(key=lambda item: item[0])
    return results


def find_pill_matches_by_char_id(raw_text: str, char_id: str) -> List[Tuple[int, int]]:
    """Return raw `(start, end)` spans of every `[[ref:<char_id>]]` token."""
    if not raw_text or not char_id:
        return []
    return [
        (tok.start(), tok.end())
        for tok in _INLINE_REF_TOKEN_RE.finditer(raw_text)
        if tok.group(1) == char_id
    ]


def resolve_replacement_for_text_mode(
    replacement: str,
    characters_map: Optional[Dict[str, CharacterAsset]] = None,
) -> str:
    """Convert `@CharacterName` replacement into a real `[[ref:<id>]]` capsule token."""
    if not replacement or not characters_map:
        return replacement
    stripped = replacement.strip()
    if not stripped.startswith(("@", "＠")):
        return replacement
    target_name = stripped[1:].strip().lower()
    if not target_name:
        return replacement
    for cid, ch in characters_map.items():
        if ch.name.strip().lower() == target_name or (
            ch.alias and ch.alias.strip().lower() == target_name
        ):
            return f"[[ref:{cid}]]"
    return replacement


def composition_spec_uses_char(spec: Optional[dict], char_id: str) -> bool:
    """Return True if *char_id* appears in a v2 actor list or legacy v1 slot/extra."""
    if not isinstance(spec, dict) or not char_id:
        return False
    actors = spec.get("actors")
    if isinstance(actors, list):
        for actor in actors:
            if isinstance(actor, dict) and actor.get("character_id") == char_id:
                return True
        return False
    slots = spec.get("slots")
    if not isinstance(slots, dict):
        return False
    for key in _COMP_SLOT_KEYS:
        slot = slots.get(key)
        if not isinstance(slot, dict):
            continue
        if slot.get("character_id") == char_id:
            return True
        for list_key in ("extra_characters", "extras"):
            for ex in slot.get(list_key, []) or []:
                if isinstance(ex, dict) and ex.get("character_id") == char_id:
                    return True
    return False


def replace_char_in_composition_spec(
    spec: Optional[dict],
    src_id: str,
    dst_id: str,
) -> Tuple[Optional[dict], bool]:
    """Return a deep-copied spec with *src_id* replaced by *dst_id* (v2 or v1)."""
    if not isinstance(spec, dict) or not src_id or not dst_id or src_id == dst_id:
        return (spec, False)
    updated = copy.deepcopy(spec)
    changed = False
    actors = updated.get("actors")
    if isinstance(actors, list):
        for actor in actors:
            if isinstance(actor, dict) and actor.get("character_id") == src_id:
                actor["character_id"] = dst_id
                changed = True
        return (updated if changed else spec, changed)
    slots = updated.get("slots")
    if not isinstance(slots, dict):
        return (spec, False)
    for key in _COMP_SLOT_KEYS:
        slot = slots.get(key)
        if not isinstance(slot, dict):
            continue
        if slot.get("character_id") == src_id:
            slot["character_id"] = dst_id
            changed = True
        for list_key in ("extra_characters", "extras"):
            for ex in slot.get(list_key, []) or []:
                if isinstance(ex, dict) and ex.get("character_id") == src_id:
                    ex["character_id"] = dst_id
                    changed = True
    return (updated if changed else spec, changed)


def raw_span_to_doc_span(
    raw_text: str,
    raw_start: int,
    raw_end: int,
) -> Tuple[int, int]:
    """Map raw string indices to QTextDocument indices where each `[[ref:...]]` is 1 char."""
    def _map_pos(target: int, is_end: bool) -> int:
        doc_pos = 0
        raw_pos = 0
        for tok in _INLINE_REF_TOKEN_RE.finditer(raw_text):
            if target <= tok.start():
                return doc_pos + (target - raw_pos)
            doc_pos += tok.start() - raw_pos
            if target < tok.end():
                return doc_pos
            if target == tok.end():
                return doc_pos + 1 if is_end else doc_pos
            doc_pos += 1  # object replacement char U+FFFC
            raw_pos = tok.end()
        return doc_pos + (target - raw_pos)

    return (_map_pos(raw_start, False), _map_pos(raw_end, True))


def replace_spans_in_raw(
    raw_text: str,
    spans: List[Tuple[int, int]],
    replacement: str,
) -> str:
    """Replace non-overlapping `(start, end)` raw spans safely."""
    if not spans:
        return raw_text
    parts: List[str] = []
    cursor = 0
    for s, e in sorted(spans):
        if s < cursor:
            continue
        parts.append(raw_text[cursor:s])
        parts.append(replacement)
        cursor = e
    parts.append(raw_text[cursor:])
    return "".join(parts)


class FindReplaceBar(QFrame):
    """Collapsible Find & Replace strip supporting Text+Capsule and Character Swap modes."""

    mode_changed = Signal(str)
    query_changed = Signal(str, bool)
    char_query_changed = Signal(str, bool)
    find_next_requested = Signal()
    find_prev_requested = Signal()
    replace_one_requested = Signal(str)
    replace_all_requested = Signal(str)
    char_replace_one_requested = Signal(str)
    char_replace_all_requested = Signal(str)
    closed = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("FindReplaceBar")
        self._mode = "text"  # "text" | "character"
        self._replace_expanded = False
        self._characters: List[CharacterAsset] = []
        self._resolve_image_path: Callable[[CharacterAsset], Optional[Path]] = lambda _c: None
        self._build_ui()
        self.retranslate_ui()
        self.apply_theme()
        self.hide()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 6, 8, 6)
        root.setSpacing(6)

        # Row 1: toggle + mode pill + text/character input + options + count + nav + close
        row1 = QHBoxLayout()
        row1.setContentsMargins(0, 0, 0, 0)
        row1.setSpacing(5)

        self.toggle_replace_btn = QToolButton(self)
        self.toggle_replace_btn.setObjectName("FindIconBtn")
        self.toggle_replace_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_replace_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.toggle_replace_btn.clicked.connect(
            lambda: self.set_replace_expanded(not self._replace_expanded)
        )
        row1.addWidget(self.toggle_replace_btn)

        mode_track = QFrame(self)
        mode_track.setObjectName("FindModeTrack")
        mt_lay = QHBoxLayout(mode_track)
        mt_lay.setContentsMargins(2, 2, 2, 2)
        mt_lay.setSpacing(2)

        self.mode_text_btn = QToolButton(mode_track)
        self.mode_text_btn.setObjectName("FindModeBtn")
        self.mode_text_btn.setCheckable(True)
        self.mode_text_btn.setChecked(True)
        self.mode_text_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mode_text_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mode_text_btn.clicked.connect(lambda: self.set_mode("text"))
        mt_lay.addWidget(self.mode_text_btn)

        self.mode_char_btn = QToolButton(mode_track)
        self.mode_char_btn.setObjectName("FindModeBtn")
        self.mode_char_btn.setCheckable(True)
        self.mode_char_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mode_char_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mode_char_btn.clicked.connect(lambda: self.set_mode("character"))
        mt_lay.addWidget(self.mode_char_btn)
        row1.addWidget(mode_track)

        self._search_icon = QLabel(self)
        self._search_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row1.addWidget(self._search_icon)

        # Text-mode query input
        self.find_edit = QLineEdit(self)
        self.find_edit.setObjectName("FindInput")
        self.find_edit.textChanged.connect(self._emit_query_changed)
        self.find_edit.installEventFilter(self)
        row1.addWidget(self.find_edit, 1)

        # Character-mode query controls
        self.find_char_combo = StyledDropdownButton(
            self,
            placeholder=tr("find.char_pick_placeholder"),
            min_menu_width=200,
            icon_size=18,
        )
        self.find_char_combo.currentIndexChanged.connect(self._emit_char_query_changed)
        self.find_char_combo.hide()
        row1.addWidget(self.find_char_combo, 1)

        self.char_all_slots_btn = QToolButton(self)
        self.char_all_slots_btn.setObjectName("FindOptionBtn")
        self.char_all_slots_btn.setCheckable(True)
        self.char_all_slots_btn.setChecked(True)
        self.char_all_slots_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.char_all_slots_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.char_all_slots_btn.toggled.connect(lambda _c: self._emit_char_query_changed())
        self.char_all_slots_btn.hide()
        row1.addWidget(self.char_all_slots_btn)

        self.count_lbl = QLabel("", self)
        self.count_lbl.setObjectName("FindCountLabel")
        self.count_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.count_lbl.setMinimumWidth(56)
        row1.addWidget(self.count_lbl)

        self.case_btn = QToolButton(self)
        self.case_btn.setObjectName("FindOptionBtn")
        self.case_btn.setText("Aa")
        self.case_btn.setCheckable(True)
        self.case_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.case_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.case_btn.toggled.connect(lambda _c: self._emit_query_changed())
        row1.addWidget(self.case_btn)

        self.prev_btn = QToolButton(self)
        self.prev_btn.setObjectName("FindIconBtn")
        self.prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.prev_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.prev_btn.clicked.connect(self.find_prev_requested.emit)
        row1.addWidget(self.prev_btn)

        self.next_btn = QToolButton(self)
        self.next_btn.setObjectName("FindIconBtn")
        self.next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.next_btn.clicked.connect(self.find_next_requested.emit)
        row1.addWidget(self.next_btn)

        self.close_btn = QToolButton(self)
        self.close_btn.setObjectName("FindIconBtn")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_btn.clicked.connect(self.close_bar)
        row1.addWidget(self.close_btn)
        root.addLayout(row1)

        # Row 2: Replace controls
        self._replace_row = QWidget(self)
        self._replace_row.setObjectName("TransparentHost")
        r2 = QHBoxLayout(self._replace_row)
        r2.setContentsMargins(24, 0, 0, 0)
        r2.setSpacing(6)

        self.replace_edit = QLineEdit(self._replace_row)
        self.replace_edit.setObjectName("ReplaceInput")
        self.replace_edit.installEventFilter(self)
        r2.addWidget(self.replace_edit, 1)

        self.replace_char_combo = StyledDropdownButton(
            self._replace_row,
            placeholder=tr("find.char_replace_placeholder"),
            min_menu_width=200,
            icon_size=18,
        )
        self.replace_char_combo.hide()
        r2.addWidget(self.replace_char_combo, 1)

        self.replace_btn = QPushButton(self._replace_row)
        self.replace_btn.setObjectName("FindActionBtn")
        self.replace_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.replace_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.replace_btn.clicked.connect(self._emit_replace_one)
        r2.addWidget(self.replace_btn)

        self.replace_all_btn = QPushButton(self._replace_row)
        self.replace_all_btn.setObjectName("FindActionBtn")
        self.replace_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.replace_all_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.replace_all_btn.clicked.connect(self._emit_replace_all)
        r2.addWidget(self.replace_all_btn)

        self._replace_row.setVisible(False)
        root.addWidget(self._replace_row)

    def _emit_query_changed(self, *_: object) -> None:
        if self._mode == "text":
            self.query_changed.emit(self.find_edit.text(), self.case_btn.isChecked())

    def _emit_char_query_changed(self, *_: object) -> None:
        if self._mode == "character":
            cid = str(self.find_char_combo.currentData() or "")
            self.char_query_changed.emit(cid, self.char_all_slots_btn.isChecked())

    def _emit_replace_one(self) -> None:
        if self._mode == "character":
            dst_id = str(self.replace_char_combo.currentData() or "")
            self.char_replace_one_requested.emit(dst_id)
        else:
            self.replace_one_requested.emit(self.replace_edit.text())

    def _emit_replace_all(self) -> None:
        if self._mode == "character":
            dst_id = str(self.replace_char_combo.currentData() or "")
            self.char_replace_all_requested.emit(dst_id)
        else:
            self.replace_all_requested.emit(self.replace_edit.text())

    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str) -> None:
        target = "character" if mode == "character" else "text"
        is_char = target == "character"
        self._mode = target
        self.mode_text_btn.setChecked(not is_char)
        self.mode_char_btn.setChecked(is_char)

        self.find_edit.setVisible(not is_char)
        self.case_btn.setVisible(not is_char)
        self.replace_edit.setVisible(not is_char)

        self.find_char_combo.setVisible(is_char)
        self.char_all_slots_btn.setVisible(is_char)
        self.replace_char_combo.setVisible(is_char)
        if is_char and not self._replace_expanded:
            self.set_replace_expanded(True)

        self.mode_changed.emit(target)
        if is_char:
            self._emit_char_query_changed()
        else:
            self._emit_query_changed()

    def set_characters(
        self,
        characters: List[CharacterAsset],
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
    ) -> None:
        self._characters = list(characters)
        self._resolve_image_path = resolve_image_path
        prev_src = self.find_char_combo.currentData()
        prev_dst = self.replace_char_combo.currentData()

        self.find_char_combo.blockSignals(True)
        self.replace_char_combo.blockSignals(True)
        try:
            self.find_char_combo.clear()
            self.replace_char_combo.clear()
            if not self._characters:
                self.find_char_combo.setEnabled(False)
                self.replace_char_combo.setEnabled(False)
                self.find_char_combo.set_placeholder(tr("find.char_empty"))
                self.replace_char_combo.set_placeholder(tr("find.char_empty"))
                return
            self.find_char_combo.setEnabled(True)
            self.replace_char_combo.setEnabled(True)
            self.find_char_combo.set_placeholder(tr("find.char_pick_placeholder"))
            self.replace_char_combo.set_placeholder(tr("find.char_replace_placeholder"))
            dpr = max(1.0, float(self.devicePixelRatioF()))
            for ch in self._characters:
                label = ch.name or ch.alias or ch.id
                if ch.alias and ch.name and ch.alias != ch.name:
                    label = f"{ch.name} ({ch.alias})"
                if ch.category != ASSET_CATEGORY_CHARACTER:
                    label = f"{label} [{asset_category_label(ch.category)}]"
                pm = render_avatar_pixmap(
                    image_path=resolve_image_path(ch),
                    size=18,
                    radius=5,
                    dpr=dpr,
                    fallback_color=get_character_color(ch.color_key),
                    fallback_char=(ch.name or "?")[:1],
                )
                ic = QIcon(pm)
                self.find_char_combo.addItem(label, ch.id, icon=ic)
                self.replace_char_combo.addItem(label, ch.id, icon=ic)

            src_idx = self.find_char_combo.findData(prev_src)
            self.find_char_combo.setCurrentIndex(src_idx if src_idx >= 0 else 0)
            dst_idx = self.replace_char_combo.findData(prev_dst)
            if dst_idx >= 0:
                self.replace_char_combo.setCurrentIndex(dst_idx)
            elif len(self._characters) >= 2:
                self.replace_char_combo.setCurrentIndex(1)
            else:
                self.replace_char_combo.setCurrentIndex(0)
        finally:
            self.find_char_combo.blockSignals(False)
            self.replace_char_combo.blockSignals(False)

    def query(self) -> str:
        return self.find_edit.text()

    def case_sensitive(self) -> bool:
        return self.case_btn.isChecked()

    def selected_source_char_id(self) -> str:
        return str(self.find_char_combo.currentData() or "")

    def selected_target_char_id(self) -> str:
        return str(self.replace_char_combo.currentData() or "")

    def include_all_char_slots(self) -> bool:
        return self.char_all_slots_btn.isChecked()

    def set_replace_expanded(self, expanded: bool) -> None:
        self._replace_expanded = bool(expanded)
        self._replace_row.setVisible(self._replace_expanded)
        self.apply_theme()

    def select_source_character(self, char_id: str, include_all_slots: bool = True) -> bool:
        """Select *char_id* in Character Mode and emit `char_query_changed`."""
        idx = self.find_char_combo.findData(char_id)
        if idx < 0:
            return False
        self.find_char_combo.blockSignals(True)
        self.find_char_combo.setCurrentIndex(idx)
        self.find_char_combo.blockSignals(False)
        if include_all_slots and not self.char_all_slots_btn.isChecked():
            self.char_all_slots_btn.blockSignals(True)
            self.char_all_slots_btn.setChecked(True)
            self.char_all_slots_btn.blockSignals(False)
        self.char_query_changed.emit(char_id, self.char_all_slots_btn.isChecked())
        return True

    def open_bar(
        self,
        with_replace: bool = False,
        initial_query: str = "",
        mode: Optional[str] = None,
    ) -> None:
        if mode in ("text", "character"):
            self.set_mode(mode)
        if with_replace:
            self.set_replace_expanded(True)
        elif not self.isVisible():
            self.set_replace_expanded(False)
        if initial_query and self._mode == "text":
            self.find_edit.blockSignals(True)
            self.find_edit.setText(initial_query)
            self.find_edit.blockSignals(False)
        self.show()
        if self._mode == "text":
            self.find_edit.setFocus()
            self.find_edit.selectAll()
            self._emit_query_changed()
        else:
            self.find_char_combo.setFocus()
            self._emit_char_query_changed()

    def close_bar(self) -> None:
        if not self.isVisible():
            return
        self.hide()
        self.closed.emit()

    def set_match_status(self, current_index: int, total: int) -> None:
        has_query = (
            bool(self.selected_source_char_id())
            if self._mode == "character"
            else bool(self.find_edit.text())
        )
        if not has_query:
            self.count_lbl.setText("")
            self.count_lbl.setProperty("empty", "false")
        elif total <= 0:
            self.count_lbl.setText(tr("find.no_match"))
            self.count_lbl.setProperty("empty", "true")
        else:
            self.count_lbl.setText(tr("find.count_fmt", cur=current_index + 1, total=total))
            self.count_lbl.setProperty("empty", "false")
        self.count_lbl.style().unpolish(self.count_lbl)
        self.count_lbl.style().polish(self.count_lbl)
        has_matches = total > 0
        self.prev_btn.setEnabled(has_matches)
        self.next_btn.setEnabled(has_matches)
        self.replace_btn.setEnabled(has_matches)
        self.replace_all_btn.setEnabled(has_matches)

    def eventFilter(self, watched, event) -> bool:  # type: ignore[override]
        if event.type() == QEvent.Type.KeyPress and isinstance(event, QKeyEvent):
            key = event.key()
            mods = event.modifiers()
            if key == Qt.Key.Key_Escape:
                self.close_bar()
                return True
            if watched is self.find_edit and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if mods & Qt.KeyboardModifier.ShiftModifier:
                    self.find_prev_requested.emit()
                else:
                    self.find_next_requested.emit()
                return True
            if watched is self.replace_edit and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._emit_replace_one()
                return True
        return super().eventFilter(watched, event)

    def retranslate_ui(self) -> None:
        self.mode_text_btn.setText(tr("find.mode_text"))
        self.mode_char_btn.setText(tr("find.mode_char"))
        self.find_edit.setPlaceholderText(tr("find.placeholder"))
        self.replace_edit.setPlaceholderText(tr("find.replace_placeholder"))
        self.char_all_slots_btn.setText(tr("find.char_all_slots"))
        self.char_all_slots_btn.setToolTip(tr("find.char_all_slots_tip"))
        self.case_btn.setToolTip(tr("find.case_tip"))
        self.prev_btn.setToolTip(tr("find.prev_tip"))
        self.next_btn.setToolTip(tr("find.next_tip"))
        self.toggle_replace_btn.setToolTip(tr("find.toggle_replace_tip"))
        self.close_btn.setToolTip(tr("find.close_tip"))
        self.replace_btn.setText(tr("find.replace_one"))
        self.replace_all_btn.setText(tr("find.replace_all"))
        if self._characters:
            self.set_characters(self._characters, self._resolve_image_path)
        else:
            self.find_char_combo.set_placeholder(tr("find.char_empty"))
            self.replace_char_combo.set_placeholder(tr("find.char_empty"))

    def apply_theme(self) -> None:
        p = theme_manager.palette
        ic = theme_manager.scaled(14, 12)
        self._search_icon.setFixedSize(ic, ic)
        self._search_icon.setPixmap(get_icon("search", p.text_muted, ic, self).pixmap(QSize(ic, ic)))
        toggle_ic = "chevron_down" if self._replace_expanded else "chevron_right"
        self.toggle_replace_btn.setIcon(get_icon(toggle_ic, p.text_secondary, ic, self))
        self.toggle_replace_btn.setIconSize(QSize(ic, ic))
        self.prev_btn.setIcon(get_icon("chevron_up", p.text_secondary, ic, self))
        self.prev_btn.setIconSize(QSize(ic, ic))
        self.next_btn.setIcon(get_icon("chevron_down", p.text_secondary, ic, self))
        self.next_btn.setIconSize(QSize(ic, ic))
        self.close_btn.setIcon(get_icon("win_close", p.text_secondary, ic - 1, self))
        self.close_btn.setIconSize(QSize(ic - 1, ic - 1))
