# -*- coding: utf-8 -*-
"""Smoke test for Module 6 targeting (no game attach)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.core.contracts.types import MonsterRecord
from runner_v2.core.targeting import TargetingPolicy, pick_nearest, pick_shared_or_nearest


def main() -> int:
    monsters = [
        MonsterRecord(monster_id=3, obj=0, x=10.0, y=0.0, hp=50, alive=True),
        MonsterRecord(monster_id=1, obj=0, x=5.0, y=0.0, hp=50, alive=True),
        MonsterRecord(monster_id=2, obj=0, x=500.0, y=0.0, hp=50, alive=True),
        MonsterRecord(monster_id=4, obj=0, x=2.0, y=0.0, hp=0, alive=True),
    ]
    pick = pick_nearest(monsters, 0.0, 0.0, TargetingPolicy(max_dist=100.0))
    assert pick.monster is not None
    assert pick.monster.monster_id == 1
    assert pick.reason == "nearest"
    assert pick.candidates == 2

    pick2 = pick_shared_or_nearest(
        monsters,
        0.0,
        0.0,
        3,
        TargetingPolicy(max_dist=100.0),
    )
    assert pick2.monster is not None
    assert pick2.monster.monster_id == 3
    assert pick2.reason == "shared_target"

    print("smoke_targeting: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
