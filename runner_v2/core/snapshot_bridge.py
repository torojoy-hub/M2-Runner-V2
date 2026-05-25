# -*- coding: utf-8 -*-
"""Bridge bus SnapshotTick -> core RuntimeSnapshot."""
from __future__ import annotations

from typing import Any

from .contracts.types import MonsterRecord, PlayerState, RuntimeSnapshot, StagePointers
from .inventory import read_inventory
from .mappers import monster_snapshot_to_record
from .memory_io import trade_session_handle
from ..log_util import log_exception_module
from .stage import read_stage


def runtime_from_bus_snapshot(
    snap: Any,
    mem: Any | None = None,
    *,
    tick_id: int = 0,
    cfg: dict | None = None,
) -> RuntimeSnapshot:
    """Build RuntimeSnapshot from MemoryRadar SnapshotTick."""
    p = snap.player
    player = PlayerState(
        player_id=int(getattr(p, "player_id", 0) or 0),
        hp=int(getattr(p, "hp", 0) or 0),
        mp=int(getattr(p, "mp", 0) or 0),
        x=float(getattr(p, "x", 0.0) or 0.0),
        y=float(getattr(p, "y", 0.0) or 0.0),
        current_target_id=int(getattr(p, "current_target_id", 0) or 0),
        ok=True,
    )
    monsters: list[MonsterRecord] = []
    for m in getattr(snap, "monsters", []) or []:
        monsters.append(monster_snapshot_to_record(m, mem))

    stage = read_stage(mem) if mem is not None else StagePointers()
    inventory = []
    if mem is not None and stage.ok:
        try:
            inventory = read_inventory(mem, stage)
        except OSError:
            inventory = []
        except Exception as exc:
            log_exception_module("[V2_BRIDGE] read_inventory", exc, key="bridge_inv")
            inventory = []

    trade_handle = 0
    if mem is not None:
        try:
            trade_handle = trade_session_handle(mem)
        except OSError:
            trade_handle = 0
        except Exception as exc:
            log_exception_module("[V2_BRIDGE] trade_handle", exc, key="bridge_trade")
            trade_handle = 0

    return RuntimeSnapshot(
        tick_id=int(getattr(snap, "tick_id", tick_id) or tick_id),
        stage=stage,
        player=player,
        inventory=inventory,
        monsters=monsters,
        trade_handle=int(trade_handle),
        meta={
            "stale": bool(getattr(snap, "stale", False)),
            "scan_source": str(getattr(snap, "scan_source", "") or ""),
            "scan_ms": float(getattr(snap, "scan_ms", 0.0) or 0.0),
        },
    )
