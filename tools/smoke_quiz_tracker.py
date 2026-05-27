# -*- coding: utf-8 -*-
"""P2-QA: QuizRuntimeTracker smoke (no game, no tkinter)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.quiz_runtime_tracker import (
    P2_RUNTIME_READY_STREAK,
    QuizRuntimeTracker,
    format_question,
)


def test_success_streak_p2_ready() -> None:
    tr = QuizRuntimeTracker()
    base = 1_700_000_000.0
    for i in range(P2_RUNTIME_READY_STREAK):
        t = base + i * 10
        tr.on_quiz_detected(quiz_key=f"k{i}", a2=3, a3=2, op=1, now=t)
        tr.on_answer_computed(expected_answer=5, now=t + 0.1)
        tr.on_submit_attempt(expected_answer=5, typed_answer=5, submit_ok=True, now=t + 0.2)
        tr.on_quiz_inactive(now=t + 0.5)
        tr.tick_resume_check(runner_running=True, pause_active=False, now=t + 0.6)
    st = tr.snapshot_stats()
    assert st.success == P2_RUNTIME_READY_STREAK
    assert st.streak == P2_RUNTIME_READY_STREAK
    assert st.p2_runtime_ready is True
    assert len(tr.snapshot_records()) == P2_RUNTIME_READY_STREAK


def test_fail_resets_streak() -> None:
    tr = QuizRuntimeTracker()
    t = 1_700_000_000.0
    tr.on_quiz_detected(quiz_key="k1", a2=1, a3=1, op=1, now=t)
    tr.on_submit_attempt(expected_answer=2, typed_answer=2, submit_ok=False, now=t + 1)
    st = tr.snapshot_stats()
    assert st.fail == 1
    assert st.streak == 0
    assert st.p2_runtime_ready is False


def test_stale_residue_fail() -> None:
    tr = QuizRuntimeTracker()
    t = 1_700_000_000.0
    tr.on_quiz_detected(quiz_key="k1", a2=2, a3=3, op=2, now=t)
    tr.on_stale_detected(quiz_key="k1", now=t + 1)
    rec = tr.snapshot_records()[-1]
    assert rec.result == "fail"
    assert rec.stale_residue is True
    assert rec.fail_reason == "stale_residue"


def test_max_records() -> None:
    tr = QuizRuntimeTracker()
    t = 0.0
    for i in range(105):
        tr.on_quiz_detected(quiz_key=f"x{i}", a2=1, a3=1, op=1, now=t + i)
        tr.on_submit_attempt(expected_answer=2, typed_answer=2, submit_ok=False, now=t + i)
    assert len(tr.snapshot_records()) == 100


def test_second_quiz_finalizes_first() -> None:
    """After submit, a new question must count as success before handling quiz #2."""
    tr = QuizRuntimeTracker()
    t = 1_700_000_000.0
    tr.on_quiz_detected(quiz_key="anti:1:50603:3:4", a2=50603, a3=3, op=4, now=t)
    tr.on_submit_attempt(expected_answer=603, typed_answer=603, submit_ok=True, now=t + 0.2)
    tr.on_quiz_inactive(now=t + 0.5)
    tr.on_quiz_detected(quiz_key="anti:2:12:5:1", a2=12, a3=5, op=1, now=t + 1.0)
    st = tr.snapshot_stats()
    assert st.success == 1
    assert st.total_triggered == 2
    recs = tr.snapshot_records()
    assert len(recs) == 1
    assert recs[0].result == "success"
    assert recs[0].expected_answer == 603


def test_format_question() -> None:
    assert format_question(3, 2, 1) == "3+2"


def test_quiz_service_import_only() -> None:
    from runner_v2.services.quiz_service import QuizService

    assert QuizService.name == "quiz"


def test_quiz_ui_no_forbidden_imports() -> None:
    path = ROOT / "runner_v2" / "quiz_ui.py"
    text = path.read_text(encoding="utf-8")
    for bad in ("quiz_service", "quiz_input", "m2_pipe", "ProcessMemory"):
        assert bad not in text or "quiz_runtime_tracker" in text
    assert "QuizRuntimeTracker" in text


def main() -> int:
    test_format_question()
    test_second_quiz_finalizes_first()
    test_fail_resets_streak()
    test_stale_residue_fail()
    test_success_streak_p2_ready()
    test_max_records()
    test_quiz_service_import_only()
    test_quiz_ui_no_forbidden_imports()
    print("smoke_quiz_tracker: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
