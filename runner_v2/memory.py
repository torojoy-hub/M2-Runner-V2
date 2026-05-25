# -*- coding: utf-8 -*-
"""Compatibility shim — use runner_v2.process_memory."""
from .process_memory import *  # noqa: F403
from .process_memory import (  # noqa: F401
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
    ProcessMemory,
    SYNCHRONIZE,
    WAIT_OBJECT_0,
    alloc_remote_executable,
)

# Legacy tools referenced RWX constant — prefer win_process.PAGE_EXECUTE_READ
PAGE_EXECUTE_READWRITE = 0x40
