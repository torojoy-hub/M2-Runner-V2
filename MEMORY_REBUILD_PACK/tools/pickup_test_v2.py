"""pickup_test_v2 — 纯 kernel32 分配 shellcode + DLL Timer 调用"""
import sys, os, time, ctypes, struct
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "runner_v2"))
from m2_pipe_client import M2PipeClient

log = lambda m: print(f"[PICKUP] {m}")

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_uint32]
k32.OpenProcess.restype = ctypes.c_void_p
k32.CloseHandle.argtypes = [ctypes.c_void_p]
k32.ReadProcessMemory.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.WriteProcessMemory.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.VirtualAllocEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_uint32]
k32.VirtualAllocEx.restype = ctypes.c_void_p
k32.VirtualFreeEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]
k32.VirtualFreeEx.restype = ctypes.c_bool

def build_shellcode() -> bytes:
    GAME_BASE, STAGE_OFF, PICKUP_FUNC = 0x400000, 0xE3DEB4, 0x00A219F0
    stage_abs = GAME_BASE + STAGE_OFF
    code = bytearray()
    def e(b): code.append(b & 0xFF)
    def e32(v): code.extend(struct.pack("<I", v & 0xFFFFFFFF))
    e(0xA1); e32(stage_abs)              # mov eax, [stage_abs]
    e(0x85); e(0xC0)                      # test eax, eax
    jz1 = len(code); e(0x74); e(0)       # jz fail
    e(0x8B); e(0x48); e(0x48)            # mov ecx, [eax+0x48]  itemSys
    e(0x85); e(0xC9)                      # test ecx, ecx
    jz2 = len(code); e(0x74); e(0)       # jz fail
    e(0xFF); e(0x74); e(0x24); e(0x04)   # push [esp+4]  gid
    e(0xB8); e32(PICKUP_FUNC)            # mov eax, PICKUP_FUNC
    e(0xFF); e(0xD0)                      # call eax
    e(0xC2); e(0x04); e(0x00)            # ret 4
    # fail:
    code[jz1+1] = len(code) - jz1 - 2
    code[jz2+1] = len(code) - jz2 - 2
    e(0x33); e(0xC0); e(0xC2); e(0x04); e(0x00)  # xor eax,eax; ret 4
    return bytes(code)

def main():
    pid = int(input("游戏 PID: ").strip())
    h = k32.OpenProcess(0x1F0FFF, False, pid)
    if not h or h == ctypes.c_void_p(-1).value:
        log(f"OpenProcess FAIL err={ctypes.get_last_error()}"); return
    log(f"h={h}")

    buf = ctypes.create_string_buffer(2); n = ctypes.c_size_t(0)
    k32.ReadProcessMemory(h, ctypes.c_void_p(0x400000), buf, 2, ctypes.byref(n))
    if buf.raw != b'MZ':
        log(f"NO MZ at 0x400000"); k32.CloseHandle(h); return

    # 读坐标验证
    buf8 = ctypes.create_string_buffer(8); n2 = ctypes.c_size_t(0)
    k32.ReadProcessMemory(h, ctypes.c_void_p(0x400000 + 0xDED268), buf8, 8, ctypes.byref(n2))
    x, y = struct.unpack_from("<ff", buf8.raw, 0)
    log(f"coord=({x:.1f},{y:.1f})")

    shellcode = build_shellcode()
    log(f"shellcode ({len(shellcode)}b): {shellcode.hex()}")

    code_addr = k32.VirtualAllocEx(h, None, len(shellcode), 0x3000, 0x40)
    if not code_addr:
        log(f"VirtualAllocEx FAIL err={ctypes.get_last_error()}"); k32.CloseHandle(h); return
    log(f"code_addr={code_addr}")

    nw = ctypes.c_size_t(0)
    ok = k32.WriteProcessMemory(h, code_addr, ctypes.c_char_p(shellcode), len(shellcode), ctypes.byref(nw))
    log(f"write: ok={ok} bytes={nw.value}")

    # 验证
    rb = ctypes.create_string_buffer(len(shellcode)); nr = ctypes.c_size_t(0)
    k32.ReadProcessMemory(h, code_addr, rb, len(shellcode), ctypes.byref(nr))
    log(f"verify: match={rb.raw == shellcode}")

    # 通过管道告诉 DLL
    pipe = M2PipeClient(pid, log)
    addr_int = ctypes.c_void_p(code_addr).value
    rsp = pipe.set_pickup_shellcode(addr_int)
    log(f"set_pickup_shellcode(0x{addr_int:x}) = {rsp}")
    pipe = None

    log(f"\n=== READY! 去打怪等掉落物 ===")
    try:
        while True:
            time.sleep(3)
            buf8 = ctypes.create_string_buffer(8); n2 = ctypes.c_size_t(0)
            k32.ReadProcessMemory(h, ctypes.c_void_p(0x400000 + 0xDED268), buf8, 8, ctypes.byref(n2))
            x, y = struct.unpack_from("<ff", buf8.raw, 0)
            sys.stdout.write(f"\r({x:.0f},{y:.0f})"); sys.stdout.flush()
    except KeyboardInterrupt:
        log("\nstop")
        k32.VirtualFreeEx(h, code_addr, 0, 0x8000)
        k32.CloseHandle(h)

if __name__ == "__main__":
    main()
