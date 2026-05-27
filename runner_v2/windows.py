# -*- coding: utf-8 -*-
import os
from dataclasses import dataclass

from .log_util import log_exception_module

try:
    import win32gui
    import win32process
    WINDOW_IMPORT_ERROR = ""
except Exception:  # pragma: no cover
    win32gui = None
    win32process = None
    WINDOW_IMPORT_ERROR = "pywin32 is missing or failed to import"


@dataclass
class WindowInfo:
    hwnd: int
    pid: int
    title: str
    rect: tuple[int, int, int, int]
    client_origin: tuple[int, int]
    client_size: tuple[int, int]


def list_windows(keyword: str = "") -> list[WindowInfo]:
    if not win32gui or not win32process:
        return []
    out: list[WindowInfo] = []
    key = (keyword or "").lower()
    self_pid = os.getpid()
    blocked_title_parts = ("runner v2", "python", "powershell", "cmd.exe")

    def cb(hwnd, _):
        try:
            if not win32gui.IsWindowVisible(hwnd):
                return
            title = win32gui.GetWindowText(hwnd) or ""
            low_title = title.lower()
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if int(pid) == int(self_pid):
                return
            if any(part in low_title for part in blocked_title_parts):
                return
            if key and key not in title.lower():
                return
            rect = win32gui.GetWindowRect(hwnd)
            left_top = win32gui.ClientToScreen(hwnd, (0, 0))
            cr = win32gui.GetClientRect(hwnd)
            out.append(WindowInfo(int(hwnd), int(pid), title, rect, left_top, (cr[2] - cr[0], cr[3] - cr[1])))
        except Exception as exc:
            log_exception_module("[V2_WIN] enum_window", exc, key="win_enum", interval_sec=60.0)

    win32gui.EnumWindows(cb, None)
    return out


def find_window_by_pid(pid: int, *, keyword: str = "") -> int | None:
    """Return game window hwnd for process pid (visible window with optional title keyword)."""
    if not pid:
        return None
    target = int(pid)
    for w in list_windows(keyword):
        if int(w.pid) == target:
            return int(w.hwnd)
    return None


def focus_window(hwnd: int) -> None:
    if not win32gui:
        return
    try:
        win32gui.ShowWindow(hwnd, 5)
        win32gui.SetForegroundWindow(hwnd)
    except Exception as exc:
        log_exception_module("[V2_WIN] focus_window", exc, key="win_focus")
