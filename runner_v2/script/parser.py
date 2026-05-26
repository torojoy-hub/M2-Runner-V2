# -*- coding: utf-8 -*-
"""Parse script YAML into ScriptDocument AST (no execution, no eval)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .commands import CONTROL_COMMANDS, normalize_command_name
from .schema import CommandStep, IfStep, LoopStep, ScriptDocument, WatchdogConfig


class ScriptParseError(Exception):
    def __init__(self, message: str, *, path: str = "") -> None:
        self.path = path
        super().__init__(message)


def load_yaml_text(text: str) -> Any:
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ScriptParseError(f"invalid YAML: {exc}") from exc


def load_yaml_file(path: str | Path) -> Any:
    p = Path(path)
    if not p.is_file():
        raise ScriptParseError(f"file not found: {p}")
    return load_yaml_text(p.read_text(encoding="utf-8"))


def parse_document(data: Any, *, source: str = "") -> ScriptDocument:
    if not isinstance(data, dict):
        raise ScriptParseError("script root must be a mapping", path=source)

    name = str(data.get("name", "") or "")
    version = int(data.get("version", 1) or 1)
    role = str(data.get("role", "") or "")

    watchdog = None
    wd = data.get("watchdog")
    if isinstance(wd, dict):
        watchdog = WatchdogConfig(
            no_action_sec=float(wd.get("no_action_sec", 30)),
            action=str(wd.get("action", "restart_script")),
        )

    raw_steps = data.get("steps")
    if raw_steps is None:
        raise ScriptParseError("missing 'steps' list", path=source)
    if not isinstance(raw_steps, list):
        raise ScriptParseError("'steps' must be a list", path=source)

    steps = _parse_steps(raw_steps, path=f"{source}/steps")
    meta = {k: v for k, v in data.items() if k not in ("name", "version", "role", "watchdog", "steps")}
    return ScriptDocument(
        name=name,
        version=version,
        role=role,
        watchdog=watchdog,
        steps=steps,
        meta=meta,
    )


def parse_yaml(text: str, *, source: str = "<string>") -> ScriptDocument:
    return parse_document(load_yaml_text(text), source=source)


def parse_file(path: str | Path) -> ScriptDocument:
    p = Path(path)
    return parse_document(load_yaml_file(p), source=str(p))


def _parse_steps(items: list[Any], *, path: str) -> list[Any]:
    out: list[Any] = []
    for i, item in enumerate(items):
        out.append(_parse_step_item(item, index=i, path=f"{path}[{i}]"))
    return out


def _parse_step_item(item: Any, *, index: int, path: str) -> Any:
    if isinstance(item, str):
        cmd = normalize_command_name(item)
        if cmd in CONTROL_COMMANDS:
            raise ScriptParseError(f"control command '{cmd}' requires a mapping body", path=path)
        return CommandStep(step_index=index, command=cmd, params={}, path=path)

    if isinstance(item, (int, float)) and not isinstance(item, bool):
        # Shorthand: `- 5` as wait seconds (discouraged but parseable)
        return CommandStep(
            step_index=index,
            command="wait",
            params={"seconds": float(item)},
            path=path,
        )

    if not isinstance(item, dict):
        raise ScriptParseError(f"step must be string or mapping, got {type(item).__name__}", path=path)
    if len(item) != 1:
        raise ScriptParseError("step mapping must have exactly one command key", path=path)

    key, body = next(iter(item.items()))
    cmd = normalize_command_name(str(key))

    if cmd == "if":
        return _parse_if(index, body, path=path)
    if cmd == "loop":
        return _parse_loop(index, body, path=path)

    if cmd in CONTROL_COMMANDS:
        raise ScriptParseError(f"unexpected control '{cmd}'", path=path)

    params = _normalize_params(body)
    return CommandStep(step_index=index, command=cmd, params=params, path=path)


def _parse_if(index: int, body: Any, *, path: str) -> IfStep:
    if not isinstance(body, dict):
        raise ScriptParseError("'if' body must be a mapping", path=path)
    when = body.get("when")
    if when is None:
        raise ScriptParseError("'if' requires 'when'", path=path)
    then_raw = body.get("then")
    if then_raw is None:
        raise ScriptParseError("'if' requires 'then' steps", path=path)
    if not isinstance(then_raw, list):
        raise ScriptParseError("'if.then' must be a list", path=f"{path}/then")
    else_raw = body.get("else")
    else_steps: list[Any] = []
    if else_raw is not None:
        if not isinstance(else_raw, list):
            raise ScriptParseError("'if.else' must be a list", path=f"{path}/else")
        else_steps = _parse_steps(else_raw, path=f"{path}/else")
    return IfStep(
        step_index=index,
        when=str(when),
        then_steps=_parse_steps(then_raw, path=f"{path}/then"),
        else_steps=else_steps,
        path=path,
    )


def _parse_loop(index: int, body: Any, *, path: str) -> LoopStep:
    if not isinstance(body, dict):
        raise ScriptParseError("'loop' body must be a mapping", path=path)
    inner = body.get("steps")
    if inner is None:
        raise ScriptParseError("'loop' requires 'steps'", path=path)
    if not isinstance(inner, list):
        raise ScriptParseError("'loop.steps' must be a list", path=f"{path}/steps")
    max_iter = body.get("max")
    max_i = int(max_iter) if max_iter is not None else None
    while_raw = body.get("while")
    while_expr = None
    if while_raw is not None:
        while_expr = str(while_raw)
    return LoopStep(
        step_index=index,
        steps=_parse_steps(inner, path=f"{path}/steps"),
        max_iter=max_i,
        while_expr=while_expr,
        path=path,
    )


def _normalize_params(body: Any) -> dict[str, Any]:
    if body is None:
        return {}
    if isinstance(body, dict):
        return dict(body)
    if isinstance(body, (int, float)) and not isinstance(body, bool):
        return {"seconds": float(body)}
    if isinstance(body, str):
        return {"value": body}
    raise ScriptParseError(f"params must be mapping or scalar, got {type(body).__name__}")
