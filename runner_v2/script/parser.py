# -*- coding: utf-8 -*-
"""YAML script parser (read-only; no eval)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .commands import FORBIDDEN_COMMANDS, is_known_command
from .conditions import ConditionParseError, TRIGGER_KINDS, parse_condition
from .schema import (
    CommandStep,
    ElseStep,
    IfStep,
    LoopStep,
    ScriptDocument,
    TriggerHandler,
    WatchdogConfig,
)


class ScriptParseError(Exception):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("; ".join(errors))


def parse_yaml_text(text: str, *, source: str = "<string>") -> ScriptDocument:
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise ScriptParseError([f"{source}: YAML error: {e}"]) from e
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ScriptParseError([f"{source}: root must be a mapping"])
    return parse_document(raw, source=source)


def parse_yaml_file(path: str | Path) -> ScriptDocument:
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    return parse_yaml_text(text, source=str(p))


def parse_document(raw: dict[str, Any], *, source: str) -> ScriptDocument:
    errors: list[str] = []
    vars_map: dict[str, Any] = {}
    if "vars" in raw:
        v = raw["vars"]
        if not isinstance(v, dict):
            errors.append(f"{source}: vars must be a mapping")
        else:
            vars_map = dict(v)

    default_trigger: dict[str, Any] = {}
    if "trigger" in raw:
        t = raw["trigger"]
        if isinstance(t, dict):
            default_trigger = dict(t)
        else:
            errors.append(f"{source}: trigger must be a mapping")

    watchdog = None
    if "watchdog" in raw:
        wd = raw["watchdog"]
        if isinstance(wd, dict):
            watchdog = WatchdogConfig(
                no_action_sec=float(wd.get("no_action_sec", 30)),
                action=str(wd.get("action", "restart_script")),
            )
        else:
            errors.append(f"{source}: watchdog must be a mapping")

    doc = ScriptDocument(
        name=str(raw.get("name", "")),
        version=int(raw.get("version", 1) or 1),
        role=str(raw.get("role", "")),
        vars=vars_map,
        default_trigger=default_trigger,
        watchdog=watchdog,
        meta={"source": source},
    )

    steps_raw = raw.get("steps")
    if steps_raw is not None:
        if not isinstance(steps_raw, list):
            errors.append(f"{source}: steps must be a list")
        else:
            doc.steps = _parse_steps_list(
                steps_raw,
                vars_map=vars_map,
                path=f"{source}:steps",
                errors=errors,
            )

    triggers_raw = raw.get("triggers")
    if triggers_raw is not None:
        if not isinstance(triggers_raw, list):
            errors.append(f"{source}: triggers must be a list")
        else:
            for i, block in enumerate(triggers_raw):
                _parse_trigger_block(
                    block,
                    index=i,
                    vars_map=vars_map,
                    doc=doc,
                    path=f"{source}:triggers[{i}]",
                    errors=errors,
                )

    if errors:
        raise ScriptParseError(errors)
    return doc


def _parse_trigger_block(
    block: Any,
    *,
    index: int,
    vars_map: dict[str, Any],
    doc: ScriptDocument,
    path: str,
    errors: list[str],
) -> None:
    if not isinstance(block, dict):
        errors.append(f"{path}: trigger block must be a mapping")
        return
    when_raw = block.get("when")
    if when_raw is None:
        errors.append(f"{path}: missing 'when'")
        return
    try:
        when = parse_condition(when_raw, path=f"{path}:when")
    except ConditionParseError as e:
        errors.append(str(e))
        return
    do_raw = block.get("do", [])
    if not isinstance(do_raw, list):
        errors.append(f"{path}: do must be a list")
        do_steps: list[Any] = []
    else:
        do_steps = _parse_steps_list(
            do_raw,
            vars_map=vars_map,
            path=f"{path}:do",
            errors=errors,
        )
    doc.trigger_handlers.append(
        TriggerHandler(index=index, when=when, do_steps=do_steps, path=path)
    )


def _parse_steps_list(
    items: list[Any],
    *,
    vars_map: dict[str, Any],
    path: str,
    errors: list[str],
) -> list[Any]:
    out: list[Any] = []
    for i, item in enumerate(items):
        step_path = f"{path}[{i}]"
        step = _parse_step(item, step_index=i, vars_map=vars_map, path=step_path, errors=errors)
        if step is not None:
            out.append(step)
    return out


def _parse_step(
    item: Any,
    *,
    step_index: int,
    vars_map: dict[str, Any],
    path: str,
    errors: list[str],
) -> Any | None:
    if item is None:
        return None
    if isinstance(item, str):
        cmd = item.strip()
        if cmd in FORBIDDEN_COMMANDS:
            errors.append(f"{path}: forbidden command '{cmd}'")
            return None
        if cmd in TRIGGER_KINDS:
            errors.append(
                f"{path}: '{cmd}' is a trigger kind, not a command; use in if/when"
            )
            return None
        if not is_known_command(cmd):
            errors.append(f"{path}: unknown command '{cmd}'")
            return None
        return CommandStep(step_index=step_index, command=cmd, params={}, path=path)

    if not isinstance(item, dict):
        errors.append(f"{path}: step must be a string or mapping")
        return None

    if len(item) != 1:
        keys = list(item.keys())
        errors.append(f"{path}: step must have exactly one command key, got {keys}")
        return None

    cmd, payload = next(iter(item.items()))
    cmd = str(cmd).strip()

    if cmd in FORBIDDEN_COMMANDS:
        errors.append(f"{path}: forbidden command '{cmd}'")
        return None
    if cmd in TRIGGER_KINDS:
        errors.append(f"{path}: '{cmd}' is a trigger kind, not a command")
        return None

    if cmd == "if":
        return _parse_if(payload, step_index=step_index, vars_map=vars_map, path=path, errors=errors)
    if cmd == "else":
        return _parse_else(payload, step_index=step_index, vars_map=vars_map, path=path, errors=errors)
    if cmd == "loop":
        return _parse_loop(payload, step_index=step_index, vars_map=vars_map, path=path, errors=errors)
    if cmd == "wait":
        params = _normalize_wait(payload, path=path, errors=errors)
        if not is_known_command("wait"):
            errors.append(f"{path}: unknown command 'wait'")
            return None
        return CommandStep(step_index=step_index, command="wait", params=params, path=path)

    if not is_known_command(cmd):
        errors.append(f"{path}: unknown command '{cmd}'")
        return None

    params = _normalize_params(payload, cmd=cmd, path=path, errors=errors)
    return CommandStep(step_index=step_index, command=cmd, params=params, path=path)


def _parse_if(
    payload: Any,
    *,
    step_index: int,
    vars_map: dict[str, Any],
    path: str,
    errors: list[str],
) -> IfStep | None:
    if not isinstance(payload, dict):
        errors.append(f"{path}: if requires a mapping")
        return None
    when_raw = payload.get("when")
    if when_raw is None:
        errors.append(f"{path}: if missing 'when'")
        return None
    try:
        when = parse_condition(when_raw, path=f"{path}:when")
    except ConditionParseError as e:
        errors.append(str(e))
        return None
    then_raw = payload.get("then", [])
    else_raw = payload.get("else")
    then_steps: list[Any] = []
    if then_raw is not None:
        if not isinstance(then_raw, list):
            errors.append(f"{path}: if.then must be a list")
        else:
            then_steps = _parse_steps_list(
                then_raw, vars_map=vars_map, path=f"{path}:then", errors=errors
            )
    else_steps: list[Any] = []
    if else_raw is not None:
        if not isinstance(else_raw, list):
            errors.append(f"{path}: if.else must be a list")
        else:
            else_steps = _parse_steps_list(
                else_raw, vars_map=vars_map, path=f"{path}:else", errors=errors
            )
    return IfStep(
        step_index=step_index,
        when=when,
        then_steps=then_steps,
        else_steps=else_steps,
        path=path,
    )


def _parse_else(
    payload: Any,
    *,
    step_index: int,
    vars_map: dict[str, Any],
    path: str,
    errors: list[str],
) -> ElseStep | None:
    if payload is None:
        steps_raw: list[Any] = []
    elif isinstance(payload, list):
        steps_raw = payload
    elif isinstance(payload, dict):
        steps_raw = payload.get("steps", [])
        if not isinstance(steps_raw, list):
            errors.append(f"{path}: else.steps must be a list")
            steps_raw = []
    else:
        errors.append(f"{path}: else must be a list or mapping with steps")
        return None
    steps = _parse_steps_list(steps_raw, vars_map=vars_map, path=f"{path}:steps", errors=errors)
    return ElseStep(step_index=step_index, steps=steps, path=path)


def _parse_loop(
    payload: Any,
    *,
    step_index: int,
    vars_map: dict[str, Any],
    path: str,
    errors: list[str],
) -> LoopStep | None:
    max_iter: int | None = None
    while_cond = None
    steps_raw: list[Any] = []

    if isinstance(payload, dict):
        if "max" in payload:
            try:
                max_iter = int(payload["max"])
            except (TypeError, ValueError):
                errors.append(f"{path}: loop.max must be an integer")
        if "while" in payload:
            w = payload["while"]
            if isinstance(w, str):
                errors.append(
                    f"{path}: free-form while expression not allowed; use structured condition"
                )
            else:
                try:
                    while_cond = parse_condition(w, path=f"{path}:while")
                except ConditionParseError as e:
                    errors.append(str(e))
        steps_raw = payload.get("steps", [])
        if not isinstance(steps_raw, list):
            errors.append(f"{path}: loop.steps must be a list")
            steps_raw = []
    elif isinstance(payload, list):
        steps_raw = payload
    else:
        errors.append(f"{path}: loop must be a mapping or list")
        return None

    steps = _parse_steps_list(steps_raw, vars_map=vars_map, path=f"{path}:steps", errors=errors)
    return LoopStep(
        step_index=step_index,
        steps=steps,
        max_iter=max_iter,
        while_cond=while_cond,
        path=path,
    )


def _normalize_wait(payload: Any, *, path: str, errors: list[str]) -> dict[str, Any]:
    if payload is None:
        return {}
    if isinstance(payload, (int, float)) and not isinstance(payload, bool):
        return {"sec": float(payload)}
    if not isinstance(payload, dict):
        errors.append(f"{path}: wait must be a number or mapping")
        return {}
    params = dict(payload)
    if "seconds" in params and "sec" not in params:
        params["sec"] = params.pop("seconds")
    if "until" in params and isinstance(params["until"], str):
        errors.append(f"{path}: wait.until must be structured condition, not string")
    return params


def _normalize_params(payload: Any, *, cmd: str, path: str, errors: list[str]) -> dict[str, Any]:
    if payload is None:
        return {}
    if isinstance(payload, (str, int, float, bool)):
        if cmd == "log":
            return {"message": str(payload)}
        if cmd == "set":
            errors.append(f"{path}: set requires mapping with var and value")
            return {}
        return {"value": payload}
    if not isinstance(payload, dict):
        errors.append(f"{path}: {cmd} params must be a mapping")
        return {}
    params = dict(payload)
    if cmd == "assert" and "when" in params and isinstance(params["when"], str):
        errors.append(f"{path}: assert.when must be structured condition, not string")
    return params
