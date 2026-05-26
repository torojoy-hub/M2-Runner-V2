# -*- coding: utf-8 -*-
"""Static validation for script AST (no execution)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .commands import COMMANDS, FORBIDDEN_COMMANDS, CONTROL_COMMANDS, CommandSpec
from .conditions import validate_condition_expr
from .schema import CommandStep, IfStep, LoopStep, ScriptDocument


@dataclass
class ValidationIssue:
    level: str  # error | warn
    message: str
    path: str = ""


@dataclass
class ValidationResult:
    ok: bool
    issues: list[ValidationIssue] = field(default_factory=list)

    def errors(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.level == "error"]


def validate_document(doc: ScriptDocument) -> ValidationResult:
    issues: list[ValidationIssue] = []
    _walk_steps(doc.steps, issues, parent_path="steps")
    if doc.watchdog and doc.watchdog.action not in COMMANDS and doc.watchdog.action not in (
        "restart_script",
        "stop_script",
    ):
        issues.append(
            ValidationIssue(
                "warn",
                f"watchdog.action '{doc.watchdog.action}' is not a registered command",
                path="watchdog",
            )
        )
    ok = not any(i.level == "error" for i in issues)
    return ValidationResult(ok=ok, issues=issues)


def _walk_steps(steps: list[Any], issues: list[ValidationIssue], *, parent_path: str) -> None:
    for node in steps:
        if isinstance(node, CommandStep):
            _validate_command(node, issues)
        elif isinstance(node, IfStep):
            _validate_if(node, issues)
        elif isinstance(node, LoopStep):
            _validate_loop(node, issues)
        else:
            issues.append(
                ValidationIssue("error", f"unknown step node type {type(node)}", path=parent_path)
            )


def _validate_command(step: CommandStep, issues: list[ValidationIssue]) -> None:
    path = step.path or f"step[{step.step_index}]"
    cmd = step.command

    if cmd in FORBIDDEN_COMMANDS:
        issues.append(ValidationIssue("error", f"forbidden command '{cmd}'", path=path))
        return

    if not cmd:
        issues.append(ValidationIssue("error", "empty command name", path=path))
        return

    spec = COMMANDS.get(cmd)
    if not spec:
        issues.append(ValidationIssue("error", f"unknown command '{cmd}'", path=path))
        return

    if not spec.v1_supported:
        issues.append(ValidationIssue("warn", f"command '{cmd}' not marked v1_supported", path=path))

    if cmd in CONTROL_COMMANDS:
        issues.append(
            ValidationIssue("error", f"control '{cmd}' must use mapping form, not bare command", path=path)
        )
        return

    pmap = spec.param_map()
    for key in step.params:
        if key not in pmap and not key.startswith("_"):
            issues.append(ValidationIssue("warn", f"unknown param '{key}' for '{cmd}'", path=path))

    for ps in spec.params:
        if ps.required and ps.name not in step.params:
            # route_to: x,y required; map optional
            issues.append(
                ValidationIssue("error", f"missing required param '{ps.name}' for '{cmd}'", path=path)
            )

    _validate_timeout_fields(step.params, issues, path=path)

    if cmd == "wait":
        has_sec = "seconds" in step.params
        has_until = "until" in step.params
        if not has_sec and not has_until:
            issues.append(
                ValidationIssue("error", "'wait' requires 'seconds' and/or 'until'", path=path)
            )
        if has_until:
            issues.extend(
                ValidationIssue("error", msg, path=path)
                for msg in validate_condition_expr(str(step.params["until"]), path=path)
            )


def _validate_if(step: IfStep, issues: list[ValidationIssue]) -> None:
    path = step.path or f"step[{step.step_index}]"
    if not str(step.when or "").strip():
        issues.append(ValidationIssue("error", "'if' missing 'when' condition", path=path))
    else:
        issues.extend(
            ValidationIssue("error", msg, path=path)
            for msg in validate_condition_expr(step.when, path=f"{path}/when")
        )
    if not step.then_steps:
        issues.append(ValidationIssue("error", "'if.then' must not be empty", path=f"{path}/then"))
    else:
        _walk_steps(step.then_steps, issues, parent_path=f"{path}/then")
    if step.else_steps:
        _walk_steps(step.else_steps, issues, parent_path=f"{path}/else")


def _validate_loop(step: LoopStep, issues: list[ValidationIssue]) -> None:
    path = step.path or f"step[{step.step_index}]"
    if not step.steps:
        issues.append(ValidationIssue("error", "'loop.steps' must not be empty", path=path))
    else:
        _walk_steps(step.steps, issues, parent_path=f"{path}/steps")

    if step.max_iter is None and step.while_expr is None:
        issues.append(
            ValidationIssue(
                "error",
                "'loop' requires 'max' and/or 'while' (v1: set max to bound iterations)",
                path=path,
            )
        )
    if step.max_iter is not None and step.max_iter < 1:
        issues.append(ValidationIssue("error", "'loop.max' must be >= 1", path=path))
    if step.while_expr is not None:
        issues.extend(
            ValidationIssue("error", msg, path=path)
            for msg in validate_condition_expr(step.while_expr, path=f"{path}/while")
        )


def _validate_timeout_fields(params: dict[str, Any], issues: list[ValidationIssue], *, path: str) -> None:
    if "timeout" not in params:
        return
    val = params["timeout"]
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        issues.append(
            ValidationIssue("error", f"'timeout' must be number, got {type(val).__name__}", path=path)
        )
