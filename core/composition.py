"""Pure-Python modular visual composition spec engine (zero Qt imports)."""

from __future__ import annotations

import copy
import json
from typing import Any, Dict, List, Optional, Tuple

from core.i18n import tr
from core.models import ScriptProject

ALL_COMPOSITION_TEMPLATES: Tuple[str, ...] = (
    "rule_of_thirds",
    "center",
    "symmetry",
    "foreground_frame",
    "over_shoulder",
    "negative_space",
    "low_angle",
    "high_angle",
    "pov",
    "diagonal",
)
# Backward-compatible alias
CORE_COMPOSITION_TEMPLATES: Tuple[str, ...] = ALL_COMPOSITION_TEMPLATES

ASPECT_RATIOS: Tuple[Tuple[str, int, int], ...] = (
    ("16:9", 16, 9),
    ("9:16", 9, 16),
    ("2.39:1", 239, 100),
    ("4:3", 4, 3),
    ("1:1", 1, 1),
)
VALID_ASPECT_RATIOS: Tuple[str, ...] = tuple(item[0] for item in ASPECT_RATIOS)

FRAMING_KEYS: Tuple[str, ...] = (
    "full_body",
    "knees",
    "half_body",
    "bust",
    "head_closeup",
)

EXTRA_POS_KEYS: Tuple[str, ...] = (
    "left",
    "center",
    "right",
    "back_left",
    "back_right",
)
MAX_EXTRA_CHARACTERS = 3

FACING_KEYS: Tuple[str, ...] = (
    "front",
    "three_quarter_left",
    "three_quarter_right",
    "left",
    "right",
    "back",
    "over_shoulder_look",
)

FRAME_SHAPE_KEYS: Tuple[str, ...] = ("doorway", "window", "arch", "foliage", "sides")
FG_BLUR_KEYS: Tuple[str, ...] = ("sharp", "soft", "heavy", "silhouette")
SYM_MODE_KEYS: Tuple[str, ...] = ("vertical_axis", "corridor", "reflection")
VIGNETTE_KEYS: Tuple[str, ...] = ("none", "soft", "strong")
TILT_KEYS: Tuple[str, ...] = ("mild", "dramatic")
POV_FRAME_KEYS: Tuple[str, ...] = ("clean", "hands", "viewfinder")
DIAG_DIR_KEYS: Tuple[str, ...] = ("bl_tr", "tl_br")

BG_VISUAL_KEYS: Tuple[str, ...] = (
    "auto",
    "mountains",
    "city_street",
    "classroom",
    "hallway",
    "sea_horizon",
    "neon_night",
    "forest",
    "interior",
)
FG_VISUAL_KEYS: Tuple[str, ...] = (
    "auto",
    "roadside_tree",
    "door_frame",
    "window_frame",
    "blurred_crowd",
    "branches",
    "table_cup",
    "railing",
    "rain_bokeh",
)

SLOT_ORDER: Tuple[str, ...] = ("background", "subject", "foreground")
SLOT_CODES: Dict[str, str] = {
    "background": "A",
    "subject": "B",
    "foreground": "C",
}

SWATCH_COLORS: Tuple[str, ...] = (
    "#5B7FA6",
    "#2E8B7A",
    "#4A5568",
    "#B07D62",
    "#7C6A96",
    "#C07A5B",
)

DEFAULT_SLOT_COLORS: Dict[str, str] = {
    "background": "#5B7FA6",
    "subject": "#2E8B7A",
    "foreground": "#4A5568",
}

# (visual_key, color_hex, {"zh": label, "en": label, "ja": label})
QUICK_PRESETS: Dict[str, Tuple[Tuple[str, str, Dict[str, str]], ...]] = {
    "background": (
        ("mountains", "#5B7FA6", {"zh": "山川远景", "en": "Mountains", "ja": "山並み"}),
        ("city_street", "#64748B", {"zh": "都市街道", "en": "City street", "ja": "都会の街"}),
        ("classroom", "#7B9887", {"zh": "明亮教室", "en": "Classroom", "ja": "教室"}),
        ("hallway", "#8B7D6B", {"zh": "走廊纵深", "en": "Hallway", "ja": "廊下の奥"}),
        ("sea_horizon", "#3B82A6", {"zh": "海平线", "en": "Sea horizon", "ja": "水平線"}),
        ("neon_night", "#5A4B81", {"zh": "夜空霓虹", "en": "Neon night", "ja": "ネオンの夜"}),
        ("forest", "#3F7358", {"zh": "幽深森林", "en": "Forest", "ja": "森"}),
        ("interior", "#A47B5E", {"zh": "暖光室内", "en": "Warm room", "ja": "室内"}),
    ),
    "subject": (
        ("auto", "#2E8B7A", {"zh": "静止站立", "en": "Standing", "ja": "立ち姿"}),
        ("auto", "#5B7FA6", {"zh": "缓步向前", "en": "Walking", "ja": "歩行"}),
        ("auto", "#7C6A96", {"zh": "凭窗凝望", "en": "By window", "ja": "窓辺"}),
        ("auto", "#B07D62", {"zh": "桌前对坐", "en": "At desk", "ja": "机の前"}),
        ("auto", "#4A5568", {"zh": "孤独背影", "en": "Lone back", "ja": "後ろ姿"}),
        ("auto", "#C07A5B", {"zh": "道具特写", "en": "Hero prop", "ja": "小物"}),
    ),
    "foreground": (
        ("roadside_tree", "#466B52", {"zh": "道路上的树", "en": "Roadside tree", "ja": "道端の木"}),
        ("door_frame", "#6E523F", {"zh": "老旧木门框", "en": "Door frame", "ja": "木のドア枠"}),
        ("window_frame", "#4F6478", {"zh": "玻璃窗框", "en": "Window frame", "ja": "窓枠"}),
        ("blurred_crowd", "#555B6E", {"zh": "虚化人群", "en": "Blurred crowd", "ja": "ぼけた人影"}),
        ("branches", "#3B6B4C", {"zh": "前景花枝", "en": "Branches", "ja": "手前の枝葉"}),
        ("table_cup", "#9E7054", {"zh": "桌面茶杯", "en": "Tea cup", "ja": "卓上のカップ"}),
        ("railing", "#546070", {"zh": "金属栏杆", "en": "Railing", "ja": "手すり"}),
        ("rain_bokeh", "#4D6D9A", {"zh": "雨滴光斑", "en": "Rain bokeh", "ja": "雨粒ボケ"}),
    ),
}

QUICK_CHIPS: Dict[str, Dict[str, Tuple[str, ...]]] = {
    slot_key: {
        lang: tuple(item[2][lang] for item in presets)
        for lang in ("zh", "en", "ja")
    }
    for slot_key, presets in QUICK_PRESETS.items()
}

