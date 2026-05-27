# -*- coding: utf-8 -*-
"""DLL runtime ops checklist — logs must pass before any DLL-related test is valid."""
from __future__ import annotations

import struct
from datetime import datetime
from pathlib import Path
from typing import Any

# Ordered checklist (see docs/MEMORY_DLL_CONTRACT.md §0).
DLL_OPS_CHECKLIST = (
    "Run m2_attack_dll/build_and_copy.bat",
    "Fully exit game_m2.exe and start a fresh process",
    "Restart Runner so DLL is injected into the new process",
    "Startup logs: disk mtime/pe + pipe build time/route match this build",
    "Logs must NOT contain TEST_INVALID WARN already_injected",
)

ALREADY_INJECTED_MARK = "WARN already_injected"
TEST_INVALID_PREFIX = "TEST_INVALID"
VERIFIED_ATTACH_MARK = "attached existing dll"


def pe_timestamp_from_dll_path(dll_path: Path) -> int | None:
    try:
        with dll_path.open("rb") as f:
            head = f.read(0x1000)
        if len(head) < 0x40:
            return None
        pe_off = struct.unpack_from("<I", head, 0x3C)[0]
        if pe_off + 12 > len(head):
            return None
        return int(struct.unpack_from("<I", head, pe_off + 8)[0])
    except OSError:
        return None


def parse_build_info_datetime(date_s: str, time_s: str) -> int | None:
    date_s = str(date_s or "").strip()
    time_s = str(time_s or "").strip()
    if not date_s or not time_s:
        return None
    for fmt in ("%b %d %Y %H:%M:%S", "%b  %d %Y %H:%M:%S"):
        try:
            return int(datetime.strptime(f"{date_s} {time_s}", fmt).timestamp())
        except ValueError:
            continue
    return None


def verify_pipe_build_matches_disk(
    info: Any,
    dll_path: Path,
    *,
    route_ok: bool,
) -> tuple[bool, str]:
    """True when in-process build_info matches on-disk DLL PE stamp and route."""
    if info is None or not getattr(info, "ok", False):
        return False, "build_info_unsupported"
    if not route_ok:
        route = getattr(info, "route", None) or "?"
        return False, f"route_mismatch:{route}"
    if not dll_path.is_file():
        return False, "disk_dll_missing"
    ts_disk = pe_timestamp_from_dll_path(dll_path)
    ts_pipe = parse_build_info_datetime(
        str(getattr(info, "build_date", "") or ""),
        str(getattr(info, "build_time", "") or ""),
    )
    if ts_disk is None:
        return False, "disk_pe_read_failed"
    if ts_pipe is None:
        return False, "build_time_parse_failed"
    if abs(int(ts_pipe) - int(ts_disk)) > 120:
        return (
            False,
            f"build_time_mismatch pipe={getattr(info, 'build_date', '?')} "
            f"{getattr(info, 'build_time', '?')} disk_pe_ts={ts_disk}",
        )
    return True, "verified"


def runtime_dll_logs_invalid(log_lines: list[str] | tuple[str, ...]) -> tuple[bool, str]:
    """
    Return (True, reason) when DLL-related runtime evidence is invalid for PASS.

    TEST_INVALID WARN already_injected invalidates the session.
    attached existing dll ... verified does NOT.
    """
    for line in log_lines:
        if TEST_INVALID_PREFIX in line and ALREADY_INJECTED_MARK in line:
            return (
                True,
                "TEST_INVALID WARN already_injected — in-process DLL differs from disk; "
                "restart game_m2.exe and reinject before retesting",
            )
    return False, ""


def assert_runtime_dll_logs_valid(log_lines: list[str] | tuple[str, ...]) -> None:
    invalid, reason = runtime_dll_logs_invalid(log_lines)
    if invalid:
        raise AssertionError(f"DLL ops: {reason}")
