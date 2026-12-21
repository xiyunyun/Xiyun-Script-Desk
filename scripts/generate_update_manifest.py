"""Generate latest.json update manifest from release/ artifacts for XiyunScriptDesk."""

from __future__ import annotations

import hashlib
import json
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.updater import DEFAULT_GITHUB_MIRRORS
from core.version import APP_VERSION, GITHUB_OWNER, GITHUB_REPO

RELEASE_DIR = ROOT / "release"
MANIFEST_PATH = ROOT / "latest.json"


def _compute_sha256(file_path: Path) -> str:
    digest = hashlib.sha256()
    with open(file_path, "rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest().lower()


def _parse_arg(flag: str) -> Optional[str]:
    if flag in sys.argv:
        idx = sys.argv.index(flag)
        if idx + 1 < len(sys.argv):
            return sys.argv[idx + 1]
    return None


def main() -> int:
    version = (_parse_arg("--version") or APP_VERSION).lstrip("vV")
    tag_name = f"v{version}"

    existing: Dict[str, Any] = {}
    if MANIFEST_PATH.is_file():
        try:
            existing = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            existing = {}

    notes = _parse_arg("--notes")
    notes_file = _parse_arg("--notes-file")
    if not notes and notes_file and Path(notes_file).is_file():
        notes = Path(notes_file).read_text(encoding="utf-8").strip()
    if not notes:
        if existing.get("version") == version and existing.get("notes"):
            notes = str(existing["notes"])
        else:
            notes = (
                f"### XiyunScriptDesk {tag_name}\n\n"
                "- **云端自动更新**：静态清单多源加速（jsDelivr / 国内镜像 / GitHub Raw）、并发测速断点续传与 SHA-256 校验\n"
                "- **悬浮场景分组卡片**：`S01 / S02 / ...` 圆角板块容器，支持折叠/展开与跨场景拖拽\n"
                "- **五类剧本块**：正文 / 台词 / 描写（旁白）/ 镜头 / 场景\n"
                "- **行内引用胶囊 & 顶部素材条**：`@` / `＠` 即时插入 `[头像 + 名称]` 引用\n"
                "- **1:1 头像框选裁切器**：拖动缩放并永久保留原图\n"
                "- **全局实时 UI 比例滑块（`80%`–`160%`）** 与 **Readable 本地工程目录**\n"
                "- **定制品牌图标**（暖纸云笺 × 极简场记）"
            )

    files = sorted(RELEASE_DIR.iterdir()) if RELEASE_DIR.is_dir() else []
    exe_file = next(
        (f for f in files if f.is_file() and f.suffix.lower() == ".exe" and version in f.name),
        next((f for f in files if f.is_file() and f.suffix.lower() == ".exe"), None),
    )
    zip_file = next(
        (f for f in files if f.is_file() and f.suffix.lower() == ".zip" and version in f.name),
        next((f for f in files if f.is_file() and f.suffix.lower() == ".zip"), None),
    )

    def _entry(fp: Optional[Path]) -> Optional[Dict[str, Any]]:
        if fp is None or not fp.is_file():
            return None
        gh_name = fp.name.replace(" ", ".")
        return {
            "name": gh_name,
            "size": fp.stat().st_size,
            "sha256": _compute_sha256(fp),
            "downloadUrl": (
                f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}"
                f"/releases/download/{tag_name}/{urllib.parse.quote(gh_name)}"
            ),
        }

    installer = _entry(exe_file)
    portable = _entry(zip_file)
    if installer is None and portable is None:
        print(f"[generate_update_manifest] No .exe or .zip found in {RELEASE_DIR}")
        return 1

    mirrors = existing.get("mirrors")
    if not isinstance(mirrors, list) or not mirrors:
        mirrors = list(DEFAULT_GITHUB_MIRRORS)

    manifest = {
        "version": version,
        "tagName": tag_name,
        "name": f"XiyunScriptDesk {tag_name}",
        "publishedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "htmlUrl": f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}/releases/tag/{tag_name}",
        "notes": notes,
        "mirrors": mirrors,
        "assets": {
            "installer": installer,
            "portable": portable,
        },
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[generate_update_manifest] Wrote {MANIFEST_PATH} for {tag_name}")
    if installer:
        print(f"  - installer: {installer['name']} ({installer['size']} bytes, sha256={installer['sha256'][:16]}...)")
    if portable:
        print(f"  - portable : {portable['name']} ({portable['size']} bytes, sha256={portable['sha256'][:16]}...)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
