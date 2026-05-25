# -*- coding: utf-8 -*-
"""Adapt ProcessMemory to core MemoryReader (read_bytes alias)."""
from __future__ import annotations

from typing import Any


class ProcessMemoryAdapter:
    def __init__(self, mem: Any):
        self._mem = mem

    def __getattr__(self, name: str):
        return getattr(self._mem, name)

    def read_bytes(self, address: int, size: int) -> bytes | None:
        read = getattr(self._mem, "read_bytes", None)
        if callable(read):
            return read(int(address), int(size))
        read_fn = getattr(self._mem, "read", None)
        if callable(read_fn):
            return read_fn(int(address), int(size))
        return None

    def read_ptr(self, address: int, pointer_size: int = 4) -> int | None:
        read_ptr = getattr(self._mem, "read_ptr", None)
        if not callable(read_ptr):
            return None
        try:
            return read_ptr(int(address), int(pointer_size))
        except TypeError:
            return read_ptr(int(address))
