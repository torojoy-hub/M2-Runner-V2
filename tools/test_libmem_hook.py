"""test_libmem_hook — LM_HookCodeEx 远程 hook 烟雾测试"""
from __future__ import annotations

import ctypes
import struct
import sys

try:
    from tools._dev_bootstrap import ensure_project_root
except ImportError:
    from _dev_bootstrap import ensure_project_root

ensure_project_root()

from runner_v2.core.offsets import AttackCall, StaticRVA, image_abs
from runner_v2.libmem_wrapper import LibmemProcess
from runner_v2.win_process import PROCESS_ACCESS_SCAN, close_handle, open_process

pid = int(input("输入游戏 PID: ").strip())

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
h = open_process(pid, PROCESS_ACCESS_SCAN)
print(f"OpenProcess: h={h}")
if not h:
    print(f"FAIL: error={ctypes.get_last_error()}")
    sys.exit(1)

k32.ReadProcessMemory.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t),
]
k32.ReadProcessMemory.restype = ctypes.c_bool
buf = ctypes.create_string_buffer(2)
n = ctypes.c_size_t(0)
base = image_abs(0)
k32.ReadProcessMemory(h, ctypes.c_void_p(base), buf, 2, ctypes.byref(n))
if buf.raw != b"MZ":
    print("FAIL: no MZ")
    sys.exit(1)
print(f"[OK] base={base:#x}")

buf2 = ctypes.create_string_buffer(8)
n2 = ctypes.c_size_t(0)
k32.ReadProcessMemory(
    h,
    ctypes.c_void_p(image_abs(StaticRVA.PLAYER_WORLD_X_FALLBACK)),
    buf2,
    8,
    ctypes.byref(n2),
)
x, y = struct.unpack_from("<ff", buf2.raw, 0)
print(f"[OK] coord: ({x:.1f}, {y:.1f})")

lm = LibmemProcess()
lm.open_by_pid(pid)

attack_func = image_abs(AttackCall.WRAPPER_RVA_LEGACY)
print(f"[TEST] LM_HookCodeEx({attack_func:#x})...")

trampoline = ctypes.c_uint64(0)
ok = lm._lib.LM_HookCodeEx(
    ctypes.byref(lm._proc),
    ctypes.c_uint64(attack_func),
    ctypes.c_uint64(attack_func),
    ctypes.byref(trampoline),
)
print(f"[RESULT] LM_HookCodeEx: {ok}")
print(f"[RESULT] trampoline addr in game: {trampoline.value:#x}")

if ok:
    print(f"[OK] 游戏攻击函数 {attack_func:#x} hook 测试成功（跳到自身，无害）")
    print("[OK] 重启游戏即可恢复")
else:
    print("[FAIL] Hook 失败")

close_handle(h)
print("=== DONE ===")
