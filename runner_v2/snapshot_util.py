# -*- coding: utf-8 -*-
"""快照与现有 MonsterRow 互转。"""
from __future__ import annotations

from .core.mappers import monster_snapshot_to_row
from .event_bus import SnapshotTick
from .memory import MonsterRow


def monsters_to_rows(snap: SnapshotTick) -> list[MonsterRow]:
    return [monster_snapshot_to_row(m) for m in snap.monsters]


def player_xy(snap: SnapshotTick) -> tuple[float, float] | None:
    p = snap.player
    if snap.stale and (p.x == 0 and p.y == 0):
        return None
    return float(p.x), float(p.y)
