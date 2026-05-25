# -*- coding: utf-8 -*-
"""
Combat attack gateways — core combat entry.

Bus V2: combat attacks via PipeWriter.run_pipe (sync on writer thread).
Pipe I/O only runs on the writer thread via pipe_gateway.PipeGateway.
"""
from __future__ import annotations

from typing import Any

from .contracts.gateways import AttackGateway, MemoryReader
from .contracts.types import AttackProof, AttackResult
from .offsets import AttackCall, GAME_MODULE
from .pipe_attack import PipeAttackModeState, perform_pipe_attack
from ..log_util import log_exception
from .stage import read_stage


def _attack_func_addr(mem: MemoryReader) -> int:
    if hasattr(mem, "static_addr"):
        return int(mem.static_addr(GAME_MODULE, AttackCall.CORE_RVA) or 0)
    base, _ = mem.module_base(GAME_MODULE)
    if not base:
        return 0
    return int(base) + int(AttackCall.CORE_RVA)


class RpmAttackGateway:
    """Sync attack — fallback when no PipeWriter (demo/tests only)."""

    def __init__(
        self,
        mem: MemoryReader,
        *,
        prefer_pipe: bool = False,
        timeout_ms: int = 1200,
        log: Any | None = None,
    ):
        self._mem = mem
        self._prefer_pipe = bool(prefer_pipe)
        self._timeout_ms = int(timeout_ms)
        self._pipe_mode = PipeAttackModeState()
        self._log = log
        self._warned_bypass = False

    def attack_target(self, target_id: int, skill_id: int = 0, flag: int = 0) -> AttackResult:
        if not self._warned_bypass and self._prefer_pipe:
            self._warned_bypass = True
            if self._log:
                self._log(
                    "[V2_GATEWAY] WARN RpmAttackGateway bypasses PipeWriter — tools/tests only"
                )
        tid = int(target_id) & 0xFFFFFFFF
        if not tid:
            return AttackResult(ok=False, detail="invalid target_id", proof=AttackProof.TARGET_LOCK_ONLY)

        write_target = getattr(self._mem, "write_current_target_id", None)
        if callable(write_target):
            try:
                write_target(tid)
            except Exception as exc:
                if self._log:
                    log_exception(self._log, "[V2_GATEWAY] write_target rpm", exc)

        stage = read_stage(self._mem)
        if not stage.ok or not stage.action:
            return AttackResult(
                ok=False,
                detail=stage.reason or "no_action",
                proof=AttackProof.TARGET_LOCK_ONLY,
            )

        if self._prefer_pipe:
            client = getattr(self._mem, "pipe_client", None)
            if client is not None:
                return perform_pipe_attack(
                    client,
                    tid,
                    int(skill_id),
                    int(flag),
                    mode_state=self._pipe_mode,
                )

        return self._attack_via_thiscall(stage.action, tid, int(skill_id), int(flag))

    def _attack_via_thiscall(
        self, action: int, target_id: int, skill_id: int, flag: int
    ) -> AttackResult:
        execute = getattr(self._mem, "execute_thiscall3", None)
        if execute is None:
            return AttackResult(
                ok=False,
                detail="no execute_thiscall3 on mem adapter",
                proof=AttackProof.TARGET_LOCK_ONLY,
            )
        if hasattr(self._mem, "can_execute") and not bool(self._mem.can_execute):
            return AttackResult(
                ok=False,
                detail="process lacks execute permission",
                proof=AttackProof.TARGET_LOCK_ONLY,
            )
        func = _attack_func_addr(self._mem)
        if not func:
            return AttackResult(ok=False, detail="no attack func address", proof=AttackProof.TARGET_LOCK_ONLY)
        rc = execute(func, int(action), target_id, skill_id, flag, self._timeout_ms)
        if rc is None:
            return AttackResult(
                ok=False,
                detail="thiscall_timeout_or_failed",
                proof=AttackProof.TARGET_LOCK_ONLY,
            )
        return AttackResult(
            ok=True,
            return_code=int(rc),
            proof=AttackProof.HP_DROP,
            detail=f"thiscall_core_{AttackCall.CORE_RVA:#x}",
        )


class SyncWriterAttackGateway:
    """Bus V2 — 在 PipeWriter 线程同步执行 attack_direct，返回真实管道结果。"""

    def __init__(self, mem: MemoryReader, writer: Any):
        self._mem = mem
        self._writer = writer

    def attack_target(self, target_id: int, skill_id: int = 0, flag: int = 0) -> AttackResult:
        tid = int(target_id) & 0xFFFFFFFF
        if not tid:
            return AttackResult(ok=False, detail="invalid target_id", proof=AttackProof.TARGET_LOCK_ONLY)

        stage = read_stage(self._mem)
        if not stage.ok or not stage.action:
            return AttackResult(
                ok=False,
                detail=stage.reason or "no_action",
                proof=AttackProof.TARGET_LOCK_ONLY,
            )

        if self._writer is not None and self._writer.gateway is not None:
            gw = self._writer.gateway
            timeout = float(getattr(self._mem, "cfg", {}).get("combat_attack_pipe_timeout_sec", 2.5))
            res = self._writer.run_pipe(
                lambda: gw.attack_direct(tid, int(skill_id), int(flag)),
                timeout=timeout,
            )
            if res is None:
                return AttackResult(
                    ok=False,
                    detail="attack_pipe_timeout",
                    proof=AttackProof.TARGET_LOCK_ONLY,
                )
            return res

        return AttackResult(
            ok=False,
            detail="no_writer_gateway",
            proof=AttackProof.TARGET_LOCK_ONLY,
        )


class RecordingAttackGateway:
    def __init__(self) -> None:
        self.calls: list[tuple[int, int, int]] = []

    def attack_target(self, target_id: int, skill_id: int = 0, flag: int = 0) -> AttackResult:
        self.calls.append((int(target_id), int(skill_id), int(flag)))
        return AttackResult(
            ok=True,
            return_code=0,
            proof=AttackProof.HP_DROP,
            detail="recorded",
        )


def create_attack_gateway(
    mem: MemoryReader,
    *,
    writer: Any | None = None,
    log: Any | None = None,
    **kwargs: Any,
) -> AttackGateway:
    """Runner app always passes writer= (bus_v2). RpmAttackGateway for tools/tests only."""
    if writer is not None:
        return SyncWriterAttackGateway(mem, writer)
    return RpmAttackGateway(mem, log=log, **kwargs)
