"""pickup_test_libmem — libmem 注入拾取 shellcode + 管道注册"""
from __future__ import annotations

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
from runner_v2.libmem_wrapper import LibmemProcess
from runner_v2.m2_pipe_client import M2PipeClient

log = lambda m: print(f"[PICKUP] {m}")


def build_pickup_shellcode() -> tuple[bytes, int]:
    stage_abs = image_abs(StaticRVA.STAGE)
    pickup_func = image_abs(GroundPickupCall.TAKE_GROUND_ITEM_RVA)
    item_sys_off = StageChild.ITEM_SYSTEM
    code = bytearray()

    def emit(b):
        code.append(b & 0xFF)

    def emit32(val):
        code.extend(struct.pack("<I", val & 0xFFFFFFFF))

    emit(0xA1)
    emit32(stage_abs)
    emit(0x85)
    emit(0xC0)
    fail1_off = len(code)
    emit(0x74)
    emit(0x00)
    emit(0x8B)
    emit(0x48)
    emit(item_sys_off & 0xFF)
    emit(0x85)
    emit(0xC9)
    fail2_off = len(code)
    emit(0x74)
    emit(0x00)
    emit(0x8B)
    emit(0x44)
    emit(0x24)
    emit(0x04)
    emit(0x50)
    emit(0xB8)
    emit32(pickup_func)
    emit(0xFF)
    emit(0xD0)
    emit(0xC2)
    emit(0x04)
    emit(0x00)
    code[fail1_off + 1] = len(code) - fail1_off - 2
    code[fail2_off + 1] = len(code) - fail2_off - 2
    emit(0x33)
    emit(0xC0)
    emit(0xC2)
    emit(0x04)
    emit(0x00)
    return bytes(code), len(code)


def main() -> None:
    pid_input = input("输入游戏 PID: ").strip()
    pid = int(pid_input) if pid_input.isdigit() else 0
    if not pid:
        log("无效 PID")
        return

    lm = LibmemProcess()
    lm.open_by_pid(pid)

    base = int(DEFAULT_GAME_IMAGE_BASE)
    mz = lm.read_bytes(base, 2)
    if mz != b"MZ":
        log(f"FAIL: no MZ at {base:#x} ({mz!r})")
        return
    log(f"base={base:#x} PID={pid}")

    shellcode, sc_size = build_pickup_shellcode()
    log(f"shellcode: {sc_size} bytes")
    log(f"  hex: {shellcode.hex()}")

    code_addr = lm.allocate(0, sc_size, 0x40)
    if not code_addr:
        log("FAIL: allocate code cave")
        return
    log(f"code_addr={code_addr:#x}")

    if not lm.write_bytes(code_addr, shellcode):
        log("FAIL: write shellcode!")
        lm.free(code_addr)
        return

    rb = lm.read_bytes(code_addr, sc_size)
    log("write+verify OK" if rb == shellcode else "WARN: write verification FAILED")

    accepted = M2PipeClient(pid, log).set_pickup_shellcode(code_addr)
    log(f"set_pickup_shellcode accepted={accepted}")

    log("\n=== READY ===")
    log("按 Ctrl+C 停止监控")
    coord_x = image_abs(StaticRVA.PLAYER_WORLD_X_FALLBACK)
    coord_y = image_abs(StaticRVA.PLAYER_WORLD_Y_FALLBACK)
    try:
        while True:
            time.sleep(2)
            x = lm.read_float(coord_x)
            y = lm.read_float(coord_y)
            sys.stdout.write(f"\rcoord=({x:.0f},{y:.0f})")
            sys.stdout.flush()
    except KeyboardInterrupt:
        log("\nStopped monitoring")

    lm.free(code_addr)
    log("Cleaned up")


if __name__ == "__main__":
    main()
