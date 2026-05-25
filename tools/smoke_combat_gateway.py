# -*- coding: utf-8 -*-
"""Smoke: CombatFsm + RecordingAttackGateway / disabled contract."""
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
    snap = RuntimeSnapshot(
        tick_id=1,
        player=PlayerState(x=0.0, y=0.0, ok=True),
        monsters=[
            MonsterRecord(monster_id=0x2001, obj=1, x=5.0, y=0.0, hp=50, alive=True),
        ],
    )
    gw = RecordingAttackGateway()

    fsm_off = CombatFsm(
        policy=TargetingPolicy(max_dist=100.0),
        attack_gateway=gw,
        attack_contract_ready=False,
    )
    r0 = fsm_off.tick(snap)
    assert r0.attack_attempted is False
    assert len(gw.calls) == 0
    assert r0.blocked_reason == "attack_contract_disabled"

    fsm_on = CombatFsm(
        policy=TargetingPolicy(max_dist=100.0),
        attack_gateway=gw,
        attack_contract_ready=True,
        global_attack_interval_sec=0.0,
    )
    r1 = fsm_on.tick(snap)
    assert r1.attack_attempted is True
    assert len(gw.calls) == 1
    assert gw.calls[0][0] == 0x2001

    r2 = fsm_on.tick(snap)
    assert len(gw.calls) == 1
    assert r2.state == CombatFsmState.WAIT_DEATH
    assert r2.attack_attempted is False

    print("smoke_combat_gateway: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
