# Contributing to XiyunScriptDesk（贡献指南）

感谢你关注并为 **XiyunScriptDesk（熙云剧本台）** 贡献代码、文档或反馈！

## 开发环境

- Windows 10 / 11（64 位）
- Python 3.10+
- 安装依赖：
  ```powershell
  pip install -r requirements.txt
  ```
- 启动开发运行：
  ```powershell
  python main.py
  ```

## 核心架构约定

提交 PR 前，请尽量遵循以下约定以保持整体体验一致：

1. **Qt 6 High-DPI 规范**：
   - 在构造 `QApplication` 之前调用 `QApplication.setHighDpiScaleFactorRoundingPolicy(PassThrough)`；
   - 禁用已废弃的 Qt 5 `AA_EnableHighDpiScaling` / `AA_UseHighDpiPixmaps`；
   - 所有尺寸尽量基于 Layout + `theme_manager.scaled()`，确保在 `80%–160%` 全局缩放与 4K 屏幕上无截断。
2. **便携路径与资源路径分离**：
   - 可写用户数据（`app_config.json`、`ScriptData/`）必须基于 `core.paths.get_app_dir()`（frozen 模式下为 `sys.executable` 所在目录，切勿使用 `sys._MEIPASS`）；
   - 只读打包静态资源（如图标）使用 `core.paths.get_resource_path(...)`。
3. **实时双语切换 (`zh` / `en`)**：
   - 新增任何用户可见文案时，必须同时在 `core/i18n.py` 的 `zh` 和 `en` 字典中添加词条；
   - 组件实现 `retranslate_ui()` 并连接 `i18n.language_changed`。
4. **样式与主题规范**：
   - 所有颜色与字号通过 `ui/theme.py` 统一管理，兼容暖纸浅色与柔灰暗色主题；
   - 避免在包含按钮的父容器上直接写内联 `setStyleSheet("background: transparent;")`（会向下级联覆盖子按钮样式），改用 `#TransparentHost` / `#DialogBody` 等对象名在 QSS 中控制。
5. **数据安全与撤销完整性**：
   - JSON 写入统一采用原子写入（`.tmp -> os.replace`）；
   - 替换角色头像或删除角色时不要在编辑会话中立刻 unlink 旧图片，保留至延迟孤儿清理阶段，以保证 `Ctrl+Z` 撤销后不出现裂图。
6. **真·无边框窗口兼容**：
   - 修改 `TopBar` 或窗口事件时请确保 `ui/win_frameless.py` 的 `HTCAPTION` 拖动、双击最大化、八方向缩放与 Aero Snap 正常工作。

## 提交前自检

```powershell
python -m compileall -q main.py core ui
```

若涉及 UI 变动，建议同时确认浅色主题、深色主题、中英文切换以及 `100%` / `135%+` 缩放比例下的显示效果；如需验证打包，请关闭运行中的实例后执行 `.\build_exe.bat`。

## 请勿提交的内容

`.gitignore` 已自动排除以下内容，请勿强制 `git add -f`：
- 个人剧本与图片素材（`ScriptData/`、`app_config.json`）
- 打包输出（`build/`、`dist/`、`*.spec`）
- 本地开发临时笔记与缓存文件

## 提交流程

1. Fork 本仓库并从 `main` 创建特性分支（如 `feat/xxx` 或 `fix/xxx`）；
2. 保持每个 PR 聚焦单一改动，附带清晰说明与截图（如涉及界面变更）；
3. 确认上述自检通过后提交 Pull Request。
