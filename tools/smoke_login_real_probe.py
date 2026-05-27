#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Smoke: login P1 real input layer (import + isolation; no game required)."""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGIN_PKG = ROOT / "runner_v2" / "login"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Reuse dry-run smoke from smoke_login_infra
import tools.smoke_login_infra as dry_smoke  # noqa: E402

from runner_v2.login import DryRunInputDriver, HwndInputDriver, HwndWindowProbe, WindowPhase  # noqa: E402
from runner_v2.login.window_probe import classify_title  # noqa: E402

FORBIDDEN_IMPORT_PREFIXES = (
    "runner_v2.combat",
    "runner_v2.quiz",
    "runner_v2.potion",
    "runner_v2.pickup",
    "runner_v2.m2_pipe",
    "runner_v2.pipe_gateway",
    "runner_v2.pipe_writer",
    "runner_v2.process_memory",
    "runner_v2.core_combat",
    "runner_v2.services",
)
FORBIDDEN_MODULE_NAMES = (
    "m2_attack_dll",
    "m2_pipe_client",
    "ProcessMemory",
)


def _fail(msg: str) -> bool:
    print(f"[SMOKE_LOGIN_REAL] FAIL: {msg}", flush=True)
    return False


def _ok(msg: str) -> bool:
    print(f"[SMOKE_LOGIN_REAL] OK: {msg}", flush=True)
    return True


def smoke_dry_run_still_passes() -> bool:
    code = dry_smoke.main()
    if code != 0:
        return _fail(f"smoke_login_infra exited {code}")
    return _ok("dry-run infra smoke still passes")


def smoke_hwnd_driver_importable() -> bool:
    logs: list[str] = []

    def log_fn(line: str) -> None:
        logs.append(line)

    drv = HwndInputDriver(0, log=log_fn)
    if drv.dry_run:
        return _fail("HwndInputDriver must not be dry_run")
    drv.click(10, 20, label="probe")
    drv.type_text("user123", field="username")
    drv.type_text("super_secret_pw", field="password")
    drv.key("enter")

    joined = "\n".join(logs)
    if "super_secret_pw" in joined:
        return _fail("password literal in HwndInputDriver logs")
    if "field=password" in joined and "len=*" not in joined:
        return _fail("password field not redacted in logs")

    probe = HwndWindowProbe(0)
    snap = probe.probe()
    if snap.phase != WindowPhase.NO_GAME:
        return _fail(f"hwnd=0 expected NO_GAME, got {snap.phase}")

    return _ok("HwndInputDriver + HwndWindowProbe import and basic calls")


def smoke_login_pkg_isolation() -> bool:
    offenders: list[str] = []
    for path in sorted(LOGIN_PKG.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        try:
            tree = ast.parse(text, filename=str(path))
        except SyntaxError as exc:
            offenders.append(f"{path.name}: syntax {exc}")
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    mod = alias.name
                    for bad in FORBIDDEN_IMPORT_PREFIXES:
                        if mod == bad or mod.startswith(bad + "."):
                            offenders.append(f"{path.name}: import {mod}")
                    if mod in FORBIDDEN_MODULE_NAMES:
                        offenders.append(f"{path.name}: import {mod}")
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                for bad in FORBIDDEN_IMPORT_PREFIXES:
                    if mod == bad or mod.startswith(bad + "."):
                        offenders.append(f"{path.name}: from {mod}")
                if mod in FORBIDDEN_MODULE_NAMES:
                    offenders.append(f"{path.name}: from {mod}")
    if offenders:
        return _fail("; ".join(offenders[:8]))
    return _ok("login package isolated from main-runner combat/quiz/potion/pickup/DLL modules")


def smoke_title_classifier() -> bool:
    assert classify_title("M2神甲奇兵 Ver.183") == WindowPhase.IN_GAME
    assert classify_title("Login") == WindowPhase.LOGIN_FORM
    assert classify_title("选角") == WindowPhase.CHAR_SELECT
    assert classify_title("Something Random") == WindowPhase.UNKNOWN
    return _ok("title classifier heuristics")


def main() -> int:
    checks = [
        smoke_login_pkg_isolation,
        smoke_hwnd_driver_importable,
        smoke_title_classifier,
        smoke_dry_run_still_passes,
    ]
    failed = 0
    for fn in checks:
        if fn() is not True:
            failed += 1
    if failed:
        return 1
    print("[SMOKE_LOGIN_REAL] all checks passed", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
