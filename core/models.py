"""Core dataclass data models for XiyunScriptDesk."""

from __future__ import annotations

import copy
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Literal, Optional, Tuple

BlockType = Literal["body", "dialogue", "action", "camera", "composition", "scene"]
VALID_BLOCK_TYPES = ("body", "dialogue", "action", "camera", "composition", "scene")
SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

ASSET_CATEGORY_ALL = "all"
ASSET_CATEGORY_CHARACTER = "character"
ASSET_CATEGORY_SCENE = "scene"
BUILTIN_ASSET_CATEGORIES: Tuple[str, ...] = (
    ASSET_CATEGORY_CHARACTER,
    ASSET_CATEGORY_SCENE,
)


def normalize_asset_category(raw: Optional[str]) -> str:
    """Normalize an asset category key (empty defaults to built-in 'character')."""
    val = str(raw or "").strip()
    if not val or val == ASSET_CATEGORY_ALL:
        return ASSET_CATEGORY_CHARACTER
    if val in BUILTIN_ASSET_CATEGORIES:
        return val
    return val[:24]


@dataclass
class CharacterAsset:
    id: str
    name: str
    image_rel_path: str       # Relative path inside project dir, e.g. "assets/a1b2c3d4_A.png"
    color_key: str            # Key from the 12-color Morandi palette
    alias: str = ""           # Optional short alias, e.g. A / B / C
    source_image_rel_path: str = ""  # Preserved original uncropped image path for re-cropping
    category: str = ASSET_CATEGORY_CHARACTER  # "character" | "scene" | user custom tag

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "CharacterAsset":
        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "")),
            image_rel_path=str(data.get("image_rel_path", "")),
            color_key=str(data.get("color_key", "coral")),
            alias=str(data.get("alias", "") or ""),
            source_image_rel_path=str(data.get("source_image_rel_path", "") or ""),
            category=normalize_asset_category(data.get("category")),
        )

    def clone(self) -> "CharacterAsset":
        return CharacterAsset(
            id=self.id,
            name=self.name,
            image_rel_path=self.image_rel_path,
            color_key=self.color_key,
            alias=self.alias,
            source_image_rel_path=self.source_image_rel_path,
            category=self.category,
        )


@dataclass
class ScriptBlock:
    id: str
    type: BlockType
    content: str = ""
    character_id: Optional[str] = None
    emotion: str = ""
    camera_tag: str = "medium"
    composition_tag: str = "rule_of_thirds"
    composition_spec: Optional[Dict[str, Any]] = None
    scene_location: str = ""
    scene_time: str = ""
    duration_sec: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "ScriptBlock":
        raw_type = str(data.get("type", "dialogue"))
        block_type: BlockType = (
            raw_type if raw_type in VALID_BLOCK_TYPES else "dialogue"  # type: ignore[assignment]
        )
        char_id = data.get("character_id")
        raw_spec = data.get("composition_spec")
        comp_spec = copy.deepcopy(raw_spec) if isinstance(raw_spec, dict) else None
        raw_dur = data.get("duration_sec", 0.0)
        try:
            dur_val = float(raw_dur) if not isinstance(raw_dur, bool) and raw_dur is not None else 0.0
        except (TypeError, ValueError):
            dur_val = 0.0
        dur_val = round(max(0.0, min(600.0, dur_val)), 1)
        return cls(
            id=str(data.get("id", "")),
            type=block_type,
            content=str(data.get("content", "") or ""),
            character_id=str(char_id) if char_id else None,
            emotion=str(data.get("emotion", "") or ""),
            camera_tag=str(data.get("camera_tag", "medium") or "medium"),
            composition_tag=str(data.get("composition_tag", "rule_of_thirds") or "rule_of_thirds"),
            composition_spec=comp_spec,
            scene_location=str(data.get("scene_location", "") or ""),
            scene_time=str(data.get("scene_time", "") or ""),
            duration_sec=dur_val,
        )

    def clone(self) -> "ScriptBlock":
        return ScriptBlock(
            id=self.id,
            type=self.type,
            content=self.content,
            character_id=self.character_id,
            emotion=self.emotion,
            camera_tag=self.camera_tag,
            composition_tag=self.composition_tag,
            composition_spec=copy.deepcopy(self.composition_spec) if self.composition_spec is not None else None,
            scene_location=self.scene_location,
            scene_time=self.scene_time,
            duration_sec=self.duration_sec,
        )


