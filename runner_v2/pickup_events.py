# -*- coding: utf-8 -*-
"""P4-B: pending pickup jobs keyed by monster death (event-driven)."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field


@dataclass
class PendingPickupEvent:
    event_id: str
    monster_id: int
    death_x: float
    death_y: float
    death_time: float
    target_name: str
    scan_after: float
    expires_at: float
    picked: int = 0
    done: bool = False
    scanned: bool = False

    @classmethod
    def from_death(
        cls,
        *,
        monster_id: int,
        death_x: float,
        death_y: float,
        death_time: float,
        target_name: str,
        drop_delay_sec: float,
        ttl_sec: float,
    ) -> PendingPickupEvent:
        return cls(
            event_id=uuid.uuid4().hex[:12],
            monster_id=int(monster_id),
            death_x=float(death_x),
            death_y=float(death_y),
            death_time=float(death_time),
            target_name=str(target_name or ""),
            scan_after=float(death_time) + max(0.0, float(drop_delay_sec)),
            expires_at=float(death_time) + max(0.1, float(ttl_sec)),
        )


def filter_items_near_death(
    items: list,
    *,
    death_x: float,
    death_y: float,
    radius: float,
) -> list:
    """Keep ground items within radius of death coordinates (world space)."""
    r2 = float(radius) * float(radius)
    out: list = []
    for item in items or []:
        ix = float(getattr(item, "x", 0.0) or 0.0)
        iy = float(getattr(item, "y", 0.0) or 0.0)
        dx = ix - float(death_x)
        dy = iy - float(death_y)
        if dx * dx + dy * dy <= r2:
            out.append(item)
    return out
