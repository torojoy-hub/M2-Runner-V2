# -*- coding: utf-8 -*-
"""
Module 6 - Target selection (pure logic).

Priority tiers (when enabled):
  P0: specified monsters from monster_allow_names / monster_force_attack_ids / boss lists.
  P1/P1.5/P2/P3/P4/P5: pure distance bands up to 600 world units.
  Locked targets are kept until death/gone unless a P0 target appears.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable

from .contracts.types import MonsterRecord, TargetPick

TIER_RANK = {"P0": 0, "P1": 1, "P1.5": 2, "P2": 3, "P3": 4, "P4": 5, "P5": 6}


@dataclass(frozen=True)
class AttackTierPolicy:
    """Distance tiers for pick_by_priority_tiers."""

    p0_force_names: frozenset[str] = field(default_factory=frozenset)
    p0_force_ids: frozenset[int] = field(default_factory=frozenset)
    block_names: frozenset[str] = field(default_factory=frozenset)
    p0_max_dist: float = 99999.0
    p1_dist: float = 100.0
    p2_dist: float = 300.0
    p3_dist: float = 400.0
    p4_dist: float = 500.0
    p5_dist: float = 600.0
    p15_dist: float = 200.0


@dataclass
class TargetingPolicy:
    max_dist: float = 200.0
    """Scan / pick radius — may be larger than attack_range."""
    attack_range: float = 0.0
    """Melee engage distance; 0 means use max_dist."""
    require_alive: bool = True
    require_hp_positive: bool = True
    min_hp: int = 1
    blacklist_ids: frozenset[int] = field(default_factory=frozenset)
    prefer_locked_id: int = 0
    use_priority_tiers: bool = False
    tier_policy: AttackTierPolicy | None = None


def _norm_name(name: str) -> str:
    return str(name or "").strip().lower()


def tier_policy_from_config(cfg: dict) -> AttackTierPolicy:
    allow = cfg.get("monster_allow_names", []) or []
    force_ids = cfg.get("monster_force_attack_ids", []) or []
    boss_names = cfg.get("monster_boss_names", []) or []
    boss_ids = cfg.get("monster_boss_ids", []) or []
    block = cfg.get("monster_block_names", []) or []
    p0_names = list(boss_names) + list(allow)
    p0_ids = list(boss_ids) + list(force_ids)
    return AttackTierPolicy(
        p0_force_names=frozenset(_norm_name(n) for n in p0_names if isinstance(n, str) and n.strip()),
        p0_force_ids=frozenset(int(x) for x in p0_ids),
        block_names=frozenset(_norm_name(n) for n in block if isinstance(n, str) and n.strip()),
        p0_max_dist=float(cfg.get("target_tier_p0_max_dist", 99999)),
        p1_dist=float(cfg.get("target_tier_p1_dist", 100)),
        p15_dist=float(cfg.get("target_tier_p15_dist", 200)),
        p2_dist=float(cfg.get("target_tier_p2_dist", 300)),
        p3_dist=float(cfg.get("target_tier_p3_dist", 400)),
        p4_dist=float(cfg.get("target_tier_p4_dist", 500)),
        p5_dist=float(cfg.get("target_tier_p5_dist", 600)),
    )


def targeting_policy_from_config(cfg: dict) -> TargetingPolicy:
    use_tiers = bool(cfg.get("target_use_priority_tiers", True))
    tier = tier_policy_from_config(cfg) if use_tiers else None
    legacy_max = float(cfg.get("max_attack_distance", tier.p4_dist if tier else 200))
    atk_range = float(cfg.get("combat_attack_range", 0) or 0)
    if atk_range <= 0:
        atk_range = float(cfg.get("target_melee_attack_range", 120))
    return TargetingPolicy(
        max_dist=legacy_max,
        attack_range=atk_range,
        use_priority_tiers=use_tiers,
        tier_policy=tier,
    )


def distance_xy(ax: float, ay: float, bx: float, by: float) -> float:
    return float(math.hypot(ax - bx, ay - by))


def attach_distances(
    monsters: list[MonsterRecord],
    player_x: float,
    player_y: float,
) -> list[MonsterRecord]:
    out: list[MonsterRecord] = []
    for m in monsters:
        d = distance_xy(player_x, player_y, m.x, m.y)
        out.append(
            MonsterRecord(
                monster_id=m.monster_id,
                obj=m.obj,
                x=m.x,
                y=m.y,
                z=m.z,
                hp=m.hp,
                max_hp=m.max_hp,
                level=m.level,
                name=m.name,
                dist=d,
                alive=m.alive,
            )
        )
    return out


def _filter_base(monsters: list[MonsterRecord], policy: TargetingPolicy) -> list[MonsterRecord]:
    block = policy.tier_policy.block_names if policy.tier_policy else frozenset()
    out: list[MonsterRecord] = []
    for m in monsters:
        if m.monster_id in policy.blacklist_ids:
            continue
        if policy.require_alive and not m.alive:
            continue
        if policy.require_hp_positive and m.hp < policy.min_hp:
            continue
        if not math.isfinite(m.x) or not math.isfinite(m.y):
            continue
        if abs(m.x) > 100000 or abs(m.y) > 100000:
            continue
        n = _norm_name(m.name)
        if n and n in block:
            continue
        out.append(m)
    return out


def _is_boss(m: MonsterRecord, tier: AttackTierPolicy) -> bool:
    if m.monster_id in tier.p0_force_ids:
        return True
    n = _norm_name(m.name)
    return bool(n) and n in tier.p0_force_names


def tier_rank(reason: str) -> int:
    return int(TIER_RANK.get(str(reason or "").upper(), 99))


def monster_tier_label(m: MonsterRecord, tier: AttackTierPolicy) -> str:
    """Best tier label for one monster at its current dist."""
    if _is_boss(m, tier):
        return "P0"
    d = float(m.dist)
    if d < tier.p1_dist:
        return "P1"
    if d <= tier.p15_dist:
        return "P1.5"
    if d <= tier.p2_dist:
        return "P2"
    if d <= tier.p3_dist:
        return "P3"
    if d <= tier.p4_dist:
        return "P4"
    if d <= tier.p5_dist:
        return "P5"
    return "P9"


def _pick_best_in_tier(
    candidates: list[MonsterRecord],
    prefer_locked_id: int,
) -> MonsterRecord | None:
    if not candidates:
        return None
    if prefer_locked_id:
        for m in candidates:
            if m.monster_id == prefer_locked_id:
                return m
    return min(candidates, key=lambda m: (m.dist, m.monster_id))


def pick_by_priority_tiers(
    monsters: list[MonsterRecord],
    player_x: float,
    player_y: float,
    policy: TargetingPolicy,
) -> TargetPick:
    tier = policy.tier_policy
    if tier is None:
        return TargetPick(monster=None, reason="no_tier_policy", candidates=0)

    with_dist = attach_distances(monsters, player_x, player_y)
    live = _filter_base(with_dist, policy)

    tiers: list[tuple[str, float, Callable[[MonsterRecord], bool]]] = [
        ("P0", tier.p0_max_dist, lambda m: _is_boss(m, tier)),
        ("P1", tier.p1_dist, lambda m: m.dist < tier.p1_dist),
        ("P1.5", tier.p15_dist, lambda m: tier.p1_dist <= m.dist <= tier.p15_dist),
        ("P2", tier.p2_dist, lambda m: tier.p15_dist < m.dist <= tier.p2_dist),
        ("P3", tier.p3_dist, lambda m: tier.p2_dist < m.dist <= tier.p3_dist),
        ("P4", tier.p4_dist, lambda m: tier.p3_dist < m.dist <= tier.p4_dist),
        ("P5", tier.p5_dist, lambda m: tier.p4_dist < m.dist <= tier.p5_dist),
    ]

    scan_cap = float(policy.max_dist)
    for reason, max_dist, pred in tiers:
        if reason == "P0" and not tier.p0_force_names and not tier.p0_force_ids:
            continue
        tier_cap = float(max_dist) if reason == "P0" else min(float(max_dist), scan_cap)
        pool = [m for m in live if pred(m) and m.dist <= tier_cap]
        best = _pick_best_in_tier(pool, policy.prefer_locked_id)
        if best is not None:
            return TargetPick(monster=best, reason=reason, candidates=len(pool))

    return TargetPick(monster=None, reason="no_candidates", candidates=0)


def filter_candidates(
    monsters: list[MonsterRecord],
    policy: TargetingPolicy,
) -> list[MonsterRecord]:
    out: list[MonsterRecord] = []
    for m in _filter_base(monsters, policy):
        if m.dist > policy.max_dist:
            continue
        out.append(m)
    return out


def pick_nearest(
    monsters: list[MonsterRecord],
    player_x: float,
    player_y: float,
    policy: TargetingPolicy | None = None,
) -> TargetPick:
    pol = policy or TargetingPolicy()
    with_dist = attach_distances(monsters, player_x, player_y)
    candidates = filter_candidates(with_dist, pol)

    if pol.prefer_locked_id and pol.prefer_locked_id in {c.monster_id for c in candidates}:
        locked = next(c for c in candidates if c.monster_id == pol.prefer_locked_id)
        return TargetPick(monster=locked, reason="prefer_locked", candidates=len(candidates))

    if not candidates:
        return TargetPick(monster=None, reason="no_candidates", candidates=0)

    best = min(candidates, key=lambda m: (m.dist, m.monster_id))
    return TargetPick(monster=best, reason="nearest", candidates=len(candidates))


def pick_target(
    monsters: list[MonsterRecord],
    player_x: float,
    player_y: float,
    policy: TargetingPolicy | None = None,
) -> TargetPick:
    """Unified entry: priority tiers or legacy nearest."""
    pol = policy or TargetingPolicy()
    if pol.use_priority_tiers and pol.tier_policy is not None:
        return pick_by_priority_tiers(monsters, player_x, player_y, pol)
    return pick_nearest(monsters, player_x, player_y, pol)


def pick_shared_or_nearest(
    monsters: list[MonsterRecord],
    player_x: float,
    player_y: float,
    shared_target_id: int,
    policy: TargetingPolicy | None = None,
) -> TargetPick:
    pol = policy or TargetingPolicy()
    if shared_target_id:
        pol_locked = TargetingPolicy(
            max_dist=pol.max_dist,
            require_alive=pol.require_alive,
            require_hp_positive=pol.require_hp_positive,
            min_hp=pol.min_hp,
            blacklist_ids=pol.blacklist_ids,
            prefer_locked_id=shared_target_id,
            use_priority_tiers=pol.use_priority_tiers,
            tier_policy=pol.tier_policy,
        )
        pick = pick_target(monsters, player_x, player_y, pol_locked)
        if pick.monster is not None:
            return TargetPick(monster=pick.monster, reason="shared_target", candidates=pick.candidates)
    return pick_target(monsters, player_x, player_y, pol)
