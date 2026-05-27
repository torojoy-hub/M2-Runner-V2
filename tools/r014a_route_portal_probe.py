# -*- coding: utf-8 -*-
"""
R-014A — RouteService 最小实测：读 scene/坐标 + 可选 pipe move_to + 观察传送。

不接 ScriptRuntime / 战斗 FSM / 拾取 / 补给 / YOLO。

用法（管理员、游戏已进图）：
  python tools/r014a_route_portal_probe.py --pid 19432
  python tools/r014a_route_portal_probe.py --pid 19432 --move --duration 90
  python tools/r014a_route_portal_probe.py --auto-pid --move

默认目标：大梁城下(scene17) → 雲夢湖(scene16) 静态边走点（ROUTE_EXECUTION_POINTS.csv）。
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.config import load_config  # noqa: E402
from runner_v2.core.memory_io import static_address  # noqa: E402
from runner_v2.core.offsets import GAME_MODULE, StageChild, StaticRVA  # noqa: E402
from runner_v2.core.player import PlayerReader  # noqa: E402
from runner_v2.core.stage import read_stage  # noqa: E402
from runner_v2.memory import ProcessMemory  # noqa: E402

try:
    import psutil
except ImportError:
    psutil = None

LOG_PATH = ROOT / "logs" / "r014a_route_probe.log"

# ROUTE_EXECUTION_POINTS.csv row 466 (static graph inset — NOT RT-verified on 大梁):
#   walk_to = (-1666.480, 3579.071, 115.363)  ← often unreachable / wrong sector
# CE manual (2026-05-24 bidirectional portal RT): 大梁城下 stand near door ~ (-1922, 2830)
PORTAL_WALK_17_TO_16_CSV = (-1666.480, 3579.071, 115.363)
PORTAL_WALK_17_TO_16 = (-1922.0, 2830.0, 0.0)  # CE RT; z=0 → DLL uses current unit Z
SCENE_HINTS = {
    17: ("大梁城下", ("snm17",)),
    16: ("雲夢湖", ("snm16",)),
    28: ("大梁商店街", ("snb28", "snm28")),
}


@dataclass
class SceneSnap:
    scene_id: int
    scene_name: str
    fp_a4: str
    fp_504: str
    pathfind: int
    stage: int


def log(msg: str, lines: list[str]) -> None:
    line = f"[R014A] {msg}"
    print(line, flush=True)
    lines.append(line)


def _noop_log(_msg: str) -> None:
    pass


def pid_alive(pid: int) -> bool:
    if not psutil:
        return True
    try:
        return psutil.pid_exists(int(pid))
    except Exception:
        return False


def pick_pid_auto() -> int:
    if not psutil:
        raise RuntimeError("需要 psutil：pip install psutil")
    candidates: list[tuple[int, int]] = []
    mem = ProcessMemory(load_config(), _noop_log)
    for proc in psutil.process_iter(["pid", "name"]):
        if (proc.info.get("name") or "").lower() != "game_m2.exe":
            continue
        pid = int(proc.pid)
        if not mem.open(pid):
            continue
        stage = static_address(mem, StaticRVA.STAGE)
        candidates.append((pid, stage))
        mem.close()
    if not candidates:
        raise RuntimeError("未找到 game_m2.exe")
    candidates.sort(key=lambda x: x[1], reverse=True)
    return candidates[0][0]


def scene_from_fingerprint(fp_a4: str, fp_504: str) -> tuple[int, str]:
    blob = f"{fp_a4}|{fp_504}".lower()
    for sid, (name, hints) in SCENE_HINTS.items():
        if any(h in blob for h in hints):
            return sid, name
    return 0, "unknown"


def read_scene_snap(mem: ProcessMemory, lines: list[str]) -> SceneSnap | None:
    stage = read_stage(mem)
    if not stage.ok:
        log(f"stage not ok: {stage.reason}", lines)
        return None
    fp = mem.read_fingerprint() if hasattr(mem, "read_fingerprint") else None
    fp_a4 = getattr(fp, "fp_a4", "") if fp else ""
    fp_504 = getattr(fp, "fp_504", "") if fp else ""
    if fp and not getattr(fp, "ok", False):
        log("read_fingerprint failed (pipe/DLL)", lines)
    sid, sname = scene_from_fingerprint(fp_a4, fp_504)
    pf = int(mem.read_ptr(int(stage.stage) + StageChild.PATHFIND) or 0) if stage.stage else 0
    snap = SceneSnap(
        scene_id=sid,
        scene_name=sname,
        fp_a4=fp_a4,
        fp_504=fp_504,
        pathfind=pf,
        stage=int(stage.stage or 0),
    )
    log(
        f"scene_id={sid} ({sname}) pathfind=0x{pf:08X} fp_a4='{fp_a4}' fp_504='{fp_504}'",
        lines,
    )
    return snap


def read_player_xy(mem: ProcessMemory, lines: list[str]) -> tuple[float, float, str] | None:
    pr = PlayerReader(mem)
    w = pr.read_world_xy()
    if not w:
        log("player xy: NOT_AVAILABLE", lines)
        return None
    log(f"player xy=({w.x:.2f}, {w.y:.2f}) source={w.source}", lines)
    return w.x, w.y, w.source


def dist_xy(ax: float, ay: float, bx: float, by: float) -> float:
    return float(math.hypot(ax - bx, ay - by))


def main() -> int:
    ap = argparse.ArgumentParser(description="R-014A route/portal minimal probe")
    ap.add_argument("--pid", type=int, default=0)
    ap.add_argument("--auto-pid", action="store_true")
    ap.add_argument("--move", action="store_true", help="issue one pipe move_to toward portal walk point")
    ap.add_argument("--duration", type=float, default=60.0, help="poll seconds after move")
    ap.add_argument("--arrive-radius", type=float, default=200.0)
    ap.add_argument("--target-x", type=float, default=PORTAL_WALK_17_TO_16[0])
    ap.add_argument("--target-y", type=float, default=PORTAL_WALK_17_TO_16[1])
    ap.add_argument("--target-z", type=float, default=PORTAL_WALK_17_TO_16[2])
    ap.add_argument(
        "--use-csv-target",
        action="store_true",
        help="use ROUTE_EXECUTION_POINTS.csv static inset (-1666,3579) instead of CE portal (~-1922,2830)",
    )
    args = ap.parse_args()

    lines: list[str] = []
    pid = int(args.pid)
    if args.auto_pid or pid <= 0:
        pid = pick_pid_auto()
        log(f"auto pid={pid}", lines)
    elif not pid_alive(pid):
        log(f"pid={pid} not running — restart game or use --auto-pid", lines)
        return 2

    cfg = load_config()
    mem = ProcessMemory(cfg, lambda m: log(m, lines))
    if not mem.open(pid):
        log(f"open pid={pid} FAILED (admin? game running?)", lines)
        return 2

    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    log(f"=== R-014A start pid={pid} move={args.move} ===", lines)

    t0_scene = read_scene_snap(mem, lines)
    t0_xy = read_player_xy(mem, lines)
    if not t0_xy:
        log("ABORT: cannot read player xy — wrong pid, not in-game, or need admin", lines)
        mem.close()
        return 2
    if t0_scene and t0_scene.scene_id not in (0, 17):
        log(
            f"WARN: expected start scene_id=17 (大梁城下); got {t0_scene.scene_id}. "
            "Use --target-* or stand on 大梁 before test.",
            lines,
        )

    tx, ty, tz = float(args.target_x), float(args.target_y), float(args.target_z)
    if args.use_csv_target and args.target_x == PORTAL_WALK_17_TO_16[0] and args.target_y == PORTAL_WALK_17_TO_16[1]:
        tx, ty, tz = PORTAL_WALK_17_TO_16_CSV
        log(f"target source=ROUTE_EXECUTION_POINTS.csv static inset ({tx:.2f}, {ty:.2f}, {tz:.2f})", lines)
    else:
        log(
            f"target source=CE portal default ({tx:.2f}, {ty:.2f}, {tz:.2f}); "
            f"override with --target-x/y or stand+manual click coords",
            lines,
        )
    log(f"portal walk target=({tx:.2f}, {ty:.2f}, {tz:.2f}) z={tz:.2f}", lines)

    move_ok = False
    if args.move:
        dll_ready = mem.ensure_dll_ready(timeout_sec=15.0) if hasattr(mem, "ensure_dll_ready") else False
        log(f"dll_pipe_ready={dll_ready}", lines)
        if dll_ready and hasattr(mem, "move_to"):
            move_ok = bool(mem.move_to(tx, ty, tz))
            log(f"[V2_ROUTE] move_to x={tx:.1f} y={ty:.1f} ok={move_ok} (check DLL diag MOVE_TO / restart game after rebuild)", lines)
        else:
            log("move_to SKIPPED: DLL pipe not ready", lines)
    else:
        log("move_to SKIPPED (--move not set); read-only baseline", lines)

    t_start = time.time()
    last_xy = t0_xy
    arrived = False
    scene_changed = False
    scene_before = t0_scene.scene_id if t0_scene else 0

    while time.time() - t_start < max(0.0, float(args.duration)):
        time.sleep(2.0)
        sc = read_scene_snap(mem, lines)
        xy = read_player_xy(mem, lines)
        if xy:
            last_xy = xy
            d = dist_xy(xy[0], xy[1], tx, ty)
            log(f"dist_to_target={d:.1f} arrive_radius={args.arrive_radius}", lines)
            if d <= float(args.arrive_radius):
                arrived = True
                log("ARRIVE: within radius of portal walk point", lines)
        if sc and scene_before and sc.scene_id and sc.scene_id != scene_before:
            scene_changed = True
            log(f"SCENE_CHANGE: {scene_before} -> {sc.scene_id} ({sc.scene_name})", lines)
        if scene_changed:
            break

    # Verdict
    moved = False
    if t0_xy and last_xy:
        xy_end = read_player_xy(mem, lines)
        if xy_end and t0_xy:
            delta = dist_xy(t0_xy[0], t0_xy[1], xy_end[0], xy_end[1])
            moved = delta > 30.0
            log(f"position_delta_since_start={delta:.1f}", lines)

    if args.move and not moved:
        log("VERDICT: **A — move_to 不生效** (坐标几乎不动；DLL call_move_to 仍为 stub)", lines)
    elif arrived and not scene_changed:
        log("VERDICT: **B — 到点但不进门** (需 PathFind 进 Portal AABB 或手动点门)", lines)
    elif scene_changed:
        log("VERDICT: **PASS — scene_id 已变化**", lines)
    elif not args.move:
        log("VERDICT: read-only OK; re-run with --move for navigation test", lines)
    else:
        log("VERDICT: inconclusive (timeout)", lines)

    log(f"=== R-014A end move_ok={move_ok} arrived={arrived} scene_changed={scene_changed} ===", lines)
    LOG_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    log(f"wrote {LOG_PATH}", lines)
    mem.close()
    return 0 if scene_changed else (1 if args.move and not moved else 0)


if __name__ == "__main__":
    raise SystemExit(main())
