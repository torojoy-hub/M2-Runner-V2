# -*- coding: utf-8 -*-
"""Minimal Win32 helpers for login input (self-contained; no main-runner imports)."""
from __future__ import annotations

import ctypes
import time
from typing import Callable

user32 = ctypes.windll.user32

WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_CHAR = 0x0102

VK_RETURN = 0x0D
VK_TAB = 0x09
VK_BACK = 0x08
VK_END = 0x23

_KEY_ALIASES: dict[str, int] = {
    "enter": VK_RETURN,
    "return": VK_RETURN,
    "tab": VK_TAB,
    "backspace": VK_BACK,
    "end": VK_END,
}


def is_window(hwnd: int) -> bool:
    try:
        return bool(hwnd) and bool(user32.IsWindow(int(hwnd)))
    except Exception:
        return False


def get_window_title(hwnd: int) -> str:
    if not is_window(hwnd):
        return ""
    buf = ctypes.create_unicode_buffer(512)
    try:
        user32.GetWindowTextW(int(hwnd), buf, 512)
        return str(buf.value or "")
    except Exception:
        return ""


def focus_window(hwnd: int) -> bool:
    if not is_window(hwnd):
        return False
    try:
        user32.SetForegroundWindow(int(hwnd))
        return True
    except Exception:
        return False


def client_lparam(x: int, y: int) -> int:
    return (int(y) << 16) | (int(x) & 0xFFFF)


def post_click(hwnd: int, x: int, y: int, *, delay_sec: float = 0.06) -> None:
    if not is_window(hwnd):
        return
    lp = client_lparam(x, y)
    user32.PostMessageW(int(hwnd), WM_LBUTTONDOWN, 1, lp)
    time.sleep(max(0.01, float(delay_sec)))
    user32.PostMessageW(int(hwnd), WM_LBUTTONUP, 0, lp)


def post_vk(hwnd: int, vk: int) -> None:
    if not is_window(hwnd):
        return
    vk = int(vk)
    user32.PostMessageW(int(hwnd), WM_KEYDOWN, vk, 0)
    user32.PostMessageW(int(hwnd), WM_KEYUP, vk, 0)


def post_char(hwnd: int, ch: str) -> None:
    if not is_window(hwnd) or not ch:
        return
    user32.PostMessageW(int(hwnd), WM_CHAR, ord(ch[0]), 0)


def type_text(hwnd: int, text: str, *, interval_sec: float = 0.03) -> None:
    for ch in str(text):
        post_char(hwnd, ch)
        time.sleep(max(0.0, float(interval_sec)))


def resolve_vk(key_name: str) -> int | None:
    key = str(key_name or "").strip().lower()
    if not key:
        return None
    if key in _KEY_ALIASES:
        return _KEY_ALIASES[key]
    if len(key) == 1:
        return ord(key.upper())
    return None


def safe_log_click(log: Callable[[str], None] | None, hwnd: int, x: int, y: int, label: str) -> None:
    if log:
        log(f"[LOGIN_INPUT][HWND] click hwnd=0x{int(hwnd):X} ({x},{y}) label={label or '-'}")


def safe_log_key(log: Callable[[str], None] | None, hwnd: int, key_name: str) -> None:
    if log:
        log(f"[LOGIN_INPUT][HWND] key hwnd=0x{int(hwnd):X} key={key_name}")


def safe_log_type(log: Callable[[str], None] | None, hwnd: int, field: str, length: int) -> None:
    if log:
        if field == "password":
            log(f"[LOGIN_INPUT][HWND] type hwnd=0x{int(hwnd):X} field=password len=*")
        else:
            log(f"[LOGIN_INPUT][HWND] type hwnd=0x{int(hwnd):X} field={field or 'text'} len={length}")
