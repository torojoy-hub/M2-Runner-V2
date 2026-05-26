# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import Any, Callable

from ..event_bus import SnapshotTick
from ..manager import Service
from ..potion import PotionManager


class PotionService(Service):
    """Potion is independent and must tick even when combat paused."""

    name = "potion"

    def __init__(self, *, cfg_getter: Callable[[], dict], mem: Any, writer: Any, log: Callable[[str], None]):
        self._mgr = PotionManager(log, cfg_getter, mem, writer=writer)

    def start(self) -> None:
        self._mgr.start()

    def stop(self) -> None:
        self._mgr.stop()

    def tick(self, snap: SnapshotTick, now: float) -> None:
        # background thread handles ticking; manager boundary prevents cross-service calls
        _ = (snap, now)