_BG_KEYWORDS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("city_street", ("街", "都市", "城市", "马路", "楼", "巷", "city", "street", "urban", "road", "都会", "街並", "通り")),
    ("classroom", ("教室", "课堂", "黑板", "学校", "课桌", "classroom", "school", "chalkboard")),
    ("hallway", ("走廊", "廊道", "长廊", "过道", "楼梯间", "hallway", "corridor", "廊下")),
    ("sea_horizon", ("海", "海平线", "沙滩", "海岸", "海面", "湖", "sea", "ocean", "beach", "horizon", "水平線")),
    ("neon_night", ("霓虹", "夜", "星空", "赛博", "夜市", "neon", "night", "cyber", "skyline", "ネオン", "夜空")),
    ("forest", ("森林", "树林", "丛林", "竹林", "树", "forest", "woods", "trees", "森", "林")),
    ("interior", ("室内", "房间", "客厅", "卧室", "咖啡", "书房", "room", "interior", "cafe", "home", "部屋", "室内")),
    ("mountains", ("山", "峰", "丘", "原野", "云海", "草原", "mountain", "hill", "ridge", "valley", "山並")),
)

_FG_KEYWORDS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("door_frame", ("门", "门框", "拱门", "门廊", "door", "doorway", "ドア")),
    ("window_frame", ("窗", "窗框", "玻璃", "window", "glass", "窓")),
    ("blurred_crowd", ("人", "人群", "路人", "背影", "人影", "crowd", "people", "passerby", "人影", "群衆")),
    ("branches", ("花", "枝", "叶", "草", "樱", "branch", "leaf", "flower", "foliage", "枝葉", "花")),
    ("table_cup", ("杯", "茶", "咖啡", "桌", "书", "道具", "cup", "mug", "table", "desk", "カップ", "卓")),
    ("railing", ("栏", "栏杆", "围栏", "扶手", "阳台", "railing", "fence", "balcony", "手すり")),
    ("rain_bokeh", ("雨", "光斑", "虚化", "雪", "水滴", "rain", "bokeh", "glow", "light", "雨", "ボケ")),
    ("roadside_tree", ("树", "树干", "电线杆", "柱", "路", "tree", "pillar", "pole", "木")),
)

_DEFAULT_PARAMS_BY_TEMPLATE: Dict[str, Dict[str, Any]] = {
    "rule_of_thirds": {
        "anchor": "left_third",
        "vertical": "middle",
        "horizon": "lower",
        "fg_ratio": 18,
    },
    "center": {
        "vignette": "soft",
        "vertical": "middle",
        "fg_ratio": 10,
    },
    "symmetry": {
        "sym_mode": "vertical_axis",
        "fg_ratio": 15,
    },
    "foreground_frame": {
        "frame_shape": "doorway",
        "fg_ratio": 32,
        "fg_blur": "soft",
        "anchor": "center",
    },
    "over_shoulder": {
        "shoulder_side": "left",
        "fg_ratio": 30,
    },
    "negative_space": {
        "space_side": "right",
        "space_ratio": 60,
        "fg_ratio": 0,
    },
    "low_angle": {
        "tilt": "mild",
        "anchor": "center",
        "fg_ratio": 14,
    },
    "high_angle": {
        "tilt": "mild",
        "anchor": "center",
        "fg_ratio": 10,
    },
    "pov": {
        "pov_frame": "hands",
        "anchor": "center",
        "fg_ratio": 22,
    },
    "diagonal": {
        "diag_dir": "bl_tr",
        "anchor": "center",
        "fg_ratio": 16,
    },
}


def _slot_default(
    kind: str,
    facing: str,
    color: str,
    framing: str = "half_body",
    visual: str = "auto",
    include_extras: bool = False,
) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "kind": kind,
        "text": "",
        "character_id": None,
        "facing": facing,
        "framing": framing,
        "pose": "",
        "color": color,
        "visual": visual,
    }
    if include_extras:
        out["extra_characters"] = []
    return out


_DEFAULT_SLOTS_BY_TEMPLATE: Dict[str, Dict[str, Dict[str, Any]]] = {
    tmpl: {
        "background": _slot_default("text", "front", "#5B7FA6"),
        "subject": _slot_default(
            "character",
            "three_quarter_left" if tmpl == "over_shoulder" else (
                "three_quarter_right" if tmpl in ("rule_of_thirds", "negative_space", "diagonal") else "front"
            ),
            "#2E8B7A",
            framing="full_body" if tmpl == "low_angle" else "half_body",
            include_extras=True,
        ),
        "foreground": _slot_default(
            "character" if tmpl == "over_shoulder" else "text",
            "back" if tmpl == "over_shoulder" else "front",
            "#B07D62" if tmpl == "over_shoulder" else "#4A5568",
            framing="bust" if tmpl == "over_shoulder" else "half_body",
        ),
    }
    for tmpl in ALL_COMPOSITION_TEMPLATES
}


def resolve_core_template(raw_tag: str) -> str:
    tag = str(raw_tag or "").strip()
    if tag in ALL_COMPOSITION_TEMPLATES:
        return tag
    return "rule_of_thirds"


def _clamp_int(val: Any, lo: int, hi: int, default: int) -> int:
    try:
        num = int(round(float(val)))
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, num))


def _normalize_color(raw: Any, default: str) -> str:
    color = str(raw or default)
    if not color.startswith("#") or len(color) not in (4, 7):
        return default
    return color


def _normalize_extra_character(raw: Any, idx: int = 0) -> Dict[str, Any]:
    src = raw if isinstance(raw, dict) else {}
    default_positions = ("right", "left", "back_right")
    default_colors = ("#5B7FA6", "#B07D62", "#7C6A96")
    pos = str(src.get("position") or default_positions[idx % len(default_positions)])
    if pos not in EXTRA_POS_KEYS:
        pos = default_positions[idx % len(default_positions)]
    framing = str(src.get("framing") or "half_body")
    if framing not in FRAMING_KEYS:
        framing = "half_body"
    facing = str(src.get("facing") or "three_quarter_left")
    if facing not in FACING_KEYS:
        facing = "three_quarter_left"
    cid = src.get("character_id")
    return {
        "character_id": str(cid) if cid else None,
        "position": pos,
        "framing": framing,
        "facing": facing,
        "pose": str(src.get("pose", "") or ""),
        "color": _normalize_color(src.get("color"), default_colors[idx % len(default_colors)]),
    }


def _normalize_slot(slot_key: str, raw: Any, defaults: Dict[str, Any]) -> Dict[str, Any]:
    src = raw if isinstance(raw, dict) else {}
    kind = str(src.get("kind", defaults["kind"]))
    if kind not in ("text", "character"):
        kind = defaults["kind"]
    char_id = src.get("character_id")
    facing = str(src.get("facing", defaults["facing"]))
    if facing not in FACING_KEYS:
        facing = defaults["facing"]
    framing = str(src.get("framing", defaults.get("framing", "half_body")))
    if framing not in FRAMING_KEYS:
        framing = defaults.get("framing", "half_body")
    valid_visuals = BG_VISUAL_KEYS if slot_key == "background" else (
        FG_VISUAL_KEYS if slot_key == "foreground" else ("auto",)
    )
    visual = str(src.get("visual", "auto") or "auto")
    if visual not in valid_visuals:
        visual = "auto"
    out: Dict[str, Any] = {
        "kind": kind,
        "text": str(src.get("text", "") or ""),
        "character_id": str(char_id) if char_id else None,
        "facing": facing,
        "framing": framing,
        "pose": str(src.get("pose", "") or ""),
        "color": _normalize_color(src.get("color"), defaults["color"]),
        "visual": visual,
    }
    if slot_key == "subject":
        raw_extras = src.get("extra_characters")
        extras: List[Dict[str, Any]] = []
        if isinstance(raw_extras, list):
            for idx, item in enumerate(raw_extras[:MAX_EXTRA_CHARACTERS]):
                if isinstance(item, dict):
                    extras.append(_normalize_extra_character(item, idx))
        out["extra_characters"] = extras
    return out


