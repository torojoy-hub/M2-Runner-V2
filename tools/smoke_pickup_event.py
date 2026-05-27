# -*- coding: utf-8 -*-
"""P4-B: event-driven pickup smoke (no game, no scan_ground)."""
from __future__ import annotations

import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.event_bus import EventBus, MonsterKilledEvent
from runner_v2.pickup_events import PendingPickupEvent, filter_items_near_death
from runner_v2.services.pickup_service import PickupService


class _FakeGroundItem:
    def __init__(self, gid: int, x: float, y: float, config_id: int = 1):
        self.ground_id = gid
        self.x = x
        self.y = y
        self.config_id = config_id
        self.dist_sq = 0


def test_filter_radius() -> None:
    items = [
        _FakeGroundItem(1, 100.0, 100.0),
        _FakeGroundItem(2, 150.0, 100.0),
        _FakeGroundItem(3, 300.0, 300.0),
    ]
    local = filter_items_near_death(items, death_x=100.0, death_y=100.0, radius=100.0)
    gids = {i.ground_id for i in local}
    assert 1 in gids
    assert 2 in gids
    assert 3 not in gids


def test_pending_delay() -> None:
    t0 = 1000.0
    ev = PendingPickupEvent.from_death(
        monster_id=0x100,
        death_x=10.0,
        death_y=20.0,
        death_time=t0,
        target_name="mob",
        drop_delay_sec=0.5,
        ttl_sec=5.0,
    )
    assert ev.scan_after == t0 + 0.5
    assert ev.expires_at == t0 + 5.0
    assert not ev.scanned


def test_event_enqueue_no_scan_before_delay() -> None:
    bus = EventBus()
    svc = PickupService(
        cfg={
            "auto_pickup_enabled": True,
            "pickup_trigger_mode": "on_monster_death",
            "pickup_drop_delay_sec": 0.5,
            "pickup_event_ttl_sec": 5.0,
            "pickup_global_scan_enabled": False,
        },
        combat=SimpleNamespace(pickup_helper=None),
        bus=bus,
        writer=None,
        log=lambda _m: None,
    )
    svc.start()
    bus.publish_monster_killed(
        MonsterKilledEvent(
            monster_id=0xABCD,
            x=100.0,
            y=200.0,
            timestamp=1000.0,
            target_name="test",
        )
    )
    assert svc.pending_count == 1
    svc.tick(SimpleNamespace(), 1000.2)
    assert svc.scan_count == 0
    assert svc.pending_count == 1


def test_ttl_expires_without_scan() -> None:
    bus = EventBus()
    svc = PickupService(
        cfg={
            "auto_pickup_enabled": True,
            "pickup_trigger_mode": "on_monster_death",
            "pickup_drop_delay_sec": 0.0,
            "pickup_event_ttl_sec": 1.0,
            "pickup_global_scan_enabled": False,
        },
        combat=SimpleNamespace(pickup_helper=None),
        bus=bus,
        writer=None,
        log=lambda _m: None,
    )
    svc.start()
    bus.publish_monster_killed(
        MonsterKilledEvent(monster_id=1, x=0.0, y=0.0, timestamp=1000.0)
    )
    svc.tick(SimpleNamespace(), 1002.0)
    assert svc.pending_count == 0


def test_disabled_no_queue() -> None:
    bus = EventBus()
    svc = PickupService(
        cfg={"auto_pickup_enabled": False},
        combat=None,
        bus=bus,
        writer=None,
        log=lambda _m: None,
    )
    svc.start()
    bus.publish_monster_killed(
        MonsterKilledEvent(monster_id=1, x=0.0, y=0.0, timestamp=time.time())
    )
    assert svc.pending_count == 0


def test_kill_info_dataclass() -> None:
    from runner_v2.core.combat_fsm import MonsterKillInfo

    ki = MonsterKillInfo(monster_id=0x10, x=1.0, y=2.0, timestamp=3.0, target_name="a")
    assert ki.monster_id == 0x10


def main() -> int:
    test_filter_radius()
    test_pending_delay()
    test_event_enqueue_no_scan_before_delay()
    test_ttl_expires_without_scan()
    test_disabled_no_queue()
    test_kill_info_dataclass()
    print("smoke_pickup_event: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
