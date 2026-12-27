"""XiyunScriptDesk (熙云剧本台) entry point with Qt 6 PassThrough High-DPI initialization."""

from __future__ import annotations

import ctypes
import os
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication

from core.config import ConfigManager
from core.i18n import i18n, sync_qt_translator
from core.paths import get_resource_path
from core.single_instance import SingleInstanceGuard, build_instance_key
from ui.main_window import MainWindow
from ui.theme import theme_manager
from ui.widgets.inline_pill import clear_pill_cache


def _apply_app_font(app: QApplication, scale: float) -> None:
    font = QFont()
    font.setFamilies(["Microsoft YaHei UI", "Yu Gothic UI", "Segoe UI", "PingFang SC"])
    font.setPointSizeF(max(8.0, round(10.0 * scale, 1)))
    app.setFont(font)


def main() -> int:
    # Set Windows AppUserModelID so taskbar displays our custom icon cleanly
    # and keeps dev runs distinct from installed release builds
    if sys.platform == "win32":
        try:
            app_id = (
                "XiyunScriptDesk.App"
                if getattr(sys, "frozen", False)
                else "XiyunScriptDesk.App.Dev"
            )
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
        except Exception:
            pass

    # MUST be called before constructing QApplication (Qt 6 High-DPI policy)
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName("XiyunScriptDesk")
    app.setOrganizationName("XiyunScriptDesk")
    app.setQuitOnLastWindowClosed(False)

    config_manager = ConfigManager()
    instance_key = build_instance_key(config_manager.resolved_storage_dir())
    instance_guard = SingleInstanceGuard(instance_key)
    if not instance_guard.acquire():
        instance_guard.notify_existing()
        return 0

    try:
        icon_ico = get_resource_path("assets/app_icon.ico")
        icon_png = get_resource_path("assets/app_icon.png")
        if icon_ico.is_file():
            app.setWindowIcon(QIcon(str(icon_ico)))
        elif icon_png.is_file():
            app.setWindowIcon(QIcon(str(icon_png)))

        i18n.set_language(config_manager.config.language)
        sync_qt_translator(app, i18n.language)
        i18n.language_changed.connect(lambda lang: sync_qt_translator(app, lang))
        theme_manager.set_theme(config_manager.config.theme)
        theme_manager.set_scale(config_manager.config.ui_scale)

        _apply_app_font(app, theme_manager.scale)
        app.setStyleSheet(theme_manager.stylesheet())

        def _refresh_stylesheet(*_: object) -> None:
            clear_pill_cache()
            _apply_app_font(app, theme_manager.scale)
            app.setStyleSheet(theme_manager.stylesheet())

        theme_manager.theme_changed.connect(_refresh_stylesheet)
        theme_manager.scale_changed.connect(_refresh_stylesheet)
        hints = app.styleHints()
        if hasattr(hints, "colorSchemeChanged"):
            hints.colorSchemeChanged.connect(lambda _scheme: theme_manager.refresh_system_theme())

        window = MainWindow(config_manager)
        instance_guard.activate_requested.connect(window.bring_to_front)
        if hasattr(app, "commitDataRequest"):
            app.commitDataRequest.connect(lambda _mgr: setattr(window, "_force_quit", True))
        window.show()
        if instance_guard.consume_pending_activate():
            QTimer.singleShot(0, window.bring_to_front)

        # Optional dormant hook used solely for automated EXE smoke verification
        autoclose_raw = os.environ.get("XIYUN_AUTOCLOSE_MS", "").strip()
        if autoclose_raw.isdigit() and int(autoclose_raw) > 0:
            QTimer.singleShot(int(autoclose_raw), window.quit_application)

        return app.exec()
    finally:
        instance_guard.release()


if __name__ == "__main__":
    raise SystemExit(main())
