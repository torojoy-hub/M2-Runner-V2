# -*- coding: utf-8 -*-
"""Walk toward locked monster before attacking (pipe move_to + target lock)."""
from __future__ import annotations

from ..log_util import log_exception

import time
from typing import Any, Callable

from .contracts.types import MonsterRecord


class CombatMovement:
    """
    Issue move_to / write_current_target so the client paths to the monster.

    DLL move_to may still be a stub; writing current_target often triggers client chase.
    """

    def __init__(
        self,
        mem: Any,
        *,
        writer: Any | None = None,
        attack_range: float = 120.0,
        move_interval_sec: float = 0.8,
        write_target: bool = True,
        enabled: bool = True,
        log: Callable[[str], None] | None = None,
    ):
        self._mem = mem
        self._writer = writer
        self._attack_range = max(20.0, float(attack_range))
        self._move_interval = max(0.25, float(move_interval_sec))
        self._write_target = bool(write_target)
        self._enabled = bool(enabled)
        self._log = log or (lambda _m: None)
        self._last_move_at = 0.0

    @property
    def attack_range(self) -> float:
        return self._attack_range

    def in_attack_range(self, dist: float) -> bool:
        return float(dist) <= self._attack_range

    def approach(self, monster: MonsterRecord, now: float | None = None) -> bool:
        """Return True if a move/lock command was sent this call."""
        if not self._enabled or not self._mem:
            return False
        ts = float(now if now is not None else time.time())
        if ts - self._last_move_at < self._move_interval:
            return False

        tid = int(monster.monster_id) & 0xFFFFFFFF
        if self._write_target:
            if self._writer and getattr(self._writer, "gateway", None):
                gw = self._writer.gateway
                try:
                    self._writer.run_pipe(lambda: gw.write_current_target(tid), timeout=2.0)
                except Exception as exc:
                    log_exception(self._log, "[V2_CORE] write_target", exc)
            else:
                write = getattr(self._mem, "write_current_target_id", None)
                if callable(write):
                    try:
                        write(tid)
                    except Exception as exc:
                        log_exception(self._log, "[V2_CORE] write_target rpm", exc)

        x = float(monster.x)
        y = float(monster.y)
        z = float(getattr(monster, "z", 0) or 0)
        if self._writer and getattr(self._writer, "gateway", None):
            gw = self._writer.gateway
            try:
                self._writer.run_pipe(lambda: gw.move_to(x, y, z), timeout=4.0)
            except Exception as exc:
                log_exception(self._log, "[V2_CORE] move_to", exc)
        else:
            move = getattr(self._mem, "move_to", None)
            if callable(move):
                try:
                    move(x, y, z)
                except Exception as exc:
                    log_exception(self._log, "[V2_CORE] move_to rpm", exc)

        self._last_move_at = ts
        return True
