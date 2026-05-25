# -*- coding: utf-8 -*-
"""Assemble RuntimeSnapshot from core readers."""
from __future__ import annotations

from .contracts.gateways import MemoryReader
from .contracts.types import RuntimeSnapshot
from .inventory import read_inventory
from .memory_io import trade_session_handle
from .monsters import MonsterScanner
from .player import read_player
from .stage import read_stage
from .targeting import attach_distances


def build_runtime_snapshot(
    mem: MemoryReader,
    tick_id: int = 0,
    monster_scanner: MonsterScanner | None = None,
) -> RuntimeSnapshot:
    stage = read_stage(mem)
    player = read_player(mem, stage)
    inv = read_inventory(mem, stage) if stage.ok else []
    monsters = []
    if monster_scanner is not None and stage.ok:
        scan = monster_scanner.scan(mem, stage)
        if scan.ok:
            monsters = list(scan.monsters)
    if player.ok and monsters:
        monsters = attach_distances(monsters, player.x, player.y)
    return RuntimeSnapshot(
        tick_id=tick_id,
        stage=stage,
        player=player,
        inventory=inv,
        monsters=monsters,
        trade_handle=trade_session_handle(mem),
    )
