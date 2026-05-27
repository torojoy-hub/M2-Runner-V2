# -*- coding: utf-8 -*-
"""P2-QA: read-only quiz runtime history & P2 progress (does not control QuizService)."""
from __future__ import annotations

import json
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

P2_RUNTIME_READY_STREAK = 10
RESUME_DEADLINE_SEC = 3.0
MAX_RECORDS = 100


def format_question(a2: int, a3: int, op: int) -> str:
    if op == 1:
        return f"{a2}+{a3}"
    if op == 2:
        return f"{a2}-{a3}"
    if op == 3:
        return f"{a2}‖{a3}"
    if op == 4:
        return f"{a2}末{a3}位"
    return f"{a2}?{a3}(op={op})"


@dataclass
class QuizRecord:
    timestamp: float
    quiz_key: str
    a2: int
    a3: int
    op: int
    expected_answer: int | None
    typed_answer: int | None
    submit_method: str
    submit_ok: bool
    resume_ok: bool
    stale_residue: bool
    duration_sec: float
    fail_reason: str
    result: str  # success | fail

    @property
    def question_text(self) -> str:
        return format_question(self.a2, self.a3, self.op)


@dataclass
class QuizStats:
    total_triggered: int = 0
    success: int = 0
    fail: int = 0
    streak: int = 0
    residual_count: int = 0
    last_result: str = ""
    last_fail_reason: str = ""
    p2_progress: int = 0
    p2_runtime_ready: bool = False


@dataclass
class _OpenAttempt:
    quiz_key: str
    a2: int
    a3: int
    op: int
    started_at: float
    expected_answer: int | None = None
    typed_answer: int | None = None
    submit_method: str = "postmessage"
    submit_ok: bool = False
    submit_at: float | None = None
    cleared_at: float | None = None
    stale_residue: bool = False
    awaiting_resume: bool = False


