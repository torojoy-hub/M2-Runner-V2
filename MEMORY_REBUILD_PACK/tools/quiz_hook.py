"""
quiz_hook.py — libmem 答题 Hook
原理：HOOK 0x007498F0 → 拦截 a2/a3/op → 直接算答案

用法：
  1. 以管理员身份运行
  2. 输入游戏 PID
  3. 看日志输出，答题出现时会自动显示答案
"""
import sys, time, ctypes, struct, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "runner_v2"))
from libmem_wrapper import LibmemProcess

# ============================================================
#  配置
# ============================================================
QUIZ_FUNC_OFFSET = 0x007498F0  # sub_7498F0(a2, a3, op)
SHELLCODE_SIZE   = 80          # 我们的 handler 代码大小

log = lambda msg: print(f"[QUIZ_HOOK] {msg}")

# ============================================================
#  构造 Shellcode（x86 32-bit 汇编 → 机器码）
# ============================================================
def build_shellcode(data_addr: int, trampoline_addr: int) -> bytes:
    """
    在游戏进程分配内存中运行的 shellcode。
    当 QUIZ_FUNC 被调用时执行：
      1. pushad — 保存所有寄存器
      2. 从栈上读 a2/a3/op
      3. 写入 data_addr 供 Python 读取
      4. popad — 恢复寄存器
      5. jmp trampoline — 跳回原函数继续执行
    """
    code = bytearray()

    def _emit(b: int):
        code.append(b & 0xFF)

    def _emit32(val: int):
        code.extend(val.to_bytes(4, 'little', signed=True))

    # pushad (60) — 保存所有通用寄存器
    _emit(0x60)

    # mov eax, [esp + 36]     ; 8B 44 24 24  — 读 a2 (ESP+36=0x24)
    # after pushad: esp+36 = a2, esp+40 = a3, esp+44 = op
    _emit(0x8B); _emit(0x44); _emit(0x24); _emit(0x24)
    # mov [data_addr+0], eax  ; A3 XX XX XX XX — 保存 a2
    _emit(0xA3); _emit32(data_addr)

    # mov eax, [esp + 40]     ; 8B 44 24 28  — 读 a3
    _emit(0x8B); _emit(0x44); _emit(0x24); _emit(0x28)
    # mov [data_addr+4], eax  ; A3 XX XX XX XX — 保存 a3
    _emit(0xA3); _emit32(data_addr + 4)

    # mov eax, [esp + 44]     ; 8B 44 24 2C  — 读 op
    _emit(0x8B); _emit(0x44); _emit(0x24); _emit(0x2C)
    # mov [data_addr+8], eax  ; A3 XX XX XX XX — 保存 op
    _emit(0xA3); _emit32(data_addr + 8)

    # mov byte [data_addr+12], 1  ; C6 05 XX XX XX XX 01 — 设标志位
    _emit(0xC6); _emit(0x05); _emit32(data_addr + 12); _emit(0x01)

    # popad (61)
    _emit(0x61)

    # jmp trampoline_addr     ; E9 rel32
    # rel32 = trampoline_addr - (current_eip + 5)
    # current_eip = 当前指令地址 + 5（E9 + 4 字节偏移）
    jmp_src = data_addr + len(code) + 5  # code 已包含到 popad 的字节
    # 更准确：len(code) 是当前已写的字节数，jmp 指令从当前位置开始
    jmp_offs = trampoline_addr - (data_addr + len(code) + 5)
    _emit(0xE9); _emit32(jmp_offs)

    return bytes(code)


# ============================================================
#  算答案
# ============================================================
def compute_answer(a2: int, a3: int, op: int) -> int:
    """根据 a2, a3, op 算答案。op: 0=+, 1=-, 2=*"""
    if op == 0:
        return a2 + a3
    elif op == 1:
        return a2 - a3
    elif op == 2:
        return a2 * a3
    else:
        return a2 + a3  # 默认加法


# ============================================================
#  主流程
# ============================================================
def main():
    pid = int(input("输入游戏 PID: ").strip())

    lm = LibmemProcess()
    lm.open_by_pid(pid)

    base = 0x400000  # game_m2.exe 默认 PE 基址
    quiz_func = base + QUIZ_FUNC_OFFSET

    log(f"quiz func addr = {hex(quiz_func)}")
    log(f"open_by_pid PID={pid} ok")

    # 1. 在游戏进程中分配内存：code 页 + data 页
    log("Allocating memory in game process...")
    code_addr = lm.allocate(0, SHELLCODE_SIZE, 0x40)  # PAGE_EXECUTE_READWRITE
    if not code_addr:
        log("FAIL: allocate code_addr")
        return
    log(f"code_addr = {hex(code_addr)}")

    data_addr = lm.allocate(0, 16, 0x40)  # a2(4) + a3(4) + op(4) + flag(1) + pad(3)
    if not data_addr:
        log("FAIL: allocate data_addr")
        lm.free(code_addr)
        return
    log(f"data_addr = {hex(data_addr)}")

    # 2. HOOK
    log(f"Hooking {hex(quiz_func)}...")
    trampoline = lm.hook_ex(quiz_func, code_addr)
    if not trampoline:
        log("FAIL: hook_ex")
        lm.free(code_addr)
        lm.free(data_addr)
        return
    log(f"trampoline = {hex(trampoline)}")

    # 3. 写 shellcode（需要在 HOOK 之后，因为 trampoline 地址知道了）
    shellcode = build_shellcode(data_addr, trampoline)
    log(f"shellcode ({len(shellcode)} bytes): {shellcode.hex()}")
    ok = lm.write_bytes(code_addr, shellcode)
    log(f"write shellcode: {ok}")

    # 验证写入成功
    readback = lm.read_bytes(code_addr, len(shellcode))
    log(f"verify: {readback.hex()}")
    if readback != shellcode:
        log("WARNING: write verification FAILED!")
    
    # 4. 轮询答题
    log("\n=== QUIZ HOOK ACTIVE ===")
    log(f"等待答题出现... (data_addr={hex(data_addr)})")
    log(f"按 Ctrl+C 停止\n")

    last_flag = 0
    poll_count = 0
    try:
        while True:
            poll_count += 1
            if poll_count % 100 == 0:
                sys.stdout.write("."); sys.stdout.flush()

            # 读标志位
            flag = lm.read_bytes(data_addr + 12, 1)
            flag_val = flag[0] if flag else 0

            if flag_val and flag_val != last_flag:
                a2 = lm.read_u32(data_addr)
                a3 = lm.read_u32(data_addr + 4)
                op = lm.read_u32(data_addr + 8)
                answer = compute_answer(a2, a3, op)

                log(f"\n=== QUIZ DETECTED ===")
                log(f"  a2 = {a2}")
                log(f"  a3 = {a3}")
                log(f"  op = {op} ({['+','-','*'][op] if op < 3 else '?'})")
                log(f"  answer = {answer}")
                log(f"======================")

                # 清除标志位
                lm.write_bytes(data_addr + 12, b'\x00')
                last_flag = flag_val

            time.sleep(0.05)  # 50ms 轮询间隔

    except KeyboardInterrupt:
        log("\nStopping...")

    # 清理
    lm._lib.LM_UnhookCode(ctypes.c_void_p(quiz_func))
    lm.free(code_addr)
    lm.free(data_addr)
    log("Cleanup done")


if __name__ == "__main__":
    main()
