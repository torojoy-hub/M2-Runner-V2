# -*- coding: utf-8 -*-
from __future__ import annotations

import time
from typing import Any, Callable

from ..event_bus import SnapshotTick
from ..log_util import log_exception
from ..manager import PauseTokenManager, Service
from ..quiz_input import compute_answer, type_and_submit_answer


class QuizService(Service):
    """Quiz service: validates quiz, uses pause tokens, never blocks forever."""

    name = "quiz"

    def __init__(
        self,
        *,
        cfg: dict,
        pause_tokens: PauseTokenManager,
        bus: Any,
        mem: Any,
        writer: Any,
        log: Callable[[str], None],
    ) -> None:
        self._cfg = cfg
        self._pause = pause_tokens
        self._bus = bus
        self._mem = mem
        self._writer = writer
        self._log = log

        self._residual_since: float = 0.0
        self._last_wait_log_at: float = 0.0
        self._ignored_until: float = 0.0
        self._typed_key: tuple[int, int, int, int] | None = None

    def tick(self, snap: SnapshotTick, now: float) -> None:
        if not bool(self._cfg.get("dialog_p0_enabled", True)):
            self._pause.release(owner=self.name)
            return
        if not bool(self._cfg.get("dialog_auto_answer_enabled", True)):
            self._pause.release(owner=self.name)
            return
        if not self._writer or not getattr(self._writer, "gateway", None):
            self._pause.release(owner=self.name)
            return

        dlg = snap.dialog
        anti = int(getattr(dlg, "anti_ptr", 0) or 0)
        active = bool(getattr(dlg, "quiz_active", False) and int(getattr(dlg, "countdown", 0) or 0) > 0 and anti > 0)

        if not active:
            self._clear_state(reason="inactive")
            return

        if now < self._ignored_until:
            # quarantined residual window
            self._pause.release(owner=self.name)
            return

        a2 = int(getattr(dlg, "a2", 0) or 0)
        a3 = int(getattr(dlg, "a3", 0) or 0)
        op = int(getattr(dlg, "op", 0) or 0)

        # Poll operands via writer if UI shows anti_ptr but operands missing.
        if a2 == 0 or op == 0:
            cap = self._poll_operands()
            if cap:
                a2, a3, op = cap

        valid = (a2 > 0 and op > 0)
        if not valid:
            # Residual anti_ptr alone must not pause forever.
            if self._residual_since <= 0:
                self._residual_since = now
            waited = now - self._residual_since
            if waited >= 2.5:
                self._ignored_until = now + float(self._cfg.get("dialog_residual_ignore_sec", 60.0))
                self._log(f"[V2_QUIZ_SVC] residual quarantined anti=0x{anti:08X} wait={waited:.1f}s")
                self._clear_state(reason="residual")
                return
            if now - self._last_wait_log_at >= 2.0:
                self._last_wait_log_at = now
                self._log(f"[V2_QUIZ_SVC] waiting operands cd={int(getattr(dlg,'countdown',0) or 0)} anti=0x{anti:08X}")
            # No pause token while residual.
            self._pause.release(owner=self.name)
            return

        self._residual_since = 0.0

        answer = None
        try:
            answer = compute_answer(a2, a3, op)
        except Exception as exc:
            log_exception(self._log, "[V2_QUIZ_SVC] compute_answer", exc)
            answer = None

        if answer is None:
            self._pause.release(owner=self.name)
            return

        # Acquire pause token (TTL).
        ttl = float(self._cfg.get("dialog_max_pause_sec", 25.0))
        self._pause.add(owner=self.name, reason="quiz", ttl_sec=ttl, key=f"anti:{anti}", now=now)

        key = (anti, a2, a3, op)
        if self._typed_key == key:
            return

        ok = False
        try:
            pid = int(getattr(self._mem, "pid", 0) or 0)
            ok = type_and_submit_answer(self._cfg, pid=pid, answer=int(answer), log=self._log)
        except Exception as exc:
            log_exception(self._log, "[V2_QUIZ_SVC] type_submit", exc)
            ok = False

        if ok:
            self._typed_key = key
            # keep paused until window closes or TTL; release happens on inactive path
            return

        # Submit failed — avoid permanent pause: rely on TTL, plus quarantine if window disappears.
        if now - self._last_wait_log_at >= float(self._cfg.get("dialog_submit_fail_log_sec", 5.0)):
            self._last_wait_log_at = now
            self._log(f"[V2_QUIZ_SVC] submit failed anti=0x{anti:08X} a2={a2} a3={a3} op={op} ans={answer}")

    def _poll_operands(self) -> tuple[int, int, int] | None:
        gw = getattr(self._writer, "gateway", None) if self._writer else None
        if not gw:
            return None
        try:
            got = self._writer.run_pipe(gw.read_quiz_capture, timeout=1.2)
            if got:
                a2, a3, op = got
                return int(a2), int(a3), int(op)
        except Exception as exc:
            log_exception(self._log, "[V2_QUIZ_SVC] poll_operands", exc)
        return None

    def _clear_state(self, *, reason: str) -> None:
        _ = reason
        self._pause.release(owner=self.name)
        self._typed_key = None
        self._residual_since = 0.0

