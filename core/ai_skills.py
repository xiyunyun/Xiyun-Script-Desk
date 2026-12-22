"""Local pluggable Markdown Skill manager stored under <storage_root>/skills/."""

from __future__ import annotations

import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_VALID_SCOPES = ("scene", "block", "full", "none")
SUPPORTED_SKILL_EXTS = {".md", ".txt", ".markdown"}
_SAFE_STEM_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_VISION_HINT_RE = re.compile(r"(comfyui|flux|wan|seedance|参考图|<图片|image\s*1|visual|prompt)", re.IGNORECASE)


def _read_text_with_fallback(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


@dataclass
class AISkill:
    id: str
    name: str
    description: str
    prompt: str
    default_scope: str = "scene"
    suggest_vision: bool = False
    file_path: Optional[Path] = None
    is_builtin: bool = False


_BUILTIN_SKILLS: Tuple[Tuple[str, Dict[str, str], str], ...] = (
    (
        "01_comfyui_prompts.md",
        {
            "id": "comfyui_prompts",
            "name": "分镜转 ComfyUI 提示词",
            "description": "按场景逐镜生成英文 ComfyUI / Flux / Wan 提示词，自动对齐角色参考图编号。",
            "default_scope": "scene",
            "suggest_vision": "true",
        },
        """你是一位精通电影分镜与 ComfyUI / Flux / Wan / Seedance 提示词工程的视觉导演。

请基于剧本与附带的角色参考图（如 `<图片1>`），**直接、精炼地逐镜输出提示词**（不要写长篇理论分析）：

输出规范：
1. 如附带参考图，仅用 1 行简短确认角色外貌锚点（发色、发型、核心服装）。
2. 每镜一个小标题：`### Shot 01 · 景别`。
3. 英文提示词包裹在 ```prompt 代码块内（便于一键复制与导出 TXT），包含主体锚点、动作神态、环境光影与质感；如需负面词另起一行 `Negative: `。
4. **严禁将剧本中的自定义角色名/简称写入 ```prompt 提示词正文**（生图/视频模型不认识角色名且会分散注意力），必须改用客观外貌/代词 + `<Picture N>` 指代（如 `the young woman from <Picture 1>`）。""",
    ),
    (
        "02_script_review.md",
        {
            "id": "script_review",
            "name": "剧本诊断与节奏审稿",
            "description": "检查当前场景或全篇的节奏推进、台词自然度、视觉化表达与情绪衔接。",
            "default_scope": "scene",
            "suggest_vision": "false",
        },
        """你是简洁犀利的影视与短剧责编。请针对当前剧本给出**高密度、可直接改稿**的简短审稿（控制在 3~5 条短要点，总字数尽量 ≤ 250 字，拒绝长篇空话）：

- **优点**：1 句话点出最成立的氛围或台词。
- **可优化**：指出 1~2 处最影响节奏/画面感的地方（如动作未具象化、情绪推进过快），并给出 1~2 行改写示范。""",
    ),
    (
        "03_continue_scene.md",
        {
            "id": "continue_scene",
            "name": "续写下一段 / 新场景",
            "description": "沿用既有角色与语气续写剧情，采用软件原生标记格式，支持一键插入剧本。",
            "default_scope": "scene",
            "suggest_vision": "false",
        },
        """请严格沿用剧本中的角色设定、人物关系与语言风格，自然续写接下来的内容。

为了让输出可以**一键解析并转换到剧本编辑器中**，请将可直接应用到剧本的正文包裹在独立 ` ```script ` 代码块内，严格使用单行结构化标记（每项独占一行，不要添加编号或列表符）：
- `[场景] 地点 | 时间`（仅在需要切换或重写场景时使用）
- `[镜头 · 中景] 画面描述`（镜头标签可选：全景 / 中景 / 近景 / 特写 / 推镜 / 拉镜 / 摇镜 / 跟镜 / 转场 / 俯拍 / 仰拍）
- `[构图 · 三分构图] 构图说明`（构图标签可选：三分构图 / 中心构图 / 对称构图 / 过肩构图 / 仰视构图 / 俯视构图 / 第一视角 POV / 前景框式 / 对角线构图 / 留白构图）
- `[描写] 动作、环境或氛围描写`
- `[台词] 角色名（神态或语气）：台词内容`（无神态时可写成 `角色名：台词内容`）
- `[正文] 叙述段落`

若涉及某角色被提及，使用 `@角色名`。先简洁完成 6~10 行高质量续写即可。""",
    ),
    (
        "04_dialogue_polish.md",
        {
            "id": "dialogue_polish",
            "name": "台词润色与多版本改写",
            "description": "针对当前选中的台词或片段，提供 2~3 种不同情绪张力的润色版本。",
            "default_scope": "block",
            "suggest_vision": "false",
        },
        """你是擅长口语化与潜台词的对白指导。请围绕用户当前选中的台词/片段（参考前后文），给出 2~3 个不同风格的改写版本：
- **版本 A（更克制 / 有潜台词）**
- **版本 B（更口语 / 有画面感）**
- **版本 C（更强情绪张力）**

每个版本直接按 `角色名（神态）：台词` 格式写好，方便用户直接选中插入或替换。""",
    ),
)

_BUILTIN_IDS = {meta["id"] for _fn, meta, _body in _BUILTIN_SKILLS}


def _parse_frontmatter(raw_text: str) -> Tuple[Dict[str, str], str]:
    text = raw_text.lstrip("\ufeff")
    if not text.startswith("---"):
        return ({}, text.strip())
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return ({}, text.strip())
    end_idx = -1
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx < 0:
        return ({}, text.strip())
    meta: Dict[str, str] = {}
    for line in lines[1:end_idx]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        k, v = stripped.split(":", 1)
        key = k.strip().lower()
        val = v.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
            val = val[1:-1]
        meta[key] = val
    body = "\n".join(lines[end_idx + 1 :]).strip()
    return (meta, body)


def _serialize_skill(skill: AISkill) -> str:
    safe_scope = skill.default_scope if skill.default_scope in _VALID_SCOPES else "scene"
    lines = [
        "---",
        f"id: {skill.id}",
        f"name: {skill.name}",
        f"description: {skill.description}",
        f"default_scope: {safe_scope}",
        f"suggest_vision: {'true' if skill.suggest_vision else 'false'}",
        "---",
        "",
        skill.prompt.strip(),
        "",
    ]
    return "\n".join(lines)


def _sanitize_stem(name: str) -> str:
    cleaned = _SAFE_STEM_RE.sub("_", (name or "").strip()).strip(". ")
    return cleaned[:48] or f"skill_{uuid.uuid4().hex[:6]}"


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f"{path.name}.tmp")
    with open(tmp_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, path)


