"""Preview and confirm dialog for converting AI script text into native ScriptBlocks."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, List, Optional, Tuple

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.ai_parser import preserve_composition_specs
from core.exporter import _camera_tag_for_lang, _composition_tag_for_lang, resolve_inline_refs
from core.i18n import i18n, tr
from core.models import CharacterAsset, ScriptBlock, ScriptProject
from ui.theme import theme_manager
from ui.widgets.composition_thumb import CompositionThumbWidget
from ui.widgets.custom_dialogs import BaseStyledDialog


def _type_badge_info(block: ScriptBlock, project: ScriptProject, lang: str) -> Tuple[str, str, str]:
    """Return (label_text, bg_hex, fg_hex) for a preview row badge."""
    p = theme_manager.palette
    if block.type == "scene":
        return (tr("block.scene"), p.scene_card_header_bg, p.text_primary)
    if block.type == "camera":
        tag = _camera_tag_for_lang(block.camera_tag, lang)
        return (f"{tr('block.camera')} · {tag}", p.accent_soft, p.accent)
    if block.type == "composition":
        tag = _composition_tag_for_lang(block.composition_tag, lang)
        return (f"{tr('block.composition')} · {tag}", p.comp_bg, p.comp_tag_text)
    if block.type == "action":
        return (tr("block.action"), p.surface_hover, p.text_secondary)
    if block.type == "dialogue":
        char = project.get_character(block.character_id)
        speaker = (char.name or char.alias) if char else tr("block.unassigned")
        lbl = f"{tr('block.dialogue')} · {speaker}"
        return (lbl, p.accent_soft, p.accent)
    return (tr("block.body"), p.surface_hover, p.text_secondary)


def _preview_text(block: ScriptBlock, project: ScriptProject, lang: str) -> str:
    if block.type == "scene":
        loc = block.scene_location.strip() or ("未命名地点" if lang == "zh" else "Untitled")
        t_str = f" · {block.scene_time.strip()}" if block.scene_time.strip() else ""
        return f"{loc}{t_str}"
    body = resolve_inline_refs(block.content, project, lang).replace("\n", " ").strip()
    if block.type == "dialogue" and block.emotion.strip():
        return f"（{block.emotion.strip()}）{body}"
    return body or "—"


def _estimate_preserved_indices(old_blocks: List[ScriptBlock], new_blocks: List[ScriptBlock]) -> set[int]:
    """Simulate preserve_composition_specs on clones to highlight which rows retain visuals."""
    clones = [b.clone() for b in new_blocks]
    preserve_composition_specs(old_blocks, clones)
    return {i for i, b in enumerate(clones) if b.composition_spec is not None}


class ScriptConvertDialog(BaseStyledDialog):
    """Modal preview letting user apply parsed AI blocks via Replace Scene, Replace Block, or Insert."""

    def __init__(
        self,
        project: ScriptProject,
        parsed_blocks: List[ScriptBlock],
        scope: str,
        scene_range: Optional[Tuple[int, int, str]] = None,
        active_block_idx: Optional[int] = None,
        resolve_image_path: Optional[Callable[[CharacterAsset], Optional[Path]]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(tr("ai.convert_dialog_title"), parent)
        self._project = project
        self._parsed_blocks = parsed_blocks
        self._scene_range = scene_range
        self._active_block_idx = active_block_idx
        self._resolve_image_path = resolve_image_path or (lambda _c: None)
        self._chars_map = {c.id: c for c in project.characters}
        self._ai_comp_indices = {
            i for i, b in enumerate(parsed_blocks) if b.composition_spec is not None
        }
        self._mode_btns: dict[str, QToolButton] = {}
        self._comp_side_boxes: List[QWidget] = []
        self._keep_badges: List[QLabel] = []
        self._comp_thumbs: List[CompositionThumbWidget] = []

        # Pick smart default apply mode matching user intent
        starts_with_scene = bool(parsed_blocks and parsed_blocks[0].type == "scene")
        has_scene_block = any(b.type == "scene" for b in parsed_blocks)
        if scope == "block" and not has_scene_block and active_block_idx is not None:
            self.selected_mode = "replace_active"
        elif scene_range is not None and (starts_with_scene or scope in ("scene", "pin_scene")):
            self.selected_mode = "replace_scene"
        else:
            self.selected_mode = "insert_after"

        self.resize(690, 540)
        self.setMinimumSize(560, 400)

        p = theme_manager.palette

        # Mode selector section
        mode_lbl = QLabel(tr("ai.convert_mode_label"), self._body_widget)
        mode_lbl.setObjectName("CompSubLabel")
        self.content_layout.addWidget(mode_lbl)

        mode_box = QVBoxLayout()
        mode_box.setSpacing(6)

        if scene_range is not None:
            s_start, s_end, s_title = scene_range
            btn_sc = self._make_mode_btn(
                "replace_scene",
                tr("ai.convert_mode_replace_scene", scene=s_title, count=max(0, s_end - s_start)),
            )
            mode_box.addWidget(btn_sc)

        if active_block_idx is not None:
            btn_act = self._make_mode_btn(
                "replace_active",
                tr("ai.convert_mode_replace_active", idx=active_block_idx + 1),
            )
            mode_box.addWidget(btn_act)

        btn_ins = self._make_mode_btn("insert_after", tr("ai.convert_mode_insert_after"))
        mode_box.addWidget(btn_ins)
        self.content_layout.addLayout(mode_box)

        # Preview header
        prev_lbl = QLabel(tr("ai.convert_preview_title", count=len(parsed_blocks)), self._body_widget)
        prev_lbl.setObjectName("CompSubLabel")
        self.content_layout.addWidget(prev_lbl)

        # Scrollable preview rows
        scroll = QScrollArea(self._body_widget)
        scroll.setObjectName("TransparentScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        host = QWidget(scroll)
        host.setObjectName("TransparentHost")
        rows_lay = QVBoxLayout(host)
        rows_lay.setContentsMargins(0, 0, 4, 4)
        rows_lay.setSpacing(6)
        rows_lay.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

        lang = i18n.language
        for idx, blk in enumerate(parsed_blocks):
            row = QFrame(host)
            row.setObjectName("CompSlotCard")
            row.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
            rl = QHBoxLayout(row)
            rl.setContentsMargins(10, 7, 10, 7)
            rl.setSpacing(8)

            badge_text, bg_hex, fg_hex = _type_badge_info(blk, project, lang)
            badge = QLabel(badge_text, row)
            badge.setStyleSheet(
                f"background-color: {bg_hex}; color: {fg_hex}; border-radius: 5px;"
                f"padding: 2px 7px; font-size: 11px; font-weight: 700;"
            )
            badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            rl.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)

            txt = QLabel(_preview_text(blk, project, lang), row)
            txt.setWordWrap(True)
            txt.setStyleSheet(f"color: {p.text_primary}; font-size: 12px;")
            rl.addWidget(txt, 1)

            side_box = QWidget(row)
            side_lay = QVBoxLayout(side_box)
            side_lay.setContentsMargins(0, 0, 0, 0)
            side_lay.setSpacing(4)
            side_lay.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)

            keep_lbl = QLabel(tr("ai.convert_preserve_comp"), side_box)
            keep_lbl.setObjectName("CompSavedBadge")
            keep_lbl.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            side_lay.addWidget(keep_lbl, 0, Qt.AlignmentFlag.AlignRight)

            thumb = CompositionThumbWidget(side_box)
            side_lay.addWidget(thumb, 0, Qt.AlignmentFlag.AlignRight)

            side_box.setVisible(False)
            rl.addWidget(side_box, 0, Qt.AlignmentFlag.AlignTop)
            self._comp_side_boxes.append(side_box)
            self._keep_badges.append(keep_lbl)
            self._comp_thumbs.append(thumb)

            rows_lay.addWidget(row)

        rows_lay.addStretch(1)
        scroll.setWidget(host)
        self.content_layout.addWidget(scroll, 1)

        # Footer
        footer = QHBoxLayout()
        footer.setSpacing(8)
        footer.addStretch(1)

        cancel_btn = QPushButton(tr("common.cancel"), self._body_widget)
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        footer.addWidget(cancel_btn)

        apply_btn = QPushButton(tr("ai.convert_apply_btn"), self._body_widget)
        apply_btn.setObjectName("PrimaryButton")
        apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        apply_btn.setDefault(True)
        apply_btn.clicked.connect(self.accept)
        footer.addWidget(apply_btn)

        self.content_layout.addLayout(footer)
        self._sync_mode_ui()

    def _make_mode_btn(self, mode_key: str, text: str) -> QToolButton:
        btn = QToolButton(self._body_widget)
        btn.setObjectName("CompSegBtn")
        btn.setText(text)
        btn.setCheckable(True)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        btn.setMinimumHeight(theme_manager.scaled(30, 26))
        btn.clicked.connect(lambda _c=False, mk=mode_key: self._select_mode(mk))
        self._mode_btns[mode_key] = btn
        return btn

    def _select_mode(self, mode_key: str) -> None:
        self.selected_mode = mode_key
        self._sync_mode_ui()

    def _sync_mode_ui(self) -> None:
        for k, btn in self._mode_btns.items():
            btn.setChecked(k == self.selected_mode)

        old_slice: List[ScriptBlock] = []
        if self.selected_mode == "replace_scene" and self._scene_range is not None:
            s_start, s_end, _ = self._scene_range
            old_slice = self._project.blocks[s_start:s_end]
        elif self.selected_mode == "replace_active" and self._active_block_idx is not None:
            if 0 <= self._active_block_idx < len(self._project.blocks):
                old_slice = [self._project.blocks[self._active_block_idx]]

        sim_clones = [b.clone() for b in self._parsed_blocks]
        if old_slice:
            preserve_composition_specs(old_slice, sim_clones)

        for idx, sim_blk in enumerate(sim_clones):
            spec = sim_blk.composition_spec
            has_spec = spec is not None
            self._comp_side_boxes[idx].setVisible(has_spec)
            if has_spec:
                is_ai = idx in self._ai_comp_indices
                self._keep_badges[idx].setText(
                    tr("ai.convert_ai_comp" if is_ai else "ai.convert_preserve_comp")
                )
                self._comp_thumbs[idx].set_data(spec, self._chars_map, self._resolve_image_path)
