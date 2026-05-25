"""
quiz_hook — libmem 答题 Hook（开发用）

原理：HOOK game+QuizCall.CAPTURE_RVA → 拦截 a2/a3/op
"""
from __future__ import annotations

import ctypes
import sys
import time

try:
    from tools._dev_bootstrap import ensure_project_root
except ImportError:
    from _dev_bootstrap import ensure_project_root

ensure_project_root()

from runner_v2.core.offsets import QuizCall, image_abs
from runner_v2.libmem_wrapper import LibmemProcess

SHELLCODE_SIZE = 80

log = lambda msg: print(f"[QUIZ_HOOK] {msg}")


def build_shellcode(data_addr: int, trampoline_addr: int) -> bytes:
    code = bytearray()

    def _emit(b: int):
        code.append(b & 0xFF)

    def _emit32(val: int):
        code.extend(val.to_bytes(4, "little", signed=True))

    _emit(0x60)
    _emit(0x8B)
    _emit(0x44)
    _emit(0x24)
    _emit(0x24)
    _emit(0xA3)
    _emit32(data_addr)
    _emit(0x8B)
    _emit(0x44)
    _emit(0x24)
    _emit(0x28)
    _emit(0xA3)
    _emit32(data_addr + 4)
    _emit(0x8B)
    _emit(0x44)
    _emit(0x24)
    _emit(0x2C)
    _emit(0xA3)
    _emit32(data_addr + 8)
    _emit(0xC6)
    _emit(0x05)
    _emit32(data_addr + 12)
    _emit(0x01)
    _emit(0x61)
    jmp_offs = trampoline_addr - (data_addr + len(code) + 5)
    _emit(0xE9)
    _emit32(jmp_offs)
    return bytes(code)


def compute_answer(a2: int, a3: int, op: int) -> int:
    if op == 0:
        return a2 + a3
    if op == 1:
        return a2 - a3
    if op == 2:
        return a2 * a3
    return a2 + a3


def main() -> None:
    pid = int(input("输入游戏 PID: ").strip())

    lm = LibmemProcess()
    lm.open_by_pid(pid)

    quiz_func = image_abs(QuizCall.CAPTURE_RVA)
    log(f"quiz func addr = {quiz_func:#x}")
    log(f"open_by_pid PID={pid} ok")

    code_addr = lm.allocate(0, SHELLCODE_SIZE, 0x40)
    if not code_addr:
        log("FAIL: allocate code_addr")
        return
    log(f"code_addr = {code_addr:#x}")

    data_addr = lm.allocate(0, 16, 0x40)
    if not data_addr:
        log("FAIL: allocate data_addr")
        lm.free(code_addr)
        return
    log(f"data_addr = {data_addr:#x}")

    log(f"Hooking {quiz_func:#x}...")
    trampoline = lm.hook_ex(quiz_func, code_addr)
    if not trampoline:
        log("FAIL: hook_ex")
        lm.free(code_addr)
        lm.free(data_addr)
        return
    log(f"trampoline = {trampoline:#x}")

    shellcode = build_shellcode(data_addr, trampoline)
    log(f"shellcode ({len(shellcode)} bytes): {shellcode.hex()}")
    ok = lm.write_bytes(code_addr, shellcode)
    log(f"write shellcode: {ok}")

    readback = lm.read_bytes(code_addr, len(shellcode))
    if readback != shellcode:
        log("WARNING: write verification FAILED!")

    log("\n=== QUIZ HOOK ACTIVE ===")
    log(f"等待答题出现... (data_addr={data_addr:#x})")
    log("按 Ctrl+C 停止\n")

    last_flag = 0
    poll_count = 0
    try:
        while True:
            poll_count += 1
            if poll_count % 100 == 0:
                sys.stdout.write(".")
                sys.stdout.flush()

            flag = lm.read_bytes(data_addr + 12, 1)
            flag_val = flag[0] if flag else 0

            if flag_val and flag_val != last_flag:
                a2 = lm.read_u32(data_addr)
                a3 = lm.read_u32(data_addr + 4)
                op = lm.read_u32(data_addr + 8)
                answer = compute_answer(a2, a3, op)

                log("\n=== QUIZ DETECTED ===")
                log(f"  a2 = {a2}")
                log(f"  a3 = {a3}")
                log(f"  op = {op} ({['+', '-', '*'][op] if op < 3 else '?'})")
                log(f"  answer = {answer}")
                log("======================")

                lm.write_bytes(data_addr + 12, b"\x00")
                last_flag = flag_val

            time.sleep(0.05)

    except KeyboardInterrupt:
        log("\nStopping...")

    lm._lib.LM_UnhookCode(ctypes.c_void_p(quiz_func))
    lm.free(code_addr)
    lm.free(data_addr)
    log("Cleanup done")


if __name__ == "__main__":
    main()
