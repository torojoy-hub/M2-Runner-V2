# -*- coding: utf-8 -*-
"""Login state machine (dry-run v1)."""
from __future__ import annotations

import re
from enum import Enum
from typing import Callable

from .account_store import Account
from .input_driver import InputDriver
from .window_probe import WindowPhase, WindowProbe, WindowSnapshot

_LOG_TAG = "[V2_LOGIN]"


class LoginState(str, Enum):
    IDLE = "idle"
    WAIT_LAUNCHER = "wait_launcher"
    FOCUS_LAUNCHER = "focus_launcher"
    FILL_CREDENTIALS = "fill_credentials"
    SUBMIT_LOGIN = "submit_login"
    WAIT_GAME = "wait_game"
    SELECT_CHARACTER = "select_character"
    CONFIRM_ENTER = "confirm_enter"
    DONE = "done"
    FAILED = "failed"


class LoginPhase(str, Enum):
    """High-level progress for external callers."""

    NOT_STARTED = "not_started"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


_PASSWORD_RE = re.compile(r"(password|passwd|pwd)\s*[=:]\s*\S+", re.IGNORECASE)


def _redact_log_line(msg: str, secret: str) -> str:
    if not secret:
        return msg
    out = msg.replace(secret, "***")
    out = _PASSWORD_RE.sub(r"\1=***", out)
    return out


class LoginService:
    """One tick() advances the login FSM based on window_probe + input_driver."""

    def __init__(
        self,
        account: Account,
        input_driver: InputDriver,
        window_probe: WindowProbe,
        log: Callable[[str], None],
    ) -> None:
        self.account = account
        self.input_driver = input_driver
        self.window_probe = window_probe
        self._log = log
        self.state = LoginState.IDLE
        self._ticks = 0
        self._credentials_sent = False
        self._login_submitted = False
        self._character_selected = False
        self.last_error = ""

    @property
    def phase(self) -> LoginPhase:
        if self.state == LoginState.DONE:
            return LoginPhase.DONE
        if self.state == LoginState.FAILED:
            return LoginPhase.FAILED
        if self.state == LoginState.IDLE:
            return LoginPhase.NOT_STARTED
        return LoginPhase.RUNNING

    @property
    def done(self) -> bool:
        return self.state == LoginState.DONE

    @property
    def failed(self) -> bool:
        return self.state == LoginState.FAILED

    def reset(self) -> None:
        self.state = LoginState.IDLE
        self._ticks = 0
        self._credentials_sent = False
        self._login_submitted = False
        self._character_selected = False
        self.last_error = ""

    def _log_safe(self, msg: str) -> None:
        self._log(_redact_log_line(f"{_LOG_TAG} {msg}", self.account.password))

    def tick(self) -> LoginState:
        """Advance one step. Safe to call in a loop until done/failed."""
        self._ticks += 1
        snap = self.window_probe.probe()

        if snap.phase == WindowPhase.ERROR:
            self._fail(f"window error: {snap.message or snap.title}")
            return self.state

        if self.state == LoginState.IDLE:
            self._transition(LoginState.WAIT_LAUNCHER, "start")
            return self.state

        if self.state == LoginState.WAIT_LAUNCHER:
            if snap.phase in (WindowPhase.LAUNCHER, WindowPhase.LOGIN_FORM):
                self._transition(LoginState.FOCUS_LAUNCHER, f"window={snap.phase.value}")
            return self.state

        if self.state == LoginState.FOCUS_LAUNCHER:
            if snap.phase == WindowPhase.LOGIN_FORM:
                self._transition(LoginState.FILL_CREDENTIALS, "login form visible")
            elif snap.phase == WindowPhase.LAUNCHER:
                self.input_driver.click(100, 100, label="focus_launcher")
            return self.state

        if self.state == LoginState.FILL_CREDENTIALS:
            if not self._credentials_sent:
                self.input_driver.type_text(self.account.username, field="username")
                self.input_driver.type_text(self.account.password, field="password")
                self._credentials_sent = True
                self._log_safe(
                    f"credentials queued dry_run={self.input_driver.dry_run} user={self.account.username!r}"
                )
            self._transition(LoginState.SUBMIT_LOGIN, "credentials sent")
            return self.state

        if self.state == LoginState.SUBMIT_LOGIN:
            if not self._login_submitted:
                self.input_driver.click(200, 300, label="login_button")
                self.input_driver.key("enter")
                self._login_submitted = True
                self._log_safe("login submit queued")
            self._transition(LoginState.WAIT_GAME, "await game window")
            return self.state

        if self.state == LoginState.WAIT_GAME:
            if snap.phase == WindowPhase.LOGGING_IN:
                return self.state
            if snap.phase == WindowPhase.CHAR_SELECT:
                self._transition(LoginState.SELECT_CHARACTER, "char select")
            elif snap.phase == WindowPhase.IN_GAME:
                self._transition(LoginState.CONFIRM_ENTER, "in game")
            return self.state

        if self.state == LoginState.SELECT_CHARACTER:
            if not self._character_selected:
                slot = max(1, int(self.account.character_slot))
                self.input_driver.click(120 * slot, 400, label=f"char_slot_{slot}")
                self._character_selected = True
                self._log_safe(f"character slot {slot} queued")
            self._transition(LoginState.CONFIRM_ENTER, "confirm enter")
            return self.state

        if self.state == LoginState.CONFIRM_ENTER:
            if snap.phase == WindowPhase.IN_GAME:
                self.input_driver.click(400, 500, label="enter_world")
                self._transition(LoginState.DONE, "in game stable")
            return self.state

        if self.state in (LoginState.DONE, LoginState.FAILED):
            return self.state

        self._fail(f"unexpected state {self.state.value}")
        return self.state

    def _transition(self, new: LoginState, reason: str) -> None:
        if new == self.state:
            return
        self._log_safe(f"{self.state.value} -> {new.value} ({reason})")
        self.state = new

    def _fail(self, reason: str) -> None:
        self.last_error = reason
        self._log_safe(f"FAILED: {reason}")
        self.state = LoginState.FAILED
