# -*- coding: utf-8 -*-
"""总线契约：快照与 Intent 数据类型 + 轻量发布订阅。"""
from __future__ import annotations

from .log_util import log_exception_module

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable


SCHEMA_SNAPSHOT = "snapshot.v1"
BUS_CONTRACT_VERSION = "0.1"


class RunnerState(str, Enum):
    STOPPED = "STOPPED"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    PAUSED_QUIZ = "PAUSED_QUIZ"
    PAUSED_SUPPLY = "PAUSED_SUPPLY"
    PAUSED_USER = "PAUSED_USER"
    DEGRADED = "DEGRADED"
    STOPPING = "STOPPING"


@dataclass
class PlayerSnapshot:
    x: float = 0.0
    y: float = 0.0
    player_id: int = 0
    hp: int = 0
    mp: int = 0
    current_target_id: int = 0


@dataclass
class MonsterSnapshot:
    id: int = 0
    obj: int = 0
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    hp: int = 0
    max_hp: int = 0
    level: int = 0
    name: str = ""
    dist: float = 999999.0
    alive: bool = True


@dataclass
class DialogSnapshot:
    quiz_active: bool = False
    countdown: int = 0
    a2: int = 0
    a3: int = 0
    op: int = 0
    anti_ptr: int = 0


@dataclass
class SnapshotTick:
    tick_id: int = 0
    ts: float = 0.0
    stale: bool = False
    stale_reason: str = ""
    dll_ok: bool = False
    pipe_call_count: int = 0
    schema: str = SCHEMA_SNAPSHOT
    player: PlayerSnapshot = field(default_factory=PlayerSnapshot)
    monsters: list[MonsterSnapshot] = field(default_factory=list)
    monster_count: int = 0
    scan_source: str = ""
    scan_ms: float = 0.0
    dialog: DialogSnapshot = field(default_factory=DialogSnapshot)


@dataclass
class AttackIntent:
    target_id: int
    skill_id: int = 0
    flag: int = 0
    reason: str = ""
    tick_id: int = 0
    intent_id: int = 0


@dataclass
class PotionIntent:
    instance_id: int
    config_id: int
    kind: str = "HP"
    tick_id: int = 0
    intent_id: int = 0


@dataclass
class QuizSubmitIntent:
    answer: int
    tick_id: int = 0
    intent_id: int = 0


@dataclass
class RunnerStateChanged:
    old: RunnerState
    new: RunnerState
    reason: str = ""
    ts: float = field(default_factory=time.time)


@dataclass
class MonsterKilledEvent:
    """P4-B: combat-confirmed kill for event-driven pickup."""

    monster_id: int
    x: float
    y: float
    timestamp: float
    target_name: str = ""
    death_reason: str = ""


SnapshotHandler = Callable[[SnapshotTick], None]
StateHandler = Callable[[RunnerStateChanged], None]
MonsterKilledHandler = Callable[[MonsterKilledEvent], None]


class EventBus:
    def __init__(self):
        self._snapshot_handlers: list[SnapshotHandler] = []
        self._state_handlers: list[StateHandler] = []
        self._monster_killed_handlers: list[MonsterKilledHandler] = []
        self.latest_snapshot: SnapshotTick | None = None
        self.runner_state: RunnerState = RunnerState.STOPPED

    def subscribe_snapshot(self, handler: SnapshotHandler) -> None:
        self._snapshot_handlers.append(handler)

    def subscribe_state(self, handler: StateHandler) -> None:
        self._state_handlers.append(handler)

    def subscribe_monster_killed(self, handler: MonsterKilledHandler) -> None:
        self._monster_killed_handlers.append(handler)

    def publish_monster_killed(self, event: MonsterKilledEvent) -> None:
        for h in list(self._monster_killed_handlers):
            try:
                h(event)
            except Exception as exc:
                log_exception_module("[V2_BUS] monster_killed_handler", exc, key="mk_hdl")

    def publish_snapshot(self, snap: SnapshotTick) -> None:
        self.latest_snapshot = snap
        for h in list(self._snapshot_handlers):
            try:
                h(snap)
            except Exception as exc:
                log_exception_module("[V2_BUS] snapshot_handler", exc, key="snap_hdl")

    def set_runner_state(self, new: RunnerState, reason: str = "") -> None:
        old = self.runner_state
        if old == new:
            return
        self.runner_state = new
        ev = RunnerStateChanged(old=old, new=new, reason=reason)
        for h in list(self._state_handlers):
            try:
                h(ev)
            except Exception as exc:
                log_exception_module("[V2_BUS] state_handler", exc, key="state_hdl")

    def allows_combat(self) -> bool:
        return self.runner_state in (RunnerState.RUNNING, RunnerState.DEGRADED)

    def allows_attack_intent(self) -> bool:
        return self.runner_state == RunnerState.RUNNING

    def allows_pickup(self) -> bool:
        return self.runner_state in (RunnerState.RUNNING, RunnerState.DEGRADED)
