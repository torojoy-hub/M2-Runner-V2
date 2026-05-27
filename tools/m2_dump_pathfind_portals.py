from __future__ import annotations

import argparse
import ctypes
import os
import shutil
import struct
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.config import load_config  # noqa: E402
from runner_v2.memory import MEM_COMMIT, MEM_RELEASE, MEM_RESERVE, PAGE_EXECUTE_READWRITE, WAIT_OBJECT_0, ProcessMemory  # noqa: E402
from runner_v2.m2_pipe_client import M2PipeClient  # noqa: E402
from runner_v2.pathfind_dump_util import (  # noqa: E402
    copy_dump_to_logs,
    pf_dump_temp_path,
    read_preview as safe_read_lines_preview,
    wait_for_dump_file,
)

try:
    import psutil
except Exception:  # pragma: no cover
    psutil = None


PATHFIND_DUMP_VA = 0x00D96800
IDA_IMAGE_BASE = 0x00400000


def log(msg: str) -> None:
    print(msg, flush=True)


def safe_read_lines(path: Path, max_lines: int = 30) -> list[str]:
    body = safe_read_lines_preview(path, max_lines)
    return body.splitlines() if body else []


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


def print_fingerprints(mem: ProcessMemory, pathfind: int) -> None:
    log("fingerprints (RPM read-only, safe):")
    for off, text in read_inline_strings(mem, pathfind)[:32]:
        log(f"  +{off:03X} {text}")


def _copy_dump_file(src: Path, out_path: Path) -> bool:
    """Game may keep the temp file locked briefly after pf_dump."""
    for attempt in range(15):
        try:
            if out_path.exists():
                out_path.unlink()
            shutil.copy2(src, out_path)
            return True
        except PermissionError:
            if attempt < 14:
                time.sleep(0.25)
            continue
        except OSError:
            if attempt < 14:
                time.sleep(0.25)
            continue
    return False


def dump_via_dll(pid: int, scene_id: int, out_path: Path | None) -> Path:
    log(f"pf_dump via injected DLL (main thread) scene_id={scene_id} ...")
    pipe = M2PipeClient(pid, log)
    if not pipe.pf_dump(scene_id):
        raise RuntimeError("pipe pf_dump failed — inject Runner + rebuild DLL; check PF_DUMP in diag log")

    src = wait_for_dump_file(scene_id, pid, timeout_sec=10.0)
    if src is None:
        raise RuntimeError(f"dump file missing under %TEMP% (scene{scene_id})")

    log(f"DLL wrote: {src} ({src.stat().st_size} bytes)")

    if out_path is None:
        out_dir = ROOT / "logs" / "pathfind"
        dest = copy_dump_to_logs(src, out_dir, scene_id)
        if dest is None:
            raise RuntimeError(f"copy to {out_dir} failed (src={src})")
        log(f"copied dump -> {dest}")
        return dest

    out_path = out_path.resolve()
    if _copy_dump_file(src, out_path):
        log(f"copied dump -> {out_path}")
        return out_path

    log("WARN: could not copy (file locked). Use the DLL output directly:")
    log(f"  {src}")
    return src


def dump_unsafe_remote(mem: ProcessMemory, pid: int, pathfind: int, base: int, out_path: Path) -> None:
    log("WARN: --unsafe-remote uses CreateRemoteThread and may CRASH the game")
    func = base + (PATHFIND_DUMP_VA - IDA_IMAGE_BASE)
    head = mem.read(func, 16) or b""
    if not head.startswith(b"\x55\x8B\xEC"):
        alt = PATHFIND_DUMP_VA
        alt_head = mem.read(alt, 16) or b""
        if alt_head.startswith(b"\x55\x8B\xEC"):
            func = alt
            head = alt_head
    filename_remote = alloc_write(mem, str(out_path).encode("ascii", "ignore") + b"\x00")
    try:
        rc = remote_thiscall_pathfind_dump(mem, func, pathfind, filename_remote)
    finally:
        free_remote(mem, filename_remote)
    log(f"pid={pid} dump_func={func:08X} head={head.hex(' ')} rc={rc}")


def pick_candidates(args) -> list[int]:
    if int(args.pid) > 0:
        return [int(args.pid)]
    if not psutil:
        raise RuntimeError("psutil is required to find process candidates")
    proc_name = args.process.lower()
    out: list[int] = []
    for proc in psutil.process_iter(["pid", "name", "exe"]):
        try:
            name = (proc.info.get("name") or "").lower()
            exe = (proc.info.get("exe") or "").lower()
            if name == proc_name or exe.endswith("\\" + proc_name):
                out.append(int(proc.info["pid"]))
        except Exception:
            continue
    if not out:
        raise RuntimeError(f"process not found: {args.process}")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Dump PathFind portal list. Default: safe RPM fingerprints only."
    )
    parser.add_argument("--pid", type=int, default=0, help="game process id (0 = auto-find)")
    parser.add_argument("--auto-pid", action="store_true", help="auto-find game_m2.exe")
    parser.add_argument("--process", default="game_m2.exe")
    parser.add_argument("--scene-id", type=int, default=17, help="label for pf_dump output file")
    parser.add_argument("--out", default="", help="output txt path (via-dll / unsafe-remote)")
    parser.add_argument(
        "--via-dll",
        action="store_true",
        help="call game dump via injected DLL on main thread (needs Runner inject)",
    )
    parser.add_argument(
        "--unsafe-remote",
        action="store_true",
        help="legacy CreateRemoteThread caller — often crashes game",
    )
    args = parser.parse_args()

    cfg = load_config()
    candidates = pick_candidates(args)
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
        base, _size = mem.module_base(cfg.get("game_module", "game_m2.exe"))
        stage = mem.read_stage() or 0
        pathfind = mem.read_ptr(stage + 0xD0) if stage else 0
        if not base or not stage or not pathfind:
            raise RuntimeError(
                f"bad pointers base={base:08X} stage={stage:08X} pathfind={pathfind or 0:08X}"
            )

        log(f"pid={pid} base={base:08X} stage={stage:08X} pathfind={pathfind:08X}")
        print_fingerprints(mem, pathfind)

        if args.via_dll:
            out = dump_via_dll(pid, int(args.scene_id), Path(args.out) if args.out else None)
            preview = safe_read_lines(out, 30)
            log("--- portal dump preview ---")
            if preview:
                for line in preview:
                    log(line)
            else:
                log(f"(preview skipped — file busy, open manually: {out})")
            log("DONE. Search Portal= in the file above.")
            return 0

        if args.unsafe_remote:
            out_dir = ROOT / "logs" / "pathfind"
            out_dir.mkdir(parents=True, exist_ok=True)
            out_path = Path(args.out) if args.out else out_dir / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_pathfind_portals.txt"
            dump_unsafe_remote(mem, pid, pathfind, int(base), out_path.resolve())
            if out_path.exists():
                for line in safe_read_lines(out_path, 20):
                    log(line)
            return 0

        log("")
        log("SAFE MODE: only fingerprints printed (game will NOT crash).")
        log("For full Portal= list use:  python tools/m2_dump_pathfind_portals.py --via-dll")
        log("Requires: Runner fresh inject with latest m2_attack_dll2.dll")
        log("Do NOT use default remote thread dump — it crashes the client.")
        return 0
    finally:
        mem.close()


if __name__ == "__main__":
    raise SystemExit(main())
