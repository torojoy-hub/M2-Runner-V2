"""
pickup_test_libmem.py — 用 libmem 写 shellcode 到游戏进程，测试拾取
"""
import sys, os, time, ctypes, struct
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "runner_v2"))
from libmem_wrapper import LibmemProcess
from config import load_config

log = lambda m: print(f"[PICKUP] {m}")

# ============================================================
# 构造拾取 shellcode (x86 32-bit)
# ============================================================
def build_pickup_shellcode() -> tuple[bytes, int]:
    """
    生成 thiscall shellcode:
      读取 stage → itemSys → ECX=itemSys → push gid → call 0xA219F0 → ret
    
    Returns: (shellcode_bytes, total_size)
    """
    GAME_BASE = 0x400000
    STAGE_OFF = 0xE3DEB4      # game_base + STAGE_OFF = stage ptr
    ITEM_SYS_OFF = 0x48       # stage + ITEM_SYS_OFF = itemSys
    PICKUP_FUNC = 0x00A219F0  # ItemSystem_TakeGroundItem
    
    stage_abs = GAME_BASE + STAGE_OFF
    code = bytearray()
    
    def emit(b):
        code.append(b & 0xFF)
    
    def emit32(val):
        code.extend(struct.pack("<I", val & 0xFFFFFFFF))
    
    # === Entry ===
    # [ESP+4] = gid (stdcall parameter from TimerProc)
    
    # mov eax, [stage_abs]       ; A1 <addr32> → eax = stage
    emit(0xA1)
    emit32(stage_abs)
    
    # test eax, eax
    emit(0x85); emit(0xC0)
    
    # jz fail  (2 bytes, offset to be filled later)
    fail1_off = len(code)
    emit(0x74); emit(0x00)  # placeholder
    
    # mov ecx, [eax + ITEM_SYS_OFF] ; 8B 48 XX → ecx = itemSys
    emit(0x8B); emit(0x48); emit(ITEM_SYS_OFF & 0xFF)
    
    # test ecx, ecx
    emit(0x85); emit(0xC9)
    
    # jz fail
    fail2_off = len(code)
    emit(0x74); emit(0x00)  # placeholder
    
    # mov eax, [esp + 4]    ; 8B 44 24 04 → eax = gid
    emit(0x8B); emit(0x44); emit(0x24); emit(0x04)
    
    # push eax               ; push gid
    emit(0x50)
    
    # mov eax, PICKUP_FUNC  ; B8 <addr32>
    emit(0xB8)
    emit32(PICKUP_FUNC)
    
    # call eax              ; FF D0 (thiscall: ECX=itemSys, stack=gid)
    emit(0xFF); emit(0xD0)
    
    # ret 4                 ; C2 04 00 (stdcall cleanup)
    emit(0xC2); emit(0x04); emit(0x00)
    
    # === fail label ===
    # Fill jz offsets
    # fail1: jz from offset fail1_off to here
    code[fail1_off + 1] = len(code) - fail1_off - 2
    # fail2: jz from offset fail2_off to here  
    code[fail2_off + 1] = len(code) - fail2_off - 2
    
    # xor eax, eax
    emit(0x33); emit(0xC0)
    
    # ret 4
    emit(0xC2); emit(0x04); emit(0x00)
    
    return bytes(code), len(code)


# ============================================================
#  主流程
# ============================================================
def main():
    pid_input = input("输入游戏 PID: ").strip()
    pid = int(pid_input) if pid_input.isdigit() else 0
    if not pid:
        log("无效 PID"); return

    lm = LibmemProcess()
    lm.open_by_pid(pid)

    # 验证模块
    mz = lm.read_bytes(0x400000, 2)
    if mz != b'MZ':
        log(f"FAIL: no MZ at 0x400000 ({mz})"); return
    base = 0x400000
    log(f"base=0x{base:x} PID={pid}")

    # 1. 分配 shellcode 内存
    shellcode, sc_size = build_pickup_shellcode()
    log(f"shellcode: {sc_size} bytes")
    log(f"  hex: {shellcode.hex()}")

    code_addr = lm.allocate(0, sc_size, 0x40)  # PAGE_EXECUTE_READWRITE
    if not code_addr:
        log("FAIL: allocate code cave"); return
    log(f"code_addr=0x{code_addr:x}")

    # 2. 写入 shellcode
    ok = lm.write_bytes(code_addr, shellcode)
    if not ok:
        log("FAIL: write shellcode!"); lm.free(code_addr); return
    
    # 验证
    rb = lm.read_bytes(code_addr, sc_size)
    if rb != shellcode:
        log(f"WARN: write verification FAILED (len={len(rb)})")
        log(f"  expected={shellcode.hex()}")
        log(f"  got={rb.hex()}")
    else:
        log("write+verify OK")

    # 3. 通过管道告诉 DLL shellcode 地址
    from m2_pipe_client import M2PipeClient
    from config import CONFIG_PATH
    import json
    cfg = json.loads(open(CONFIG_PATH, 'r', encoding='utf-8').read())
    pipe = M2PipeClient(pid, cfg, log)
    pipe.connect()
    
    rsp = pipe.set_pickup_shellcode(code_addr)
    log(f"set_pickup_shellcode: status={rsp}")
    
    if rsp != 0:
        log(f"WARN: shellcode set failed (but might still work via shared mem)")
    
    pipe.close()

    log(f"\n=== READY ===")
    log(f"Shellcode at 0x{code_addr:x}")
    log(f"现在拾取将通过 libmem shellcode (thisctall) 执行")
    log(f"去游戏里杀怪等掉落物出现...\n")
    
    # 4. 持续监控日志
    log("按 Ctrl+C 停止监控")
    from memory import ProcessMemory
    mem = ProcessMemory(cfg, log)
    mem.open(pid)
    
    try:
        while True:
            time.sleep(2)
            x = lm.read_float(base + 0xDED268)
            y = lm.read_float(base + 0xDED26C)
            sys.stdout.write(f"\rcoord=({x:.0f},{y:.0f})");
            sys.stdout.flush()
    except KeyboardInterrupt:
        log("\n\nStopped monitoring")
    
    # 清理
    lm.free(code_addr)
    log("Cleaned up")


if __name__ == "__main__":
    main()
