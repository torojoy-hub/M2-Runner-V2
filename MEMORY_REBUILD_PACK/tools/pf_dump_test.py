"""
pf_dump_test.py — 调用 DLL 的 PathFind dump 功能
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.m2_pipe_client import M2PipeClient

log = lambda m: print(f"[PF_DUMP] {m}")


def main():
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

    fpath = Path(tempfile.gettempdir()) / f"m2_pf_dump_scene{scene_id}.txt"
    log(f"Output (expected): {fpath}")

    if fpath.is_file():
        print(fpath.read_text(encoding="utf-8", errors="replace")[:4000])
    else:
        print("FILE NOT FOUND — check %TEMP%\\m2_pf_dump_scene*.txt")


if __name__ == "__main__":
    main()
