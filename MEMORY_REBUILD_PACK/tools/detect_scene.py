"""
detect_scene.py — 读取游戏内存判断当前scene_id
"""
import sys, os, ctypes, struct
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "runner_v2"))

log = lambda m: print(f"[SCENE] {m}")

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_uint32]
k32.OpenProcess.restype = ctypes.c_void_p
k32.ReadProcessMemory.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.CloseHandle.argtypes = [ctypes.c_void_p]

def read_str(h, addr, max_len=16):
    buf = ctypes.create_string_buffer(max_len); n = ctypes.c_size_t(0)
    ok = k32.ReadProcessMemory(h, ctypes.c_void_p(addr), buf, max_len, ctypes.byref(n))
    if ok:
        s = buf.raw.split(b'\x00')[0]
        try: return s.decode('ascii', errors='replace')
        except: return ""
    return ""

def main():
    pid = int(input("游戏 PID: ").strip())
    h = k32.OpenProcess(0x1F0FFF, False, pid)
    if not h or h == ctypes.c_void_p(-1).value:
        log(f"OpenProcess FAIL"); return

    base = 0x400000
    # 读 stage
    buf4 = ctypes.create_string_buffer(4); n = ctypes.c_size_t(0)
    k32.ReadProcessMemory(h, ctypes.c_void_p(base + 0xE3DEB4), buf4, 4, ctypes.byref(n))
    stage = struct.unpack_from("<I", buf4.raw, 0)[0]
    log(f"stage = 0x{stage:08X}")

    # 读 pathfind = [stage + D0]
    k32.ReadProcessMemory(h, ctypes.c_void_p(stage + 0xD0), buf4, 4, ctypes.byref(n))
    pf = struct.unpack_from("<I", buf4.raw, 0)[0]
    log(f"pathfind = 0x{pf:08X}")

    # 读多个偏移的 inline 字符串
    print()
    for off in [0x0A4, 0x0F4, 0x194, 0x504, 0x508]:
        s = read_str(h, pf + off, 16)
        if s:
            print(f"  pathfind+0x{off:03X} = \"{s}\"")

    print()
    # 根据已知数据判断
    # 再读坐标
    buf8 = ctypes.create_string_buffer(8); n = ctypes.c_size_t(0)
    k32.ReadProcessMemory(h, ctypes.c_void_p(base + 0xDED268), buf8, 8, ctypes.byref(n))
    x, y = struct.unpack_from("<ff", buf8.raw, 0)
    log(f"coord = ({x:.0f}, {y:.0f})")

    # 读 pathfind+0A4 匹配
    pf_id = read_str(h, pf + 0x0A4, 16)

    # 已知scene对应表
    known = {
        17: ("大梁城下", ["snm17"]),
        16: ("雲夢湖", ["snm16"]),
        28: ("大梁商店街", ["snb28"]),
    }
    found = None
    if pf_id:
        pf_lower = pf_id.lower()
        for sid, (name, hints) in known.items():
            for hh in hints:
                if hh in pf_lower:
                    found = (sid, name); break
            if found: break

    if found:
        log(f">>> 当前地图: {found[1]} (scene_id={found[0]}) <<<")
    else:
        log(">>> 未知地图，尝试 scene_id=17(大梁城下) 或 16(雲夢湖) <<<")
        log(f"    pathfind指纹: {pf_id}")

    k32.CloseHandle(h)

if __name__ == "__main__":
    main()
