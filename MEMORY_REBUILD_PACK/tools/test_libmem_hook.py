"""
libmem Hook 测试 v5 — LM_HookCodeEx 远程 hook
"""
import sys, ctypes, struct
sys.path.insert(0, "runner_v2")
from libmem_wrapper import LibmemProcess

pid = int(input("输入游戏 PID: ").strip())

# 用 kernel32 开进程验证
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_uint32]
k32.OpenProcess.restype = ctypes.c_void_p
h = k32.OpenProcess(0x1F0FFF, False, pid)
print(f"OpenProcess: h={h}")
if not h or h == ctypes.c_void_p(-1).value:
    print(f"FAIL: error={ctypes.get_last_error()}"); sys.exit(1)

# 验证基址
k32.ReadProcessMemory.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.ReadProcessMemory.restype = ctypes.c_bool
buf = ctypes.create_string_buffer(2); n = ctypes.c_size_t(0)
k32.ReadProcessMemory(h, 0x400000, buf, 2, ctypes.byref(n))
if buf.raw != b'MZ': print("FAIL: no MZ"); sys.exit(1)
base = 0x400000; print(f"[OK] base={hex(base)}")

# 读坐标
buf2 = ctypes.create_string_buffer(8); n2 = ctypes.c_size_t(0)
k32.ReadProcessMemory(h, base + 0xDED268, buf2, 8, ctypes.byref(n2))
x, y = struct.unpack_from("<ff", buf2.raw, 0)
print(f"[OK] coord: ({x:.1f}, {y:.1f})")

# ---- LM_HookCodeEx 测试 ----
lm = LibmemProcess()
lm.open_by_pid(pid)  # 填充进程结构体

attack_func = base + 0x292F50

# 用 libmem 的 AllocMemory 在游戏进程分配一段内存放我们的 handler
# 或者简单点：hook 到游戏进程中另一个无害函数
# 最简单的测试：hook 到攻击函数本身（不会改变行为，但验证 API）
print(f"[TEST] LM_HookCodeEx({hex(attack_func)})...")

trampoline = ctypes.c_uint64(0)
ok = lm._lib.LM_HookCodeEx(
    ctypes.byref(lm._proc),
    ctypes.c_uint64(attack_func),
    ctypes.c_uint64(attack_func),  # hook 到自身（无害）
    ctypes.byref(trampoline),
)
print(f"[RESULT] LM_HookCodeEx: {ok}")
print(f"[RESULT] trampoline addr in game: {hex(trampoline.value)}")

if ok:
    print("[OK] LM_HookCodeEx 远程 Hook 成功！")
    print(f"[OK] 游戏攻击函数 {hex(attack_func)} 已被 hook（虽跳到自身，不影响运行）")
    print("[OK] 重启游戏即可自动恢复，不需要手动 unhook")
else:
    print("[FAIL] Hook 失败")

k32.CloseHandle(h)
print("=== DONE ===")
