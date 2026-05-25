# -*- coding: utf-8 -*-
"""Smoke test for Module 12 TeamManager shell."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.core.contracts.types import MonsterRecord, PlayerState, RouteGoal, RuntimeSnapshot, TeamMember
from runner_v2.core.team_manager import TeamCommand, TeamManagerShell, TeamPolicy, TeamScanGateway
from runner_v2.core.targeting import TargetingPolicy


class MockTeamScan(TeamScanGateway):
    def scan_players(self, snap: RuntimeSnapshot) -> list[TeamMember]:
        _ = snap
        return [TeamMember(slot=0, player_id=0x100, x=50.0, y=50.0)]


def main() -> int:
    snap = RuntimeSnapshot(
        player=PlayerState(x=100.0, y=100.0, ok=True),
        monsters=[
            MonsterRecord(monster_id=0x2001, obj=1, x=110.0, y=100.0, hp=50, alive=True),
            MonsterRecord(monster_id=0x2002, obj=2, x=5.0, y=0.0, hp=50, alive=True),
        ],
    )
    tm = TeamManagerShell(
        policy=TeamPolicy(tick_cooldown_sec=0.0),
        scan_gateway=MockTeamScan(),
        scan_enabled=True,
        leader_id=67491,
    )
    tm.set_shared_target(0x2001)
    tm.set_command(TeamCommand.HOLD)

    r = tm.tick(snap)
    assert r.blocked_reason == ""
    assert len(r.state.members) == 1
    assert "shared_target" in r.detail

    pick = tm.pick_combat_target(snap, TargetingPolicy(max_dist=200.0))
    assert pick.monster is not None
    assert pick.monster.monster_id == 0x2001
    assert pick.reason == "shared_target"

    tm.set_rally_point(RouteGoal(x=100.0, y=100.0))
    tm.set_command(TeamCommand.RALLY)
    r2 = tm.tick(snap)
    assert "at_rally" in r2.detail

    print("smoke_team_manager: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