class QuizRuntimeTracker:
    """In-memory quiz observability; optional JSONL append."""

    def __init__(
        self,
        *,
        jsonl_path: Path | None = None,
        log_fn: Callable[[str], None] | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._records: deque[QuizRecord] = deque(maxlen=MAX_RECORDS)
        self._stats = QuizStats()
        self._open: _OpenAttempt | None = None
        self._jsonl_path = jsonl_path
        self._log = log_fn

    def snapshot_records(self) -> list[QuizRecord]:
        with self._lock:
            return list(self._records)

    def snapshot_stats(self) -> QuizStats:
        with self._lock:
            return QuizStats(**asdict(self._stats))

    def on_quiz_detected(
        self,
        *,
        quiz_key: str,
        a2: int,
        a3: int,
        op: int,
        now: float | None = None,
    ) -> None:
        t = float(now if now is not None else time.time())
        with self._lock:
            self._stats.total_triggered += 1
            if self._open is not None:
                prev = self._open
                if prev.quiz_key != str(quiz_key):
                    if prev.submit_ok and prev.awaiting_resume:
                        self._finalize_locked(prev, t, resume_ok=True)
                    elif not prev.submit_ok:
                        self._finalize_locked(prev, t, fail_reason="superseded_by_new_quiz")
                    else:
                        self._finalize_locked(
                            prev,
                            t,
                            resume_ok=bool(prev.submit_ok),
                            fail_reason="superseded_by_new_quiz",
                        )
            self._open = _OpenAttempt(
                quiz_key=str(quiz_key),
                a2=int(a2),
                a3=int(a3),
                op=int(op),
                started_at=t,
            )

    def on_answer_computed(self, *, expected_answer: int, now: float | None = None) -> None:
        with self._lock:
            if self._open is None:
                return
            self._open.expected_answer = int(expected_answer)

    def on_submit_attempt(
        self,
        *,
        expected_answer: int,
        typed_answer: int,
        submit_ok: bool,
        submit_method: str = "postmessage",
        now: float | None = None,
    ) -> None:
        t = float(now if now is not None else time.time())
        with self._lock:
            if self._open is None:
                return
            self._open.expected_answer = int(expected_answer)
            self._open.typed_answer = int(typed_answer)
            self._open.submit_method = str(submit_method)
            self._open.submit_ok = bool(submit_ok)
            self._open.submit_at = t
            if not submit_ok:
                self._finalize_locked(self._open, t, fail_reason="submit_failed")

    def on_quiz_inactive(self, *, now: float | None = None) -> None:
        t = float(now if now is not None else time.time())
        with self._lock:
            if self._open is None:
                return
            if not self._open.submit_ok:
                return
            self._open.cleared_at = t
            self._open.awaiting_resume = True

    def on_quiz_abandoned(self, *, now: float | None = None, fail_reason: str = "cleared_before_submit") -> None:
        t = float(now if now is not None else time.time())
        with self._lock:
            if self._open is None or self._open.submit_ok:
                return
            self._finalize_locked(self._open, t, fail_reason=fail_reason)

    def on_stale_detected(self, *, quiz_key: str = "", now: float | None = None) -> None:
        t = float(now if now is not None else time.time())
        with self._lock:
            self._stats.residual_count += 1
            if self._open is None:
                return
            self._open.stale_residue = True
            self._finalize_locked(self._open, t, fail_reason="stale_residue")

    def tick_resume_check(
        self,
        *,
        runner_running: bool,
        pause_active: bool,
        now: float | None = None,
    ) -> None:
        t = float(now if now is not None else time.time())
        with self._lock:
            att = self._open
            if att is None or not att.awaiting_resume or att.cleared_at is None:
                return
            # Pause token cleared is enough; bus may still be PAUSED_QUIZ for one manager tick.
            resume_ok = bool(not pause_active)
            elapsed = t - float(att.cleared_at)
            if resume_ok:
                self._finalize_locked(att, t, resume_ok=True)
                return
            if elapsed >= RESUME_DEADLINE_SEC:
                self._finalize_locked(att, t, resume_ok=False, fail_reason="resume_timeout")

    def _finalize_locked(
        self,
        att: _OpenAttempt,
        now: float,
        *,
        resume_ok: bool = False,
        fail_reason: str = "",
    ) -> None:
        duration = max(0.0, now - att.started_at)
        stale = bool(att.stale_residue)
        submit_ok = bool(att.submit_ok)
        cleared = att.cleared_at is not None

        if (
            submit_ok
            and cleared
            and resume_ok
            and not stale
            and not fail_reason
        ):
            result = "success"
            reason = ""
            self._stats.success += 1
            self._stats.streak += 1
            self._stats.last_result = "success"
            self._stats.last_fail_reason = ""
        else:
            result = "fail"
            if not fail_reason:
                if not submit_ok:
                    reason = "submit_failed"
                elif stale:
                    reason = "stale_residue"
                elif not cleared:
                    reason = "quiz_not_cleared"
                elif not resume_ok:
                    reason = "resume_timeout"
                else:
                    reason = "unknown"
            else:
                reason = fail_reason
            self._stats.fail += 1
            self._stats.streak = 0
            self._stats.last_result = "fail"
            self._stats.last_fail_reason = reason

        self._stats.p2_progress = min(self._stats.success, P2_RUNTIME_READY_STREAK)
        self._stats.p2_runtime_ready = self._stats.streak >= P2_RUNTIME_READY_STREAK

        rec = QuizRecord(
            timestamp=now,
            quiz_key=att.quiz_key,
            a2=att.a2,
            a3=att.a3,
            op=att.op,
            expected_answer=att.expected_answer,
            typed_answer=att.typed_answer,
            submit_method=att.submit_method,
            submit_ok=submit_ok,
            resume_ok=bool(resume_ok),
            stale_residue=stale,
            duration_sec=round(duration, 2),
            fail_reason=reason if result == "fail" else "",
            result=result,
        )
        self._records.append(rec)
        self._open = None
        self._append_jsonl_locked(rec)
        if self._log:
            self._log(
                f"[V2_QUIZ_TRACK] result={result} key={rec.quiz_key} "
                f"q={rec.question_text} ans={rec.expected_answer} "
                f"submit={submit_ok} resume={resume_ok} stale={stale} "
                f"dur={rec.duration_sec}s streak={self._stats.streak} "
                f"p2={self._stats.p2_progress}/{P2_RUNTIME_READY_STREAK}"
            )

    def _append_jsonl_locked(self, rec: QuizRecord) -> None:
        if self._jsonl_path is None:
            return
        try:
            self._jsonl_path.parent.mkdir(parents=True, exist_ok=True)
            row = asdict(rec)
            row["question_text"] = rec.question_text
            with self._jsonl_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError:
            pass
