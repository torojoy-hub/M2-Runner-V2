# -*- coding: utf-8 -*-
"""C-005: SupplyService in ServiceManager; runner_loop has no supply blocking."""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "runner_v2"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.event_bus import EventBus, RunnerState, SnapshotTick
from runner_v2.manager import PauseTokenManager, ServiceManager
from runner_v2.runner_loop import BusRunnerLoop
from runner_v2.services.combat_service import CombatService
from runner_v2.services.supply_service import SupplyService


def test_runner_loop_no_supply() -> None:
    text = (RUNNER / "runner_loop.py").read_text(encoding="utf-8")
    assert "self.supply" not in text
    assert "PAUSED_SUPPLY" not in text
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "run_once":
            returns = [n for n in ast.walk(node) if isinstance(n, ast.Return)]
            assert len(returns) == 1, "run_once should only return on stop check"


def test_supply_service_pause_token_blocks_combat() -> None:
    bus = EventBus()
    bus.set_runner_state(RunnerState.RUNNING, "test")
    pause = PauseTokenManager()
    combat_ticks: list[float] = []

    class _Combat:
        running = True
        paused_for_dialog = False

        def tick(self, snap) -> None:
            combat_ticks.append(1)

        def pause_for_dialog(self, cls_name: str = "supply") -> None:
            _ = cls_name
            self.paused_for_dialog = True

        def resume_from_dialog(self) -> None:
            self.paused_for_dialog = False

    class _SupplyMgr:
        state = type("S", (), {"state": "RETURN_TOWN"})()

        def tick(self, snap=None) -> bool:
            return True

    svc = SupplyService(
        cfg_getter=lambda: {"supply_enabled": True, "supply_max_duration_sec": 300.0},
        mem=None,
        win=None,
        combat=_Combat(),
        bus=bus,
        writer=None,
        log=lambda *_: None,
        pause_tokens=pause,
    )
    svc._mgr = _SupplyMgr()  # type: ignore[assignment]

    mgr = ServiceManager(
        {},
        bus=bus,
        writer=None,
        mem=None,
        combat=_Combat(),
        log=lambda *_: None,
        services=[svc, CombatService(combat=_Combat(), bus=bus, pause_tokens=pause)],
    )
    mgr.pause_tokens = pause
    mgr.tick(SnapshotTick())
    assert pause.is_paused()
    assert bus.runner_state == RunnerState.PAUSED_SUPPLY
    assert combat_ticks == []


def test_app_registers_supply_service() -> None:
    text = (RUNNER / "app.py").read_text(encoding="utf-8")
    assert "SupplyService" in text
    assert "supply=self.supply" not in text


def test_runner_loop_importable() -> None:
    loop = BusRunnerLoop({}, EventBus(), radar=object(), combat=None, writer=None, mem=None, log=lambda *_: None)
    assert loop.manager is None


def main() -> int:
    test_runner_loop_no_supply()
    test_supply_service_pause_token_blocks_combat()
    test_app_registers_supply_service()
    test_runner_loop_importable()
    print("smoke_c005_supply_service: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
