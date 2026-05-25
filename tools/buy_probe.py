# -*- coding: utf-8 -*-
"""
单次购买探测：trade_handle 打开后，对若干 item_no 各买 1 个，对比背包 20158/20162 数量。

用法（先开游戏、手动打开 NPC 商店直到交易窗口打开）：
  cd "RUNNER V2"
  python tools/buy_probe.py
  python tools/buy_probe.py --pid 12345
  python tools/buy_probe.py --wait-sec 120
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.config import load_config  # noqa: E402
from runner_v2.memory import ProcessMemory  # noqa: E402

try:
    import psutil
except Exception:
    psutil = None

TRACK_CONFIG_DECIMAL = (20158, 20162)
BUY_SEQUENCE = (20158, 20162, 10, 12)


def log(msg: str) -> None:
    print(msg, flush=True)


def find_pid(process_name: str) -> int:
    if not psutil:
        raise RuntimeError("需要 psutil：pip install psutil")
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
        raise RuntimeError(f"找不到进程: {process_name}")
    if len(matches) > 1:
        log(f"[buy_probe] 多个进程，使用第一个 PID={matches[0].pid}")
    return int(matches[0].pid)


def read_trade_handle(mem: ProcessMemory) -> int:
    base = mem.game_base()
    if not base:
        return 0
    return int(mem.read_u32(base + mem.offset("trade_handle_static")) or 0)


def counts_for_track(items: list[dict]) -> dict[int, int]:
    out = {cid: 0 for cid in TRACK_CONFIG_DECIMAL}
    for row in items or []:
        cid = int(row.get("config_id") or 0)
        if cid in out:
            out[cid] += int(row.get("count") or 0)
    return out


def fmt_counts(counts: dict[int, int]) -> str:
    return "  ".join(f"{cid}={counts.get(cid, 0)}" for cid in TRACK_CONFIG_DECIMAL)


def wait_trade_handle(mem: ProcessMemory, timeout_sec: float, poll_sec: float) -> int:
    deadline = time.time() + float(timeout_sec)
    while time.time() < deadline:
        h = read_trade_handle(mem)
        if h:
            return h
        ok_pipe, pipe_h = False, 0
        if mem.dll_injected and mem.pipe_client:
            try:
                ok_pipe, pipe_h = mem.pipe_client.trade_check()
            except Exception:
                pass
        if ok_pipe and pipe_h:
            log(f"[buy_probe] pipe trade_check handle=0x{int(pipe_h):X} (static slot still 0?)")
        time.sleep(poll_sec)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="NPC buy probe (1 each, no loop)")
    parser.add_argument("--process", default="game_m2.exe")
    parser.add_argument("--pid", type=int, default=0)
    parser.add_argument("--wait-sec", type=float, default=180.0, help="等待 trade_handle 最长时间")
    parser.add_argument("--poll-sec", type=float, default=0.5)
    parser.add_argument("--no-inject", action="store_true", help="不尝试注入 DLL")
    args = parser.parse_args()

    cfg = load_config()
    pid = int(args.pid or find_pid(args.process))
    log(f"[buy_probe] PID={pid}")

    mem = ProcessMemory(cfg, log)
    if not mem.open(pid):
        log("[buy_probe] 打开进程失败（试管理员运行）")
        return 1

    if not args.no_inject:
        mem.ensure_dll_injected()
        if mem.dll_injected:
            log("[buy_probe] DLL 管道已连接")
        else:
            log("[buy_probe] 警告: DLL 未注入，trade_buy 可能失败")

    log(f"[buy_probe] 请在游戏内打开 NPC 商店（贩卖/交易窗口），等待 trade_handle != 0 ...")
    handle = wait_trade_handle(mem, args.wait_sec, args.poll_sec)
    if not handle:
        log("[buy_probe] 超时: trade_handle 仍为 0，请先打开商店再运行")
        mem.close()
        return 2

    log(f"[buy_probe] trade_handle=0x{handle:X} OK")

    items0 = mem.scan_inventory_libmem()
    baseline = counts_for_track(items0)
    log(f"[buy_probe] baseline inventory ({len(items0)} slots): {fmt_counts(baseline)}")

    for item_no in BUY_SEQUENCE:
        before = counts_for_track(mem.scan_inventory_libmem())
        log(f"\n[buy_probe] --- trade_buy({item_no}, 1) ---")
        log(f"  before: {fmt_counts(before)}")

        try:
            ok_call = bool(mem.trade_buy(int(item_no), 1))
        except Exception as exc:
            ok_call = False
            log(f"  call:   EXCEPTION {exc}")

        time.sleep(1.0)
        after = counts_for_track(mem.scan_inventory_libmem())
        log(f"  after:  {fmt_counts(after)}")
        log(f"  call:   {'OK' if ok_call else 'FAIL'}")

        if int(item_no) in TRACK_CONFIG_DECIMAL:
            ok_item = after.get(int(item_no), 0) > before.get(int(item_no), 0)
        else:
            ok_item = after != before
        log(f"  result: {'PASS' if ok_item else 'no_count_change'} (shop_index/config probe)")

    log("\n[buy_probe] done (single pass, qty=1 each)")
    mem.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
