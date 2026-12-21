"""Global Undo/Redo snapshot history stack (max 80 steps) with cursor restore metadata."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Set

from core.models import ScriptProject


@dataclass
class HistoryEntry:
    project_snapshot: ScriptProject
    active_block_id: Optional[str] = None
    field_name: str = "content"
    cursor_pos: int = 0

    def clone(self) -> "HistoryEntry":
        return HistoryEntry(
            project_snapshot=self.project_snapshot.clone(),
            active_block_id=self.active_block_id,
            field_name=self.field_name,
            cursor_pos=self.cursor_pos,
        )


class HistoryStack:
    """Bounded snapshot stack supporting global Undo/Redo across blocks and characters."""

    def __init__(self, max_steps: int = 80) -> None:
        self.max_steps = max(1, int(max_steps))
        self._undo_stack: List[HistoryEntry] = []
        self._redo_stack: List[HistoryEntry] = []

    @property
    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    @property
    def undo_count(self) -> int:
        return len(self._undo_stack)

    @property
    def redo_count(self) -> int:
        return len(self._redo_stack)

    def clear(self) -> None:
        self._undo_stack.clear()
        self._redo_stack.clear()

    def push(self, entry: HistoryEntry) -> None:
        self._undo_stack.append(entry.clone())
        if len(self._undo_stack) > self.max_steps:
            del self._undo_stack[: len(self._undo_stack) - self.max_steps]
        self._redo_stack.clear()

    def undo(self, current_entry: HistoryEntry) -> Optional[HistoryEntry]:
        if not self._undo_stack:
            return None
        target = self._undo_stack.pop()
        self._redo_stack.append(current_entry.clone())
        if len(self._redo_stack) > self.max_steps:
            del self._redo_stack[: len(self._redo_stack) - self.max_steps]
        return target.clone()

    def redo(self, current_entry: HistoryEntry) -> Optional[HistoryEntry]:
        if not self._redo_stack:
            return None
        target = self._redo_stack.pop()
        self._undo_stack.append(current_entry.clone())
        if len(self._undo_stack) > self.max_steps:
            del self._undo_stack[: len(self._undo_stack) - self.max_steps]
        return target.clone()

    def referenced_asset_paths(self) -> Set[str]:
        """Collect all image_rel_path and source_image_rel_path references held in undo/redo snapshots."""
        refs: Set[str] = set()
        for entry in (*self._undo_stack, *self._redo_stack):
            for char in entry.project_snapshot.characters:
                if char.image_rel_path:
                    refs.add(char.image_rel_path)
                if char.source_image_rel_path:
                    refs.add(char.source_image_rel_path)
        return refs
