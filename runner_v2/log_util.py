# -*- coding: utf-8 -*-
"""Logging helpers for boundary exception handling."""
from __future__ import annotations

import logging
import traceback
from typing import Callable

_RUNNER_LOGGER = logging.getLogger("runner_v2")
_MODULE_EXC_STATE: dict = {}


def module_log(msg: str) -> None:
    """Fallback when no UI log callback (core/helpers)."""
    _RUNNER_LOGGER.warning(msg)


def log_exception_module(
    prefix: str,
    exc: BaseException,
    *,
    key: str | None = None,
    interval_sec: float = 30.0,
) -> None:
    if key:
        log_exception_throttled(
            module_log, prefix, exc, _MODULE_EXC_STATE, key, interval_sec=interval_sec
        )
    else:
        log_exception(module_log, prefix, exc)


def log_exception(log: Callable[[str], None], prefix: str, exc: BaseException) -> None:
    log(f"{prefix}: {exc}")
    tb = traceback.format_exc()
    if tb and tb.strip() != "NoneType: None":
        for line in tb.strip().splitlines()[-4:]:
            log(f"{prefix}: {line}")


def log_exception_throttled(
    log: Callable[[str], None],
    prefix: str,
    exc: BaseException,
    state: dict,
    key: str,
    *,
    interval_sec: float = 30.0,
) -> None:
    """Log at most once per key per interval (hot paths like player xy fallback)."""
    import time

    now = time.time()
    last = float(state.get(key, 0.0) or 0.0)
    if now - last < interval_sec:
        return
    state[key] = now
    log_exception(log, prefix, exc)
