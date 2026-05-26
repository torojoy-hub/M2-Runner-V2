# -*- coding: utf-8 -*-
"""Script DSL AST and Intent shapes (dry-run only; no runtime execution)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ScriptIntent:
    """Intent emitted by dry-run / future ScriptRuntime (not executed in P7-A)."""

    kind: str
    params: dict[str, Any] = field(default_factory=dict)
    priority: int = 50
    ttl_sec: float = 30.0
    source: str = ""

    def to_log_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "params": dict(self.params),
            "priority": self.priority,
            "ttl_sec": self.ttl_sec,
            "source": self.source,
        }


@dataclass
class CommandStep:
    step_index: int
    command: str
    params: dict[str, Any] = field(default_factory=dict)
    path: str = ""


@dataclass
class IfStep:
    step_index: int
    when: str
    then_steps: list[Any] = field(default_factory=list)
    else_steps: list[Any] = field(default_factory=list)
    path: str = ""


@dataclass
class LoopStep:
    step_index: int
    steps: list[Any] = field(default_factory=list)
    max_iter: int | None = None
    while_expr: str | None = None
    path: str = ""


StepNode = CommandStep | IfStep | LoopStep


@dataclass
class WatchdogConfig:
    no_action_sec: float = 30.0
    action: str = "restart_script"


@dataclass
class ScriptDocument:
    name: str = ""
    version: int = 1
    role: str = ""
    watchdog: WatchdogConfig | None = None
    steps: list[StepNode] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
