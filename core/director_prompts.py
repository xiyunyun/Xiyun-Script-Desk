"""Viewable and customizable director-style system prompt presets."""

from __future__ import annotations

from typing import Dict, Tuple

DIRECTOR_PRESET_IDS: Tuple[str, ...] = ("default", "anime", "film", "short_drama")
VALID_DIRECTOR_PRESET_IDS: Tuple[str, ...] = (*DIRECTOR_PRESET_IDS, "custom")

_DIRECTOR_PRESET_PROMPTS: Dict[str, str] = {
    "default": (
        "以清晰、克制、画面感强的视觉导演思维协助创作：注重景别递进、空间轴线连贯与情绪呼吸感；"
        "优先用动作细节、光影变化和声音描写推动画面，避免空洞形容词；"
        "构图建议兼顾前景层次、主体入镜比例与视线引导。"
    ),
    "anime": (
        "以日漫 / 高水准番剧演出分镜思维协助创作：擅长大透视仰俯拍、前景虚化框景、风/光粒/发丝等动态次级运动；"
        "关键情绪节拍善用留白构图、眼神特写与空镜切换，动作戏强调蓄力—爆发—缓冲三段节奏，"
        "画面语言简洁锐利，契合二次元动画与漫剧视频生成。"
    ),
    "film": (
        "以电影写实叙事摄影思维协助创作：克制机位运动，重视自然光比、环境质感与人物走位调度；"
        "多采用长镜推进、过肩对话反打、景深虚实转换与画外音衔接，"
        "用克制的微表情和环境音替代直白解说，营造沉稳沉浸的银幕感。"
    ),
    "short_drama": (
        "以竖屏短剧强节奏导演思维协助创作：开场 2 秒内抛出视觉钩子与情绪冲突，"
        "优先使用清晰醒目的中近景、特写与正反打推进信息密度；"
        "台词短促有力、动作反应直给，构图以竖屏中心及上半安全区为主，适合快速抓人眼球。"
    ),
}


def get_preset_prompt_text(preset_id: str) -> str:
    """Return built-in director prompt text for a preset id (falls back to default)."""
    if preset_id in _DIRECTOR_PRESET_PROMPTS:
        return _DIRECTOR_PRESET_PROMPTS[preset_id]
    return _DIRECTOR_PRESET_PROMPTS["default"]


def resolve_director_prompt(preset_id: str, custom_prompt: str = "") -> str:
    """Resolve the active director prompt text from config mode + optional custom override."""
    if preset_id == "custom":
        return (custom_prompt or "").strip()
    if preset_id in _DIRECTOR_PRESET_PROMPTS:
        return _DIRECTOR_PRESET_PROMPTS[preset_id]
    return _DIRECTOR_PRESET_PROMPTS["default"]


def director_preset_title_key(preset_id: str) -> str:
    """Return the i18n key for a director preset label."""
    if preset_id in VALID_DIRECTOR_PRESET_IDS:
        return f"director.preset_{preset_id}"
    return "director.preset_default"
