# -*- coding: utf-8 -*-
"""
Memory probe for RUNNER V2.

This tool is intentionally read-only. It attaches to game_m2.exe, records
known pointers/structures, and compares snapshots taken before and after an
in-game action such as return-to-town, opening a bag, talking to an NPC, or
teleporting to a map.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.config import load_config  # noqa: E402
from runner_v2.memory import ProcessMemory  # noqa: E402

try:
    import psutil
except Exception:  # pragma: no cover
    psutil = None


LOG_DIR = ROOT / "logs"
SNAP_DIR = LOG_DIR / "memory_probe"


def log(msg: str) -> None:
    print(msg, flush=True)


def find_pid(process_name: str) -> int:
    if not psutil:
        raise RuntimeError("psutil is not available")
    name = process_name.lower()
    matches = []
    for proc in psutil.process_iter(["pid", "name", "exe"]):
        try:
            proc_name = (proc.info.get("name") or "").lower()
            exe = (proc.info.get("exe") or "").lower()
            if proc_name == name or exe.endswith("\\" + name):
                matches.append(proc)
        except Exception:
            continue
    if not matches:
        raise RuntimeError(f"process not found: {process_name}")
    if len(matches) > 1:
        log("[PROBE] multiple processes found, using first: " + ", ".join(str(p.pid) for p in matches))
    return int(matches[0].pid)


def read_block(mem: ProcessMemory, name: str, base: int, size: int, step: int = 4) -> dict:
    items = []
    if not base or size <= 0:
        return {"name": name, "base": base, "size": size, "items": items}
    for off in range(0, int(size), int(step)):
        addr = int(base) + off
        raw = mem.read(addr, 4)
        if not raw:
            continue
        u32 = int.from_bytes(raw, "little", signed=False)
        i32 = int.from_bytes(raw, "little", signed=True)
        f32 = None
        try:
            import struct

            fv = struct.unpack("<f", raw)[0]
            if math.isfinite(fv) and abs(fv) < 1000000.0:
                f32 = round(float(fv), 4)
        except Exception:
            pass
        text = ""
        if 0x10000 <= u32 <= 0x7FFFFFFF:
            try:
                text = mem.read_c_string(u32, 48)
            except Exception:
                text = ""
        items.append(
            {
                "off": off,
                "addr": addr,
                "u32": u32,
                "i32": i32,
                "f32": f32,
                "ptr_text": text,
            }
        )
    return {"name": name, "base": base, "size": size, "items": items}


def add_static_windows(mem: ProcessMemory, cfg: dict, blocks: list[dict]) -> None:
    module = cfg.get("game_module", "game_m2.exe")
    offsets = [
        ("static_player_xy", cfg.get("player_static_coord_pairs", [{}])[0].get("x_offset", "00DED268"), 0x80),
        ("static_hover", cfg.get("hover_world_x_offset", "00DED274"), 0x100),
        ("static_stage_entry", cfg.get("stage_static_offset", "00E3DEB4"), 0x300),
        ("static_client_entry", cfg.get("client_static_offset", "00E438DC"), 0x300),
    ]
    for name, off_s, size in offsets:
        try:
            center = mem.static_addr(module, off_s)
            base = max(0, center - 0x40)
            blocks.append(read_block(mem, name, base, size))
        except Exception as e:
            blocks.append({"name": name, "error": str(e)})


def make_snapshot(pid: int, label: str) -> dict:
    cfg = load_config()
    mem = ProcessMemory(cfg, log)
    if not mem.open(pid):
        raise RuntimeError(f"failed to open pid={pid}")
    try:
        module = cfg.get("game_module", "game_m2.exe")
        module_base, module_size = mem.module_base(module)
        stage = mem.read_stage() or 0
        client = mem.read_client() or 0
        action = mem.read_action_manager() or 0
        player_xy = mem.read_player_xy()
        hover = mem.read_hover_sample()
        current_target = mem.read_current_target_id()
        player_id = mem.read_player_id()
        monster_system = 0
        if stage:
            monster_system = mem.read_ptr(stage + mem.parse_hex(cfg.get("stage_monster_system_offset", "44"))) or 0

        blocks: list[dict] = []
        add_static_windows(mem, cfg, blocks)
        blocks.append(read_block(mem, "stage", stage, 0x500))
        blocks.append(read_block(mem, "client", client, 0x800))
        blocks.append(read_block(mem, "action_manager", action, 0x700))
        blocks.append(read_block(mem, "monster_system", monster_system, 0x300))

        rows = mem.scan_monsters(force=True)
        monsters = [
            {
                "id": int(r.id),
                "obj": int(r.obj),
                "hp": int(r.hp),
                "max_hp": int(r.max_hp),
                "level": int(r.level),
                "x": float(r.x),
                "y": float(r.y),
                "z": float(r.z),
                "name": r.name,
            }
            for r in rows[:32]
        ]

        return {
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "label": label,
            "pid": pid,
            "module": {"name": module, "base": module_base, "size": module_size},
            "known": {
                "stage": stage,
                "client": client,
                "action_manager": action,
                "monster_system": monster_system,
                "player_xy": player_xy,
                "hover": hover,
                "current_target": current_target,
                "player_id": player_id,
                "scan_debug": mem.last_scan_debug,
            },
            "monsters": monsters,
            "blocks": blocks,
        }
    finally:
        mem.close()


def save_snapshot(snap: dict) -> Path:
    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    safe_label = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in snap["label"]) or "snap"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = SNAP_DIR / f"{stamp}_{safe_label}.json"
    path.write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_snapshot(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def flatten_items(snap: dict) -> dict[tuple[str, int], dict]:
    out = {}
    for block in snap.get("blocks", []):
        name = block.get("name", "")
        for item in block.get("items", []):
            out[(name, int(item["off"]))] = item
    return out


def diff_snapshots(before: dict, after: dict, limit: int = 120) -> list[dict]:
    a = flatten_items(before)
    b = flatten_items(after)
    rows = []
    for key, old in a.items():
        new = b.get(key)
        if not new:
            continue
        if old.get("u32") == new.get("u32"):
            continue
        score = 0
        if old.get("f32") != new.get("f32"):
            score += 2
        if old.get("ptr_text") or new.get("ptr_text"):
            score += 3
        delta = int(new["u32"]) - int(old["u32"])
        if abs(delta) < 100000:
            score += 1
        rows.append(
            {
                "block": key[0],
                "off": f"+{key[1]:X}",
                "addr": f"{int(new['addr']):08X}",
                "old_u32": old.get("u32"),
                "new_u32": new.get("u32"),
                "old_f32": old.get("f32"),
                "new_f32": new.get("f32"),
                "old_text": old.get("ptr_text"),
                "new_text": new.get("ptr_text"),
                "score": score,
            }
        )
    rows.sort(key=lambda r: (-int(r["score"]), r["block"], r["off"]))
    return rows[:limit]


def cmd_snapshot(args: argparse.Namespace) -> None:
    pid = int(args.pid or find_pid(args.process))
    snap = make_snapshot(pid, args.label)
    path = save_snapshot(snap)
    known = snap["known"]
    log(f"[PROBE] saved {path}")
    log(
        "[PROBE] known "
        f"stage={known['stage']:08X} client={known['client']:08X} "
        f"action={known['action_manager']:08X} monster_system={known['monster_system']:08X} "
        f"player_xy={known['player_xy']} target={known['current_target']:08X} "
        f"monsters={len(snap['monsters'])}"
    )


def cmd_diff(args: argparse.Namespace) -> None:
    before = load_snapshot(args.before)
    after = load_snapshot(args.after)
    rows = diff_snapshots(before, after, args.limit)
    log(f"[PROBE] diff {Path(args.before).name} -> {Path(args.after).name}, changed={len(rows)}")
    for r in rows:
        log(
            f"{r['block']:20s} {r['off']:>6s} addr={r['addr']} "
            f"u32 {r['old_u32']}->{r['new_u32']} "
            f"f32 {r['old_f32']}->{r['new_f32']} "
            f"text {r['old_text']!r}->{r['new_text']!r}"
        )


def cmd_watch(args: argparse.Namespace) -> None:
    pid = int(args.pid or find_pid(args.process))
    paths = []
    start = time.time()
    idx = 0
    while time.time() - start <= float(args.seconds):
        snap = make_snapshot(pid, f"{args.label}_{idx:03d}")
        path = save_snapshot(snap)
        paths.append(path)
        known = snap["known"]
        log(f"[PROBE] {idx:03d} {path.name} xy={known['player_xy']} monsters={len(snap['monsters'])}")
        idx += 1
        time.sleep(float(args.interval))
    if len(paths) >= 2:
        rows = diff_snapshots(load_snapshot(paths[0]), load_snapshot(paths[-1]), args.limit)
        out = SNAP_DIR / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{args.label}_watch_diff.json"
        out.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        log(f"[PROBE] first-last diff saved {out}")


def main() -> None:
    parser = argparse.ArgumentParser(description="RUNNER V2 memory probe")
    parser.add_argument("--pid", type=int, default=0)
    parser.add_argument("--process", default="game_m2.exe")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_snapshot = sub.add_parser("snapshot")
    p_snapshot.add_argument("--label", default="snap")
    p_snapshot.set_defaults(func=cmd_snapshot)

    p_diff = sub.add_parser("diff")
    p_diff.add_argument("before")
    p_diff.add_argument("after")
    p_diff.add_argument("--limit", type=int, default=120)
    p_diff.set_defaults(func=cmd_diff)

    p_watch = sub.add_parser("watch")
    p_watch.add_argument("--label", default="watch")
    p_watch.add_argument("--seconds", type=float, default=20.0)
    p_watch.add_argument("--interval", type=float, default=1.0)
    p_watch.add_argument("--limit", type=int, default=120)
    p_watch.set_defaults(func=cmd_watch)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
