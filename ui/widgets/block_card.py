"""Ultra-compact document-style script block cards (Body / Dialogue / Action / Camera / Scene)."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import QEvent, QMimeData, QPoint, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QDrag,
    QIcon,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPixmap,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSizePolicy,
    QTextEdit,
    QToolButton,
    QWidget,
)

from core.i18n import (
    CAMERA_TAG_KEYS,
    COMPOSITION_TAG_KEYS,
    asset_category_label,
    camera_tag_label,
    composition_tag_label,
    i18n,
    resolve_camera_tag_input,
    resolve_composition_tag_input,
    tr,
)
from core.models import (
    ASSET_CATEGORY_CHARACTER,
    VALID_BLOCK_TYPES,
    CharacterAsset,
    ScriptBlock,
)
from ui.icons import get_icon
from ui.theme import get_character_color, theme_manager
from ui.widgets.auto_text_edit import AutoTextEdit
from ui.widgets.avatar_label import AvatarLabel, render_avatar_pixmap
from ui.widgets.composition_thumb import CompositionPreviewDialog, CompositionThumbWidget
from ui.widgets.custom_dialogs import StyledInputDialog
from ui.widgets.find_replace_bar import raw_span_to_doc_span
from ui.widgets.hover_button import HoverIconButton
from ui.widgets.persistent_popup import PersistentMenu

BLOCK_DRAG_MIME = "application/x-xiyun-block-id"

_TYPE_ICON_MAP = {
    "body": "align_left",
    "dialogue": "message",
    "action": "feather",
    "camera": "camera",
    "composition": "composition",
    "scene": "clapperboard",
}


def _hex_with_alpha(hex_color: str, alpha: float) -> str:
    color = QColor(hex_color)
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {alpha:.2f})"


class _DragHandle(QToolButton):
    """Compact grip button initiating drag-and-drop block reordering."""

    def __init__(self, card: "BlockCard") -> None:
        super().__init__(card)
        self._card = card
        self._press_pos: Optional[QPoint] = None
        self.setObjectName("DragHandle")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setIconSize(QSize(12, 12))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        self._press_pos = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if self._press_pos is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        dist = (event.position().toPoint() - self._press_pos).manhattanLength()
        if dist < QApplication.startDragDistance():
            return

        self._press_pos = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

        drag = QDrag(self._card)
        mime = QMimeData()
        mime.setData(BLOCK_DRAG_MIME, self._card.block.id.encode("utf-8"))
        drag.setMimeData(mime)

        ghost = self._card.grab()
        if not ghost.isNull():
            max_w = 560
            if ghost.width() > max_w * ghost.devicePixelRatio():
                ghost = ghost.scaledToWidth(
                    int(max_w * ghost.devicePixelRatio()),
                    Qt.TransformationMode.SmoothTransformation,
                )
            translucent = QPixmap(ghost.size())
            translucent.setDevicePixelRatio(ghost.devicePixelRatio())
            translucent.fill(Qt.GlobalColor.transparent)
            painter = QPainter(translucent)
            painter.setOpacity(0.82)
            painter.drawPixmap(0, 0, ghost)
            painter.end()
            drag.setPixmap(translucent)
            drag.setHotSpot(QPoint(16, 12))

        drag.exec(Qt.DropAction.MoveAction)


class _CameraTagPill(QFrame):
    """Unified camera tag capsule combining editable text and a visible preset dropdown arrow."""

    tag_edited = Signal(str)
    preset_menu_requested = Signal()

    def __init__(self, variant: str = "camera", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._variant = variant
        is_comp = variant == "composition"
        self.setObjectName("CompTagPill" if is_comp else "CameraTagPill")
        self.setProperty("focused", "false")
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._frame_pressed = False

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 2, 4, 2)
        lay.setSpacing(2)
        self._layout = lay

        self.edit = QLineEdit(self)
        self.edit.setObjectName("CompTagInput" if is_comp else "CameraTagInput")
        self.edit.setFrame(False)
        self.edit.textChanged.connect(self._on_text_changed)
        lay.addWidget(self.edit, 0)

        self.drop_btn = QToolButton(self)
        self.drop_btn.setObjectName("CompTagDropBtn" if is_comp else "CameraTagDropBtn")
        self.drop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.drop_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.drop_btn.clicked.connect(self.preset_menu_requested.emit)
        lay.addWidget(self.drop_btn, 0)

        self.apply_theme()

    def _on_text_changed(self, text: str) -> None:
        self.fit_width()
        self.tag_edited.emit(text)

    def set_text_silent(self, text: str) -> None:
        self.edit.blockSignals(True)
        try:
            self.edit.setText(text)
        finally:
            self.edit.blockSignals(False)
        self.fit_width()

    def text(self) -> str:
        return self.edit.text()

    def set_focused_visual(self, focused: bool) -> None:
        val = "true" if focused else "false"
        if self.property("focused") != val:
            self.setProperty("focused", val)
            self.style().unpolish(self)
            self.style().polish(self)

    def fit_width(self) -> None:
        s = theme_manager.scaled
        is_comp = self._variant == "composition"
        sample = self.edit.text().strip() or ("三分构图" if is_comp else "中景")
        text_w = self.edit.fontMetrics().horizontalAdvance(sample)
        max_w = s(154, 104) if is_comp else s(128, 86)
        self.edit.setFixedWidth(max(s(30, 24), min(max_w, text_w + s(8, 6))))

    def retranslate_ui(self) -> None:
        tip_key = "block.composition_presets_tip" if self._variant == "composition" else "block.camera_presets_tip"
        self.drop_btn.setToolTip(tr(tip_key))

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._frame_pressed = True
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            was_pressed = self._frame_pressed
            self._frame_pressed = False
            if was_pressed and self.rect().contains(event.position().toPoint()):
                self.preset_menu_requested.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def apply_theme(self) -> None:
        p = theme_manager.palette
        s = theme_manager.scaled
        self._layout.setContentsMargins(s(8, 6), s(2, 1), s(4, 3), s(2, 1))
        self._layout.setSpacing(s(2, 1))
        ic_sz = s(12, 10)
        self.drop_btn.setFixedSize(s(22, 18), s(20, 16))
        self.drop_btn.setIconSize(QSize(ic_sz, ic_sz))
        arrow_color = p.comp_tag_text if self._variant == "composition" else p.camera_tag_text
        self.drop_btn.setIcon(get_icon("chevron_down", arrow_color, ic_sz, self))
        self.fit_width()


class BlockCard(QFrame):
    """Ultra-compact single-row visual card for all five block types."""

    content_changed = Signal(str)
    field_edited = Signal(str, str)
    text_trigger_changed = Signal(str)
    new_block_requested = Signal(str)        # Ctrl+Enter
    tab_cycle_requested = Signal(str, bool)
    backspace_empty_requested = Signal(str)
    navigate_prev_requested = Signal(str)
    navigate_next_requested = Signal(str)
    undo_requested = Signal()
    redo_requested = Signal()
    escape_pressed = Signal()
    type_change_requested = Signal(str, str)
    character_change_requested = Signal(str, object)
    delete_requested = Signal(str)
    duplicate_requested = Signal(str)
    move_up_requested = Signal(str)
    move_down_requested = Signal(str)
    insert_after_requested = Signal(str, str)
    composition_edit_requested = Signal(str)
    duration_changed = Signal(str, float)
    activated = Signal(str)

    def __init__(
        self,
        block: ScriptBlock,
        characters_provider: Callable[[], List[CharacterAsset]],
        resolve_image_path: Callable[[CharacterAsset], Optional[Path]],
        scene_number: int = 1,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.block = block
        self._characters_provider = characters_provider
        self._resolve_image_path = resolve_image_path
        self._scene_number = scene_number
        self._active = False
        self._hovered = False
        self._parent_hovered = False
        self._dimmed = False
        self._speaker_highlighted = False
        self._speaker_search_highlighted = False
        self._syncing = False
        self._avatar_pressed = False
        self._char_style_key: Optional[tuple] = None

        self.color_bar: Optional[QFrame] = None
        self.avatar: Optional[AvatarLabel] = None
        self.char_btn: Optional[QToolButton] = None
        self.emotion_add_btn: Optional[HoverIconButton] = None
        self.emotion_edit: Optional[QLineEdit] = None
        self.type_pill: Optional[QToolButton] = None
        self.camera_pill: Optional[_CameraTagPill] = None
        self.composition_pill: Optional[_CameraTagPill] = None
        self.duration_btn: Optional[QToolButton] = None
        self.comp_thumb: Optional[CompositionThumbWidget] = None
        self.scene_pill: Optional[QLabel] = None
        self.scene_location_edit: Optional[QLineEdit] = None
        self.scene_time_edit: Optional[QLineEdit] = None
        self.scene_line: Optional[QFrame] = None
        self.text_edit: Optional[AutoTextEdit] = None
        self.more_btn: Optional[HoverIconButton] = None
        self.delete_btn: Optional[HoverIconButton] = None

        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setProperty("active", "false")
        self.setProperty("focusedSpeaker", "false")
        self.setProperty("dimmed", "false")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

        self._build_ui()
        self._setup_progressive_chrome()
        self.retranslate_ui()
        self.apply_theme()
        self._update_chrome_visibility()
        self._update_emotion_visibility()

        i18n.language_changed.connect(self.retranslate_ui)
        theme_manager.theme_changed.connect(self.apply_theme)
        theme_manager.scale_changed.connect(self.apply_theme)

    def _chars_map(self) -> Dict[str, CharacterAsset]:
        return {c.id: c for c in self._characters_provider()}

    def _build_ui(self) -> None:
        btype = self.block.type
        if btype == "body":
            self.setObjectName("BlockCardBody")
            self._build_body_ui()
        elif btype == "dialogue":
            self.setObjectName("BlockCardDialogue")
            self._build_dialogue_ui()
        elif btype == "action":
            self.setObjectName("BlockCardAction")
            self._build_action_ui()
        elif btype == "camera":
            self.setObjectName("BlockCardCamera")
            self._build_camera_ui()
        elif btype == "composition":
            self.setObjectName("BlockCardComposition")
            self._build_composition_ui()
        else:
            self.setObjectName("BlockCardScene")
            self._build_scene_ui()

    def _build_right_controls(self, parent_layout: QHBoxLayout, align_flag) -> None:
        self.more_btn = HoverIconButton(
            "more", size=13, normal_color_attr="text_muted", hover_color_attr="accent", parent=self
        )
        self.more_btn.clicked.connect(lambda: self._show_context_menu(None, anchor_btn=self.more_btn))
        parent_layout.addWidget(self.more_btn, 0, align_flag)

        self.delete_btn = HoverIconButton(
            "trash", size=13, normal_color_attr="text_muted", danger=True, parent=self
        )
        self.delete_btn.clicked.connect(lambda: self.delete_requested.emit(self.block.id))
        parent_layout.addWidget(self.delete_btn, 0, align_flag)

    def _wire_text_edit(self, edit: AutoTextEdit) -> None:
        edit.textChanged.connect(self._on_text_changed)
        edit.cursorPositionChanged.connect(lambda: self.text_trigger_changed.emit(self.block.id))
        edit.move_up_requested.connect(lambda: self.move_up_requested.emit(self.block.id))
        edit.move_down_requested.connect(lambda: self.move_down_requested.emit(self.block.id))
        edit.duplicate_requested.connect(lambda: self.duplicate_requested.emit(self.block.id))
        edit.focused_in.connect(lambda: self.activated.emit(self.block.id))
        edit.new_block_requested.connect(lambda: self.new_block_requested.emit(self.block.id))
        edit.tab_pressed.connect(lambda rev: self.tab_cycle_requested.emit(self.block.id, rev))
        edit.backspace_on_empty.connect(lambda: self.backspace_empty_requested.emit(self.block.id))
        edit.navigate_prev_requested.connect(lambda: self.navigate_prev_requested.emit(self.block.id))
        edit.navigate_next_requested.connect(lambda: self.navigate_next_requested.emit(self.block.id))
        edit.undo_requested.connect(self.undo_requested.emit)
        edit.redo_requested.connect(self.redo_requested.emit)
        edit.escape_pressed.connect(self.escape_pressed.emit)

    def _hydrate_text_edit(self) -> None:
        if self.text_edit is None:
            return
        self._syncing = True
        try:
            self.text_edit.set_tokenized_text_silent(
                self.block.content, self._chars_map(), self._resolve_image_path
            )
        finally:
            self._syncing = False

    def _setup_progressive_chrome(self) -> None:
        """Retain space when hidden so hover/active reveal never causes horizontal jitter."""
        for widget in (self.drag_handle, self.more_btn, self.delete_btn):
            if widget is None:
                continue
            sp = widget.sizePolicy()
            sp.setRetainSizeWhenHidden(True)
            widget.setSizePolicy(sp)

    def set_parent_hovered(self, hovered: bool) -> None:
        hovered = bool(hovered)
        if self._parent_hovered == hovered:
            return
        self._parent_hovered = hovered
        self._update_chrome_visibility()

    def _update_chrome_visibility(self) -> None:
        show = self._hovered or self._active or self._parent_hovered
        self.drag_handle.setVisible(show)
        if self.more_btn is not None:
            self.more_btn.setVisible(show)
        if self.delete_btn is not None:
            self.delete_btn.setVisible(show)

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self._hovered = True
        self._update_chrome_visibility()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hovered = False
        self._update_chrome_visibility()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit(self.block.id)
            event.accept()
            return
        super().mousePressEvent(event)

    def _fit_emotion_edit_width(self) -> None:
        if self.emotion_edit is None:
            return
        s = theme_manager.scaled
        sample = self.emotion_edit.text().strip() or self.emotion_edit.placeholderText()
        text_w = self.emotion_edit.fontMetrics().horizontalAdvance(sample)
        target_w = max(s(56, 46), min(s(190, 120), text_w + s(24, 18)))
        self.emotion_edit.setFixedWidth(target_w)

    def _update_emotion_visibility(self) -> None:
        if self.block.type != "dialogue" or self.emotion_edit is None or self.emotion_add_btn is None:
            return
        has_text = bool(self.emotion_edit.text().strip())
        has_focus = self.emotion_edit.hasFocus()
        val = "true" if has_text else "false"
        if self.emotion_edit.property("hasText") != val:
            self.emotion_edit.setProperty("hasText", val)
            self.emotion_edit.style().unpolish(self.emotion_edit)
            self.emotion_edit.style().polish(self.emotion_edit)

        if has_text or has_focus:
            self.emotion_add_btn.hide()
            self._fit_emotion_edit_width()
            self.emotion_edit.show()
        else:
            self.emotion_edit.hide()
            self.emotion_add_btn.show()

    def _begin_emotion_edit(self) -> None:
        if self.emotion_edit is None or self.emotion_add_btn is None:
            return
        self.activated.emit(self.block.id)
        self.emotion_add_btn.hide()
        self._fit_emotion_edit_width()
        self.emotion_edit.show()
        self.emotion_edit.setFocus(Qt.FocusReason.MouseFocusReason)

    def _build_body_ui(self) -> None:
        outer = QHBoxLayout(self)
        outer.setContentsMargins(4, 6, 4, 6)
        outer.setSpacing(6)
        self._body_outer_layout = outer

        self.drag_handle = _DragHandle(self)
        outer.addWidget(self.drag_handle, 0, Qt.AlignmentFlag.AlignTop)

        self.text_edit = AutoTextEdit(min_lines=1, parent=self)
        self._hydrate_text_edit()
        self._wire_text_edit(self.text_edit)
        outer.addWidget(self.text_edit, 1)

        self._build_right_controls(outer, Qt.AlignmentFlag.AlignTop)

    def _build_dialogue_ui(self) -> None:
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 5, 0)
        outer.setSpacing(0)

        self.color_bar = QFrame(self)
        self.color_bar.setFixedWidth(3)
        self.color_bar.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        outer.addWidget(self.color_bar)

        inner = QHBoxLayout()
        inner.setContentsMargins(4, 6, 2, 6)
        inner.setSpacing(6)
        self._inner_layout = inner

        self.drag_handle = _DragHandle(self)
        inner.addWidget(self.drag_handle, 0, Qt.AlignmentFlag.AlignTop)

        self.avatar = AvatarLabel(size=26, radius=6, parent=self)
        self.avatar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.avatar.installEventFilter(self)
        inner.addWidget(self.avatar, 0, Qt.AlignmentFlag.AlignTop)

        self.char_btn = QToolButton(self)
        self.char_btn.setObjectName("BlockCharBtn")
        self.char_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.char_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.char_btn.setMaximumWidth(136)
        self.char_btn.clicked.connect(self._show_character_picker)
        inner.addWidget(self.char_btn, 0, Qt.AlignmentFlag.AlignTop)

        self.emotion_add_btn = HoverIconButton(
            "mood",
            size=13,
            normal_color_attr="text_muted",
            hover_color_attr="accent",
            parent=self,
            object_name="EmotionAddBtn",
        )
        self.emotion_add_btn.clicked.connect(self._begin_emotion_edit)
        inner.addWidget(self.emotion_add_btn, 0, Qt.AlignmentFlag.AlignTop)

        self.emotion_edit = QLineEdit(self)
        self.emotion_edit.setObjectName("BlockEmotionEdit")
        self.emotion_edit.setProperty("hasText", "false")
        self.emotion_edit.setText(self.block.emotion)
        self.emotion_edit.textChanged.connect(self._on_emotion_changed)
        self.emotion_edit.installEventFilter(self)
        inner.addWidget(self.emotion_edit, 0, Qt.AlignmentFlag.AlignTop)

        self.text_edit = AutoTextEdit(min_lines=1, parent=self)
        self._hydrate_text_edit()
        self._wire_text_edit(self.text_edit)
        inner.addWidget(self.text_edit, 1)

        self._build_right_controls(inner, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(inner, 1)

    def _build_action_ui(self) -> None:
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 5, 0)
        outer.setSpacing(0)

        self.color_bar = QFrame(self)
        self.color_bar.setFixedWidth(3)
        self.color_bar.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        outer.addWidget(self.color_bar)

        inner = QHBoxLayout()
        inner.setContentsMargins(4, 6, 2, 6)
        inner.setSpacing(6)
        self._inner_layout = inner

        self.drag_handle = _DragHandle(self)
        inner.addWidget(self.drag_handle, 0, Qt.AlignmentFlag.AlignTop)

        self.type_pill = QToolButton(self)
        self.type_pill.setObjectName("BlockTypePill")
        self.type_pill.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.type_pill.setIconSize(QSize(12, 12))
        self.type_pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.type_pill.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.type_pill.clicked.connect(self._show_type_picker)
        inner.addWidget(self.type_pill, 0, Qt.AlignmentFlag.AlignTop)

        self.text_edit = AutoTextEdit(min_lines=1, parent=self)
        self._hydrate_text_edit()
        self._wire_text_edit(self.text_edit)
        inner.addWidget(self.text_edit, 1)

        self._build_right_controls(inner, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(inner, 1)

    def _build_camera_ui(self) -> None:
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 5, 0)
        outer.setSpacing(0)

        self.color_bar = QFrame(self)
        self.color_bar.setFixedWidth(3)
        self.color_bar.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        outer.addWidget(self.color_bar)

        inner = QHBoxLayout()
        inner.setContentsMargins(4, 6, 2, 6)
        inner.setSpacing(6)
        self._inner_layout = inner

        self.drag_handle = _DragHandle(self)
        inner.addWidget(self.drag_handle, 0, Qt.AlignmentFlag.AlignTop)

        self.type_pill = QToolButton(self)
        self.type_pill.setObjectName("BlockTypePill")
        self.type_pill.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.type_pill.setIconSize(QSize(13, 13))
        self.type_pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.type_pill.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.type_pill.clicked.connect(self._show_type_picker)
        inner.addWidget(self.type_pill, 0, Qt.AlignmentFlag.AlignTop)

        self.camera_pill = _CameraTagPill(self)
        self.camera_pill.tag_edited.connect(self._on_camera_tag_edited)
        self.camera_pill.preset_menu_requested.connect(self._show_camera_presets)
        self.camera_pill.edit.installEventFilter(self)
        inner.addWidget(self.camera_pill, 0, Qt.AlignmentFlag.AlignTop)

        self.duration_btn = QToolButton(self)
        self.duration_btn.setObjectName("BlockDurationPill")
        self.duration_btn.setProperty("hasDuration", "false")
        self.duration_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.duration_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.duration_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.duration_btn.clicked.connect(self._show_duration_menu)
        inner.addWidget(self.duration_btn, 0, Qt.AlignmentFlag.AlignTop)

        self.comp_thumb = CompositionThumbWidget(self)
        self.comp_thumb.clicked.connect(self._open_composition_preview)
        self.comp_thumb.hide()
        inner.addWidget(self.comp_thumb, 0, Qt.AlignmentFlag.AlignTop)

        self.text_edit = AutoTextEdit(min_lines=1, parent=self)
        self._hydrate_text_edit()
        self._wire_text_edit(self.text_edit)
        inner.addWidget(self.text_edit, 1)

        self._build_right_controls(inner, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(inner, 1)

    def _build_composition_ui(self) -> None:
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 5, 0)
        outer.setSpacing(0)

        self.color_bar = QFrame(self)
        self.color_bar.setFixedWidth(3)
        self.color_bar.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        outer.addWidget(self.color_bar)

        inner = QHBoxLayout()
        inner.setContentsMargins(4, 6, 2, 6)
        inner.setSpacing(6)
        self._inner_layout = inner

        self.drag_handle = _DragHandle(self)
        inner.addWidget(self.drag_handle, 0, Qt.AlignmentFlag.AlignTop)

        self.type_pill = QToolButton(self)
        self.type_pill.setObjectName("BlockTypePill")
        self.type_pill.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.type_pill.setIconSize(QSize(13, 13))
        self.type_pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.type_pill.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.type_pill.clicked.connect(self._show_type_picker)
        inner.addWidget(self.type_pill, 0, Qt.AlignmentFlag.AlignTop)

        self.composition_pill = _CameraTagPill(variant="composition", parent=self)
        self.composition_pill.tag_edited.connect(self._on_composition_tag_edited)
        self.composition_pill.preset_menu_requested.connect(self._show_composition_presets)
        self.composition_pill.edit.installEventFilter(self)
        inner.addWidget(self.composition_pill, 0, Qt.AlignmentFlag.AlignTop)

        self.duration_btn = QToolButton(self)
        self.duration_btn.setObjectName("BlockDurationPill")
        self.duration_btn.setProperty("hasDuration", "false")
        self.duration_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.duration_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.duration_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.duration_btn.clicked.connect(self._show_duration_menu)
        inner.addWidget(self.duration_btn, 0, Qt.AlignmentFlag.AlignTop)

        self.comp_thumb = CompositionThumbWidget(self)
        self.comp_thumb.clicked.connect(self._open_composition_preview)
        self.comp_thumb.hide()
        inner.addWidget(self.comp_thumb, 0, Qt.AlignmentFlag.AlignTop)

        self.text_edit = AutoTextEdit(min_lines=1, parent=self)
        self._hydrate_text_edit()
        self._wire_text_edit(self.text_edit)
        inner.addWidget(self.text_edit, 1)

        self._build_right_controls(inner, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(inner, 1)

    def _build_scene_ui(self) -> None:
        outer = QHBoxLayout(self)
        outer.setContentsMargins(2, 5, 5, 5)
        outer.setSpacing(6)

        self.drag_handle = _DragHandle(self)
        outer.addWidget(self.drag_handle, 0, Qt.AlignmentFlag.AlignVCenter)

        self.scene_pill = QLabel(self)
        self.scene_pill.setObjectName("SceneNumberPill")
        self.scene_pill.setText(f"S{self._scene_number:02d}")
        outer.addWidget(self.scene_pill, 0, Qt.AlignmentFlag.AlignVCenter)

        self.scene_location_edit = QLineEdit(self)
        self.scene_location_edit.setObjectName("SceneMetaInput")
        self.scene_location_edit.setText(self.block.scene_location)
        self.scene_location_edit.setCursorPosition(0)
        self.scene_location_edit.textChanged.connect(self._on_scene_location_changed)
        self.scene_location_edit.installEventFilter(self)
        outer.addWidget(self.scene_location_edit, 0, Qt.AlignmentFlag.AlignVCenter)

        self.scene_sep_label = QLabel("·", self)
        self.scene_sep_label.setStyleSheet("font-weight: 700;")
        outer.addWidget(self.scene_sep_label, 0, Qt.AlignmentFlag.AlignVCenter)

        self.scene_time_edit = QLineEdit(self)
        self.scene_time_edit.setObjectName("SceneMetaInput")
        self.scene_time_edit.setText(self.block.scene_time)
        self.scene_time_edit.setCursorPosition(0)
        self.scene_time_edit.textChanged.connect(self._on_scene_time_changed)
        self.scene_time_edit.installEventFilter(self)
        outer.addWidget(self.scene_time_edit, 0, Qt.AlignmentFlag.AlignVCenter)

        self.scene_line = QFrame(self)
        self.scene_line.setObjectName("SceneDividerLine")
        self.scene_line.setFixedHeight(1)
        self.scene_line.setMinimumWidth(0)
        self.scene_line.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        outer.addWidget(self.scene_line, 1, Qt.AlignmentFlag.AlignVCenter)

        self._build_right_controls(outer, Qt.AlignmentFlag.AlignVCenter)
        self._fit_scene_meta_widths()

    def _fit_scene_meta_widths(self) -> None:
        if (
            self.block.type != "scene"
            or self.scene_location_edit is None
            or self.scene_time_edit is None
        ):
            return
        s = theme_manager.scaled
        loc_edit = self.scene_location_edit
        time_edit = self.scene_time_edit
        loc_edit.ensurePolished()
        time_edit.ensurePolished()

        loc_text = loc_edit.text()
        time_text = time_edit.text()
        loc_edit.setToolTip(loc_text.strip())
        time_edit.setToolTip(time_text.strip())

        loc_sample = loc_text or loc_edit.placeholderText()
        time_sample = time_text or time_edit.placeholderText()
        want_loc = max(s(76, 58), loc_edit.fontMetrics().horizontalAdvance(loc_sample) + s(26, 20))
        want_time = max(s(64, 50), time_edit.fontMetrics().horizontalAdvance(time_sample) + s(26, 20))

        if self.width() > 0:
            reserved = s(48, 36)
            for w in (
                self.drag_handle,
                self.scene_pill,
                getattr(self, "scene_sep_label", None),
                self.more_btn,
                self.delete_btn,
            ):
                if w is not None:
                    reserved += max(w.width(), w.sizeHint().width())
            budget = max(s(160, 120), self.width() - reserved)
        else:
            budget = s(640, 420)

        if want_loc + want_time <= budget:
            loc_w = want_loc
            time_w = want_time
        else:
            min_loc = s(64, 48)
            min_time = s(64, 48)
            ratio = want_loc / max(1, want_loc + want_time)
            ratio = max(0.35, min(0.72, ratio))
            loc_w = max(min_loc, min(budget - min_time, int(round(budget * ratio))))
            time_w = max(min_time, budget - loc_w)

        if loc_edit.minimumWidth() != loc_w or loc_edit.maximumWidth() != loc_w:
            loc_edit.setFixedWidth(int(loc_w))
        if time_edit.minimumWidth() != time_w or time_edit.maximumWidth() != time_w:
            time_edit.setFixedWidth(int(time_w))

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        if self.block.type == "scene":
            self._fit_scene_meta_widths()

    def eventFilter(self, watched, event) -> bool:  # type: ignore[override]
        etype = event.type()
        if watched is self.avatar:
            if etype == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._avatar_pressed = True
                return True
            if etype == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
                was_pressed = self._avatar_pressed
                self._avatar_pressed = False
                if was_pressed and self.avatar.rect().contains(event.position().toPoint()):
                    self._show_character_picker()
                return True
        if etype == QEvent.Type.FocusIn:
            self.activated.emit(self.block.id)
            if watched is self.emotion_edit:
                self._update_emotion_visibility()
            if self.camera_pill is not None and watched is self.camera_pill.edit:
                self.camera_pill.set_focused_visual(True)
            if self.composition_pill is not None and watched is self.composition_pill.edit:
                self.composition_pill.set_focused_visual(True)
        elif etype == QEvent.Type.FocusOut:
            if isinstance(watched, QLineEdit):
                reason = event.reason() if hasattr(event, "reason") else None
                if reason not in (
                    Qt.FocusReason.PopupFocusReason,
                    Qt.FocusReason.MenuBarFocusReason,
                ):
                    watched.deselect()
            if watched is self.emotion_edit:
                from PySide6.QtCore import QTimer
                QTimer.singleShot(0, self._update_emotion_visibility)
            if watched in (self.scene_location_edit, self.scene_time_edit) and isinstance(watched, QLineEdit):
                watched.setCursorPosition(0)
            if self.camera_pill is not None and watched is self.camera_pill.edit:
                self.camera_pill.set_focused_visual(False)
            if self.composition_pill is not None and watched is self.composition_pill.edit:
                self.composition_pill.set_focused_visual(False)
        elif etype == QEvent.Type.KeyPress and isinstance(event, QKeyEvent):
            mods = event.modifiers()
            key = event.key()
            ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
            shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
            alt = bool(mods & Qt.KeyboardModifier.AltModifier)

            if key == Qt.Key.Key_Escape:
                if isinstance(watched, QWidget):
                    watched.clearFocus()
                self.escape_pressed.emit()
                return True

            if event.matches(QKeySequence.StandardKey.Undo) or (ctrl and not shift and not alt and key == Qt.Key.Key_Z):
                self.undo_requested.emit()
                return True
            if (
                event.matches(QKeySequence.StandardKey.Redo)
                or (ctrl and not alt and key == Qt.Key.Key_Y)
                or (ctrl and shift and not alt and key == Qt.Key.Key_Z)
            ):
                self.redo_requested.emit()
                return True
            if ctrl and not shift and not alt and key == Qt.Key.Key_D:
                self.duplicate_requested.emit(self.block.id)
                return True
            if (alt and not ctrl and not shift) or (ctrl and shift and not alt):
                if key == Qt.Key.Key_Up:
                    self.move_up_requested.emit(self.block.id)
                    return True
                if key == Qt.Key.Key_Down:
                    self.move_down_requested.emit(self.block.id)
                    return True

            # Natural Enter on single-line metadata inputs = confirm editing (NEVER spawn a block!)
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if ctrl and not alt:
                    self.new_block_requested.emit(self.block.id)
                    return True
                if watched is self.scene_location_edit and self.scene_time_edit is not None and not self.scene_time_edit.text().strip():
                    self.scene_time_edit.setFocus(Qt.FocusReason.TabFocusReason)
                else:
                    if isinstance(watched, QWidget):
                        watched.clearFocus()
                return True

            if (
                self.camera_pill is not None
                and watched is self.camera_pill.edit
                and key == Qt.Key.Key_Down
                and not ctrl
                and not shift
                and not alt
            ):
                self._show_camera_presets()
                return True

            if (
                self.composition_pill is not None
                and watched is self.composition_pill.edit
                and key == Qt.Key.Key_Down
                and not ctrl
                and not shift
                and not alt
            ):
                self._show_composition_presets()
                return True

            if watched in (self.scene_location_edit, self.scene_time_edit):
                if key == Qt.Key.Key_Up and not ctrl and not shift and not alt:
                    self.navigate_prev_requested.emit(self.block.id)
                    return True
                if key == Qt.Key.Key_Down and not ctrl and not shift and not alt:
                    self.navigate_next_requested.emit(self.block.id)
                    return True
                if key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab) and self.is_empty():
                    self.tab_cycle_requested.emit(self.block.id, shift or key == Qt.Key.Key_Backtab)
                    return True
                if key == Qt.Key.Key_Backspace and not ctrl and not shift and not alt and self.is_empty():
                    self.backspace_empty_requested.emit(self.block.id)
                    return True
        return super().eventFilter(watched, event)

    def _current_character(self) -> Optional[CharacterAsset]:
        if not self.block.character_id:
            return None
        for char in self._characters_provider():
            if char.id == self.block.character_id:
                return char
        return None

    def _populate_camera_pill(self) -> None:
        if self.camera_pill is None:
            return
        self._syncing = True
        try:
            self.camera_pill.set_text_silent(camera_tag_label(self.block.camera_tag))
        finally:
            self._syncing = False

    def _select_camera_preset(self, key: str) -> None:
        if self.camera_pill is None:
            return
        self.block.camera_tag = key
        self._syncing = True
        try:
            self.camera_pill.set_text_silent(camera_tag_label(key))
        finally:
            self._syncing = False
        self.content_changed.emit(self.block.id)
        self.field_edited.emit(self.block.id, "camera_tag")

    def _show_camera_presets(self) -> None:
        if self.camera_pill is None:
            return

        def _populate(menu: PersistentMenu) -> None:
            for key in CAMERA_TAG_KEYS:
                menu.add_item(
                    camera_tag_label(key),
                    callback=lambda k=key: self._select_camera_preset(k),
                    checkable=True,
                    checked=(self.block.camera_tag == key),
                )

        PersistentMenu.toggle_for(
            self.camera_pill.drop_btn,
            _populate,
            prefer_above=False,
            min_width=136,
            position_anchor=self.camera_pill,
        )

    def _populate_composition_pill(self) -> None:
        if self.composition_pill is None:
            return
        self._syncing = True
        try:
            self.composition_pill.set_text_silent(composition_tag_label(self.block.composition_tag))
        finally:
            self._syncing = False

    def _select_composition_preset(self, key: str) -> None:
        if self.composition_pill is None:
            return
        self.block.composition_tag = key
        self._syncing = True
        try:
            self.composition_pill.set_text_silent(composition_tag_label(key))
        finally:
            self._syncing = False
        self.content_changed.emit(self.block.id)
        self.field_edited.emit(self.block.id, "composition_tag")

    def _show_composition_presets(self) -> None:
        if self.composition_pill is None:
            return

        def _populate(menu: PersistentMenu) -> None:
            for key in COMPOSITION_TAG_KEYS:
                menu.add_item(
                    composition_tag_label(key),
                    callback=lambda k=key: self._select_composition_preset(k),
                    checkable=True,
                    checked=(self.block.composition_tag == key),
                )

        PersistentMenu.toggle_for(
            self.composition_pill.drop_btn,
            _populate,
            prefer_above=False,
            min_width=156,
            position_anchor=self.composition_pill,
        )

    def _on_composition_tag_edited(self, text: str) -> None:
        if self._syncing:
            return
        self.block.composition_tag = resolve_composition_tag_input(text)
        self.content_changed.emit(self.block.id)
        self.field_edited.emit(self.block.id, "composition_tag")

    def _on_text_changed(self) -> None:
        if self._syncing or self.text_edit is None:
            return
        self.block.content = self.text_edit.get_tokenized_text()
        self.content_changed.emit(self.block.id)
        self.field_edited.emit(self.block.id, "content")
        self.text_trigger_changed.emit(self.block.id)

    def _on_emotion_changed(self, text: str) -> None:
        if self._syncing:
            return
        self.block.emotion = text
        self._fit_emotion_edit_width()
        if self.emotion_edit is not None and not self.emotion_edit.hasFocus():
            self._update_emotion_visibility()
        self.content_changed.emit(self.block.id)
        self.field_edited.emit(self.block.id, "emotion")

    def _on_camera_tag_edited(self, text: str) -> None:
        if self._syncing:
            return
        self.block.camera_tag = resolve_camera_tag_input(text)
        self.content_changed.emit(self.block.id)
        self.field_edited.emit(self.block.id, "camera_tag")

    def _on_scene_location_changed(self, text: str) -> None:
        if self._syncing:
            return
        self.block.scene_location = text
        self._fit_scene_meta_widths()
        self.content_changed.emit(self.block.id)
        self.field_edited.emit(self.block.id, "scene_location")

    def _on_scene_time_changed(self, text: str) -> None:
        if self._syncing:
            return
        self.block.scene_time = text
        self._fit_scene_meta_widths()
        self.content_changed.emit(self.block.id)
        self.field_edited.emit(self.block.id, "scene_time")

    def _show_character_picker(self) -> None:
        anchor = self.char_btn if self.char_btn is not None else self

        def _populate(menu: PersistentMenu) -> None:
            dpr = max(1.0, float(self.devicePixelRatioF()))
            all_assets = self._characters_provider()
            speakers = [c for c in all_assets if c.category == ASSET_CATEGORY_CHARACTER]
            cur_legacy = None
            if self.block.character_id and not any(c.id == self.block.character_id for c in speakers):
                cur_legacy = next((c for c in all_assets if c.id == self.block.character_id), None)

            def _add_char_item(char: CharacterAsset, show_cat: bool = False) -> None:
                img_path = self._resolve_image_path(char)
                pm = render_avatar_pixmap(
                    image_path=img_path,
                    size=18,
                    radius=4,
                    dpr=dpr,
                    fallback_color=get_character_color(char.color_key),
                    fallback_char=char.name or char.alias or "?",
                )
                label = f"{char.name} ({char.alias})" if char.alias else char.name
                if show_cat:
                    label = f"{label} [{asset_category_label(char.category)}]"
                menu.add_item(
                    label,
                    callback=lambda cid=char.id: self.character_change_requested.emit(self.block.id, cid),
                    icon=QIcon(pm),
                    checkable=True,
                    checked=(self.block.character_id == char.id),
                )

            if speakers:
                for char in speakers:
                    _add_char_item(char)
            else:
                menu.add_item(tr("block.no_speaking_characters"), enabled=False)

            if cur_legacy is not None:
                menu.add_separator()
                _add_char_item(cur_legacy, show_cat=True)

            menu.add_separator()
            menu.add_item(
                tr("block.unassigned"),
                callback=lambda: self.character_change_requested.emit(self.block.id, None),
                icon=get_icon("user", theme_manager.palette.text_secondary, 15, self),
                checkable=True,
                checked=(self.block.character_id is None),
            )

        PersistentMenu.toggle_for(anchor, _populate, prefer_above=False, min_width=190)

    def _show_type_picker(self) -> None:
        anchor = self.type_pill if self.type_pill is not None else self

        def _populate(menu: PersistentMenu) -> None:
            p = theme_manager.palette
            for btype in VALID_BLOCK_TYPES:
                menu.add_item(
                    tr(f"block.{btype}"),
                    callback=lambda bt=btype: self.type_change_requested.emit(self.block.id, bt),
                    icon=get_icon(_TYPE_ICON_MAP[btype], p.text_primary, 14, self),
                    enabled=(btype != self.block.type),
                )

        PersistentMenu.toggle_for(anchor, _populate, prefer_above=False, min_width=170)

    def _show_context_menu(self, pos: Optional[QPoint], anchor_btn: Optional[QWidget] = None) -> None:
        def _populate(menu: PersistentMenu) -> None:
            p = theme_manager.palette
            switch_menu = menu.add_submenu(tr("block.switch_type"))
            for btype in VALID_BLOCK_TYPES:
                switch_menu.add_item(
                    tr(f"block.{btype}"),
                    callback=lambda bt=btype: self.type_change_requested.emit(self.block.id, bt),
                    icon=get_icon(_TYPE_ICON_MAP[btype], p.text_primary, 14, self),
                    enabled=(btype != self.block.type),
                )

            insert_menu = menu.add_submenu(tr("block.insert_below"))
            for btype in VALID_BLOCK_TYPES:
                insert_menu.add_item(
                    tr(f"block.{btype}"),
                    callback=lambda bt=btype: self.insert_after_requested.emit(self.block.id, bt),
                    icon=get_icon(_TYPE_ICON_MAP[btype], p.text_primary, 14, self),
                )

            menu.add_separator()
            menu.add_item(
                tr("block.duplicate"),
                callback=lambda: self.duplicate_requested.emit(self.block.id),
                icon=get_icon("copy", p.text_primary, 14, self),
            )
            menu.add_item(tr("block.move_up"), callback=lambda: self.move_up_requested.emit(self.block.id))
            menu.add_item(tr("block.move_down"), callback=lambda: self.move_down_requested.emit(self.block.id))
            menu.add_separator()
            menu.add_item(
                tr("block.delete_tip"),
                callback=lambda: self.delete_requested.emit(self.block.id),
                icon=get_icon("trash", p.danger, 14, self),
                danger=True,
            )

        if anchor_btn is not None:
            PersistentMenu.toggle_for(anchor_btn, _populate, prefer_above=False, min_width=190)
        elif pos is not None:
            PersistentMenu.show_at(self, self.mapToGlobal(pos), _populate, min_width=190)

    def set_active(self, active: bool) -> None:
        if self._active == active:
            return
        self._active = active
        self.setProperty("active", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self._update_chrome_visibility()
        self._update_emotion_visibility()

    def set_dimmed(self, dimmed: bool) -> None:
        dimmed = bool(dimmed)
        if self._dimmed == dimmed:
            return
        self._dimmed = dimmed
        self.setProperty("dimmed", "true" if dimmed else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        if self.avatar is not None:
            self.avatar.set_dimmed(dimmed)
        if self.block.type == "dialogue":
            self.refresh_character_display(refresh_pills=False)

    def clear_text_selection(self) -> None:
        """Clear any lingering text selection inside this block's inputs."""
        if self.text_edit is not None:
            self.text_edit.clear_selection()
        for le in (self.emotion_edit, self.scene_location_edit, self.scene_time_edit):
            if le is not None:
                le.deselect()
        if self.camera_pill is not None:
            self.camera_pill.edit.deselect()
        if self.composition_pill is not None:
            self.composition_pill.edit.deselect()

    def set_speaker_highlighted(self, highlighted: bool) -> None:
        if self._speaker_highlighted == highlighted:
            return
        self._speaker_highlighted = highlighted
        self.setProperty("focusedSpeaker", "true" if highlighted else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def set_scene_number(self, num: int) -> None:
        self._scene_number = num
        if self.scene_pill is not None:
            self.scene_pill.setText(f"S{num:02d}")

    def refresh_duration_pill(self) -> None:
        if self.duration_btn is None:
            return
        dur = float(self.block.duration_sec or 0.0)
        has_dur = dur > 0.0
        prop_val = "true" if has_dur else "false"
        if self.duration_btn.property("hasDuration") != prop_val:
            self.duration_btn.setProperty("hasDuration", prop_val)
            self.duration_btn.style().unpolish(self.duration_btn)
            self.duration_btn.style().polish(self.duration_btn)
        p = theme_manager.palette
        ic_sz = theme_manager.scaled(11, 10)
        self.duration_btn.setIconSize(QSize(ic_sz, ic_sz))
        self.duration_btn.setIcon(
            get_icon("clock", p.camera_bar if has_dur else p.text_muted, ic_sz, self)
        )
        if has_dur:
            txt = f"{int(round(dur))}s" if abs(dur - round(dur)) < 1e-4 else f"{dur:.1f}s"
            self.duration_btn.setText(f" {txt}")
        else:
            self.duration_btn.setText("")
        self.duration_btn.setToolTip(tr("block.duration_tip"))

    def _show_duration_menu(self) -> None:
        if self.duration_btn is None:
            return
        self.activated.emit(self.block.id)
        cur = round(float(self.block.duration_sec or 0.0), 1)
        presets = (1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0)

        def _pick(sec: float) -> None:
            self.duration_changed.emit(self.block.id, round(max(0.0, min(600.0, float(sec))), 1))

        def _custom() -> None:
            raw, ok = StyledInputDialog.get_text(
                self.window(),
                tr("block.duration_dialog_title"),
                tr("block.duration_dialog_label"),
                text=("" if cur <= 0.0 else (str(int(round(cur))) if abs(cur - round(cur)) < 1e-4 else f"{cur:.1f}")),
            )
            if not ok:
                return
            txt = raw.strip().rstrip("sS").strip()
            if not txt:
                _pick(0.0)
                return
            try:
                _pick(float(txt))
            except ValueError:
                return

        def _populate(menu: PersistentMenu) -> None:
            for val in presets:
                lbl = f"{int(round(val))}s" if abs(val - round(val)) < 1e-4 else f"{val:.1f}s"
                menu.add_item(
                    lbl,
                    callback=lambda v=val: _pick(v),
                    checkable=True,
                    checked=(abs(cur - val) < 1e-3),
                )
            menu.add_separator()
            menu.add_item(tr("block.duration_custom"), callback=_custom)
            if cur > 0.0:
                menu.add_item(tr("block.duration_clear"), callback=lambda: _pick(0.0), danger=True)

        PersistentMenu.toggle_for(self.duration_btn, _populate, prefer_above=False, min_width=136)

    def refresh_composition_thumb(self) -> None:
        if self.comp_thumb is None:
            return
        if self.block.composition_spec is None:
            self.comp_thumb.hide()
            return
        self.comp_thumb.set_data(
            self.block.composition_spec,
            self._chars_map(),
            self._resolve_image_path,
        )
        self.comp_thumb.show()

    def _open_composition_preview(self) -> None:
        if self.block.composition_spec is None:
            self.composition_edit_requested.emit(self.block.id)
            return
        from core.models import ScriptProject

        win = self.window()
        temp_proj = ScriptProject(id="", title="", characters=list(self._characters_provider()))
        dlg = CompositionPreviewDialog(
            self.block.composition_spec,
            temp_proj,
            self._chars_map(),
            self._resolve_image_path,
            parent=win,
            resolve_source_image_path=getattr(win, "_resolve_character_source_image", None),
        )
        opened_desk = False

        def _on_edit() -> None:
            nonlocal opened_desk
            opened_desk = True
            self.composition_edit_requested.emit(self.block.id)

        dlg.edit_requested.connect(_on_edit)
        has_blur = win is not None and hasattr(win, "set_backdrop_blur")
        if has_blur:
            win.set_backdrop_blur(True)
        try:
            dlg.exec()
        finally:
            if has_blur and not opened_desk:
                desk = getattr(win, "_comp_desk", None)
                if not (desk is not None and desk.isVisible()):
                    win.set_backdrop_blur(False)

    def refresh_character_display(self, refresh_pills: bool = True) -> None:
        if refresh_pills and self.text_edit is not None:
            self._syncing = True
            try:
                self.text_edit.refresh_inline_pills(self._chars_map(), self._resolve_image_path)
            finally:
                self._syncing = False

        if self.comp_thumb is not None:
            self.refresh_composition_thumb()

        if self.block.type != "dialogue":
            return
        p = theme_manager.palette
        char = self._current_character()
        if char is not None:
            hex_color = get_character_color(char.color_key)
            img_path = self._resolve_image_path(char)
            label = f"{char.alias}·{char.name}" if char.alias else char.name
            full_tip = f"{char.name} ({char.alias})" if char.alias else char.name
            fallback_char = char.name or char.alias or "?"
        else:
            hex_color = p.text_muted
            img_path = None
            label = tr("block.unassigned")
            full_tip = label
            fallback_char = "?"

        if self.avatar is not None:
            self.avatar.set_avatar(
                image_path=img_path,
                fallback_color=hex_color,
                fallback_char=fallback_char,
            )
            self.avatar.set_dimmed(self._dimmed)
            self.avatar.setToolTip(full_tip)

        s = theme_manager.scaled
        font_px = max(9.5, round(12.0 * theme_manager.scale, 1))
        if self.char_btn is not None:
            elided = self.char_btn.fontMetrics().elidedText(
                label, Qt.TextElideMode.ElideRight, s(124, 80)
            )
            self.char_btn.setText(elided)
            self.char_btn.setToolTip(full_tip)

        if self._dimmed:
            bar_color = _hex_with_alpha(hex_color, 0.28)
            bg_alpha = 0.08 if theme_manager.theme == "dark" else 0.05
            border_alpha = 0.12
            pill_fg = p.text_muted
        else:
            bar_color = hex_color
            bg_alpha = 0.24 if theme_manager.theme == "dark" else 0.14
            border_alpha = 0.28
            pill_fg = p.text_primary if char is not None else p.text_secondary
        pill_bg = _hex_with_alpha(hex_color, bg_alpha)
        style_key = (
            bar_color,
            hex_color,
            pill_bg,
            pill_fg,
            border_alpha,
            s(5, 3),
            s(2),
            s(7),
            font_px,
            self._dimmed,
            self._speaker_search_highlighted,
            theme_manager.theme,
        )
        if style_key != self._char_style_key:
            self._char_style_key = style_key
            if self.color_bar is not None:
                self.color_bar.setStyleSheet(
                    f"background-color: {bar_color}; border-top-left-radius: 7px; "
                    f"border-bottom-left-radius: 7px; border: none;"
                )
            if self.char_btn is not None:
                if self._speaker_search_highlighted:
                    is_dark = theme_manager.theme == "dark"
                    hi_bg = "#785319" if is_dark else "#FFE699"
                    hi_fg = "#FFFFFF" if is_dark else "#1F2329"
                    hi_bd = "#F5C451" if is_dark else "#D98A16"
                    self.char_btn.setStyleSheet(
                        f"QToolButton#BlockCharBtn {{ background-color: {hi_bg}; color: {hi_fg}; "
                        f"border: 2px solid {hi_bd}; border-radius: {s(5, 3)}px; "
                        f"padding: {s(1)}px {s(6)}px; font-size: {font_px:g}px; font-weight: 700; }}"
                    )
                else:
                    self.char_btn.setStyleSheet(
                        f"QToolButton#BlockCharBtn {{ background-color: {pill_bg}; color: {pill_fg}; "
                        f"border: 1px solid {_hex_with_alpha(hex_color, border_alpha)}; border-radius: {s(5, 3)}px; "
                        f"padding: {s(2)}px {s(7)}px; font-size: {font_px:g}px; font-weight: 600; }}"
                        f"QToolButton#BlockCharBtn:hover {{ background-color: {_hex_with_alpha(hex_color, bg_alpha + 0.14)}; "
                        f"border-color: {hex_color}; }}"
                    )

    def recalculate_height(self) -> None:
        if self.text_edit is not None:
            self.text_edit.recalculate_height()

    def is_empty(self) -> bool:
        if self.block.type == "scene":
            return not self.block.scene_location.strip() and not self.block.scene_time.strip()
        return not self.block.content

    def set_popup_key_handler(self, handler: Optional[Callable[[QKeyEvent], bool]]) -> None:
        if self.text_edit is not None:
            self.text_edit.set_popup_key_handler(handler)

    def set_text_content_silent(self, text: str, cursor_pos: int = 0) -> None:
        self.block.content = text
        if self.text_edit is None:
            return
        self._syncing = True
        try:
            self.text_edit.set_tokenized_text_silent(
                text, self._chars_map(), self._resolve_image_path
            )
            cursor = self.text_edit.textCursor()
            cursor.setPosition(max(0, min(cursor_pos, self.text_edit.document().characterCount() - 1)))
            self.text_edit.setTextCursor(cursor)
        finally:
            self._syncing = False

    def insert_inline_pill(self, char: CharacterAsset) -> None:
        if self.text_edit is None:
            return
        self.text_edit.insert_inline_pill(char, self._resolve_image_path(char))

    def get_focus_state(self) -> Tuple[str, int]:
        if self.emotion_edit is not None and self.emotion_edit.hasFocus():
            return ("emotion", self.emotion_edit.cursorPosition())
        if self.scene_location_edit is not None and self.scene_location_edit.hasFocus():
            return ("scene_location", self.scene_location_edit.cursorPosition())
        if self.scene_time_edit is not None and self.scene_time_edit.hasFocus():
            return ("scene_time", self.scene_time_edit.cursorPosition())
        if self.camera_pill is not None and self.camera_pill.edit.hasFocus():
            return ("camera_tag", self.camera_pill.edit.cursorPosition())
        if self.composition_pill is not None and self.composition_pill.edit.hasFocus():
            return ("composition_tag", self.composition_pill.edit.cursorPosition())
        if self.text_edit is not None:
            return ("content", self.text_edit.textCursor().position())
        return ("scene_location", 0)

    def restore_focus_state(self, field_name: str, cursor_pos: int) -> None:
        if field_name == "emotion" and self.emotion_edit is not None:
            self.emotion_edit.setFocus(Qt.FocusReason.OtherFocusReason)
            self.emotion_edit.setCursorPosition(max(0, min(cursor_pos, len(self.emotion_edit.text()))))
            return
        if field_name == "scene_location" and self.scene_location_edit is not None:
            self.scene_location_edit.setFocus(Qt.FocusReason.OtherFocusReason)
            self.scene_location_edit.setCursorPosition(
                max(0, min(cursor_pos, len(self.scene_location_edit.text())))
            )
            return
        if field_name == "scene_time" and self.scene_time_edit is not None:
            self.scene_time_edit.setFocus(Qt.FocusReason.OtherFocusReason)
            self.scene_time_edit.setCursorPosition(
                max(0, min(cursor_pos, len(self.scene_time_edit.text())))
            )
            return
        if field_name == "camera_tag" and self.camera_pill is not None:
            le = self.camera_pill.edit
            le.setFocus(Qt.FocusReason.OtherFocusReason)
            le.setCursorPosition(max(0, min(cursor_pos, len(le.text()))))
            return
        if field_name == "composition_tag" and self.composition_pill is not None:
            le = self.composition_pill.edit
            le.setFocus(Qt.FocusReason.OtherFocusReason)
            le.setCursorPosition(max(0, min(cursor_pos, len(le.text()))))
            return
        if self.text_edit is not None:
            self.text_edit.setFocus(Qt.FocusReason.OtherFocusReason)
            max_pos = max(0, self.text_edit.document().characterCount() - 1)
            cursor = self.text_edit.textCursor()
            cursor.setPosition(max(0, min(cursor_pos, max_pos)))
            self.text_edit.setTextCursor(cursor)
        elif self.scene_location_edit is not None:
            self.scene_location_edit.setFocus(Qt.FocusReason.OtherFocusReason)

    def clear_search_highlight(self) -> None:
        if self._speaker_search_highlighted:
            self._speaker_search_highlighted = False
            self.refresh_character_display(refresh_pills=False)
        if self.comp_thumb is not None:
            self.comp_thumb.set_search_highlighted(False)
        if self.text_edit is not None:
            self.text_edit.setExtraSelections([])
        for le in (self.emotion_edit, self.scene_location_edit, self.scene_time_edit):
            if le is not None:
                le.deselect()

    def highlight_search_match(
        self,
        field_name: str,
        raw_start: int,
        raw_end: int,
    ) -> None:
        self.clear_search_highlight()
        if field_name == "speaker":
            self._speaker_search_highlighted = True
            self.refresh_character_display(refresh_pills=False)
            return
        if field_name == "composition":
            if self.comp_thumb is not None:
                self.comp_thumb.set_search_highlighted(True)
            return
        if field_name == "scene_location" and self.scene_location_edit is not None:
            self.scene_location_edit.setSelection(raw_start, max(0, raw_end - raw_start))
            return
        if field_name == "scene_time" and self.scene_time_edit is not None:
            self.scene_time_edit.setSelection(raw_start, max(0, raw_end - raw_start))
            return
        if field_name == "emotion" and self.emotion_edit is not None:
            self.emotion_edit.setVisible(True)
            if self.emotion_add_btn is not None:
                self.emotion_add_btn.setVisible(False)
            self._fit_emotion_edit_width()
            self.emotion_edit.setSelection(raw_start, max(0, raw_end - raw_start))
            return
        if self.text_edit is not None:
            doc_start, doc_end = raw_span_to_doc_span(
                self.block.content, raw_start, raw_end
            )
            max_pos = max(0, self.text_edit.document().characterCount() - 1)
            ds = max(0, min(doc_start, max_pos))
            de = max(ds, min(doc_end, max_pos))
            sel = QTextEdit.ExtraSelection()
            fmt = QTextCharFormat()
            is_dark = theme_manager.theme == "dark"
            fmt.setBackground(QColor("#8C621F" if is_dark else "#FFE28A"))
            fmt.setForeground(QColor("#FFFFFF" if is_dark else "#1F2329"))
            sel.format = fmt
            cursor = self.text_edit.textCursor()
            cursor.setPosition(ds)
            cursor.setPosition(de, QTextCursor.MoveMode.KeepAnchor)
            sel.cursor = cursor
            self.text_edit.setExtraSelections([sel])

    def reload_field_from_block(self, field_name: str) -> None:
        self._syncing = True
        try:
            if field_name == "scene_location" and self.scene_location_edit is not None:
                self.scene_location_edit.setText(self.block.scene_location)
                self._fit_scene_meta_widths()
            elif field_name == "scene_time" and self.scene_time_edit is not None:
                self.scene_time_edit.setText(self.block.scene_time)
                self._fit_scene_meta_widths()
            elif field_name == "emotion" and self.emotion_edit is not None:
                self.emotion_edit.setText(self.block.emotion)
                self._fit_emotion_edit_width()
                self._update_emotion_visibility()
            elif field_name == "content" and self.text_edit is not None:
                self.text_edit.set_tokenized_text_silent(
                    self.block.content,
                    self._chars_map(),
                    self._resolve_image_path,
                )
        finally:
            self._syncing = False

    def focus_primary_input(self, cursor_at_end: bool = True) -> None:
        if self.text_edit is not None:
            self.text_edit.setFocus(Qt.FocusReason.OtherFocusReason)
            cursor = self.text_edit.textCursor()
            cursor.movePosition(
                QTextCursor.MoveOperation.End if cursor_at_end else QTextCursor.MoveOperation.Start
            )
            self.text_edit.setTextCursor(cursor)
        elif self.scene_location_edit is not None:
            self.scene_location_edit.setFocus(Qt.FocusReason.OtherFocusReason)

    def retranslate_ui(self, *_: object) -> None:
        self.drag_handle.setToolTip(tr("block.drag_tip"))
        if self.more_btn is not None:
            self.more_btn.setToolTip(tr("block.more_tip"))
        if self.delete_btn is not None:
            self.delete_btn.setToolTip(tr("block.delete_tip"))

        if self.block.type == "body":
            if self.text_edit is not None:
                self.text_edit.setPlaceholderText(tr("block.placeholder.body"))
        elif self.block.type == "dialogue":
            if self.emotion_add_btn is not None:
                self.emotion_add_btn.setToolTip(tr("block.add_emotion_tip"))
            if self.emotion_edit is not None:
                self.emotion_edit.setPlaceholderText(tr("block.placeholder.emotion"))
                self._fit_emotion_edit_width()
            if self.text_edit is not None:
                self.text_edit.setPlaceholderText(tr("block.placeholder.dialogue"))
            self.refresh_character_display()
        elif self.block.type == "action":
            if self.type_pill is not None:
                self.type_pill.setText(tr("editor.add_action"))
                self.type_pill.setToolTip(tr("block.action"))
            if self.text_edit is not None:
                self.text_edit.setPlaceholderText(tr("block.placeholder.action"))
        elif self.block.type == "camera":
            if self.type_pill is not None:
                self.type_pill.setToolTip(tr("block.camera"))
            if self.camera_pill is not None:
                self.camera_pill.retranslate_ui()
            self._populate_camera_pill()
            self.refresh_duration_pill()
            if self.text_edit is not None:
                self.text_edit.setPlaceholderText(tr("block.placeholder.camera"))
        elif self.block.type == "composition":
            if self.type_pill is not None:
                self.type_pill.setToolTip(tr("block.composition"))
            if self.composition_pill is not None:
                self.composition_pill.retranslate_ui()
            self._populate_composition_pill()
            self.refresh_duration_pill()
            if self.text_edit is not None:
                self.text_edit.setPlaceholderText(tr("block.placeholder.composition"))
        elif self.block.type == "scene":
            if self.scene_location_edit is not None:
                self.scene_location_edit.setPlaceholderText(tr("block.placeholder.scene_location"))
            if self.scene_time_edit is not None:
                self.scene_time_edit.setPlaceholderText(tr("block.placeholder.scene_time"))
            self._fit_scene_meta_widths()

    def apply_theme(self, *_: object) -> None:
        p = theme_manager.palette
        s = theme_manager.scaled
        scale = theme_manager.scale

        def sf(px: float, minimum: float = 9.5) -> str:
            return f"{max(minimum, round(px * scale, 1)):g}px"

        drag_sz = s(12, 10)
        self.drag_handle.setIconSize(QSize(drag_sz, drag_sz))
        self.drag_handle.setIcon(get_icon("drag", p.text_muted, drag_sz, self))
        if self.text_edit is not None:
            self._syncing = True
            try:
                self.text_edit.refresh_inline_pills(self._chars_map(), self._resolve_image_path)
            finally:
                self._syncing = False

        if self.block.type == "body":
            pass
        elif self.block.type == "dialogue":
            if self.avatar is not None:
                self.avatar.set_avatar_size(s(26, 20), s(6, 4))
            if self.char_btn is not None:
                self.char_btn.setMaximumWidth(s(146, 96))
            if self.emotion_edit is not None:
                self._fit_emotion_edit_width()
                self._update_emotion_visibility()
            if hasattr(self, "_inner_layout"):
                self._inner_layout.setContentsMargins(s(4, 3), s(6, 4), s(2, 1), s(6, 4))
                self._inner_layout.setSpacing(s(6, 4))
            self.refresh_character_display(refresh_pills=False)
        elif self.block.type == "action":
            if self.color_bar is not None:
                self.color_bar.setStyleSheet(
                    f"background-color: {p.action_bar}; border-top-left-radius: {s(6, 4)}px; "
                    f"border-bottom-left-radius: {s(6, 4)}px; border: none;"
                )
            if self.type_pill is not None:
                ic_sz = s(12, 10)
                self.type_pill.setIconSize(QSize(ic_sz, ic_sz))
                self.type_pill.setIcon(get_icon("feather", p.action_text, ic_sz, self))
                self.type_pill.setStyleSheet(
                    f"QToolButton#BlockTypePill {{ color: {p.action_text}; }}"
                )
        if self.block.type == "camera":
            if self.color_bar is not None:
                self.color_bar.setStyleSheet(
                    f"background-color: {p.camera_bar}; border-top-left-radius: {s(6, 4)}px; "
                    f"border-bottom-left-radius: {s(6, 4)}px; border: none;"
                )
            if self.type_pill is not None:
                ic_sz = s(13, 10)
                self.type_pill.setIconSize(QSize(ic_sz, ic_sz))
                self.type_pill.setIcon(get_icon("camera", p.camera_tag_text, ic_sz, self))
            if self.camera_pill is not None:
                self.camera_pill.apply_theme()
            self.refresh_duration_pill()
            if self.comp_thumb is not None:
                self.comp_thumb.apply_scale()
                self.refresh_composition_thumb()
        elif self.block.type == "composition":
            if self.color_bar is not None:
                self.color_bar.setStyleSheet(
                    f"background-color: {p.comp_bar}; border-top-left-radius: {s(6, 4)}px; "
                    f"border-bottom-left-radius: {s(6, 4)}px; border: none;"
                )
            if self.type_pill is not None:
                ic_sz = s(13, 10)
                self.type_pill.setIconSize(QSize(ic_sz, ic_sz))
                self.type_pill.setIcon(get_icon("composition", p.comp_tag_text, ic_sz, self))
            if self.composition_pill is not None:
                self.composition_pill.apply_theme()
            self.refresh_duration_pill()
            if self.comp_thumb is not None:
                self.comp_thumb.apply_scale()
                self.refresh_composition_thumb()
        elif self.block.type == "scene":
            if hasattr(self, "scene_sep_label"):
                self.scene_sep_label.setStyleSheet(f"color: {p.text_muted}; font-weight: 700;")
            self._fit_scene_meta_widths()

        if self.text_edit is not None:
            self.text_edit.recalculate_height()

    def dispose(self) -> None:
        try:
            i18n.language_changed.disconnect(self.retranslate_ui)
        except (RuntimeError, TypeError):
            pass
        try:
            theme_manager.theme_changed.disconnect(self.apply_theme)
        except (RuntimeError, TypeError):
            pass
        try:
            theme_manager.scale_changed.disconnect(self.apply_theme)
        except (RuntimeError, TypeError):
            pass
        if self.emotion_add_btn is not None:
            self.emotion_add_btn.dispose()
        if self.more_btn is not None:
            self.more_btn.dispose()
        if self.delete_btn is not None:
            self.delete_btn.dispose()
