# -*- coding: utf-8 -*-
"""Quiz input helpers (keyboard/UI) — isolated from combat."""
from __future__ import annotations

import ctypes
import time
from typing import Callable

from .log_util import log_exception
from .windows import find_window_by_pid


def compute_answer(a2: int, a3: int, op: int) -> int:
    if op == 1:
        return int(a2) + int(a3)
    if op == 2:
        return int(a2) - int(a3)
    if op == 3:
        return int(str(int(a2)) + str(int(a3)))
    if op == 4:
        s = str(abs(int(a2)))
        n = int(a3)
        if n <= 0 or n > len(s):
            return 0
        return int(s[-n])
    return int(a2) + int(a3)


def type_and_submit_answer(cfg: dict, *, pid: int, answer: int, log: Callable[[str], None]) -> bool:
    hwnd = None
    try:
        hwnd = find_window_by_pid(int(pid))
    except Exception as exc:
        log_exception(log, "[V2_QUIZ] find_window", exc)
        return False
    if not hwnd:
        return False

    s = str(int(answer))
    log(f"[V2_QUIZ] typing answer={s}")
    _click_point(hwnd, cfg.get("dialog_input_point"), default=(420, 455))
    if bool(cfg.get("dialog_clear_input_before_answer", True)):
        _clear_input(hwnd, cfg, log)
    _send_numeric_keys(hwnd, s, float(cfg.get("dialog_numeric_key_interval_sec", 0.05)))
    time.sleep(0.05)
    _click_point(hwnd, cfg.get("dialog_ok_point"), default=(600, 477))
    log("[V2_QUIZ] answer submitted")
    return True


def _click_point(hwnd: int, point_cfg, *, default: tuple[int, int]) -> None:
    if isinstance(point_cfg, (list, tuple)) and len(point_cfg) >= 2:
        x, y = int(point_cfg[0]), int(point_cfg[1])
    else:
        x, y = int(default[0]), int(default[1])
    ctypes.windll.user32.SetForegroundWindow(hwnd)
    time.sleep(0.05)
    ctypes.windll.user32.PostMessageW(hwnd, 0x0201, 0x0001, (y << 16) | (x & 0xFFFF))
    ctypes.windll.user32.PostMessageW(hwnd, 0x0202, 0x0000, (y << 16) | (x & 0xFFFF))
    time.sleep(0.08)


def _clear_input(hwnd: int, cfg: dict, log: Callable[[str], None]) -> None:
    _send_vk_key(hwnd, 0x23)  # VK_END
    time.sleep(0.02)
    backspaces = max(1, int(cfg.get("dialog_clear_backspaces", 32)))
    for _ in range(backspaces):
        _send_vk_key(hwnd, 0x08)
        time.sleep(0.01)
    _ = log


def _send_numeric_keys(hwnd: int, text: str, interval: float) -> None:
    for ch in str(text):
        if "0" <= ch <= "9":
            _send_vk_key(hwnd, ord(ch), char=ord(ch))
        elif ch == "-":
            _send_vk_key(hwnd, 0xBD, char=ord("-"))  # VK_OEM_MINUS
        time.sleep(max(0.0, float(interval)))


def _send_vk_key(hwnd: int, vk: int, char: int | None = None) -> None:
    user32 = ctypes.windll.user32
    INPUT_KEYBOARD = 1
    KEYEVENTF_KEYUP = 0x0002
    WM_KEYDOWN = 0x0100
    WM_KEYUP = 0x0101
    WM_CHAR = 0x0102

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", ctypes.c_ushort),
            ("wScan", ctypes.c_ushort),
            ("dwFlags", ctypes.c_ulong),
            ("time", ctypes.c_ulong),
            ("dwExtraInfo", ctypes.c_void_p),
        ]

    class INPUT_UNION(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", ctypes.c_ulong), ("union", INPUT_UNION)]

    if char is not None and hwnd:
        user32.PostMessageW(hwnd, WM_CHAR, int(char), 0)
        return

    down = INPUT(INPUT_KEYBOARD, INPUT_UNION(KEYBDINPUT(int(vk), 0, 0, 0, None)))
    up = INPUT(INPUT_KEYBOARD, INPUT_UNION(KEYBDINPUT(int(vk), 0, KEYEVENTF_KEYUP, 0, None)))
    user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
    user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))
    if hwnd:
        user32.PostMessageW(hwnd, WM_KEYDOWN, int(vk), 0)
        user32.PostMessageW(hwnd, WM_KEYUP, int(vk), 0)

