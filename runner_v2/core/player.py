# -*- coding: utf-8 -*-
"""Module 3b — player HP/MP / id / current target / world coordinates."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .contracts.gateways import MemoryReader
from .contracts.types import PlayerState, StagePointers
from .memory_io import static_address
from .offsets import GAME_MODULE, PlayerLayout, StaticRVA
from .stage import read_stage

if TYPE_CHECKING:
    pass


@dataclass(frozen=True)
class WorldXY:
    x: float
    y: float
    source: str


class PlayerReader:
    """
    Primary player world position for combat distance.

    Order:
      1. player_obj + 0x10D88 + 0x50 / +0x54 (actor unit block)
      2. game_m2.exe + static_ded268 / ded26c (display fallback only)
    """

    def __init__(self, mem: MemoryReader):
        self._mem = mem

    def read_world_xy(self) -> WorldXY | None:
        player_obj = resolve_player_obj_ptr(self._mem)
        if player_obj:
            live = read_player_world_xy(self._mem, player_obj)
            if live:
                return WorldXY(x=live[0], y=live[1], source=live[2])

        live2 = read_player_world_xy_via_stage(self._mem)
        if live2:
            return WorldXY(x=live2[0], y=live2[1], source=live2[2])

        fb = read_player_xy_static_fallback(self._mem)
        if fb:
            return WorldXY(x=fb[0], y=fb[1], source="static_ded268")

        return None


def read_player_id(mem: MemoryReader) -> int:
    base, _ = mem.module_base(GAME_MODULE)
    if not base:
        return 0
    client = int(mem.read_ptr(base + StaticRVA.CLIENT_PTR_SLOT) or 0)
    if not client:
        return 0
    return int(mem.read_u32(client + PlayerLayout.CLIENT_PLAYER_ID) or 0)


def _read_player_obj(mem: MemoryReader, stage: StagePointers) -> tuple[int, int] | None:
    if not stage.ok or not stage.player_system:
        return None
    player_obj = int(mem.read_ptr(stage.player_system + PlayerLayout.PLAYER_OBJ_FROM_SYSTEM) or 0)
    if not player_obj:
        return None
    mode = int(mem.read_u32(player_obj + PlayerLayout.MODE) or 0)
    return player_obj, mode


def _valid_world_xy(x: float | None, y: float | None) -> bool:
    if x is None or y is None:
        return False
    if not math.isfinite(x) or not math.isfinite(y):
        return False
    if abs(x) > 100000 or abs(y) > 100000:
        return False
    if abs(x) < 1e-6 and abs(y) < 1e-6:
        return False
    return True


def read_player_world_xy(mem: MemoryReader, player_obj: int) -> tuple[float, float, str] | None:
    """
    World coordinates for combat distance (CE 2026-05-26: unit+0x50 matches minimap; +0x2F08 does not).

    Order: player_obj+0x10D88+0x50 only — do not use +0x2F08 on player_obj (monster field).
    """
    if not player_obj:
        return None

    unit = player_obj + PlayerLayout.ACTOR_UNIT
    x = mem.read_float(unit + PlayerLayout.UNIT_WORLD_X)
    y = mem.read_float(unit + PlayerLayout.UNIT_WORLD_Y)
    if _valid_world_xy(x, y):
        return float(x), float(y), "player_obj_unit_10d88"

    return None


def resolve_player_obj_ptr(mem: MemoryReader) -> int:
    """stage → player_system (+0x3C) → player_obj (+0x10A4). Does not require action ptr."""
    from .offsets import StageChild

    base, _ = mem.module_base(GAME_MODULE)
    if not base:
        return 0
    stage = static_address(mem, StaticRVA.STAGE)
    if not stage:
        return 0
    player_system = int(mem.read_ptr(stage + StageChild.PLAYER_SYSTEM) or 0)
    if not player_system:
        return 0
    return int(mem.read_ptr(player_system + PlayerLayout.PLAYER_OBJ_FROM_SYSTEM) or 0)


def read_player_world_xy_via_stage(mem: MemoryReader) -> tuple[float, float, str] | None:
    """Resolve player_obj from stage chain, then read world xy."""
    player_obj = resolve_player_obj_ptr(mem)
    if not player_obj:
        return None
    return read_player_world_xy(mem, player_obj)


def read_hp_mp(mem: MemoryReader, stage: StagePointers) -> tuple[int, int] | None:
    pair = _read_player_obj(mem, stage)
    if not pair:
        return None
    player_obj, mode = pair
    if mode == 0:
        hp_off, mp_off = PlayerLayout.HP_MODE0, PlayerLayout.MP_MODE0
    else:
        hp_off, mp_off = PlayerLayout.HP_MODE_ALT, PlayerLayout.MP_MODE_ALT
    hp = mem.read_u32(player_obj + hp_off)
    mp = mem.read_u32(player_obj + mp_off)
    if hp is None or mp is None:
        return None
    return int(hp), int(mp)


def read_current_target(mem: MemoryReader, stage: StagePointers) -> int:
    if not stage.ok or not stage.action:
        return 0
    return int(mem.read_u32(stage.action + PlayerLayout.CURRENT_TARGET_FROM_ACTION) or 0)


def read_player_xy_static_fallback(mem: MemoryReader) -> tuple[float, float] | None:
    """game_m2+ded268/ded26c — used only when player_obj unit coords are unavailable."""
    base, _ = mem.module_base(GAME_MODULE)
    if not base:
        return None
    x = mem.read_float(base + StaticRVA.PLAYER_WORLD_X_FALLBACK)
    y = mem.read_float(base + StaticRVA.PLAYER_WORLD_Y_FALLBACK)
    if not _valid_world_xy(x, y):
        return None
    return float(x), float(y)


def _resolve_player_xy(mem: MemoryReader, player_obj: int) -> tuple[float, float]:
    reader = PlayerReader(mem)
    got = reader.read_world_xy()
    if got:
        return got.x, got.y
    live = read_player_world_xy(mem, player_obj)
    if live:
        return live[0], live[1]
    fb = read_player_xy_static_fallback(mem)
    if fb:
        return fb
    return 0.0, 0.0


def read_player(mem: MemoryReader, stage: StagePointers) -> PlayerState:
    if not stage.ok:
        return PlayerState(ok=False, reason=stage.reason or "bad_stage")

    pid = read_player_id(mem)
    pair = _read_player_obj(mem, stage)
    if not pair:
        return PlayerState(player_id=pid, ok=False, reason="hp_mp_read_failed")
    player_obj, mode = pair

    hp_mp = read_hp_mp(mem, stage)
    if not hp_mp:
        return PlayerState(player_id=pid, ok=False, reason="hp_mp_read_failed")
    hp, mp = hp_mp

    x, y = _resolve_player_xy(mem, player_obj)
    target = read_current_target(mem, stage)

    return PlayerState(
        player_id=pid,
        hp=hp,
        mp=mp,
        mode=mode,
        x=x,
        y=y,
        current_target_id=target,
        ok=True,
    )
