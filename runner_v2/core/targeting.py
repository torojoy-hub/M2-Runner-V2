# -*- coding: utf-8 -*-
"""
Module 6 — Target selection (pure logic).

Priority tiers (when enabled):
  P0 — forced attack list (monster_allow_names / force ids), up to P4 range
  P1 — aggressive monsters within p1_dist (default 300)
  P2 — any monster within p2_dist (400)
  P3 — any within p3_dist (800)
  P4 — any within p4_dist (1200)
"""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .contracts.types import MonsterRecord, TargetPick

_ROOT = Path(__file__).resolve().parents[2]

TIER_RANK = {"P0": 0, "P1": 1, "P2": 2, "P3": 3, "P4": 4}


@dataclass(frozen=True)
class AttackTierPolicy:
    """Distance tiers for pick_by_priority_tiers."""

    p0_force_names: frozenset[str] = field(default_factory=frozenset)
    p0_force_ids: frozenset[int] = field(default_factory=frozenset)
    block_names: frozenset[str] = field(default_factory=frozenset)
    aggressive_names: frozenset[str] = field(default_factory=frozenset)
    p0_max_dist: float = 1200.0
    p1_aggressive_dist: float = 300.0
    p2_dist: float = 400.0
    p3_dist: float = 800.0
    p4_dist: float = 1200.0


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


def load_aggressive_names_from_csv(csv_path: Path | str | None) -> frozenset[str]:
    """Names with ai != 0 in MONSTER_MAP_AGGRESSIVE_TABLE.csv."""
    if not csv_path:
        return frozenset()
    path = Path(csv_path)
    if not path.is_file():
        path = _ROOT / str(csv_path)
    if not path.is_file():
        return frozenset()
    names: set[str] = set()
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                ai = str(row.get("ai", "0")).strip()
                if ai in ("", "0"):
                    continue
                name = _norm_name(row.get("name", ""))
                if name:
                    names.add(name)
    except Exception as exc:
        from ..log_util import log_exception_module

        log_exception_module("[V2_CORE] load_aggressive_csv", exc, key="agg_csv")
        return frozenset()
    return frozenset(names)


def tier_policy_from_config(cfg: dict) -> AttackTierPolicy:
    allow = cfg.get("monster_allow_names", []) or []
    block = cfg.get("monster_block_names", []) or []
    force_ids = cfg.get("monster_force_attack_ids", []) or []
    extra_agg = cfg.get("monster_aggressive_names", []) or []
    csv_path = cfg.get("monster_aggressive_table_csv", "MONSTER_MAP_AGGRESSIVE_TABLE.csv")
    aggressive = set(load_aggressive_names_from_csv(csv_path))
    aggressive.update(_norm_name(n) for n in extra_agg if isinstance(n, str) and n.strip())
    return AttackTierPolicy(
        p0_force_names=frozenset(_norm_name(n) for n in allow if isinstance(n, str) and n.strip()),
        p0_force_ids=frozenset(int(x) for x in force_ids),
        block_names=frozenset(_norm_name(n) for n in block if isinstance(n, str) and n.strip()),
        aggressive_names=frozenset(aggressive),
        p0_max_dist=float(cfg.get("target_tier_p0_max_dist", cfg.get("target_tier_p4_dist", 1200))),
        p1_aggressive_dist=float(cfg.get("target_tier_p1_aggressive_dist", 300)),
        p2_dist=float(cfg.get("target_tier_p2_dist", 400)),
        p3_dist=float(cfg.get("target_tier_p3_dist", 800)),
        p4_dist=float(cfg.get("target_tier_p4_dist", 1200)),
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


def _is_p0(m: MonsterRecord, tier: AttackTierPolicy) -> bool:
    if m.monster_id in tier.p0_force_ids:
        return True
    n = _norm_name(m.name)
    return bool(n) and n in tier.p0_force_names


def _is_aggressive(m: MonsterRecord, tier: AttackTierPolicy) -> bool:
    n = _norm_name(m.name)
    return bool(n) and n in tier.aggressive_names


def tier_rank(reason: str) -> int:
    return int(TIER_RANK.get(str(reason or "").upper(), 99))


def monster_tier_label(m: MonsterRecord, tier: AttackTierPolicy) -> str:
    """Best tier label for one monster at its current dist."""
    if _is_p0(m, tier):
        return "P0"
    d = float(m.dist)
    if _is_aggressive(m, tier) and d <= tier.p1_aggressive_dist:
        return "P1"
    if d <= tier.p2_dist:
        return "P2"
    if d <= tier.p3_dist:
        return "P3"
    if d <= tier.p4_dist:
        return "P4"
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
        ("P0", tier.p0_max_dist, lambda m: _is_p0(m, tier)),
        ("P1", tier.p1_aggressive_dist, lambda m: _is_aggressive(m, tier)),
        ("P2", tier.p2_dist, lambda m: True),
        ("P3", tier.p3_dist, lambda m: True),
        ("P4", tier.p4_dist, lambda m: True),
    ]

    scan_cap = float(policy.max_dist)
    for reason, max_dist, pred in tiers:
        if reason == "P0" and not tier.p0_force_names and not tier.p0_force_ids:
            continue
        tier_cap = min(float(max_dist), scan_cap)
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