def _normalize_params(template: str, raw: Any) -> Dict[str, Any]:
    defaults = copy.deepcopy(_DEFAULT_PARAMS_BY_TEMPLATE[template])
    src = raw if isinstance(raw, dict) else {}
    out = dict(defaults)
    if template == "rule_of_thirds":
        if src.get("anchor") in ("left_third", "right_third"):
            out["anchor"] = src["anchor"]
        if src.get("vertical") in ("upper", "middle", "lower"):
            out["vertical"] = src["vertical"]
        if src.get("horizon") in ("upper", "middle", "lower"):
            out["horizon"] = src["horizon"]
        out["fg_ratio"] = _clamp_int(src.get("fg_ratio"), 0, 40, defaults["fg_ratio"])
    elif template == "center":
        if src.get("vignette") in VIGNETTE_KEYS:
            out["vignette"] = src["vignette"]
        if src.get("vertical") in ("upper", "middle", "lower"):
            out["vertical"] = src["vertical"]
        out["fg_ratio"] = _clamp_int(src.get("fg_ratio"), 0, 35, defaults["fg_ratio"])
    elif template == "symmetry":
        if src.get("sym_mode") in SYM_MODE_KEYS:
            out["sym_mode"] = src["sym_mode"]
        out["fg_ratio"] = _clamp_int(src.get("fg_ratio"), 0, 35, defaults["fg_ratio"])
    elif template == "foreground_frame":
        if src.get("frame_shape") in FRAME_SHAPE_KEYS:
            out["frame_shape"] = src["frame_shape"]
        out["fg_ratio"] = _clamp_int(src.get("fg_ratio"), 15, 55, defaults["fg_ratio"])
        if src.get("fg_blur") in FG_BLUR_KEYS:
            out["fg_blur"] = src["fg_blur"]
        if src.get("anchor") in ("center", "left_third", "right_third"):
            out["anchor"] = src["anchor"]
    elif template == "over_shoulder":
        if src.get("shoulder_side") in ("left", "right"):
            out["shoulder_side"] = src["shoulder_side"]
        out["fg_ratio"] = _clamp_int(src.get("fg_ratio"), 18, 45, defaults["fg_ratio"])
    elif template == "negative_space":
        if src.get("space_side") in ("left", "right", "top"):
            out["space_side"] = src["space_side"]
        out["space_ratio"] = _clamp_int(src.get("space_ratio"), 40, 75, defaults["space_ratio"])
        out["fg_ratio"] = _clamp_int(src.get("fg_ratio"), 0, 30, defaults["fg_ratio"])
    elif template in ("low_angle", "high_angle"):
        if src.get("tilt") in TILT_KEYS:
            out["tilt"] = src["tilt"]
        if src.get("anchor") in ("left_third", "center", "right_third"):
            out["anchor"] = src["anchor"]
        out["fg_ratio"] = _clamp_int(src.get("fg_ratio"), 0, 35, defaults["fg_ratio"])
    elif template == "pov":
        if src.get("pov_frame") in POV_FRAME_KEYS:
            out["pov_frame"] = src["pov_frame"]
        if src.get("anchor") in ("left_third", "center", "right_third"):
            out["anchor"] = src["anchor"]
        out["fg_ratio"] = _clamp_int(src.get("fg_ratio"), 0, 40, defaults["fg_ratio"])
    elif template == "diagonal":
        if src.get("diag_dir") in DIAG_DIR_KEYS:
            out["diag_dir"] = src["diag_dir"]
        if src.get("anchor") in ("left_third", "center", "right_third"):
            out["anchor"] = src["anchor"]
        out["fg_ratio"] = _clamp_int(src.get("fg_ratio"), 0, 35, defaults["fg_ratio"])
    return out


def infer_slot_visual(slot_key: str, slot: Dict[str, Any]) -> str:
    """Resolve explicit visual motif or infer one from slot text keywords."""
    explicit = str(slot.get("visual") or "auto")
    if slot_key == "background":
        if explicit != "auto" and explicit in BG_VISUAL_KEYS:
            return explicit
        txt = str(slot.get("text") or "").lower()
        for vkey, words in _BG_KEYWORDS:
            if any(w in txt for w in words):
                return vkey
        return "mountains"
    if slot_key == "foreground":
        if explicit != "auto" and explicit in FG_VISUAL_KEYS:
            return explicit
        txt = str(slot.get("text") or "").lower()
        for vkey, words in _FG_KEYWORDS:
            if any(w in txt for w in words):
                return vkey
        return "roadside_tree"
    return "auto"


def create_default_spec(template: str = "rule_of_thirds") -> Dict[str, Any]:
    tmpl = resolve_core_template(template)
    return {
        "version": 1,
        "template": tmpl,
        "aspect_ratio": "16:9",
        "show_guides": True,
        "params": copy.deepcopy(_DEFAULT_PARAMS_BY_TEMPLATE[tmpl]),
        "slots": copy.deepcopy(_DEFAULT_SLOTS_BY_TEMPLATE[tmpl]),
    }


def normalize_spec(
    raw: Optional[Dict[str, Any]],
    fallback_template: str = "rule_of_thirds",
) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        return create_default_spec(fallback_template)
    tmpl = resolve_core_template(str(raw.get("template") or fallback_template))
    ar = str(raw.get("aspect_ratio") or "16:9")
    if ar not in VALID_ASPECT_RATIOS:
        ar = "16:9"
    default_slots = _DEFAULT_SLOTS_BY_TEMPLATE[tmpl]
    raw_slots = raw.get("slots") if isinstance(raw.get("slots"), dict) else {}
    slots = {
        key: _normalize_slot(key, raw_slots.get(key), default_slots[key])
        for key in SLOT_ORDER
    }
    return {
        "version": 1,
        "template": tmpl,
        "aspect_ratio": ar,
        "show_guides": bool(raw.get("show_guides", True)),
        "params": _normalize_params(tmpl, raw.get("params")),
        "slots": slots,
    }


def switch_spec_template(spec: Dict[str, Any], new_template: str) -> Dict[str, Any]:
    """Switch template while preserving all existing A/B/C slot contents, framing, and extras."""
    cur = normalize_spec(spec)
    tmpl = resolve_core_template(new_template)
    if cur["template"] == tmpl:
        return cur
    updated = {
        "version": 1,
        "template": tmpl,
        "aspect_ratio": cur["aspect_ratio"],
        "show_guides": cur["show_guides"],
        "params": copy.deepcopy(_DEFAULT_PARAMS_BY_TEMPLATE[tmpl]),
        "slots": copy.deepcopy(cur["slots"]),
    }
    if (
        tmpl == "over_shoulder"
        and updated["slots"]["foreground"]["kind"] == "text"
        and not updated["slots"]["foreground"]["text"].strip()
    ):
        updated["slots"]["foreground"]["kind"] = "character"
        updated["slots"]["foreground"]["facing"] = "back"
        updated["slots"]["foreground"]["framing"] = "bust"
    return updated


