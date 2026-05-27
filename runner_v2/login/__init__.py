# -*- coding: utf-8 -*-
"""Auto-login infrastructure (dry-run + HWND P1; not wired into app.py)."""
from __future__ import annotations

from .account_store import Account, load_accounts
from .hwnd_input_driver import HwndInputDriver
from .input_driver import DryRunInputDriver, InputDriver, InputEvent
from .login_service import LoginPhase, LoginService, LoginState
from .window_probe import HwndWindowProbe, ScriptedWindowProbe, WindowPhase, WindowProbe, WindowSnapshot

__all__ = [
    "Account",
    "DryRunInputDriver",
    "HwndInputDriver",
    "HwndWindowProbe",
    "InputDriver",
    "InputEvent",
    "LoginPhase",
    "LoginService",
    "LoginState",
    "ScriptedWindowProbe",
    "WindowPhase",
    "WindowProbe",
    "WindowSnapshot",
    "load_accounts",
]
