# -*- coding: utf-8 -*-
"""Bus V2 主循环 — 读雷达 / 战斗思考 / 管道写入分离。"""
from __future__ import annotations

import time
from typing import Any, Callable

from .event_bus import EventBus, RunnerState


class BusRunnerLoop:
    """
    1. MemoryRadar 后台 RPM 扫怪；答题快照经 Writer 刷新
    2. CoreCombat FSM 在主循环思考；攻击经 run_pipe 同步
    3. PipeWriter 单线程执行全部 DLL 管道 I/O
    """

    def __init__(
        self,
        cfg: dict,
        bus: EventBus,
        radar: Any,
        combat: Any,
        writer: Any,
        mem: Any,
        log: Callable[[str], None],
        *,
        quiz: Any = None,
        supply: Any = None,
        stop_event: Any = None,
    ):
        self.cfg = cfg
        self.bus = bus
        self.radar = radar
        self.combat = combat
        self.writer = writer
        self.mem = mem
        self.log = log
        self.quiz = quiz
        self.supply = supply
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

        if self.quiz and self.quiz.tick(snap):
            return

        if self.supply and self.supply.tick(snap):
            if self.bus.runner_state == RunnerState.RUNNING:
                self.bus.set_runner_state(RunnerState.PAUSED_SUPPLY, "supply")
            return

        if self.bus.runner_state == RunnerState.PAUSED_SUPPLY:
            if self.supply and self.supply.state.state == "IDLE":
                self.bus.set_runner_state(RunnerState.RUNNING, "supply_done")

        if combat_on and self.bus.allows_combat() and self.bus.allows_attack_intent():
            self.combat.tick(snap)

        self._maybe_schedule_pickup(snap)

        now = time.time()
        if now - self._heartbeat_at >= 30.0:
            self._heartbeat_at = now
            cs = self.combat.state if self.combat else "NO_COMBAT"
            gw = ""
            if self.writer:
                st = self.writer.gateway_stats
                gw = f" pipe_ok={st['attacks_ok']} pipe_fail={st['attacks_fail']}"
            self.log(
                f"[V2_HEARTBEAT] runner={self.bus.runner_state.value} "
                f"combat={cs} rows={snap.monster_count}{gw}"
            )

    def _maybe_schedule_pickup(self, snap) -> None:
        if not self.writer or not self.bus.allows_pickup():
            return
        if not bool(self.cfg.get("auto_pickup_enabled", True)):
            return
        helper = getattr(self.combat, "pickup_helper", None)
        if helper is None:
            return
        gw = self.writer.gateway
        if gw:
            allowed = self.writer.run_pipe(
                lambda: helper.auto_pickup_allowed(gw, self.cfg),
                timeout=2.0,
            )
            if not allowed:
                return
        if bool(self.cfg.get("pickup_only_when_idle", True)):
            locked = int(getattr(self.combat, "locked_target_id", 0) or 0)
            if locked:
                return
            cs = str(getattr(self.combat, "state", "") or "")
            busy = ("WAIT_DEATH", "ATTACKING", "ACQUIRE", "APPROACH", "RUNNING")
            if cs in busy:
                return
        self.writer.schedule_idle_pickup(self.cfg, helper)
