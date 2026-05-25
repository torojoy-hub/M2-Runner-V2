# -*- coding: utf-8 -*-
"""Smoke test for Module 10 RouteManager shell."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.core.contracts.types import PlayerState, RouteGoal, RuntimeSnapshot
from runner_v2.core.route_manager import RouteFsmState, RouteManagerShell, RoutePolicy


def main() -> int:
    goal = RouteGoal(scene_id=17, x=10.0, y=10.0, label="farm")
    snap_far = RuntimeSnapshot(player=PlayerState(x=0.0, y=0.0, ok=True))
    snap_near = RuntimeSnapshot(player=PlayerState(x=10.0, y=12.0, ok=True))

    mgr = RouteManagerShell(
        policy=RoutePolicy(arrive_radius=5.0, tick_cooldown_sec=0.0),
        route_execution_wired=False,
    )
    mgr.set_goal(goal)

    r1 = mgr.tick(snap_far)
    assert r1.state == RouteFsmState.NAVIGATING
    assert r1.blocked_reason == "route execution wiring pending"
    assert r1.dist > 5.0

    r2 = mgr.tick(snap_near)
    assert r2.state == RouteFsmState.ARRIVED
    assert r2.ok

    mgr.clear_goal()
    r3 = mgr.tick(snap_near)
    assert r3.state == RouteFsmState.IDLE

    print("smoke_route_manager: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
