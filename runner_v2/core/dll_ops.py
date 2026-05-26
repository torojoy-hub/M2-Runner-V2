# -*- coding: utf-8 -*-
"""DLL runtime ops checklist — logs must pass before any DLL-related test is valid."""
from __future__ import annotations

# Ordered checklist (see docs/MEMORY_DLL_CONTRACT.md §0).
DLL_OPS_CHECKLIST = (
    "Run m2_attack_dll/build_and_copy.bat",
    "Fully exit game_m2.exe and start a fresh process",
    "Restart Runner so DLL is injected into the new process",
    "Startup logs: disk mtime/pe + pipe build time/route match this build",
    "Logs must NOT contain WARN already_injected",
)

ALREADY_INJECTED_MARK = "WARN already_injected"
TEST_INVALID_PREFIX = "TEST_INVALID"


def runtime_dll_logs_invalid(log_lines: list[str] | tuple[str, ...]) -> tuple[bool, str]:
    """
    Return (True, reason) when DLL-related runtime evidence is invalid for PASS.

    Any line containing WARN already_injected invalidates the test session.
    """
    for line in log_lines:
        if ALREADY_INJECTED_MARK in line:
            return (
                True,
                "WARN already_injected — in-process DLL may differ from disk; "
                "restart game_m2.exe and reinject before retesting",
            )
    return False, ""


def assert_runtime_dll_logs_valid(log_lines: list[str] | tuple[str, ...]) -> None:
    invalid, reason = runtime_dll_logs_invalid(log_lines)
    if invalid:
        raise AssertionError(f"DLL ops: {reason}")