def extract_spec_character_ids(spec: Optional[Dict[str, Any]]) -> List[str]:
    if not isinstance(spec, dict):
        return []
    raw_slots = spec.get("slots")
    if not isinstance(raw_slots, dict):
        return []
    ids: List[str] = []
    for key in SLOT_ORDER:
        slot = raw_slots.get(key)
        if not isinstance(slot, dict):
            continue
        if slot.get("kind") == "character":
            cid = slot.get("character_id")
            if cid and str(cid) not in ids:
                ids.append(str(cid))
        if key == "subject" and slot.get("kind") == "character":
            extras = slot.get("extra_characters")
            if isinstance(extras, list):
                for ex in extras:
                    if isinstance(ex, dict):
                        cid = ex.get("character_id")
                        if cid and str(cid) not in ids:
                            ids.append(str(cid))
    return ids


def _facing_text(key: str, lang: str) -> str:
    table = {
        "front": {"zh": "正面朝向镜头", "en": "facing front", "ja": "正面向き"},
        "three_quarter_left": {"zh": "面朝左前方 3/4", "en": "three-quarter view facing left", "ja": "左斜め前 3/4"},
        "three_quarter_right": {"zh": "面朝右前方 3/4", "en": "three-quarter view facing right", "ja": "右斜め前 3/4"},
        "left": {"zh": "侧身朝左", "en": "profile facing left", "ja": "横顔・左向き"},
        "right": {"zh": "侧身朝右", "en": "profile facing right", "ja": "横顔・右向き"},
        "back": {"zh": "背影背对镜头", "en": "back view facing away", "ja": "後ろ姿"},
        "over_shoulder_look": {"zh": "回眸侧视", "en": "looking back over shoulder", "ja": "振り返り"},
    }
    return table.get(key, table["front"]).get(lang, table["front"]["zh"])


def _framing_text(key: str, lang: str) -> str:
    table = {
        "full_body": {"zh": "全身入镜", "en": "full body", "ja": "全身"},
        "knees": {"zh": "七分身入镜", "en": "three-quarter body", "ja": "膝上"},
        "half_body": {"zh": "半身入镜", "en": "half body", "ja": "上半身"},
        "bust": {"zh": "胸像近景", "en": "bust close-up", "ja": "バストアップ"},
        "head_closeup": {"zh": "头部特写入镜", "en": "head close-up", "ja": "顔クローズアップ"},
    }
    return table.get(key, table["half_body"]).get(lang, table["half_body"]["zh"])


def _pos_text(key: str, lang: str) -> str:
    table = {
        "left": {"zh": "左侧", "en": "left", "ja": "左"},
        "center": {"zh": "中央", "en": "center", "ja": "中央"},
        "right": {"zh": "右侧", "en": "right", "ja": "右"},
        "back_left": {"zh": "左后景", "en": "back-left", "ja": "左奥"},
        "back_right": {"zh": "右后景", "en": "back-right", "ja": "右奥"},
    }
    return table.get(key, table["right"]).get(lang, table["right"]["zh"])


def template_label(tmpl: str, lang: str) -> str:
    table = {
        "rule_of_thirds": {"zh": "三分构图", "en": "Rule of Thirds", "ja": "三分割構図"},
        "center": {"zh": "中心构图", "en": "Center", "ja": "中央構図"},
        "symmetry": {"zh": "对称构图", "en": "Symmetry", "ja": "対称構図"},
        "foreground_frame": {"zh": "前景框架", "en": "Foreground Frame", "ja": "前景フレーム"},
        "over_shoulder": {"zh": "过肩镜头", "en": "Over-the-Shoulder", "ja": "肩越しショット"},
        "negative_space": {"zh": "留白构图", "en": "Negative Space", "ja": "余白構図"},
        "low_angle": {"zh": "仰视构图", "en": "Low Angle", "ja": "ローアングル"},
        "high_angle": {"zh": "俯视构图", "en": "High Angle", "ja": "ハイアングル"},
        "pov": {"zh": "第一视角 POV", "en": "POV", "ja": "一人称 POV"},
        "diagonal": {"zh": "对角线构图", "en": "Diagonal", "ja": "対角線構図"},
    }
    return table.get(tmpl, table["rule_of_thirds"]).get(lang, tmpl)


_template_text = template_label


def _anchor_text(anchor: str, lang: str) -> str:
    table = {
        "left_third": {"zh": "左三分线", "en": "left third", "ja": "左三分線"},
        "right_third": {"zh": "右三分线", "en": "right third", "ja": "右三分線"},
        "center": {"zh": "画面中央", "en": "center", "ja": "中央"},
    }
    return table.get(anchor, table["left_third"]).get(lang, anchor)


def _vertical_text(vert: str, lang: str) -> str:
    table = {
        "upper": {"zh": "上三分", "en": "upper third", "ja": "上三分"},
        "middle": {"zh": "中部", "en": "middle", "ja": "中段"},
        "lower": {"zh": "下三分", "en": "lower third", "ja": "下三分"},
    }
    return table.get(vert, table["middle"]).get(lang, vert)


def _frame_shape_text(shape: str, lang: str) -> str:
    table = {
        "doorway": {"zh": "门框", "en": "doorway", "ja": "ドア枠"},
        "window": {"zh": "窗框", "en": "window frame", "ja": "窓枠"},
        "arch": {"zh": "拱门", "en": "archway", "ja": "アーチ"},
        "foliage": {"zh": "枝叶遮挡", "en": "foliage", "ja": "枝葉"},
        "sides": {"zh": "左右夹框", "en": "side pillars", "ja": "左右フレーム"},
    }
    return table.get(shape, table["doorway"]).get(lang, shape)


def _blur_text(blur: str, lang: str) -> str:
    table = {
        "sharp": {"zh": "清晰实焦", "en": "sharp focus", "ja": "シャープ"},
        "soft": {"zh": "轻度虚化", "en": "soft bokeh", "ja": "軽度ボケ"},
        "heavy": {"zh": "重度虚化", "en": "heavy bokeh", "ja": "強ボケ"},
        "silhouette": {"zh": "剪影暗角", "en": "silhouette", "ja": "シルエット"},
    }
    return table.get(blur, table["soft"]).get(lang, blur)


def _sym_mode_text(mode: str, lang: str) -> str:
    table = {
        "vertical_axis": {"zh": "中轴对称", "en": "vertical symmetry", "ja": "左右対称"},
        "corridor": {"zh": "走廊透视引导", "en": "corridor perspective", "ja": "廊下パース"},
        "reflection": {"zh": "倒影对称", "en": "water reflection", "ja": "水面反射対称"},
    }
    return table.get(mode, table["vertical_axis"]).get(lang, mode)


