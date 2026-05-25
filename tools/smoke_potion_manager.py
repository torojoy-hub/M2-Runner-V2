# -*- coding: utf-8 -*-
"""Smoke test for Module 8 PotionManager shell."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.core.contracts.types import InventorySlot, PlayerState, PotionResult, RuntimeSnapshot
from runner_v2.core.offsets import ItemFilterIds
from runner_v2.core.potion_manager import PotionManagerShell, PotionPolicy


class MockPotionGateway:
    def use_by_instance(self, instance_id: int) -> PotionResult:
        return PotionResult(ok=True, path="0x00A20920", detail=f"used {instance_id:#x}")


def main() -> int:
    snap = RuntimeSnapshot(
        player=PlayerState(hp=100, mp=300, ok=True),
        inventory=[
            InventorySlot(
                slot_index=0,
                item_addr=0x1000,
                instance_id=0x03ED21AD,
                config_id=ItemFilterIds.RED_POTION,
                count=10,
            ),
        ],
    )
    mgr = PotionManagerShell(
        policy=PotionPolicy(hp_threshold=150, use_cooldown_sec=0.0),
        potion_execution_wired=False,
    )
    r = mgr.tick(snap)
    assert r.kind == "HP"
    assert r.instance_id == 0x03ED21AD
    assert r.config_id == ItemFilterIds.RED_POTION
    assert r.blocked_reason == "potion execution wiring pending"
    assert r.attempted is False

    mgr2 = PotionManagerShell(
        policy=PotionPolicy(hp_threshold=150, use_cooldown_sec=0.0),
        gateway=MockPotionGateway(),
        potion_execution_wired=True,
    )
    r_use = mgr2.tick(snap)
    assert r_use.attempted and r_use.ok

    snap2 = RuntimeSnapshot(
        player=PlayerState(hp=200, mp=300, ok=True),
        inventory=snap.inventory,
    )
    r2 = mgr.tick(snap2)
    assert r2.blocked_reason == "thresholds_ok"

    print("smoke_potion_manager: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
