# -*- coding: utf-8 -*-
"""Windows process access helpers — minimal rights, RW→RX remote code."""
from __future__ import annotations

import ctypes
from typing import Callable

PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
PROCESS_VM_OPERATION = 0x0008
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_CREATE_THREAD = 0x0002
SYNCHRONIZE = 0x00100000

PROCESS_ACCESS_SCAN = PROCESS_VM_READ | PROCESS_QUERY_INFORMATION | SYNCHRONIZE
PROCESS_ACCESS_INJECT = (
    PROCESS_VM_READ
    | PROCESS_VM_WRITE
    | PROCESS_VM_OPERATION
    | PROCESS_QUERY_INFORMATION
    | PROCESS_CREATE_THREAD
    | SYNCHRONIZE
)
# Shellcode write + optional remote thread (pickup helper, no CREATE_THREAD required)
PROCESS_ACCESS_SHELLCODE = (
    PROCESS_VM_READ | PROCESS_VM_WRITE | PROCESS_VM_OPERATION | PROCESS_QUERY_INFORMATION | SYNCHRONIZE
)

MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
MEM_RELEASE = 0x8000
PAGE_READWRITE = 0x04
PAGE_EXECUTE_READ = 0x20
PAGE_NOACCESS = 0x01
PAGE_GUARD = 0x100

_INVALID_HANDLE = ctypes.c_void_p(-1).value


def kernel32() -> ctypes.WinDLL:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_uint32]
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    k32.CloseHandle.restype = ctypes.c_int
    k32.VirtualAllocEx.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.c_uint32,
        ctypes.c_uint32,
    ]
    k32.VirtualAllocEx.restype = ctypes.c_void_p
    k32.VirtualFreeEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]
    k32.VirtualFreeEx.restype = ctypes.c_int
    k32.WriteProcessMemory.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    k32.WriteProcessMemory.restype = ctypes.c_int
    k32.VirtualProtectEx.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_ulong),
    ]
    k32.VirtualProtectEx.restype = ctypes.c_int
    return k32


def open_process(pid: int, access: int = PROCESS_ACCESS_SHELLCODE) -> int | None:
    k32 = kernel32()
    h = k32.OpenProcess(int(access), False, int(pid))
    if not h or h == _INVALID_HANDLE:
        return None
    return int(h)


def close_handle(handle: int | None) -> None:
    if not handle or handle == _INVALID_HANDLE:
        return
    try:
        kernel32().CloseHandle(ctypes.c_void_p(handle))
    except OSError:
        pass


def alloc_remote_executable(handle: int, code: bytes, log: Callable[[str], None] | None = None) -> int:
    """Allocate RW, write code, flip to RX (no RWX). Returns 0 on failure."""
    if not handle or not code:
        return 0
    k32 = kernel32()
    size = len(code)
    remote = k32.VirtualAllocEx(
        ctypes.c_void_p(handle),
        None,
        ctypes.c_size_t(size),
        ctypes.c_uint32(MEM_COMMIT | MEM_RESERVE),
        ctypes.c_uint32(PAGE_READWRITE),
    )
    if not remote:
        if log:
            log(f"[WIN_PROC] VirtualAllocEx RW failed err={ctypes.get_last_error()}")
        return 0
    addr = int(ctypes.c_void_p(remote).value or 0)
    nw = ctypes.c_size_t(0)
    ok = k32.WriteProcessMemory(
        ctypes.c_void_p(handle),
        ctypes.c_void_p(addr),
        ctypes.c_char_p(code),
        ctypes.c_size_t(size),
        ctypes.byref(nw),
    )
    if not ok or nw.value != size:
        if log:
            log(f"[WIN_PROC] WriteProcessMemory failed err={ctypes.get_last_error()}")
        k32.VirtualFreeEx(ctypes.c_void_p(handle), ctypes.c_void_p(addr), 0, MEM_RELEASE)
        return 0
    old = ctypes.c_ulong(0)
    if not k32.VirtualProtectEx(
        ctypes.c_void_p(handle),
        ctypes.c_void_p(addr),
        ctypes.c_size_t(size),
        PAGE_EXECUTE_READ,
        ctypes.byref(old),
    ):
        if log:
            log(f"[WIN_PROC] VirtualProtectEx RX failed err={ctypes.get_last_error()}")
        k32.VirtualFreeEx(ctypes.c_void_p(handle), ctypes.c_void_p(addr), 0, MEM_RELEASE)
        return 0
    return addr


def free_remote(handle: int, addr: int) -> None:
    if not handle or not addr:
        return
    try:
        kernel32().VirtualFreeEx(
            ctypes.c_void_p(handle),
            ctypes.c_void_p(int(addr)),
            0,
            MEM_RELEASE,
        )
    except OSError:
        pass
