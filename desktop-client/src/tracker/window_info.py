import platform
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class ActiveWindow:
    app_name: str | None
    window_title: str | None


def _windows_active_window() -> ActiveWindow:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    psapi = ctypes.windll.psapi

    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ActiveWindow(None, None)

    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    title = buf.value.strip() or None

    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    app_name = None
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if handle:
        try:
            exe_buf = ctypes.create_unicode_buffer(512)
            size = wintypes.DWORD(512)
            if kernel32.QueryFullProcessImageNameW(handle, 0, exe_buf, ctypes.byref(size)):
                app_name = exe_buf.value.split("\\")[-1]
            elif psapi.GetModuleBaseNameW(handle, None, exe_buf, 512):
                app_name = exe_buf.value
        finally:
            kernel32.CloseHandle(handle)

    return ActiveWindow(app_name=app_name, window_title=title)


def _macos_active_window() -> ActiveWindow:
    script = (
        'tell application "System Events" to set frontApp to first application process '
        'whose frontmost is true\n'
        'set appName to name of frontApp\n'
        'try\n'
        '  tell frontApp to set winTitle to name of front window\n'
        'on error\n'
        '  set winTitle to ""\n'
        'end try\n'
        'return appName & "|||" & winTitle'
    )
    out = subprocess.check_output(["osascript", "-e", script], text=True, timeout=2).strip()
    parts = out.split("|||", 1)
    app_name = parts[0].strip() or None
    title = parts[1].strip() if len(parts) > 1 and parts[1].strip() else None
    return ActiveWindow(app_name=app_name, window_title=title)


def _linux_active_window() -> ActiveWindow:
    win_id = subprocess.check_output(["xdotool", "getactivewindow"], text=True, timeout=2).strip()
    title = subprocess.check_output(["xdotool", "getwindowname", win_id], text=True, timeout=2).strip()
    cls = subprocess.check_output(["xdotool", "getwindowclassname", win_id], text=True, timeout=2).strip()
    return ActiveWindow(app_name=cls or None, window_title=title or None)


def get_active_window() -> ActiveWindow:
    sys_name = platform.system().lower()
    try:
        if "windows" in sys_name:
            return _windows_active_window()
        if "darwin" in sys_name:
            return _macos_active_window()
        return _linux_active_window()
    except Exception:
        return ActiveWindow(None, None)
