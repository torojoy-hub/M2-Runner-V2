# -*- coding: utf-8 -*-
"""Module 3c — backpack vector read."""
from __future__ import annotations

from .contracts.gateways import MemoryReader
from .contracts.types import InventorySlot, StagePointers
from .offsets import InventoryLayout


def read_inventory(mem: MemoryReader, stage: StagePointers) -> list[InventorySlot]:
    if not stage.ok or not stage.item_system:
        return []

    vec = int(stage.item_system) + InventoryLayout.VEC_FROM_ITEM_SYSTEM
    begin = int(mem.read_u32(vec + InventoryLayout.VEC_BEGIN) or 0)
    used = int(mem.read_u32(vec + InventoryLayout.VEC_USED) or 0)
    if not begin or used <= begin:
        return []

    stride = InventoryLayout.SLOT_STRIDE
    max_slots = min(256, max(0, (used - begin) // stride))
    out: list[InventorySlot] = []

    for i in range(max_slots):
        addr = begin + i * stride
        instance_id = int(mem.read_u32(addr + InventoryLayout.SLOT_INSTANCE_ID) or 0)
        config_id = int(mem.read_u32(addr + InventoryLayout.SLOT_CONFIG_ID) or 0)
        count = int(mem.read_u16(addr + InventoryLayout.SLOT_COUNT) or 0)
        if count == 0 and config_id != 0:
            count = 1
        if config_id == 0 and instance_id == 0:
            continue
        out.append(
            InventorySlot(
                slot_index=i,
                item_addr=addr,
                instance_id=instance_id,
                config_id=config_id,
                count=count,
            )
        )
    return out
