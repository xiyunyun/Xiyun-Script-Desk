"""Styled Qt-compatible HTML Markdown renderer for live streaming & finished AI replies.

Pure Python stdlib (zero external deps). Safely escapes raw text, supports unclosed
fenced code blocks during streaming (so raw ``` never flashes), and produces airy,
hierarchical editorial typography tuned to XiyunScriptDesk's light/dark palettes.
"""

from __future__ import annotations

import html
import re
from typing import List

from ui.theme import ThemePalette

_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_BOLD_RE = re.compile(r"\*\*([^\*\n]+?)\*\*")
_ITALIC_RE = re.compile(r"(?<!\*)\*([^\*\n]+?)\*(?!\*)")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_UL_RE = re.compile(r"^\s*[-*•]\s+(.+)$")
_OL_RE = re.compile(r"^\s*(\d+)[.、)]\s+(.+)$")
_HR_RE = re.compile(r"^\s*(?:---+|\*\*\*+|___+)\s*$")


def _px(base: float, scale: float, min_px: int = 9) -> str:
    return f"{max(min_px, round(base * scale, 1))}px"


def _format_inline(raw: str, p: ThemePalette, scale: float) -> str:
    # Extract inline code segments first so markdown symbols inside code stay literal
    code_tokens: List[str] = []

    def _stash_code(match: re.Match[str]) -> str:
        inner = html.escape(match.group(1), quote=False)
        snippet = (
            f'<span style="background-color:{p.surface_hover};color:{p.accent};'
            f'font-family:Consolas,monospace;font-size:{_px(11.0, scale)};">'
            f"&nbsp;{inner}&nbsp;</span>"
        )
        code_tokens.append(snippet)
        return f"\x00CODE{len(code_tokens) - 1}\x00"

    temp = _INLINE_CODE_RE.sub(_stash_code, raw)
    temp = html.escape(temp, quote=False)
    temp = _BOLD_RE.sub(
        lambda m: f'<span style="font-weight:700;color:{p.text_primary};">{m.group(1)}</span>',
        temp,
    )
    temp = _ITALIC_RE.sub(
        lambda m: f'<span style="font-style:italic;color:{p.text_secondary};">{m.group(1)}</span>',
        temp,
    )
    for idx, snippet in enumerate(code_tokens):
        temp = temp.replace(f"\x00CODE{idx}\x00", snippet)
    return temp


