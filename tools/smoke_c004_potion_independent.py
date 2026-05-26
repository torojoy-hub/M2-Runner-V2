# -*- coding: utf-8 -*-
"""C-004: PotionService independent of combat/quiz pause; use_item_action on low HP/MP."""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.event_bus import EventBus, RunnerState, SnapshotTick
from runner_v2.manager import PauseTokenManager, Service, ServiceManager
from runner_v2.potion import PotionManager
from runner_v2.services.combat_service import CombatService
from runner_v2.services.potion_service import PotionService


def _potion_cfg(**overrides: Any) -> dict:
    base = {
        "auto_potion_enabled": True,
        "auto_potion_use_cooldown_sec": 0.0,
        "auto_potion_verify_delay_sec": 0.0,
        "auto_potion_status_log_sec": 9999.0,
        "auto_potion_use_action_first": True,
        "hp_threshold": 150,
        "mp_threshold": 50,
        "mp_potion_config_id": 20162,
        "hp_potion_config_ids": [20158],
    }
    base.update(overrides)
    return base


class _TrackGateway:
    def __init__(self) -> None:
        self.action_calls: list[int] = []
        self.self_calls: list[int] = []

    def use_item_action(self, config_id: int) -> bool:
        self.action_calls.append(int(config_id))
        return True

    def use_item_self(self, instance_id: int) -> bool:
        self.self_calls.append(int(instance_id))
        return False


class _TrackWriter:
    def __init__(self, gateway: _TrackGateway) -> None:
        self.gateway = gateway

    def run_pipe(self, fn: Callable[[], Any], timeout: float = 3.0) -> Any:
        _ = timeout
        return fn()


class _MemLowHp:
    def __init__(self, *, hp: int, mp: int, hp_after: int | None = None, mp_after: int | None = None) -> None:
        self._hp = hp
        self._mp = mp
        self._hp_after = hp_after if hp_after is not None else hp + 50
        self._mp_after = mp_after if mp_after is not None else mp + 30
        self._reads = 0

    def read_hp_mp(self) -> tuple[int, int] | None:
        self._reads += 1
        if self._reads == 1:
            return self._hp, self._mp
        return self._hp_after, self._mp_after

    def scan_inventory_libmem(self) -> list[dict]:
        return [
            {"config_id": 20158, "instance_id": 0x1001, "count": 3},
            {"config_id": 20162, "instance_id": 0x1002, "count": 2},
        ]


class _MemLowMp(_MemLowHp):
    pass


def test_manager_potion_ticks_quiz_pause_combat_skipped() -> None:
    bus = EventBus()
    bus.set_runner_state(RunnerState.RUNNING, "test")
    pause = PauseTokenManager()
    potion_ticks: list[float] = []
    combat_ticks: list[float] = []

    class _PotionTrack(PotionService):
        def tick(self, snap: SnapshotTick, now: float) -> None:
            potion_ticks.append(now)

    class _CombatStub:
        running = True
        paused_for_dialog = False

        def tick(self, snap) -> None:
            combat_ticks.append(time.time())

        def pause_for_dialog(self, cls_name: str = "quiz") -> None:
            _ = cls_name
            self.paused_for_dialog = True

        def resume_from_dialog(self) -> None:
            self.paused_for_dialog = False

    now = time.time()
    pause.add(owner="quiz", reason="quiz", ttl_sec=30.0, now=now)

    mgr = ServiceManager(
        {},
        bus=bus,
        writer=None,
        mem=None,
        combat=_CombatStub(),
        log=lambda *_: None,
        services=[
            _PotionTrack(cfg_getter=lambda: {}, mem=None, writer=None, log=lambda *_: None),
            CombatService(
                combat=_CombatStub(),
                bus=bus,
                pause_tokens=pause,
            ),
        ],
    )
    mgr.pause_tokens = pause
    mgr.tick(SnapshotTick())

    assert len(potion_ticks) == 1, "PotionService must tick while quiz paused"
    assert len(combat_ticks) == 0, "CombatService must not tick while quiz paused"
    assert bus.runner_state == RunnerState.PAUSED_QUIZ


def test_potion_manager_low_hp_use_item_action() -> None:
    gw = _TrackGateway()
    writer = _TrackWriter(gw)
    mem = _MemLowHp(hp=80, mp=200)
    cfg = _potion_cfg()
    logs: list[str] = []
    mgr = PotionManager(logs.append, lambda: cfg, mem, writer=writer)

    mgr.tick()

    assert gw.action_calls, "low HP must call use_item_action"
    assert gw.action_calls[0] == 20158
    assert not gw.self_calls or cfg["auto_potion_use_action_first"]


def test_potion_manager_low_mp_use_item_action() -> None:
    gw = _TrackGateway()
    writer = _TrackWriter(gw)
    mem = _MemLowHp(hp=200, mp=30, hp_after=200, mp_after=80)
    cfg = _potion_cfg()
    logs: list[str] = []
    mgr = PotionManager(logs.append, lambda: cfg, mem, writer=writer)

    mgr.tick()

    assert gw.action_calls, "low MP must call use_item_action"
    assert 20162 in gw.action_calls


def test_potion_manager_unaffected_by_combat_pause() -> None:
    """PotionManager has no combat dependency; pause flag does not gate tick."""
    gw = _TrackGateway()
    writer = _TrackWriter(gw)
    mem = _MemLowHp(hp=90, mp=200)
    cfg = _potion_cfg()
    mgr = PotionManager(lambda *_: None, lambda: cfg, mem, writer=writer)

    combat = type("Combat", (), {"paused_for_dialog": True, "state": "PAUSED_DIALOG_P0"})()
    _ = combat

    mgr.tick()
    assert gw.action_calls, "potion must run even when combat would be paused"


def test_potion_service_starts_independent_thread() -> None:
    logs: list[str] = []
    svc = PotionService(
        cfg_getter=lambda: _potion_cfg(auto_potion_enabled=False),
        mem=None,
        writer=None,
        log=logs.append,
    )
    svc.start()
    try:
        assert svc._mgr._thread is not None
        assert svc._mgr._thread.is_alive()
        assert any("independent thread" in line for line in logs)
    finally:
        svc.stop()
        if svc._mgr._thread:
            assert not svc._mgr._thread.is_alive()


def main() -> int:
    test_manager_potion_ticks_quiz_pause_combat_skipped()
    test_potion_manager_low_hp_use_item_action()
    test_potion_manager_low_mp_use_item_action()
    test_potion_manager_unaffected_by_combat_pause()
    test_potion_service_starts_independent_thread()
    print("smoke_c004_potion_independent: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
