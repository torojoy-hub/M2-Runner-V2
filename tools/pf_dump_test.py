"""pf_dump_test — 调用 DLL PathFind dump"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

try:
    from tools._dev_bootstrap import ensure_project_root
except ImportError:
    from _dev_bootstrap import ensure_project_root

ensure_project_root()

from runner_v2.m2_pipe_client import M2PipeClient
from runner_v2.pathfind_dump_util import pf_dump_temp_path, wait_for_dump_file

log = lambda m: print(f"[PF_DUMP] {m}")


def main() -> None:
    pid_input = input("游戏 PID: ").strip()
    pid = int(pid_input) if pid_input.isdigit() else 0
    if not pid:
        log("无效 PID")
        return

    scene = input("scene_id (回车=17 大梁城下): ").strip()
    scene_id = int(scene) if scene.isdigit() else 17

    log(f"Connecting PID={pid} scene_id={scene_id}...")
    pipe = M2PipeClient(pid, log)
    rsp = pipe.pf_dump(scene_id)
    log(f"pf_dump: {'OK' if rsp else 'FAIL'}")

    fpath = wait_for_dump_file(scene_id, pid, timeout_sec=8.0) or pf_dump_temp_path(scene_id, pid)
    log(f"Output: {fpath}")

    print(f"\n=== type {fpath} ===")
    r = subprocess.run(
        [
            "cmd.exe",
            "/c",
            f'if exist "{fpath}" (type "{fpath}" & echo ---EOF---) else (echo FILE NOT FOUND)',
        ],
        capture_output=True,
        text=True,
        timeout=5,
    )
    print(r.stdout)
    if r.stderr:
        print(f"STDERR: {r.stderr}")

    r2 = subprocess.run(
        [
            "cmd.exe",
            "/c",
            f'if exist "{fpath}" (dir "{fpath}") else (echo NOT FOUND)',
        ],
        capture_output=True,
        text=True,
        timeout=5,
    )
    print(r2.stdout)


if __name__ == "__main__":
    main()
