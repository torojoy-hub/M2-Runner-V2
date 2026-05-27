# -*- coding: utf-8 -*-
"""Bus V2 主循环 — 读雷达 / 战斗思考 / 管道写入分离。"""
from __future__ import annotations

import time
from typing import Any, Callable

from .core.attack_profile import resolve_attack_path


class BusRunnerLoop:
    """
    1. MemoryRadar 后台 RPM 扫怪；答题快照经 Writer 刷新
    2. CoreCombat FSM 在主循环思考；攻击经 run_pipe 同步
    3. PipeWriter 单线程执行全部 DLL 管道 I/O
    4. Quiz/potion/pickup/supply/combat orchestration via ServiceManager
    """

    def __init__(
        self,
        cfg: dict,
        bus: Any,
        radar: Any,
        combat: Any,
        writer: Any,
        mem: Any,
        log: Callable[[str], None],
        *,
        manager: Any = None,
        stop_event: Any = None,
    ):
        self.cfg = cfg
        self.bus = bus
        self.radar = radar
        self.combat = combat
        self.writer = writer
        self.mem = mem
        self.log = log
        self.manager = manager
        self.stop_event = stop_event
        self._heartbeat_at = time.time()

    def tick_interval(self) -> float:
        return float(self.cfg.get("combat_tick_sec", 0.08))

    def run_once(self) -> None:
        if self.stop_event and self.stop_event.is_set():
            return
        combat_on = bool(self.combat and self.combat.running)
        self.radar.set_combat_active(combat_on)
        self.radar.refresh_dialog_main()
        snap = self.radar.get_snapshot()
        self.bus.publish_snapshot(snap)

        if self.manager:
            self.manager.tick(snap)

        now = time.time()
        if now - self._heartbeat_at >= 30.0:
            self._heartbeat_at = now
            cs = self.combat.state if self.combat else "NO_COMBAT"
            gw = ""
            pipe_fail = 0
            attacks = kills = 0
            current_target = 0
            attack_path = "timer_wrapper_0522"
            if self.combat and getattr(self.combat, "stats", None):
                st = self.combat.stats
                attacks = int(st.get("attacks", 0) or 0)
                kills = int(st.get("kills", 0) or 0)
                current_target = int(st.get("current_target", 0) or 0)
            if self.cfg:
                attack_path = resolve_attack_path(self.cfg)
            if self.writer:
                pst = self.writer.gateway_stats
                gw = f" pipe_ok={pst['attacks_ok']}"
                pipe_fail = int(pst.get("attacks_fail", 0) or 0)
            scan_ms = float(getattr(snap, "scan_ms", 0.0) or 0.0)
            self.log(
                f"[V2_HEARTBEAT] runner={self.bus.runner_state.value} "
                f"attack_path={attack_path} combat={cs} "
                f"attacks={attacks} kills={kills} pipe_fail={pipe_fail} "
                f"scan_ms={scan_ms:.0f} target=0x{current_target:08X} "
                f"rows={snap.monster_count}{gw}"
            )