def _vignette_text(vig: str, lang: str) -> str:
    table = {
        "none": {"zh": "无暗角", "en": "no vignette", "ja": "ビネットなし"},
        "soft": {"zh": "柔和暗角", "en": "soft vignette", "ja": "弱ビネット"},
        "strong": {"zh": "强暗角聚焦", "en": "strong vignette", "ja": "強ビネット"},
    }
    return table.get(vig, table["soft"]).get(lang, vig)


def _tilt_text(tilt: str, lang: str) -> str:
    table = {
        "mild": {"zh": "轻度", "en": "mild", "ja": "軽度"},
        "dramatic": {"zh": "夸张", "en": "dramatic", "ja": "強調"},
    }
    return table.get(tilt, table["mild"]).get(lang, tilt)


def _pov_frame_text(pf: str, lang: str) -> str:
    table = {
        "clean": {"zh": "纯净主观", "en": "clean POV", "ja": "クリーン"},
        "hands": {"zh": "前景双手", "en": "hands visible", "ja": "両手入り"},
        "viewfinder": {"zh": "取景框角标", "en": "viewfinder marks", "ja": "ファインダー枠"},
    }
    return table.get(pf, table["hands"]).get(lang, pf)


def _diag_dir_text(dd: str, lang: str) -> str:
    table = {
        "bl_tr": {"zh": "左下→右上", "en": "bottom-left to top-right", "ja": "左下→右上"},
        "tl_br": {"zh": "左上→右下", "en": "top-left to bottom-right", "ja": "左上→右下"},
    }
    return table.get(dd, table["bl_tr"]).get(lang, dd)


def _char_short_name(char_id: Optional[str], characters_map: Dict[str, Any], lang: str) -> str:
    char = characters_map.get(char_id) if char_id else None
    if char is not None:
        return getattr(char, "name", "") or getattr(char, "alias", "") or "?"
    return "通用人物" if lang == "zh" else ("人物モデル" if lang == "ja" else "Character")


def describe_slot_short(
    slot: Dict[str, Any],
    characters_map: Dict[str, Any],
    lang: str = "zh",
) -> str:
    if slot.get("kind") == "character":
        names = [_char_short_name(slot.get("character_id"), characters_map, lang)]
        extras = slot.get("extra_characters")
        if isinstance(extras, list):
            for ex in extras:
                if isinstance(ex, dict):
                    names.append(_char_short_name(ex.get("character_id"), characters_map, lang))
        return " + ".join(names)
    txt = str(slot.get("text", "") or "").strip()
    return txt or ("未填" if lang == "zh" else ("未設定" if lang == "ja" else "Empty"))


def format_composition_summary(
    raw_spec: Optional[Dict[str, Any]],
    project: ScriptProject,
    lang: str = "zh",
) -> str:
    spec = normalize_spec(raw_spec)
    tmpl = spec["template"]
    ar = spec["aspect_ratio"]
    params = spec["params"]
    cmap = {c.id: c for c in project.characters}

    parts = [f"{template_label(tmpl, lang)} · {ar}"]
    if tmpl == "rule_of_thirds":
        parts.append(f"{_anchor_text(params['anchor'], lang)}/{_vertical_text(params['vertical'], lang)}")
    elif tmpl == "center":
        parts.append(f"{_vertical_text(params['vertical'], lang)}/{_vignette_text(params['vignette'], lang)}")
    elif tmpl == "symmetry":
        parts.append(_sym_mode_text(params["sym_mode"], lang))
    elif tmpl == "foreground_frame":
        parts.append(f"{_frame_shape_text(params['frame_shape'], lang)} {params['fg_ratio']}%")
    elif tmpl == "over_shoulder":
        side = ("左侧" if params["shoulder_side"] == "left" else "右侧") if lang == "zh" else (
            ("左" if params["shoulder_side"] == "left" else "右") if lang == "ja" else params["shoulder_side"]
        )
        parts.append(f"{side} {params['fg_ratio']}%")
    elif tmpl == "negative_space":
        side_map = {
            "left": {"zh": "左留白", "en": "left space", "ja": "左余白"},
            "right": {"zh": "右留白", "en": "right space", "ja": "右余白"},
            "top": {"zh": "上留白", "en": "top space", "ja": "上余白"},
        }
        parts.append(f"{side_map[params['space_side']][lang]} {params['space_ratio']}%")
    elif tmpl in ("low_angle", "high_angle"):
        parts.append(_tilt_text(params["tilt"], lang))
    elif tmpl == "pov":
        parts.append(_pov_frame_text(params["pov_frame"], lang))
    elif tmpl == "diagonal":
        parts.append(_diag_dir_text(params["diag_dir"], lang))

    slot_summaries: List[str] = []
    for key in SLOT_ORDER:
        slot = spec["slots"][key]
        if slot["kind"] == "character" or slot["text"].strip():
            code = SLOT_CODES[key]
            val = describe_slot_short(slot, cmap, lang)
            slot_summaries.append(f"{code}:{val}")
    if slot_summaries:
        parts.append(" | ".join(slot_summaries))
    return " · ".join(parts)


