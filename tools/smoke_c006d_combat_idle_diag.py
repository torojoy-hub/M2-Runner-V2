# -*- coding: utf-8 -*-
"""C-006D: combat skip / target-none diagnostics + stale running recovery."""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.core.combat_fsm import CombatFsm, NullAttackGateway
from runner_v2.core.contracts.types import MonsterRecord, PlayerState, RuntimeSnapshot
from runner_v2.event_bus import EventBus, RunnerState, SnapshotTick
from runner_v2.manager import PauseTokenManager, ServiceManager
from runner_v2.services.combat_service import CombatService


def test_combat_skip_not_running() -> None:
    logs: list[str] = []

    class _Combat:
        running = False
        state = "IDLE"
        paused_for_dialog = False
        log = logs.append

        def tick(self, snap):
            raise AssertionError("must not tick")

    svc = CombatService(combat=_Combat(), bus=EventBus(), pause_tokens=PauseTokenManager())
    svc.tick(SnapshotTick(), time.time())
    assert any("reason=not_running" in x for x in logs)


def test_target_none_log() -> None:
    logs: list[str] = []
    fsm = CombatFsm(
        attack_gateway=NullAttackGateway(),
        attack_contract_ready=False,
        log=logs.append,
    )
    m = MonsterRecord(monster_id=0x1001, obj=1, x=1000.0, y=0.0, hp=100, max_hp=100, alive=True, dist=999999.0)
    snap = RuntimeSnapshot(player=PlayerState(ok=True, x=0.0, y=0.0), monsters=[m])
    fsm.log_target_none(snap, "no_candidates")
    assert any("[V2_TARGET_NONE]" in x and "nearest_dist=" in x for x in logs)


def test_stale_running_recovery() -> None:
    logs: list[str] = []

    class _Combat:
        running = False
        state = "IDLE"
        paused_for_dialog = False
        _fsm = object()

        def tick(self, snap):
            pass

    bus = EventBus()
    bus.set_runner_state(RunnerState.RUNNING, "test")
    combat = _Combat()
    mgr = ServiceManager(
        {},
        bus=bus,
        writer=None,
        mem=None,
        combat=combat,
        log=logs.append,
        services=[],
    )
    mgr.services = [
        CombatService(combat=combat, bus=bus, pause_tokens=mgr.pause_tokens),
    ]
    mgr._recover_stale_combat(time.time())
    assert combat.running is True
    assert any("[V2_COMBAT_RECOVER]" in x for x in logs)


def main() -> int:
    test_combat_skip_not_running()
    test_target_none_log()
    test_stale_running_recovery()
    print("smoke_c006d_combat_idle_diag: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
