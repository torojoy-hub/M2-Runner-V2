# -*- coding: utf-8 -*-
"""Real HWND input driver for login (PostMessage + WM_CHAR)."""
from __future__ import annotations

import time
from typing import Callable

from .win32_util import (
    focus_window,
    is_window,
    post_click,
    post_vk,
    resolve_vk,
    safe_log_click,
    safe_log_key,
    safe_log_type,
    type_text as win32_type_text,
)


class HwndInputDriver:
    """Send clicks/keys to a target window handle (client coordinates)."""

    def __init__(
        self,
        hwnd: int,
        *,
        log: Callable[[str], None] | None = None,
        focus_before_action: bool = True,
        type_interval_sec: float = 0.03,
        click_delay_sec: float = 0.06,
    ) -> None:
        self.hwnd = int(hwnd)
        self._log = log
        self._focus = bool(focus_before_action)
        self._type_interval = float(type_interval_sec)
        self._click_delay = float(click_delay_sec)

    @property
    def dry_run(self) -> bool:
        return False

    def _prepare(self) -> bool:
        if not is_window(self.hwnd):
            if self._log:
                self._log(f"[LOGIN_INPUT][HWND] skip: invalid hwnd=0x{self.hwnd:X}")
            return False
        if self._focus:
            focus_window(self.hwnd)
            time.sleep(0.05)
        return True

    def click(self, x: int, y: int, *, label: str = "") -> None:
        if not self._prepare():
            return
        safe_log_click(self._log, self.hwnd, x, y, label)
        post_click(self.hwnd, int(x), int(y), delay_sec=self._click_delay)

    def type_text(self, text: str, *, field: str = "") -> None:
        if not self._prepare():
            return
        safe_log_type(self._log, self.hwnd, field, len(str(text)))
        win32_type_text(self.hwnd, str(text), interval_sec=self._type_interval)

    def key(self, key_name: str) -> None:
        if not self._prepare():
            return
        vk = resolve_vk(key_name)
        if vk is None:
            if self._log:
                self._log(f"[LOGIN_INPUT][HWND] unknown key={key_name!r}")
            return
        safe_log_key(self._log, self.hwnd, key_name)
        post_vk(self.hwnd, vk)
