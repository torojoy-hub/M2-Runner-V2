# -*- coding: utf-8 -*-
"""P7-B: script YAML parse + validate + dry-run smoke (no game/DLL/app)."""
from __future__ import annotations

import ast
import io
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.script import (
    COMMAND_REGISTRY,
    ScriptParseError,
    ValidationError,
    dry_run_document,
    parse_yaml_file,
    parse_yaml_text,
    validate_document,
)
from runner_v2.script.commands import CAT_NPC_TRADE, get_command

EXAMPLES_DIR = ROOT / "runner_v2" / "script" / "examples"
SCRIPT_PKG_DIR = ROOT / "runner_v2" / "script"
EXAMPLES = [
    EXAMPLES_DIR / "basic_supply.yaml",
    EXAMPLES_DIR / "priest_follow_leader.yaml",
    EXAMPLES_DIR / "leader_wait_priest.yaml",
    EXAMPLES_DIR / "player_trade_A.yaml",
    EXAMPLES_DIR / "player_trade_B.yaml",
]

FORBIDDEN_STEP_COMMANDS = (
    "call_dll",
    "read_memory",
    "write_memory",
    "click",
    "keypress",
    "eval",
    "exec",
)

FORBIDDEN_IMPORTS = (
    "runner_v2.memory",
    "m2_pipe_client",
    "pipe_writer",
    "windows",
    "tkinter",
    "ctypes",
    "subprocess",
)

P7B_REQUIRED_COMMANDS = [
    "wait",
    "if",
    "else",
    "loop",
    "break",
    "continue",
    "restart_script",
    "stop_script",
    "combat_on",
    "combat_off",
    "set_target_policy",
    "go_home",
    "route_to",
    "route_to_npc",
    "follow_target",
    "npc_talk",
    "open_shop",
    "trade_buy",
    "trade_sell",
    "player_trade_open",
    "player_trade_put",
    "player_trade_confirm",
    "player_trade_wait_done",
    "listen_chat",
    "send_chat",
    "wait_teammate",
    "wait_leader",
    "wait_trade_window",
    "set",
    "increment",
    "clear_var",
    "log",
    "assert",
    "checkpoint",
]


def _assert_raises_parse(text: str, *, needle: str) -> None:
    try:
        parse_yaml_text(text, source="negative")
        raise AssertionError("expected ScriptParseError")
    except ScriptParseError as e:
        joined = "; ".join(e.errors)
        assert needle.lower() in joined.lower(), f"expected '{needle}' in: {joined}"


def _assert_raises_validate(text: str, *, needle: str) -> None:
    doc = parse_yaml_text(text, source="negative")
    try:
        validate_document(doc)
        raise AssertionError("expected ValidationError")
    except ValidationError as e:
        joined = "; ".join(e.errors)
        assert needle.lower() in joined.lower(), f"expected '{needle}' in: {joined}"


def test_gitignore_pycache() -> None:
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "__pycache__/" in gitignore, ".gitignore must ignore __pycache__/"
    assert "*.pyc" in gitignore, ".gitignore must ignore *.pyc"


def test_npc_talk_category() -> None:
    spec = get_command("npc_talk")
    assert spec is not None
    assert spec.category == CAT_NPC_TRADE, f"npc_talk category={spec.category}, want npc_trade"


def test_all_examples_parse_validate_dryrun() -> None:
    for path in EXAMPLES:
        assert path.is_file(), f"missing example: {path}"
        doc = parse_yaml_file(path)
        validate_document(doc)
        buf = io.StringIO()
        intents = dry_run_document(doc, stream=buf)
        assert intents, f"{path.name}: no intents"
        out = buf.getvalue()
        assert "cmd." in out or "flow." in out or "trigger." in out, path.name


def test_var_item_resolved() -> None:
    text = """
name: var_resolve
vars:
  红药: 天仙露
steps:
  - if:
      when:
        type: item_count
        item_var: 红药
        op: lt
        value: 1
      then:
        - log:
            message: low
"""
    doc = parse_yaml_text(text, source="var_resolve")
    validate_document(doc)
    buf = io.StringIO()
    dry_run_document(doc, stream=buf)
    out = buf.getvalue()
    assert "item_resolved" in out, out
    assert "天仙露" in out, out


