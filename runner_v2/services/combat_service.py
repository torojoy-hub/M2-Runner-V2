# -*- coding: utf-8 -*-
from __future__ import annotations

import time
from typing import Any

from ..event_bus import SnapshotTick
from ..manager import Service


class CombatService(Service):
    name = "combat"

    def __init__(self, *, combat: Any, bus: Any, pause_tokens: Any = None):
        self._combat = combat
        self._bus = bus
        self._pause = pause_tokens
        self._last_tick_at = 0.0
        self._skip_log_at: dict[str, float] = {}

    def _log_skip(self, reason: str, now: float, detail: str = "") -> None:
        last = self._skip_log_at.get(reason, 0.0)
        if now - last < 4.0:
            return
        self._skip_log_at[reason] = now
        log_fn = getattr(self._combat, "log", None) if self._combat else None
        if not callable(log_fn):
            return
        msg = f"[V2_COMBAT_SKIP] reason={reason}"
        if detail:
            msg += f" {detail}"
        log_fn(msg)

    def tick(self, snap: SnapshotTick, now: float) -> None:
        if self._pause is not None and bool(self._pause.is_paused(now)):
            toks = self._pause.tokens(now) if hasattr(self._pause, "tokens") else []
            tok_desc = ""
            if toks:
                t0 = toks[0]
                tok_desc = f"owner={t0.owner} key={t0.key or t0.reason}"
            self._log_skip("pause_token", now, tok_desc)
            return
        if not self._combat or not getattr(self._combat, "running", False):
            detail = ""
            if self._combat:
                detail = (
                    f"state={getattr(self._combat, 'state', '?')} "
                    f"paused_for_dialog={getattr(self._combat, 'paused_for_dialog', False)}"
                )
            self._log_skip("not_running", now, detail)
            return
        if not self._bus:
            self._log_skip("bus_disallow_combat", now, "no_bus")
            return
        if not self._bus.allows_combat():
            self._log_skip(
                "bus_disallow_combat",
                now,
                f"runner_state={getattr(self._bus, 'runner_state', '?')}",
            )
            return
        if not self._bus.allows_attack_intent():
            self._log_skip(
                "bus_disallow_attack",
                now,
                f"runner_state={getattr(self._bus, 'runner_state', '?')}",
            )
            return
        # Basic de-bounce to avoid double-ticking if manager is called faster than configured tick.
        if now - self._last_tick_at < 0.001:
            return
        self._last_tick_at = time.time()
        self._combat.tick(snap)

