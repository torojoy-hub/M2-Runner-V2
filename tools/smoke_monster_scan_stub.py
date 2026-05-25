# -*- coding: utf-8 -*-
"""Smoke test for Module 5 monster scan stub (no game attach required)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.core.contracts.types import StagePointers
from runner_v2.core.monsters import (
    MonsterScanFramework,
    RpmMonsterScanner,
    StubMonsterScanner,
    create_monster_scanner,
)


class _FakeMem:
    pid = 1

    def module_base(self, _name: str) -> tuple[int, int]:
        return 0x400000, 0x1000000


def main() -> int:
    stage = StagePointers(stage=1, monster_system=2, ok=True)
    fw = MonsterScanFramework()
    result = fw.scan(_FakeMem(), stage)
    assert result.source == "stub"
    assert result.monsters == []
    assert result.contract_ready is False

    rpm = create_monster_scanner(use_rpm=True)
    assert isinstance(rpm, RpmMonsterScanner)
    assert not isinstance(rpm, StubMonsterScanner)

    print("smoke_monster_scan_stub: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
