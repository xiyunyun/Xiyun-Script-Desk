# Changelog

All notable changes to **XiyunScriptDesk（熙云剧本台）** will be documented in this file.

## [1.0.0] - 2026-12-21

### Added
- **Cloud Auto-Updater**: Ported from `Xiyun_Library` into pure Python + PySide6 — static `latest.json` multi-source race (jsDelivr Fastly/CF + built-in mirrors + GitHub Raw, fallback to GitHub Releases API), concurrent `Range: bytes=0-0` route probing, `.part` HTTP Range resume, 16s stall timeout, strict SHA-256 verification, custom mirror support, non-blocking `UpdateDialog` with Markdown changelog, TopBar badge, Settings integration, and `scripts/generate_update_manifest.py` / root `latest.json`.
- **Native Windows Desktop Shell**: Pure Python + PySide6 (Qt 6 `PassThrough` High-DPI) with true Win32 frameless integrated title bar (`Aero Snap`, double-click maximize, 8-way edge resizing, taskbar-safe maximize).
- **Floating Scene Group Cards**: Elevated `S01 / S02 / ...` containers wrapping subsequent blocks with collapse/expand toggles, item counters, empty-scene guidance, and full cross-scene drag-and-drop support.
- **Five Block Types**: Text (`body`), Dialogue (`dialogue`), Direction (`action`, covering action/environment/atmosphere/narration), Camera (`camera` with bilingual presets & custom tags), and Scene (`scene`).
- **Inline Character References & Asset Strip**: `@` / `＠` trigger and top thumbnail bar insert crisp high-DPI `[avatar + name]` pills (`[[ref:<id>]]`), resolved to `@Name` on export and included in focus highlighting.
- **1:1 Avatar Crop Dialog**: Social-media-style drag-to-pan and zoom (`1.0x–5.0x`) cropper with 3×3 grid during drag, multi-size live previews, full original image preservation (`source_image_rel_path`), and Undo/Redo support.
- **Live Global UI Scale (`80%`–`160%`)**: Status bar slider, Settings slider, and `Ctrl+=` / `Ctrl+-` / `Ctrl+0` shortcuts with live font/QSS/icon rescaling and responsive breakpoint adjustment.
- **Readable Local Project Folders**: Projects save under `ScriptData/projects/<Project Title>/` with Windows-safe sanitization, `(2)` duplicate handling, rename synchronization, and automatic migration from legacy `proj_xxx` directories.
- **Editing Ergonomics**: Progressive hover/active disclosure for row controls, calm always-on minimalist mood icon (zero hover flicker), blank-canvas / `Esc` exit editing, smart insert-below active line from bottom bar and per-scene quick-add bar.
- **Filtering, History, i18n & Export**: Dialogue-only preview, character focus highlighting, 80-step global Undo/Redo with 800ms typing coalescing and deferred orphan cleanup, live Chinese/English switching, warm-paper light / soft-gray dark themes, and Markdown/Plain Text export.
- **Custom Brand Icon & Portable Build**: Multi-resolution Windows ICO (32-bit DIB 16–64px + PNG 128–256px) and 512×512 PNG icon with lean PyInstaller `--onedir --windowed` packaging script (`build_exe.bat`) and Explorer icon-cache refresh.
