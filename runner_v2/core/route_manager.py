# -*- coding: utf-8 -*-
"""
Module 10 — RouteManager shell (new architecture).

Does not import runner_v2.navigation.

RouteApi.go_to_map Reverse Status: READY_RT_PORTAL (manual portal proof).
PathFind walk static contract exists; bot move_to execution wiring still pending.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Protocol

from .contracts.types import RouteGoal, RuntimeSnapshot


class RouteFsmState(str, Enum):
    IDLE = "IDLE"
    NAVIGATING = "NAVIGATING"
    ARRIVED = "ARRIVED"
    BLOCKED = "BLOCKED"


@dataclass
class RoutePolicy:
    arrive_radius: float = 80.0
    tick_cooldown_sec: float = 0.2


@dataclass
class RouteTickResult:
    state: RouteFsmState = RouteFsmState.IDLE
    goal: RouteGoal | None = None
    dist: float = 0.0
    move_attempted: bool = False
    ok: bool = False
    detail: str = ""
    blocked_reason: str = ""


class RouteGateway(Protocol):
    """PathFind / client move execution — wire to DLL 0x00672420 when ready."""

    def go_to(self, goal: RouteGoal) -> RouteTickResult:
        ...


class NullRouteGateway:
    def go_to(self, goal: RouteGoal) -> RouteTickResult:
        _ = goal
        return RouteTickResult(
            state=RouteFsmState.BLOCKED,
            blocked_reason="route execution wiring pending",
        )


class RouteManagerShell:
    """
    Holds a navigation goal and reports distance / arrival.

    Reverse contract READY_RT_PORTAL; execution requires route_execution_wired=True
    and a RouteGateway that calls move_to / portal chain.
    """

    def __init__(
        self,
        *,
        policy: RoutePolicy | None = None,
        gateway: RouteGateway | None = None,
        route_execution_wired: bool = False,
    ):
        self._policy = policy or RoutePolicy()
        self._gateway = gateway or NullRouteGateway()
        self._execution_wired = bool(route_execution_wired)
        self._goal: RouteGoal | None = None
        self._state = RouteFsmState.IDLE
        self._last_tick_at = 0.0

    @property
    def state(self) -> RouteFsmState:
        return self._state

    @property
    def goal(self) -> RouteGoal | None:
        return self._goal

    def set_goal(self, goal: RouteGoal | None) -> None:
        self._goal = goal
        self._state = RouteFsmState.NAVIGATING if goal else RouteFsmState.IDLE

    def clear_goal(self) -> None:
        self._goal = None
        self._state = RouteFsmState.IDLE

    def tick(self, snap: RuntimeSnapshot) -> RouteTickResult:
        now = time.time()
        if now - self._last_tick_at < self._policy.tick_cooldown_sec:
            return RouteTickResult(state=self._state, goal=self._goal, blocked_reason="tick_cooldown")
        self._last_tick_at = now

        if not self._goal:
            self._state = RouteFsmState.IDLE
            return RouteTickResult(state=RouteFsmState.IDLE, blocked_reason="no_goal")

        if not snap.player.ok:
            self._state = RouteFsmState.BLOCKED
            return RouteTickResult(
                state=RouteFsmState.BLOCKED,
                goal=self._goal,
                blocked_reason=snap.player.reason or "player_not_ok",
            )

        dist = self._distance_to_goal(snap.player.x, snap.player.y, self._goal)
        if dist <= self._policy.arrive_radius:
            self._state = RouteFsmState.ARRIVED
            return RouteTickResult(
                state=RouteFsmState.ARRIVED,
                goal=self._goal,
                dist=dist,
                ok=True,
                detail="within_arrive_radius",
            )

        self._state = RouteFsmState.NAVIGATING
        if not self._execution_wired:
            return RouteTickResult(
                state=RouteFsmState.NAVIGATING,
                goal=self._goal,
                dist=dist,
                blocked_reason="route execution wiring pending",
                detail="plan only; move_to not wired",
            )

        result = self._gateway.go_to(self._goal)
        result.dist = dist
        result.goal = self._goal
        self._state = result.state
        return result

    @staticmethod
    def _distance_to_goal(px: float, py: float, goal: RouteGoal) -> float:
        return float(math.hypot(px - goal.x, py - goal.y))


def goal_from_config_preset(cfg: dict, key: str = "farm_point") -> RouteGoal | None:
    """Parse farm/rally point from config dict if present."""
    raw = cfg.get(key)
    if not isinstance(raw, dict):
        return None
    try:
        return RouteGoal(
            scene_id=int(raw.get("scene", 0) or 0),
            x=float(raw.get("x", 0) or 0),
            y=float(raw.get("y", 0) or 0),
            label=str(raw.get("label", key)),
        )
    except (TypeError, ValueError):
        return None
