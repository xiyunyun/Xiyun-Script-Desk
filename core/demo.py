"""Dynamic bilingual demo script generator with Pillow-rendered letter avatars."""

from __future__ import annotations

import shutil
import tempfile
import uuid
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from core.models import ScriptBlock, ScriptProject
from core.storage import StorageManager


def _load_bold_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        Path(r"C:\Windows\Fonts\msyhbd.ttc"),
        Path(r"C:\Windows\Fonts\segoeuib.ttf"),
        Path(r"C:\Windows\Fonts\arialbd.ttf"),
        Path(r"C:\Windows\Fonts\DejaVuSans-Bold.ttf"),
    )
    for font_path in candidates:
        if font_path.is_file():
            try:
                return ImageFont.truetype(str(font_path), size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def generate_letter_avatar_png(dest_path: Path, letter: str, bg_hex: str) -> Path:
    """Render a clean 256x256 RGB PNG avatar with a subtle ring and centered letter."""
    size = 256
    bg = bg_hex.lstrip("#")
    rgb = tuple(int(bg[i : i + 2], 16) for i in (0, 2, 4))
    lighter = tuple(min(255, c + 24) for c in rgb)

    img = Image.new("RGB", (size, size), rgb)
    draw = ImageDraw.Draw(img)

    # Subtle decorative inner circle for editorial feel
    draw.ellipse((20, 20, size - 20, size - 20), outline=lighter, width=4)

    font = _load_bold_font(124)
    glyph = (letter.strip()[:1] or "?").upper()
    bbox = draw.textbbox((0, 0), glyph, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (size - tw) / 2 - bbox[0]
    ty = (size - th) / 2 - bbox[1] - 4
    draw.text((tx, ty), glyph, font=font, fill=(255, 255, 255))

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest_path, format="PNG")
    return dest_path


def create_demo_project(storage: StorageManager, lang: str = "zh") -> ScriptProject:
    """Create a localized demo project with 3 dynamically generated letter PNG avatars."""
    use_en = lang == "en"
    title = "Rooftop Sunset (Demo)" if use_en else "黄昏天台（演示剧本）"
    project = storage.create_project(title)

    tmp_dir = Path(tempfile.mkdtemp(prefix="xiyun_demo_avatars_"))
    try:
        cast_specs = (
            ("A", "Alice" if use_en else "林熙", "coral", "#E07A7A"),
            ("B", "Ben" if use_en else "沈砚", "haze_blue", "#6B9AC4"),
            ("C", "Chloe" if use_en else "陆川", "sage", "#73A580"),
        )
        char_ids = {}
        for alias, name, color_key, hex_color in cast_specs:
            src_png = tmp_dir / f"{alias}.png"
            generate_letter_avatar_png(src_png, alias, hex_color)
            char = storage.import_character_image(project, src_png)
            char.name = name
            char.alias = alias
            char.color_key = color_key
            char_ids[alias] = char.id
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    def _bid() -> str:
        return f"blk_{uuid.uuid4().hex[:10]}"

    if use_en:
        blocks = [
            ScriptBlock(id=_bid(), type="scene", scene_location="School Rooftop", scene_time="DUSK"),
            ScriptBlock(
                id=_bid(),
                type="camera",
                camera_tag="wide",
                content="Warm orange clouds drift over the railing as city lights begin to flicker.",
            ),
            ScriptBlock(
                id=_bid(),
                type="action",
                content="Alice leans on the iron fence, holding a crumpled train ticket.",
            ),
            ScriptBlock(
                id=_bid(),
                type="dialogue",
                character_id=char_ids["A"],
                emotion="softly",
                content="Do you think we will still remember this view five years from now?",
            ),
            ScriptBlock(
                id=_bid(),
                type="dialogue",
                character_id=char_ids["B"],
                emotion="smiling",
                content="Only if you stop pretending you aren't leaving tomorrow morning.",
            ),
            ScriptBlock(
                id=_bid(),
                type="camera",
                camera_tag="closeup",
                content="The ticket flutters once in the breeze between her fingertips.",
            ),
            ScriptBlock(id=_bid(), type="scene", scene_location="Stairwell Landing", scene_time="EVENING"),
            ScriptBlock(
                id=_bid(),
                type="action",
                content="The heavy metal door clicks open; Chloe pauses at the top step.",
            ),
            ScriptBlock(
                id=_bid(),
                type="dialogue",
                character_id=char_ids["C"],
                emotion="catching breath",
                content="Hey—don't forget the group photo before the last bell!",
            ),
            ScriptBlock(
                id=_bid(),
                type="dialogue",
                character_id=char_ids["A"],
                emotion="laughing",
                content="Give us one minute! Bring the camera!",
            ),
        ]
    else:
        blocks = [
            ScriptBlock(id=_bid(), type="scene", scene_location="旧楼天台", scene_time="黄昏"),
            ScriptBlock(
                id=_bid(),
                type="camera",
                camera_tag="wide",
                content="晚霞染橘了云层边缘，远处街区的灯一盏接一盏亮起。",
            ),
            ScriptBlock(
                id=_bid(),
                type="action",
                content="林熙靠着生锈的栏杆，指间捏着一张被反复折起的车票。",
            ),
            ScriptBlock(
                id=_bid(),
                type="dialogue",
                character_id=char_ids["A"],
                emotion="轻声",
                content="你说，五年以后我们还会记得这里的风吗？",
            ),
            ScriptBlock(
                id=_bid(),
                type="dialogue",
                character_id=char_ids["B"],
                emotion="浅笑",
                content="只要你别再装作明天早上不走，大概就会记得。",
            ),
            ScriptBlock(
                id=_bid(),
                type="camera",
                camera_tag="closeup",
                content="一阵晚风掠过，车票边角在指尖轻轻颤了一下。",
            ),
            ScriptBlock(id=_bid(), type="scene", scene_location="天台楼梯口", scene_time="傍晚"),
            ScriptBlock(
                id=_bid(),
                type="action",
                content="铁门发出轻响，陆川拎着相机停在最后一级台阶上。",
            ),
            ScriptBlock(
                id=_bid(),
                type="dialogue",
                character_id=char_ids["C"],
                emotion="喘着气",
                content="喂——下课铃响前不是说好要拍合影吗？",
            ),
            ScriptBlock(
                id=_bid(),
                type="dialogue",
                character_id=char_ids["A"],
                emotion="回头笑",
                content="再等一分钟！先把相机举起来！",
            ),
        ]

    project.blocks = blocks
    storage.save_project(project)
    return project