def serialize_composition_for_ai(
    raw_spec: Optional[Dict[str, Any]],
    project: ScriptProject,
    char_image_index: Optional[Dict[str, int]] = None,
    lang: str = "zh",
) -> str:
    """Serialize structured composition blueprint into unambiguous spatial prompt context."""
    spec = normalize_spec(raw_spec)
    tmpl = spec["template"]
    ar = spec["aspect_ratio"]
    params = spec["params"]
    cmap = {c.id: c for c in project.characters}
    img_map = char_image_index or {}

    param_bits: List[str] = [f"aspect={ar}"]
    if tmpl == "rule_of_thirds":
        param_bits.append(f"主体锚点={_anchor_text(params['anchor'], lang)}·{_vertical_text(params['vertical'], lang)}")
        param_bits.append(f"地平线={_vertical_text(params['horizon'], lang)}")
        if params["fg_ratio"] > 0:
            param_bits.append(f"前景占比约 {params['fg_ratio']}%")
    elif tmpl == "center":
        param_bits.append(f"纵向位置={_vertical_text(params['vertical'], lang)}")
        param_bits.append(f"暗角={_vignette_text(params['vignette'], lang)}")
        if params["fg_ratio"] > 0:
            param_bits.append(f"前景占比约 {params['fg_ratio']}%")
    elif tmpl == "symmetry":
        param_bits.append(f"模式={_sym_mode_text(params['sym_mode'], lang)}")
        if params["fg_ratio"] > 0:
            param_bits.append(f"前景占比约 {params['fg_ratio']}%")
    elif tmpl == "foreground_frame":
        param_bits.append(f"框架形态={_frame_shape_text(params['frame_shape'], lang)}")
        param_bits.append(f"前景占比约 {params['fg_ratio']}%")
        param_bits.append(f"虚化={_blur_text(params['fg_blur'], lang)}")
        param_bits.append(f"主体位置={_anchor_text(params['anchor'], lang)}")
    elif tmpl == "over_shoulder":
        side = "左下方" if params["shoulder_side"] == "left" else "右下方"
        opp = "右三分" if params["shoulder_side"] == "left" else "左三分"
        param_bits.append(f"前景肩位={side}（占比约 {params['fg_ratio']}%）")
        param_bits.append(f"焦点人物位于{opp}")
    elif tmpl == "negative_space":
        side = {"left": "左侧", "right": "右侧", "top": "上方"}[params["space_side"]]
        param_bits.append(f"留白区域={side}（占比约 {params['space_ratio']}%）")
        if params["fg_ratio"] > 0:
            param_bits.append(f"前景占比约 {params['fg_ratio']}%")
    elif tmpl == "low_angle":
        param_bits.append(f"仰拍程度={_tilt_text(params['tilt'], lang)}")
        param_bits.append(f"主体位置={_anchor_text(params['anchor'], lang)}")
        if params["fg_ratio"] > 0:
            param_bits.append(f"前景占比约 {params['fg_ratio']}%")
    elif tmpl == "high_angle":
        param_bits.append(f"俯拍程度={_tilt_text(params['tilt'], lang)}")
        param_bits.append(f"主体位置={_anchor_text(params['anchor'], lang)}")
        if params["fg_ratio"] > 0:
            param_bits.append(f"前景占比约 {params['fg_ratio']}%")
    elif tmpl == "pov":
        param_bits.append(f"主观框景={_pov_frame_text(params['pov_frame'], lang)}")
        param_bits.append(f"视线焦点={_anchor_text(params['anchor'], lang)}")
        if params["fg_ratio"] > 0:
            param_bits.append(f"前景占比约 {params['fg_ratio']}%")
    elif tmpl == "diagonal":
        param_bits.append(f"对角线走向={_diag_dir_text(params['diag_dir'], lang)}")
        param_bits.append(f"主体位置={_anchor_text(params['anchor'], lang)}")
        if params["fg_ratio"] > 0:
            param_bits.append(f"前景占比约 {params['fg_ratio']}%")

    layer_names = {
        "background": "A·背景",
        "subject": "B·主体",
        "foreground": "C·前景",
    }
    if lang == "en":
        layer_names = {"background": "A·Background", "subject": "B·Subject", "foreground": "C·Foreground"}
    elif lang == "ja":
        layer_names = {"background": "A·背景", "subject": "B·主題", "foreground": "C·前景"}

    def _describe_char_clause(
        cid: Optional[str],
        framing_key: str,
        facing_key: str,
        pose_txt: str,
        pos_clause: str = "",
    ) -> str:
        char = cmap.get(cid) if cid else None
        if char is not None:
            ref_idx = img_map.get(char.id)
            ref_tag = f"<图片{ref_idx}>" if ref_idx else ""
            who = f"角色「{char.name}」{ref_tag}"
        else:
            who = "通用人物占位"
        pieces = [_framing_text(framing_key, lang), _facing_text(facing_key, lang)]
        if pos_clause:
            pieces.insert(0, pos_clause)
        if pose_txt.strip():
            pieces.append(f"姿态：{pose_txt.strip()}")
        return f"{who}（{'，'.join(pieces)}）"

    layer_lines: List[str] = []
    for key in SLOT_ORDER:
        slot = spec["slots"][key]
        if slot["kind"] == "character":
            extras = slot.get("extra_characters", []) if key == "subject" else []
            if key == "subject" and extras:
                layer_lines.append(
                    f"B1·主人物："
                    + _describe_char_clause(
                        slot.get("character_id"),
                        slot.get("framing", "half_body"),
                        slot.get("facing", "front"),
                        slot.get("pose", ""),
                    )
                )
                for idx, ex in enumerate(extras):
                    pos_lbl = _pos_text(ex.get("position", "right"), lang)
                    layer_lines.append(
                        f"B{idx + 2}·同框人物（{pos_lbl}）："
                        + _describe_char_clause(
                            ex.get("character_id"),
                            ex.get("framing", "half_body"),
                            ex.get("facing", "three_quarter_left"),
                            ex.get("pose", ""),
                        )
                    )
            else:
                layer_lines.append(
                    f"{layer_names[key]}："
                    + _describe_char_clause(
                        slot.get("character_id"),
                        slot.get("framing", "half_body"),
                        slot.get("facing", "front"),
                        slot.get("pose", ""),
                    )
                )
        elif slot["text"].strip():
            layer_lines.append(f"{layer_names[key]}：{slot['text'].strip()}")

    title = template_label(tmpl, lang)
    details = "，".join(param_bits)
    if layer_lines:
        return f"可视化构图[{title} | {details}]：" + "；".join(layer_lines)
    return f"可视化构图[{title} | {details}]"


def _resolve_enum_alias(raw: Any, alias_map: Dict[str, str], valid: Tuple[str, ...], default: str) -> str:
    txt = str(raw or "").strip()
    if not txt:
        return default
    low = txt.lower()
    if low in valid:
        return low
    if low in alias_map:
        return alias_map[low]
    for k, v in alias_map.items():
        if k in low:
            return v
    return default


def _build_visual_alias_map(slot_key: str) -> Dict[str, Tuple[str, str]]:
    out: Dict[str, Tuple[str, str]] = {}
    for vkey, chex, labels in QUICK_PRESETS.get(slot_key, ()):
        out[vkey.lower()] = (vkey, chex)
        for lbl in labels.values():
            out[lbl.strip().lower()] = (vkey, chex)
    return out


_BG_VISUAL_ALIASES = _build_visual_alias_map("background")
_FG_VISUAL_ALIASES = _build_visual_alias_map("foreground")

