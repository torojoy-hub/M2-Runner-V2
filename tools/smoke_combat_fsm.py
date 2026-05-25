# -*- coding: utf-8 -*-
"""Smoke test for Module 7 combat FSM shell."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.core.combat_fsm import CombatFsm
from runner_v2.core.contracts.types import (
    CombatFsmState,
    MonsterRecord,
    PlayerState,
    RuntimeSnapshot,
)
from runner_v2.core.targeting import TargetingPolicy


def main() -> int:
    snap = RuntimeSnapshot(
        tick_id=1,
        player=PlayerState(x=0.0, y=0.0, ok=True, current_target_id=0),
        monsters=[
            MonsterRecord(monster_id=0x1001, obj=1, x=10.0, y=0.0, hp=100, alive=True),
            MonsterRecord(monster_id=0x1002, obj=2, x=3.0, y=0.0, hp=80, alive=True),
        ],
    )
    fsm = CombatFsm(policy=TargetingPolicy(max_dist=50.0), attack_contract_ready=False)
    r1 = fsm.tick(snap)
    assert r1.state == CombatFsmState.ATTACKING
    assert r1.target_id == 0x1002
    assert r1.blocked_reason == "attack_contract_disabled"
    assert r1.attack_attempted is False

    fsm.pause("test")
    r2 = fsm.tick(snap)
    assert r2.state == CombatFsmState.PAUSED

    fsm.resume()
    gone = RuntimeSnapshot(
        tick_id=2,
        player=snap.player,
        monsters=[],
    )
    r3 = fsm.tick(gone)
    assert r3.state == CombatFsmState.IDLE

    print("smoke_combat_fsm: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
