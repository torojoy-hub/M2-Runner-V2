# -*- coding: utf-8 -*-
"""Monster / player conversions between bus rows and core contracts."""
from __future__ import annotations

import math
import time
from typing import Any

from ..event_bus import MonsterSnapshot
from ..memory import MonsterRow
from .contracts.types import MonsterRecord
from .monster_liveness import row_alive


def monster_row_to_snapshot(
    row: MonsterRow,
    *,
    player_x: float = 0.0,
    player_y: float = 0.0,
    mem: Any | None = None,
) -> MonsterSnapshot:
    dist = float(getattr(row, "dist", 999999.0) or 999999.0)
    if player_x or player_y:
        try:
            dist = float(math.hypot(float(row.x) - player_x, float(row.y) - player_y))
        except Exception as exc:
            from ..log_util import log_exception_module

            log_exception_module("[V2_CORE] monster_dist", exc, key="monster_dist")
    alive = row_alive(mem, int(row.obj), int(row.hp), int(row.max_hp))
    return MonsterSnapshot(
        id=int(getattr(row, "id", 0) or 0),
        obj=int(row.obj),
        x=float(row.x),
        y=float(row.y),
        z=float(getattr(row, "z", 0) or 0),
        hp=int(row.hp),
        max_hp=int(row.max_hp),
        level=int(getattr(row, "level", 0) or 0),
        name=str(getattr(row, "name", "") or ""),
        dist=dist,
        alive=alive,
    )


def monster_snapshot_to_row(m: MonsterSnapshot) -> MonsterRow:
    return MonsterRow(
        obj=int(m.obj),
        x=float(m.x),
        y=float(m.y),
        z=float(m.z),
        id=int(m.id),
        hp=int(m.hp),
        max_hp=int(m.max_hp),
        level=int(m.level),
        name=str(m.name or ""),
        dist=float(m.dist),
        seen_at=time.time(),
    )


def monster_snapshot_to_record(m: MonsterSnapshot, mem: Any | None = None) -> MonsterRecord:
    hp = int(m.hp)
    max_hp = int(m.max_hp)
    obj = int(m.obj)
    alive = bool(m.alive) if hasattr(m, "alive") else row_alive(mem, obj, hp, max_hp)
    if not row_alive(mem, obj, hp, max_hp):
        alive = False
    return MonsterRecord(
        monster_id=int(m.id),
        obj=obj,
        x=float(m.x),
        y=float(m.y),
        z=float(m.z),
        hp=hp,
        max_hp=max_hp,
        level=int(m.level),
        name=str(m.name or ""),
        dist=float(m.dist),
        alive=alive,
    )


def monster_row_to_record(row: MonsterRow, mem: Any | None = None) -> MonsterRecord:
    return monster_snapshot_to_record(monster_row_to_snapshot(row, mem=mem), mem=mem)
