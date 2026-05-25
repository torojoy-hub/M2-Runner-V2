# -*- coding: utf-8 -*-
"""Smoke: pick nearest -> one attack -> monster gone -> IDLE."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.core.combat_fsm import CombatFsm, CombatFsmState
from runner_v2.core.combat_gateway import RecordingAttackGateway
from runner_v2.core.contracts.types import MonsterRecord, PlayerState, RuntimeSnapshot
from runner_v2.core.targeting import TargetingPolicy


def main() -> int:
    player = PlayerState(x=0.0, y=0.0, ok=True)
    snap1 = RuntimeSnapshot(
        tick_id=1,
        player=player,
        monsters=[
            MonsterRecord(monster_id=0x1001, obj=1, x=20.0, y=0.0, hp=100, alive=True),
            MonsterRecord(monster_id=0x1002, obj=2, x=3.0, y=0.0, hp=80, alive=True),
        ],
    )
    gw = RecordingAttackGateway()
    fsm = CombatFsm(
        policy=TargetingPolicy(max_dist=50.0),
        attack_gateway=gw,
        attack_contract_ready=True,
        global_attack_interval_sec=0.0,
    )

    r1 = fsm.tick(snap1)
    assert r1.target_id == 0x1002
    assert r1.attack_attempted is True
    assert len(gw.calls) == 1
    assert gw.calls[0][0] == 0x1002

    r2 = fsm.tick(snap1)
    assert len(gw.calls) == 1
    assert r2.state == CombatFsmState.WAIT_DEATH

    snap2 = RuntimeSnapshot(tick_id=2, player=player, monsters=[])
    r3 = fsm.tick(snap2)
    assert r3.state == CombatFsmState.IDLE
    assert r3.pick_reason == "target_gone" or r3.blocked_reason == "target_cleared"

    print("smoke_combat_loop_ready: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
