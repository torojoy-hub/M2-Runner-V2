# -*- coding: utf-8 -*-
"""Smoke: only P0 can preempt a locked target; HP-stall switch still works outside M2 auto."""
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
        max_dist=600,
        use_priority_tiers=True,
        tier_policy=AttackTierPolicy(
            p0_force_names=frozenset({"boss"}),
            p1_dist=100,
            p15_dist=200,
            p2_dist=300,
            p3_dist=400,
            p4_dist=500,
            p5_dist=600,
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
        kill_stale_hp_sec=0.0,
    )

    snap1 = RuntimeSnapshot(
        tick_id=1,
        player=player,
        monsters=[MonsterRecord(monster_id=0xA, obj=1, x=150.0, y=0.0, hp=500, name="mob")],
    )
    r1 = fsm.tick(snap1)
    assert r1.attack_attempted and fsm.state == CombatFsmState.WAIT_DEATH

    snap2 = RuntimeSnapshot(
        tick_id=2,
        player=player,
        monsters=[
            MonsterRecord(monster_id=0xA, obj=1, x=150.0, y=0.0, hp=480, name="mob"),
            MonsterRecord(monster_id=0xB, obj=2, x=50.0, y=0.0, hp=200, name="near"),
        ],
    )
    r2 = fsm.tick(snap2)
    assert r2.blocked_reason == "waiting_death", r2.blocked_reason
    assert fsm.locked_target_id == 0xA

    snap3 = RuntimeSnapshot(
        tick_id=3,
        player=player,
        monsters=[
            MonsterRecord(monster_id=0xA, obj=1, x=150.0, y=0.0, hp=450, name="mob"),
            MonsterRecord(monster_id=0xC, obj=3, x=500.0, y=0.0, hp=1000, name="boss"),
        ],
    )
    r3 = fsm.tick(snap3)
    assert "preempt_P0" == (r3.blocked_reason or ""), r3.blocked_reason
    assert r3.attack_attempted and r3.target_id == 0xC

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
    snap4 = RuntimeSnapshot(
        tick_id=4,
        player=player,
        monsters=[MonsterRecord(monster_id=0xD, obj=4, x=120.0, y=0.0, hp=500, name="mob")],
    )
    assert fsm2.tick(snap4).attack_attempted
    time.sleep(1.05)
    snap5 = RuntimeSnapshot(
        tick_id=5,
        player=player,
        monsters=[
            MonsterRecord(monster_id=0xD, obj=4, x=120.0, y=0.0, hp=500, name="mob"),
            MonsterRecord(monster_id=0xE, obj=5, x=180.0, y=0.0, hp=500, name="mob2"),
        ],
    )
    r5 = fsm2.tick(snap5)
    assert r5.blocked_reason == "hp_stall_switch", r5.blocked_reason

    print("smoke_combat_switch: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
