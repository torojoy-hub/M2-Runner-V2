# -*- coding: utf-8 -*-
"""
Module 2 — 进程绑定 / 配置 / 日志

One game window = one GameSession (pid, hwnd, config, log, memory reader).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable

from .contracts.gateways import MemoryReader


LogFn = Callable[[str], None]


@dataclass
class GameSession:
    """Runtime binding for a single M2 client instance."""

    pid: int
    hwnd: int = 0
    title: str = ""
    role: str = "fighter"  # fighter | logistics | leader
    config: dict[str, Any] = field(default_factory=dict)
    mem: MemoryReader | None = None
    _log_fn: LogFn | None = field(default=None, repr=False)
    _logger: logging.Logger | None = field(default=None, repr=False)

    def bind_memory(self, reader: MemoryReader) -> None:
        self.mem = reader

    def set_log(self, log_fn: LogFn | None = None, logger: logging.Logger | None = None) -> None:
        self._log_fn = log_fn
        self._logger = logger

    def log(self, msg: str) -> None:
        line = f"[V2_CORE][pid={self.pid}] {msg}"
        if self._log_fn:
            self._log_fn(line)
        elif self._logger:
            self._logger.info(line)

    def cfg_get(self, key: str, default: Any = None) -> Any:
        return self.config.get(key, default)

    @property
    def ready(self) -> bool:
        return self.mem is not None and self.pid > 0


def session_from_config(
    pid: int,
    config: dict[str, Any],
    *,
    hwnd: int = 0,
    title: str = "",
    role: str = "fighter",
    log_fn: LogFn | None = None,
) -> GameSession:
    return GameSession(
        pid=int(pid),
        hwnd=int(hwnd),
        title=str(title or ""),
        role=str(role),
        config=dict(config),
        _log_fn=log_fn,
    )
