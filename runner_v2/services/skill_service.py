# -*- coding: utf-8 -*-
from __future__ import annotations

from ..event_bus import SnapshotTick
from ..manager import Service


class SkillService(Service):
    """Stub until reverse contract is READY."""

    name = "skill"

    def tick(self, snap: SnapshotTick, now: float) -> None:
        _ = (snap, now)
