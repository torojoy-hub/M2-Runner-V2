# -*- coding: utf-8 -*-
"""Rebuild data contracts — no game logic."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


@dataclass(frozen=True)
class StagePointers:
    stage: int = 0
    action: int = 0
    player_system: int = 0
    monster_system: int = 0
    item_system: int = 0
    trade_system: int = 0
    ok: bool = False
    reason: str = ""


@dataclass
class PlayerState:
    player_id: int = 0
    hp: int = 0
    mp: int = 0
    mode: int = 0
    x: float = 0.0
    y: float = 0.0
    current_target_id: int = 0
    ok: bool = False
    reason: str = ""


@dataclass(frozen=True)
class InventorySlot:
    slot_index: int
    item_addr: int
    instance_id: int
    config_id: int
    count: int


@dataclass
class MonsterRecord:
    monster_id: int
    obj: int
    x: float
    y: float
    z: float = 0.0
    hp: int = 0
    max_hp: int = 0
    level: int = 0
    name: str = ""
    dist: float = 999999.0
    alive: bool = True


@dataclass
class RuntimeSnapshot:
    """Read-side aggregate for one tick (plugins consume this)."""

    tick_id: int = 0
    stage: StagePointers = field(default_factory=StagePointers)
    player: PlayerState = field(default_factory=PlayerState)
    inventory: list[InventorySlot] = field(default_factory=list)
    monsters: list[MonsterRecord] = field(default_factory=list)
    trade_handle: int = 0
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TargetPick:
    monster: MonsterRecord | None
    reason: str = ""
    candidates: int = 0


class AttackProof(str, Enum):
    HP_DROP = "monster_hp_decreases"
    TARGET_LOCK_ONLY = "target_lock_not_proof"


@dataclass
class AttackResult:
    ok: bool
    return_code: int | None = None
    proof: AttackProof = AttackProof.TARGET_LOCK_ONLY
    detail: str = ""


class PotionProof(str, Enum):
    HP_MP_RISE_COUNT_DROP = "hp_mp_rise_and_count_decreases"


@dataclass(frozen=True)
class PotionRequest:
    kind: str  # HP | MP
    filter_config_ids: tuple[int, ...]
    instance_id: int = 0
    hp_before: int = 0
    mp_before: int = 0


@dataclass
class PotionResult:
    ok: bool
    path: str = ""
    proof: PotionProof | None = None
    detail: str = ""


class TradeProof(str, Enum):
    HANDLE_OPEN = "trade_handle_nonzero"
    ITEM_COUNT_CHANGE = "item_count_changes"


@dataclass
class TradeResult:
    ok: bool
    proof: TradeProof | None = None
    detail: str = ""


class CombatFsmState(str, Enum):
    IDLE = "IDLE"
    ACQUIRE_TARGET = "ACQUIRE_TARGET"
    ATTACKING = "ATTACKING"
    WAIT_DEATH = "WAIT_DEATH"
    REST = "REST"
    PAUSED = "PAUSED"


@dataclass
class RoleProfile:
    role_id: str = "default"
    max_attack_dist: float = 200.0
    hp_threshold: int = 150
    mp_threshold: int = 50
    attack_mode: str = "melee"  # melee | ranged | skill
    ammo_filter_config_ids: tuple[int, ...] = ()
    ammo_min_count: int = 0


@dataclass(frozen=True)
class RouteGoal:
    scene_id: int = 0
    x: float = 0.0
    y: float = 0.0
    label: str = ""


@dataclass
class TeamMember:
    slot: int
    player_id: int = 0
    x: float = 0.0
    y: float = 0.0
    role: str = "member"


@dataclass
class TeamState:
    members: list[TeamMember] = field(default_factory=list)
    leader_id: int = 0
    shared_target_id: int = 0
    command: str = "HOLD"  # FOLLOW | RALLY | HOLD
