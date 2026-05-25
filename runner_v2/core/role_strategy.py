# -*- coding: utf-8 -*-
"""
Module 11 — RoleStrategy shell (new architecture).

RoleStrategy.detect_job Reverse Status: TODO — job detection stub only.
Config-driven RoleProfile can override targeting/potion thresholds without memory reads.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .contracts.types import RoleProfile, RuntimeSnapshot
from .potion_manager import PotionPolicy
from .targeting import TargetingPolicy


DEFAULT_PROFILES: dict[str, RoleProfile] = {
    "default": RoleProfile(role_id="default"),
    "melee": RoleProfile(role_id="melee", max_attack_dist=120.0, attack_mode="melee"),
    "ranged": RoleProfile(role_id="ranged", max_attack_dist=280.0, attack_mode="ranged"),
    "caster": RoleProfile(
        role_id="caster",
        max_attack_dist=240.0,
        attack_mode="skill",
        mp_threshold=80,
    ),
}


@dataclass
class RoleStrategyTickResult:
    active_role_id: str = "default"
    detected_job_id: int = 0
    detail: str = ""
    blocked_reason: str = ""


class RoleStrategyShell:
    """
    Applies per-class tuning to pure-logic modules (targeting, potion policy).

    Job detection from game memory is not implemented until contract READY.
    """

    def __init__(
        self,
        *,
        profiles: dict[str, RoleProfile] | None = None,
        active_role_id: str = "default",
        job_detection_ready: bool = False,
    ):
        self._profiles = dict(profiles or DEFAULT_PROFILES)
        self._active = active_role_id if active_role_id in self._profiles else "default"
        self._job_ready = bool(job_detection_ready)

    @property
    def active_role_id(self) -> str:
        return self._active

    def set_active_role(self, role_id: str) -> None:
        if role_id in self._profiles:
            self._active = role_id

    def active_profile(self) -> RoleProfile:
        return self._profiles.get(self._active, DEFAULT_PROFILES["default"])

    def detect_job(self, snap: RuntimeSnapshot) -> RoleStrategyTickResult:
        """Memory job detection — blocked until RoleStrategy.detect_job is READY."""
        _ = snap
        if not self._job_ready:
            return RoleStrategyTickResult(
                active_role_id=self._active,
                detected_job_id=0,
                blocked_reason="RoleStrategy.detect_job TODO",
                detail="using config active_role only",
            )
        return RoleStrategyTickResult(
            active_role_id=self._active,
            detail="job_detection not implemented",
            blocked_reason="detector_missing",
        )

    def targeting_policy(self, base: TargetingPolicy | None = None) -> TargetingPolicy:
        prof = self.active_profile()
        b = base or TargetingPolicy()
        return TargetingPolicy(
            max_dist=float(prof.max_attack_dist),
            require_alive=b.require_alive,
            require_hp_positive=b.require_hp_positive,
            min_hp=b.min_hp,
            blacklist_ids=b.blacklist_ids,
            prefer_locked_id=b.prefer_locked_id,
        )

    def potion_policy(self, base: PotionPolicy | None = None) -> PotionPolicy:
        prof = self.active_profile()
        b = base or PotionPolicy()
        return PotionPolicy(
            hp_threshold=int(prof.hp_threshold),
            mp_threshold=int(prof.mp_threshold),
            use_cooldown_sec=b.use_cooldown_sec,
            hp_filter_config_ids=b.hp_filter_config_ids,
            mp_filter_config_ids=b.mp_filter_config_ids,
        )

    def ammo_low(self, snap: RuntimeSnapshot) -> bool:
        """Check ammo filter config_ids in inventory — filter only, no use-item."""
        prof = self.active_profile()
        if not prof.ammo_filter_config_ids or prof.ammo_min_count <= 0:
            return False
        total = 0
        want = set(int(x) for x in prof.ammo_filter_config_ids)
        for slot in snap.inventory:
            if slot.config_id in want:
                total += int(slot.count)
        return total < int(prof.ammo_min_count)


def profiles_from_config(cfg: dict) -> dict[str, RoleProfile]:
    """Build role table from config `class_profiles` list/dict if present."""
    raw = cfg.get("class_profiles")
    if not raw:
        return dict(DEFAULT_PROFILES)
    out: dict[str, RoleProfile] = dict(DEFAULT_PROFILES)
    entries = raw.values() if isinstance(raw, dict) else raw
    if not isinstance(entries, (list, tuple)):
        return out
    for item in entries:
        if not isinstance(item, dict):
            continue
        rid = str(item.get("role_id") or item.get("id") or "custom")
        ammo_raw = item.get("ammo_filter_config_ids") or item.get("ammo_config_ids") or ()
        ammo: tuple[int, ...] = ()
        if isinstance(ammo_raw, (list, tuple)):
            ammo = tuple(int(x, 0) if isinstance(x, str) else int(x) for x in ammo_raw)
        out[rid] = RoleProfile(
            role_id=rid,
            max_attack_dist=float(item.get("max_attack_dist", item.get("max_dist", 200))),
            hp_threshold=int(item.get("hp_threshold", 150)),
            mp_threshold=int(item.get("mp_threshold", 50)),
            attack_mode=str(item.get("attack_mode", "melee")),
            ammo_filter_config_ids=ammo,
            ammo_min_count=int(item.get("ammo_min_count", 0)),
        )
    return out
