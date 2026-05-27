#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Smoke: quiz pause clears after submit + dialog close (no game)."""
from __future__ import annotations

import sys
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.event_bus import DialogSnapshot, RunnerState, SnapshotTick  # noqa: E402
from runner_v2.manager import PauseTokenManager, ServiceManager  # noqa: E402
from runner_v2.services.quiz_service import QuizService  # noqa: E402


class FakeBus:
    runner_state = RunnerState.RUNNING

    def set_runner_state(self, state, _reason: str = "") -> None:
        self.runner_state = state


class FakeCombat:
    def __init__(self) -> None:
        self.running = True
        self.state = "RUNNING"
        self.paused_for_dialog = False

    def pause_for_dialog(self, _cls: str = "") -> None:
        self.paused_for_dialog = True
        self.running = False
        self.state = "PAUSED_DIALOG_P0"

    def resume_from_dialog(self) -> None:
        self.paused_for_dialog = False
        self.running = True
        self.state = "RUNNING"


class FakeGateway:
    def __init__(self, writer: "FakeWriter") -> None:
        self._writer = writer

    def read_dialog(self) -> DialogSnapshot:
        return self._writer.fresh_dialog()

    def read_quiz_capture(self):
        return (0, 0, 0)


class FakeWriter:
    def __init__(self) -> None:
        self._closed = False
        self.gateway = FakeGateway(self)
        self.refresh_calls = 0

    def fresh_dialog(self) -> DialogSnapshot:
        if self._closed:
            return DialogSnapshot(quiz_active=False, countdown=0, anti_ptr=0)
        return DialogSnapshot(
            quiz_active=True,
            countdown=30,
            anti_ptr=0x2000,
            a2=3,
            a3=2,
            op=1,
        )

    def force_dialog_refresh(self) -> None:
        self.refresh_calls += 1

    def run_pipe(self, fn, timeout: float = 1.0):
        return fn()


def _snap(dlg: DialogSnapshot) -> SnapshotTick:
    return SnapshotTick(tick_id=1, ts=time.time(), dialog=dlg)


def main() -> int:
    cfg = {
        "dialog_p0_enabled": True,
        "dialog_auto_answer_enabled": True,
        "dialog_post_submit_clear_sec": 0.05,
        "dialog_max_pause_sec": 25.0,
        "dialog_residual_ignore_sec": 60.0,
    }
    logs: list[str] = []
    bus = FakeBus()
    combat = FakeCombat()
    writer = FakeWriter()
    pause = PauseTokenManager()

    dlg_active = DialogSnapshot(
        quiz_active=True, countdown=30, anti_ptr=0x2000, a2=3, a3=2, op=1
    )

    svc = QuizService(
        cfg=cfg,
        pause_tokens=pause,
        bus=bus,
        mem=type("M", (), {"pid": 1234})(),
        writer=writer,
        log=logs.append,
    )

    mgr = ServiceManager(
        cfg,
        bus=bus,
        writer=writer,
        mem=None,
        combat=combat,
        log=logs.append,
        services=[svc],
    )
    mgr.pause_tokens = pause

    with patch("runner_v2.services.quiz_service.type_and_submit_answer", return_value=True):
        mgr.tick(_snap(dlg_active))
        assert pause.is_paused(), "pause during active quiz"
        assert combat.state == "PAUSED_DIALOG_P0"
        assert bus.runner_state == RunnerState.PAUSED_QUIZ

        writer._closed = True
        time.sleep(0.08)
        mgr.tick(_snap(dlg_active))

    assert not pause.is_paused(), "pause token must be released"
    assert combat.state == "RUNNING", f"combat stuck at {combat.state}"
    assert combat.running is True
    assert bus.runner_state == RunnerState.RUNNING
    assert svc._typed_key is None

    print("[SMOKE_QUIZ_PAUSE] all checks passed", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
