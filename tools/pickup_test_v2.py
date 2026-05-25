"""pickup_test_v2 — kernel32 shellcode + DLL Timer 拾取测试"""
from __future__ import annotations

import ctypes
import struct
import sys
import time

try:
    from tools._dev_bootstrap import ensure_project_root
except ImportError:
    from _dev_bootstrap import ensure_project_root

ensure_project_root()

from runner_v2.core.offsets import (
    DEFAULT_GAME_IMAGE_BASE,
    GroundPickupCall,
    StaticRVA,
    StageChild,
    image_abs,
)
from runner_v2.m2_pipe_client import M2PipeClient
from runner_v2.win_process import (
    PROCESS_ACCESS_SHELLCODE,
    alloc_remote_executable,
    close_handle,
    open_process,
)

log = lambda m: print(f"[PICKUP] {m}")

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_uint32]
k32.OpenProcess.restype = ctypes.c_void_p
k32.CloseHandle.argtypes = [ctypes.c_void_p]
k32.ReadProcessMemory.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t),
]
k32.WriteProcessMemory.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t),
]
k32.VirtualAllocEx.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.c_uint32,
    ctypes.c_uint32,
]
k32.VirtualAllocEx.restype = ctypes.c_void_p
k32.VirtualFreeEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]
k32.VirtualFreeEx.restype = ctypes.c_bool


def build_shellcode() -> bytes:
    stage_abs = image_abs(StaticRVA.STAGE)
    pickup_func = image_abs(GroundPickupCall.TAKE_GROUND_ITEM_RVA)
    item_sys_off = StageChild.ITEM_SYSTEM
    code = bytearray()

    def e(b):
        code.append(b & 0xFF)

    def e32(v):
        code.extend(struct.pack("<I", v & 0xFFFFFFFF))

    e(0xA1)
    e32(stage_abs)
    e(0x85)
    e(0xC0)
    jz1 = len(code)
    e(0x74)
    e(0)
    e(0x8B)
    e(0x48)
    e(item_sys_off & 0xFF)
    e(0x85)
    e(0xC9)
    jz2 = len(code)
    e(0x74)
    e(0)
    e(0xFF)
    e(0x74)
    e(0x24)
    e(0x04)
    e(0xB8)
    e32(pickup_func)
    e(0xFF)
    e(0xD0)
    e(0xC2)
    e(0x04)
    e(0x00)
    code[jz1 + 1] = len(code) - jz1 - 2
    code[jz2 + 1] = len(code) - jz2 - 2
    e(0x33)
    e(0xC0)
    e(0xC2)
    e(0x04)
    e(0x00)
    return bytes(code)


def main() -> None:
    pid = int(input("游戏 PID: ").strip())
    h = open_process(pid, PROCESS_ACCESS_SHELLCODE)
    if not h:
        log("OpenProcess FAIL (minimal access)")
        return
    log(f"h={h}")

    base = int(DEFAULT_GAME_IMAGE_BASE)
    buf = ctypes.create_string_buffer(2)
    n = ctypes.c_size_t(0)
    k32.ReadProcessMemory(h, ctypes.c_void_p(base), buf, 2, ctypes.byref(n))
    if buf.raw != b"MZ":
        log(f"NO MZ at {base:#x}")
        close_handle(h)
        return

    coord_addr = image_abs(StaticRVA.PLAYER_WORLD_X_FALLBACK)
    buf8 = ctypes.create_string_buffer(8)
    n2 = ctypes.c_size_t(0)
    k32.ReadProcessMemory(h, ctypes.c_void_p(coord_addr), buf8, 8, ctypes.byref(n2))
    x, y = struct.unpack_from("<ff", buf8.raw, 0)
    log(f"coord=({x:.1f},{y:.1f})")

    shellcode = build_shellcode()
    log(f"shellcode ({len(shellcode)}b): {shellcode.hex()}")

    code_addr = alloc_remote_executable(h, shellcode, log=log)
    if not code_addr:
        close_handle(h)
        return
    log(f"code_addr={code_addr:#x}")

    pipe = M2PipeClient(pid, log)
    addr_int = int(code_addr)
    accepted = pipe.set_pickup_shellcode(addr_int)
    log(f"set_pickup_shellcode(0x{addr_int:x}) accepted={accepted}")

    log("\n=== READY! 去打怪等掉落物 ===")
    try:
        while True:
            time.sleep(3)
            k32.ReadProcessMemory(h, ctypes.c_void_p(coord_addr), buf8, 8, ctypes.byref(n2))
            x, y = struct.unpack_from("<ff", buf8.raw, 0)
            sys.stdout.write(f"\r({x:.0f},{y:.0f})")
            sys.stdout.flush()
    except KeyboardInterrupt:
        log("\nstop")
        from runner_v2.win_process import free_remote

        free_remote(h, code_addr)
        close_handle(h)


if __name__ == "__main__":
    main()
