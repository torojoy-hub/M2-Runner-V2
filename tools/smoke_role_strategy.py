# -*- coding: utf-8 -*-
"""Smoke test for Module 11 RoleStrategy shell."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.core.contracts.types import InventorySlot, PlayerState, RuntimeSnapshot
from runner_v2.core.role_strategy import RoleStrategyShell, profiles_from_config
from runner_v2.core.targeting import TargetingPolicy


def main() -> int:
    rs = RoleStrategyShell(active_role_id="ranged")
    det = rs.detect_job(RuntimeSnapshot(player=PlayerState(ok=True)))
    assert det.blocked_reason == "RoleStrategy.detect_job TODO"

    tp = rs.targeting_policy()
    assert tp.max_dist == 280.0

    pp = rs.potion_policy()
    assert pp.hp_threshold == 150

    cfg_profiles = profiles_from_config(
        {
            "class_profiles": [
                {"role_id": "archer", "max_attack_dist": 300, "ammo_config_ids": [20200], "ammo_min_count": 50},
            ]
        }
    )
    rs2 = RoleStrategyShell(profiles=cfg_profiles, active_role_id="archer")
    assert rs2.targeting_policy().max_dist == 300.0

    low = rs2.ammo_low(
        RuntimeSnapshot(
            inventory=[InventorySlot(0, 0, 1, 20200, 10)],
        )
    )
    assert low is True

    print("smoke_role_strategy: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
