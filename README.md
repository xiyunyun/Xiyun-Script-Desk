<div align="center">

<img src="assets/app_icon.png" alt="XiyunScriptDesk Icon" width="88" height="88" />

# XiyunScriptDesk · 熙云剧本台

轻量、离线、原生高性能的 Windows 视觉剧本与分镜写作工作台

**简体中文** | [English](README_EN.md)

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/UI-PySide6%20%2F%20Qt%206-41CD52?logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)](https://www.microsoft.com/windows)
[![License: MIT](https://img.shields.io/badge/License-MIT-F4B942.svg)](LICENSE)

</div>

---

**XiyunScriptDesk（熙云剧本台）** 是一款纯 **Python + PySide6** 构建的原生 Windows 桌面视觉剧本编辑器，零 Electron / WebView / 前端运行时依赖，完全本地离线运行。

它专为短剧、动画分镜、游戏对话与 AI 视频脚本创作者设计，把「文档流写作的清爽」与「角色头像、场景板块、行内素材引用的直观」融为一体。

## 界面预览

| 暖纸浅色主题（Warm Paper Light） | 柔灰暗色主题（Soft Gray Dark） |
| :---: | :---: |
| ![浅色主题预览](docs/images/preview_light.png) | ![深色主题预览](docs/images/preview_dark.png) |

## 核心特性

- **悬浮场景分组卡片**：`S01 / S02 / S03` 独立成圆角悬浮板块，自动归拢后续非场景条目，支持折叠 / 展开、**一键全部展开/收起**、**右下角悬浮场景目录搜索与一键跳转**、**随文字自动伸展的地点/时间输入框**、计数徽章、空场景引导与**多状态删除确认**（空场景直删；非空场景可选「整场连同全部条目删除」或「仅删场景行保留内容」，均支持单步 `Ctrl+Z`）；底层维持扁平结构，完整支持跨场景拖拽重排。
- **六类剧本块类型**：
  - **正文 (`body`)**：无边框纯文本文档流，适合大段叙述或 AI 提示词编排。
  - **台词 (`dialogue`)**：左侧专属色条 + 高清圆角头像 + 角色名胶囊 + 常驻极简笑脸「神态 / 语气」小图标（零悬停闪烁，填入后转为柔和胶囊）。
  - **描写 / 旁白 (`action`)**：柔和底色承载动作、环境、氛围与额外补充描写。
  - **镜头 (`camera`)**：一体化蓝调镜头胶囊（常驻下拉箭头，支持特写 / 近景 / 中景 / 全景 / 推镜 / 拉镜 / 摇镜 / 跟镜 / 转场预设及自定义输入；兼容旧剧本 `音效` 标签）。
  - **构图 (`composition`)**：一体化青绿构图胶囊（全局与场景内均提供快捷按钮，内置三分 / 中心 / 对称 / 过肩 / 仰视 / 俯视 / 第一视角 POV / 前景框式 / 对角线 / 留白 10 套预设及自定义输入）。
  - **场景 (`scene`)**：自动递增 `S01 / S02 / ...` 场次编号、地点与时间快捷编辑。
- **行内 `[头像 + 名称]` 引用胶囊 & 顶部素材条**：在句子任意位置输入 `@` / `＠`、点击左侧角色 `+` 或画布顶部缩略图条，即可插入高分屏自适应的角色引用胶囊；底层保存为 `[[ref:<id>]]`，导出自动还原为 `@角色名`。
- **社媒风格 1:1 头像框选裁切**：角色库右键「编辑 / 更换头像」即可在弹窗内拖动平移（附 3×3 九宫格）、滚轮或滑块 `1.0x–5.0x` 缩放框选三视图/立绘的任意局部，实时预览多尺寸头像与行内胶囊效果，**完整原图永久保留**供随时二次重裁。
- **可视化 3D 构图台（`构图台`）**：选中镜头 / 构图行时顶栏按钮高亮，一键打开带毛玻璃虚化的独立窗口（**放大后 1:1 锁定主窗口并联动拖动**，紧凑态随主窗口移动不越界；支持**窗内独立撤回/重做**与 `‹ / ›` **上一镜/下一镜/沿用上镜布景**）；采用纯 Python 软 3D 灰模摄影棚与右侧**俯视调度图**（零 Qt3D/OpenGL），内置 **10 套物理机位模板**、**8 运镜 + 6 主光**、**1–4 人同框 + 简单景物**与 **6 大基础体态 × 20 细分动作 × 8 神态** 胶囊分组面板；支持 **`视角 / 移物` 双模式**（防误拖、`Alt+左键`/`G` 移物、空白/`Esc` 取消高亮）、**3D 橙色外轮廓描边 + 左上角角色卡 HUD**、Blender 式参数条与底部快捷键栏，100% 无损兼容旧版 `version: 1` 构图；点击缩略图预览同样附带毛玻璃虚化。
- **分镜总览与长图导出（`分镜表`）& 镜头时长**：顶栏一键打开分镜表（按场次筛选、3/4 列切换、可选台词描写、直达 3D 构图与 2400px 高清 PNG 长图导出）；镜头/构图行支持标注时长并自动汇总场次与全剧总时长（随 `.xiyun.md` 无损读写）；左侧角色库支持拖拽调整顺序。
- **全局实时 UI 比例滑块（`80%`–`160%`）**：右下角状态栏与设置弹窗同步调节，支持 `Ctrl+=` / `Ctrl+-` / `Ctrl+0`，字体、图标、间距与响应式折叠阈值等比平滑缩放并持久化保存。
- **渐进显隐与清爽阅读流**：平时隐藏每行拖拽点与右侧操作图标（保留占位零抖动），点击画布空白或按 `Esc` 立即退出编辑态；有选中行时底部栏与场景内快捷栏均精准插在**选中行正下方**。
- **Win32 真·无边框集成标题栏**：保留 Windows 原生 Aero Snap、双击最大化、八方向边缘缩放与任务栏安全最大化，并支持 4K High-DPI `PassThrough` 无模糊渲染。
- **便携离线存储与人类可读目录**：所有剧本与 `Copy-on-Import` 复制进来的图片统一存储在程序同级的 `ScriptData/projects/<剧本名称>/` 中（自动清洗非法字符、重名加 `(2)`、旧编码目录启动自动迁移）；项目切换器内置**复制剧本**（可选「完整复制」或「仅带走角色与素材新建空白剧本」）；JSON 采用 `.tmp -> os.replace` 原子写入。
- **筛选、统计、撤销与导出**：支持纯台词预览、角色聚焦高亮（含行内引用匹配）、**全剧本查找替换与角色一键替换（`Ctrl+F` / `Ctrl+H`，覆盖引用胶囊、说话人与构图台）**、实时字数/台词/场次统计、80 步全局 `Ctrl+Z/Y` 与**项目滚动快照备份（最多 8 份）**、**简体中文 / English / 日本語 三语实时切换与系统自动识别**、**浅色 / 深色 / 跟随系统主题**、**关闭窗口默认最小化到系统托盘**（可在设置中关闭）、**设置「关于」内置全版本通俗开发日志**，以及 Markdown（`.md`）/ 纯文本（`.txt`）/ **可分享 `.xiyun.md` 格式**多范围导出（含导出后一键打开目录与项目列表「导入」还原）。
- **云端自动更新（国内免代理加速）**：启动静默检查静态 `latest.json`（jsDelivr Fastly/CF + 内置国内代理镜像 + GitHub Raw 多源竞速，零 API 限流），下载前并发测速优选节点，支持 `.part` 断点续传、SHA-256 完整性校验、自定义镜像与一键切换安装版/便携版升级。
- **订阅制 AI / 外接 Agent 桥接（免 MCP，零配置）**：右侧面板新增「外接」菜单：
  - **本地 Agent 实时热重载**：自动维护 `script.xiyun.md` 镜像剧本与 `ScriptData/AGENTS.md` 协作指南，一键复制接入指令（含规范、镜像、参考图与 `skills/` 目录及可用 Skill 列表），外部 Claude Code / Cursor / Codex / Antigravity 保存即 0.5 秒内自动热重载（防循环、空文件保护、单步 `Ctrl+Z` 撤销）。
  - **网页 / App AI 剪贴板桥接**：一键打包当前范围剧本、Skill、参考图顺序与格式规则到剪贴板，支持一键打开角色原图文件夹，并可从剪贴板解析 AI 回复经预览确认后原地回写剧本；规范明确提示词 `.txt` 只保留可 `Ctrl+A` 复制的纯正文。

## 快捷键速查

| 快捷键 | 功能 |
| :--- | :--- |
| `@` / `＠` | 在光标处打开角色行内引用浮层（中文输入法全角兼容） |
| `/` / `、`（行首） | 打开剧本块类型切换浮层（句中顿号正常输入） |
| `Enter` | 正文/台词/描写/镜头内正常换行；浮层打开时确认选择；单行元信息输入确认失焦 |
| `Ctrl+Enter` | 在当前行正下方插入新块 |
| `Esc` | 关闭浮层，或退出编辑态并取消当前行选中 |
| `Tab` / `Shift+Tab` | 在空块上循环切换块类型 |
| `Backspace` | 删除空块并将焦点移至邻近块 |
| `Ctrl+Shift+↑` / `↓` | 向上 / 向下移动当前块（支持跨场景移动） |
| `Ctrl+Z` / `Ctrl+Y` / `Ctrl+Shift+Z` | 全局撤销 / 重做（最多 80 步，支持恢复已删除角色与头像） |
| `Ctrl+S` | 立即落盘保存当前剧本 |
| `Ctrl+F` / `Ctrl+H` | 打开全剧本查找 / 替换栏（支持「文字 + 胶囊」与「角色一键替换」双模式） |
| `Ctrl+=` / `Ctrl+-` / `Ctrl+0` | 放大 / 缩小 / 重置全局 UI 比例（`100%`） |
| `Ctrl+Shift+A` | 展开 / 收起右侧 AI 助手与 ComfyUI 提示词抽屉 |

## 安装与运行

### 直接下载（Windows 64 位，推荐）

前往 [GitHub Releases](https://github.com/xiyunyun/Xiyun-Script-Desk/releases/latest) 下载最新版本：

- **`XiyunScriptDesk-v1.8.0-win64-setup.exe`**（简易安装版）：免管理员权限装入用户目录，显示中文名「熙云剧本台」，自动创建桌面与开始菜单快捷方式；支持控制面板卸载，且**卸载时保留用户剧本目录 `ScriptData/`**。
- **`XiyunScriptDesk-v1.8.0-win64-portable.zip`**（绿色便携版）：解压双击即用、零注册表，所有剧本与配置跟着文件夹走。

### 环境要求（从源码运行）
- Windows 10 / 11（64 位）
- Python 3.10+

### 1. 从源码运行

```powershell
git clone https://github.com/xiyunyun/Xiyun-Script-Desk.git
cd Xiyun-Script-Desk
pip install -r requirements.txt
python main.py
```

### 2. 一键打包绿色便携版 EXE

项目内置 `build_exe.bat`，使用 PyInstaller `--onedir --windowed` 打包并自动排除未使用的 Qt 重型模块（WebEngine、QML、Quick、3D、Multimedia 等），同时写入多分辨率 Windows 图标并刷新资源管理器图标缓存：

```powershell
.\build_exe.bat
```

打包完成后，直接双击 `dist\XiyunScriptDesk\XiyunScriptDesk.exe` 即可运行，整个文件夹拷走即用、不写注册表。

## 本地便携数据结构

程序首次启动会在自身同级目录创建（若目录不可写则提示选择目录或回退至 `Documents\XiyunScriptDeskData`）：

```text
<程序目录>/
├── app_config.json                 # 语言、主题、UI 缩放、窗口位置与最近打开剧本
└── ScriptData/
    └── projects/
        └── <剧本名称>/             # 与软件内标题同步的可读目录名
            ├── script.json         # 角色元数据、剧本块与行内引用标记
            └── assets/             # Copy-on-Import 导入的原图与 1:1 裁切头像
```

## 项目目录结构

```text
Xiyun_Script_Desk/
├── main.py                         # 程序入口（Qt 6 DPI、图标、主题、语言初始化）
├── requirements.txt                # 运行与打包依赖
├── build_exe.bat                   # PyInstaller 精简绿色版打包脚本
├── assets/
│   ├── app_icon.png                # 512×512 PNG 应用图标
│   └── app_icon.ico                # Windows 多分辨率 ICO 图标（16–256px）
├── core/
│   ├── paths.py                    # 便携路径与只读资源路径解析
│   ├── config.py                   # app_config.json 配置与原子写入
│   ├── models.py                   # ScriptProject / CharacterAsset / ScriptBlock 模型
│   ├── i18n.py                     # 实时中英双语词典与镜头标签映射
│   ├── history.py                  # 全局 80 步 Undo/Redo 快照栈
│   ├── exporter.py                 # 统计与双语 Markdown / TXT 导出
│   ├── demo.py                     # 合成示例剧本生成器（供开发/测试使用）
│   └── storage.py                  # 可读目录管理、重命名同步、迁移与资源清理
└── ui/
    ├── icons.py                    # 内置 DPR 自适应 SVG 矢量图标
    ├── theme.py                    # 双主题色板、12 色角色色板与全局等比缩放 QSS
    ├── win_frameless.py            # Win32 真·无边框标题栏与原生 Aero Snap
    ├── main_window.py              # 主窗口、响应式分栏、状态栏与快捷键编排
    ├── top_bar.py                  # 集成标题栏顶栏与窗口控制按钮
    ├── character_sidebar.py        # 左侧角色库（拖入多图导入、右键管理）
    ├── editor_canvas.py            # 流式画布、悬浮场景分组卡、素材条与智能插行
    ├── export_dialog.py            # 导出实时预览与保存弹窗
    ├── settings_dialog.py          # 存储路径迁移、语言、主题与缩放设置弹窗
    └── widgets/                    # 自适应输入框、块卡片、裁切器、行内胶囊、浮层等
```

## 参与贡献

欢迎提交 Issue 与 Pull Request！开发约定与提交流程请查看 [CONTRIBUTING.md](CONTRIBUTING.md)，版本记录见 [CHANGELOG.md](CHANGELOG.md)。

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。
