# -*- coding: utf-8 -*-
"""Pluggable input driver (dry-run v1; real HWND input later)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol, runtime_checkable


@dataclass(frozen=True)
class InputEvent:
    action: str
    detail: str = ""


@runtime_checkable
class InputDriver(Protocol):
    @property
    def dry_run(self) -> bool: ...

    def click(self, x: int, y: int, *, label: str = "") -> None: ...

    def type_text(self, text: str, *, field: str = "") -> None: ...

    def key(self, key_name: str) -> None: ...


class DryRunInputDriver:
    """Records input intents without sending to the OS."""

    def __init__(self, log: Callable[[str], None] | None = None) -> None:
        self._log = log
        self.events: list[InputEvent] = []

    @property
    def dry_run(self) -> bool:
        return True

    def _emit(self, action: str, detail: str = "") -> None:
        ev = InputEvent(action=action, detail=detail)
        self.events.append(ev)
        if self._log:
            self._log(f"[LOGIN_INPUT][DRY] {action}" + (f" {detail}" if detail else ""))

    def click(self, x: int, y: int, *, label: str = "") -> None:
        self._emit("click", f"({x},{y}) label={label or '-'}")

    def type_text(self, text: str, *, field: str = "") -> None:
        if field == "password":
            self._emit("type_text", "field=password len=*")
        else:
            self._emit("type_text", f"field={field or 'text'} len={len(text)}")

    def key(self, key_name: str) -> None:
        self._emit("key", key_name)
