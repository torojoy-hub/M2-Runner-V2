# -*- coding: utf-8 -*-
"""Mainline freeze: single attack path + FSM death/timeout behavior (offline)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.core.attack_profile import ATTACK_PATH_MAINLINE, resolve_attack_path
from runner_v2.core.combat_fsm import CombatFsm, NullAttackGateway
from runner_v2.core.contracts.types import CombatFsmState, MonsterRecord, PlayerState, RuntimeSnapshot
from runner_v2.core.pipe_attack import perform_pipe_attack


def test_single_attack_path() -> None:
    assert resolve_attack_path({"attack_path": "direct_now"}) == ATTACK_PATH_MAINLINE
    assert resolve_attack_path({}) == ATTACK_PATH_MAINLINE


def test_pipe_attack_no_fallback() -> None:
    class _Client:
        attack_calls = 0

        def attack(self, tid, sk, fl):
            self.attack_calls += 1

            class R:
                ok = True
                busy = False
                rate_limited = False
                not_ready = False
                status = 0
                result = 1

            return R()

        def attack_direct_now(self, *a):
            raise AssertionError("direct_now must not be called")

    c = _Client()
    res = perform_pipe_attack(c, 0x100)
    assert res.ok and res.detail == "timer_wrapper_0522"
    assert c.attack_calls == 1


def test_wait_death_timeout_clears() -> None:
    logs: list[str] = []

    class _GW(NullAttackGateway):
        def attack_target(self, target_id: int, skill_id: int = 0, flag: int = 0):
            from runner_v2.core.contracts.types import AttackProof, AttackResult

            return AttackResult(ok=True, detail="timer_wrapper_0522", proof=AttackProof.HP_DROP)

    fsm = CombatFsm(
        attack_gateway=_GW(),
        attack_contract_ready=True,
        max_attacks_per_target=1,
        m2_auto_attack_mode=True,
        m2_max_wait_death_sec=2.0,
        m2_auto_dead_confirm_sec=0.45,
        log=logs.append,
    )
    snap = RuntimeSnapshot(
        player=PlayerState(ok=True, x=0, y=0),
        monsters=[
            MonsterRecord(
                monster_id=0x1001,
                obj=0x2001,
                x=0.0,
                y=0.0,
                hp=500,
                max_hp=500,
                alive=True,
                dist=10.0,
            )
        ],
    )
    fsm.tick(snap)
    time.sleep(2.1)
    res = fsm.tick(snap)
    assert res.blocked_reason == "target_cleared_timeout"
    assert fsm.locked_target_id == 0
    assert fsm.state == CombatFsmState.IDLE
    assert any("target_cleared_timeout" in line for line in logs)


def test_hp_progress_and_hp_zero_logs() -> None:
    logs: list[str] = []

    class _GW(NullAttackGateway):
        def attack_target(self, target_id: int, skill_id: int = 0, flag: int = 0):
            from runner_v2.core.contracts.types import AttackProof, AttackResult

            return AttackResult(ok=True, detail="timer_wrapper_0522", proof=AttackProof.HP_DROP)

    fsm = CombatFsm(
        attack_gateway=_GW(),
        attack_contract_ready=True,
        max_attacks_per_target=1,
        m2_auto_attack_mode=True,
        m2_max_wait_death_sec=30.0,
        m2_auto_dead_confirm_sec=0.0,
        log=logs.append,
    )
    m1 = MonsterRecord(monster_id=0x1002, obj=0x2002, x=0.0, y=0.0, hp=100, max_hp=100, alive=True, dist=5.0)
    snap1 = RuntimeSnapshot(player=PlayerState(ok=True), monsters=[m1])
    fsm.tick(snap1)
    m2 = MonsterRecord(monster_id=0x1002, obj=0x2002, x=0.0, y=0.0, hp=40, max_hp=100, alive=True, dist=5.0)
    snap2 = RuntimeSnapshot(player=PlayerState(ok=True), monsters=[m2])
    fsm.tick(snap2)
    m3 = MonsterRecord(monster_id=0x1002, obj=0x2002, x=0.0, y=0.0, hp=0, max_hp=100, alive=False, dist=5.0)
    snap3 = RuntimeSnapshot(player=PlayerState(ok=True), monsters=[m3])
    res = fsm.tick(snap3)
    assert res.blocked_reason == "target_cleared"
    assert any("[V2_PROGRESS]" in line for line in logs)
    assert any("reason=hp_zero" in line for line in logs)


def main() -> int:
    test_single_attack_path()
    test_pipe_attack_no_fallback()
    test_wait_death_timeout_clears()
    test_hp_progress_and_hp_zero_logs()
    print("smoke_mainline_freeze: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
