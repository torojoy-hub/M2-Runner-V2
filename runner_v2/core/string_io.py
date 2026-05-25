# -*- coding: utf-8 -*-
"""Game string decoding helpers."""
from __future__ import annotations

from typing import Any


def monster_name_encoding(cfg: dict | None = None) -> str:
    if cfg:
        enc = str(cfg.get("monster_name_encoding", "") or "").strip()
        if enc:
            return enc
    return "big5"


def read_game_string(mem: Any, ptr: int, max_len: int, encoding: str) -> str:
    if not ptr or max_len <= 0:
        return ""
    raw = mem.read_bytes(int(ptr), int(max_len))
    if not raw:
        return ""
    end = raw.find(b"\x00")
    if end >= 0:
        raw = raw[:end]
    if not raw:
        return ""
    try:
        return raw.decode(encoding, errors="ignore").strip()
    except Exception as exc:
        from ..log_util import log_exception_module

        log_exception_module(
            f"[V2_CORE] decode({encoding})", exc, key=f"str_{encoding}", interval_sec=120.0
        )
        return ""