_TEMPLATE_ALIASES: Dict[str, str] = {
    "三分构图": "rule_of_thirds", "三分": "rule_of_thirds", "rule of thirds": "rule_of_thirds", "三分割": "rule_of_thirds",
    "中心构图": "center", "居中构图": "center", "中心": "center", "center": "center", "中央構図": "center",
    "对称构图": "symmetry", "对称": "symmetry", "symmetry": "symmetry", "対称": "symmetry",
    "前景框架": "foreground_frame", "前景框式": "foreground_frame", "框架构图": "foreground_frame", "前景フレーム": "foreground_frame",
    "过肩镜头": "over_shoulder", "过肩构图": "over_shoulder", "过肩": "over_shoulder", "ots": "over_shoulder", "肩越し": "over_shoulder",
    "留白构图": "negative_space", "留白": "negative_space", "negative space": "negative_space", "余白": "negative_space",
    "仰视构图": "low_angle", "仰拍": "low_angle", "仰视": "low_angle", "low angle": "low_angle", "ローアングル": "low_angle",
    "俯视构图": "high_angle", "俯拍": "high_angle", "俯视": "high_angle", "high angle": "high_angle", "ハイアングル": "high_angle",
    "第一视角": "pov", "第一人称": "pov", "主观视角": "pov", "pov": "pov", "一人称": "pov",
    "对角线构图": "diagonal", "对角线": "diagonal", "diagonal": "diagonal", "対角線": "diagonal",
}
_FRAMING_ALIASES: Dict[str, str] = {
    "全身": "full_body", "全身入镜": "full_body", "full": "full_body", "full body": "full_body",
    "七分": "knees", "七分身": "knees", "七分身入镜": "knees", "膝上": "knees", "3/4": "knees", "three quarter": "knees",
    "半身": "half_body", "半身入镜": "half_body", "中景": "half_body", "half": "half_body", "上半身": "half_body",
    "胸像": "bust", "胸像近景": "bust", "胸上": "bust", "近景": "bust", "bust": "bust",
    "特写": "head_closeup", "头部特写": "head_closeup", "大特写": "head_closeup", "顔アップ": "head_closeup", "head": "head_closeup", "closeup": "head_closeup",
}
_FACING_ALIASES: Dict[str, str] = {
    "正面": "front", "正面朝向镜头": "front", "正面向き": "front", "front": "front",
    "左前 3/4": "three_quarter_left", "左前3/4": "three_quarter_left", "左前": "three_quarter_left", "3/4 left": "three_quarter_left",
    "右前 3/4": "three_quarter_right", "右前3/4": "three_quarter_right", "右前": "three_quarter_right", "3/4 right": "three_quarter_right",
    "朝左": "left", "侧身朝左": "left", "左向き": "left", "left": "left",
    "朝右": "right", "侧身朝右": "right", "右向き": "right", "right": "right",
    "背影": "back", "背面": "back", "背对镜头": "back", "後ろ姿": "back", "back": "back",
    "回眸": "over_shoulder_look", "回头": "over_shoulder_look", "振り返り": "over_shoulder_look", "look back": "over_shoulder_look",
}
_POS_ALIASES: Dict[str, str] = {
    "左后景": "back_left", "左后": "back_left", "back left": "back_left", "back_l": "back_left", "左奥": "back_left",
    "右后景": "back_right", "右后": "back_right", "back right": "back_right", "back_r": "back_right", "右奥": "back_right",
    "左侧": "left", "左": "left", "left": "left",
    "右侧": "right", "右": "right", "right": "right",
    "居中": "center", "中央": "center", "中": "center", "center": "center",
}
_PARAM_ENUM_ALIASES: Dict[str, Tuple[Dict[str, str], Tuple[str, ...]]] = {
    "anchor": ({"左三分": "left_third", "左": "left_third", "left": "left_third", "右三分": "right_third", "右": "right_third", "right": "right_third", "居中": "center", "中央": "center", "中": "center"}, ("left_third", "center", "right_third")),
    "vertical": ({"上三分": "upper", "上": "upper", "中部": "middle", "中": "middle", "下三分": "lower", "下": "lower"}, ("upper", "middle", "lower")),
    "horizon": ({"上三分": "upper", "上": "upper", "中部": "middle", "中": "middle", "下三分": "lower", "下": "lower"}, ("upper", "middle", "lower")),
    "frame_shape": ({"门框": "doorway", "门": "doorway", "窗框": "window", "窗": "window", "拱门": "arch", "枝叶": "foliage", "左右夹框": "sides", "左右": "sides"}, FRAME_SHAPE_KEYS),
    "fg_blur": ({"实焦": "sharp", "清晰": "sharp", "轻虚": "soft", "轻度虚化": "soft", "重虚": "heavy", "重度虚化": "heavy", "剪影": "silhouette"}, FG_BLUR_KEYS),
    "shoulder_side": ({"左肩": "left", "左侧": "left", "左": "left", "右肩": "right", "右侧": "right", "右": "right"}, ("left", "right")),
    "space_side": ({"左留白": "left", "左侧": "left", "左": "left", "右留白": "right", "右侧": "right", "右": "right", "上留白": "top", "上方": "top", "上": "top"}, ("left", "right", "top")),
    "sym_mode": ({"中轴对称": "vertical_axis", "中轴": "vertical_axis", "走廊透视": "corridor", "走廊": "corridor", "倒影对称": "reflection", "倒影": "reflection"}, SYM_MODE_KEYS),
    "vignette": ({"无": "none", "柔和": "soft", "轻度": "soft", "强烈": "strong", "强": "strong"}, VIGNETTE_KEYS),
    "tilt": ({"轻度": "mild", "柔和": "mild", "夸张": "dramatic", "强": "dramatic"}, TILT_KEYS),
    "pov_frame": ({"纯净": "clean", "无": "clean", "双手": "hands", "前景双手": "hands", "取景框": "viewfinder"}, POV_FRAME_KEYS),
    "diag_dir": ({"左下→右上": "bl_tr", "左下到右上": "bl_tr", "左上→右下": "tl_br", "左上到右下": "tl_br"}, DIAG_DIR_KEYS),
}


def _match_project_char_id(raw_name: Any, project: ScriptProject) -> Optional[str]:
    clean = str(raw_name or "").strip().lstrip("@＠").strip()
    if not clean or clean in ("通用人物", "通用人物占位", "人物モデル", "generic", "character"):
        return None
    for ch in project.characters:
        if ch.id == clean or (ch.name and ch.name.strip() == clean):
            return ch.id
    for ch in project.characters:
        if ch.alias and ch.alias.strip() == clean:
            return ch.id
    low = clean.lower()
    for ch in project.characters:
        if ch.name and ch.name.strip().lower() == low:
            return ch.id
    return None


