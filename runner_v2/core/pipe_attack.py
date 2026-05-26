# -*- coding: utf-8 -*-
"""Shared DLL pipe attack — frozen mainline: timer_wrapper_0522 only (no fallback)."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from ..m2_pipe_client import STATUS_BUSY
from .contracts.types import AttackProof, AttackResult


@dataclass
class PipeAttackCounters:
    attacks_ok: int = 0
    attacks_fail: int = 0


def perform_pipe_attack(
    client: Any,
    target_id: int,
    skill_id: int = 0,
    flag: int = 0,
    *,
    counters: PipeAttackCounters | None = None,
    attack_path: str | None = None,
    cfg: dict | None = None,
) -> AttackResult:
    """Python -> client.attack() -> M2_CMD_ATTACK -> TimerProc wrapper 0x292F50 (no fallback)."""
    _ = (attack_path, cfg)
    tid = int(target_id) & 0xFFFFFFFF
    busy_sleep_sec = 0.05
    max_busy_attempts = 8
    rsp = None
    last_exc: Exception | None = None
    for attempt in range(max_busy_attempts):
        try:
            attack_call = getattr(client, "attack", None)
            if not callable(attack_call):
                if counters:
                    counters.attacks_fail += 1
                return AttackResult(
                    ok=False,
                    detail="attack_not_available",
                    proof=AttackProof.TARGET_LOCK_ONLY,
                )
            rsp = attack_call(tid, int(skill_id), int(flag))
            last_exc = None
        except OSError as exc:
            last_exc = exc
            break
        except Exception as exc:
            last_exc = exc
            break
        if rsp is not None and getattr(rsp, "busy", False):
            if attempt + 1 < max_busy_attempts:
                time.sleep(busy_sleep_sec)
                continue
        break

    if last_exc is not None:
        if counters:
            counters.attacks_fail += 1
        return AttackResult(ok=False, detail=f"pipe_error:{last_exc}", proof=AttackProof.TARGET_LOCK_ONLY)

    if rsp is None:
        if counters:
            counters.attacks_fail += 1
        return AttackResult(ok=False, detail="pipe_no_rsp", proof=AttackProof.TARGET_LOCK_ONLY)
    if getattr(rsp, "rate_limited", False):
        if counters:
            counters.attacks_fail += 1
        return AttackResult(ok=False, detail="pipe_rate_limited", proof=AttackProof.TARGET_LOCK_ONLY)
    if getattr(rsp, "not_ready", False):
        if counters:
            counters.attacks_fail += 1
        return AttackResult(ok=False, detail="pipe_not_ready", proof=AttackProof.TARGET_LOCK_ONLY)
    if getattr(rsp, "busy", False) or int(getattr(rsp, "status", -1)) == STATUS_BUSY:
        if counters:
            counters.attacks_fail += 1
        return AttackResult(ok=False, detail="pipe_busy", proof=AttackProof.TARGET_LOCK_ONLY)

    ok = bool(getattr(rsp, "ok", False))
    if counters:
        if ok:
            counters.attacks_ok += 1
        else:
            counters.attacks_fail += 1
    rc = getattr(rsp, "result", None)
    return AttackResult(
        ok=ok,
        return_code=int(rc) if rc is not None else None,
        proof=AttackProof.HP_DROP if ok else AttackProof.TARGET_LOCK_ONLY,
        detail="timer_wrapper_0522" if ok else f"pipe_status={getattr(rsp, 'status', '?')}",
    )
