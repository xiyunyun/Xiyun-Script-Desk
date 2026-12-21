"""Bilingual (zh / en) internationalization manager with live Qt signal updates."""

from __future__ import annotations

from typing import Dict

from PySide6.QtCore import QObject, Signal

CAMERA_TAG_KEYS = (
    "closeup",
    "medium_close",
    "medium",
    "wide",
    "push_in",
    "pull_out",
    "transition",
    "sfx",
)

TRANSLATIONS: Dict[str, Dict[str, str]] = {
    "zh": {
        # Window & Brand
        "app.window_title": "XiyunScriptDesk · 熙云剧本台 - {title}",
        "app.brand": "熙云剧本台",
        "app.default_project_title": "未命名剧本",
        "app.untitled": "未命名",
        # Top bar
        "topbar.toggle_sidebar": "侧栏",
        "topbar.toggle_sidebar_tip": "折叠 / 展开角色侧栏",
        "topbar.project_tip": "切换当前剧本",
        "topbar.new_project": "新建",
        "topbar.new_project_tip": "新建剧本",
        "topbar.saved": "已保存",
        "topbar.saving": "保存中...",
        "topbar.unsaved": "未保存",
        "topbar.save_failed": "保存失败",
        "topbar.dialogue_only": "纯台词",
        "topbar.dialogue_only_tip": "仅显示台词块（预览模式）",
        "topbar.auto_alternate": "轮换角色",
        "topbar.auto_alternate_tip": "按 Enter 新建台词时自动轮换上一对手戏角色",
        "topbar.theme_light": "浅色",
        "topbar.theme_dark": "深色",
        "topbar.theme_tip": "切换暖纸亮色 / 柔灰暗色主题",
        "topbar.lang_btn": "中 / EN",
        "topbar.lang_tip": "即时切换中英文界面",
        "topbar.settings": "设置",
        "topbar.settings_tip": "打开存档路径、语言与主题设置",
        "topbar.export": "导出",
        "topbar.export_tip": "导出剧本为 Markdown 或纯文本",
        "topbar.export_coming_soon": "导出功能将在 Phase 4 中开放。",
        "win.minimize": "最小化",
        "win.maximize": "最大化",
        "win.restore": "还原",
        "win.close": "关闭",
        "popup.mention_title": "选择角色",
        "popup.mention_empty": "没有匹配的角色",
        "popup.command_title": "切换剧本块类型",
        "popup.command_empty": "没有匹配的类型",
        "popup.cmd_hint.body": "纯文本文档流（支持行内 @ 图片引用）",
        "popup.cmd_hint.dialogue": "角色台词与头像",
        "popup.cmd_hint.action": "动作、环境、氛围与额外加强描写",
        "popup.cmd_hint.camera": "镜头语言与音效",
        "popup.cmd_hint.scene": "场景分隔与序号",
        # Character sidebar
        "sidebar.title": "角色库",
        "sidebar.count": "{count} 位角色",
        "sidebar.add_btn": "导入图片",
        "sidebar.add_btn_tip": "从本地选择多张图片创建角色（Copy-on-Import）",
        "sidebar.drop_title": "拖入图片创建角色",
        "sidebar.drop_hint": "支持 PNG / JPG / WebP / BMP\n图片会自动复制到当前剧本 assets 目录",
        "sidebar.drop_active": "松开以导入图片并创建角色",
        "sidebar.quick_add_tip": "在光标处插入该角色的行内引用",
        "sidebar.focus_tip": "聚焦高亮该角色台词",
        "sidebar.unfocus_tip": "取消聚焦高亮",
        "sidebar.menu_insert_ref": "插入行内引用",
        "sidebar.menu_insert": "新建该角色台词行",
        "sidebar.menu_focus": "聚焦高亮",
        "sidebar.menu_unfocus": "取消聚焦",
        "sidebar.menu_rename": "重命名",
        "sidebar.menu_alias": "设置简称",
        "sidebar.menu_color": "更换颜色",
        "sidebar.menu_replace_image": "编辑 / 更换头像",
        "sidebar.menu_delete": "删除角色",
        "sidebar.dialog_rename_title": "重命名角色",
        "sidebar.dialog_rename_label": "角色名称：",
        "sidebar.dialog_alias_title": "设置快捷简称",
        "sidebar.dialog_alias_label": "简称（如 A / B / C，留空可清除）：",
        "sidebar.dialog_color_title": "选择角色专属色",
        "sidebar.dialog_pick_images": "选择角色图片",
        "sidebar.dialog_pick_single_image": "更换角色头像",
        "sidebar.image_filter": "图片文件 (*.png *.jpg *.jpeg *.webp *.bmp)",
        "sidebar.delete_confirm_title": "删除角色确认",
        "sidebar.delete_confirm_body": "确定删除角色「{name}」吗？\n\n若撤销，可恢复角色与头像。",
        "sidebar.delete_confirm_with_refs": (
            "确定删除角色「{name}」吗？\n\n"
            "当前有 {count} 条台词引用了该角色。"
            "删除不会删掉任何台词文字，这些台词会降级为「未指定角色」。"
        ),
        "sidebar.import_failed_title": "部分图片导入失败",
        "sidebar.import_failed_body": "以下文件无法作为有效图片导入：\n{files}",
        "sidebar.phase_placeholder_insert": "台词块插入将在 Phase 2 剧本编辑器完成后生效（当前已选角色：{name}）。",
        "sidebar.phase_placeholder_focus": "角色聚焦高亮将在 Phase 4 中生效（当前切换：{name}）。",
        # Placeholder central canvas (Phase 1 only)
        "canvas.phase1_title": "Phase 1 底座已就绪",
        "canvas.phase1_subtitle": (
            "原生 Windows 窗口、4K High-DPI、中英双语、便携存档与角色库已完成。\n"
            "下一步（Phase 2）将在此处接入四类剧本块卡片（台词 / 动作描写 / 镜头 / 场景）与自适应流式编辑器。"
        ),
        "canvas.phase1_stats": "当前剧本：{title} · 已导入角色：{chars} 位 · 存档位置：{path}",
        # Block labels & placeholders (prepared for Phases 2-4)
        "block.body": "正文",
        "block.dialogue": "台词",
        "block.action": "描写 / 旁白",
        "block.camera": "镜头",
        "block.scene": "场景",
        "block.unassigned": "未指定角色",
        "block.placeholder.body": "直接输入正文，任意位置输入 @ 插入图片引用，开头 / 或 、 切类型...",
        "block.placeholder.dialogue": "输入台词，@ 插入引用，Ctrl+Enter 建新块...",
        "block.placeholder.action": "输入画面、环境、动作或氛围描写，@ 可插入引用...",
        "block.placeholder.camera": "输入镜头语言或音效说明...",
        "block.placeholder.scene_location": "场景地点",
        "block.placeholder.scene_time": "时间（如 日 / 夜 / 黄昏）",
        "block.placeholder.emotion": "神态/语气",
        "block.add_emotion": "+ 语气",
        "block.add_emotion_tip": "添加神态 / 语气",
        "block.drag_tip": "拖动调整顺序（或 Ctrl+Shift+↑/↓）",
        "block.delete_tip": "删除此块",
        "block.move_up": "上移 (Ctrl+Shift+↑)",
        "block.move_down": "下移 (Ctrl+Shift+↓)",
        "block.switch_type": "切换块类型",
        "block.pick_character": "选择角色",
        "block.insert_below": "在下方插入",
        "block.more_tip": "更多操作",
        "editor.add_body": "正文",
        "editor.add_dialogue": "台词",
        "editor.add_action": "描写",
        "editor.add_camera": "镜头",
        "editor.add_scene": "场景",
        "editor.insert_after_hint": "将在第 {index} 行后插入（点空白或 Esc 退出选中）",
        "editor.append_end_hint": "将在剧本末尾添加",
        "editor.empty_hint": "点击下方按钮，或输入 @ / 点击素材缩略图开始编写",
        "editor.asset_strip_add_tip": "点击导入新素材图片",
        "editor.asset_strip_click_tip": "点击在光标处插入「{name}」行内引用",
        "editor.asset_strip_empty": "点击 + 或拖入图片添加素材",
        # Camera preset labels
        "camera.closeup": "特写",
        "camera.medium_close": "近景",
        "camera.medium": "中景",
        "camera.wide": "全景",
        "camera.push_in": "推镜",
        "camera.pull_out": "拉镜",
        "camera.transition": "转场",
        "camera.sfx": "音效",
        # Settings dialog
        "settings.title": "设置",
        "settings.group_storage": "便携存档目录",
        "settings.storage_label": "当前存档根目录：",
        "settings.open_folder": "打开文件夹",
        "settings.change_folder": "更改目录...",
        "settings.storage_note": "所有剧本和 Copy-on-Import 导入的图片都保存在该目录下的 projects/ 中。",
        "settings.group_appearance": "语言与外观",
        "settings.language_label": "界面语言：",
        "settings.lang_zh": "简体中文",
        "settings.lang_en": "English",
        "settings.theme_label": "界面主题：",
        "settings.theme_light": "暖纸亮色",
        "settings.theme_dark": "柔灰暗色",
        "settings.close": "完成",
        "settings.pick_storage_title": "选择新的存档目录",
        "settings.invalid_dir_title": "目录不可用",
        "settings.invalid_dir_same": "所选目录与当前存档目录相同，无需更改。",
        "settings.invalid_dir_nested": "不能将新存档目录设在当前存档目录内部，请选择其他位置。",
        "settings.invalid_dir_unwritable": "所选目录没有写入权限，请重新选择。",
        "settings.migrate_title": "迁移现有剧本数据",
        "settings.migrate_body": (
            "检测到原目录中已有 {count} 个剧本。\n"
            "请选择如何切换至新目录：\n{new_dir}"
        ),
        "settings.migrate_copy": "复制迁移并切换（保留旧目录备份）",
        "settings.migrate_switch_only": "仅切换到新目录",
        "settings.migrate_cancel": "取消",
        "settings.migrate_done_title": "切换完成",
        "settings.migrate_done_body": "已复制迁移剧本并切换至新存档目录（原目录已保留作为备份）。",
        "settings.migrate_failed_title": "迁移失败",
        "settings.migrate_failed_body": "无法完成数据迁移：{error}",
        "settings.open_folder_failed": "无法打开文件夹：{path}",
        # Startup unwritable warning
        "startup.unwritable_title": "默认目录无写入权限",
        "startup.unwritable_body": (
            "当前存档目录无法写入：\n{path}\n\n"
            "请手动选择一个有权限的目录，或直接回退到文档目录：\n{fallback}"
        ),
        "startup.unwritable_choose": "选择自定义目录",
        "startup.unwritable_fallback": "使用文档目录",
        # New project dialog
        "project.new_title": "新建剧本",
        "project.new_label": "剧本名称：",
        "project.menu_tip": "剧本管理（新建 / 重命名 / 演示剧本 / 删除）",
        "project.rename": "重命名当前剧本",
        "project.rename_title": "重命名剧本",
        "project.rename_label": "新的剧本名称：",
        "project.delete": "删除当前剧本",
        "project.delete_confirm_title": "删除剧本确认",
        "project.delete_confirm_body": "确定永久删除剧本「{title}」及其全部图片资源吗？此操作无法撤销。",
        "project.load_demo": "加载演示剧本",
        "project.load_demo_cta": "加载演示剧本（含 3 位示例角色）",
        "project.switcher_title": "所有剧本",
        "project.switcher_tip": "切换、预览或管理剧本",
        "project.no_preview": "暂无正文内容",
        "project.no_images": "暂无素材图片",
        "project.meta_line": "{blocks} 段 · {chars} 位角色",
        # Filter banner & status bar
        "filter.dialogue_only_active": "纯台词预览中",
        "filter.focus_active": "聚焦角色：{name}（{count} 条）",
        "filter.clear": "清除筛选",
        "stats.summary": "台词 {lines} 条 · 场景 {scenes} 场 · 共 {chars} 字",
        "stats.focus_summary": "聚焦「{name}」：{lines} 条 · {chars} 字",
        "stats.shortcuts_hint": "@ 插入引用 · / 切类型 · Enter 换行 · Ctrl+Enter 下方插行 · Esc 退出编辑 · Ctrl+Z 撤销",
        # Scene group cards
        "scene.block_count": "{count} 条",
        "scene.empty_hint": "在此场景内添加正文、台词、描写或镜头，或拖动条目进来",
        "scene.collapse_tip": "折叠此场景卡片",
        "scene.expand_tip": "展开此场景卡片",
        "scene.quick_add_label": "+ 添加到本场",
        # UI scale
        "scale.label": "界面缩放：",
        "scale.tooltip": "拖动自由调整全局界面与字体比例（Ctrl + / - / 0）",
        "scale.reset": "重置 100%",
        "scale.reset_tip": "点击重置界面缩放为 100% (Ctrl+0)",
        # Avatar crop dialog
        "crop.title": "编辑角色头像（1:1 框选）",
        "crop.hint": "拖动图片移动选框 · 滚轮或滑块缩放",
        "crop.zoom_label": "缩放",
        "crop.preview_title": "实时效果预览",
        "crop.preview_avatar": "角色头像",
        "crop.preview_pill": "行内引用胶囊",
        "crop.pick_new": "选择新图片...",
        "crop.reset": "重置视角",
        "crop.apply": "应用头像",
        "crop.no_image": "请先选择一张图片",
        "crop.load_failed": "无法读取所选图片，请选择有效的 PNG / JPG / WebP / BMP 文件。",
        # Cloud updater & About
        "settings.group_update": "云端更新与关于",
        "updater.current_version": "当前版本：v{version}（{mode}）",
        "updater.mode_installer": "安装版",
        "updater.mode_portable": "绿色便携版",
        "updater.mode_dev": "开发源码",
        "updater.auto_check": "启动时静默检查新版本",
        "updater.mirror_label": "自定义加速镜像：",
        "updater.mirror_placeholder": "留空自动测速优选内置国内节点（如 https://ghfast.top/）",
        "updater.check_now": "检查更新",
        "updater.checking": "正在检查更新...",
        "updater.up_to_date": "已是最新版本 (v{version})",
        "updater.new_available": "发现新版本 v{version}",
        "updater.badge_available": "新版本 v{version}",
        "updater.badge_downloading": "更新 {pct}%",
        "updater.badge_ready": "更新就绪",
        "updater.modal_title_available": "发现熙云剧本台新版本",
        "updater.modal_title_ready": "新版本已下载就绪",
        "updater.meta_version": "版本号：",
        "updater.meta_date": "发布日期：",
        "updater.meta_date_unknown": "未知日期",
        "updater.meta_source": "来源：{source}",
        "updater.notes_header": "更新内容",
        "updater.notes_empty": "本次版本暂无详细更新日志，可前往 Releases 页面查看。",
        "updater.downloading_file": "正在下载 {name}",
        "updater.cancel_download": "取消下载",
        "updater.bg_download": "后台继续下载",
        "updater.ready_banner": "已下载完成：{name}（{size}）",
        "updater.sha256_ok": "SHA-256 校验通过",
        "updater.portable_tip": "便携版升级：请关闭软件后将压缩包解压覆盖程序目录，你的 ScriptData 剧本与设置会自动保留。",
        "updater.open_settings": "更新设置",
        "updater.open_releases": "浏览器下载",
        "updater.open_folder": "打开更新包目录",
        "updater.recheck": "重新检查",
        "updater.download_installer": "立即下载安装版",
        "updater.download_portable": "立即下载便携版",
        "updater.switch_to_portable": "切换下载便携版",
        "updater.switch_to_installer": "切换下载安装版",
        "updater.install_now": "立即退出并安装",
        "updater.install_launched": "正在启动安装向导，软件即将保存并退出以完成升级...",
        "updater.portable_revealed": "已定位更新包文件，请关闭软件后解压覆盖即可升级。",
        # Export dialog
        "export.title": "导出剧本",
        "export.format_label": "导出格式：",
        "export.format_md": "Markdown (.md)",
        "export.format_txt": "纯文本 (.txt)",
        "export.scope_label": "导出范围：",
        "export.scope_all": "全部内容",
        "export.scope_dialogue_only": "仅台词",
        "export.scope_focused": "仅聚焦角色：{name}",
        "export.preview_label": "导出预览（随当前界面语言即时生成）：",
        "export.copy_btn": "复制到剪贴板",
        "export.copied_notice": "已复制！",
        "export.save_btn": "保存文件...",
        "export.save_dialog_title": "保存导出文件",
        "export.save_success_title": "导出成功",
        "export.save_success_body": "剧本已保存至：\n{path}",
        "export.save_failed_body": "导出失败：{error}",
        "export.cast_label": "角色表",
        "export.scene_prefix": "场景",
        # Common
        "common.ok": "确定",
        "common.cancel": "取消",
        "common.error": "错误",
        "common.warning": "提示",
        # Colors
        "color.coral": "珊瑚粉",
        "color.haze_blue": "雾霾蓝",
        "color.sage": "鼠尾草绿",
        "color.amber": "琥珀赭",
        "color.lavender": "薰衣草紫",
        "color.teal": "松石青",
        "color.peach": "蜜桃橘",
        "color.dusty_rose": "灰玫红",
        "color.indigo": "青黛",
        "color.olive_gold": "橄榄金",
        "color.warm_brown": "暖棕",
        "color.mauve_gray": "紫灰",
    },
    "en": {
        # Window & Brand
        "app.window_title": "XiyunScriptDesk - {title}",
        "app.brand": "XiyunScriptDesk",
        "app.default_project_title": "Untitled Script",
        "app.untitled": "Untitled",
        # Top bar
        "topbar.toggle_sidebar": "Cast",
        "topbar.toggle_sidebar_tip": "Collapse / expand character sidebar",
        "topbar.project_tip": "Switch active script project",
        "topbar.new_project": "New",
        "topbar.new_project_tip": "Create new script project",
        "topbar.saved": "Saved",
        "topbar.saving": "Saving...",
        "topbar.unsaved": "Unsaved",
        "topbar.save_failed": "Save failed",
        "topbar.dialogue_only": "Dialogue Only",
        "topbar.dialogue_only_tip": "Preview dialogue blocks only",
        "topbar.auto_alternate": "Auto-Swap",
        "topbar.auto_alternate_tip": "Auto-alternate to previous speaker on Enter",
        "topbar.theme_light": "Light",
        "topbar.theme_dark": "Dark",
        "topbar.theme_tip": "Toggle warm paper light / soft dark theme",
        "topbar.lang_btn": "中 / EN",
        "topbar.lang_tip": "Switch interface language instantly",
        "topbar.settings": "Settings",
        "topbar.settings_tip": "Open storage path, language, and theme settings",
        "topbar.export": "Export",
        "topbar.export_tip": "Export script to Markdown or plain text",
        "topbar.export_coming_soon": "Export will be available in Phase 4.",
        "win.minimize": "Minimize",
        "win.maximize": "Maximize",
        "win.restore": "Restore",
        "win.close": "Close",
        "popup.mention_title": "Select Character",
        "popup.mention_empty": "No matching character",
        "popup.command_title": "Switch Block Type",
        "popup.command_empty": "No matching block type",
        "popup.cmd_hint.body": "Clean prose flow with inline @ refs",
        "popup.cmd_hint.dialogue": "Character line & avatar",
        "popup.cmd_hint.action": "Action, environment, atmosphere & narration",
        "popup.cmd_hint.camera": "Camera shot & SFX",
        "popup.cmd_hint.scene": "Scene divider & number",
        # Character sidebar
        "sidebar.title": "Characters",
        "sidebar.count": "{count} cast",
        "sidebar.add_btn": "Import",
        "sidebar.add_btn_tip": "Pick local images to create characters (Copy-on-Import)",
        "sidebar.drop_title": "Drop images to add characters",
        "sidebar.drop_hint": "Supports PNG / JPG / WebP / BMP\nCopied safely into the project assets folder",
        "sidebar.drop_active": "Release to import character images",
        "sidebar.quick_add_tip": "Insert inline reference at cursor",
        "sidebar.focus_tip": "Highlight this character's lines",
        "sidebar.unfocus_tip": "Clear character highlight",
        "sidebar.menu_insert_ref": "Insert Inline Reference",
        "sidebar.menu_insert": "New Dialogue Line",
        "sidebar.menu_focus": "Focus Highlight",
        "sidebar.menu_unfocus": "Clear Focus",
        "sidebar.menu_rename": "Rename",
        "sidebar.menu_alias": "Set Alias",
        "sidebar.menu_color": "Change Color",
        "sidebar.menu_replace_image": "Edit / Replace Avatar",
        "sidebar.menu_delete": "Delete Character",
        "sidebar.dialog_rename_title": "Rename Character",
        "sidebar.dialog_rename_label": "Character name:",
        "sidebar.dialog_alias_title": "Set Short Alias",
        "sidebar.dialog_alias_label": "Alias (e.g. A / B / C, blank to clear):",
        "sidebar.dialog_color_title": "Choose Character Color",
        "sidebar.dialog_pick_images": "Select Character Images",
        "sidebar.dialog_pick_single_image": "Replace Character Avatar",
        "sidebar.image_filter": "Image Files (*.png *.jpg *.jpeg *.webp *.bmp)",
        "sidebar.delete_confirm_title": "Delete Character",
        "sidebar.delete_confirm_body": "Delete character \"{name}\"?\n\nUndo can restore the character and avatar.",
        "sidebar.delete_confirm_with_refs": (
            "Delete character \"{name}\"?\n\n"
            "{count} dialogue line(s) reference this character. "
            "No dialogue text will be deleted; those lines will become Unassigned."
        ),
        "sidebar.import_failed_title": "Some images could not be imported",
        "sidebar.import_failed_body": "The following files are not valid images:\n{files}",
        "sidebar.phase_placeholder_insert": "Dialogue insertion lands in Phase 2 (selected: {name}).",
        "sidebar.phase_placeholder_focus": "Character focus highlight lands in Phase 4 (toggled: {name}).",
        # Placeholder central canvas (Phase 1 only)
        "canvas.phase1_title": "Phase 1 Foundation Ready",
        "canvas.phase1_subtitle": (
            "Native Windows frame, 4K High-DPI, live bilingual i18n, portable storage, and character sidebar are ready.\n"
            "Phase 2 will mount the four script block cards (Dialogue / Action / Camera / Scene) and responsive reflow canvas here."
        ),
        "canvas.phase1_stats": "Project: {title} · Characters: {chars} · Storage: {path}",
        # Block labels & placeholders
        "block.body": "Text",
        "block.dialogue": "Dialogue",
        "block.action": "Direction",
        "block.camera": "Camera",
        "block.scene": "Scene",
        "block.unassigned": "Unassigned",
        "block.placeholder.body": "Write text, type @ anywhere for image ref, or / at start to switch...",
        "block.placeholder.dialogue": "Write dialogue, @ for ref, Ctrl+Enter for next block...",
        "block.placeholder.action": "Describe visuals, environment, action, or mood (@ for ref)...",
        "block.placeholder.camera": "Write camera shot or SFX...",
        "block.placeholder.scene_location": "Location",
        "block.placeholder.scene_time": "Time (e.g. DAY / NIGHT)",
        "block.placeholder.emotion": "Mood / tone",
        "block.add_emotion": "+ Mood",
        "block.add_emotion_tip": "Add mood / tone",
        "block.drag_tip": "Drag to reorder (or Ctrl+Shift+Up/Down)",
        "block.delete_tip": "Delete block",
        "block.move_up": "Move Up (Ctrl+Shift+Up)",
        "block.move_down": "Move Down (Ctrl+Shift+Down)",
        "block.switch_type": "Switch Block Type",
        "block.pick_character": "Select Character",
        "block.insert_below": "Insert Below",
        "block.more_tip": "More actions",
        "editor.add_body": "Text",
        "editor.add_dialogue": "Dialogue",
        "editor.add_action": "Direction",
        "editor.add_camera": "Camera",
        "editor.add_scene": "Scene",
        "editor.insert_after_hint": "Inserts after line {index} (click blank or Esc to deselect)",
        "editor.append_end_hint": "Appends at end of script",
        "editor.empty_hint": "Click a button below, type @, or click an asset thumbnail to start",
        "editor.asset_strip_add_tip": "Import new image asset",
        "editor.asset_strip_click_tip": "Click to insert \"{name}\" inline reference",
        "editor.asset_strip_empty": "Click + or drop images to add assets",
        # Camera preset labels
        "camera.closeup": "Close-Up",
        "camera.medium_close": "Medium Close",
        "camera.medium": "Medium",
        "camera.wide": "Wide",
        "camera.push_in": "Push In",
        "camera.pull_out": "Pull Out",
        "camera.transition": "Transition",
        "camera.sfx": "SFX",
        # Settings dialog
        "settings.title": "Settings",
        "settings.group_storage": "Portable Storage",
        "settings.storage_label": "Current storage root:",
        "settings.open_folder": "Open Folder",
        "settings.change_folder": "Change Directory...",
        "settings.storage_note": "All scripts and copied character images are stored under projects/ inside this folder.",
        "settings.group_appearance": "Language & Appearance",
        "settings.language_label": "Language:",
        "settings.lang_zh": "简体中文",
        "settings.lang_en": "English",
        "settings.theme_label": "Theme:",
        "settings.theme_light": "Warm Paper Light",
        "settings.theme_dark": "Soft Gray Dark",
        "settings.close": "Done",
        "settings.pick_storage_title": "Select New Storage Directory",
        "settings.invalid_dir_title": "Invalid Directory",
        "settings.invalid_dir_same": "The selected folder is already the active storage directory.",
        "settings.invalid_dir_nested": "Cannot place the new storage directory inside the current one.",
        "settings.invalid_dir_unwritable": "The selected directory is not writable. Please pick another folder.",
        "settings.migrate_title": "Migrate Existing Scripts",
        "settings.migrate_body": (
            "Found {count} project(s) in the current storage folder.\n"
            "How would you like to switch to:\n{new_dir}"
        ),
        "settings.migrate_copy": "Copy & Switch (keep backup)",
        "settings.migrate_switch_only": "Switch Only",
        "settings.migrate_cancel": "Cancel",
        "settings.migrate_done_title": "Storage Updated",
        "settings.migrate_done_body": "Projects have been copied to the new directory (old folder kept as backup).",
        "settings.migrate_failed_title": "Migration Failed",
        "settings.migrate_failed_body": "Could not migrate data: {error}",
        "settings.open_folder_failed": "Could not open folder: {path}",
        # Startup unwritable warning
        "startup.unwritable_title": "Storage Directory Not Writable",
        "startup.unwritable_body": (
            "Cannot write to the storage directory:\n{path}\n\n"
            "Choose a writable folder, or fall back to Documents:\n{fallback}"
        ),
        "startup.unwritable_choose": "Choose Folder",
        "startup.unwritable_fallback": "Use Documents",
        # New project dialog
        "project.new_title": "New Script",
        "project.new_label": "Script title:",
        "project.menu_tip": "Manage scripts (New / Rename / Demo / Delete)",
        "project.rename": "Rename Current Script",
        "project.rename_title": "Rename Script",
        "project.rename_label": "New script title:",
        "project.delete": "Delete Current Script",
        "project.delete_confirm_title": "Delete Script",
        "project.delete_confirm_body": "Permanently delete \"{title}\" and all its assets? This cannot be undone.",
        "project.load_demo": "Load Demo Script",
        "project.load_demo_cta": "Load Demo Script (3 sample cast)",
        "project.switcher_title": "Projects",
        "project.switcher_tip": "Switch, preview, or manage scripts",
        "project.no_preview": "Empty script",
        "project.no_images": "No images",
        "project.meta_line": "{blocks} blocks · {chars} cast",
        # Filter banner & status bar
        "filter.dialogue_only_active": "Dialogue-only preview",
        "filter.focus_active": "Focusing: {name} ({count} lines)",
        "filter.clear": "Clear",
        "stats.summary": "{lines} lines · {scenes} scenes · {chars} chars",
        "stats.focus_summary": "Focus \"{name}\": {lines} lines · {chars} chars",
        "stats.shortcuts_hint": "@ Ref · / Type · Enter Newline · Ctrl+Enter Insert Below · Esc Exit Edit · Ctrl+Z Undo",
        # Scene group cards
        "scene.block_count": "{count} items",
        "scene.empty_hint": "Add text, dialogue, direction, or camera blocks here, or drag items in",
        "scene.collapse_tip": "Collapse scene card",
        "scene.expand_tip": "Expand scene card",
        "scene.quick_add_label": "+ Add to scene",
        # UI scale
        "scale.label": "UI Scale:",
        "scale.tooltip": "Drag to adjust global UI and font scale (Ctrl + / - / 0)",
        "scale.reset": "Reset 100%",
        "scale.reset_tip": "Click to reset UI scale to 100% (Ctrl+0)",
        # Avatar crop dialog
        "crop.title": "Edit Character Avatar (1:1 Crop)",
        "crop.hint": "Drag to reposition · Scroll or slide to zoom",
        "crop.zoom_label": "Zoom",
        "crop.preview_title": "Live Preview",
        "crop.preview_avatar": "Avatar",
        "crop.preview_pill": "Inline Pill",
        "crop.pick_new": "Choose New Image...",
        "crop.reset": "Reset View",
        "crop.apply": "Apply Avatar",
        "crop.no_image": "Please select an image first",
        "crop.load_failed": "Could not load image. Please select a valid PNG / JPG / WebP / BMP file.",
        # Cloud updater & About
        "settings.group_update": "Updates & About",
        "updater.current_version": "Current version: v{version} ({mode})",
        "updater.mode_installer": "Installer",
        "updater.mode_portable": "Portable",
        "updater.mode_dev": "Source",
        "updater.auto_check": "Check for updates silently on startup",
        "updater.mirror_label": "Custom mirror:",
        "updater.mirror_placeholder": "Optional (leave blank for automatic fastest-node probing)",
        "updater.check_now": "Check for Updates",
        "updater.checking": "Checking for updates...",
        "updater.up_to_date": "You are up to date (v{version})",
        "updater.new_available": "Update available: v{version}",
        "updater.badge_available": "v{version}",
        "updater.badge_downloading": "Update {pct}%",
        "updater.badge_ready": "Update Ready",
        "updater.modal_title_available": "New Version Available",
        "updater.modal_title_ready": "Update Ready to Install",
        "updater.meta_version": "Version:",
        "updater.meta_date": "Published:",
        "updater.meta_date_unknown": "Unknown",
        "updater.meta_source": "Source: {source}",
        "updater.notes_header": "What's New",
        "updater.notes_empty": "No release notes provided. Open the Releases page for details.",
        "updater.downloading_file": "Downloading {name}",
        "updater.cancel_download": "Cancel",
        "updater.bg_download": "Continue in Background",
        "updater.ready_banner": "Downloaded: {name} ({size})",
        "updater.sha256_ok": "SHA-256 Verified",
        "updater.portable_tip": "Portable upgrade: close the app and extract the ZIP over the app folder. Your ScriptData/ projects will be preserved.",
        "updater.open_settings": "Update Settings",
        "updater.open_releases": "Open Releases",
        "updater.open_folder": "Open Folder",
        "updater.recheck": "Retry Check",
        "updater.download_installer": "Download Installer",
        "updater.download_portable": "Download Portable",
        "updater.switch_to_portable": "Get Portable ZIP",
        "updater.switch_to_installer": "Get Installer EXE",
        "updater.install_now": "Quit & Install",
        "updater.install_launched": "Launching installer... Saving and exiting to upgrade.",
        "updater.portable_revealed": "Revealed downloaded ZIP. Close the app and extract to upgrade.",
        # Export dialog
        "export.title": "Export Script",
        "export.format_label": "Format:",
        "export.format_md": "Markdown (.md)",
        "export.format_txt": "Plain Text (.txt)",
        "export.scope_label": "Scope:",
        "export.scope_all": "Full Script",
        "export.scope_dialogue_only": "Dialogue Only",
        "export.scope_focused": "Focused Character: {name}",
        "export.preview_label": "Live preview (follows active language):",
        "export.copy_btn": "Copy to Clipboard",
        "export.copied_notice": "Copied!",
        "export.save_btn": "Save File...",
        "export.save_dialog_title": "Save Exported Script",
        "export.save_success_title": "Export Complete",
        "export.save_success_body": "Saved script to:\n{path}",
        "export.save_failed_body": "Could not export file: {error}",
        "export.cast_label": "Cast",
        "export.scene_prefix": "Scene",
        # Common
        "common.ok": "OK",
        "common.cancel": "Cancel",
        "common.error": "Error",
        "common.warning": "Notice",
        # Colors
        "color.coral": "Coral",
        "color.haze_blue": "Haze Blue",
        "color.sage": "Sage",
        "color.amber": "Amber",
        "color.lavender": "Lavender",
        "color.teal": "Teal",
        "color.peach": "Peach",
        "color.dusty_rose": "Dusty Rose",
        "color.indigo": "Indigo",
        "color.olive_gold": "Olive Gold",
        "color.warm_brown": "Warm Brown",
        "color.mauve_gray": "Mauve Gray",
    },
}


