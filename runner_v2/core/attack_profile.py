# -*- coding: utf-8 -*-
"""Frozen mainline attack profile: timer_wrapper_0522 only."""
from __future__ import annotations

from typing import Any

ATTACK_PATH_MAINLINE = "timer_wrapper_0522"


def resolve_attack_path(cfg: dict | None) -> str:
    """Single attack path — ignore legacy config values."""
    _ = cfg
    return ATTACK_PATH_MAINLINE


def attack_path_profile(cfg: dict | None) -> dict[str, Any]:
    cfg = cfg or {}
    rate_min = int(cfg.get("dll_attack_rate_min_interval_ms", 800))
    rate_max = int(cfg.get("dll_attack_rate_max_per_minute", 30))
    return {
        "attack_path": ATTACK_PATH_MAINLINE,
        "attack_cmd": "M2_CMD_ATTACK",
        "timer_attack": True,
        "attack_offset": "00292F50",
        "attack_mode": "wrapper",
        "rate_min_ms": rate_min,
        "rate_max_per_minute": rate_max,
        "detail_ok": "timer_wrapper_0522",
    }


def format_attack_startup_log(cfg: dict | None) -> str:
    p = attack_path_profile(cfg)
    return (
        f"[V2_CORE] attack_path={p['attack_path']} "
        f"attack_cmd={p['attack_cmd']} "
        f"timer_attack=true "
        f"attack_offset={p['attack_offset']} "
        f"attack_mode={p['attack_mode']} "
        f"rate_min_ms={p['rate_min_ms']} "
        f"rate_max_per_minute={p['rate_max_per_minute']}"
    )


def mainline_dll_route_ok(route: str | None) -> bool:
    """True when loaded DLL route matches timer_wrapper_0522 mainline semantics."""
    r = (route or "").strip().lower()
    if not r:
        return False
    if "pipe_thread_direct_legacy" in r:
        return False
    if "timer_attack=false" in r:
        return False
    return "timer" in r or "m2_cmd_attack" in r or "wrapper" in r
