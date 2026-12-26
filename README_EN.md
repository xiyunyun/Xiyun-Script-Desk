<div align="center">

<img src="assets/app_icon.png" alt="XiyunScriptDesk Icon" width="88" height="88" />

# XiyunScriptDesk

Lightweight, offline-first native Windows desktop visual script & storyboard editor

[简体中文](README.md) | **English**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/UI-PySide6%20%2F%20Qt%206-41CD52?logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)](https://www.microsoft.com/windows)
[![License: MIT](https://img.shields.io/badge/License-MIT-F4B942.svg)](LICENSE)

</div>

---

**XiyunScriptDesk** is a native Windows desktop visual script editor built purely with **Python + PySide6** — zero Electron, zero WebView, and 100% offline-first.

Designed for short-drama, animation storyboard, game dialogue, and AI video script creators, it combines the calm clarity of plain-text writing with floating scene cards, visual character references, and portable local project folders.

## Screenshots

| Warm Paper Light | Soft Gray Dark |
| :---: | :---: |
| ![Light theme preview](docs/images/preview_light.png) | ![Dark theme preview](docs/images/preview_dark.png) |

## Key Features

- **Floating Scene Group Cards**: `S01 / S02 / S03` render as elevated rounded containers wrapping every subsequent block, with collapse/expand toggles, **one-click Collapse/Expand All**, a **floating Scene Jump directory with live search**, **auto-sizing location/time inputs**, item counts, empty-scene guidance, and **multi-state delete confirmation** (empty scenes delete immediately; non-empty scenes offer **Delete Scene & All Items** or **Delete Header Only**, both 1-step `Ctrl+Z` undoable) while keeping a flat underlying model for seamless cross-scene drag-and-drop.
- **Six Focused Block Types**:
  - **Text (`body`)**: Borderless prose flow for paragraphs or AI prompt notes.
  - **Dialogue (`dialogue`)**: Character color accent bar, rounded avatar, speaker pill, and a calm always-on mood icon (zero hover flicker; turns into a soft rounded capsule once filled).
  - **Direction (`action`)**: Muted panel for actions, environment, atmosphere, and supplementary descriptions.
  - **Camera (`camera`)**: Integrated blue camera tag pill with permanent dropdown arrow (Close-Up, Medium Close, Medium, Wide, Push In, Pull Out, Pan, Tracking, Transition) plus custom text; legacy `SFX` tags remain backward-compatible.
  - **Composition (`composition`)**: Integrated emerald-teal framing pill available in both the sticky global bar and per-scene quick-add bar (10 presets: Rule of Thirds, Centered, Symmetrical, Over-the-Shoulder, Low/High Angle, First-Person POV, Framed Foreground, Diagonal, Negative Space, plus custom text).
  - **Scene (`scene`)**: Auto-numbered `S01 / S02 / ...` headers with inline location and time fields.
- **Inline `[Avatar + Name]` Reference Pills & Top Asset Strip**: Type `@` / `＠` anywhere in a line, click `+` in the character sidebar, or click a thumbnail in the top asset strip to insert a crisp high-DPI reference pill. Stored as `[[ref:<id>]]` and resolved to `@Name` on export.
- **Social-Media-Style 1:1 Avatar Cropper**: Right-click any character to pan (with 3×3 rule-of-thirds grid while dragging), zoom (`1.0x–5.0x` via slider or mouse wheel), and preview the cropped avatar at `72×72`, `32×32`, and inline pill sizes. The full original image is preserved for future re-cropping.
- **Soft-3D Visual Composition Desk (`构图台`)**: Standalone floating window locked to the main window frame (**expanded mode drags MainWindow + desk together**; compact mode tracks and clamps inside parent bounds) with **internal coalesced Undo/Redo**, **`‹ / ›` shot navigation + Inherit Previous Stage**, Blender-style scrub pills & bottom shortcut bar. Built purely with Python + `QPainter` (zero Qt3D/OpenGL), featuring a **Top-Down Blocking Map**, **10 calibrated presets**, **8 camera motions + 6 studio key lightings**, **1–4 articulated mannequins + studio props**, **6 base postures × 20 sub-poses × 8 expressions**, **`View / Move` dual mode** (preventing accidental model drags; empty-space click / `Esc` deselects), **3D amber silhouette outline + top-left character card HUD**, frosted-glass preview dialog blur, 1280px PNG export, and 100% lossless `version: 1` compatibility.
- **Storyboard Sheet Export (`分镜表`), Shot Durations & Cast Reordering**: Export 2400px multi-column storyboard PNG sheets (scene filter, 3/4 columns, optional captions, direct `3D` jump), track per-shot durations with scene/total rollups (round-tripped in `.xiyun.md`), and drag-and-drop character cards in the sidebar to reorder cast.
- **Live Global UI Scale (`80%`–`160%`)**: Drag the status bar slider, use Settings, or press `Ctrl+=` / `Ctrl+-` / `Ctrl+0`. Fonts, icons, spacing, pills, and responsive breakpoints rescale live and persist in `app_config.json`.
- **Progressive Disclosure & Clean Reading Flow**: Row drag handles and right-hand action icons stay hidden until hovered or selected (retaining layout space with zero horizontal shift). Clicking blank canvas space or pressing `Esc` exits editing cleanly; adding from the bottom bar or scene quick-add bar inserts directly below the selected row.
- **True Win32 Frameless Title Bar**: Keeps native Windows Aero Snap, double-click maximize, 8-way edge resizing, taskbar-safe maximize, and Qt 6 `PassThrough` High-DPI sharpness.
- **Portable Offline Storage with Readable Folders**: Scripts and Copy-on-Import images live beside the executable inside `ScriptData/projects/<Project Title>/` (Windows-safe sanitization, `(2)` collision suffix, automatic migration from legacy `proj_xxx` IDs, **dual-mode Duplicate Script** for full copy or cast-only new blank scripts, and atomic `.tmp -> os.replace` writes).
- **Filtering, Undo/Redo, Live Multilingual UI & Tray**: Dialogue-only preview, character focus highlighting (including inline pills), **script-wide Find & Replace with Character Swap (`Ctrl+F` / `Ctrl+H`)**, live counts, 80-step global `Ctrl+Z/Y`, **rolling JSON snapshots (last 8)**, **DPAPI-encrypted local API keys**, **instant `zh`/`en`/`ja` switching with OS auto-detection**, **Light/Dark/System theme**, **close-to-system-tray by default**, a **built-in plain-language Changelog inside Settings → About**, and Markdown (`.md`) / Plain Text (`.txt`) / **shareable `.xiyun.md` export & import** (with Open Folder on save).
- **Cloud Auto-Updater**: Checks static `latest.json` across jsDelivr CDNs, built-in mirrors, and GitHub Raw (zero API rate limits, falls back to GitHub Releases API), probes fastest download routes concurrently, resumes downloads via HTTP Range (`.part`), verifies SHA-256 checksums, and supports custom mirrors plus one-click installer/portable switching.
- **Built-in AI Assistant & ComfyUI Prompt Workflow (Zero New Dependencies)**: Connects to DeepSeek (with collapsible R1 reasoning), OpenAI-compatible APIs, or local Ollama / LM Studio (configurable context length, max output, Top-P, history turns, timeout, and extra system note). Features **left/right conversational chat bubbles**, live styled Markdown streaming, **sticky floating Copy button** on long prompt cards, **hover-only paired turn delete**, **drag-to-select quote & reply**, and a **user-specified ordered reference image picker (`#1 = <Picture 1>`)** (composition blueprints stay off by default). Toggle **Edit Script** to emit structured script blocks & native `[构图台]` directives for in-place replacement with live thumbnail previews and 1-step `Ctrl+Z` undo.
- **Subscription AI / External Agent Bridge (Zero-MCP)**: Open the `Bridge` menu in the AI composer for **Local Agent Live File Hot-Reload** (auto-synced `script.xiyun.md` mirror + `AGENTS.md` + handoff prompt including `skills/` directory & available Skills, 0.5s live reload with 1-step `Ctrl+Z` undo) and **Web / App AI Clipboard Bridge** (1-click copy pack with script/Skill/reference order, clipboard sync back via `ScriptConvertDialog`, quick assets folder access, and strict pure `.txt` prompt-only separation).

## Keyboard Shortcuts

| Shortcut | Action |
| :--- | :--- |
| `@` / `＠` | Open inline character reference popup |
| `/` / `、` (line start) | Open block-type command switcher |
| `Enter` | Insert newline in text editors; confirm popup; blur single-line metadata fields |
| `Ctrl+Enter` | Insert a new block directly below |
| `Esc` | Dismiss popup, or exit edit mode and clear active selection |
| `Tab` / `Shift+Tab` | Cycle block type when the current block is empty |
| `Backspace` | Delete an empty block and move focus to the neighbor |
| `Ctrl+Shift+↑` / `↓` | Move the active block up or down (across scenes) |
| `Ctrl+Z` / `Ctrl+Y` / `Ctrl+Shift+Z` | Global Undo / Redo (up to 80 steps) |
| `Ctrl+S` | Save immediately to disk |
| `Ctrl+F` / `Ctrl+H` | Open script-wide Find / Replace bar (Text+Capsule & Character Swap modes) |
| `Ctrl+=` / `Ctrl+-` / `Ctrl+0` | Zoom UI in / out / reset to `100%` |
| `Ctrl+Shift+A` | Toggle right-side AI Assistant & ComfyUI prompt drawer |

## Getting Started

### Direct Download (Windows 64-bit, Recommended)

Grab the latest build from [GitHub Releases](https://github.com/xiyunyun/Xiyun-Script-Desk/releases/latest):

- **`XiyunScriptDesk-v1.8.0-win64-setup.exe`** (Installer): Per-user install without admin rights, adds Start Menu & Desktop shortcuts under `熙云剧本台`, clean uninstall that **preserves your `ScriptData/` scripts**.
- **`XiyunScriptDesk-v1.8.0-win64-portable.zip`** (Portable): Extract and run, zero registry writes, keeps all projects and config inside the folder.

### Requirements (From Source)
- Windows 10 / 11 (64-bit)
- Python 3.10+

### Run from Source

```powershell
git clone https://github.com/xiyunyun/Xiyun-Script-Desk.git
cd Xiyun-Script-Desk
pip install -r requirements.txt
python main.py
```

### Build Portable Windows EXE

```powershell
.\build_exe.bat
```

PyInstaller builds a lean `--onedir --windowed` bundle at `dist\XiyunScriptDesk\XiyunScriptDesk.exe` with unused Qt modules excluded, embeds the multi-resolution Windows icon, and notifies Explorer to refresh the icon cache.

## Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a PR, and see [CHANGELOG.md](CHANGELOG.md) for release notes.

## License

Licensed under the [MIT License](LICENSE).
