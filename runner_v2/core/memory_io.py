# -*- coding: utf-8 -*-
"""Address helpers on top of MemoryReader."""
from __future__ import annotations

from .contracts.gateways import MemoryReader
from .offsets import GAME_MODULE, StaticRVA


def static_address(mem: MemoryReader, rva: int) -> int:
    base, _size = mem.module_base(GAME_MODULE)
    if not base:
        return 0
    ptr = mem.read_ptr(base + int(rva))
    return int(ptr or 0)


def trade_session_handle(mem: MemoryReader) -> int:
    base, _size = mem.module_base(GAME_MODULE)
    if not base:
        return 0
    return int(mem.read_u32(base + StaticRVA.TRADE_SESSION_HANDLE) or 0)
