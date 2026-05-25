# -*- coding: utf-8 -*-
"""Smoke: tier preempt + HP stall target switch."""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.core.combat_fsm import CombatFsm
from runner_v2.core.combat_gateway import RecordingAttackGateway
from runner_v2.core.contracts.types import CombatFsmState, MonsterRecord, PlayerState, RuntimeSnapshot
from runner_v2.core.targeting import AttackTierPolicy, TargetingPolicy


def _policy() -> TargetingPolicy:
    return TargetingPolicy(
        use_priority_tiers=True,
        tier_policy=AttackTierPolicy(
            aggressive_names=frozenset({"主动怪"}),
            p1_aggressive_dist=300,
            p2_dist=400,
            p3_dist=800,
            p4_dist=1200,
        ),
    )


def main() -> int:
    player = PlayerState(x=0.0, y=0.0, ok=True)
    gw = RecordingAttackGateway()
    fsm = CombatFsm(
        policy=_policy(),
        attack_gateway=gw,
        attack_contract_ready=True,
        global_attack_interval_sec=0.0,
        preempt_higher_tier=True,
        hp_stall_switch_dist=200,
        hp_stall_switch_sec=1.0,
        kill_stale_hp_sec=0.0,
    )

    snap1 = RuntimeSnapshot(
        tick_id=1,
        player=player,
        monsters=[
            MonsterRecord(monster_id=0xA, obj=1, x=150.0, y=0.0, hp=500, name="路人"),
        ],
    )
    r1 = fsm.tick(snap1)
    assert r1.attack_attempted and fsm.state == CombatFsmState.WAIT_DEATH

    snap2 = RuntimeSnapshot(
        tick_id=2,
        player=player,
        monsters=[
            MonsterRecord(monster_id=0xA, obj=1, x=150.0, y=0.0, hp=480, name="路人"),
            MonsterRecord(monster_id=0xB, obj=2, x=80.0, y=0.0, hp=200, name="主动怪"),
        ],
    )
    r2 = fsm.tick(snap2)
    assert "preempt_" in (r2.blocked_reason or ""), r2.blocked_reason
    assert r2.attack_attempted and r2.target_id == 0xB

    gw2 = RecordingAttackGateway()
    fsm2 = CombatFsm(
        policy=_policy(),
        attack_gateway=gw2,
        attack_contract_ready=True,
        global_attack_interval_sec=0.0,
        hp_stall_switch_dist=200,
        hp_stall_switch_sec=1.0,
        hp_stall_min_attacks=1,
        hp_stall_enabled=True,
        kill_stale_hp_sec=0.0,
    )
    snap3 = RuntimeSnapshot(
        tick_id=1,
        player=player,
        monsters=[MonsterRecord(monster_id=0xC, obj=3, x=50.0, y=0.0, hp=1000, name="路人")],
    )
    fsm2.tick(snap3)
    assert len(gw2.calls) == 1
    time.sleep(1.05)
    fsm2.tick(snap3)
    assert fsm2.locked_target_id == 0
    assert len(gw2.calls) == 1
    assert 0xC in fsm2._stall_blacklist

    print("smoke_combat_switch: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
