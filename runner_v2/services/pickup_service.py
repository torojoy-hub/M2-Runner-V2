# -*- coding: utf-8 -*-
"""P4-B: event-driven pickup — one local scan per monster death (no global blind scan)."""
from __future__ import annotations

import time
from typing import Any, Callable

from ..event_bus import MonsterKilledEvent, SnapshotTick
from ..manager import Service
from ..pickup_events import PendingPickupEvent


class PickupService(Service):
    """Pickup on MonsterKilledEvent only; disabled by default."""

    name = "pickup"

    def __init__(self, *, cfg: dict, combat: Any, bus: Any, writer: Any, log: Callable[[str], None]):
        self._cfg = cfg
        self._combat = combat
        self._bus = bus
        self._writer = writer
        self._log = log
        self._pending: list[PendingPickupEvent] = []
        self._subscribed = False
        self._last_skip_log_at = 0.0
        self._scan_count = 0

    def start(self) -> None:
        if self._bus and not self._subscribed:
            self._bus.subscribe_monster_killed(self._on_monster_killed)
            self._subscribed = True

    def stop(self) -> None:
        self._pending.clear()
        self._subscribed = False

    @property
    def scan_count(self) -> int:
        return int(self._scan_count)

    @property
    def pending_count(self) -> int:
        return len([e for e in self._pending if not e.done])

    def _on_monster_killed(self, ev: MonsterKilledEvent) -> None:
        if not bool(self._cfg.get("auto_pickup_enabled", False)):
            return
        if str(self._cfg.get("pickup_trigger_mode", "on_monster_death")) != "on_monster_death":
            return
        delay = float(self._cfg.get("pickup_drop_delay_sec", 0.5))
        ttl = float(self._cfg.get("pickup_event_ttl_sec", 5.0))
        pending = PendingPickupEvent.from_death(
            monster_id=int(ev.monster_id),
            death_x=float(ev.x),
            death_y=float(ev.y),
            death_time=float(ev.timestamp),
            target_name=str(ev.target_name or ""),
            drop_delay_sec=delay,
            ttl_sec=ttl,
        )
        self._pending.append(pending)
        name = pending.target_name or "?"
        self._log(
            f"[V2_PICKUP_EVENT] monster=0x{int(ev.monster_id):08X} "
            f"xy=({pending.death_x:.1f},{pending.death_y:.1f}) name={name}"
        )

    def tick(self, snap: SnapshotTick, now: float) -> None:
        _ = snap
        if not bool(self._cfg.get("auto_pickup_enabled", False)):
            return

        self._expire_pending(now)

        if not self._writer or not self._bus or not self._bus.allows_pickup():
            return
        if bool(self._cfg.get("pickup_global_scan_enabled", False)):
            self._tick_legacy_global(now)
            return

        if not self._pending:
            self._log_skip_no_event(now)
            return

        for ev in list(self._pending):
            if ev.done:
                continue
            if now < ev.scan_after:
                continue
            if now >= ev.expires_at:
                ev.done = True
                self._log(f"[V2_PICKUP_DONE] event={ev.event_id} picked=0 reason=ttl_expired")
                continue
            if ev.scanned:
                continue
            self._run_local_pickup(ev, now)

    def _run_local_pickup(self, ev: PendingPickupEvent, now: float) -> None:
        helper = getattr(self._combat, "pickup_helper", None) if self._combat else None
        gw = getattr(self._writer, "gateway", None)
        if helper is None or not gw:
            ev.done = True
            return

        allowed = self._writer.run_pipe(
            lambda: helper.auto_pickup_allowed(gw, self._cfg),
            timeout=1.2,
        )
        if not allowed:
            ev.done = True
            self._log(f"[V2_PICKUP_DONE] event={ev.event_id} picked=0 reason=inventory_full")
            return

        ev.scanned = True
        self._scan_count += 1

        def _scan_log(msg: str) -> None:
            self._log(msg)

        picked = self._writer.run_pipe(
            lambda: helper.pickup_local_at_death(
                gw,
                self._cfg,
                death_x=ev.death_x,
                death_y=ev.death_y,
                now=now,
                log_scan=_scan_log,
            ),
            timeout=float(self._cfg.get("pickup_pipe_timeout_sec", 3.0)),
        )
        ev.picked = int(picked or 0)
        ev.done = True
        self._log(
            f"[V2_PICKUP_DONE] event={ev.event_id} monster=0x{ev.monster_id:08X} picked={ev.picked}"
        )

    def _expire_pending(self, now: float) -> None:
        keep: list[PendingPickupEvent] = []
        for ev in self._pending:
            if ev.done:
                if now - ev.death_time < 120.0:
                    keep.append(ev)
                continue
            if now >= ev.expires_at and not ev.scanned:
                ev.done = True
                self._log(f"[V2_PICKUP_DONE] event={ev.event_id} picked=0 reason=ttl_expired")
            if not ev.done or now - ev.death_time < 120.0:
                keep.append(ev)
        self._pending = keep[-50:]

    def _log_skip_no_event(self, now: float) -> None:
        if now - self._last_skip_log_at < 30.0:
            return
        self._last_skip_log_at = now
        self._log("[V2_PICKUP_SKIP] reason=no_event")

    def _tick_legacy_global(self, now: float) -> None:
        """Explicit opt-in only — not used in P4-B default."""
        if not self._writer or not self._bus.allows_pickup():
            return
        helper = getattr(self._combat, "pickup_helper", None) if self._combat else None
        if helper is None:
            return
        gw = getattr(self._writer, "gateway", None)
        if gw:
            allowed = self._writer.run_pipe(
                lambda: helper.auto_pickup_allowed(gw, self._cfg),
                timeout=1.2,
            )
            if not allowed:
                return
        self._writer.schedule_idle_pickup(self._cfg, helper)
