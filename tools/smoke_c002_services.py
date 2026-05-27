# -*- coding: utf-8 -*-
"""C-002 smoke checks (offline, no game required)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.core.offsets import PlayerLayout, StaticRVA, StageChild
from runner_v2.core.player import PlayerReader
from runner_v2.event_bus import DialogSnapshot, EventBus, RunnerState, SnapshotTick
from runner_v2.manager import PauseTokenManager, Service, ServiceManager
from runner_v2.services.combat_service import CombatService
from runner_v2.services.pickup_service import PickupService
from runner_v2.services.potion_service import PotionService
from runner_v2.core import combat_gateway
from runner_v2.core.pipe_attack import perform_pipe_attack
from runner_v2.services.quiz_service import QuizService

GAME_BASE = 0x00400000
STAGE_SLOT = GAME_BASE + StaticRVA.STAGE
STAGE_PTR = 0x00500000
PLAYER_SYS = 0x00600000
PLAYER_OBJ = 0x00700000
UNIT = PLAYER_OBJ + PlayerLayout.ACTOR_UNIT


def _snap(*, anti: int, a2: int, op: int, cd: int = 10) -> SnapshotTick:
    return SnapshotTick(
        dialog=DialogSnapshot(
            quiz_active=True,
            countdown=cd,
            anti_ptr=anti,
            a2=a2,
            a3=1,
            op=op,
        )
    )


class _ChainMem:
    """Minimal MemoryReader for PlayerReader stage chain."""

    def __init__(self, *, primary_xy: tuple[float, float] | None, static_xy: tuple[float, float] | None):
        self._primary = primary_xy
        self._static = static_xy

    def module_base(self, name: str) -> tuple[int, int]:
        if name.lower() == "game_m2.exe":
            return GAME_BASE, 0
        return 0, 0

    def read_ptr(self, addr: int) -> int:
        if addr == STAGE_SLOT:
            return STAGE_PTR
        if addr == STAGE_PTR + StageChild.PLAYER_SYSTEM:
            return PLAYER_SYS
        if addr == PLAYER_SYS + PlayerLayout.PLAYER_OBJ_FROM_SYSTEM:
            return PLAYER_OBJ
        return 0

    def read_float(self, addr: int) -> float | None:
        if self._primary and addr == UNIT + PlayerLayout.UNIT_WORLD_X:
            return self._primary[0]
        if self._primary and addr == UNIT + PlayerLayout.UNIT_WORLD_Y:
            return self._primary[1]
        if self._static and addr == GAME_BASE + StaticRVA.PLAYER_WORLD_X_FALLBACK:
            return self._static[0]
        if self._static and addr == GAME_BASE + StaticRVA.PLAYER_WORLD_Y_FALLBACK:
            return self._static[1]
        return None


def test_pause_token_ttl() -> None:
    mgr = PauseTokenManager()
    now = 1000.0
    mgr.add(owner="quiz", reason="t", ttl_sec=1.0, now=now)
    assert mgr.is_paused(now + 0.5)
    assert not mgr.is_paused(now + 2.0)


def test_quiz_residual_no_pause() -> None:
    bus = EventBus()
    pause = PauseTokenManager()
    svc = QuizService(
        cfg={"dialog_p0_enabled": True, "dialog_auto_answer_enabled": True},
        pause_tokens=pause,
        bus=bus,
        mem=None,
        writer=None,
        log=lambda *_: None,
    )
    now = time.time()
    svc.tick(_snap(anti=0x123, a2=0, op=0), now + 3.0)
    assert not pause.is_paused(now + 3.0), "residual must not create pause token"


def test_quiz_valid_creates_pause() -> None:
    bus = EventBus()
    pause = PauseTokenManager()

    class _GW:
        def read_quiz_capture(self):
            return (12, 3, 1)

    class _Writer:
        gateway = _GW()

        def run_pipe(self, fn, timeout=1.0):
            return fn()

    class _Mem:
        pid = 1

    svc = QuizService(
        cfg={
            "dialog_p0_enabled": True,
            "dialog_auto_answer_enabled": True,
            "dialog_max_pause_sec": 25.0,
            "dialog_residual_ignore_sec": 60.0,
        },
        pause_tokens=pause,
        bus=bus,
        mem=_Mem(),
        writer=_Writer(),
        log=lambda *_: None,
    )
    now = time.time()
    svc.tick(_snap(anti=0xABC, a2=12, op=1), now)
    assert pause.is_paused(now)


def test_player_reader_primary() -> None:
    got = PlayerReader(_ChainMem(primary_xy=(123.0, 456.0), static_xy=(1.0, 2.0))).read_world_xy()
    assert got is not None
    assert got.source == "player_obj_unit_10d88"
    assert got.x == 123.0 and got.y == 456.0


def test_player_reader_static_fallback() -> None:
    got = PlayerReader(_ChainMem(primary_xy=None, static_xy=(77.0, 88.0))).read_world_xy()
    assert got is not None
    assert got.source == "static_ded268"
    assert got.x == 77.0 and got.y == 88.0


def test_manager_skips_combat_when_paused() -> None:
    bus = EventBus()
    bus.set_runner_state(RunnerState.RUNNING, "test")
    combat_ticks: list[float] = []

    class _CombatStub(Service):
        name = "combat"

        def tick(self, snap: SnapshotTick, now: float) -> None:
            combat_ticks.append(now)

    mgr = ServiceManager(
        {},
        bus=bus,
        writer=None,
        mem=None,
        combat=None,
        log=lambda *_: None,
        services=[_CombatStub()],
    )
    now = time.time()
    mgr.pause_tokens.add(owner="quiz", reason="t", ttl_sec=30.0, now=now)
    mgr.tick(SnapshotTick())
    assert combat_ticks == []


def test_potion_ticks_during_quiz_pause() -> None:
    potion_ticks: list[float] = []

    class _PotionStub(Service):
        name = "potion"

        def tick(self, snap: SnapshotTick, now: float) -> None:
            potion_ticks.append(now)

    bus = EventBus()
    mgr = ServiceManager(
        {},
        bus=bus,
        writer=None,
        mem=None,
        combat=None,
        log=lambda *_: None,
        services=[_PotionStub()],
    )
    now = time.time()
    mgr.pause_tokens.add(owner="quiz", reason="quiz", ttl_sec=30.0, now=now)
    mgr.tick(SnapshotTick())
    assert len(potion_ticks) == 1


def test_pickup_failure_no_combat_side_effects() -> None:
    bus = EventBus()
    pause = PauseTokenManager()

    class _Combat:
        locked_target_id = 0x00AB1234
        state = "IDLE"
        pickup_helper = object()

    combat = _Combat()
    before_tgt = combat.locked_target_id
    svc = PickupService(cfg={"auto_pickup_enabled": True}, combat=combat, bus=bus, writer=None, log=lambda *_: None)
    svc.tick(SnapshotTick(), time.time())
    assert combat.locked_target_id == before_tgt
    assert not pause.is_paused()


def test_pipe_attack_no_client_attack_fallback() -> None:
    class _Client:
        pass

    res = perform_pipe_attack(_Client(), 0x100)
    assert not res.ok
    assert res.detail == "attack_not_available"


def test_lock_only_gateway_removed() -> None:
    assert not hasattr(combat_gateway, "LockOnlyAttackGateway")


def test_combat_service_respects_pause_token() -> None:
    bus = EventBus()
    bus.set_runner_state(RunnerState.RUNNING, "test")
    pause = PauseTokenManager()
    ticks: list[float] = []

    class _Combat:
        running = True

        def tick(self, snap) -> None:
            ticks.append(time.time())

    now = time.time()
    pause.add(owner="quiz", reason="t", ttl_sec=30.0, now=now)
    CombatService(combat=_Combat(), bus=bus, pause_tokens=pause).tick(SnapshotTick(), now)
    assert ticks == []


def main() -> int:
    test_pause_token_ttl()
    test_quiz_residual_no_pause()
    test_quiz_valid_creates_pause()
    test_player_reader_primary()
    test_player_reader_static_fallback()
    test_manager_skips_combat_when_paused()
    test_potion_ticks_during_quiz_pause()
    test_pickup_failure_no_combat_side_effects()
    test_combat_service_respects_pause_token()
    test_pipe_attack_no_client_attack_fallback()
    test_lock_only_gateway_removed()
    print("smoke_c002_services: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
