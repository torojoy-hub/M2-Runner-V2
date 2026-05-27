#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""REQ-R015 headless smoke — same chain as 地图/门 tab (no Tk)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.config import ROOT as RUNNER_ROOT, load_config  # noqa: E402
from runner_v2.memory import ProcessMemory  # noqa: E402
from runner_v2.pathfind_dump_util import (  # noqa: E402
    copy_dump_to_logs,
    count_portal_lines,
    format_fingerprint_line,
    scene_id_from_fingerprint,
    wait_for_dump_file,
)

LOGS_PATHFIND = RUNNER_ROOT / "logs" / "pathfind"
LOG_TAG = "[V2_ROUTE_UI]"


def log(msg: str) -> None:
    print(f"{LOG_TAG} {msg}", flush=True)


def find_game_pid(process: str) -> int:
    try:
        import psutil
    except ImportError as exc:
        raise RuntimeError("psutil required for --auto-pid") from exc
    proc_name = process.lower()
    for proc in psutil.process_iter(["pid", "name", "exe"]):
        try:
            name = (proc.info.get("name") or "").lower()
            exe = (proc.info.get("exe") or "").lower()
            if name == proc_name or exe.endswith("\\" + proc_name):
                return int(proc.info["pid"])
        except Exception:
            continue
    raise RuntimeError(f"process not found: {process}")


def main() -> int:
    ap = argparse.ArgumentParser(description="REQ-R015 portal dump smoke (UI chain)")
    ap.add_argument("--pid", type=int, default=0)
    ap.add_argument("--auto-pid", action="store_true")
    ap.add_argument("--process", default="game_m2.exe")
    ap.add_argument("--scene-id", type=int, default=17)
    ap.add_argument("--inject", action="store_true", help="call ensure_dll_ready if pipe down")
    args = ap.parse_args()

    pid = int(args.pid)
    if args.auto_pid or pid <= 0:
        pid = find_game_pid(args.process)

    cfg = load_config()
    mem = ProcessMemory(cfg, log)
    if not mem.open(pid):
        log(f"portal dump FAIL: cannot open pid={pid}")
        return 1

    try:
        if args.inject and callable(getattr(mem, "ensure_dll_ready", None)):
            if not mem.ensure_dll_ready(timeout_sec=12.0):
                log("portal dump FAIL: DLL inject/ready timeout")
                return 1

        fp = mem.read_fingerprint() if callable(getattr(mem, "read_fingerprint", None)) else None
        log(f"refresh_map: {format_fingerprint_line(fp)}")
        xy = mem.read_player_xy() if callable(getattr(mem, "read_player_xy", None)) else None
        if xy:
            log(f"coords: ({float(xy[0]):.1f}, {float(xy[1]):.1f})")

        sid_fp = None
        if fp:
            sid_fp = scene_id_from_fingerprint(str(getattr(fp, "fp_a4", "")), str(getattr(fp, "fp_504", "")))
        scene_id = int(args.scene_id)
        if sid_fp is not None:
            log(f"fill scene_id from fp: {sid_fp} (using export scene_id={scene_id})")

        pf_dump = getattr(mem, "pf_dump", None)
        if not callable(pf_dump):
            log("portal dump FAIL: pf_dump not on ProcessMemory")
            return 1

        log(f"pf_dump scene_id={scene_id} pid={pid}")
        if not pf_dump(scene_id):
            log("portal dump FAIL: pipe pf_dump returned false")
            return 1

        src = wait_for_dump_file(scene_id, pid, timeout_sec=10.0)
        if src is None:
            log("portal dump FAIL: temp dump file timeout")
            return 1

        dest = copy_dump_to_logs(src, LOGS_PATHFIND, scene_id)
        if dest is None or dest.stat().st_size <= 0:
            log(f"portal dump FAIL: copy to logs/pathfind failed (src={src})")
            return 1

        portals = count_portal_lines(dest)
        log(f"portal dump OK -> {dest} ({dest.stat().st_size} bytes, portals={portals})")
        return 0 if portals > 0 else 2
    finally:
        mem.close()


if __name__ == "__main__":
    raise SystemExit(main())
