# -*- coding: utf-8 -*-
"""Window phase probe for login state machine (mockable + HWND heuristic)."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Protocol, runtime_checkable

from .win32_util import get_window_title, is_window


class WindowPhase(str, Enum):
    UNKNOWN = "unknown"
    NO_GAME = "no_game"
    LAUNCHER = "launcher"
    LOGIN_FORM = "login_form"
    LOGGING_IN = "logging_in"
    CHAR_SELECT = "char_select"
    IN_GAME = "in_game"
    ERROR = "error"


@dataclass(frozen=True)
class WindowSnapshot:
    phase: WindowPhase
    title: str = ""
    hwnd: int = 0
    message: str = ""


@runtime_checkable
class WindowProbe(Protocol):
    def probe(self) -> WindowSnapshot: ...


class ScriptedWindowProbe:
    """Test helper: return scheduled phases per probe() call."""

    def __init__(self, phases: list[WindowPhase]) -> None:
        if not phases:
            raise ValueError("phases must be non-empty")
        self._phases = list(phases)
        self._index = 0

    def probe(self) -> WindowSnapshot:
        phase = self._phases[min(self._index, len(self._phases) - 1)]
        self._index += 1
        return WindowSnapshot(phase=phase, title=f"mock:{phase.value}", hwnd=0x1000)


# Title heuristics (conservative — ambiguous -> UNKNOWN).
_LOGIN_MARKERS = (
    "login",
    "log in",
    "sign in",
    "账号",
    "帐号",
    "密码",
    "登入",
    "登录",
)
_LAUNCHER_MARKERS = ("launcher", "启动", "更新", "patch", "login")
_CHAR_MARKERS = ("选角", "角色", "character", "char select", "create role")
_INGAME_MARKERS = ("ver.", "ver ", "m2", "神甲", "奇兵")


def classify_title(title: str) -> WindowPhase:
    t = (title or "").strip().lower()
    if not t:
        return WindowPhase.UNKNOWN

    if any(m in t for m in _CHAR_MARKERS):
        return WindowPhase.CHAR_SELECT

    if any(m in t for m in _LOGIN_MARKERS):
        return WindowPhase.LOGIN_FORM

    if any(m in t for m in _INGAME_MARKERS) and "login" not in t and "登" not in t:
        return WindowPhase.IN_GAME

    if any(m in t for m in _LAUNCHER_MARKERS):
        return WindowPhase.LAUNCHER

    return WindowPhase.UNKNOWN


class HwndWindowProbe:
    """Probe phase from hwnd validity + window title (P1 conservative)."""

    def __init__(self, hwnd: int, *, require_visible: bool = False) -> None:
        self.hwnd = int(hwnd)
        self._require_visible = bool(require_visible)

    def probe(self) -> WindowSnapshot:
        hwnd = self.hwnd
        if not is_window(hwnd):
            return WindowSnapshot(
                phase=WindowPhase.NO_GAME,
                title="",
                hwnd=hwnd,
                message="hwnd invalid",
            )

        title = get_window_title(hwnd)
        if self._require_visible:
            try:
                import ctypes

                if not ctypes.windll.user32.IsWindowVisible(hwnd):
                    return WindowSnapshot(
                        phase=WindowPhase.NO_GAME,
                        title=title,
                        hwnd=hwnd,
                        message="hwnd not visible",
                    )
            except Exception:
                pass

        phase = classify_title(title)
        msg = f"title={title!r}" if phase == WindowPhase.UNKNOWN else ""
        return WindowSnapshot(phase=phase, title=title, hwnd=hwnd, message=msg)
