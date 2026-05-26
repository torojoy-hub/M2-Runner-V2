# -*- coding: utf-8 -*-
"""Single source of truth for monster alive/dead (tree scan, radar, combat, full scan)."""
from __future__ import annotations

from typing import Any


def row_alive_by_hp(hp: int, max_hp: int) -> bool:
    if int(hp) <= 0:
        return False
    if int(max_hp) > 0 and int(hp) > int(max_hp):
        return False
    return True


def row_alive(mem: Any | None, obj: int, hp: int, max_hp: int) -> bool:
    """RPM tree + radar + snapshot_bridge use the same rule.

    ``mem.is_dead`` is debounced (N consecutive raw signatures + min sec);
    avoids OR-flash on obj+0x00/0x28 while the mob is still alive in-game.
    """
    if not row_alive_by_hp(hp, max_hp):
        return False
    if mem is None or not obj:
        return True
    is_dead = getattr(mem, "is_dead", None)
    if not callable(is_dead):
        return True
    try:
        return not bool(is_dead(int(obj)))
    except Exception as exc:
        from ..log_util import log_exception_module

        log_exception_module("[V2_CORE] is_dead", exc, key="is_dead")
        return True