def render_markdown_to_html(
    md_text: str,
    palette: ThemePalette,
    scale: float = 1.0,
    streaming: bool = False,
) -> str:
    """Convert Markdown text into refined rich HTML safe for QLabel (Qt.RichText)."""
    p = palette
    s = max(0.8, min(1.6, float(scale)))
    text = (md_text or "").replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        return ""

    body_fs = _px(12.2, s)
    h1_fs = _px(14.5, s)
    h2_fs = _px(13.5, s)
    h3_fs = _px(12.4, s)
    code_fs = _px(11.2, s)

    lines = text.split("\n")
    html_parts: List[str] = []
    para_buf: List[str] = []
    quote_buf: List[str] = []
    list_mode: str = ""  # "" | "ul" | "ol"
    list_items: List[str] = []
    in_code = False
    code_lang = ""
    code_buf: List[str] = []

    def _flush_para() -> None:
        if not para_buf:
            return
        joined = "<br/>".join(_format_inline(ln, p, s) for ln in para_buf)
        html_parts.append(
            f'<p style="margin-top:0px;margin-bottom:7px;line-height:158%;'
            f'color:{p.text_primary};font-size:{body_fs};">{joined}</p>'
        )
        para_buf.clear()

    def _flush_quote() -> None:
        if not quote_buf:
            return
        joined = "<br/>".join(_format_inline(ln, p, s) for ln in quote_buf)
        html_parts.append(
            f'<table cellspacing="0" cellpadding="0" width="100%" '
            f'style="margin-top:4px;margin-bottom:8px;">'
            f'<tr>'
            f'<td width="3" style="background-color:{p.accent};"></td>'
            f'<td style="background-color:{p.canvas_bg};padding:6px 10px;'
            f'color:{p.text_secondary};font-size:{_px(11.8, s)};line-height:152%;">{joined}</td>'
            f'</tr></table>'
        )
        quote_buf.clear()

    def _flush_list() -> None:
        nonlocal list_mode
        if not list_items:
            list_mode = ""
            return
        tag = "ol" if list_mode == "ol" else "ul"
        items_html = "".join(
            f'<li style="margin-bottom:4px;line-height:155%;color:{p.text_primary};font-size:{body_fs};">{it}</li>'
            for it in list_items
        )
        html_parts.append(
            f'<{tag} style="margin-top:2px;margin-bottom:8px;padding-left:18px;">{items_html}</{tag}>'
        )
        list_items.clear()
        list_mode = ""

    def _flush_code() -> None:
        nonlocal code_lang
        raw_code = html.escape("\n".join(code_buf), quote=False).replace("\n", "<br/>")
        lang_low = code_lang.strip().lower()
        is_script = lang_low in ("script", "xiyun")
        if is_script:
            badge = "SCRIPT · 生成中" if streaming else "SCRIPT · 剧本片段"
            hdr_bg = p.comp_bg
            hdr_fg = p.comp_tag_text
            border_col = p.comp_border
        else:
            badge = f"{html.escape(code_lang.upper())}" if code_lang else "PROMPT"
            if streaming:
                badge = f"{badge} · 生成中"
            hdr_bg = p.scene_card_header_bg
            hdr_fg = p.text_secondary
            border_col = p.scene_card_border
        html_parts.append(
            f'<table cellspacing="0" cellpadding="0" width="100%" '
            f'style="margin-top:4px;margin-bottom:8px;border:1px solid {border_col};">'
            f'<tr><td style="background-color:{hdr_bg};padding:3px 8px;'
            f'color:{hdr_fg};font-size:{_px(10.0, s)};font-weight:700;">{badge}</td></tr>'
            f'<tr><td style="background-color:{p.canvas_bg};padding:7px 9px;'
            f'color:{p.text_primary};font-family:{"Microsoft YaHei UI,sans-serif" if is_script else "Consolas,monospace"};'
            f'font-size:{code_fs};line-height:152%;">{raw_code}</td></tr></table>'
        )
        code_buf.clear()
        code_lang = ""

    def _flush_all_text_buffers() -> None:
        _flush_para()
        _flush_quote()
        _flush_list()

    for raw_line in lines:
        stripped = raw_line.strip()

        # Fenced code block toggle (handles both closed and unclosed streaming fences)
        if stripped.startswith("```"):
            if in_code:
                _flush_code()
                in_code = False
            else:
                _flush_all_text_buffers()
                in_code = True
                code_lang = stripped[3:].strip()
            continue
        if in_code:
            code_buf.append(raw_line)
            continue

        if not stripped:
            _flush_all_text_buffers()
            continue

        if _HR_RE.match(stripped):
            _flush_all_text_buffers()
            html_parts.append(
                f'<hr style="border:none;border-top:1px solid {p.divider};'
                f'margin-top:8px;margin-bottom:8px;"/>'
            )
            continue

        m_head = _HEADING_RE.match(stripped)
        if m_head:
            _flush_all_text_buffers()
            level = len(m_head.group(1))
            title_html = _format_inline(m_head.group(2), p, s)
            if level <= 1:
                html_parts.append(
                    f'<p style="margin-top:10px;margin-bottom:5px;font-size:{h1_fs};'
                    f'font-weight:700;color:{p.text_primary};line-height:140%;">{title_html}</p>'
                )
            elif level == 2:
                html_parts.append(
                    f'<table cellspacing="0" cellpadding="0" width="100%" '
                    f'style="margin-top:10px;margin-bottom:5px;">'
                    f'<tr><td style="border-bottom:1px solid {p.divider};padding-bottom:3px;'
                    f'font-size:{h2_fs};font-weight:700;color:{p.text_primary};">'
                    f'{title_html}</td></tr></table>'
                )
            else:
                html_parts.append(
                    f'<p style="margin-top:9px;margin-bottom:3px;font-size:{h3_fs};'
                    f'font-weight:700;color:{p.accent};line-height:140%;">{title_html}</p>'
                )
            continue

        if stripped.startswith(">"):
            _flush_para()
            _flush_list()
            quote_buf.append(stripped.lstrip(">").strip())
            continue

        m_ul = _UL_RE.match(raw_line)
        if m_ul:
            _flush_para()
            _flush_quote()
            if list_mode != "ul":
                _flush_list()
                list_mode = "ul"
            list_items.append(_format_inline(m_ul.group(1).strip(), p, s))
            continue

        m_ol = _OL_RE.match(raw_line)
        if m_ol:
            _flush_para()
            _flush_quote()
            if list_mode != "ol":
                _flush_list()
                list_mode = "ol"
            list_items.append(_format_inline(m_ol.group(2).strip(), p, s))
            continue

        # Regular paragraph line (if mid-stream heading marker just started like "###", wait gently)
        if streaming and stripped in ("#", "##", "###", "####", "**", "*"):
            continue
        _flush_quote()
        _flush_list()
        para_buf.append(stripped)

    if in_code:
        _flush_code()
    _flush_all_text_buffers()

    return (
        f'<div style="color:{p.text_primary};font-size:{body_fs};line-height:155%;">'
        + "".join(html_parts)
        + "</div>"
    )
