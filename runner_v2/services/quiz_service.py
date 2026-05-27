# -*- coding: utf-8 -*-
from __future__ import annotations

import time
from typing import Any, Callable

from ..event_bus import RunnerState, SnapshotTick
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
        tracker: Any | None = None,
    ) -> None:
        self._cfg = cfg
        self._pause = pause_tokens
        self._bus = bus
        self._mem = mem
        self._writer = writer
        self._log = log
        self._tracker = tracker

        self._residual_since: float = 0.0
        self._last_wait_log_at: float = 0.0
        self._ignored_until: float = 0.0
        self._typed_key: tuple[int, int, int, int] | None = None
        self._submitted_at: float = 0.0
        self._track_detect_key: str | None = None
        self._track_computed: bool = False

    @staticmethod
    def _quiz_visible(dlg: Any) -> bool:
        anti = int(getattr(dlg, "anti_ptr", 0) or 0)
        cd = int(getattr(dlg, "countdown", 0) or 0)
        active = bool(getattr(dlg, "quiz_active", False))
        return active and cd > 0 and anti > 0

    @staticmethod
    def _operand_tuple(dlg: Any) -> tuple[int, int, int]:
        return (
            int(getattr(dlg, "a2", 0) or 0),
            int(getattr(dlg, "a3", 0) or 0),
            int(getattr(dlg, "op", 0) or 0),
        )

    def tick(self, snap: SnapshotTick, now: float) -> None:
        self._tracker_tick_resume(now)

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

        if self._typed_key is not None:
            if self._post_submit_new_question(dlg):
                self._clear_state(reason="new_quiz", now=now)
                # Fall through to handle the new question this tick.
            else:
                self._handle_post_submit(dlg, now)
                return

        if not self._quiz_visible(dlg):
            self._clear_state(reason="inactive", now=now)
            return

        if now < self._ignored_until:
            self._pause.release(owner=self.name)
            return

        anti = int(getattr(dlg, "anti_ptr", 0) or 0)
        a2, a3, op = self._operand_tuple(dlg)

        if a2 == 0 or op == 0:
            cap = self._poll_operands()
            if cap:
                a2, a3, op = cap

        valid = a2 > 0 and op > 0
        if not valid:
            # Dialog visible with countdown but operands lag — do not 60s quarantine.
            if self._quiz_visible(dlg):
                if now - self._last_wait_log_at >= 2.0:
                    self._last_wait_log_at = now
                    self._log(
                        f"[V2_QUIZ_SVC] waiting operands cd={int(getattr(dlg,'countdown',0) or 0)} "
                        f"anti=0x{anti:08X}"
                    )
                self._pause.release(owner=self.name)
                return
            if self._residual_since <= 0:
                self._residual_since = now
            waited = now - self._residual_since
            if waited >= 2.5:
                self._ignored_until = now + float(self._cfg.get("dialog_residual_ignore_sec", 60.0))
                self._log(f"[V2_QUIZ_SVC] residual quarantined anti=0x{anti:08X} wait={waited:.1f}s")
                self._clear_state(reason="residual", now=now)
                return
            self._pause.release(owner=self.name)
            return

        self._residual_since = 0.0

        detect_key = f"anti:{anti}:{a2}:{a3}:{op}"
        if detect_key != self._track_detect_key:
            self._track_detect_key = detect_key
            self._track_computed = False
            if self._tracker is not None:
                self._tracker.on_quiz_detected(
                    quiz_key=detect_key,
                    a2=a2,
                    a3=a3,
                    op=op,
                    now=now,
                )

        answer = None
        try:
            answer = compute_answer(a2, a3, op)
        except Exception as exc:
            log_exception(self._log, "[V2_QUIZ_SVC] compute_answer", exc)
            answer = None

        if answer is None:
            self._pause.release(owner=self.name)
            return

        if not self._track_computed and self._tracker is not None:
            self._track_computed = True
            self._tracker.on_answer_computed(expected_answer=int(answer), now=now)

        ttl = float(self._cfg.get("dialog_max_pause_sec", 25.0))
        self._pause.add(owner=self.name, reason="quiz", ttl_sec=ttl, key=f"anti:{anti}", now=now)

        key = (anti, a2, a3, op)
        ok = False
        try:
            pid = int(getattr(self._mem, "pid", 0) or 0)
            ok = type_and_submit_answer(self._cfg, pid=pid, answer=int(answer), log=self._log)
        except Exception as exc:
            log_exception(self._log, "[V2_QUIZ_SVC] type_submit", exc)
            ok = False

        if self._tracker is not None:
            self._tracker.on_submit_attempt(
                expected_answer=int(answer),
                typed_answer=int(answer),
                submit_ok=bool(ok),
                submit_method="postmessage",
                now=now,
            )

        if ok:
            self._typed_key = key
            self._submitted_at = now
            self._request_dialog_refresh(force=True)
            self._log("[V2_QUIZ_SVC] submit ok — release pause when dialog closes")
            return

        if now - self._last_wait_log_at >= float(self._cfg.get("dialog_submit_fail_log_sec", 5.0)):
            self._last_wait_log_at = now
            self._log(f"[V2_QUIZ_SVC] submit failed anti=0x{anti:08X} a2={a2} a3={a3} op={op} ans={answer}")

    def _post_submit_new_question(self, dlg: Any) -> bool:
        """True if dialog shows a different question than the one we already submitted."""
        if self._typed_key is None:
            return False
        _anti, ta2, ta3, top = self._typed_key
        a2, a3, op = self._operand_tuple(dlg)
        if a2 == 0 or op == 0:
            cap = self._poll_operands()
            if cap:
                a2, a3, op = cap
        if a2 <= 0 or op <= 0:
            return False
        return (a2, a3, op) != (ta2, ta3, top)

    def _handle_post_submit(self, dlg: Any, now: float) -> None:
        """After successful submit: never refresh pause token; clear when dialog is gone."""
        self._pause.release(owner=self.name)

        if not self._quiz_visible(dlg):
            self._clear_state(reason="inactive", now=now)
            return

        fresh = self._poll_quiz_active()
        if fresh is False:
            self._clear_state(reason="inactive_fresh", now=now)
            return

        if now - self._last_wait_log_at >= 2.0:
            self._last_wait_log_at = now
            self._log(
                f"[V2_QUIZ_SVC] post-submit waiting close cd={int(getattr(dlg,'countdown',0) or 0)} "
                f"anti=0x{int(getattr(dlg,'anti_ptr',0) or 0):08X}"
            )

    def _request_dialog_refresh(self, *, force: bool = False) -> None:
        if self._writer and callable(getattr(self._writer, "force_dialog_refresh", None)):
            self._writer.force_dialog_refresh()
        elif self._writer and callable(getattr(self._writer, "schedule_dialog_refresh", None)):
            self._writer.schedule_dialog_refresh(self._cfg, force=force)

    def _poll_quiz_active(self) -> bool | None:
        gw = getattr(self._writer, "gateway", None) if self._writer else None
        if not gw:
            return None
        try:
            dlg = self._writer.run_pipe(gw.read_dialog, timeout=1.2)
            if dlg is None:
                return None
            return self._quiz_visible(dlg)
        except Exception as exc:
            log_exception(self._log, "[V2_QUIZ_SVC] poll_quiz_active", exc)
            return None

    def _tracker_tick_resume(self, now: float) -> None:
        if self._tracker is None:
            return
        paused = bool(self._pause.is_paused(now))
        self._tracker.tick_resume_check(
            runner_running=True,
            pause_active=paused,
            now=now,
        )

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

    def _fetch_quiz_operand_diag(self) -> dict[str, int | bool]:
        gw = getattr(self._writer, "gateway", None) if self._writer else None
        if not gw or not hasattr(gw, "read_quiz_operand_diag"):
            return {}
        try:
            got = self._writer.run_pipe(gw.read_quiz_operand_diag, timeout=1.2)
            return dict(got) if isinstance(got, dict) else {}
        except Exception as exc:
            log_exception(self._log, "[V2_QUIZ_SVC] operand_diag", exc)
            return {}

    def _clear_state(self, *, reason: str, now: float | None = None) -> None:
        t = float(now if now is not None else time.time())
        self._pause.release(owner=self.name)
        if self._tracker is not None:
            if reason == "residual":
                self._tracker.on_stale_detected(
                    quiz_key=str(self._track_detect_key or ""),
                    now=t,
                )
            elif self._typed_key is not None:
                self._tracker.on_quiz_inactive(now=t)
            elif self._track_detect_key:
                self._tracker.on_quiz_abandoned(now=t)
            try:
                self._tracker.tick_resume_check(
                    runner_running=True,
                    pause_active=bool(self._pause.is_paused(t)),
                    now=t,
                )
            except Exception:
                pass
        if self._typed_key is not None or reason in ("inactive", "inactive_fresh", "new_quiz"):
            self._log(f"[V2_QUIZ_SVC] cleared ({reason})")
        self._typed_key = None
        self._submitted_at = 0.0
        self._residual_since = 0.0
        self._track_detect_key = None
        self._track_computed = False
