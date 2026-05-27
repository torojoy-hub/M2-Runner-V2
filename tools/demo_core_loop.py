# -*- coding: utf-8 -*-
"""
在游戏里试「core FSM」打怪小闭环（独立 demo，不走 app 主循环）。

用法（先开游戏、进图、旁边有怪，建议管理员运行）：
  cd "RUNNER V2"
  python tools/demo_core_loop.py

可选：
  python tools/demo_core_loop.py --pid 12345
  python tools/demo_core_loop.py --interval 0.5 --max-dist 200

按 Ctrl+C 停止。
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
from runner_v2.core.combat_fsm import CombatFsm  # noqa: E402
from runner_v2.core.combat_gateway import create_attack_gateway  # noqa: E402
from runner_v2.core.contracts.types import CombatFsmState  # noqa: E402
from runner_v2.core.monsters import create_monster_scanner  # noqa: E402
from runner_v2.core.snapshot import build_runtime_snapshot  # noqa: E402
from runner_v2.core.targeting import (  # noqa: E402
    TargetingPolicy,
    attach_distances,
    targeting_policy_from_config,
)
from runner_v2.memory import ProcessMemory  # noqa: E402

try:
    import psutil
except Exception:
    psutil = None


def log(msg: str) -> None:
    print(msg, flush=True)


def find_pid(process_name: str) -> int:
    if not psutil:
        raise RuntimeError("需要安装 psutil：pip install psutil")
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
        raise RuntimeError(f"找不到进程：{process_name}（请先开游戏）")
    if len(matches) > 1:
        log(f"[demo] 找到多个进程，用第一个 PID={matches[0].pid}")
    return int(matches[0].pid)


class _MemAdapter:
    """ProcessMemory.read -> read_bytes，给 core 用。"""

    def __init__(self, mem: ProcessMemory):
        self._mem = mem

    def __getattr__(self, name: str):
        return getattr(self._mem, name)

    def read_bytes(self, address: int, size: int) -> bytes | None:
        return self._mem.read(int(address), int(size))

    def read_ptr(self, address: int, pointer_size: int = 4) -> int | None:
        return self._mem.read_ptr(int(address), int(pointer_size))


def _state_cn(state: CombatFsmState) -> str:
    return {
        CombatFsmState.IDLE: "空闲",
        CombatFsmState.ACQUIRE_TARGET: "锁定目标",
        CombatFsmState.ATTACKING: "攻击中",
        CombatFsmState.WAIT_DEATH: "等怪死",
        CombatFsmState.PAUSED: "暂停",
        CombatFsmState.REST: "休息",
    }.get(state, str(state))


def main() -> int:
    parser = argparse.ArgumentParser(description="RUNNER V2 core 打怪演示（扫怪→选怪→打一下→等死）")
    parser.add_argument("--process", default="game_m2.exe", help="进程名")
    parser.add_argument("--pid", type=int, default=0, help="直接指定 PID")
    parser.add_argument("--interval", type=float, default=0.45, help="每轮间隔秒")
    parser.add_argument("--max-dist", type=float, default=0.0, help="攻击距离，0=读配置")
    parser.add_argument("--no-pipe", action="store_true", help="不用 DLL 管道，只用远程 thiscall")
    parser.add_argument("--ticks", type=int, default=0, help="跑 N 轮后退出，0=一直跑")
    args = parser.parse_args()

    cfg = load_config()
    pid = int(args.pid or find_pid(args.process))
    policy = targeting_policy_from_config(cfg)
    if args.max_dist > 0:
        policy = TargetingPolicy(
            max_dist=float(args.max_dist),
            require_alive=policy.require_alive,
            require_hp_positive=policy.require_hp_positive,
            min_hp=policy.min_hp,
            blacklist_ids=policy.blacklist_ids,
            use_priority_tiers=False,
        )
    tier = policy.tier_policy
    max_dist = float(tier.p4_dist if tier else policy.max_dist)

    log("=" * 56)
    log("  RUNNER V2 · core 打怪演示")
    log("  流程：扫怪 → 选最近 → 打 1 下 → 等怪消失")
    log("  攻击：游戏内 0x006538B0（不是鼠标点）")
    log("=" * 56)
    log(f"[demo] 连接 PID={pid} ...")

    mem = ProcessMemory(cfg, log)
    if not mem.open(pid):
        log("[demo] 连接失败。请用管理员身份运行，并确认游戏已开。")
        return 1

    adapter = _MemAdapter(mem)
    if cfg.get("dll_attack_enabled", True) and not args.no_pipe:
        log("[demo] 尝试注入攻击 DLL（和平时 Runner 一样）...")
        mem.ensure_dll_injected()
        if mem.dll_injected:
            log("[demo] DLL 已就绪，攻击走管道 direct 模式")
        else:
            log("[demo] DLL 未就绪，将尝试远程 thiscall（需执行权限）")
    else:
        log("[demo] 未用 DLL，仅远程 thiscall")

    scanner = create_monster_scanner(use_rpm=True)
    gateway = create_attack_gateway(adapter, prefer_pipe=not args.no_pipe)
    fsm = CombatFsm(
        policy=policy,
        attack_gateway=gateway,
        attack_contract_ready=True,
        max_attacks_per_target=1,
        global_attack_interval_sec=float(
            cfg.get(
                "memory_reattack_interval_sec",
                cfg.get("combat_tick_sec", 0.45),
            )
        ),
        hp_stall_enabled=bool(cfg.get("combat_hp_stall_enabled", False)),
        hp_stall_switch_dist=float(cfg.get("combat_hp_stall_switch_dist", 200)),
        hp_stall_switch_sec=float(cfg.get("combat_hp_stall_switch_sec", 8.0)),
        preempt_higher_tier=bool(cfg.get("combat_preempt_higher_tier", True)),
        stall_blacklist_sec=float(cfg.get("combat_stall_blacklist_sec", 8.0)),
    )

    if policy.use_priority_tiers and tier:
        log(
            "[demo] target tiers: P0 specified -> P1<{} -> P1.5<={} -> P2<={} -> P3<={} -> P4<={} -> P5<={}".format(
                int(tier.p1_dist),
                int(tier.p15_dist),
                int(tier.p2_dist),
                int(tier.p3_dist),
                int(tier.p4_dist),
                int(tier.p5_dist),
            )
        )
        if tier.p0_force_names:
            log(f"[demo] P0 指定怪名: {', '.join(sorted(tier.p0_force_names)[:8])}")
    else:
        log(f"[demo] 攻击距离={max_dist}")
    log(f"[demo] 间隔={args.interval}s")
    log("[demo] 开始循环，按 Ctrl+C 停止\n")

    tick = 0
    attacks = 0
    try:
        while True:
            tick += 1
            snap = build_runtime_snapshot(adapter, tick_id=tick, monster_scanner=scanner)
            n_mon = len(snap.monsters)
            hp = snap.player.hp if snap.player.ok else 0
            px = snap.player.x if snap.player.ok else 0.0
            py = snap.player.y if snap.player.ok else 0.0

            if not snap.stage.ok:
                log(f"[{tick:04d}] 读内存失败：{snap.stage.reason or 'stage'}")
            elif not snap.player.ok:
                log(f"[{tick:04d}] 玩家数据不可用：{snap.player.reason or 'player'}")
            else:
                res = fsm.tick(snap)
                if res.attack_attempted:
                    attacks += 1
                tid = res.target_id
                tid_hex = f"0x{tid:08X}" if tid else "-"
                tier_tag = res.pick_reason if res.pick_reason in ("P0", "P1", "P2", "P3", "P4") else ""
                line = (
                    f"[{tick:04d}] 怪={n_mon:2d}  我HP={hp}  "
                    f"状态={_state_cn(res.state)}  目标={tid_hex}"
                )
                if tier_tag:
                    line += f"  [{tier_tag}]"
                if res.attack_attempted:
                    ok = "成功" if res.attack_ok else "失败"
                    line += f"  >>> 打了1下({ok}) {res.attack_detail}"
                elif res.blocked_reason:
                    line += f"  ({res.blocked_reason})"
                    if res.blocked_reason == "no_candidates" and n_mon > 0:
                        ranked = attach_distances(snap.monsters, px, py)
                        nearest = min(ranked, key=lambda m: m.dist)
                        if tier:
                            line += (
                                f"  坐标=({px:.0f},{py:.0f}) 最近={nearest.dist:.0f}"
                                f" P4限{tier.p4_dist:.0f}"
                            )
                        else:
                            line += (
                                f"  坐标=({px:.0f},{py:.0f}) 最近怪距={nearest.dist:.0f}"
                                f" 限{max_dist:.0f}"
                            )
                log(line)

            if args.ticks > 0 and tick >= args.ticks:
                break
            time.sleep(max(0.05, float(args.interval)))
    except KeyboardInterrupt:
        log("\n[demo] 用户停止")
    finally:
        mem.close()

    log(f"[demo] 结束。共 {tick} 轮，发起攻击 {attacks} 次。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
