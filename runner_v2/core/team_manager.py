# -*- coding: utf-8 -*-
"""
Module 12 — TeamManager shell (new architecture).

TeamApi.scan_players Reverse Status: READY (CE player tree scan).
Shell calls scan_gateway when scan_enabled; no NEED_RT gate on tick.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Protocol

from .contracts.types import RuntimeSnapshot, TeamMember, TeamState
from .contracts.types import RouteGoal
from .targeting import TargetingPolicy, pick_shared_or_nearest


class TeamCommand(str, Enum):
    HOLD = "HOLD"
    FOLLOW = "FOLLOW"
    RALLY = "RALLY"


@dataclass
class TeamPolicy:
    follow_max_dist: float = 400.0
    rally_radius: float = 80.0
    tick_cooldown_sec: float = 0.25


@dataclass
class TeamTickResult:
    state: TeamState = field(default_factory=TeamState)
    command: str = "HOLD"
    detail: str = ""
    blocked_reason: str = ""


class TeamScanGateway(Protocol):
    """Nearby player scan — TeamApi.scan_players READY."""

    def scan_players(self, snap: RuntimeSnapshot) -> list[TeamMember]:
        ...


class StubTeamScanGateway:
    def scan_players(self, snap: RuntimeSnapshot) -> list[TeamMember]:
        _ = snap
        return []


class TeamManagerShell:
    """
    Holds team command, shared target, and optional rally point.

    When scan_enabled=True, populates members from scan_gateway (inject RPM impl).
    """

    def __init__(
        self,
        *,
        policy: TeamPolicy | None = None,
        scan_gateway: TeamScanGateway | None = None,
        scan_enabled: bool = True,
        leader_id: int = 0,
    ):
        self._policy = policy or TeamPolicy()
        self._scan = scan_gateway or StubTeamScanGateway()
        self._scan_enabled = bool(scan_enabled)
        self._state = TeamState(leader_id=int(leader_id), command=TeamCommand.HOLD.value)
        self._rally: RouteGoal | None = None
        self._last_tick_at = 0.0

    @property
    def team_state(self) -> TeamState:
        return self._state

    def set_command(self, command: TeamCommand | str) -> None:
        self._state.command = str(command.value if isinstance(command, TeamCommand) else command)

    def set_shared_target(self, target_id: int) -> None:
        self._state.shared_target_id = int(target_id or 0)

    def set_leader(self, player_id: int) -> None:
        self._state.leader_id = int(player_id or 0)

    def set_rally_point(self, goal: RouteGoal | None) -> None:
        self._rally = goal

    def tick(self, snap: RuntimeSnapshot) -> TeamTickResult:
        now = time.time()
        if now - self._last_tick_at < self._policy.tick_cooldown_sec:
            return TeamTickResult(state=self._state, command=self._state.command, blocked_reason="tick_cooldown")
        self._last_tick_at = now

        if self._scan_enabled:
            self._state.members = self._scan.scan_players(snap)
        else:
            self._state.members = []

        detail_parts: list[str] = []
        if self._scan_enabled and self._state.members:
            detail_parts.append(f"members={len(self._state.members)}")

        if self._state.command == TeamCommand.RALLY.value and self._rally and snap.player.ok:
            dist = math.hypot(snap.player.x - self._rally.x, snap.player.y - self._rally.y)
            if dist <= self._policy.rally_radius:
                detail_parts.append("at_rally")
            else:
                detail_parts.append(f"rally_dist={dist:.0f}")

        if self._state.shared_target_id:
            detail_parts.append(f"shared_target=0x{self._state.shared_target_id:08X}")

        return TeamTickResult(
            state=self._state,
            command=self._state.command,
            detail="; ".join(detail_parts) if detail_parts else "ok",
            blocked_reason="",
        )

    def pick_combat_target(
        self,
        snap: RuntimeSnapshot,
        policy: TargetingPolicy | None = None,
    ):
        """Delegate to targeting shared-target pick."""
        if not snap.player.ok:
            from .contracts.types import TargetPick

            return TargetPick(monster=None, reason="player_not_ok", candidates=0)
        return pick_shared_or_nearest(
            snap.monsters,
            snap.player.x,
            snap.player.y,
            self._state.shared_target_id,
            policy,
        )


def team_policy_from_config(cfg: dict) -> TeamPolicy:
    return TeamPolicy(
        follow_max_dist=float(cfg.get("team_follow_max_dist", 400.0)),
        rally_radius=float(cfg.get("team_rally_radius", 80.0)),
        tick_cooldown_sec=float(cfg.get("team_tick_cooldown_sec", 0.25)),
    )
