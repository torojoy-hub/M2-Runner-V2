# -*- coding: utf-8 -*-
"""Heuristic pass/fail checklist for 实机测试 A (read-only; does not fix runtime)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOG = ROOT / "logs" / "runner_v2.log"

TYPING_RE = re.compile(r"\[V2_QUIZ\] typing answer=")
SUBMIT_RE = re.compile(r"\[V2_QUIZ\] answer submitted")
RESUME_RE = re.compile(r"\[V2_CORE\] resume from dialog")
PAUSE_DIALOG_RE = re.compile(r"\[V2_CORE\] pause dialog=")
RESIDUAL_RE = re.compile(r"\[V2_QUIZ_SVC\] residual quarantined")
SUBMIT_FAIL_RE = re.compile(r"\[V2_QUIZ_SVC\] submit failed")
WAIT_OPS_RE = re.compile(r"\[V2_QUIZ_SVC\] waiting operands")


def main() -> int:
    log_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_LOG
    if not log_path.is_file():
        print(f"FAIL: log not found: {log_path}")
        return 1

    text = log_path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()

    typing_n = len(TYPING_RE.findall(text))
    submit_n = len(SUBMIT_RE.findall(text))
    resume_n = len(RESUME_RE.findall(text))
    pause_n = len(PAUSE_DIALOG_RE.findall(text))
    residual_n = len(RESIDUAL_RE.findall(text))
    fail_n = len(SUBMIT_FAIL_RE.findall(text))
    wait_ops_n = len(WAIT_OPS_RE.findall(text))

    print(f"log: {log_path}")
    print(f"lines: {len(lines)}")
    print(f"quiz_typing: {typing_n}")
    print(f"quiz_submitted: {submit_n}")
    print(f"core_resume_dialog: {resume_n}")
    print(f"core_pause_dialog: {pause_n}")
    print(f"residual_quarantined: {residual_n}")
    print(f"submit_failed: {fail_n}")
    print(f"waiting_operands: {wait_ops_n}")
    print()

    ok = True
    if typing_n < 3:
        print("CHECK FAIL: need >= 3 quiz typing events")
        ok = False
    else:
        print("CHECK OK: >= 3 quiz typing events")

    if submit_n < 3:
        print("CHECK FAIL: need >= 3 answer submitted")
        ok = False
    else:
        print("CHECK OK: >= 3 answer submitted")

    if submit_n < typing_n:
        print("CHECK WARN: submitted < typing (possible D/E)")

    if fail_n > 0:
        print(f"CHECK WARN: {fail_n} submit failed lines (see failure type D)")

    if residual_n > 5:
        print(f"CHECK WARN: high residual quarantine count ({residual_n})")

    if wait_ops_n > 20:
        print(f"CHECK WARN: many waiting_operands ({wait_ops_n}) — stale anti_ptr?")

    print()
    if ok:
        print("check_test_a_log: PASS (heuristic; manual 2h stability still required)")
        return 0
    print("check_test_a_log: FAIL (heuristic)")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