def parse_ai_composition_directive(
    raw_json_or_dict: Any,
    project: ScriptProject,
) -> Optional[Dict[str, Any]]:
    """Forgivingly parse an AI-generated `[构图台] {...}` directive into a valid normalized spec."""
    data: Any = raw_json_or_dict
    if isinstance(raw_json_or_dict, str):
        cleaned = raw_json_or_dict.strip().strip("`").strip()
        if not cleaned.startswith("{"):
            return None
        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError:
            return None
    if not isinstance(data, dict):
        return None

    tmpl_raw = data.get("template") or data.get("tmpl") or "rule_of_thirds"
    tmpl = _resolve_enum_alias(tmpl_raw, _TEMPLATE_ALIASES, ALL_COMPOSITION_TEMPLATES, "rule_of_thirds")
    spec = create_default_spec(tmpl)

    ar = str(data.get("aspect") or data.get("aspect_ratio") or "16:9").strip()
    if ar in VALID_ASPECT_RATIOS:
        spec["aspect_ratio"] = ar
    if "show_guides" in data:
        spec["show_guides"] = bool(data["show_guides"])

    # Params (merge nested `params` dict plus any top-level shorthand keys)
    raw_params = data.get("params") if isinstance(data.get("params"), dict) else {}
    merged_params = dict(spec["params"])
    for pk in list(merged_params.keys()):
        if pk in raw_params or pk in data:
            val = raw_params[pk] if pk in raw_params else data[pk]
            if pk in _PARAM_ENUM_ALIASES:
                amap, valid_vals = _PARAM_ENUM_ALIASES[pk]
                merged_params[pk] = _resolve_enum_alias(val, amap, valid_vals, str(merged_params[pk]))
            else:
                merged_params[pk] = val
    spec["params"] = _normalize_params(tmpl, merged_params)

    # Support both compact `A/B/C` and full `slots.{background,subject,foreground}`
    raw_slots = data.get("slots") if isinstance(data.get("slots"), dict) else {}
    slot_inputs = {
        "background": raw_slots.get("background") if "background" in raw_slots else data.get("A"),
        "subject": raw_slots.get("subject") if "subject" in raw_slots else data.get("B"),
        "foreground": raw_slots.get("foreground") if "foreground" in raw_slots else data.get("C"),
    }

    fg_has_explicit_content = False
    for slot_key in SLOT_ORDER:
        item = slot_inputs[slot_key]
        if item is None:
            continue
        dst = spec["slots"][slot_key]
        if isinstance(item, str):
            item_txt = item.strip()
            if slot_key == "subject":
                cid = _match_project_char_id(item_txt, project)
                dst["kind"] = "character"
                dst["character_id"] = cid
                dst["text"] = "" if cid else item_txt
            else:
                dst["kind"] = "text"
                dst["text"] = item_txt
                amap = _BG_VISUAL_ALIASES if slot_key == "background" else _FG_VISUAL_ALIASES
                match = amap.get(item_txt.lower())
                if match:
                    dst["visual"], dst["color"] = match
                if slot_key == "foreground" and item_txt:
                    fg_has_explicit_content = True
            continue
        if not isinstance(item, dict):
            continue

        has_char_field = "character" in item or "character_id" in item
        if item.get("kind") == "character" or has_char_field:
            dst["kind"] = "character"
            raw_cid = item.get("character_id") if "character_id" in item else item.get("character")
            dst["character_id"] = _match_project_char_id(raw_cid, project)
            if slot_key == "foreground":
                fg_has_explicit_content = True
        elif item.get("kind") == "text" or "text" in item or "visual" in item:
            dst["kind"] = "text"
            if slot_key == "foreground" and (str(item.get("text") or "").strip() or str(item.get("visual") or "").strip()):
                fg_has_explicit_content = True

        if "text" in item:
            dst["text"] = str(item.get("text") or "").strip()
        if "pose" in item:
            dst["pose"] = str(item.get("pose") or "").strip()
        if "framing" in item:
            dst["framing"] = _resolve_enum_alias(item.get("framing"), _FRAMING_ALIASES, FRAMING_KEYS, dst["framing"])
        if "facing" in item:
            dst["facing"] = _resolve_enum_alias(item.get("facing"), _FACING_ALIASES, FACING_KEYS, dst["facing"])

        if slot_key in ("background", "foreground") and dst["kind"] == "text":
            amap = _BG_VISUAL_ALIASES if slot_key == "background" else _FG_VISUAL_ALIASES
            raw_vis = str(item.get("visual") or "").strip()
            if raw_vis:
                if raw_vis.lower() == "auto":
                    dst["visual"] = "auto"
                else:
                    match = amap.get(raw_vis.lower())
                    if match:
                        dst["visual"], preset_col = match
                        if not item.get("color"):
                            dst["color"] = preset_col
                    else:
                        dst["visual"] = infer_slot_visual(slot_key, {"visual": "auto", "text": raw_vis})
            elif dst["text"]:
                match = amap.get(dst["text"].lower())
                if match:
                    dst["visual"], preset_col = match
                    if not item.get("color"):
                        dst["color"] = preset_col
                else:
                    dst["visual"] = infer_slot_visual(slot_key, {"visual": "auto", "text": dst["text"]})

        if item.get("color"):
            dst["color"] = _normalize_color(item["color"], dst["color"])

        if slot_key == "subject":
            raw_extras = item.get("extras") if "extras" in item else item.get("extra_characters")
            if isinstance(raw_extras, list):
                parsed_extras: List[Dict[str, Any]] = []
                for idx, ex in enumerate(raw_extras[:MAX_EXTRA_CHARACTERS]):
                    if isinstance(ex, str):
                        ex = {"character": ex}
                    if not isinstance(ex, dict):
                        continue
                    ex_cid_raw = ex.get("character_id") if "character_id" in ex else ex.get("character")
                    ex_norm = _normalize_extra_character({
                        "character_id": _match_project_char_id(ex_cid_raw, project),
                        "position": _resolve_enum_alias(ex.get("position"), _POS_ALIASES, EXTRA_POS_KEYS, ("right", "left", "back_right")[idx % 3]),
                        "framing": _resolve_enum_alias(ex.get("framing"), _FRAMING_ALIASES, FRAMING_KEYS, dst["framing"]),
                        "facing": _resolve_enum_alias(ex.get("facing"), _FACING_ALIASES, FACING_KEYS, "three_quarter_left"),
                        "pose": str(ex.get("pose") or "").strip(),
                        "color": ex.get("color"),
                    }, idx)
                    parsed_extras.append(ex_norm)
                dst["extra_characters"] = parsed_extras

    # Auto-raise fg_ratio when foreground has explicit content but fg_ratio was omitted/zero
    has_explicit_fg_ratio = "fg_ratio" in raw_params or "fg_ratio" in data
    if fg_has_explicit_content and int(spec["params"].get("fg_ratio", 0)) <= 0 and not has_explicit_fg_ratio:
        spec["params"]["fg_ratio"] = 22

    return normalize_spec(spec, fallback_template=tmpl)


def serialize_composition_directive(
    raw_spec: Optional[Dict[str, Any]],
    project: ScriptProject,
) -> str:
    """Serialize a normalized composition spec into compact single-line JSON for `[构图台]`."""
    spec = normalize_spec(raw_spec)
    name_counts: Dict[str, int] = {}
    for ch in project.characters:
        nm = (ch.name or "").strip()
        if nm:
            name_counts[nm] = name_counts.get(nm, 0) + 1

    def _char_ref_token(cid: Optional[str]) -> str:
        if not cid:
            return ""
        ch = project.get_character(cid)
        if ch is None:
            return ""
        nm = (ch.name or "").strip()
        if nm and name_counts.get(nm, 0) == 1:
            return nm
        return ch.id

    payload: Dict[str, Any] = {
        "template": spec["template"],
        "aspect": spec["aspect_ratio"],
    }
    if not spec["show_guides"]:
        payload["show_guides"] = False
    payload["params"] = dict(spec["params"])

    slot_codes = (("A", "background"), ("B", "subject"), ("C", "foreground"))
    for code, slot_key in slot_codes:
        slot = spec["slots"][slot_key]
        if slot["kind"] == "character":
            obj: Dict[str, Any] = {
                "kind": "character",
                "character": _char_ref_token(slot.get("character_id")),
                "framing": slot["framing"],
                "facing": slot["facing"],
                "color": slot["color"],
            }
            if slot.get("pose"):
                obj["pose"] = slot["pose"]
            if slot_key == "subject":
                extras = slot.get("extra_characters") or []
                if extras:
                    ex_list: List[Dict[str, Any]] = []
                    for ex in extras:
                        ex_obj: Dict[str, Any] = {
                            "character": _char_ref_token(ex.get("character_id")),
                            "position": ex["position"],
                            "framing": ex["framing"],
                            "facing": ex["facing"],
                            "color": ex["color"],
                        }
                        if ex.get("pose"):
                            ex_obj["pose"] = ex["pose"]
                        ex_list.append(ex_obj)
                    obj["extras"] = ex_list
            payload[code] = obj
        else:
            obj = {
                "kind": "text",
                "text": slot["text"],
                "color": slot["color"],
            }
            if slot_key in ("background", "foreground"):
                if slot.get("visual") != "auto" or slot["text"].strip():
                    obj["visual"] = slot.get("visual", "auto")
            payload[code] = obj

    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _unused_tr_check() -> str:
    return tr("block.composition")
