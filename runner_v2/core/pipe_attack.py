# -*- coding: utf-8 -*-
"""Shared DLL pipe attack path (PipeGateway + RpmAttackGateway tests)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .contracts.types import AttackProof, AttackResult


@dataclass
class PipeAttackCounters:
    attacks_ok: int = 0
    attacks_fail: int = 0


@dataclass
class PipeAttackModeState:
    direct_mode_set: bool = False


def perform_pipe_attack(
    client: Any,
    target_id: int,
    skill_id: int = 0,
    flag: int = 0,
    *,
    mode_state: PipeAttackModeState | None = None,
    counters: PipeAttackCounters | None = None,
) -> AttackResult:
    tid = int(target_id) & 0xFFFFFFFF
    state = mode_state or PipeAttackModeState()
    try:
        if not state.direct_mode_set and hasattr(client, "set_attack_mode"):
            client.set_attack_mode(1)
            state.direct_mode_set = True
        rsp = client.attack_direct_now(tid, int(skill_id), int(flag))
    except OSError as exc:
        if counters:
            counters.attacks_fail += 1
        return AttackResult(ok=False, detail=f"pipe_error:{exc}", proof=AttackProof.TARGET_LOCK_ONLY)
    except Exception as exc:
        if counters:
            counters.attacks_fail += 1
        return AttackResult(ok=False, detail=f"pipe_error:{exc}", proof=AttackProof.TARGET_LOCK_ONLY)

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
        detail="pipe_direct" if ok else f"pipe_status={getattr(rsp, 'status', '?')}",
    )