@dataclass
class ScriptProject:
    id: str
    title: str
    characters: List[CharacterAsset] = field(default_factory=list)
    blocks: List[ScriptBlock] = field(default_factory=list)
    updated_at: float = 0.0
    asset_categories: List[str] = field(default_factory=list)  # User-defined custom asset tags
    description: str = ""  # Optional 1-line summary shown on project list cards
    pinned: bool = False  # Optional pin-to-top flag in project list

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "characters": [c.to_dict() for c in self.characters],
            "blocks": [b.to_dict() for b in self.blocks],
            "updated_at": float(self.updated_at),
            "asset_categories": list(self.asset_categories),
            "description": self.description,
            "pinned": bool(self.pinned),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ScriptProject":
        chars_raw = data.get("characters", [])
        blocks_raw = data.get("blocks", [])
        raw_cats = data.get("asset_categories", [])
        custom_cats: List[str] = []
        seen_l: set[str] = {ASSET_CATEGORY_ALL, *BUILTIN_ASSET_CATEGORIES}
        if isinstance(raw_cats, list):
            for entry in raw_cats:
                clean = str(entry or "").strip()[:24]
                if clean and clean.lower() not in seen_l:
                    seen_l.add(clean.lower())
                    custom_cats.append(clean)
        chars = [CharacterAsset.from_dict(c) for c in chars_raw if isinstance(c, dict)]
        for ch in chars:
            if ch.category not in BUILTIN_ASSET_CATEGORIES and ch.category.lower() not in seen_l:
                seen_l.add(ch.category.lower())
                custom_cats.append(ch.category)
        raw_desc = str(data.get("description", "") or "")
        clean_desc = " ".join(raw_desc.split()).strip()[:160]
        return cls(
            id=str(data.get("id", "")),
            title=str(data.get("title", "Untitled") or "Untitled"),
            characters=chars,
            blocks=[
                ScriptBlock.from_dict(b) for b in blocks_raw if isinstance(b, dict)
            ],
            updated_at=float(data.get("updated_at", 0.0) or 0.0),
            asset_categories=custom_cats,
            description=clean_desc,
            pinned=bool(data.get("pinned", False)),
        )

    def clone(self) -> "ScriptProject":
        return ScriptProject(
            id=self.id,
            title=self.title,
            characters=[c.clone() for c in self.characters],
            blocks=[b.clone() for b in self.blocks],
            updated_at=self.updated_at,
            asset_categories=list(self.asset_categories),
            description=self.description,
            pinned=bool(self.pinned),
        )

    def get_character(self, character_id: Optional[str]) -> Optional[CharacterAsset]:
        if not character_id:
            return None
        for char in self.characters:
            if char.id == character_id:
                return char
        return None

    def all_asset_categories(self) -> List[str]:
        """Return ordered category keys: built-ins ('character', 'scene') + custom tags."""
        out: List[str] = list(BUILTIN_ASSET_CATEGORIES)
        seen_l: set[str] = {ASSET_CATEGORY_ALL, *BUILTIN_ASSET_CATEGORIES}
        for cat in self.asset_categories:
            clean = str(cat or "").strip()[:24]
            if clean and clean.lower() not in seen_l:
                seen_l.add(clean.lower())
                out.append(clean)
        for ch in self.characters:
            cat = normalize_asset_category(ch.category)
            if cat.lower() not in seen_l:
                seen_l.add(cat.lower())
                out.append(cat)
        return out

    def speaking_characters(self) -> List[CharacterAsset]:
        """Return only assets classified as speaking characters ('character')."""
        return [c for c in self.characters if c.category == ASSET_CATEGORY_CHARACTER]

    def characters_in_category(self, category: str) -> List[CharacterAsset]:
        if not category or category == ASSET_CATEGORY_ALL:
            return list(self.characters)
        return [c for c in self.characters if c.category == category]

    def add_asset_category(self, name: str, reserved_labels: Optional[set[str]] = None) -> Optional[str]:
        clean = str(name or "").strip()[:24]
        if not clean:
            return None
        low = clean.lower()
        blocked = {ASSET_CATEGORY_ALL, *BUILTIN_ASSET_CATEGORIES}
        if reserved_labels:
            blocked.update(lbl.strip().lower() for lbl in reserved_labels if lbl)
        if low in blocked:
            return None
        if any(c.lower() == low for c in self.asset_categories):
            return None
        self.asset_categories.append(clean)
        return clean

    def rename_asset_category(
        self,
        old_name: str,
        new_name: str,
        reserved_labels: Optional[set[str]] = None,
    ) -> Optional[str]:
        if old_name in BUILTIN_ASSET_CATEGORIES or old_name not in self.asset_categories:
            return None
        clean = str(new_name or "").strip()[:24]
        if not clean or clean == old_name:
            return None
        low = clean.lower()
        blocked = {ASSET_CATEGORY_ALL, *BUILTIN_ASSET_CATEGORIES}
        if reserved_labels:
            blocked.update(lbl.strip().lower() for lbl in reserved_labels if lbl)
        if low in blocked:
            return None
        if any(c.lower() == low and c != old_name for c in self.asset_categories):
            return None
        idx = self.asset_categories.index(old_name)
        self.asset_categories[idx] = clean
        for ch in self.characters:
            if ch.category == old_name:
                ch.category = clean
        return clean

    def delete_asset_category(self, name: str) -> int:
        if name in BUILTIN_ASSET_CATEGORIES or name not in self.asset_categories:
            return 0
        self.asset_categories = [c for c in self.asset_categories if c != name]
        moved = 0
        for ch in self.characters:
            if ch.category == name:
                ch.category = ASSET_CATEGORY_CHARACTER
                moved += 1
        return moved
