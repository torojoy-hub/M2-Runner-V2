# -*- coding: utf-8 -*-
"""Module 3a — stage pointer chain."""
from __future__ import annotations

from .contracts.gateways import MemoryReader
from .contracts.types import StagePointers
from .memory_io import static_address
from .offsets import GAME_MODULE, StageChild, StaticRVA


def read_stage(mem: MemoryReader) -> StagePointers:
    base, _ = mem.module_base(GAME_MODULE)
    if not base:
        return StagePointers(ok=False, reason="no_module_base")

    stage = static_address(mem, StaticRVA.STAGE)
    if not stage:
        return StagePointers(ok=False, reason="no_stage")

    action = int(mem.read_ptr(stage + StageChild.ACTION) or 0)
    player_system = int(mem.read_ptr(stage + StageChild.PLAYER_SYSTEM) or 0)
    monster_system = int(mem.read_ptr(stage + StageChild.MONSTER_SYSTEM) or 0)
    item_system = int(mem.read_ptr(stage + StageChild.ITEM_SYSTEM) or 0)
    trade_system = int(mem.read_ptr(stage + StageChild.TRADE_SYSTEM) or 0)

    if not action:
        return StagePointers(stage=stage, ok=False, reason="no_action")

    return StagePointers(
        stage=stage,
        action=action,
        player_system=player_system,
        monster_system=monster_system,
        item_system=item_system,
        trade_system=trade_system,
        ok=True,
    )
