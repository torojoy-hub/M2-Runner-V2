from __future__ import annotations

import argparse
import ctypes
import struct
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.config import load_config  # noqa: E402
from runner_v2.memory import MEM_COMMIT, MEM_RELEASE, MEM_RESERVE, PAGE_EXECUTE_READWRITE, WAIT_OBJECT_0, ProcessMemory  # noqa: E402
try:
    import psutil
except Exception:  # pragma: no cover
    psutil = None


PATHFIND_DUMP_VA = 0x00D96800
IDA_IMAGE_BASE = 0x00400000


def log(msg: str) -> None:
    print(msg, flush=True)


def alloc_write(mem: ProcessMemory, data: bytes) -> int:
    remote = mem.kernel32.VirtualAllocEx(
        mem.handle,
        None,
        len(data),
        MEM_COMMIT | MEM_RESERVE,
        PAGE_EXECUTE_READWRITE,
    )
    if not remote:
        raise RuntimeError("VirtualAllocEx failed")
    if not mem.write(int(remote), data):
        raise RuntimeError("WriteProcessMemory failed")
    return int(remote)


def free_remote(mem: ProcessMemory, addr: int) -> None:
    if addr:
        mem.kernel32.VirtualFreeEx(mem.handle, ctypes.c_void_p(int(addr)), 0, MEM_RELEASE)


def remote_thiscall_pathfind_dump(mem: ProcessMemory, func_addr: int, this_ptr: int, filename_addr: int) -> int:
    # x86 shellcode:
    #   mov ecx, this_ptr
    #   push filename_addr
    #   mov eax, func_addr
    #   call eax
    #   ret
    code = (
        b"\xB9" + struct.pack("<I", int(this_ptr) & 0xFFFFFFFF)
        + b"\x68" + struct.pack("<I", int(filename_addr) & 0xFFFFFFFF)
        + b"\xB8" + struct.pack("<I", int(func_addr) & 0xFFFFFFFF)
        + b"\xFF\xD0"
        + b"\xC3"
    )
    remote_code = 0
    thread = None
    try:
        remote_code = alloc_write(mem, code)
        tid = ctypes.c_uint32()
        thread = mem.kernel32.CreateRemoteThread(
            mem.handle,
            None,
            0,
            ctypes.c_void_p(remote_code),
            None,
            0,
            ctypes.byref(tid),
        )
        if not thread:
            raise RuntimeError("CreateRemoteThread failed")
        wait = mem.kernel32.WaitForSingleObject(thread, 2500)
        if wait != WAIT_OBJECT_0:
            raise RuntimeError(f"remote dump timeout wait={wait}")
        exit_code = ctypes.c_uint32()
        if not mem.kernel32.GetExitCodeThread(thread, ctypes.byref(exit_code)):
            raise RuntimeError("GetExitCodeThread failed")
        return int(exit_code.value)
    finally:
        if thread:
            mem.kernel32.CloseHandle(thread)
        free_remote(mem, remote_code)


def read_inline_strings(mem: ProcessMemory, pathfind: int) -> list[tuple[int, str]]:
    hits: list[tuple[int, str]] = []
    for off in range(0, 0x800, 4):
        raw = mem.read(pathfind + off, 24)
        if not raw:
            continue
        s = raw.split(b"\x00", 1)[0]
        if len(s) < 3:
            continue
        try:
            text = s.decode("ascii")
        except Exception:
            continue
        if text[:1] in ("d", "s", "m") and all(32 <= ord(ch) < 127 for ch in text):
            hits.append((off, text))
    return hits


def main() -> None:
    parser = argparse.ArgumentParser(description="Dump current M2 PathFind sector/portal list without breakpoints.")
    parser.add_argument("--pid", type=int, default=0)
    parser.add_argument("--process", default="game_m2.exe")
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    cfg = load_config()
    candidates = [int(args.pid)] if args.pid else []
    if not candidates:
        if not psutil:
            raise RuntimeError("psutil is required to find process candidates")
        proc_name = args.process.lower()
        for proc in psutil.process_iter(["pid", "name", "exe"]):
            try:
                name = (proc.info.get("name") or "").lower()
                exe = (proc.info.get("exe") or "").lower()
                if name == proc_name or exe.endswith("\\" + proc_name):
                    candidates.append(int(proc.info["pid"]))
            except Exception:
                continue
    if not candidates:
        raise RuntimeError(f"process not found: {args.process}")

    mem = ProcessMemory(cfg, log)
    pid = 0
    selected = None
    for cand in candidates:
        if not mem.open(cand):
            continue
        try:
            stage0 = mem.read_stage() or 0
            pathfind0 = mem.read_ptr(stage0 + 0xD0) if stage0 else 0
            if stage0 and pathfind0:
                pid = cand
                selected = (stage0, pathfind0)
                break
        finally:
            if not selected:
                mem.close()
    if not selected:
        raise RuntimeError(f"no readable process has valid stage/pathfind; candidates={candidates}")
    try:
        module = cfg.get("game_module", "game_m2.exe")
        base, size = mem.module_base(module)
        stage = mem.read_stage() or 0
        pathfind = mem.read_ptr(stage + 0xD0) if stage else 0
        if not base or not stage or not pathfind:
            raise RuntimeError(f"bad pointers base={base:08X} stage={stage:08X} pathfind={pathfind or 0:08X}")

        func = base + (PATHFIND_DUMP_VA - IDA_IMAGE_BASE)
        head = mem.read(func, 16) or b""
        if not head.startswith(b"\x55\x8B\xEC"):
            # Fallback for non-rebased clients.
            alt = PATHFIND_DUMP_VA
            alt_head = mem.read(alt, 16) or b""
            if alt_head.startswith(b"\x55\x8B\xEC"):
                func = alt
                head = alt_head

        out_dir = ROOT / "logs" / "pathfind"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = Path(args.out) if args.out else out_dir / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_pathfind_portals.txt"
        out_path = out_path.resolve()

        filename_remote = alloc_write(mem, str(out_path).encode("ascii", "ignore") + b"\x00")
        try:
            rc = remote_thiscall_pathfind_dump(mem, func, pathfind, filename_remote)
        finally:
            free_remote(mem, filename_remote)

        print(f"pid={pid}")
        print(f"base={base:08X} stage={stage:08X} pathfind={pathfind:08X}")
        print(f"dump_func={func:08X} head={head.hex(' ')} rc={rc}")
        print("fingerprints:")
        for off, text in read_inline_strings(mem, pathfind)[:32]:
            print(f"  +{off:03X} {text}")
        print(f"out={out_path}")
        if out_path.exists():
            print(f"size={out_path.stat().st_size}")
            preview = out_path.read_text(encoding="ascii", errors="ignore").splitlines()[:20]
            for line in preview:
                print(line)
        else:
            print("dump file was not created")
    finally:
        mem.close()


if __name__ == "__main__":
    main()
