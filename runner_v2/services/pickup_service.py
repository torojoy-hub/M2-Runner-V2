# -*- coding: utf-8 -*-
from __future__ import annotations

import time
from typing import Any, Callable

from ..event_bus import SnapshotTick
from ..manager import Service


class PickupService(Service):
    """Pickup service: independent, disabled by default, no combat side effects."""

    name = "pickup"

    def __init__(self, *, cfg: dict, combat: Any, bus: Any, writer: Any, log: Callable[[str], None]):
        self._cfg = cfg
        self._combat = combat
        self._bus = bus
        self._writer = writer
        self._log = log
        self._last_schedule_at = 0.0
        self._cooldown_until = 0.0
        self._fail_streak = 0

    def tick(self, snap: SnapshotTick, now: float) -> None:
        _ = snap
        if not bool(self._cfg.get("auto_pickup_enabled", False)):
            return
        if not self._writer or not self._bus or not self._bus.allows_pickup():
            return
        if now < self._cooldown_until:
            return
        iv = float(self._cfg.get("pickup_scan_interval_sec", 2.5))
        if now - self._last_schedule_at < max(0.2, iv):
            return

        # Only schedule in an idle/safe window; never block combat.
        locked = int(getattr(self._combat, "locked_target_id", 0) or 0) if self._combat else 0
        if locked:
            return
        cs = str(getattr(self._combat, "state", "") or "") if self._combat else ""
        if cs in ("WAIT_DEATH", "ATTACKING", "ACQUIRE", "APPROACH", "RUNNING"):
            return

        helper = getattr(self._combat, "pickup_helper", None) if self._combat else None
        if helper is None:
            return
        gw = getattr(self._writer, "gateway", None)
        if gw:
            allowed = self._writer.run_pipe(lambda: helper.auto_pickup_allowed(gw, self._cfg), timeout=1.2)
            if not allowed:
                return

        self._last_schedule_at = now
        self._writer.schedule_idle_pickup(self._cfg, helper)

        # Circuit breaker: if combat-side pickup helper is blacklisting a lot, it logs itself.
        # Here we only prevent tight loop scheduling if writer is unhealthy.
        if not getattr(self._writer, "_thread", None) or not getattr(self._writer._thread, "is_alive", lambda: False)():
            self._fail_streak += 1
            if self._fail_streak >= 3:
                self._cooldown_until = now + 15.0
                self._log("[V2_PICKUP_SVC] cooldown 15s (writer not alive)")
        else:
            self._fail_streak = 0