class SkillManager:
    """Manages local Markdown AI skills inside <storage_root>/skills/."""

    def __init__(self, storage_root: Path) -> None:
        self.storage_root = Path(storage_root).resolve()
        self.ensure_ready()

    @property
    def skills_dir(self) -> Path:
        return self.storage_root / "skills"

    def set_storage_root(self, storage_root: Path) -> None:
        self.storage_root = Path(storage_root).resolve()
        self.ensure_ready()

    def ensure_ready(self) -> None:
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        existing_md = list(self.skills_dir.glob("*.md"))
        if not existing_md:
            self._write_builtins(overwrite=False)

    def _write_builtins(self, overwrite: bool) -> int:
        count = 0
        for filename, meta, body in _BUILTIN_SKILLS:
            target = self.skills_dir / filename
            if target.exists() and not overwrite:
                continue
            skill = AISkill(
                id=meta["id"],
                name=meta["name"],
                description=meta["description"],
                prompt=body,
                default_scope=meta["default_scope"],
                suggest_vision=(meta["suggest_vision"].lower() == "true"),
                file_path=target,
                is_builtin=True,
            )
            _atomic_write_text(target, _serialize_skill(skill))
            count += 1
        return count

    def restore_builtin_skills(self) -> int:
        """Restore missing or reset built-in skill files without deleting custom user skills."""
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        return self._write_builtins(overwrite=True)

    def list_skills(self) -> List[AISkill]:
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        results: List[AISkill] = []
        files = [
            p for p in self.skills_dir.iterdir()
            if p.is_file() and p.suffix.lower() in SUPPORTED_SKILL_EXTS
        ]
        for path in sorted(files, key=lambda p: p.name.lower()):
            try:
                raw = _read_text_with_fallback(path)
            except OSError:
                continue
            meta, body = _parse_frontmatter(raw)
            if not body:
                continue
            sid = meta.get("id") or path.stem
            name = meta.get("name") or path.stem
            desc = meta.get("description") or ""
            scope = meta.get("default_scope", "scene").lower()
            if scope not in _VALID_SCOPES:
                scope = "scene"
            suggest_vis = meta.get("suggest_vision", "false").lower() in ("true", "1", "yes")
            results.append(
                AISkill(
                    id=sid,
                    name=name,
                    description=desc,
                    prompt=body,
                    default_scope=scope,
                    suggest_vision=suggest_vis,
                    file_path=path,
                    is_builtin=(sid in _BUILTIN_IDS),
                )
            )
        return results

    def import_skill_file(self, source_path: str | Path) -> AISkill:
        """Import an external .md / .txt / .markdown file as a local Skill named after the file."""
        src = Path(source_path).expanduser().resolve()
        if not src.is_file():
            raise FileNotFoundError(f"Skill file not found: {src}")
        if src.suffix.lower() not in SUPPORTED_SKILL_EXTS:
            raise ValueError(f"Unsupported skill file extension: {src.suffix}")
        raw = _read_text_with_fallback(src)
        meta, body = _parse_frontmatter(raw)
        if not body.strip():
            raise ValueError(f"Skill file is empty: {src.name}")

        # Always prefer filename stem unless the file is literally named SKILL.<ext>
        meta_name = (meta.get("name") or "").strip()
        if src.stem.lower() == "skill":
            display_name = meta_name or src.parent.name.strip() or src.stem
        else:
            display_name = src.stem.strip() or f"Skill_{uuid.uuid4().hex[:6]}"

        scope = (meta.get("default_scope") or "scene").strip().lower()
        if scope not in _VALID_SCOPES:
            scope = "scene"

        if "suggest_vision" in meta:
            suggest_vis = meta["suggest_vision"].lower() in ("true", "1", "yes")
        else:
            suggest_vis = bool(_VISION_HINT_RE.search(f"{display_name}\n{body[:600]}"))

        desc = (meta.get("description") or "").strip()
        if not desc:
            first_line = next(
                (ln.strip().lstrip("#*- ") for ln in body.splitlines() if ln.strip()),
                "",
            )
            desc = (first_line[:44] + "…") if len(first_line) > 45 else first_line

        existing_ids = {s.id for s in self.list_skills()}
        sid = (meta.get("id") or "").strip()
        if not sid or sid in existing_ids or sid in _BUILTIN_IDS:
            base_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", display_name).strip("_").lower()[:24]
            sid = f"{base_slug or 'imported'}_{uuid.uuid4().hex[:6]}"

        return self.save_skill(
            AISkill(
                id=sid,
                name=display_name,
                description=desc,
                prompt=body.strip(),
                default_scope=scope,
                suggest_vision=suggest_vis,
                file_path=None,
                is_builtin=False,
            )
        )

    def get_skill(self, skill_id: str) -> Optional[AISkill]:
        if not skill_id:
            return None
        for skill in self.list_skills():
            if skill.id == skill_id:
                return skill
        return None

    def save_skill(self, skill: AISkill) -> AISkill:
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        sid = (skill.id or "").strip() or f"skill_{uuid.uuid4().hex[:8]}"
        scope = skill.default_scope if skill.default_scope in _VALID_SCOPES else "scene"
        target = skill.file_path
        if target is None or target.parent.resolve() != self.skills_dir.resolve():
            filename = f"{_sanitize_stem(skill.name or sid)}.md"
            candidate = self.skills_dir / filename
            idx = 2
            while candidate.exists() and (skill.file_path is None or candidate.resolve() != skill.file_path.resolve()):
                candidate = self.skills_dir / f"{_sanitize_stem(skill.name or sid)}_{idx}.md"
                idx += 1
            target = candidate
        saved = AISkill(
            id=sid,
            name=(skill.name or sid).strip(),
            description=(skill.description or "").strip(),
            prompt=(skill.prompt or "").strip(),
            default_scope=scope,
            suggest_vision=bool(skill.suggest_vision),
            file_path=target,
            is_builtin=(sid in _BUILTIN_IDS),
        )
        _atomic_write_text(target, _serialize_skill(saved))
        return saved

    def delete_skill(self, skill_id: str) -> bool:
        skill = self.get_skill(skill_id)
        if skill is None or skill.file_path is None:
            return False
        try:
            skill.file_path.unlink(missing_ok=True)
            return True
        except OSError:
            return False