def test_trigger_item_count_go_home() -> None:
    text = """
name: trigger_supply
vars:
  红药: 天仙露
triggers:
  - when:
      type: item_count
      item_var: 红药
      op: lt
      value: 3
    do:
      - go_home:
          method: hotkey
          timeout: 15
"""
    doc = parse_yaml_text(text, source="trigger_supply")
    validate_document(doc)
    buf = io.StringIO()
    intents = dry_run_document(doc, stream=buf)
    out = buf.getvalue()
    assert any(i.kind == "trigger.register" for i in intents), intents
    assert "trigger.register" in out
    assert "cmd.go_home" in out
    assert "item_resolved" in out and "天仙露" in out


def test_forbidden_commands() -> None:
    for cmd in FORBIDDEN_STEP_COMMANDS:
        _assert_raises_parse(
            f"name: bad\nsteps:\n  - {cmd}: {{}}\n",
            needle="forbidden",
        )


def test_free_expression_rejected() -> None:
    _assert_raises_parse(
        """
name: bad_if
steps:
  - if:
      when: hp_pct < 30
      then: []
""",
        needle="free-form",
    )
    try:
        parse_yaml_text(
            """
name: bad_loop
steps:
  - loop:
      while: true
      steps:
        - log:
            message: x
""",
            source="negative",
        )
        raise AssertionError("expected parse failure for while: true")
    except ScriptParseError as e:
        joined = "; ".join(e.errors)
        assert (
            "free-form" in joined.lower() or "mapping" in joined.lower()
        ), joined


def test_unknown_variable_item_var() -> None:
    _assert_raises_validate(
        """
name: bad_var
vars:
  红药: 天仙露
steps:
  - if:
      when:
        type: item_count
        item_var: 不存在变量
        op: lt
        value: 1
      then: []
""",
        needle="unknown",
    )


def test_empty_loop() -> None:
    _assert_raises_validate(
        """
name: bad_loop
steps:
  - loop:
      max: 5
      steps: []
""",
        needle="empty",
    )


def test_unknown_command() -> None:
    _assert_raises_parse(
        """
name: bad_cmd
steps:
  - fly_to_moon
""",
        needle="unknown command",
    )


def test_registry_complete() -> None:
    for name in P7B_REQUIRED_COMMANDS:
        assert name in COMMAND_REGISTRY, f"missing registry: {name}"


def _module_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                found.add(node.module)
    return found


def test_script_import_boundary() -> None:
    py_files = sorted(SCRIPT_PKG_DIR.glob("*.py"))
    assert py_files, "no runner_v2/script/*.py"
    violations: list[str] = []
    for path in py_files:
        imports = _module_imports(path)
        joined = "\n".join(sorted(imports))
        for forbidden in FORBIDDEN_IMPORTS:
            for imp in imports:
                if imp == forbidden or imp.startswith(forbidden + "."):
                    violations.append(f"{path.name}: imports '{imp}'")
            if forbidden in joined and not any(
                v.startswith(f"{path.name}:") and forbidden in v for v in violations
            ):
                # substring fallback for partial module names in from-import
                if any(forbidden in imp for imp in imports):
                    pass
        text = path.read_text(encoding="utf-8")
        for forbidden in FORBIDDEN_IMPORTS:
            if re.search(
                rf"^\s*(?:from|import)\s+{re.escape(forbidden)}",
                text,
                flags=re.MULTILINE,
            ):
                tag = f"{path.name}: import statement references '{forbidden}'"
                if tag not in violations:
                    violations.append(tag)
    assert not violations, "forbidden imports:\n" + "\n".join(violations)


def main() -> int:
    test_gitignore_pycache()
    test_npc_talk_category()
    test_registry_complete()
    test_forbidden_commands()
    test_free_expression_rejected()
    test_unknown_variable_item_var()
    test_empty_loop()
    test_unknown_command()
    test_var_item_resolved()
    test_trigger_item_count_go_home()
    test_script_import_boundary()
    test_all_examples_parse_validate_dryrun()

    print("smoke_script_schema: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
