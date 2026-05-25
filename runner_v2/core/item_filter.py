# -*- coding: utf-8 -*-
"""Module 4 — backpack filter (config_id) → use key (instance_id)."""
from __future__ import annotations

from .contracts.types import InventorySlot
from .offsets import ItemFilterIds


def slots_matching_config(slots: list[InventorySlot], config_ids: tuple[int, ...]) -> list[InventorySlot]:
    want = {int(x) for x in config_ids}
    return [s for s in slots if s.config_id in want and s.instance_id > 0 and s.count > 0]


def pick_best_slot(slots: list[InventorySlot], config_ids: tuple[int, ...]) -> InventorySlot | None:
    """Prefer highest count among matching config_ids."""
    matches = slots_matching_config(slots, config_ids)
    if not matches:
        return None
    return max(matches, key=lambda s: (s.count, -s.slot_index))


def default_hp_filter_ids() -> tuple[int, ...]:
    return (ItemFilterIds.RED_POTION,)


def default_mp_filter_ids() -> tuple[int, ...]:
    return (ItemFilterIds.BLUE_POTION,)
