# -*- coding: utf-8 -*-
"""积木 D · 弹窗答题盾（管道仅经 PipeWriter）。"""
from __future__ import annotations

import time
from typing import Callable

from .event_bus import EventBus, RunnerState
from .log_util import log_exception
from .memory_radar import SnapshotTick


class QuizGuard:
    def __init__(
        self,
        cfg: dict,
        bus: EventBus,
        mem,
        combat,
        log: Callable[[str], None],
        writer=None,
    ):
        self.cfg = cfg
        self.bus = bus
        self.mem = mem
        self.combat = combat
        self.log = log
        self.writer = writer
        self._qz_silence_until = 0.0
        self._qz_last_check = 0.0
        self._qz_last_submit = 0.0
        self._qz_pause_start = 0.0
        self._qz_last_wait_log = 0.0

    def tick(self, snap: SnapshotTick) -> bool:
        if not bool(self.cfg.get("dialog_p0_enabled", True)):
            return False
        if not bool(self.cfg.get("dialog_auto_answer_enabled", True)):
            return False
        if not self.writer or not self.writer.gateway:
            return False

        now = time.time()
        if now < self._qz_silence_until:
            return False

        interval = 0.8 if self.bus.runner_state == RunnerState.PAUSED_QUIZ else 2.0
        if now - self._qz_last_check < interval:
            return self.bus.runner_state == RunnerState.PAUSED_QUIZ
        self._qz_last_check = now

        dlg = snap.dialog
        quiz_active = bool(dlg.quiz_active and dlg.countdown > 0)
        a2, a3, op = dlg.a2, dlg.a3, dlg.op
        if a2 == 0:
            a2, a3, op = self._poll_operands()

        strong_quiz = bool(a2 > 0 or (quiz_active and int(dlg.anti_ptr or 0) > 0))

        if not quiz_active and a2 == 0:
            if self.bus.runner_state == RunnerState.PAUSED_QUIZ:
                self.log("[V2_QUIZ] no quiz, resume")
                self._resume()
            return False

        if not strong_quiz:
            return False

        if self.bus.runner_state != RunnerState.PAUSED_QUIZ:
            self._pause(now, dlg, a2)
        elif self.combat and not self.combat.paused_for_dialog:
            self.combat.pause_for_dialog("quiz")

        submit_cd = float(self.cfg.get("dialog_answer_cooldown_sec", 1.2))
        if now - self._qz_last_submit < submit_cd:
            return True

        answer = None
        source = ""
        if a2 > 0 and self.combat:
            answer = self.combat._compute_quiz_answer(a2, a3, op)
            source = f"hook a2={a2} a3={a3} op={op}"
        else:
            try:
                from .quiz_text import parse_question_text
                qtext = self.mem.read_quiz_question_text()
                if qtext:
                    answer = parse_question_text(qtext)
                    if answer is not None:
                        source = f"text '{qtext[:48]}'"
            except Exception as exc:
                log_exception(self.log, "[V2_QUIZ] text parse", exc)

        if answer is None:
            if strong_quiz and quiz_active and now - self._qz_last_wait_log >= 2.0:
                self._qz_last_wait_log = now
                self.log(f"[V2_QUIZ] waiting operands cd={dlg.countdown}")
            return bool(strong_quiz and self.bus.runner_state == RunnerState.PAUSED_QUIZ)

        if self._try_submit(int(answer), source):
            self._qz_last_submit = now
            still = self._quiz_still_active()
            if still:
                self.log("[V2_QUIZ] still active after submit, will retry")
            else:
                self.log("[V2_QUIZ] cleared, resume combat")
                self._resume()
                self._qz_silence_until = now + 5.0
        return True

    def _quiz_still_active(self) -> bool:
        gw = self.writer.gateway if self.writer else None
        if not gw:
            return False
        fresh = self.writer.run_pipe(gw.read_dialog, timeout=1.5)
        if fresh is None:
            return False
        return bool(fresh.quiz_active and fresh.countdown > 0)

    def _poll_operands(self) -> tuple[int, int, int]:
        gw = self.writer.gateway if self.writer else None
        if not gw:
            return 0, 0, 0
        got = self.writer.run_pipe(gw.read_quiz_capture, timeout=1.5)
        if got:
            return got
        return 0, 0, 0

    def _pause(self, now: float, dlg, a2: int) -> None:
        self.bus.set_runner_state(RunnerState.PAUSED_QUIZ, "quiz")
        self._qz_pause_start = now
        if self.combat:
            self.combat.pause_for_dialog("quiz")
        self.log(
            f"[V2_QUIZ] paused cd={dlg.countdown} a2={a2} anti=0x{dlg.anti_ptr:08X}"
        )

    def _resume(self) -> None:
        self.bus.set_runner_state(RunnerState.RUNNING, "quiz_cleared")
        if self.combat:
            self.combat.resume_from_dialog()

    def _try_submit(self, answer: int, source: str) -> bool:
        self.log(f"[V2_QUIZ] submit source={source} ans={answer}")
        pipe_ok = False
        try:
            pipe_ok = bool(self.writer.quiz_submit_sync(int(answer)))
        except Exception as exc:
            log_exception(self.log, "[V2_QUIZ] submit", exc)

        if pipe_ok:
            return True

        self.log(f"[V2_QUIZ] pipe fill/submit failed (need main-thread DLL or recompile) ans={answer}")
        if bool(self.cfg.get("dialog_keyboard_submit_enabled", False)) or bool(
            self.cfg.get("dialog_keyboard_fallback_on_pipe_fail", True)
        ):
            return self._keyboard_submit(answer)
        return False

    def _keyboard_submit(self, answer: int) -> bool:
        if not self.combat:
            return False
        try:
            from .windows import find_window_by_pid
            import ctypes

            hwnd = find_window_by_pid(self.mem.pid) if self.mem else None
            if hwnd:
                ctypes.windll.user32.SetForegroundWindow(hwnd)
                time.sleep(0.05)
            self.combat._type_answer(answer)
            return True
        except Exception as exc:
            log_exception(self.log, "[V2_QUIZ] keyboard fallback", exc)
            return False
