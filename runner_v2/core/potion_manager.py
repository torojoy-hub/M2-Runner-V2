# -*- coding: utf-8 -*-
"""
Module 8 — PotionManager shell (new architecture).

Does not import runner_v2.potion.PotionManager.
config_id: filter backpack only.
instance_id: sole key passed to PotionGateway.use_by_instance().

PotionApi Path B READY (CONTRACT_BOARD):
  item_sys=[stage+0x48], 0x00A20920 thiscall, arg1=instance_id.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from .contracts.gateways import PotionGateway
from .contracts.types import PotionProof, PotionRequest, PotionResult, RuntimeSnapshot
from .item_filter import (
    default_hp_filter_ids,
    default_mp_filter_ids,
    pick_best_slot,
)


@dataclass
class PotionPolicy:
    hp_threshold: int = 150
    mp_threshold: int = 50
    use_cooldown_sec: float = 2.0
    hp_filter_config_ids: tuple[int, ...] = field(default_factory=default_hp_filter_ids)
    mp_filter_config_ids: tuple[int, ...] = field(default_factory=default_mp_filter_ids)


@dataclass
class PotionTickResult:
    attempted: bool = False
    ok: bool = False
    kind: str = ""
    instance_id: int = 0
    config_id: int = 0
    detail: str = ""
    blocked_reason: str = ""


class NullPotionGateway:
    """No game call — inject Pipe/RPM gateway with potion_execution_wired=True."""

    def use_by_instance(self, instance_id: int) -> PotionResult:
        _ = instance_id
        return PotionResult(
            ok=False,
            path="none",
            detail="use skipped: potion gateway not wired",
        )


class PotionManagerShell:
    """
    One-tick potion decision from RuntimeSnapshot.

    Never passes config_id into the use-item API; only instance_id from inventory scan.
    """

    def __init__(
        self,
        *,
        policy: PotionPolicy | None = None,
        gateway: PotionGateway | None = None,
        potion_execution_wired: bool = False,
    ):
        self._policy = policy or PotionPolicy()
        self._gateway = gateway or NullPotionGateway()
        self._execution_wired = bool(potion_execution_wired)
        self._last_use_at = 0.0

    def tick(self, snap: RuntimeSnapshot) -> PotionTickResult:
        now = time.time()
        if now - self._last_use_at < self._policy.use_cooldown_sec:
            return PotionTickResult(blocked_reason="cooldown")

        if not snap.player.ok:
            return PotionTickResult(blocked_reason=snap.player.reason or "player_not_ok")

        hp, mp = int(snap.player.hp), int(snap.player.mp)
        need_hp = hp > 0 and hp < self._policy.hp_threshold
        need_mp = mp > 0 and mp < self._policy.mp_threshold

        if not need_hp and not need_mp:
            return PotionTickResult(blocked_reason="thresholds_ok")

        if not snap.inventory:
            return PotionTickResult(blocked_reason="empty_inventory")

        if need_hp:
            return self._try_kind("HP", snap, self._policy.hp_filter_config_ids, hp, mp)
        if need_mp:
            return self._try_kind("MP", snap, self._policy.mp_filter_config_ids, hp, mp)

        return PotionTickResult(blocked_reason="no_need")

    def _try_kind(
        self,
        kind: str,
        snap: RuntimeSnapshot,
        filter_ids: tuple[int, ...],
        hp: int,
        mp: int,
    ) -> PotionTickResult:
        slot = pick_best_slot(snap.inventory, filter_ids)
        if slot is None:
            return PotionTickResult(
                kind=kind,
                blocked_reason=f"no_{kind.lower()}_potion_in_bag",
            )

        instance_id = int(slot.instance_id)
        config_id = int(slot.config_id)
        if instance_id <= 0:
            return PotionTickResult(
                kind=kind,
                config_id=config_id,
                blocked_reason="missing_instance_id",
            )

        req = PotionRequest(
            kind=kind,
            filter_config_ids=filter_ids,
            instance_id=instance_id,
            hp_before=hp,
            mp_before=mp,
        )
        _ = req

        if not self._execution_wired:
            return PotionTickResult(
                attempted=False,
                ok=False,
                kind=kind,
                instance_id=instance_id,
                config_id=config_id,
                blocked_reason="potion execution wiring pending",
                detail="filter ok; wire gateway (Path B 0x00A20920 instance_id)",
            )

        result = self._gateway.use_by_instance(instance_id)
        if result.ok:
            self._last_use_at = time.time()
        return PotionTickResult(
            attempted=True,
            ok=bool(result.ok),
            kind=kind,
            instance_id=instance_id,
            config_id=config_id,
            detail=result.detail,
            blocked_reason="" if result.ok else "use_failed",
        )


def policy_from_config(cfg: dict) -> PotionPolicy:
    """Build policy from runner config dict without coupling to app.py."""

    def _ids(key: str, default: tuple[int, ...]) -> tuple[int, ...]:
        raw = cfg.get(key)
        if not isinstance(raw, (list, tuple)) or not raw:
            return default
        out: list[int] = []
        for v in raw:
            try:
                out.append(int(v, 0) if isinstance(v, str) else int(v))
            except (TypeError, ValueError):
                continue
        return tuple(out) if out else default

    mp_ids = _ids("mp_potion_config_ids", default_mp_filter_ids())
    if "mp_potion_config_ids" not in cfg:
        raw_mp = cfg.get("mp_potion_config_id", cfg.get("supply_mp_item_id", 0x4EC2))
        try:
            mp_ids = (int(raw_mp, 0) if isinstance(raw_mp, str) else int(raw_mp),)
        except (TypeError, ValueError):
            mp_ids = default_mp_filter_ids()

    return PotionPolicy(
        hp_threshold=int(cfg.get("hp_threshold", 150)),
        mp_threshold=int(cfg.get("mp_threshold", 50)),
        use_cooldown_sec=float(cfg.get("auto_potion_use_cooldown_sec", 2.0)),
        hp_filter_config_ids=_ids("hp_potion_config_ids", default_hp_filter_ids()),
        mp_filter_config_ids=mp_ids,
    )
