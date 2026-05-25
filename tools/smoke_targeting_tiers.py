# -*- coding: utf-8 -*-
"""Smoke: P0–P4 priority target tiers."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.core.contracts.types import MonsterRecord
from runner_v2.core.targeting import (
    AttackTierPolicy,
    TargetingPolicy,
    pick_by_priority_tiers,
)


def _tier() -> AttackTierPolicy:
    return AttackTierPolicy(
        p0_force_names=frozenset({"boss鼠"}),
        aggressive_names=frozenset({"主动怪"}),
        p1_aggressive_dist=300,
        p2_dist=400,
        p3_dist=800,
        p4_dist=1200,
    )


def main() -> int:
    pol = TargetingPolicy(use_priority_tiers=True, tier_policy=_tier(), max_dist=1200.0)

    # P0: forced name at 500 (within p0 max 1200)
    m0 = [
        MonsterRecord(monster_id=1, obj=1, x=500.0, y=0.0, hp=10, name="Boss鼠"),
        MonsterRecord(monster_id=2, obj=2, x=50.0, y=0.0, hp=10, name="主动怪"),
    ]
    p0 = pick_by_priority_tiers(m0, 0.0, 0.0, pol)
    assert p0.reason == "P0" and p0.monster and p0.monster.monster_id == 1

    # P1: aggressive 250 beats passive 100
    m1 = [
        MonsterRecord(monster_id=3, obj=3, x=100.0, y=0.0, hp=10, name="路人"),
        MonsterRecord(monster_id=4, obj=4, x=250.0, y=0.0, hp=10, name="主动怪"),
    ]
    p1 = pick_by_priority_tiers(m1, 0.0, 0.0, pol)
    assert p1.reason == "P1" and p1.monster.monster_id == 4

    # P2: passive at 350
    m2 = [MonsterRecord(monster_id=5, obj=5, x=350.0, y=0.0, hp=10, name="路人")]
    p2 = pick_by_priority_tiers(m2, 0.0, 0.0, pol)
    assert p2.reason == "P2"

    # P3: 600
    m3 = [MonsterRecord(monster_id=6, obj=6, x=600.0, y=0.0, hp=10, name="路人")]
    p3 = pick_by_priority_tiers(m3, 0.0, 0.0, pol)
    assert p3.reason == "P3"

    # P4: 1000
    m4 = [MonsterRecord(monster_id=7, obj=7, x=1000.0, y=0.0, hp=10, name="路人")]
    p4 = pick_by_priority_tiers(m4, 0.0, 0.0, pol)
    assert p4.reason == "P4"

    # Too far for P4
    m5 = [MonsterRecord(monster_id=8, obj=8, x=1300.0, y=0.0, hp=10, name="路人")]
    p5 = pick_by_priority_tiers(m5, 0.0, 0.0, pol)
    assert p5.monster is None

    print("smoke_targeting_tiers: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
