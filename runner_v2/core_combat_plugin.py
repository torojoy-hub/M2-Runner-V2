# -*- coding: utf-8 -*-
"""
Bus V2 战斗插件 — 只读快照 + FSM；攻击入队；不碰管道。
"""
from __future__ import annotations

import time
from typing import Any, Callable

from .core.attack_profile import format_attack_startup_log
from .core.combat_fsm import CombatFsm
from .core.combat_movement import CombatMovement
from .core.combat_gateway import create_attack_gateway
from .core.contracts.types import CombatFsmState as CoreState
from .core.mem_adapter import ProcessMemoryAdapter
from .core.monsters import create_monster_scanner
from .core.snapshot import build_runtime_snapshot
from .core.snapshot_bridge import runtime_from_bus_snapshot
from .core.targeting import attach_distances, targeting_policy_from_config
from .pickup_helper import PickupHelper


class CoreCombatEngine:
    def __init__(self, cfg: dict, mem: Any, log: Callable[[str], None], writer=None, bus=None):
        self.cfg = cfg
        self.mem = mem
        self.log = log
        self.writer = writer
        self.bus = bus
        self.running = False
        self.state = "IDLE"
        self.target = None
        self.paused_for_dialog = False
        self.pickup_helper = PickupHelper(log)
        self.stats = {
            "attacks": 0,
            "kills": 0,
            "unknown": 0,
            "switches": 0,
            "mem_rows": 0,
            "current_target": 0,
            "pickups": 0,
        }
        self._tick_id = 0
        self._adapter: ProcessMemoryAdapter | None = None
        self._fsm: CombatFsm | None = None
        self._scanner = None
        self._last_log_at = 0.0
        self._heartbeat_at = time.time()
        self._attack_range = 120.0
        self._m2_auto = True
        self._skip_log_at: dict[str, float] = {}

    def _log_skip(self, reason: str, detail: str = "") -> None:
        now = time.time()
        last = self._skip_log_at.get(reason, 0.0)
        if now - last < 4.0:
            return
        self._skip_log_at[reason] = now
        msg = f"[V2_COMBAT_SKIP] reason={reason}"
        if detail:
            msg += f" {detail}"
        self.log(msg)

    @property
    def locked_target_id(self) -> int:
        if not self._fsm:
            return 0
        return int(self._fsm.locked_target_id or 0)

    def start(self) -> None:
        self.running = True
        self.state = "RUNNING"
        self.paused_for_dialog = False
        self._tick_id = 0
        self.stats = {k: 0 for k in self.stats}
        if not self.mem:
            self.state = "NO_MEMORY"
            self.running = False
            self.log("[V2_CORE] start failed: no memory")
            return
        if not self.writer:
            self.state = "NO_WRITER"
            self.running = False
            self.log("[V2_CORE] start failed: PipeWriter required (bus_v2)")
            return
        ensure_route = getattr(self.mem, "ensure_dll_attack_route", None)
        if callable(ensure_route) and not ensure_route():
            self.state = "DLL_ROUTE_MISMATCH"
            self.running = False
            return
        self._adapter = ProcessMemoryAdapter(self.mem)
        policy = targeting_policy_from_config(self.cfg)
        gateway = create_attack_gateway(self._adapter, writer=self.writer, log=self.log)
        self.pickup_helper.on_pickup_ok = self._record_pickup
        self._scanner = create_monster_scanner(use_rpm=True)
        self._m2_auto = bool(self.cfg.get("combat_m2_auto_attack_mode", True))
        m2_auto = self._m2_auto
        max_atk = 1 if m2_auto else int(self.cfg.get("combat_max_attacks_per_target", -1))
        if not m2_auto and max_atk < 0:
            max_atk = int(self.cfg.get("attack_max_calls_per_target", 0))
        reattack = float(
            self.cfg.get(
                "memory_reattack_interval_sec",
                self.cfg.get("attack_interval_sec", 0.28),
            )
        )
        self._attack_range = float(policy.attack_range or self.cfg.get("combat_attack_range", 120))
        movement = None
        if bool(self.cfg.get("combat_approach_enabled", False)):
            movement = CombatMovement(
                self.mem,
                writer=self.writer,
                attack_range=self._attack_range,
                move_interval_sec=float(self.cfg.get("combat_move_interval_sec", 0.8)),
                write_target=bool(self.cfg.get("combat_write_target_before_attack", True)),
                enabled=True,
                log=self.log,
            )
        self._fsm = CombatFsm(
            policy=policy,
            attack_gateway=gateway,
            attack_contract_ready=True,
            max_attacks_per_target=max_atk,
            global_attack_interval_sec=reattack,
            hp_stall_switch_dist=float(self.cfg.get("combat_hp_stall_switch_dist", 200)),
            hp_stall_switch_sec=float(self.cfg.get("combat_hp_stall_switch_sec", 8.0)),
            hp_stall_min_attacks=int(self.cfg.get("combat_hp_stall_min_attacks", 2)),
            hp_stall_enabled=bool(self.cfg.get("combat_hp_stall_enabled", False)),
            kill_stale_hp_sec=float(self.cfg.get("combat_kill_stale_hp_sec", 1.5)),
            kill_stale_min_attacks=int(self.cfg.get("combat_kill_stale_min_attacks", 2)),
            kill_blacklist_sec=float(self.cfg.get("combat_kill_blacklist_sec", 3.0)),
            preempt_higher_tier=bool(self.cfg.get("combat_preempt_higher_tier", True)),
            stall_blacklist_sec=float(self.cfg.get("combat_stall_blacklist_sec", 8.0)),
            movement=movement,
            mem=self.mem,
            death_confirm_sec=float(self.cfg.get("combat_death_confirm_sec", 0.0)),
            missing_confirm_sec=float(self.cfg.get("combat_missing_confirm_sec", 0.0)),
            m2_auto_attack_mode=m2_auto,
            post_kill_delay_sec=float(self.cfg.get("combat_post_kill_delay_sec", 0.45)),
            m2_auto_dead_confirm_sec=float(
                self.cfg.get("combat_m2_dead_confirm_sec", 0.55)
            ),
            m2_max_wait_death_sec=float(self.cfg.get("combat_m2_max_wait_death_sec", 8.0)),
            m2_auto_stale_hp_sec=float(self.cfg.get("combat_m2_stale_hp_sec", 4.0)),
            log=self.log,
        )
        if bool(self.cfg.get("auto_pickup_enabled", False)):
            self.pickup_helper.setup_shellcode(self.mem, writer=self.writer)
        gw_class = type(gateway).__name__
        self.log(format_attack_startup_log(self.cfg))
        self.log(f"[V2_CORE] gateway={gw_class}")

    def _publish_monster_killed(self, ki) -> None:
        bus = getattr(self, "bus", None)
        if bus is None:
            return
        try:
            from .event_bus import MonsterKilledEvent

            bus.publish_monster_killed(
                MonsterKilledEvent(
                    monster_id=int(ki.monster_id),
                    x=float(ki.x),
                    y=float(ki.y),
                    timestamp=float(ki.timestamp),
                    target_name=str(ki.target_name or ""),
                    death_reason=str(ki.death_reason or ""),
                )
            )
        except Exception as exc:
            from .log_util import log_exception

            log_exception(self.log, "[V2_CORE] publish_monster_killed", exc)

    def _record_pickup(self) -> None:
        self.stats["pickups"] = int(self.stats.get("pickups", 0)) + 1

    def stop(self) -> None:
        self.running = False
        self.state = "STOPPED"
        self.pickup_helper.on_pickup_ok = None
        self.pickup_helper.cleanup_shellcode()
        self._fsm = None
        self._adapter = None
        self.log("[V2_CORE] stop")

    def pause_for_dialog(self, cls_name: str = "question") -> None:
        self.paused_for_dialog = True
        self.running = False
        self.state = "PAUSED_DIALOG_P0"
        if self._fsm:
            self._fsm.pause(f"dialog:{cls_name}")
        self.log(f"[V2_CORE] pause dialog={cls_name}")

    def resume_from_dialog(self) -> None:
        if not self.paused_for_dialog and self.state != "PAUSED_DIALOG_P0":
            return
        self.paused_for_dialog = False
        self.running = True
        self.state = "RUNNING"
        if self._fsm:
            self._fsm.resume()
        self.log("[V2_CORE] resume from dialog")

    def tick(self, snapshot=None) -> None:
        if not self.running:
            self._log_skip(
                "not_running",
                f"state={self.state} paused_for_dialog={self.paused_for_dialog} fsm={bool(self._fsm)}",
            )
            return
        if not self._fsm or not self._adapter:
            self._log_skip(
                "not_running",
                f"state={self.state} fsm={bool(self._fsm)} adapter={bool(self._adapter)}",
            )
            return
        if snapshot is not None:
            self._tick_bus(snapshot)
            return
        if not self._scanner:
            return
        self._tick_id += 1
        runtime = build_runtime_snapshot(
            self._adapter,
            tick_id=self._tick_id,
            monster_scanner=self._scanner,
        )
        self._refresh_runtime_distances(runtime)
        self._run_fsm(runtime, float(runtime.meta.get("scan_ms", 0.0)))

    def _tick_bus(self, snapshot) -> None:
        self._tick_id = int(getattr(snapshot, "tick_id", self._tick_id + 1) or self._tick_id + 1)
        runtime = runtime_from_bus_snapshot(snapshot, self.mem, tick_id=self._tick_id)
        scan_ms = float(getattr(snapshot, "scan_ms", 0.0) or 0.0)
        runtime.meta["scan_source"] = f"bus:{getattr(snapshot, 'scan_source', '')}"
        self._refresh_runtime_distances(runtime)
        self._run_fsm(runtime, scan_ms)

    def _refresh_runtime_distances(self, runtime) -> None:
        if not runtime.player.ok:
            return
        px = float(runtime.player.x)
        py = float(runtime.player.y)
        if not (px == px and py == py):
            return
        runtime.monsters = attach_distances(runtime.monsters, px, py)

    def _run_fsm(self, runtime, scan_ms: float) -> None:
        assert self._fsm is not None
        now = time.time()
        prev_lock = int(self._fsm.locked_target_id)

        res = self._fsm.tick(runtime)

        br = str(res.blocked_reason or "")
        if br in ("no_target", "no_candidates"):
            self._fsm.log_target_none(runtime, br)
        elif br in ("post_kill_delay", "player_not_ok"):
            self._log_skip(br, f"pick={res.pick_reason or '-'}")

        self.stats["mem_rows"] = len(runtime.monsters)
        self.stats["current_target"] = int(self._fsm.locked_target_id or 0)
        self.state = (
            "APPROACH"
            if res.blocked_reason == "approaching"
            else self._map_state(self._fsm.state)
        )

        if res.attack_attempted and res.attack_ok:
            self.stats["attacks"] += 1
            tid = f"0x{res.target_id:08X}" if res.target_id else "?"
            tier = res.pick_reason if res.pick_reason in ("P0", "P1", "P1.5", "P2", "P3", "P4", "P5") else ""
            ok = "ok" if res.attack_ok else "fail"
            detail = res.attack_detail or "-"
            if res.attack_ok or "rate" in detail or now - self._last_log_at >= 2.0:
                self._last_log_at = now
                suffix = " (game auto-attack)" if self._m2_auto and res.attack_ok else ""
                self.log(
                    f"[V2_CORE] attack {ok} target={tid} tier={tier or '-'} "
                    f"detail={detail}{suffix}"
                )

        if res.kill_info is not None:
            ki = res.kill_info
            self.stats["kills"] += 1
            self.log(
                f"[V2_CORE] kill 0x{int(ki.monster_id):08X} reason={ki.death_reason or res.blocked_reason}"
            )
            self._publish_monster_killed(ki)
        elif (
            res.blocked_reason
            in (
                "target_cleared",
                "target_cleared_stale_hp",
                "target_gone",
                "hp_zero",
            )
            and prev_lock
        ):
            self.stats["kills"] += 1
            self.log(f"[V2_CORE] kill 0x{prev_lock:08X} reason={res.blocked_reason}")
        elif res.blocked_reason == "target_cleared_timeout" and prev_lock:
            self.stats["unknown"] = self.stats.get("unknown", 0) + 1
            self.log(f"[V2_CORE] unknown 0x{prev_lock:08X} reason=target_cleared_timeout")

        if (
            res.blocked_reason.startswith("preempt_")
            or res.blocked_reason == "hp_stall_switch"
        ):
            self.stats["switches"] += 1
            self.log(f"[V2_CORE] switch reason={res.blocked_reason}")

        if prev_lock and self._fsm.locked_target_id != prev_lock and res.attack_attempted:
            self.stats["switches"] += 1

        if now - self._heartbeat_at >= 30.0:
            self._heartbeat_at = now
            self.log(
                f"[V2_CORE] heartbeat state={self.state} rows={self.stats['mem_rows']} "
                f"target=0x{self.stats['current_target']:08X} "
                f"atk={self.stats['attacks']} kill={self.stats['kills']} "
                f"sw={self.stats['switches']} scan_ms={scan_ms:.0f}"
            )

    @staticmethod
    def _map_state(st: CoreState) -> str:
        return {
            CoreState.IDLE: "IDLE",
            CoreState.ACQUIRE_TARGET: "ACQUIRE",
            CoreState.ATTACKING: "ATTACKING",
            CoreState.WAIT_DEATH: "WAIT_DEATH",
            CoreState.PAUSED: "PAUSED",
            CoreState.REST: "RESTING",
        }.get(st, str(st.value))
