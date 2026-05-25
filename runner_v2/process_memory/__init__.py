# -*- coding: utf-8 -*-
"""Process memory facade — split from legacy memory.py (io / dll / scan)."""
from __future__ import annotations

from .dll import ProcessMemoryDLL
from .io import ProcessMemoryIO
from .scan import ProcessMemoryScan
from .types import (
    M2_OFFSETS,
    MEMORY_BASIC_INFORMATION,
    MEM_COMMIT,
    MEM_RELEASE,
    MEM_RESERVE,
    MonsterRow,
    PAGE_GUARD,
    PAGE_NOACCESS,
    PROCESS_ACCESS_INJECT,
    PROCESS_ACCESS_SCAN,
    PROCESS_CREATE_THREAD,
    PROCESS_QUERY_INFORMATION,
    PROCESS_VM_OPERATION,
    PROCESS_VM_READ,
    PROCESS_VM_WRITE,
    SYNCHRONIZE,
    WAIT_OBJECT_0,
    alloc_remote_executable,
)


class ProcessMemory(ProcessMemoryIO, ProcessMemoryDLL, ProcessMemoryScan):
    """RPM read/write, DLL pipe channel, monster tree scan."""


__all__ = [
    "ProcessMemory",
    "MonsterRow",
    "MEMORY_BASIC_INFORMATION",
    "M2_OFFSETS",
    "MEM_COMMIT",
    "MEM_RELEASE",
    "MEM_RESERVE",
    "PAGE_GUARD",
    "PAGE_NOACCESS",
    "PROCESS_ACCESS_INJECT",
    "PROCESS_ACCESS_SCAN",
    "PROCESS_CREATE_THREAD",
    "PROCESS_QUERY_INFORMATION",
    "PROCESS_VM_OPERATION",
    "PROCESS_VM_READ",
    "PROCESS_VM_WRITE",
    "SYNCHRONIZE",
    "WAIT_OBJECT_0",
    "alloc_remote_executable",
]
