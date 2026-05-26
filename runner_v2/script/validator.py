# -*- coding: utf-8 -*-
"""Static script validation (no execution)."""
from __future__ import annotations

from typing import Any

from .commands import get_command, validate_command_params
from .conditions import TRIGGER_KINDS, validate_condition
from .conditions import parse_condition, ConditionParseError
from .schema import (
    CommandStep,
    ElseStep,
    IfStep,
    LoopStep,
    ScriptDocument,
    StructuredCondition,
    TriggerHandler,
)

VAR_REF_SUFFIXES = ("_var",)
SCRIPT_VAR_COMMANDS = frozenset({"set", "increment", "clear_var"})


class ValidationError(Exception):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("; ".join(errors))


def validate_document(doc: ScriptDocument) -> list[str]:
    errors: list[str] = []
    known_vars: set[str] = set(doc.vars.keys())
    script_vars = dict(doc.vars)

    for handler in doc.trigger_handlers:
        errors.extend(
            _validate_trigger_handler(handler, known_vars=known_vars, script_vars=script_vars)
        )

    errors.extend(_validate_steps(doc.steps, known_vars=known_vars, path="steps"))

    if errors:
        raise ValidationError(errors)
    return []


def _validate_trigger_handler(
    handler: TriggerHandler,
    *,
    known_vars: set[str],
    script_vars: dict[str, Any],
) -> list[str]:
    errors: list[str] = []
    errors.extend(
        validate_condition(handler.when, script_vars=script_vars, path=handler.path)
    )
    errors.extend(_validate_steps(handler.do_steps, known_vars=known_vars, path=f"{handler.path}:do"))
    return errors


def _validate_steps(steps: list[Any], *, known_vars: set[str], path: str) -> list[str]:
    errors: list[str] = []
    prev_was_if_without_else = False

    for step in steps:
        if isinstance(step, CommandStep):
            if step.command in SCRIPT_VAR_COMMANDS:
                v = step.params.get("var")
                if step.command == "set" and v:
                    known_vars.add(str(v))
            errors.extend(_validate_command_step(step, known_vars=known_vars))
            if step.command == "else":
                if not prev_was_if_without_else:
                    errors.append(f"{step.path}: else without matching if")
            prev_was_if_without_else = False

        elif isinstance(step, IfStep):
            errors.extend(_validate_if(step, known_vars=known_vars))
            prev_was_if_without_else = len(step.else_steps) == 0

        elif isinstance(step, ElseStep):
            if not prev_was_if_without_else:
                errors.append(f"{step.path}: else without matching if")
            errors.extend(_validate_steps(step.steps, known_vars=known_vars, path=f"{step.path}"))
            prev_was_if_without_else = False

        elif isinstance(step, LoopStep):
            errors.extend(_validate_loop(step, known_vars=known_vars))
            prev_was_if_without_else = False

    return errors


def _validate_if(step: IfStep, *, known_vars: set[str]) -> list[str]:
    errors: list[str] = []
    errors.extend(
        validate_condition(step.when, script_vars=_vars_dict(known_vars), path=f"{step.path}:when")
    )
    errors.extend(
        _validate_steps(step.then_steps, known_vars=known_vars, path=f"{step.path}:then")
    )
    if step.else_steps:
        errors.extend(
            _validate_steps(step.else_steps, known_vars=known_vars, path=f"{step.path}:else")
        )
    return errors


def _validate_loop(step: LoopStep, *, known_vars: set[str]) -> list[str]:
    errors: list[str] = []
    if not step.steps:
        errors.append(f"{step.path}: loop must not be empty")
    if step.while_cond is not None:
        errors.extend(
            validate_condition(
                step.while_cond,
                script_vars=_vars_dict(known_vars),
                path=f"{step.path}:while",
            )
        )
    if step.max_iter is not None and step.max_iter < 1:
        errors.append(f"{step.path}: loop.max must be >= 1")
    errors.extend(_validate_steps(step.steps, known_vars=known_vars, path=f"{step.path}:steps"))
    return errors


def _validate_command_step(step: CommandStep, *, known_vars: set[str]) -> list[str]:
    errors: list[str] = []
    errors.extend(validate_command_params(step.command, step.params))

    if step.command in TRIGGER_KINDS:
        errors.append(f"{step.path}: trigger kind used as command")

    if step.command == "wait":
        errors.extend(_validate_wait(step))
    if step.command == "assert":
        errors.extend(_validate_assert_when(step, known_vars=known_vars))
    if step.command in ("increment", "clear_var"):
        v = step.params.get("var")
        if v and str(v) not in known_vars:
            errors.append(f"{step.path}: unknown variable '{v}'")
    errors.extend(_check_var_refs(step.params, known_vars=known_vars, path=step.path))

    if step.command in ("if",):
        pass  # handled as IfStep

    return errors


def _validate_wait(step: CommandStep) -> list[str]:
    errors: list[str] = []
    p = step.params
    has_sec = "sec" in p
    has_until = "until" in p
    if not has_sec and not has_until:
        errors.append(f"{step.path}: wait requires 'sec' or 'until'")
    if has_until:
        u = p["until"]
        if isinstance(u, str):
            errors.append(f"{step.path}: wait.until must be structured condition")
        elif isinstance(u, dict):
            try:
                cond = parse_condition(u, path=f"{step.path}:until")
                errors.extend(
                    validate_condition(cond, script_vars={}, path=f"{step.path}:until")
                )
            except ConditionParseError as e:
                errors.append(str(e))
    if "timeout" in p:
        t = p["timeout"]
        if not isinstance(t, (int, float)) or isinstance(t, bool):
            errors.append(f"{step.path}: timeout must be a number")
    return errors


def _validate_assert_when(step: CommandStep, *, known_vars: set[str]) -> list[str]:
    errors: list[str] = []
    w = step.params.get("when")
    if isinstance(w, str):
        errors.append(f"{step.path}: assert.when must be structured condition")
        return errors
    if isinstance(w, dict):
        try:
            cond = parse_condition(w, path=f"{step.path}:when")
            errors.extend(
                validate_condition(cond, script_vars=_vars_dict(known_vars), path=f"{step.path}:when")
            )
        except ConditionParseError as e:
            errors.append(str(e))
    else:
        errors.append(f"{step.path}: assert missing structured when")
    return errors


def _check_var_refs(params: dict[str, Any], *, known_vars: set[str], path: str) -> list[str]:
    errors: list[str] = []
    for key, val in params.items():
        if key.endswith("_var") or key == "item_var":
            name = str(val).strip()
            if name and name not in known_vars:
                errors.append(f"{path}: unknown variable '{name}' (param {key})")
        if key == "var" and isinstance(val, str):
            pass
    return errors


def _vars_dict(keys: set[str]) -> dict[str, Any]:
    return {k: True for k in keys}