class I18nManager(QObject):
    """Global language manager emitting language_changed on live switch."""

    language_changed = Signal(str)

    def __init__(self, initial_lang: str = "zh") -> None:
        super().__init__()
        self._language = initial_lang if initial_lang in TRANSLATIONS else "zh"

    @property
    def language(self) -> str:
        return self._language

    def set_language(self, lang: str) -> None:
        if lang not in TRANSLATIONS:
            lang = "zh"
        if lang == self._language:
            return
        self._language = lang
        self.language_changed.emit(self._language)

    def toggle_language(self) -> str:
        next_lang = "en" if self._language == "zh" else "zh"
        self.set_language(next_lang)
        return next_lang

    def tr(self, key: str, **kwargs) -> str:
        table = TRANSLATIONS.get(self._language, TRANSLATIONS["zh"])
        text = table.get(key)
        if text is None:
            text = TRANSLATIONS["en"].get(key, key)
        if kwargs:
            try:
                return text.format(**kwargs)
            except (KeyError, ValueError):
                return text
        return text


i18n = I18nManager("zh")


def tr(key: str, **kwargs) -> str:
    """Convenience translation lookup bound to the global i18n singleton."""
    return i18n.tr(key, **kwargs)


def camera_tag_label(tag_key: str) -> str:
    """Map built-in camera tag keys to localized labels; keep custom text verbatim."""
    if tag_key in CAMERA_TAG_KEYS:
        return tr(f"camera.{tag_key}")
    return tag_key


def resolve_camera_tag_input(text: str) -> str:
    """Convert user-entered camera tag text back to canonical key when it matches zh/en presets."""
    cleaned = text.strip()
    if not cleaned:
        return "medium"
    cleaned_lower = cleaned.lower()
    for key in CAMERA_TAG_KEYS:
        if cleaned == key:
            return key
        for lang in ("zh", "en"):
            preset_label = TRANSLATIONS[lang].get(f"camera.{key}", "")
            if cleaned_lower == preset_label.lower():
                return key
    return cleaned
