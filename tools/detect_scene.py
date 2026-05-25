"""detect_scene — 读 stage/pathfind 判断当前地图指纹"""
from __future__ import annotations

import ctypes
import struct

try:
    from tools._dev_bootstrap import ensure_project_root
except ImportError:
    from _dev_bootstrap import ensure_project_root

ensure_project_root()

from runner_v2.core.offsets import (
    PathfindProbe,
    StageChild,
    StaticRVA,
    image_abs,
)
from runner_v2.win_process import PROCESS_ACCESS_SCAN, close_handle, open_process

log = lambda m: print(f"[SCENE] {m}")

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_uint32]
k32.OpenProcess.restype = ctypes.c_void_p
k32.ReadProcessMemory.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t),
]
k32.CloseHandle.argtypes = [ctypes.c_void_p]


def read_str(h, addr: int, max_len: int = 16) -> str:
    buf = ctypes.create_string_buffer(max_len)
    n = ctypes.c_size_t(0)
    ok = k32.ReadProcessMemory(h, ctypes.c_void_p(addr), buf, max_len, ctypes.byref(n))
    if ok:
        s = buf.raw.split(b"\x00")[0]
        try:
            return s.decode("ascii", errors="replace")
        except Exception:
            return ""
    return ""


def main() -> None:
    pid = int(input("游戏 PID: ").strip())
    h = open_process(pid, PROCESS_ACCESS_SCAN)
    if not h:
        log("OpenProcess FAIL")
        return

    base = image_abs(0)
    buf4 = ctypes.create_string_buffer(4)
    n = ctypes.c_size_t(0)
    k32.ReadProcessMemory(h, ctypes.c_void_p(image_abs(StaticRVA.STAGE)), buf4, 4, ctypes.byref(n))
    stage = struct.unpack_from("<I", buf4.raw, 0)[0]
    log(f"stage = 0x{stage:08X}")

    k32.ReadProcessMemory(h, ctypes.c_void_p(stage + StageChild.PATHFIND), buf4, 4, ctypes.byref(n))
    pf = struct.unpack_from("<I", buf4.raw, 0)[0]
    log(f"pathfind = 0x{pf:08X}")

    print()
    for off in PathfindProbe.INLINE_CANDIDATES:
        s = read_str(h, pf + off, 16)
        if s:
            print(f'  pathfind+0x{off:03X} = "{s}"')

    print()
    buf8 = ctypes.create_string_buffer(8)
    n = ctypes.c_size_t(0)
    k32.ReadProcessMemory(
        h,
        ctypes.c_void_p(image_abs(StaticRVA.PLAYER_WORLD_X_FALLBACK)),
        buf8,
        8,
        ctypes.byref(n),
    )
    x, y = struct.unpack_from("<ff", buf8.raw, 0)
    log(f"coord = ({x:.0f}, {y:.0f})")

    pf_id = read_str(h, pf + PathfindProbe.PRIMARY_SCENE_FINGERPRINT, 16)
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
                    found = (sid, name)
                    break
            if found:
                break

    if found:
        log(f">>> 当前地图: {found[1]} (scene_id={found[0]}) <<<")
    else:
        log(">>> 未知地图，尝试 scene_id=17(大梁城下) 或 16(雲夢湖) <<<")
        log(f"    pathfind指纹: {pf_id}")

    close_handle(h)


if __name__ == "__main__":
    main()
