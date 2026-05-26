# -*- coding: utf-8 -*-
"""P7-A: script YAML parse + validate + dry-run smoke."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.script import (
    dry_run_document,
    parse_file,
    validate_document,
)

EXAMPLES = [
    ROOT / "examples" / "scripts" / "basic_supply.yaml",
    ROOT / "examples" / "scripts" / "team_priest_follow.yaml",
]


def test_parse_validate_dryrun_examples() -> None:
    logs: list[str] = []
    for path in EXAMPLES:
        doc = parse_file(path)
        vr = validate_document(doc)
        assert vr.ok, f"{path.name} validation failed: {[i.message for i in vr.errors()]}"
        intents = dry_run_document(doc, logs.append, max_loop_expand=2)
        assert intents, f"{path.name} produced no intents"
        assert any("[V2_SCRIPT_DRYRUN]" in line for line in logs), path.name


def test_forbidden_command_rejected() -> None:
    from runner_v2.script import parse_yaml, validate_document

    doc = parse_yaml(
        """
name: bad
steps:
  - read_memory:
      addr: 0x1234
""",
        source="bad",
    )
    vr = validate_document(doc)
    assert not vr.ok
    assert any("forbidden" in i.message for i in vr.errors())


def test_empty_loop_rejected() -> None:
    from runner_v2.script import parse_yaml, validate_document

    doc = parse_yaml(
        """
name: bad_loop
steps:
  - loop:
      max: 5
      steps: []
""",
    )
    vr = validate_document(doc)
    assert not vr.ok
    assert any("empty" in i.message.lower() for i in vr.errors())


def test_unknown_command_rejected() -> None:
    from runner_v2.script import parse_yaml, validate_document

    doc = parse_yaml(
        """
name: bad_cmd
steps:
  - fly_to_moon
""",
    )
    vr = validate_document(doc)
    assert not vr.ok


def test_all_v1_commands_registered() -> None:
    from runner_v2.script.commands import COMMANDS

    required = [
        "combat_on",
        "combat_off",
        "go_home",
        "route_to",
        "route_to_npc",
        "npc_talk",
        "trade_buy",
        "trade_sell",
        "wait",
        "if",
        "loop",
        "restart_script",
        "stop_script",
        "set",
        "log",
        "listen_chat",
        "send_chat",
        "follow_target",
        "wait_teammate",
    ]
    for name in required:
        assert name in COMMANDS, f"missing registry: {name}"


def main() -> int:
    test_all_v1_commands_registered()
    test_forbidden_command_rejected()
    test_empty_loop_rejected()
    test_unknown_command_rejected()
    test_parse_validate_dryrun_examples()
    print("smoke_script_schema: OK")
    print("--- dry-run sample (basic_supply) ---")
    doc = parse_file(EXAMPLES[0])
    dry_run_document(doc, print, max_loop_expand=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
