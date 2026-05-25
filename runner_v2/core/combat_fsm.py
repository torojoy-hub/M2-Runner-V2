# -*- coding: utf-8 -*-
"""
Module 7 — Combat FSM shell (new architecture).

While waiting for a kill:
  - Switch to a higher-priority tier target (e.g. P1 aggressive over P2+ lock).
  - If within hp_stall_switch_dist and no HP drop for hp_stall_switch_sec, switch target.

Skills: call release_lock() or pause() before casting so FSM does not block on old lock.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from .contracts.gateways import AttackGateway
from .contracts.types import (
    AttackProof,
    AttackResult,
    CombatFsmState,
    MonsterRecord,
    RuntimeSnapshot,
)
from .combat_movement import CombatMovement
from .targeting import (
    TIER_RANK,
    TargetingPolicy,
    attach_distances,
    monster_tier_label,
    pick_target,
    tier_rank,
)


@dataclass
class CombatFsmContext:
    state: CombatFsmState = CombatFsmState.IDLE
    locked_target_id: int = 0
    locked_obj: int = 0
    locked_tier: str = ""
    attack_calls: int = 0
    pause_reason: str = ""
    last_tick_at: float = 0.0
    lock_started_at: float = 0.0
    last_seen_hp: int = 0
    last_hp_drop_at: float = 0.0
    dead_since: float = 0.0
    missing_since: float = 0.0


@dataclass
class CombatTickResult:
    state: CombatFsmState
    target_id: int = 0
    pick_reason: str = ""
    candidates: int = 0
    attack_attempted: bool = False
    attack_ok: bool = False
    attack_detail: str = ""
    blocked_reason: str = ""
    move_attempted: bool = False


class NullAttackGateway:
    """No-op gateway when attack is disabled."""

    def attack_target(self, target_id: int, skill_id: int = 0, flag: int = 0) -> AttackResult:
        _ = (target_id, skill_id, flag)
        return AttackResult(
            ok=False,
            detail="attack skipped: contract not enabled",
            proof=AttackProof.TARGET_LOCK_ONLY,
        )


class CombatFsm:
    """
    Pick target -> (one) attack -> wait death, with preempt + HP-stall switch.
    """

    def __init__(
        self,
        *,
        policy: TargetingPolicy | None = None,
        attack_gateway: AttackGateway | None = None,
        attack_contract_ready: bool = False,
        max_attacks_per_target: int = 1,
        global_attack_interval_sec: float = 0.8,
        hp_stall_switch_dist: float = 200.0,
        hp_stall_switch_sec: float = 8.0,
        hp_stall_min_attacks: int = 2,
        hp_stall_enabled: bool = False,
        kill_stale_hp_sec: float = 1.2,
        kill_stale_min_attacks: int = 2,
        kill_blacklist_sec: float = 3.0,
        preempt_higher_tier: bool = True,
        stall_blacklist_sec: float = 8.0,
        movement: CombatMovement | None = None,
        mem: Any | None = None,
        death_confirm_sec: float = 0.35,
        missing_confirm_sec: float = 0.4,
        use_game_current_target: bool = True,
        m2_auto_attack_mode: bool = False,
        post_kill_delay_sec: float = 0.4,
        m2_auto_dead_confirm_sec: float = 0.45,
        m2_max_wait_death_sec: float = 8.0,
        m2_auto_stale_hp_sec: float = 4.0,
    ):
        self._policy = policy or TargetingPolicy()
        self._movement = movement
        self._mem = mem
        self._m2_auto_attack = bool(m2_auto_attack_mode)
        self._death_confirm = max(0.05, float(death_confirm_sec))
        self._missing_confirm = max(0.05, float(missing_confirm_sec))
        self._use_game_current_target = bool(use_game_current_target) and not self._m2_auto_attack
        if self._m2_auto_attack:
            self._max_attacks = 1
            self._kill_stale_hp_sec = 0.0
            self._hp_stall_enabled = False
        else:
            self._max_attacks = max(0, int(max_attacks_per_target))
            self._hp_stall_enabled = bool(hp_stall_enabled)
            self._kill_stale_hp_sec = max(0.0, float(kill_stale_hp_sec))
        self._attack = attack_gateway or NullAttackGateway()
        self._attack_ready = bool(attack_contract_ready) and attack_gateway is not None
        self._attack_interval = float(global_attack_interval_sec)
        self._hp_stall_dist = float(hp_stall_switch_dist)
        self._hp_stall_sec = float(hp_stall_switch_sec)
        self._hp_stall_min_attacks = max(1, int(hp_stall_min_attacks))
        self._kill_stale_min_attacks = max(1, int(kill_stale_min_attacks))
        self._kill_blacklist_sec = max(0.5, float(kill_blacklist_sec))
        self._preempt_higher_tier = bool(preempt_higher_tier)
        self._stall_blacklist_sec = float(stall_blacklist_sec)
        self._post_kill_delay = max(0.35, float(post_kill_delay_sec))
        self._m2_auto_dead_confirm = max(0.45, float(m2_auto_dead_confirm_sec))
        self._m2_max_wait_death = max(2.0, float(m2_max_wait_death_sec))
        self._m2_auto_stale_hp_sec = max(0.0, float(m2_auto_stale_hp_sec))
        self._ctx = CombatFsmContext()
        self._wait_death_warned = False
        self._last_attack_at = 0.0
        self._post_kill_until = 0.0
        self._stall_blacklist: dict[int, float] = {}

    @property
    def state(self) -> CombatFsmState:
        return self._ctx.state

    @property
    def context(self) -> CombatFsmContext:
        return self._ctx

    @property
    def locked_target_id(self) -> int:
        return int(self._ctx.locked_target_id)

    def pause(self, reason: str = "user") -> None:
        self._ctx.state = CombatFsmState.PAUSED
        self._ctx.pause_reason = reason

    def resume(self) -> None:
        self._ctx.state = CombatFsmState.IDLE
        self._ctx.pause_reason = ""
        self.release_lock()

    def release_lock(self) -> None:
        """Drop current target lock (e.g. before casting a skill)."""
        self._reset_lock()

    def tick(self, snap: RuntimeSnapshot) -> CombatTickResult:
        now = time.time()
        self._ctx.last_tick_at = now
        self._expire_stall_blacklist(now)

        if self._ctx.state == CombatFsmState.PAUSED:
            return CombatTickResult(
                state=CombatFsmState.PAUSED,
                blocked_reason=self._ctx.pause_reason or "paused",
            )

        if now < self._post_kill_until:
            return CombatTickResult(
                state=CombatFsmState.IDLE,
                blocked_reason="post_kill_delay",
            )

        if not snap.player.ok:
            self._ctx.state = CombatFsmState.IDLE
            return CombatTickResult(
                state=CombatFsmState.IDLE,
                blocked_reason=snap.player.reason or "player_not_ok",
            )

        if self._ctx.locked_target_id:
            dead_reason = self._check_target_finished(snap, now)
            if dead_reason:
                tid = int(self._ctx.locked_target_id)
                if tid:
                    self._stall_blacklist[tid] = now + self._kill_blacklist_sec
                self._reset_lock()
                self._ctx.state = CombatFsmState.IDLE
                self._post_kill_until = now + self._post_kill_delay
                return CombatTickResult(
                    state=CombatFsmState.IDLE,
                    blocked_reason=dead_reason,
                    target_id=tid,
                )

        switch_reason = ""
        if self._ctx.locked_target_id:
            switch_reason = self._maybe_switch_target(snap, now)

        if (
            self._ctx.locked_target_id
            and not switch_reason
            and (self._m2_auto_attack or self._must_wait_for_death())
            and self._ctx.attack_calls > 0
        ):
            hold_row = self._find_monster_with_dist(snap, self._ctx.locked_target_id)
            if hold_row and self._needs_approach(hold_row):
                moved = self._try_approach(hold_row, now)
                self._ctx.state = CombatFsmState.ACQUIRE_TARGET
                return CombatTickResult(
                    state=CombatFsmState.ACQUIRE_TARGET,
                    target_id=self._ctx.locked_target_id,
                    blocked_reason="approaching",
                    move_attempted=moved,
                )
            reason = "m2_auto_attack" if self._m2_auto_attack else "waiting_death"
            self._ctx.state = CombatFsmState.WAIT_DEATH
            waited = now - self._ctx.lock_started_at
            if (
                self._m2_auto_attack
                and waited >= self._m2_max_wait_death * 0.6
                and not self._wait_death_warned
            ):
                self._wait_death_warned = True
                blocked = f"{reason}_slow({waited:.1f}s)"
            else:
                blocked = reason
            return CombatTickResult(
                state=CombatFsmState.WAIT_DEATH,
                target_id=self._ctx.locked_target_id,
                blocked_reason=blocked,
            )

        return self._pick_and_attack(snap, now, switch_reason=switch_reason)

    def _live_monsters(self, snap: RuntimeSnapshot) -> list[MonsterRecord]:
        return [m for m in snap.monsters if not self._row_dead(m)]

    def _pick_and_attack(
        self, snap: RuntimeSnapshot, now: float, *, switch_reason: str
    ) -> CombatTickResult:
        policy = self._policy_for_tick()
        live = self._live_monsters(snap)
        pick = pick_target(live, snap.player.x, snap.player.y, policy)

        if pick.monster is None:
            self._reset_lock()
            self._ctx.state = CombatFsmState.IDLE
            return CombatTickResult(
                state=CombatFsmState.IDLE,
                pick_reason=pick.reason,
                candidates=pick.candidates,
                blocked_reason=pick.reason or "no_target",
            )

        monster = pick.monster
        if self._ctx.locked_target_id != monster.monster_id:
            self._begin_lock(monster, pick.reason, now)

        row = self._find_monster_with_dist(snap, monster.monster_id) or monster
        if self._needs_approach(row):
            moved = self._try_approach(row, now)
            self._ctx.state = CombatFsmState.ACQUIRE_TARGET
            return CombatTickResult(
                state=CombatFsmState.ACQUIRE_TARGET,
                target_id=self._ctx.locked_target_id,
                pick_reason=pick.reason,
                candidates=pick.candidates,
                blocked_reason="approaching",
                move_attempted=moved,
            )

        if not self._attack_ready:
            self._ctx.state = CombatFsmState.ATTACKING
            return CombatTickResult(
                state=CombatFsmState.ATTACKING,
                target_id=self._ctx.locked_target_id,
                pick_reason=pick.reason,
                candidates=pick.candidates,
                attack_attempted=False,
                blocked_reason="attack_contract_disabled",
            )

        if now - self._last_attack_at < self._attack_interval and self._ctx.attack_calls > 0:
            st = CombatFsmState.WAIT_DEATH if self._must_wait_for_death() else CombatFsmState.ATTACKING
            self._ctx.state = st
            return CombatTickResult(
                state=st,
                target_id=self._ctx.locked_target_id,
                pick_reason=pick.reason,
                candidates=pick.candidates,
                blocked_reason="attack_cooldown",
            )

        atk = self._attack.attack_target(int(monster.monster_id), 0, 0)
        self._last_attack_at = now
        if not atk.ok:
            self._ctx.state = CombatFsmState.ACQUIRE_TARGET
            return CombatTickResult(
                state=self._ctx.state,
                target_id=self._ctx.locked_target_id,
                pick_reason=pick.reason,
                candidates=pick.candidates,
                attack_attempted=True,
                attack_ok=False,
                attack_detail=atk.detail,
                blocked_reason=atk.detail or "attack_failed",
            )
        self._ctx.attack_calls += 1
        self._ctx.last_seen_hp = int(monster.hp)
        self._ctx.last_hp_drop_at = now
        if self._max_attacks > 0 and self._ctx.attack_calls >= self._max_attacks:
            self._ctx.state = CombatFsmState.WAIT_DEATH
        else:
            self._ctx.state = CombatFsmState.ATTACKING
        return CombatTickResult(
            state=self._ctx.state,
            target_id=self._ctx.locked_target_id,
            pick_reason=pick.reason,
            candidates=pick.candidates,
            attack_attempted=True,
            attack_ok=True,
            attack_detail=atk.detail,
            blocked_reason=switch_reason,
        )

    def _maybe_switch_target(self, snap: RuntimeSnapshot, now: float) -> str:
        reason = self._check_hp_stall_switch(snap, now)
        if reason:
            return reason
        if self._preempt_higher_tier:
            return self._check_tier_preempt(snap) or ""
        return ""

    def _check_hp_stall_switch(self, snap: RuntimeSnapshot, now: float) -> str:
        if not self._hp_stall_enabled:
            return ""
        if self._ctx.attack_calls < self._hp_stall_min_attacks:
            return ""
        row = self._find_monster_with_dist(snap, self._ctx.locked_target_id)
        if row is None:
            self._reset_lock()
            self._ctx.state = CombatFsmState.IDLE
            return "target_cleared"
        if self._row_dead(row):
            self._reset_lock()
            self._ctx.state = CombatFsmState.IDLE
            return "target_cleared"
        if float(row.dist) > self._hp_stall_dist:
            return ""
        hp = int(row.hp)
        if hp < self._ctx.last_seen_hp:
            self._ctx.last_seen_hp = hp
            self._ctx.last_hp_drop_at = now
            return ""
        if now - self._ctx.last_hp_drop_at < self._hp_stall_sec:
            return ""
        tid = int(self._ctx.locked_target_id)
        self._stall_blacklist[tid] = now + self._stall_blacklist_sec
        self._reset_lock()
        self._ctx.state = CombatFsmState.IDLE
        return "hp_stall_switch"

    def _check_tier_preempt(self, snap: RuntimeSnapshot) -> str:
        tier_pol = self._policy.tier_policy
        if not self._policy.use_priority_tiers or tier_pol is None:
            return ""
        pol = self._policy_for_tick(prefer_locked_id=0)
        fresh = pick_target(snap.monsters, snap.player.x, snap.player.y, pol)
        if fresh.monster is None:
            return ""
        new_tier = fresh.reason if fresh.reason in TIER_RANK else monster_tier_label(fresh.monster, tier_pol)
        locked_row = self._find_monster_with_dist(snap, self._ctx.locked_target_id)
        if locked_row is None:
            return ""
        locked_tier = self._ctx.locked_tier or monster_tier_label(locked_row, tier_pol)
        if tier_rank(new_tier) >= tier_rank(locked_tier):
            return ""
        if fresh.monster.monster_id == self._ctx.locked_target_id:
            return ""
        self._reset_lock()
        self._ctx.state = CombatFsmState.IDLE
        return f"preempt_{new_tier}"

    def _begin_lock(self, monster: MonsterRecord, pick_reason: str, now: float) -> None:
        tier_pol = self._policy.tier_policy
        tier_label = pick_reason
        if tier_pol and pick_reason not in TIER_RANK:
            tier_label = monster_tier_label(monster, tier_pol)
        self._ctx.locked_target_id = int(monster.monster_id)
        self._ctx.locked_obj = int(monster.obj)
        self._ctx.locked_tier = tier_label
        self._ctx.attack_calls = 0
        self._ctx.lock_started_at = now
        self._ctx.last_seen_hp = int(monster.hp)
        self._ctx.last_hp_drop_at = now
        self._ctx.state = CombatFsmState.ACQUIRE_TARGET

    def _policy_for_tick(self, prefer_locked_id: int | None = None) -> TargetingPolicy:
        bl = set(self._policy.blacklist_ids)
        bl.update(self._stall_blacklist.keys())
        if prefer_locked_id is None:
            pref = int(self._ctx.locked_target_id)
        else:
            pref = int(prefer_locked_id)
        return TargetingPolicy(
            max_dist=self._policy.max_dist,
            require_alive=self._policy.require_alive,
            require_hp_positive=self._policy.require_hp_positive,
            min_hp=self._policy.min_hp,
            blacklist_ids=frozenset(bl),
            prefer_locked_id=pref,
            use_priority_tiers=self._policy.use_priority_tiers,
            tier_policy=self._policy.tier_policy,
        )

    def _expire_stall_blacklist(self, now: float) -> None:
        expired = [tid for tid, until in self._stall_blacklist.items() if until <= now]
        for tid in expired:
            del self._stall_blacklist[tid]

    def _must_wait_for_death(self) -> bool:
        """True only when attack cap reached (0 = no cap, keep attacking until dead)."""
        if self._max_attacks <= 0:
            return False
        return self._ctx.attack_calls >= self._max_attacks

    def _attack_range(self) -> float:
        pol = self._policy
        if float(pol.attack_range or 0) > 0:
            return float(pol.attack_range)
        if self._movement is not None:
            return float(self._movement.attack_range)
        return float(pol.max_dist)

    def _needs_approach(self, row: MonsterRecord) -> bool:
        if self._movement is None:
            return False
        dist = float(row.dist or 999999.0)
        if dist >= 999990.0:
            return False
        return not self._movement.in_attack_range(dist)

    def _try_approach(self, row: MonsterRecord, now: float) -> bool:
        if self._movement is None:
            return False
        return bool(self._movement.approach(row, now))

    def _reset_lock(self) -> None:
        self._ctx.locked_target_id = 0
        self._ctx.locked_obj = 0
        self._ctx.locked_tier = ""
        self._ctx.attack_calls = 0
        self._ctx.lock_started_at = 0.0
        self._ctx.last_seen_hp = 0
        self._ctx.last_hp_drop_at = 0.0
        self._ctx.dead_since = 0.0
        self._ctx.missing_since = 0.0
        self._wait_death_warned = False

    def _poll_locked_target_dead(self) -> str:
        """M2 auto-attack: poll obj markers every tick, do not wait for radar tree refresh."""
        obj = int(self._ctx.locked_obj or 0)
        if not obj or self._mem is None:
            return ""
        is_dead = getattr(self._mem, "is_dead", None)
        if callable(is_dead):
            try:
                if bool(is_dead(obj)):
                    return "target_cleared"
            except Exception as exc:
                from ..log_util import log_exception_module

                log_exception_module("[V2_FSM] is_dead poll", exc, key="fsm_poll_dead")
        cfg = getattr(self._mem, "cfg", {}) or {}
        hp_off = cfg.get("monster_hp_offset", "564")
        parse_hex = getattr(self._mem, "parse_hex", None)
        try:
            off = int(parse_hex(hp_off)) if callable(parse_hex) else int(str(hp_off), 16)
        except (TypeError, ValueError):
            off = 0x564
        hp = self._mem.read_u32(obj + off) if hasattr(self._mem, "read_u32") else None
        if hp is not None and int(hp) <= 0:
            return "target_cleared"
        return ""

    def _row_dead(self, row: MonsterRecord) -> bool:
        if int(row.hp) <= 0 or not row.alive:
            return True
        obj = int(row.obj or 0)
        if obj and self._mem is not None:
            is_dead = getattr(self._mem, "is_dead", None)
            if callable(is_dead):
                try:
                    if bool(is_dead(obj)):
                        return True
                except Exception as exc:
                    from ..log_util import log_exception_module

                    log_exception_module("[V2_FSM] row is_dead", exc, key="fsm_row_dead")
        return False

    def _check_target_finished(self, snap: RuntimeSnapshot, now: float) -> str:
        """Gone from tree, dead marker, game dropped target, or stale HP => next target."""
        tid = int(self._ctx.locked_target_id)
        if not tid or self._ctx.attack_calls <= 0:
            return ""

        if self._m2_auto_attack:
            waited = now - self._ctx.lock_started_at
            if waited < self._m2_auto_dead_confirm:
                return ""
            dead = self._poll_locked_target_dead()
            if dead:
                return dead
            if (
                self._m2_auto_stale_hp_sec > 0
                and now - self._ctx.last_hp_drop_at >= self._m2_auto_stale_hp_sec
            ):
                return "target_cleared_stale_hp"
            if waited >= self._m2_max_wait_death:
                return "target_cleared_timeout"

        row = self._find_monster(snap.monsters, tid)
        if row is None:
            return "target_cleared"
        if self._row_dead(row):
            return "target_cleared"

        if self._use_game_current_target:
            game_cur = int(snap.player.current_target_id or 0)
            if game_cur != 0 and game_cur != tid:
                return "target_cleared"

        if (
            self._kill_stale_hp_sec > 0
            and self._ctx.attack_calls >= self._kill_stale_min_attacks
            and now - self._ctx.last_hp_drop_at >= self._kill_stale_hp_sec
        ):
            return "target_cleared_stale_hp"
        return ""

    @staticmethod
    def _find_monster(monsters: list[MonsterRecord], target_id: int) -> MonsterRecord | None:
        for m in monsters:
            if m.monster_id == target_id:
                return m
        return None

    def _find_monster_with_dist(self, snap: RuntimeSnapshot, target_id: int) -> MonsterRecord | None:
        px = float(snap.player.x)
        py = float(snap.player.y)
        if snap.player.ok and px == px and py == py:
            for m in attach_distances(snap.monsters, px, py):
                if m.monster_id == target_id:
                    return m
        return self._find_monster(snap.monsters, target_id)

