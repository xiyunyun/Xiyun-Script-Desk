"""Cloud auto-updater adapted from Xiyun_Library (PrismVault) for pure Python + PySide6.

Features:
- Multi-source static `latest.json` race (jsDelivr Fastly/CF + China mirrors + GitHub Raw)
  with zero GitHub API rate limit, falling back to GitHub Releases API when needed.
- Concurrent 1-byte Range speed probing across direct & mirror routes (custom mirror prioritized).
- Streaming download with `.part` HTTP Range resume, 16s stall timeout, and cancel support.
- Strict SHA-256 verification before installing or revealing downloaded packages.
- Automatic installer vs. portable detection via Inno Setup `unins*.exe`.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import QObject, Signal

from core.paths import get_app_dir, get_fallback_storage_dir, is_dir_writable
from core.version import (
    APP_VERSION,
    GITHUB_OWNER,
    GITHUB_REPO,
    GITHUB_RELEASES_URL,
)

GITHUB_LATEST_API_URL = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"
GITHUB_RELEASES_API_URL = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases?per_page=5"
RAW_MANIFEST_URL = f"https://raw.githubusercontent.com/{GITHUB_OWNER}/{GITHUB_REPO}/main/latest.json"
JSDELIVR_FASTLY_MANIFEST_URL = f"https://fastly.jsdelivr.net/gh/{GITHUB_OWNER}/{GITHUB_REPO}@main/latest.json"
JSDELIVR_CF_MANIFEST_URL = f"https://testingcf.jsdelivr.net/gh/{GITHUB_OWNER}/{GITHUB_REPO}@main/latest.json"

DEFAULT_GITHUB_MIRRORS: List[str] = [
    "https://ghfast.top/",
    "https://gh-proxy.com/",
    "https://ghproxy.net/",
    "https://hk.gh-proxy.com/",
]

_UNINSTALLER_RE = re.compile(r"^(unins\d*|uninstall.*)\.exe$", re.IGNORECASE)
_UPDATE_FILENAME_VER_RE = re.compile(r"v(\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.\-]+)?)", re.IGNORECASE)
_UPDATE_PLATFORM_SUFFIX_RE = re.compile(
    r"(?:-(?:win\d*|x64|x86|amd64|arm64|setup|installer|portable))+(?:\.(?:exe|zip))?(?:\.part)?$"
    r"|\.(?:exe|zip)(?:\.part)?$|\.part$",
    re.IGNORECASE,
)
_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
_LOCAL_TEST_URL_RE = re.compile(r"^https?://(127\.0\.0\.1|localhost)(:\d+)?/", re.IGNORECASE)
_USER_AGENT = f"XiyunScriptDesk/{APP_VERSION} (Windows)"


@dataclass
class UpdateAssetInfo:
    name: str
    size: int
    download_url: str
    kind: str  # "installer" | "portable"
    sha256: Optional[str] = None


@dataclass
class UpdateReleaseInfo:
    version: str
    tag_name: str
    name: str
    notes: str
    published_at: Optional[str]
    html_url: str
    installer_asset: Optional[UpdateAssetInfo] = None
    portable_asset: Optional[UpdateAssetInfo] = None
    recommended_asset: Optional[UpdateAssetInfo] = None
    mirrors: Optional[List[str]] = None
    check_source: str = ""


@dataclass
class UpdateDownloadInfo:
    file_name: str
    file_path: str
    kind: str
    transferred_bytes: int
    total_bytes: int
    percent: int
    bytes_per_second: int
    route_label: str
    verified_sha256: bool = False


@dataclass
class UpdateState:
    status: str = "idle"  # idle | checking | available | up-to-date | downloading | downloaded | error
    current_version: str = APP_VERSION
    install_type: str = "dev"  # dev | installer | portable
    release: Optional[UpdateReleaseInfo] = None
    download: Optional[UpdateDownloadInfo] = None
    error: Optional[str] = None
    checked_at: Optional[float] = None
    silent: bool = False


@dataclass
class UpdateCacheSummary:
    file_count: int
    total_bytes: int
    dirs: List[Path]


@dataclass
class _DownloadRoute:
    label: str
    url: str
    is_mirror: bool


def format_file_size(num_bytes: int) -> str:
    val = float(max(0, num_bytes))
    if val >= 1024 * 1024 * 1024:
        return f"{val / (1024 ** 3):.2f} GB"
    if val >= 1024 * 1024:
        return f"{val / (1024 ** 2):.2f} MB"
    if val >= 1024:
        return f"{val / 1024:.1f} KB"
    return f"{int(val)} B"


def normalize_version(raw: str) -> str:
    return raw.strip().lstrip("vV")


def _parse_semver(raw: str) -> Tuple[int, int, int, List[str]]:
    cleaned = normalize_version(raw).split("+", 1)[0]
    if "-" in cleaned:
        core, pre = cleaned.split("-", 1)
    else:
        core, pre = cleaned, ""
    parts: List[int] = []
    for token in core.split("."):
        try:
            num = int(token)
            parts.append(num if num >= 0 else 0)
        except ValueError:
            parts.append(0)
    while len(parts) < 3:
        parts.append(0)
    prerelease = [seg for seg in pre.split(".") if seg]
    return (parts[0], parts[1], parts[2], prerelease)


def compare_semver(a: str, b: str) -> int:
    """Return > 0 if a > b, < 0 if a < b, 0 if equal."""
    pa_maj, pa_min, pa_pat, pa_pre = _parse_semver(a)
    pb_maj, pb_min, pb_pat, pb_pre = _parse_semver(b)
    if (pa_maj, pa_min, pa_pat) != (pb_maj, pb_min, pb_pat):
        return 1 if (pa_maj, pa_min, pa_pat) > (pb_maj, pb_min, pb_pat) else -1

    a_has, b_has = bool(pa_pre), bool(pb_pre)
    if not a_has and not b_has:
        return 0
    if not a_has and b_has:
        return 1
    if a_has and not b_has:
        return -1

    for idx in range(max(len(pa_pre), len(pb_pre))):
        if idx >= len(pa_pre):
            return -1
        if idx >= len(pb_pre):
            return 1
        ia, ib = pa_pre[idx], pb_pre[idx]
        na = int(ia) if ia.isdigit() else None
        nb = int(ib) if ib.isdigit() else None
        if na is not None and nb is not None:
            if na != nb:
                return 1 if na > nb else -1
        elif na is not None:
            return -1
        elif nb is not None:
            return 1
        elif ia != ib:
            return 1 if ia > ib else -1
    return 0


def apply_mirror_prefix(raw_url: str, mirror_prefix: str) -> str:
    prefix = mirror_prefix.strip()
    if not prefix or not re.match(r"^https?://", prefix, re.IGNORECASE):
        return raw_url
    if "{url}" in prefix:
        return prefix.replace("{url}", raw_url)
    normalized = prefix if prefix.endswith("/") else f"{prefix}/"
    return f"{normalized}{raw_url}"


def _is_github_download_url(raw_url: str) -> bool:
    try:
        host = (urllib.parse.urlparse(raw_url).hostname or "").lower()
        return (
            host == "github.com"
            or host.endswith(".github.com")
            or host == "raw.githubusercontent.com"
            or host.endswith(".githubusercontent.com")
        )
    except ValueError:
        return False


def _mirror_host_label(mirror_prefix: str) -> str:
    try:
        host = urllib.parse.urlparse(mirror_prefix.replace("{url}", "")).hostname
        return host or mirror_prefix
    except ValueError:
        return mirror_prefix


def _normalize_sha256(raw: Any) -> Optional[str]:
    if not isinstance(raw, str):
        return None
    clean = raw.strip().lower()
    return clean if _SHA256_RE.match(clean) else None


def compute_file_sha256(file_path: Path) -> str:
    digest = hashlib.sha256()
    with open(file_path, "rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest().lower()


def detect_install_type() -> str:
    if not getattr(sys, "frozen", False):
        return "dev"
    try:
        app_dir = get_app_dir()
        for entry in app_dir.iterdir():
            if entry.is_file() and _UNINSTALLER_RE.match(entry.name):
                return "installer"
        return "portable"
    except OSError:
        return "portable"


def get_candidate_updates_dirs() -> List[Path]:
    """Return deduplicated candidate update cache directories without creating them."""
    candidates = [get_app_dir() / "updates", get_fallback_storage_dir() / "updates"]
    seen: set[str] = set()
    unique: List[Path] = []
    for path in candidates:
        try:
            key = str(path.resolve()).lower()
        except OSError:
            key = os.path.normcase(os.path.abspath(str(path)))
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def get_updates_dir(create: bool = True) -> Path:
    app_dir = get_app_dir()
    base = app_dir if is_dir_writable(app_dir) else get_fallback_storage_dir()
    updates = base / "updates"
    if create:
        updates.mkdir(parents=True, exist_ok=True)
    return updates


def _extract_version_from_filename(name: str) -> Optional[str]:
    stem = _UPDATE_PLATFORM_SUFFIX_RE.sub("", name)
    match = _UPDATE_FILENAME_VER_RE.search(stem)
    if not match:
        return None
    return normalize_version(match.group(1))


def _remove_empty_dir(path: Path) -> None:
    try:
        if path.is_dir() and not any(path.iterdir()):
            path.rmdir()
    except OSError:
        pass


def get_update_cache_summary() -> UpdateCacheSummary:
    """Inspect existing update cache directories without creating empty ones."""
    file_count = 0
    total_bytes = 0
    active_dirs: List[Path] = []
    for updates_dir in get_candidate_updates_dirs():
        if not updates_dir.is_dir():
            continue
        dir_has_file = False
        try:
            for entry in updates_dir.iterdir():
                if not entry.is_file():
                    continue
                try:
                    total_bytes += entry.stat().st_size
                except OSError:
                    continue
                file_count += 1
                dir_has_file = True
        except OSError:
            continue
        if dir_has_file:
            active_dirs.append(updates_dir)
    return UpdateCacheSummary(
        file_count=file_count,
        total_bytes=total_bytes,
        dirs=active_dirs,
    )


def cleanup_obsolete_update_files(
    current_version: str = APP_VERSION,
    stale_part_hours: float = 24.0,
) -> Tuple[int, int, int]:
    """Remove installers/ZIPs for current or older versions and stale `.part` files.

    Returns (deleted_count, freed_bytes, locked_count).
    """
    deleted_count = 0
    freed_bytes = 0
    locked_count = 0
    now = time.time()
    stale_sec = max(0.0, stale_part_hours) * 3600.0

    for updates_dir in get_candidate_updates_dirs():
        if not updates_dir.is_dir():
            continue
        try:
            entries = list(updates_dir.iterdir())
        except OSError:
            continue
        for entry in entries:
            if not entry.is_file():
                continue
            name = entry.name
            is_part = name.lower().endswith(".part")
            ver = _extract_version_from_filename(name)
            try:
                st = entry.stat()
            except OSError:
                continue
            should_delete = False
            if ver is not None and compare_semver(ver, current_version) <= 0:
                should_delete = True
            elif is_part and (now - st.st_mtime) >= stale_sec:
                should_delete = True
            if not should_delete:
                continue
            try:
                entry.unlink()
                deleted_count += 1
                freed_bytes += st.st_size
            except PermissionError:
                locked_count += 1
            except OSError:
                pass
        _remove_empty_dir(updates_dir)

    return (deleted_count, freed_bytes, locked_count)


def clear_all_update_cache() -> Tuple[int, int, int]:
    """Remove all downloaded update files and empty `updates/` directories.

    Returns (deleted_count, freed_bytes, failed_count).
    """
    deleted_count = 0
    freed_bytes = 0
    failed_count = 0

    for updates_dir in get_candidate_updates_dirs():
        if not updates_dir.is_dir():
            continue
        try:
            entries = list(updates_dir.iterdir())
        except OSError:
            continue
        for entry in entries:
            if not entry.is_file():
                continue
            size = 0
            try:
                size = entry.stat().st_size
            except OSError:
                pass
            try:
                entry.unlink()
                deleted_count += 1
                freed_bytes += size
            except OSError:
                failed_count += 1
        _remove_empty_dir(updates_dir)

    return (deleted_count, freed_bytes, failed_count)


def _ps_quote(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def validate_portable_zip(zip_path: Path) -> Tuple[bool, str, str]:
    """Validate a downloaded portable ZIP for Zip-Slip safety and executable layout.

    Returns (ok, payload_subdir, error_message).
    """
    if not zip_path.is_file():
        return (False, "", "更新压缩包不存在。")
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            exe_parents: set[str] = set()
            for info in zf.infolist():
                raw = info.filename.replace("\\", "/")
                if raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
                    return (False, "", "更新压缩包包含非法绝对路径，已拦截。")
                parts = [seg for seg in raw.split("/") if seg and seg != "."]
                if ".." in parts:
                    return (False, "", "更新压缩包包含危险上级路径（..），已拦截。")
                if not parts or info.is_dir():
                    continue
                if parts[-1].lower() == "xiyunscriptdesk.exe":
                    if len(parts) == 1:
                        exe_parents.add("")
                    elif len(parts) == 2:
                        exe_parents.add(parts[0])
                    else:
                        return (False, "", "更新压缩包目录层级异常，已取消自动覆盖。")
            if not exe_parents:
                return (False, "", "更新压缩包中未找到 XiyunScriptDesk.exe。")
            if "" in exe_parents:
                return (True, "", "")
            if len(exe_parents) != 1:
                return (False, "", "更新压缩包中包含多个程序目录，已取消自动覆盖。")
            return (True, next(iter(exe_parents)), "")
    except (zipfile.BadZipFile, OSError) as exc:
        return (False, "", f"更新压缩包已损坏或无法读取：{exc}")


def build_portable_upgrade_script(
    parent_pid: int,
    app_dir: Path,
    zip_path: Path,
    payload_subdir: str = "",
    relaunch: bool = True,
) -> str:
    """Build a PowerShell 5.1 self-updating script that preserves ScriptData & config."""
    pid_val = max(0, int(parent_pid))
    app_lit = _ps_quote(str(app_dir.resolve()))
    zip_lit = _ps_quote(str(zip_path.resolve()))
    sub_lit = _ps_quote(payload_subdir.strip("/\\"))
    relaunch_lit = "$true" if relaunch else "$false"
    return "\n".join(
        [
            "$ErrorActionPreference = 'Stop'",
            f"$ParentPid = {pid_val}",
            f"$AppDir = {app_lit}",
            f"$ZipPath = {zip_lit}",
            f"$PayloadSubdir = {sub_lit}",
            f"$Relaunch = {relaunch_lit}",
            "$StageDir = Join-Path $env:TEMP ('xiyun_stage_' + [string]$PID + '_' + [string]$ParentPid)",
            "$OldInternal = Join-Path $AppDir '_internal.old_upgrade'",
            "$Protected = @('scriptdata', 'app_config.json', 'updates')",
            "$SelfPath = $MyInvocation.MyCommand.Path",
            "",
            "function Remove-DirWithRetry([string]$Target) {",
            "    if (-not (Test-Path -LiteralPath $Target)) { return }",
            "    for ($i = 0; $i -lt 6; $i++) {",
            "        try {",
            "            Remove-Item -LiteralPath $Target -Recurse -Force -ErrorAction Stop",
            "            return",
            "        } catch {",
            "            Start-Sleep -Milliseconds 400",
            "        }",
            "    }",
            "}",
            "",
            "function Copy-ItemWithRetry([string]$Src, [string]$Dst) {",
            "    $lastErr = $null",
            "    for ($i = 0; $i -lt 6; $i++) {",
            "        try {",
            "            Copy-Item -LiteralPath $Src -Destination $Dst -Recurse -Force -ErrorAction Stop",
            "            return",
            "        } catch {",
            "            $lastErr = $_",
            "            Start-Sleep -Milliseconds 400",
            "        }",
            "    }",
            "    throw $lastErr",
            "}",
            "",
            "try {",
            "    if ($ParentPid -gt 0) {",
            "        for ($i = 0; $i -lt 120; $i++) {",
            "            if (-not (Get-Process -Id $ParentPid -ErrorAction SilentlyContinue)) { break }",
            "            Start-Sleep -Milliseconds 250",
            "        }",
            "    }",
            "    Start-Sleep -Milliseconds 500",
            "",
            "    if (-not (Test-Path -LiteralPath $ZipPath)) { exit 1 }",
            "    Remove-DirWithRetry $StageDir",
            "    New-Item -ItemType Directory -Path $StageDir -Force | Out-Null",
            "",
            "    Add-Type -AssemblyName System.IO.Compression.FileSystem",
            "    [System.IO.Compression.ZipFile]::ExtractToDirectory($ZipPath, $StageDir)",
            "",
            "    $PayloadDir = if ($PayloadSubdir) { Join-Path $StageDir $PayloadSubdir } else { $StageDir }",
            "    $NewExe = Join-Path $PayloadDir 'XiyunScriptDesk.exe'",
            "    if (-not (Test-Path -LiteralPath $NewExe)) { exit 2 }",
            "",
            "    $NewInternal = Join-Path $PayloadDir '_internal'",
            "    $CurInternal = Join-Path $AppDir '_internal'",
            "    if (Test-Path -LiteralPath $NewInternal) {",
            "        Remove-DirWithRetry $OldInternal",
            "        $MovedOld = $false",
            "        if (Test-Path -LiteralPath $CurInternal) {",
            "            for ($i = 0; $i -lt 8; $i++) {",
            "                try {",
            "                    Move-Item -LiteralPath $CurInternal -Destination $OldInternal -Force -ErrorAction Stop",
            "                    $MovedOld = $true",
            "                    break",
            "                } catch {",
            "                    Start-Sleep -Milliseconds 400",
            "                }",
            "            }",
            "            if (-not $MovedOld) {",
            "                throw 'Failed to move existing _internal directory.'",
            "            }",
            "        }",
            "        try {",
            "            Copy-ItemWithRetry $NewInternal $CurInternal",
            "        } catch {",
            "            if ($MovedOld -and (Test-Path -LiteralPath $OldInternal)) {",
            "                Remove-DirWithRetry $CurInternal",
            "                Move-Item -LiteralPath $OldInternal -Destination $CurInternal -Force -ErrorAction SilentlyContinue",
            "            }",
            "            throw",
            "        }",
            "        if ($MovedOld) { Remove-DirWithRetry $OldInternal }",
            "    }",
            "",
            "    $Children = Get-ChildItem -LiteralPath $PayloadDir -Force",
            "    foreach ($Item in $Children) {",
            "        $LowName = $Item.Name.ToLowerInvariant()",
            "        if ($Protected -contains $LowName -or $LowName -eq '_internal') { continue }",
            "        $Dest = Join-Path $AppDir $Item.Name",
            "        Copy-ItemWithRetry $Item.FullName $Dest",
            "    }",
            "",
            "    Remove-Item -LiteralPath $ZipPath -Force -ErrorAction SilentlyContinue",
            "    $UpdatesDir = Split-Path -Path $ZipPath -Parent",
            "    if (Test-Path -LiteralPath $UpdatesDir) {",
            "        $Left = Get-ChildItem -LiteralPath $UpdatesDir -Force -ErrorAction SilentlyContinue",
            "        if (-not $Left) { Remove-Item -LiteralPath $UpdatesDir -Force -ErrorAction SilentlyContinue }",
            "    }",
            "",
            "    if ($Relaunch) {",
            "        $TargetExe = Join-Path $AppDir 'XiyunScriptDesk.exe'",
            "        if (Test-Path -LiteralPath $TargetExe) {",
            "            Start-Process -FilePath $TargetExe -WorkingDirectory $AppDir",
            "        }",
            "    }",
            "} finally {",
            "    Remove-DirWithRetry $StageDir",
            "    if ($SelfPath -and (Test-Path -LiteralPath $SelfPath)) {",
            "        Remove-Item -LiteralPath $SelfPath -Force -ErrorAction SilentlyContinue",
            "    }",
            "}",
            "",
        ]
    )


def install_portable_zip_self_update(zip_path: Path, app_dir: Path) -> Tuple[bool, str]:
    ok, payload_subdir, err = validate_portable_zip(zip_path)
    if not ok:
        return (False, err)
    script_text = build_portable_upgrade_script(
        parent_pid=os.getpid(),
        app_dir=app_dir,
        zip_path=zip_path,
        payload_subdir=payload_subdir,
        relaunch=True,
    )
    script_path = Path(tempfile.gettempdir()) / f"xiyun_portable_upgrade_{os.getpid()}.ps1"
    try:
        script_path.write_text(script_text, encoding="utf-8-sig")
    except OSError as exc:
        return (False, f"无法创建自动更新脚本：{exc}")
    creation_flags = 0
    if sys.platform == "win32":
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
            subprocess, "DETACHED_PROCESS", 0
        )
    try:
        subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-File",
                str(script_path),
            ],
            close_fds=True,
            creationflags=creation_flags,
        )
        return (True, str(script_path))
    except OSError as exc:
        try:
            script_path.unlink(missing_ok=True)
        except OSError:
            pass
        return (False, f"无法启动便携版自动更新脚本：{exc}")


def _cleanup_old_update_files(keep_name: str) -> None:
    for updates_dir in get_candidate_updates_dirs():
        if not updates_dir.is_dir():
            continue
        try:
            for entry in updates_dir.iterdir():
                if entry.is_file() and entry.name != keep_name:
                    try:
                        entry.unlink()
                    except OSError:
                        pass
        except OSError:
            continue
        _remove_empty_dir(updates_dir)


def _make_ssl_context() -> ssl.SSLContext:
    return ssl.create_default_context()


def _fetch_json_with_timeout(
    url: str, headers: Dict[str, str], timeout_sec: float
) -> Optional[Dict[str, Any]]:
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec, context=_make_ssl_context()) as resp:
            status = getattr(resp, "status", 200)
            if status < 200 or status >= 300:
                return None
            ct = (resp.headers.get("Content-Type") or "").lower()
            if "text/html" in ct:
                return None
            raw = resp.read()
            parsed = json.loads(raw.decode("utf-8"))
            return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def _pick_release_assets(
    raw_assets: Any, install_type: str
) -> Tuple[Optional[UpdateAssetInfo], Optional[UpdateAssetInfo], Optional[UpdateAssetInfo]]:
    items = raw_assets if isinstance(raw_assets, list) else []
    valid: List[Dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        url = str(item.get("browser_download_url") or "").strip()
        if not name or not re.match(r"^https?://", url, re.IGNORECASE):
            continue
        if re.search(r"\.(blockmap|yml|yaml|sha256|sig|asc|json)$", name, re.IGNORECASE):
            continue
        valid.append(item)

    exes = [a for a in valid if str(a.get("name", "")).lower().endswith(".exe")]
    preferred_exe = next(
        (a for a in exes if re.search(r"setup|install", str(a.get("name", "")), re.IGNORECASE)),
        exes[0] if exes else None,
    )
    zips = [a for a in valid if str(a.get("name", "")).lower().endswith(".zip")]
    preferred_zip = next(
        (a for a in zips if re.search(r"win|x64|portable", str(a.get("name", "")), re.IGNORECASE)),
        zips[0] if zips else None,
    )

    installer = (
        UpdateAssetInfo(
            name=str(preferred_exe["name"]).strip(),
            size=int(preferred_exe.get("size") or 0),
            download_url=str(preferred_exe["browser_download_url"]).strip(),
            kind="installer",
        )
        if preferred_exe
        else None
    )
    portable = (
        UpdateAssetInfo(
            name=str(preferred_zip["name"]).strip(),
            size=int(preferred_zip.get("size") or 0),
            download_url=str(preferred_zip["browser_download_url"]).strip(),
            kind="portable",
        )
        if preferred_zip
        else None
    )
    recommended = (portable or installer) if install_type == "portable" else (installer or portable)
    return (installer, portable, recommended)


def _parse_static_manifest(
    raw: Dict[str, Any], install_type: str, check_source: str
) -> Optional[UpdateReleaseInfo]:
    raw_ver = str(raw.get("version") or raw.get("tagName") or "").strip()
    if not raw_ver:
        return None
    version = normalize_version(raw_ver)
    tag_name = str(raw.get("tagName") or f"v{version}").strip()
    assets_raw = raw.get("assets") if isinstance(raw.get("assets"), dict) else {}

    def _to_asset(item: Any, kind: str) -> Optional[UpdateAssetInfo]:
        if not isinstance(item, dict):
            return None
        name = str(item.get("name") or "").strip()
        url = str(item.get("downloadUrl") or "").strip()
        if not name or not re.match(r"^https?://", url, re.IGNORECASE):
            return None
        return UpdateAssetInfo(
            name=name,
            size=int(item.get("size") or 0),
            download_url=url,
            kind=kind,
            sha256=_normalize_sha256(item.get("sha256")),
        )

    installer = _to_asset(assets_raw.get("installer"), "installer")
    portable = _to_asset(assets_raw.get("portable"), "portable")
    recommended = (portable or installer) if install_type == "portable" else (installer or portable)

    mirrors_raw = raw.get("mirrors")
    mirrors = None
    if isinstance(mirrors_raw, list):
        mirrors = [
            str(m).strip()
            for m in mirrors_raw
            if isinstance(m, str) and re.match(r"^https?://", m.strip(), re.IGNORECASE)
        ]

    return UpdateReleaseInfo(
        version=version,
        tag_name=tag_name,
        name=str(raw.get("name") or f"XiyunScriptDesk v{version}").strip(),
        notes=str(raw.get("notes") or "").strip(),
        published_at=str(raw.get("publishedAt")) if raw.get("publishedAt") else None,
        html_url=str(raw.get("htmlUrl") or f"{GITHUB_RELEASES_URL}/tag/{tag_name}").strip(),
        installer_asset=installer,
        portable_asset=portable,
        recommended_asset=recommended,
        mirrors=mirrors,
        check_source=check_source,
    )


def _parse_github_release(
    raw: Dict[str, Any], install_type: str, check_source: str
) -> Optional[UpdateReleaseInfo]:
    tag = str(raw.get("tag_name") or "").strip()
    if not tag:
        return None
    version = normalize_version(tag)
    installer, portable, recommended = _pick_release_assets(raw.get("assets"), install_type)
    return UpdateReleaseInfo(
        version=version,
        tag_name=tag,
        name=str(raw.get("name") or f"XiyunScriptDesk v{version}").strip(),
        notes=str(raw.get("body") or "").strip(),
        published_at=str(raw.get("published_at")) if raw.get("published_at") else None,
        html_url=str(raw.get("html_url") or GITHUB_RELEASES_URL).strip(),
        installer_asset=installer,
        portable_asset=portable,
        recommended_asset=recommended,
        check_source=check_source,
    )


def _format_network_error(err: Exception) -> str:
    msg = str(err)
    if "SHA-256" in msg or "完整性校验" in msg:
        return msg
    if re.search(r"timeout|timed out", msg, re.IGNORECASE):
        return "连接更新节点超时，已尝试国内加速通道与直连均未响应，请检查网络或前往浏览器手动下载。"
    return msg or "检查更新失败，请稍后重试。"


class CloudUpdater(QObject):
    """Thread-safe Qt updater emitting `state_changed(UpdateState)` snapshots."""

    state_changed = Signal(object)

    def __init__(
        self,
        get_mirror_url: Callable[[], str],
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._get_mirror_url = get_mirror_url
        self._lock = threading.Lock()
        self._cancel_event = threading.Event()
        self._state = UpdateState(
            status="idle",
            current_version=APP_VERSION,
            install_type=detect_install_type(),
        )

    def get_state(self) -> UpdateState:
        with self._lock:
            return replace(self._state)

    def _set_state(self, **patch: Any) -> UpdateState:
        with self._lock:
            self._state = replace(self._state, **patch)
            snapshot = replace(self._state)
        self.state_changed.emit(snapshot)
        return snapshot

    def _dev_test_api_url(self) -> Optional[str]:
        if getattr(sys, "frozen", False):
            return None
        raw = os.environ.get("XIYUN_UPDATE_API_URL", "").strip()
        if raw and _LOCAL_TEST_URL_RE.match(raw):
            return raw
        return None

    def _fetch_latest_release(self, install_type: str) -> Optional[UpdateReleaseInfo]:
        ua_headers = {"Accept": "application/json", "User-Agent": _USER_AGENT}

        # 0. Dev test override (localhost only)
        dev_url = self._dev_test_api_url()
        if dev_url:
            raw = _fetch_json_with_timeout(dev_url, ua_headers, 10.0)
            if raw is None:
                raise RuntimeError("本地测试更新接口无响应")
            if "tag_name" in raw:
                return _parse_github_release(raw, install_type, "本地测试源")
            return _parse_static_manifest(raw, install_type, "本地测试清单")

        custom_mirror = (self._get_mirror_url() or "").strip()
        cache_buster = int(time.time() // 60)

        # 1. Multi-source static latest.json race (no API rate limits)
        sources: List[Tuple[str, str]] = []
        if custom_mirror and re.match(r"^https?://", custom_mirror, re.IGNORECASE):
            sources.append(
                (
                    f"自定义镜像 ({_mirror_host_label(custom_mirror)})",
                    f"{apply_mirror_prefix(RAW_MANIFEST_URL, custom_mirror)}?t={cache_buster}",
                )
            )
        sources.extend(
            [
                ("国内加速节点 (jsDelivr Fastly)", f"{JSDELIVR_FASTLY_MANIFEST_URL}?t={cache_buster}"),
                ("国内加速节点 (jsDelivr CF)", f"{JSDELIVR_CF_MANIFEST_URL}?t={cache_buster}"),
                (
                    f"国内镜像 ({_mirror_host_label(DEFAULT_GITHUB_MIRRORS[0])})",
                    f"{apply_mirror_prefix(RAW_MANIFEST_URL, DEFAULT_GITHUB_MIRRORS[0])}?t={cache_buster}",
                ),
                (
                    f"国内镜像 ({_mirror_host_label(DEFAULT_GITHUB_MIRRORS[1])})",
                    f"{apply_mirror_prefix(RAW_MANIFEST_URL, DEFAULT_GITHUB_MIRRORS[1])}?t={cache_buster}",
                ),
                ("GitHub Raw 直连", f"{RAW_MANIFEST_URL}?t={cache_buster}"),
            ]
        )

        best: Optional[UpdateReleaseInfo] = None
        best_lock = threading.Lock()
        first_hit_at: Optional[float] = None
        all_done = threading.Event()
        completed = 0

        def _worker(label: str, url: str) -> None:
            nonlocal best, first_hit_at, completed
            try:
                data = _fetch_json_with_timeout(url, ua_headers, 6.5)
                if data is not None:
                    parsed = _parse_static_manifest(data, install_type, label)
                    if parsed is not None:
                        with best_lock:
                            if best is None or compare_semver(parsed.version, best.version) > 0:
                                best = parsed
                            if first_hit_at is None:
                                first_hit_at = time.monotonic()
            finally:
                with best_lock:
                    completed += 1
                    if completed >= len(sources):
                        all_done.set()

        executor = concurrent.futures.ThreadPoolExecutor(max_workers=len(sources))
        try:
            for label, url in sources:
                executor.submit(_worker, label, url)
            deadline = time.monotonic() + 7.5
            while time.monotonic() < deadline:
                if all_done.wait(timeout=0.15):
                    break
                with best_lock:
                    if first_hit_at is not None and (time.monotonic() - first_hit_at) >= 0.9:
                        break
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

        if best is not None:
            return best

        # 2. Fallback to GitHub Releases API
        gh_headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": _USER_AGENT,
            "X-GitHub-Api-Version": "2022-11-28",
        }
        try:
            req = urllib.request.Request(GITHUB_LATEST_API_URL, headers=gh_headers, method="GET")
            with urllib.request.urlopen(req, timeout=12.0, context=_make_ssl_context()) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return _parse_github_release(data, install_type, "GitHub Releases API") if isinstance(data, dict) else None
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                req2 = urllib.request.Request(GITHUB_RELEASES_API_URL, headers=gh_headers, method="GET")
                try:
                    with urllib.request.urlopen(req2, timeout=12.0, context=_make_ssl_context()) as resp2:
                        items = json.loads(resp2.read().decode("utf-8"))
                        if isinstance(items, list):
                            for item in items:
                                if isinstance(item, dict) and not item.get("draft"):
                                    return _parse_github_release(item, install_type, "GitHub Releases API")
                        return None
                except urllib.error.HTTPError as exc2:
                    if exc2.code == 404:
                        return None
                    raise RuntimeError(f"GitHub API 返回 HTTP {exc2.code}") from exc2
            if exc.code == 403:
                remaining = exc.headers.get("X-RateLimit-Remaining")
                if remaining == "0":
                    raise RuntimeError("更新清单暂未同步，且 GitHub API 当前处于限流窗口，请稍后重试或浏览器下载。") from exc
                raise RuntimeError("GitHub API 拒绝访问（HTTP 403），请检查网络代理或稍后重试。") from exc
            raise RuntimeError(f"GitHub API 请求失败（HTTP {exc.code}）") from exc

    def _build_ordered_routes(
        self,
        raw_url: str,
        remote_mirrors: Optional[List[str]],
        custom_mirror: str,
    ) -> List[_DownloadRoute]:
        if not _is_github_download_url(raw_url):
            return [_DownloadRoute(label="官方高速直连", url=raw_url, is_mirror=False)]

        custom = (custom_mirror or "").strip()
        custom_routes: List[_DownloadRoute] = []
        if custom and re.match(r"^https?://", custom, re.IGNORECASE):
            custom_routes.append(
                _DownloadRoute(
                    label=f"自定义镜像 ({_mirror_host_label(custom)})",
                    url=apply_mirror_prefix(raw_url, custom),
                    is_mirror=True,
                )
            )

        seen: set[str] = set()
        merged_mirrors: List[str] = []
        for candidate in [*(remote_mirrors or []), *DEFAULT_GITHUB_MIRRORS]:
            clean = candidate.strip()
            if not clean or not re.match(r"^https?://", clean, re.IGNORECASE):
                continue
            key = clean.lower().rstrip("/")
            if key in seen:
                continue
            seen.add(key)
            merged_mirrors.append(clean)

        auto_candidates = [
            _DownloadRoute(label="GitHub 直连", url=raw_url, is_mirror=False),
            *[
                _DownloadRoute(
                    label=f"国内加速 ({_mirror_host_label(m)})",
                    url=apply_mirror_prefix(raw_url, m),
                    is_mirror=True,
                )
                for m in merged_mirrors
            ],
        ]

        def _probe(route: _DownloadRoute) -> Tuple[_DownloadRoute, bool, float]:
            start = time.monotonic()
            req = urllib.request.Request(
                route.url,
                headers={"Range": "bytes=0-0", "User-Agent": _USER_AGENT},
                method="GET",
            )
            try:
                with urllib.request.urlopen(req, timeout=3.5, context=_make_ssl_context()) as resp:
                    status = getattr(resp, "status", 200)
                    ct = (resp.headers.get("Content-Type") or "").lower()
                    ok = status in (200, 206) and "text/html" not in ct and "application/json" not in ct
                    return (route, ok, time.monotonic() - start)
            except Exception:
                return (route, False, 99999.0)

        with concurrent.futures.ThreadPoolExecutor(max_workers=len(auto_candidates)) as ex:
            results = list(ex.map(_probe, auto_candidates))

        reachable = [r for r, ok, _ in sorted(results, key=lambda item: item[2]) if ok]
        unreachable = [r for r, ok, _ in results if not ok]
        return [*custom_routes, *reachable, *unreachable]

    def _try_reuse_cached_asset(
        self, asset: UpdateAssetInfo
    ) -> Optional[UpdateDownloadInfo]:
        safe_name = Path(asset.name).name
        dest_path: Optional[Path] = None
        for updates_dir in get_candidate_updates_dirs():
            candidate = updates_dir / safe_name
            if candidate.is_file():
                dest_path = candidate
                break
        if dest_path is None:
            return None
        try:
            st = dest_path.stat()
        except OSError:
            return None
        if st.st_size <= 0 or (asset.size > 0 and st.st_size != asset.size):
            return None
        verified = False
        if asset.sha256:
            try:
                actual = compute_file_sha256(dest_path)
            except OSError:
                return None
            if actual != asset.sha256:
                try:
                    dest_path.unlink()
                except OSError:
                    pass
                _remove_empty_dir(dest_path.parent)
                return None
            verified = True
        return UpdateDownloadInfo(
            file_name=safe_name,
            file_path=str(dest_path),
            kind=asset.kind,
            transferred_bytes=st.st_size,
            total_bytes=st.st_size,
            percent=100,
            bytes_per_second=0,
            route_label="本地已缓存",
            verified_sha256=verified,
        )

    def check_for_updates_async(self, silent: bool = False) -> None:
        cur = self.get_state()
        if cur.status in ("checking", "downloading"):
            return
        threading.Thread(
            target=self.check_for_updates_sync,
            args=(silent,),
            daemon=True,
        ).start()

    def check_for_updates_sync(self, silent: bool = False) -> UpdateState:
        install_type = detect_install_type()
        self._set_state(
            status="checking",
            current_version=APP_VERSION,
            install_type=install_type,
            error=None,
            silent=bool(silent),
        )
        try:
            release = self._fetch_latest_release(install_type)
            now = time.time()
            if release is None or compare_semver(release.version, APP_VERSION) <= 0:
                cleanup_obsolete_update_files(APP_VERSION)
                return self._set_state(
                    status="up-to-date",
                    release=release,
                    download=None,
                    error=None,
                    checked_at=now,
                    silent=bool(silent),
                )
            if release.recommended_asset is not None:
                cached = self._try_reuse_cached_asset(release.recommended_asset)
                if cached is not None:
                    return self._set_state(
                        status="downloaded",
                        release=release,
                        download=cached,
                        error=None,
                        checked_at=now,
                        silent=bool(silent),
                    )
            return self._set_state(
                status="available",
                release=release,
                download=None,
                error=None,
                checked_at=now,
                silent=bool(silent),
            )
        except Exception as exc:
            if silent:
                return self._set_state(status="idle", error=None, silent=True)
            return self._set_state(
                status="error",
                error=_format_network_error(exc),
                checked_at=time.time(),
                silent=False,
            )

    def _stream_from_route(
        self,
        route: _DownloadRoute,
        asset: UpdateAssetInfo,
        safe_name: str,
        dest_path: Path,
        part_path: Path,
    ) -> Tuple[int, int]:
        existing = 0
        if part_path.is_file():
            try:
                ps = part_path.stat().st_size
                if ps > 0:
                    if asset.size > 0 and ps >= asset.size:
                        return (ps, asset.size)
                    existing = ps
            except OSError:
                existing = 0

        headers = {"User-Agent": _USER_AGENT}
        if existing > 0:
            headers["Range"] = f"bytes={existing}-"

        req = urllib.request.Request(route.url, headers=headers, method="GET")
        try:
            resp = urllib.request.urlopen(req, timeout=16.0, context=_make_ssl_context())
        except urllib.error.HTTPError as exc:
            if exc.code == 416:
                try:
                    part_path.unlink()
                except OSError:
                    pass
                raise RuntimeError("Range 偏移不匹配，准备重新开始下载") from exc
            raise RuntimeError(f"HTTP {exc.code}") from exc

        with resp:
            status = getattr(resp, "status", 200)
            if status not in (200, 206):
                raise RuntimeError(f"HTTP {status}")
            ct = (resp.headers.get("Content-Type") or "").lower()
            if "text/html" in ct or "application/json" in ct:
                raise RuntimeError("镜像节点返回了非安装包内容，自动切换下一节点")

            resumed = False
            total_bytes = asset.size
            if status == 206 and existing > 0:
                cr = resp.headers.get("Content-Range") or ""
                m = re.match(r"bytes\s+(\d+)-(\d+)/(\d+|\*)", cr, re.IGNORECASE)
                if m and int(m.group(1)) == existing:
                    resumed = True
                    if m.group(3) != "*":
                        parsed_total = int(m.group(3))
                        if parsed_total > 0:
                            total_bytes = parsed_total
            if not resumed:
                cl = resp.headers.get("Content-Length") or "0"
                if cl.isdigit() and int(cl) > 0:
                    total_bytes = int(cl)
                existing = 0

            mode = "ab" if resumed else "wb"
            transferred = existing
            last_report = time.monotonic()
            last_bytes = transferred

            self._set_state(
                download=UpdateDownloadInfo(
                    file_name=safe_name,
                    file_path=str(dest_path),
                    kind=asset.kind,
                    transferred_bytes=transferred,
                    total_bytes=total_bytes,
                    percent=min(99, int(round((transferred / total_bytes) * 100))) if total_bytes > 0 else 0,
                    bytes_per_second=0,
                    route_label=route.label,
                )
            )

            with open(part_path, mode) as out_handle:
                while True:
                    if self._cancel_event.is_set():
                        raise RuntimeError("user-cancelled")
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out_handle.write(chunk)
                    transferred += len(chunk)
                    now = time.monotonic()
                    elapsed = now - last_report
                    if elapsed >= 0.12:
                        speed = int(round((transferred - last_bytes) / max(elapsed, 0.001)))
                        pct = min(99, int(round((transferred / total_bytes) * 100))) if total_bytes > 0 else 0
                        last_report = now
                        last_bytes = transferred
                        self._set_state(
                            download=UpdateDownloadInfo(
                                file_name=safe_name,
                                file_path=str(dest_path),
                                kind=asset.kind,
                                transferred_bytes=transferred,
                                total_bytes=total_bytes,
                                percent=pct,
                                bytes_per_second=speed,
                                route_label=route.label,
                            )
                        )

            if transferred <= 0:
                raise RuntimeError("下载的文件为空")
            if total_bytes > 0 and transferred != total_bytes:
                raise RuntimeError(f"下载未完整结束（已收 {transferred}/{total_bytes} 字节）")
            return (transferred, total_bytes)

    def download_update_async(self, preferred_kind: Optional[str] = None) -> None:
        if self.get_state().status == "downloading":
            return
        threading.Thread(
            target=self.download_update_sync,
            args=(preferred_kind,),
            daemon=True,
        ).start()

    def download_update_sync(self, preferred_kind: Optional[str] = None) -> UpdateState:
        release = self.get_state().release
        if release is None:
            return self._set_state(status="error", error="请先检查更新后再执行下载。", silent=False)

        if preferred_kind == "installer":
            asset = release.installer_asset or release.recommended_asset
        elif preferred_kind == "portable":
            asset = release.portable_asset or release.recommended_asset
        else:
            asset = release.recommended_asset

        if asset is None:
            return self._set_state(
                status="error",
                error="该版本暂未提供适用于 Windows 的安装包，请前往 Releases 页面手动下载。",
                silent=False,
            )

        cached = self._try_reuse_cached_asset(asset)
        if cached is not None:
            return self._set_state(status="downloaded", download=cached, error=None, silent=False)

        self._cancel_event.clear()
        safe_name = Path(asset.name).name
        dest_path = get_updates_dir() / safe_name
        part_path = dest_path.with_name(f"{safe_name}.part")

        self._set_state(
            status="downloading",
            error=None,
            silent=False,
            download=UpdateDownloadInfo(
                file_name=safe_name,
                file_path=str(dest_path),
                kind=asset.kind,
                transferred_bytes=0,
                total_bytes=asset.size,
                percent=0,
                bytes_per_second=0,
                route_label="正在自动测速优选最快节点...",
            ),
        )

        try:
            routes = self._build_ordered_routes(
                asset.download_url, release.mirrors, self._get_mirror_url()
            )
            if self._cancel_event.is_set():
                part_path.unlink(missing_ok=True)
                _remove_empty_dir(part_path.parent)
                return self._set_state(status="available", download=None, error=None)

            last_err: Exception = RuntimeError("所有下载节点均不可用")
            succeeded_route: Optional[_DownloadRoute] = None
            final_transferred = 0
            verified_sha = False

            for route in routes:
                if self._cancel_event.is_set():
                    break
                try:
                    transferred, total_b = self._stream_from_route(
                        route, asset, safe_name, dest_path, part_path
                    )
                    final_transferred = transferred
                    if asset.sha256:
                        self._set_state(
                            download=UpdateDownloadInfo(
                                file_name=safe_name,
                                file_path=str(dest_path),
                                kind=asset.kind,
                                transferred_bytes=final_transferred,
                                total_bytes=total_b or final_transferred,
                                percent=99,
                                bytes_per_second=0,
                                route_label=f"{route.label} · 正在校验 SHA-256...",
                            )
                        )
                        actual_sha = compute_file_sha256(part_path)
                        if actual_sha != asset.sha256:
                            part_path.unlink(missing_ok=True)
                            raise RuntimeError(
                                f"安装包 SHA-256 完整性校验未通过（节点：{route.label}），已拦截并尝试其他节点。"
                            )
                        verified_sha = True
                    succeeded_route = route
                    break
                except Exception as exc:
                    last_err = exc
                    if self._cancel_event.is_set():
                        break

            if self._cancel_event.is_set():
                part_path.unlink(missing_ok=True)
                _remove_empty_dir(part_path.parent)
                return self._set_state(status="available", download=None, error=None)

            if succeeded_route is None:
                raise last_err

            os.replace(part_path, dest_path)
            _cleanup_old_update_files(safe_name)

            return self._set_state(
                status="downloaded",
                error=None,
                download=UpdateDownloadInfo(
                    file_name=safe_name,
                    file_path=str(dest_path),
                    kind=asset.kind,
                    transferred_bytes=final_transferred,
                    total_bytes=final_transferred,
                    percent=100,
                    bytes_per_second=0,
                    route_label=succeeded_route.label,
                    verified_sha256=verified_sha,
                ),
            )
        except Exception as exc:
            if self._cancel_event.is_set():
                part_path.unlink(missing_ok=True)
                _remove_empty_dir(part_path.parent)
                return self._set_state(status="available", download=None, error=None)
            return self._set_state(
                status="error",
                download=None,
                error=_format_network_error(exc),
            )

    def cleanup_obsolete_cache(self) -> Tuple[int, int, int]:
        if self.get_state().status == "downloading":
            return (0, 0, 0)
        return cleanup_obsolete_update_files(APP_VERSION)

    def clear_update_cache(self) -> Tuple[int, int, int]:
        if self.get_state().status == "downloading":
            return (0, 0, 0)
        deleted, freed, failed = clear_all_update_cache()
        cur = self.get_state()
        if (
            cur.status == "downloaded"
            and cur.download is not None
            and not Path(cur.download.file_path).is_file()
        ):
            self._set_state(
                status="available" if cur.release is not None else "idle",
                download=None,
                error=None,
            )
        return (deleted, freed, failed)

    def cancel_download(self) -> None:
        self._cancel_event.set()
        cur = self.get_state()
        if cur.status == "downloading":
            self._set_state(
                status="available" if cur.release is not None else "idle",
                download=None,
                error=None,
            )

    def can_auto_apply_portable(self) -> bool:
        return bool(
            getattr(sys, "frozen", False)
            and self.get_state().install_type == "portable"
            and is_dir_writable(get_app_dir())
        )

    def install_downloaded_update(self, reveal_only: bool = False) -> Tuple[bool, str, str]:
        state = self.get_state()
        dl = state.download
        if state.status != "downloaded" or dl is None or not Path(dl.file_path).is_file():
            return (False, "error", "更新文件不存在或尚未下载完成，请重新下载。")

        file_path = dl.file_path
        if dl.kind == "installer":
            try:
                if sys.platform == "win32":
                    os.startfile(file_path)  # type: ignore[attr-defined]
                else:
                    subprocess.Popen([file_path])
                return (True, "launched-installer", file_path)
            except OSError as exc:
                return (False, "error", f"无法启动安装程序：{exc}")

        if dl.kind == "portable" and not reveal_only and self.can_auto_apply_portable():
            ok, msg = install_portable_zip_self_update(Path(file_path), get_app_dir())
            if ok:
                return (True, "launched-portable-updater", file_path)
            return (False, "error", msg)

        try:
            if sys.platform == "win32":
                subprocess.Popen(["explorer", f"/select,{file_path}"])
            return (True, "revealed-portable", file_path)
        except OSError as exc:
            return (False, "error", f"无法打开更新包目录：{exc}")
