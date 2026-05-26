# -*- coding: utf-8 -*-
"""Script DSL AST and Intent shapes (dry-run only; no runtime execution)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class StructuredCondition:
    """Structured trigger — no free-form expression strings."""

    kind: str
    op: str | None = None
    value: Any = None
    item: str | None = None
    item_var: str | None = None
    role: str | None = None
    range: float | None = None
    x: float | None = None
    y: float | None = None
    pattern: str | None = None
    map_name: str | None = None
    map_var: str | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"kind": self.kind}
        for key in (
            "op",
            "value",
            "item",
            "item_var",
            "role",
            "range",
            "x",
            "y",
            "pattern",
            "map_name",
            "map_var",
        ):
            v = getattr(self, key)
            if v is not None:
                out[key] = v
        return out


@dataclass
class ScriptIntent:
    kind: str
    params: dict[str, Any] = field(default_factory=dict)
    priority: int = 50
    ttl_sec: float = 30.0
    source: str = ""


@dataclass
class CommandStep:
    step_index: int
    command: str
    params: dict[str, Any] = field(default_factory=dict)
    path: str = ""


@dataclass
class IfStep:
    step_index: int
    when: StructuredCondition
    then_steps: list[Any] = field(default_factory=list)
    else_steps: list[Any] = field(default_factory=list)
    path: str = ""


@dataclass
class ElseStep:
    step_index: int
    steps: list[Any] = field(default_factory=list)
    path: str = ""


@dataclass
class LoopStep:
    step_index: int
    steps: list[Any] = field(default_factory=list)
    max_iter: int | None = None
    while_cond: StructuredCondition | None = None
    path: str = ""


@dataclass
class TriggerHandler:
    """Root-level triggers: when / do (event block)."""

    index: int
    when: StructuredCondition
    do_steps: list[Any] = field(default_factory=list)
    path: str = ""


@dataclass
class WatchdogConfig:
    no_action_sec: float = 30.0
    action: str = "restart_script"


@dataclass
class ScriptDocument:
    name: str = ""
    version: int = 1
    role: str = ""
    vars: dict[str, Any] = field(default_factory=dict)
    default_trigger: dict[str, Any] = field(default_factory=dict)
    watchdog: WatchdogConfig | None = None
    steps: list[Any] = field(default_factory=list)
    trigger_handlers: list[TriggerHandler] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
