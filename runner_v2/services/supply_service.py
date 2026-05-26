# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import Any, Callable

from ..event_bus import RunnerState, SnapshotTick
from ..manager import PauseTokenManager, Service
from ..supply import STATE_IDLE, SupplyManager, SupplyState


class SupplyService(Service):
    """Wrap SupplyManager; pause combat via PauseTokenManager (not runner_loop return)."""

    name = "supply"

    def __init__(
        self,
        *,
        cfg_getter: Callable[[], dict],
        mem: Any,
        win: Any,
        combat: Any,
        bus: Any,
        writer: Any,
        log: Callable[[str], None],
        pause_tokens: PauseTokenManager,
    ) -> None:
        self._cfg_getter = cfg_getter
        self._bus = bus
        self._pause = pause_tokens
        self._mgr = SupplyManager(log, cfg_getter, mem, win, combat, bus=bus, writer=writer)

    @property
    def state(self) -> SupplyState:
        return self._mgr.state

    @property
    def manager(self) -> SupplyManager:
        return self._mgr

    def is_active(self) -> bool:
        return self._mgr.state.state != STATE_IDLE

    def tick(self, snap: SnapshotTick, now: float) -> None:
        cfg = self._cfg_getter()
        if not bool(cfg.get("supply_enabled", False)):
            self._release_supply_pause(now)
            return

        was_active = self.is_active()
        self._mgr.tick(snap)
        active = self.is_active()

        if active:
            ttl = max(60.0, float(cfg.get("supply_max_duration_sec", 300.0)) + 30.0)
            if not any(t.owner == self.name for t in self._pause.tokens(now)):
                self._pause.add(owner=self.name, reason="supply_run", ttl_sec=ttl, now=now)
            if self._bus and self._bus.runner_state == RunnerState.RUNNING:
                self._bus.set_runner_state(RunnerState.PAUSED_SUPPLY, "supply_service")
        elif was_active:
            self._release_supply_pause(now)

    def _release_supply_pause(self, now: float) -> None:
        self._pause.release(owner=self.name)
        if self._bus and self._bus.runner_state == RunnerState.PAUSED_SUPPLY:
            self._bus.set_runner_state(RunnerState.RUNNING, "supply_done")
