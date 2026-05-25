# -*- coding: utf-8 -*-
"""Module 3b — player HP/MP / id / current target."""
from __future__ import annotations

import math
from .contracts.gateways import MemoryReader
from .contracts.types import PlayerState, StagePointers
from .memory_io import static_address
from .offsets import GAME_MODULE, PlayerLayout, StaticRVA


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


def read_player_xy_fallback(mem: MemoryReader) -> tuple[float, float] | None:
    base, _ = mem.module_base(GAME_MODULE)
    if not base:
        return None
    x = mem.read_float(base + StaticRVA.PLAYER_WORLD_X_FALLBACK)
    y = mem.read_float(base + StaticRVA.PLAYER_WORLD_Y_FALLBACK)
    if x is None or y is None:
        return None
    if not math.isfinite(x) or not math.isfinite(y) or abs(x) > 100000 or abs(y) > 100000:
        return None
    return float(x), float(y)


def _resolve_player_xy(mem: MemoryReader, player_obj: int) -> tuple[float, float]:
    x, y = 0.0, 0.0
    read_xy = getattr(mem, "read_player_xy", None)
    if callable(read_xy):
        try:
            live = read_xy()
            if live and len(live) >= 2:
                x, y = float(live[0]), float(live[1])
        except OSError:
            pass
        except Exception as exc:
            from ..log_util import log_exception_module

            log_exception_module("[V2_CORE] read_player_xy", exc, key="player_xy")
    if not (math.isfinite(x) and math.isfinite(y)) or (abs(x) < 1e-6 and abs(y) < 1e-6):
        fb = read_player_xy_fallback(mem)
        if fb:
            x, y = fb
    _ = player_obj
    return x, y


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
