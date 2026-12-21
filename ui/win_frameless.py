"""Windows native frameless integrated title bar helper.

Preserves Windows 8-way resize, title bar drag, double-click maximize/restore,
Aero Snap / Win+Arrow, taskbar-safe maximization, drop shadow, and Win11 rounded corners.
"""

from __future__ import annotations

import sys
from typing import Callable, Tuple

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QMainWindow, QWidget

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    dwmapi = ctypes.windll.dwmapi

    GWL_STYLE = -16
    WS_CAPTION = 0x00C00000
    WS_THICKFRAME = 0x00040000
    WS_MINIMIZEBOX = 0x00020000
    WS_MAXIMIZEBOX = 0x00010000
    WS_SYSMENU = 0x00080000

    SWP_NOMOVE = 0x0002
    SWP_NOSIZE = 0x0001
    SWP_NOZORDER = 0x0004
    SWP_FRAMECHANGED = 0x0020

    WM_NCCALCSIZE = 0x0083
    WM_NCHITTEST = 0x0084

    HTCAPTION = 2
    HTLEFT = 10
    HTRIGHT = 11
    HTTOP = 12
    HTTOPLEFT = 13
    HTTOPRIGHT = 14
    HTBOTTOM = 15
    HTBOTTOMLEFT = 16
    HTBOTTOMRIGHT = 17

    MONITOR_DEFAULTTONEAREST = 0x00000002

    class _MARGINS(ctypes.Structure):
        _fields_ = [
            ("cxLeftWidth", ctypes.c_int),
            ("cxRightWidth", ctypes.c_int),
            ("cyTopHeight", ctypes.c_int),
            ("cyBottomHeight", ctypes.c_int),
        ]

    class _MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
        ]

    class _NCCALCSIZE_PARAMS(ctypes.Structure):
        _fields_ = [
            ("rgrc", wintypes.RECT * 3),
            ("lppos", ctypes.c_void_p),
        ]

    # Explicit 64-bit-safe argtypes / restype declarations
    if ctypes.sizeof(ctypes.c_void_p) == 8:
        _get_window_long = user32.GetWindowLongPtrW
        _set_window_long = user32.SetWindowLongPtrW
        _LONG_PTR = ctypes.c_longlong
    else:
        _get_window_long = user32.GetWindowLongW
        _set_window_long = user32.SetWindowLongW
        _LONG_PTR = ctypes.c_long

    _get_window_long.argtypes = [wintypes.HWND, ctypes.c_int]
    _get_window_long.restype = _LONG_PTR
    _set_window_long.argtypes = [wintypes.HWND, ctypes.c_int, _LONG_PTR]
    _set_window_long.restype = _LONG_PTR

    user32.IsZoomed.argtypes = [wintypes.HWND]
    user32.IsZoomed.restype = wintypes.BOOL
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL
    user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    user32.SetWindowPos.restype = wintypes.BOOL
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MONITORINFO)]
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    dwmapi.DwmExtendFrameIntoClientArea.argtypes = [wintypes.HWND, ctypes.POINTER(_MARGINS)]
    dwmapi.DwmExtendFrameIntoClientArea.restype = ctypes.c_long


def enable_win_frameless(window: QWidget) -> bool:
    """Apply native WS_CAPTION/WS_THICKFRAME styles + DWM shadow for true frameless Aero Snap."""
    if not IS_WINDOWS:
        return False
    try:
        hwnd = int(window.winId())
        if not hwnd:
            return False
        style = _get_window_long(hwnd, GWL_STYLE)
        style |= WS_CAPTION | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU
        _set_window_long(hwnd, GWL_STYLE, style)

        margins = _MARGINS(1, 1, 1, 1)
        dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))

        user32.SetWindowPos(
            hwnd,
            0,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED,
        )
        return True
    except Exception:
        return False


def physical_to_widget_local(window: QWidget, phys_x: int, phys_y: int) -> QPoint:
    """Map physical screen coordinates from WM_NCHITTEST to window-local logical coordinates."""
    if not IS_WINDOWS:
        return window.mapFromGlobal(QPoint(phys_x, phys_y))
    hwnd = int(window.winId())
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return window.mapFromGlobal(QPoint(phys_x, phys_y))
    dpr = max(1.0, float(window.devicePixelRatioF()))
    local_x = int(round((phys_x - rect.left) / dpr))
    local_y = int(round((phys_y - rect.top) / dpr))
    return QPoint(local_x, local_y)


def handle_win_native_event(
    window: QMainWindow,
    event_type,
    message,
    is_caption_point: Callable[[int, int], bool],
    resize_border_logical: int = 6,
) -> Tuple[bool, int]:
    """Handle WM_NCCALCSIZE and WM_NCHITTEST for frameless native Windows behavior."""
    if not IS_WINDOWS:
        return (False, 0)
    if event_type not in (b"windows_generic_MSG", "windows_generic_MSG"):
        return (False, 0)

    try:
        msg = wintypes.MSG.from_address(int(message))
    except (ValueError, TypeError, OSError):
        return (False, 0)

    hwnd = msg.hWnd
    if not hwnd:
        return (False, 0)

    if msg.message == WM_NCCALCSIZE:
        if msg.wParam:
            if user32.IsZoomed(hwnd):
                params = _NCCALCSIZE_PARAMS.from_address(msg.lParam)
                monitor = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
                if monitor:
                    info = _MONITORINFO()
                    info.cbSize = ctypes.sizeof(_MONITORINFO)
                    if user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                        params.rgrc[0].left = info.rcWork.left
                        params.rgrc[0].top = info.rcWork.top
                        params.rgrc[0].right = info.rcWork.right
                        params.rgrc[0].bottom = info.rcWork.bottom
            return (True, 0)
        return (False, 0)

    if msg.message == WM_NCHITTEST:
        x = ctypes.c_short(msg.lParam & 0xFFFF).value
        y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value

        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return (False, 0)

        if not user32.IsZoomed(hwnd):
            dpr = max(1.0, float(window.devicePixelRatioF()))
            border = max(5, int(round(resize_border_logical * dpr)))

            on_left = rect.left <= x < rect.left + border
            on_right = rect.right - border <= x < rect.right
            on_top = rect.top <= y < rect.top + border
            on_bottom = rect.bottom - border <= y < rect.bottom

            if on_top and on_left:
                return (True, HTTOPLEFT)
            if on_top and on_right:
                return (True, HTTOPRIGHT)
            if on_bottom and on_left:
                return (True, HTBOTTOMLEFT)
            if on_bottom and on_right:
                return (True, HTBOTTOMRIGHT)
            if on_left:
                return (True, HTLEFT)
            if on_right:
                return (True, HTRIGHT)
            if on_top:
                return (True, HTTOP)
            if on_bottom:
                return (True, HTBOTTOM)

        if is_caption_point(x, y):
            return (True, HTCAPTION)

        return (False, 0)

    return (False, 0)
