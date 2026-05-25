# -*- coding: utf-8 -*-
"""
Print CONTRACT_BOARD core pointer snapshot (RPM / libmem).

Use when Codex CE MCP is available, or locally without CE:
  python tools/ce_contract_snapshot.py
  python tools/ce_contract_snapshot.py --pid 12345

Codex CE equivalent chains (base = game_m2.exe module base):
  stage:       read_pointer_chain(base, [0x00E3DEB4])
  player_id:   read_pointer_chain(base, [0x00E438DC, 0xA4])
  trade_handle: read_integer(base + 0x00E429FC, dword)
  HP mode 0:   stage -> +0x3C -> +0x10A4 -> +0x320 (mode)
               hp = [player_obj+0x1838], mp = [player_obj+0x1868]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.config import load_config  # noqa: E402
from runner_v2.core.snapshot import build_runtime_snapshot  # noqa: E402
from runner_v2.core.monsters import create_monster_scanner  # noqa: E402
from runner_v2.memory import ProcessMemory  # noqa: E402

try:
    import psutil
except Exception:
    psutil = None


def log(_: str) -> None:
    pass


def find_pid(name: str) -> int:
    if not psutil:
        return 0
    for p in psutil.process_iter(["pid", "name"]):
        try:
            if (p.info.get("name") or "").lower() == name.lower():
                return int(p.info["pid"])
        except Exception:
            continue
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--process", default="game_m2.exe")
    ap.add_argument("--pid", type=int, default=0)
    ap.add_argument("--scan-monsters", action="store_true")
    args = ap.parse_args()

    cfg = load_config()
    pid = int(args.pid or find_pid(args.process))
    if pid <= 0:
        print(json.dumps({"ok": False, "error": "game not running"}, indent=2))
        return 1

    mem = ProcessMemory(cfg, log)
    if not mem.open(pid):
        print(json.dumps({"ok": False, "error": "open failed", "pid": pid}, indent=2))
        return 1

    base, _ = mem.module_base("game_m2.exe")
    snap = build_runtime_snapshot(
        mem,
        monster_scanner=create_monster_scanner(use_rpm=True) if args.scan_monsters else None,
    )

    potion_cfg = {0x4EBE, 0x4EC2, 20158, 20162, 20157, 20159}
    potions = [
        {
            "slot": it.slot,
            "instance_id": hex(it.instance_id),
            "config_id": hex(it.config_id),
            "count": it.count,
        }
        for it in snap.inventory
        if it.config_id in potion_cfg
    ]

    out = {
        "ok": True,
        "pid": pid,
        "base": hex(base) if base else None,
        "stage": hex(snap.stage.stage) if snap.stage.ok else None,
        "player_id": hex(snap.stage.player_id) if snap.stage.ok else None,
        "hp": snap.player.hp if snap.player.ok else None,
        "mp": snap.player.mp if snap.player.ok else None,
        "hp_mode": snap.player.mode if snap.player.ok else None,
        "trade_handle": hex(snap.trade_handle),
        "monster_count": len(snap.monsters),
        "potions": potions,
        "codex_ce_chains": {
            "stage": {"base": "game_m2.exe", "offsets": [0x00E3DEB4]},
            "player_id": {"base": "game_m2.exe", "offsets": [0x00E438DC, 0xA4]},
            "trade_handle": {"address": "game_m2.exe+0x00E429FC", "type": "dword"},
        },
    }
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
