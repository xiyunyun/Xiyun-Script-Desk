# Changelog

All notable changes to **XiyunScriptDesk（熙云剧本台）** will be documented in this file.

## [1.9.5] - 2026-12-31

### Changed
- **Compact Cover-Led Project Manager Cards**: Redesigned left-pane cards in Project Manager (`Ctrl+O`) from tall 3-line text blocks into sleek ~75px cover cards featuring a `48×48` rounded representative cover thumbnail (first valid reference image, or deterministic Morandi-colored title initial fallback), single-line dynamically elided title with active/pin badges and timestamp, optional user-defined one-line summary, and concise stats (including image count). Almost twice as many projects fit on screen with zero visual clutter.
- **Auto-Scroll Active Project & Crisp Scaled Typography**: Project Manager now automatically scrolls the active/selected project card into view on load/refresh, slightly widens the right detail inspector, and rounds Project Manager QSS font sizes to exact integer pixels (`px`) to eliminate fractional-scale glyph softness on Windows.

### Added
- **Project Pinning & Optional One-Line Summary**: Added backward-compatible `pinned` and `description` fields to `ScriptProject` (preserved on Duplicate Project with `pinned=False`). Pin/unpin projects via the right-click card menu or the **Pin** button in the detail header (pinned items stay grouped at the top across all sort modes), and edit an optional one-line summary inline under the detail title with instant Enter/blur save and live search support. Updating pin/summary metadata preserves `updated_at`.
- **Clean Preview Text Extraction**: Unified summary generation between `list_projects()` and `build_project_summary()` and added `clean_preview_text()` to strip Markdown markers (`` ` ``, `**`, `*`) and technical production bracket/parenthetical notes (e.g., reference tags, shot directories, motion-transfer status, audio reference suffixes) while keeping ordinary dialogue/performance parentheses intact. Applied the same cleaner to the right-side Scene Outline titles and opening snippets.

### Fixed
- **Clipped Text in Project Manager Cards & Scene Outlines**: Removed hardcoded `setMaximumHeight` caps on card snippets and right-pane scene excerpts (which sliced the bottom half of lines at `ui_scale > 1.0`) and replaced them with dynamic width-aware `_ElidedLabel` single-line ellipsis with full-text tooltips.

## [1.9.4] - 2026-12-30

### Added
- **Asset Category Tags (Built-in Characters / Scenes + Custom Tags)**: Added `category` on `CharacterAsset` (backward-compatible default `"character"`) and `asset_categories` on `ScriptProject` (persisted in `script.json` and preserved on Duplicate Project, with full 1-step `Ctrl+Z` Undo):
  - **Left Asset Sidebar**: Added a wrapping category filter bar (`All` / `Characters` / `Scenes` / custom tags + `+` create button), custom tag right-click Rename/Delete (safely reassigning items to `Characters` without deleting files), drag-card-onto-tag recategorization, card right-click **Move to Category ›** submenu (with **+ New Category & Move…**), color-coded category badges in `All` view, and smart default category assignment when importing/pasting/dropping images into a selected category tab.
- **Upgraded `@` Mention Popup with Built-in Search & Category Tabs**: Added an inline search box (`Search name or alias…`) and wrapping category filter chips (`All / Characters / Scenes / Custom`) inside `CharacterMentionPopup` while retaining `WA_ShowWithoutActivating` so both zero-click `@keyword` typing and mouse search/filtering work seamlessly (`↑/↓/Enter/Tab/Esc` supported; empty dialogue line start automatically filters to `Characters` only).
- **Category-Aware Pickers Across the App**: Added a compact category filter dropdown to the top quick-asset strip (`_AssetStrip`), prioritized `Characters` for Composition Desk actor binding and `Scenes` for Reference Backdrop (nesting other categories cleanly into submenus), grouped AI Assistant reference image candidates by category, and labeled non-character items in Find & Replace Character Mode.

### Improved
- **Character-Only Dialogue Speakers**: Restricted dialogue block speaker dropdowns (`BlockCard._show_character_picker`), default speakers, and auto-alternating speaker rotation (`EditorCanvas._pick_next_dialogue_character`) strictly to the `Characters` category so scene/background/prop assets never pollute dialogue lists (legacy non-character assignments stay safely visible under a divider with a `[Category]` tag).

### Fixed
- **Text Selection Stacking Across Blocks**: Fixed `Ctrl+A` and drag-select highlights lingering and accumulating across multiple blocks when moving between lines or copying dialogue by clearing cursor selections in `AutoTextEdit.focusOutEvent` (excluding `PopupFocusReason`/`MenuBarFocusReason` so right-click Copy keeps working), `BlockCard` `QLineEdit` focus-out, `EditorCanvas.set_active_block()`, and `clear_editing_focus()`.

## [1.9.3] - 2026-12-29

### Added
- **Standalone Master-Detail Project Manager Window (`Ctrl+O`)**: Replaced the narrow project switcher dropdown with a dedicated resizable frameless dialog (`ui/widgets/project_manager_dialog.py`) featuring frosted-glass backdrop focus, top count badge + **Import** / **+ New** actions, and a left-right split layout:
  - **Left Library Pane**: Real-time multi-token search (`Ctrl+F`) across titles, scenes, snippets, and cast/asset names; 6 sort modes (Recently Edited, Oldest Edited, Name A→Z, Most Scenes, Most Content, Most Images); 5 script-specific filter chips (All, Last 7 Days, With Images, With 3D, With Dialogue); and clearly elevated independent project cards with active badges, timestamps, thumbnail strips, semantic counts, keyboard navigation (`↑/↓`/`Enter`), double-click open, and right-click menus.
  - **Right Detail Inspector Pane**: Live project statistics (`Scenes`, `Dialogue`, `Shots / 3D`, `Est. Duration`, plus block/word/asset breakdown), a clickable **Reference Images & Cast Gallery** with deduplicated per-asset reference counts (clicking opens the full-resolution lightbox with `←/→` browsing), a structured **Scene Outline** (`S01`, `S02`… with block/shot/duration counts and opening snippets), **Open Folder**, and a pinned action bar (**History**, **Duplicate**, **Rename**, **Delete**, **Open Script**).
- **Composition Desk Reference Backdrop Overlay & Clean Mode**: Bind any sidebar reference image behind the 3D studio viewfinder with an adjustable opacity slider (`10%–100%`, LRU-cached, preserved on preset apply, never leaked into AI prompts), and toggle **Clean Image** (`纯净图`) in both the Composition Desk and `CompositionPreviewDialog` to hide floor grids, guides, selection rings, floating labels, and HUD bars for clean AI img2img / ControlNet copy (`Ctrl+Shift+C`) and PNG export.
- **Cinematography Quick Actions & Live Camera Motion Preview**: Added 4 one-click camera angle presets (`Eye Level / Low Angle / High Angle / Dutch`), 180°-axis-safe **Reverse Shot**, **Horizontal Mirror**, actor smart facing (**Face Camera** / **Face Other**), and real-time `▶ Motion` (`Space`) animation previewing all 8 camera motions simultaneously on the 3D viewfinder and top-down blocking map without mutating saved specs.
- **Expanded 3D Stage Limits, New Studio Props & Shortcuts**: Raised stage limits to **6 actors** and **8 props**, added 3 new 3D clay props (**Sofa**, **Railing**, **Stairs**) with matching 2D blocking map footprints, and added `Shift+D` duplicate and `Delete`/`Backspace` remove shortcuts (plus inspector Duplicate buttons) for selected stage entities.

### Improved
- **Top-Down Blocking Map Cinema Overlays**: Added a dashed amber **180° Action Line** between the first two actors, a live camera-to-target metric distance badge (`2.4m`), and off-screen FOV dimming with dashed amber rings for actors outside the camera frustum.
- **Composition Desk Props & Actors Panel Layout**: Redesigned the Props and Actors tabs to visually separate the dashed **Add Stage Prop** creation palette from the solid **Props on Stage** / **Stage Actors** cards, switching placed items to clean 3-column wrapping grids with color dots and live capacity counters so labels (`P1 墙面`, `P5 台阶`, `B2 林雾`) never truncate.

### Fixed
- **Composition Desk Expanded Section Header Hover Radius**: Added dynamic `expanded` state styling to `QPushButton#CompSectionHeader` so expanded collapsible headers render flush square bottom corners against the horizontal divider on hover instead of showing rounded corner gaps.

## [1.9.2] - 2026-12-28

### Added
- **Original Asset Image Lightbox Preview & Sidebar Hint**: Added `ui/widgets/asset_image_preview_dialog.py` so double-clicking any character/reference card in the left sidebar (or selecting **View Original Image** from its context menu) opens the preserved full-resolution original image in a frameless frosted-glass lightbox supporting cursor-anchored wheel zoom, drag panning, double-click Fit/100% toggle, subtle transparency checkerboard for alpha PNGs, `← / →` flipping across all assets, one-click **Copy Image** (`Ctrl+C`), **Edit Avatar**, and **Open Folder**. Added a subtle usage hint line (`双击查看原图 · 右键更多功能`) above the sidebar asset list.
- **Sidebar Clipboard Workflows, Live Filter & Reference Lookup**:
  - **Copy Original Image**: Added **Copy Original Image** to asset card context menus (copies both full-res bitmap and local file URL for pasting directly into web AI tools, editors, or Explorer).
  - **Paste Clipboard Image (`Ctrl+Shift+V`)**: Added global `Ctrl+Shift+V`, sidebar `Ctrl+V`, a compact header paste button, and empty-area right-click paste to import copied image files or screenshots directly into the asset library (with quick naming dialog and Undo support).
  - **Live Asset Filter**: Added an inline search box above the sidebar list to filter characters/assets by name or alias in real time (`Esc` to clear, shows `shown/total` count).
  - **Find All References**: Added **Find All References** to asset card context menus, opening the Find bar directly in Character Mode for that asset.
- **Script Block & Composition Desk Productivity Shortcuts**:
  - **Duplicate Block (`Ctrl+D`)**: Deep-copies the active block (including 3D `composition_spec` and `duration_sec`) right below with single-step Undo, also available in the block context menu.
  - **Move Block (`Alt+↑ / ↓`)**: Reorders the active block up or down cleanly (while preserving `Ctrl+Shift+↑/↓` compatibility).
  - **Copy Composition Image (`Ctrl+Shift+C`)**: Added a one-click **Copy Image** button (1280px High-DPI PNG to clipboard) in both the Composition Desk header (`Ctrl+Shift+C`) and `CompositionPreviewDialog` (`Ctrl+C`).
  - **Updated Bottom Status Bar Hints**: Synced main window and Composition Desk bottom shortcut hint strips (plus full hover tooltip) across `zh` / `en` / `ja` to reflect all new shortcuts.

### Fixed
- **Character Reference Search Deduplication & Highlights**: Fixed Character Mode search double-counting camera blocks that referenced the same character in both inline `@` pills and 3D `composition_spec` (pure 3D-only bindings are still found, and Replace/Replace All still syncs 3D actors cleanly). Added visible amber highlights for matched dialogue speaker badges and 3D composition thumbnails.

## [1.9.1] - 2026-12-27

### Added
- **Top-Down Blocking Map Preview Zoom & Pan**: Added a `50%–400%` preview scale slider and one-click `100%` reset button beneath the Composition Desk top-down blocking map (persisted as `comp_desk_blocking_zoom` in `app_config.json`), along with cursor-centered wheel zoom, empty-space left-drag / middle-drag panning, double-click reset, adaptive `0.5m` sub-grid at close zoom, and dynamic metric scale bar (`0.5m / 1m / 2m / 5m`) so crowded multi-actor/prop layouts stay spacious and readable.
- **Single-Instance Guard & Existing-Window Wake-Up**: Added `core/single_instance.py` using native Win32 Kernel Mutex + Named Pipe IPC (zero `QtNetwork` dependency, automatic OS cleanup on crash) scoped by runtime mode (`prod` vs `dev`) and resolved storage directory. Launching the app while already running restores and focuses the existing window (including from system tray or minimized state) to prevent save corruption, while allowing packaged builds and local source test runs to coexist cleanly.

### Fixed
- **Composition Desk Keyboard Shortcuts & Focus**: Fixed a missing `QLineEdit` import in `ui/composition_desk.py` that caused `G / R / S / F / Esc / 1 / 2 / 3 / ← / →` and `Ctrl+Z / Ctrl+Y` shortcuts to fail silently. Also enabled `ClickFocus` on the 3D viewfinder and top-down blocking map, prevented the guides checkbox and inspector scroll area from stealing arrow/space keys, and added numpad `1 / 2 / 3` support.

## [1.9.0] - 2026-12-27

### Added
- **Portable ZIP One-Click Auto-Upgrade**: Writable Windows portable installs now support seamless quit-and-auto-upgrade via a Zip-Slip-checked UTF-8 BOM PowerShell 5.1 script that safely replaces `_internal/` (with rollback on error) and program files while strictly preserving `ScriptData/`, `app_config.json`, and `updates/`, cleans up the ZIP/empty folder/script, and relaunches automatically.
- **Storyboard Batch PNG Sequence & CSV Export**: Added **Export PNG Seq** (1280px frames named like `S01-01_近景_推镜.png`, with placeholders for non-3D shots) and **Export CSV** (atomic UTF-8 BOM 13-column production sheet with scene/shot codes, shot size, focal length, motion, lighting, duration, cast, descriptions, notes, and frame filename) to `StoryboardDialog`, respecting scene filters with **Open Folder**.
- **Custom Stage & Camera Presets**: Added `core/composition_presets.py` and a collapsible **Saved Stage Presets** section in the Composition Desk (stored atomically in `<storage_root>/comp_presets.json`). Saving strips `character_id` for cross-project reuse; applying preserves current cast slots and integrates with Undo/Redo. Supports Save, Apply, Overwrite, Rename, and Delete.
- **3D AI Framing Feedback Loop & Diagnostics**: Added NDC projection diagnostics to `analyze_shot_metrics()` detecting `offscreen`, `fg_offscreen`, `head_clipped` (with `y=...%`), `too_close`, and `shoulder_clipped` warnings (zero false positives across all 10 built-in templates). Warnings are automatically appended to `<!-- 3D构图[...] -->` mirror comments for AI self-checking and shown inline in the Composition Desk summary bar.
- **Physical & Optical Benchmarks in `AGENTS.md`**: Added exact measured mannequin heights across all 6 poses, true cropped cinema sensor formulas (`16:9` uses `sw=36mm, sh=20.25mm`), 4 safe shot-size/distance recommendations, explicit `forward = (sin(yaw), 0, cos(yaw))` & reverse-shot mirror guidance, `props.y` floor-base clarification, `scale` guidance, and a verified `over_shoulder` JSON reference.

### Improved
- **Long-Script Rendering & Scrolling Performance**: Implemented lazy mounting and deferred reflow/filter updates for collapsed scenes in `EditorCanvas` / `_SceneGroupCard`, plus an O(1) environment-key cache fast path and viewport-prioritized budgeted thumbnail scheduler (3 renders/tick) in `CompositionThumbWidget`.
- **Widened Character Scale Range (`0.50–1.35`)**: Expanded `actors.scale` clamping across normalization, AI parsing, the Composition Desk scrub field, and `S` modal scaling (from `0.75–1.20` to `0.50–1.35`) to accurately represent chibi/child/tall height differences without misusing `actor.y`.
- **Modular Composition Desk Architecture**: Split `ui/composition_desk.py` from 3,782 lines down to ~2,480 lines by extracting `composition_desk_widgets.py`, `composition_viewfinder.py`, and `composition_inspector.py` while keeping backward-compatible re-exports.

## [1.8.0] - 2026-12-26

### Added
- **Blender-Style 3D Composition Desk Workflow**: Unified the UI to a Blender Z-Up coordinate system (`X` red left/right, `Y` green depth, `Z` blue height, with transparent Y-up legacy compatibility, 3-axis floor markers, and vertical drop lines), replaced the static mode toggle with a dynamic `#CompModeBadge` (`View / Move / Rotate / Scale`), and added Blender modal shortcuts (`G` XY-plane grab with `X/Y/Z` axis lock, `Shift+axis` plane lock, viewport-spanning colored guide lines, `R` rotate, `S` scale, `F` focus, direct numeric input, `Shift` precision, `Ctrl` snap, LMB/`Enter` confirm, RMB/`Esc` cancel).
- **Collapsible Inspector Sections & 6 Physical Shot-Size Pills**: Upgraded the Composition Desk right inspector to Blender-style collapsible cards with live summary badges (defaulting to only Framing Templates expanded, with expansion state persisted to `comp_desk_sections`), added 6 quick physical shot-size pills (`远景/全身/七分/半身/近景/特写`) under the Camera tab, and appended read-only `<!-- 3D构图[...] -->` physical framing summary comments in `script.xiyun.md`.
- **Automatic & Manual Update Cache Cleanup**: Automatically cleans up current/older downloaded installers, ZIPs, and stale (>24h) `.part` files on startup (with Windows file-lock retry if Inno Setup is still closing) and when up-to-date, removes empty `updates/` directories, avoids creating empty folders during checks, and adds a live cache status row with a one-click **Clear Cache** button in **Settings → Software Updates** (`zh` / `en` / `ja` + light/dark).

### Improved
- **~50% Package Size Slimming**: Switched `build_exe.bat` to a maintained, git-tracked `XiyunScriptDesk.spec` (`!XiyunScriptDesk.spec` in `.gitignore`) with `upx=False` and deterministic pruning of unused Qt binaries/plugins/translations (`opengl32sw.dll`, `QtQuick`/`QtQml`/`QtPdf`/`QtNetwork`/`QtVirtualKeyboard`, 97 unused `.qm` locales, niche platform & imageformat plugins) plus unused Pillow AVIF/helper extensions—cutting portable and installer sizes nearly in half with zero feature loss.
- **Stable Bottom Preview Bar**: Redesigned the bottom AI spatial preview and shortcut status bar in the Composition Desk into a fixed-height 3-line elided layout with zero vertical jitter during live drags and modal transforms.

## [1.7.0] - 2026-12-26

### Added
- **Composition Desk Shot Navigation, Inherit Stage & Shortcuts**: Added `‹ 2/6 ›` shot-to-shot navigation (`←` / `→`, `[` / `]`), **Inherit Previous Stage** (`沿用上镜布景`, copying actors, props, environment & lighting while preserving current camera), a Blender-style bottom-left shortcut status bar (`#CompDeskStatusBar`), and single-key shortcuts (`1` / `2` / `3` tabs, `F` aim actor, `R` reset view, `G` toggle move mode, `Esc` deselect / exit move mode).
- **8 Camera Motions & 6 Studio Key Lightings**: Added `static`, `dolly_in`, `dolly_out`, `truck_left`, `truck_right`, `tilt_up`, `tilt_down`, and `orbit` camera motions plus `front`, `left_key`, `right_key`, `top`, `backlight` (with rim highlight), and `low_key` studio lighting profiles with live 3D shading, top-right HUD badge, top-down blocking map motion arrows, and compact `[构图台]` / AI summary output.
- **Storyboard Overview & PNG Sheet Export (`分镜表`)**: Added frameless `StoryboardDialog` with scene filtering, 3/4 column layout toggle, optional caption display, direct `3D 构图` jump, frosted-glass backdrop blur, and 2400px multi-column storyboard PNG sheet export with **Open Folder**.
- **Shot Duration Planning (`duration_sec`)**: Added duration pills on `camera` / `composition` cards, a `ScrubNumberField` inside the Composition Desk (covered by internal Undo/Redo), scene header and bottom status bar total durations, and lossless `.xiyun.md` round-trip serialization.
- **Character Sidebar Drag-and-Drop Reordering**: Drag character cards to reorder the cast list (preserving external Explorer image-file drop) with single-step `Ctrl+Z` undo.

### Improved
- **`View / Move` Dual Mode & Selection Clarity in Composition Desk**: Default Left-drag orbits the camera even when starting over an actor or prop (preventing accidental model drags); pure click selects; `Alt+Left-drag` or `G` moves entities on the floor. Clicking empty space in either the 3D viewfinder or top-down blocking map—or pressing `Esc`—clears the selection highlight cleanly and preserves empty selection across Undo/Redo. Added a Blender-style 3D amber silhouette outline and a top-left Selection / Bound Character Card HUD.
- **Locked Frame Coupling & Preview Backdrop Blur**: Expanded Composition Desk stays locked 1:1 to `MainWindow` and dragging its title bar moves `MainWindow` and the desk together (auto-restoring a maximized `MainWindow` while remaining flush); compact mode tracks `MainWindow` moves and stays clamped inside its boundary. Added frosted-glass backdrop blur behind `CompositionPreviewDialog` with seamless handoff to `CompositionDeskWindow`.

## [1.6.0] - 2026-12-25

### Added
- **Soft-3D Clay-Studio Composition Desk (`version: 2`)**: Rebuilt the standalone Composition Desk into a pure-Python + `QPainter` 3D clay studio (zero Qt3D/OpenGL/new dependencies) with an interactive **Top-Down Blocking Map**, 1–4 articulated mannequins, simple studio props (`doorway`, `window`, `pillar`, `wall`, `table`, `chair`, `block`), and 10 physically calibrated framing templates (`~5 ms` per 1280×720 render). Legacy `version: 1` specs upgrade losslessly on open.
- **Blender-Style Orthogonal Camera Controls & `ScrubNumberField`**: Separated pure camera translation `(X, Y, Z)` from pure in-place rotation `(Pitch, Yaw, Roll)`, added `ScrubNumberField` pills (drag to scrub, single-click to type exact values, right-click to reset, `Shift` precision, `Ctrl` snap), direct 3D floor dragging of actors/props, and collision-free actor/prop spawning.
- **6 Base Postures × 20 Articulated Sub-Poses × 8 Expressions**: Added articulated 3D joint kinematics across `standing`, `walking`, `sitting`, `crouching`, `leaning`, and `lying` (including arms crossed, hands on hips, reaching out, touch hair, running, look-back, desk lean, legs crossed, hug knees, crouch inspect, one-knee kneel, low hide, wall/railing lean, supine, side curl, elbow prop) plus 8 expressions (`eyes_closed` renders a subtle recessed closed-eye line). Redesigned the `Actors` tab into cohesive rounded-capsule groups (no dropdown menus) with a `4×2` expression capsule grid.
- **Composition Desk Undo/Redo & Expand-to-Main-Window Toggle**: Added internal header **Undo / Redo** buttons (`Ctrl+Z` / `Ctrl+Y` / `Ctrl+Shift+Z`) with coalesced gesture/wheel/typing history covering **Reset View** and all discrete edits (up to 60 steps), plus an **Expand / Restore** button (and header double-click) that resizes the desk to match the parent MainWindow geometry and persists `comp_desk_expanded` in `app_config.json`.

### Changed
- **Upgraded 3D Spatial AI Summary & `[构图台]` Directive Schema**: `serialize_composition_for_ai()` and `[构图台]` JSON directives now emit focal length, camera height, angle, screen zone, distance, shot size, sub-pose (when non-default), and expression (when non-`calm`), synced across `AGENTS.md`, `script.xiyun.md`, and the built-in AI assistant.

## [1.5.0] - 2026-12-25

### Added
- **Script-Wide Find & Replace (`Ctrl+F` / `Ctrl+H`) with Character Swap**:
  - **Text Mode**: Searches both plain prose and inline mention capsules (e.g., `雾宁` or `@雾宁`) while never matching internal UUIDs; entering `@CharacterName` in Replace inserts a real avatar capsule.
  - **Character Mode**: Avatar-equipped dropdown pickers find and replace inline mention capsules, dialogue speakers, and Composition Desk slots (toggle `All uses` to limit to inline pills only). Auto-expands collapsed scenes and supports single-step `Ctrl+Z` undo for Replace All.
- **Shareable `.xiyun.md` Export & Import**: Export scripts in native XiyunScriptDesk format without leaking local `assets/` paths (preserving Morandi color keys, cast aliases, all 6 block types, `@Name` mentions, and `[构图台]` specs), and import them via the Project Switcher's new **Import** button.
- **Export Success "Open Folder" Button**: Added an **Open Folder** action directly beside **OK** after saving an export.
- **Project Rolling JSON Snapshots**: Automatically maintains up to 8 lightweight `backups/script_*.json` snapshots per project (min 180s interval + hash dedupe, forced `before_sync` / `before_restore` safety snapshots) with a frameless `ProjectBackupsDialog` accessible from the Project Switcher and Settings.
- **Viewable & Customizable Director Style Presets**: Added `default` / `anime` / `film` / `short_drama` / `custom` presets in **Settings → AI**, synced live to the built-in AI assistant, Web AI clipboard packs, and local `AGENTS.md`.
- **Offline External Mirror Diff Check**: Prompts on startup and project switch when `script.xiyun.md` was updated externally with semantic differences (`Import External Edits` / `Keep Local` / `Later`).

### Improved
- **Windows DPAPI API Key Encryption**: Encrypts saved API keys locally via `CryptProtectData` / `CryptUnprotectData` (`dpapi:...`, zero new dependencies) while keeping plaintext in memory and auto-migrating legacy plaintext configs on load.
- **Bounded LRU Caches & Modular Refactor**: Upgraded icon (`512`), avatar (`512` / base `128`), and module-level composition thumbnail (`256`) caches to `OrderedDict` LRU; split `ui/theme.py`, `ui/editor_canvas.py`, and `ui/ai_panel.py` into clean focused modules with backward-compatible re-exports; removed unused `core/demo.py` and duplicate SVG keys (`check`, `image`, `chevron_right`).

### Fixed
- **Transparent Dropdown Bug in Frameless Dialogs**: Replaced all native `QComboBox` widgets inside `ExportDialog`, `SettingsDialog`, and `SkillManagerDialog` with in-window `StyledDropdownButton` backed by screenshot-safe `PersistentMenu`.
- **About Changelog Default State, Logic & Lag**: Defaulted all version cards to collapsed, fixed the Expand/Collapse All button to check `any_expanded`, removed `unpolish()`/`polish()` churn via a 1px divider inside the collapsible body, and replaced CPU `QGraphicsDropShadowEffect` on `BaseStyledDialog` with a fast 5-layer rounded shadow (`~2.1 ms` collapse).

## [1.4.1] - 2026-12-24

### Added
- **Floating Scene Jump Card & Collapse/Expand All**: Upgraded the bottom-right floating navigation bar with a screenshot-safe Scene Jump directory (keyword filter shown when 5+ scenes exist, active scene highlight, collapsed badges, item counts, click to auto-expand & smooth scroll) and one-click Collapse All / Expand All buttons that stay accessible even when all scenes are collapsed.
- **Duplicate Script Project (Dual Mode)**: Added an inline Duplicate icon on every project card inside the Project Switcher opening `DuplicateProjectDialog` with customizable title and two modes: **Full Copy (Cast + All Script)** or **Cast / Assets Only (Blank Script)**, copying all referenced images and avatars into an independent readable folder.
- **In-App Development Changelog (`Settings → About`)**: Added a scrollable, multi-level card changelog directly beneath the Developer card covering every release from `v1.0.0` to `v1.4.1` in plain, jargon-free `zh` / `en` / `ja` prose, grouped by version/date and color-coded category sub-cards with individual and Expand/Collapse All toggles.

### Changed
- **Dynamic Auto-Sizing Scene Inputs**: Removed fixed width caps on scene location and time inputs so they grow dynamically with text (clamped proportionally on narrow windows), show full text on hover tooltips, and reset cursor position to the start on blur/init.

## [1.4.0] - 2026-12-23

### Added
- **Subscription AI / External Agent Bridge (Zero-MCP)**:
  - **Local Agent Live File Hot-Reload (`script.xiyun.md`)**: Every project now maintains a lossless AI- & human-readable mirror file (`script.xiyun.md`) alongside `script.json`, featuring a metadata header with character names/aliases and relative `assets/` paths, native 6-block syntax, 2-space multiline continuation (including blank lines), `@Name` inline references, and compact single-line `[构图台] {...}` directives. `QFileSystemWatcher` monitors both project directory and mirror file (surviving atomic `os.replace` on Windows) with 380ms debounce, SHA-256 self-write suppression, empty/malformed-file guards, live open Composition Desk syncing, stable block IDs, TopBar synced indicator, and single-step `Ctrl+Z` undo.
  - **Auto-Maintained `AGENTS.md` & Skills Directory Handoff**: Automatically writes `<storage_root>/AGENTS.md` documenting directory layout, live hot-reload rules, 6-block syntax, `[构图台]` JSON schema, and prompt rules. The **Copy Local Agent Handoff Prompt** action always includes absolute paths to `AGENTS.md`, `script.xiyun.md`, reference images, and the local `skills/` directory (plus concise list of available Skills even when none are pre-selected).
  - **Web / App Subscription AI Clipboard Bridge**: Added `#AIBridgeBtn` (`外接` / `Bridge` / `連携`) in the AI composer with a screenshot-safe `PersistentMenu` offering **Copy for Web AI (Script + Skill)** (bundles active scope, Skills, `#1 = <Picture 1>` upload order, rules, quotes, and draft), **Sync from Clipboard to Script…** (reuses `ScriptConvertDialog` with thumbnail preview & Replace/Insert modes), **Open Character Images Folder**, **Open Mirror Script Folder**, and a persisted **Live Mirror File Hot-Reload** toggle (`AppConfig.agent_mirror_hot_reload`, default ON).
  - **Pure `.txt` Prompt-Only Separation**: Strengthened `AGENTS.md`, local Agent handoff prompt, and Web AI prompt rules so generated `.txt` files / ```` ```prompt ```` blocks contain ONLY copy-ready prompt text (director notes, `<Picture N>` upload reminders, and commentary stay in chat). Single-prompt exports from the built-in AI panel now omit `### [01]` headers (`include_headers=False`).
- **Visual Composition Desk v3 Studio Inspector Redesign**: Replaced the cramped single vertical column with a pinned 4-tab inspector (`Framing | A Bg | B Subject | C Fg`) showing live layer fill status dots (`●`/`○`), `QStackedWidget` per-tab height sync, unified recessed segmented tracks (`#CompSegTrack`), spacious `2×5` template tiles, `2×4` color-dot visual preset tiles, and an inline `Foreground Ratio` slider on Tab `C` synced bidirectionally with Tab `Framing`.
- **Multi-State Scene Deletion Confirmation**: Deleting an empty scene deletes immediately; deleting a scene containing child blocks opens a frameless 3-way `StyledChoiceDialog` (**Delete Scene & All N Items** / **Delete Scene Header Only (Keep Items)** / **Cancel**), both undoable in one `Ctrl+Z` step. Automatically closes any open Composition Desk referencing a deleted block and renumbers remaining scenes.

### Changed
- **Camera Presets & Positive Scriptwriting Rhythm**: Moved `sfx` out of the dropdown preset list into `LEGACY_CAMERA_TAG_KEYS` (preserving 100% backward compatibility for older scripts) and added `pan` (`摇镜` / `Pan` / `パン`) and `tracking` (`跟镜` / `Tracking` / `トラッキング`). Moved sound/SFX slash-command keywords to Direction (`action`). Replaced rigid negative bans in AI scriptwriting guidance with positive structural strengths plus a 5-line silent mixed-rhythm example across `AGENTS.md`, Web AI packs, and the built-in API system prompt. Strict `zh` / `en` / `ja` parity at 630 keys each.
- **Lossless `[构图台]` Directive Serialization & CJK `@Name` Matching**: Added `serialize_composition_directive()` preserving `show_guides=False`, `fg_ratio=0`, explicit `"visual": "auto"`, and multi-character `extras`; improved `_restore_inline_refs()` to match CJK `@角色名` without requiring a trailing space.

### Fixed
- **Composition Desk Right-Edge Overflow & Scale-Down Leak**: Clamped `_inspector_host` strictly to viewport width, eliminated right-edge clipping at `1.0x` and `1.25x` UI scale, and added `_clear_layout_recursive()` to prevent nested `QHBoxLayout` badge leaks on `1.25x → 1.0x` scale-down.
- **Orphaned Composition Desk Startup Guard**: Added `hasattr(self, "_comp_desk")` guards in `_sync_comp_desk_btn()` and `mark_dirty()`.

## [1.3.0] - 2026-12-22

### Added
- **Visual Composition Desk (`构图台`)**: Pure-`QPainter` standalone window accessible from the TopBar (`构图台` button left of `纯台词`, highlighted on `camera`/`composition` rows), featuring **all 10 framing templates** in a `2×5` grid (`rule_of_thirds`, `center`, `symmetry`, `foreground_frame`, `over_shoulder`, `negative_space`, `low_angle`, `high_angle`, `pov`, `diagonal`), modular `A (Background) / B (Subject) / C (Foreground)` slots, **5 character shot framings** (`full_body`, `knees`, `half_body`, `bust`, `head_closeup`), **multi-character blocking** (`B1~B4` + over-the-shoulder foreground), **8 background + 8 foreground visual motifs**, clickable viewfinder anchors, conditional hover-zoom card thumbnails + click lightbox preview, 1280px PNG export, live dynamic saving (1 Undo step per session/block), and frosted-glass backdrop blur (`WindowBackdropOverlay`) with floating ambient elevation.
- **AI Script Editing Toggle & Native `[构图台]` Sync**: Added top-right persistent `编辑剧本` chip (`#AIScriptEditChip`, default OFF) that gates structured ```` ```script ```` rules and the conditional `转换到剧本中` action. Clicking it opens `ScriptConvertDialog` with Replace Scene / Replace Active / Insert Below modes, live mini `CompositionThumbWidget` previews (`AI 生成构图` vs `保留可视化构图`), and single-step `Ctrl+Z` undo. Added forgiving single/multi-line `[构图台] {...}` JSON parsing (with malformed-JSON rollback) so AI-generated scripts sync directly into the Visual Composition Desk while preserving existing visual specs.
- **User-Specified Ordered Reference Images (`参考图`)**: Replaced auto-attached images with an interactive screenshot-safe `_RefImagePickerOverlay` supporting `#1 / #2 / ...` explicit send order (`#1 = <Picture 1>`), `↑`/`↓` reordering, one-click `Add Scene Cast`, clean character rows (internal UUID filenames hidden), and numbered composer pills (`_RefImageTagPill`). Composition blueprints are **off by default** and explicitly marked schematic-only when manually selected so they never leak into `<Picture N>` / `retention_analysis`.
- **Left/Right Chat Layout, Sticky Copy, Hover Turn Delete & Selection Quote**: Refactored the AI chat feed into right-aligned hugged user bubbles and left-aligned `AI 助手` cards; added a viewport-pinned sticky floating `复制` button on long prompt cards; added hover-only per-turn paired Delete (removing the matched question & answer including stopped/errored turns) and one-click Quote; added drag-to-select floating `引用提问` button, composer `#AIQuotePreviewBar`, embedded bubble quote box (`#AIUserQuoteBox`), and backward-compatible `ChatMessage.quoted_text` / `image_labels`.
- **Expanded AI Preset Settings**: Added `context_length` (with client-side 85% token budget trimming and Ollama `options.num_ctx`), `max_tokens`, `top_p` (auto-skipped on reasoning models), `history_turns` (0–40), `timeout_sec` (15–600), and `system_prompt_extra`, plus sleek dark/light `QSpinBox` / `QDoubleSpinBox` styling (`NoButtons`).
- **Smart Floating Scroll Navigation**: Replaced static paired scroll buttons with context-aware vertical `_FloatingScrollNav` that auto-hides the redundant arrow at top/bottom.

### Fixed
- **AI Prompt No-Character-Name Rule**: Triple-enforced across system prompt, multimodal reference table, and built-in Skill templates so generated image/video prompts use objective appearance/pronouns + `<Picture N>` rather than custom character names; stripped stray `**` from prompt card titles.
- **Dropdown Submenu Lifecycle & Dead Zone**: Fixed fatal zombie submenu `RuntimeError` (`shiboken6.isValid()` + `_prune_dead_overlays()`), removed 280ms dead zone, widened pill hit targets, and moved `+ Skill` / `参考图` above the context bar.
- **Close Button Hover Reset & Backdrop Blur Click Handling**: Fixed white-on-white `×` icon residue on reused `CompositionDeskWindow` / `BaseStyledDialog` windows via `_sync_close_icon()`; prevented clicks on the frosted-glass backdrop from dismissing blur or clearing canvas selection.
- **Chinese Installer Display Name**: Saved `installer/XiyunScriptDesk.iss` as UTF-8 with BOM so Windows displays `熙云剧本台` cleanly during install/uninstall while preserving `AppId` for seamless upgrades.

## [1.2.0] - 2026-12-21

### Performance
- **Two-Tier Avatar Thumbnail Cache & Fast Path Normalization**: Added `_BASE_IMAGE_CACHE` (128-entry cap) with `QImageReader.setScaledSize()` so multi-size avatars (48/42/26/18/16px) decode 2K/4K images only once; replaced hot `Path.resolve()` calls in avatar painting and `StorageManager.resolve_asset_path()` / `list_projects()` with safe `os.path.normcase(os.path.normpath(...))` containment checks (cold character picker open `424.8 ms → 15.0 ms`).
- **Incremental Scene Group Updates & Targeted Card Refresh**: `_SceneGroupCard.set_collapsed()` now exits early when unchanged; `_sync_scene_groups()` reuses existing scene containers by `scene_block_id` and updates only changed child layouts (`add_block` `217.1 ms → 23.3 ms`); `set_block_character()` skips inline pill scans and skips full `apply_view_filters()` when no filter is active (`14.9 ms → 0.6 ms`).
- **Lightweight Popup Shadows & Native Hover Styling**: Removed CPU `QGraphicsDropShadowEffect` blurs from `PersistentMenu`, `ProjectSwitcherPopup`, and `_SessionHistoryOverlay` in favor of layered rounded-rect `_paint_soft_shadow()`; switched `_PersistentMenuItem` hover/keyboard highlights to direct `paintEvent` and `HoverIconButton` / `_SessionRow` / `EmotionAddBtn` to native QSS `:hover` without `unpolish/polish` (`5.5 → 2.3 ms/item`).
- **In-Place Sidebar Focus & Zero-`QGraphicsOpacityEffect` Dimming**: Added `CharacterSidebar.set_focused_character()` to toggle eye buttons in place without rebuilding the sidebar; moved `#BlockTextEdit` color/font rules into `ui/theme.py`, replaced `QGraphicsOpacityEffect` dimming with lightweight `[dimmed="true"]` QSS rules + `AvatarLabel.set_dimmed()`, and cached dialogue speaker style keys in `BlockCard.refresh_character_display()`.
- **Hidden-Gated & Debounced AI Preview, Lazy Project List & Debounced Saves/Stats**: Gated `ai_panel.refresh_context_preview()` behind visibility and 250ms debounce (`typing_1_keystroke` `8.0 → 0.3 ms`); replaced full-directory `list_projects()` scans on auto-save with in-memory `build_project_summary()` plus lazy refresh on opening the switcher (`flush_save` `39.6 → 7.5 ms`); debounced splitter config writes (300ms) and status bar stats (150ms).

### Fixed
- **Localized Qt Standard Context Menus**: Added `sync_qt_translator(app, lang)` in `core/i18n.py` and `main.py` to dynamically load/switch `qtbase_zh_CN.qm` and `qtbase_ja.qm` (unloading for `en`), eliminating mixed Chinese/English right-click menus on text inputs and standard dialogs.
- **Global Undo/Redo Routing in Context Menus**: Overrode `AutoTextEdit.contextMenuEvent` to enable and forward right-click Undo/Redo actions to the global 80-step history stack.

## [1.1.0] - 2026-12-21

### Added
- **AI Assistant & ComfyUI Prompt Workflow**: Pure stdlib + Pillow + PySide6 (zero new dependencies) collapsible right-side AI drawer (`Ctrl+Shift+A`), supporting DeepSeek (with collapsible R1 `reasoning_content` / `<think>` tags), custom OpenAI-compatible endpoints, and local Ollama / LM Studio runtimes.
- **Structured Context & Multimodal Cast Images**: Automatically serializes active scene / selected block / full script and optionally attaches resized uncropped character reference images (`data:image/jpeg;base64,...`) with `<图片N>` mapping table.
- **Local Pluggable Markdown Skills & Direct File Import**: `SkillManager` seeds 4 built-in `.md` templates in `ScriptData/skills/` with a frameless `SkillManagerDialog` for editing, creating, opening folder, restoring built-ins, multi-file `.md`/`.txt`/`.markdown` import (button, drag-and-drop, and `+ Skill` menu), naming skills strictly from the filename stem (reading YAML frontmatter `name` only for `SKILL.<ext>`).
- **ComfyUI Prompt Cards, TXT Export & Script Write-Back**: Renders interactive one-click copy prompt cards, atomic UTF-8 `.txt` prompt export, and structured AI-to-`ScriptBlock` insertion (restoring `@Name` to `[[ref:<id>]]` pills) as a single `Ctrl+Z` undo step.
- **Sixth Block Type — Composition (`composition`)**: Added emerald-teal Composition blocks with 10 starter framing presets (Rule of Thirds, Centered, Symmetrical, Over-the-Shoulder, Low Angle, High Angle, First-Person POV, Framed Foreground, Diagonal, Negative Space), available in both the sticky global bar and per-scene quick-add bar, `/composition` command popup, export, AI context serialization, and AI write-back parsing.
- **Integrated Camera & Composition Preset Pills**: Replaced plain `QComboBox` with cohesive editable `#CameraTagPill` / `#CompTagPill` capsules displaying a permanent dropdown arrow that opens screenshot-safe `PersistentMenu` presets.
- **AI Assistant UX Polish**: Minimal empty state (fixing stale cards when switching projects), mid-sentence `@` / `＠` Skill trigger (including IME input) with `↑`/`↓`/`Enter` navigation, Skill menu anchored cleanly above the composer box, and single-pick auto-close.
- **System Auto Language/Theme & Japanese (`ja`)**: Added full 437-key Japanese translation (`zh` / `en` / `ja` parity), OS language auto-detection, OS light/dark theme auto-detection (`AppsUseLightTheme` + Qt `colorSchemeChanged`), moved language/theme controls into Settings to free TopBar space, and added `Yu Gothic UI` font fallback.
- **Settings AI API & About Tabs**: Added AI API preset tab (multi-preset management, key show/hide toggle, vision capability flag, temperature control, live connection test) and About tab featuring app intro, bundled author avatar, and one-click Bilibili / GitHub links.
- **Close to System Tray**: Added `close_to_tray` (enabled by default, toggleable in Settings) with `QSystemTrayIcon` click/double-click restore, right-click Show/Quit menu, one-time tray notice, and safe exit handling for updater installs and OS shutdown.
- **Sticky Top Add Bar & Smooth Scrolling**: Moved the block creation bar beneath the top asset strip inside a pinned header (`#EditorStickyHeader`) with Back-to-Top / Jump-to-Bottom buttons and smooth cubic scroll animations when appending blocks.
- **Toggle-to-Close & Screenshot-Safe Menus**: Replaced native popup menus (`QMenu` / `Qt.WindowType.Popup` / AI profile combo) with in-window `PersistentOverlay` / `PersistentMenu` widgets that toggle closed on a second anchor click and remain visible during external screenshot capture (`Ctrl+Alt+A`).
- **Free Locked AI Panel Width, Live Markdown & Session History**: Removed AI drawer max-width cap and fixed sticky-header minimum-width & pre-show `isVisible()` splitter clamping so dragging persists freely and stays fixed during window resizes; added live styled-HTML Markdown rendering during SSE streaming (`core/ai_markdown.py`), unambiguous speaker/POV context + concise base prompt, and per-project persistent chat sessions (`core/ai_sessions.py`) with history switcher and delete confirmation.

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
