# -*- coding: utf-8 -*-
"""Smoke: specified P0 + distance-band target tiers."""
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
        p0_force_names=frozenset({"boss"}),
        p1_dist=100,
        p15_dist=200,
        p2_dist=300,
        p3_dist=400,
        p4_dist=500,
        p5_dist=600,
    )


def _m(mid: int, dist: float, name: str = "mob") -> MonsterRecord:
    return MonsterRecord(monster_id=mid, obj=mid, x=dist, y=0.0, hp=10, name=name)


def main() -> int:
    pol = TargetingPolicy(use_priority_tiers=True, tier_policy=_tier(), max_dist=600.0)

    p0 = pick_by_priority_tiers([_m(1, 500.0, "boss"), _m(2, 20.0)], 0.0, 0.0, pol)
    assert p0.reason == "P0" and p0.monster and p0.monster.monster_id == 1

    assert pick_by_priority_tiers([_m(3, 99.9)], 0.0, 0.0, pol).reason == "P1"
    assert pick_by_priority_tiers([_m(4, 100.0)], 0.0, 0.0, pol).reason == "P1.5"
    assert pick_by_priority_tiers([_m(5, 250.0)], 0.0, 0.0, pol).reason == "P2"
    assert pick_by_priority_tiers([_m(6, 350.0)], 0.0, 0.0, pol).reason == "P3"
    assert pick_by_priority_tiers([_m(7, 450.0)], 0.0, 0.0, pol).reason == "P4"
    assert pick_by_priority_tiers([_m(8, 550.0)], 0.0, 0.0, pol).reason == "P5"
    assert pick_by_priority_tiers([_m(9, 650.0)], 0.0, 0.0, pol).monster is None

    print("smoke_targeting_tiers: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
