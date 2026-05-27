#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Smoke: login infra — account load, FSM to DONE, no password in logs."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.login import (  # noqa: E402
    DryRunInputDriver,
    LoginService,
    LoginState,
    WindowPhase,
    load_accounts,
)
from runner_v2.login.account_store import Account, AccountStoreError  # noqa: E402
from runner_v2.login.window_probe import ScriptedWindowProbe  # noqa: E402

EXAMPLE = ROOT / "configs" / "accounts.example.yaml"


def _fail(msg: str) -> int:
    print(f"[SMOKE_LOGIN] FAIL: {msg}", flush=True)
    return 1


def _ok(msg: str) -> None:
    print(f"[SMOKE_LOGIN] OK: {msg}", flush=True)


def smoke_example_rejects_placeholder() -> bool:
    try:
        load_accounts(EXAMPLE)
    except AccountStoreError:
        _ok("accounts.example.yaml rejects placeholder password")
        return True
    return _fail("accounts.example.yaml must not load with REPLACE_ME password")


def smoke_load_valid_accounts() -> bool:
    yaml_text = """
version: 1
accounts:
  - id: test_a
    label: smoke
    username: smoke_user
    password: smoke_secret_value_xyz
    server: s1
    character_slot: 2
"""
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8") as f:
        f.write(yaml_text)
        path = Path(f.name)
    try:
        accounts = load_accounts(path)
    finally:
        path.unlink(missing_ok=True)
    if len(accounts) != 1:
        return _fail(f"expected 1 account, got {len(accounts)}")
    acc = accounts[0]
    if acc.username != "smoke_user":
        return _fail("username mismatch")
    if "smoke_secret" in repr(acc):
        return _fail("password leaked in Account repr")
    _ok("load_accounts reads valid temp yaml")
    return True


def smoke_fsm_to_done() -> bool:
    secret = "smoke_secret_value_xyz"
    acc = Account(
        id="smoke",
        username="smoke_user",
        password=secret,
        character_slot=1,
    )
    logs: list[str] = []

    def log_fn(line: str) -> None:
        logs.append(line)

    probe = ScriptedWindowProbe(
        [
            WindowPhase.NO_GAME,
            WindowPhase.LAUNCHER,
            WindowPhase.LOGIN_FORM,
            WindowPhase.LOGIN_FORM,
            WindowPhase.LOGGING_IN,
            WindowPhase.CHAR_SELECT,
            WindowPhase.IN_GAME,
            WindowPhase.IN_GAME,
        ]
    )
    driver = DryRunInputDriver(log=log_fn)
    svc = LoginService(acc, driver, probe, log_fn)

    for _ in range(32):
        if svc.state in (LoginState.DONE, LoginState.FAILED):
            break
        svc.tick()

    if svc.state != LoginState.DONE:
        return _fail(f"expected DONE, got {svc.state.value} err={svc.last_error}")

    joined = "\n".join(logs)
    if secret in joined:
        return _fail("password appeared in login logs")
    if "smoke_secret_value_xyz" in joined:
        return _fail("password literal in logs")
    for line in logs:
        if "password=" in line.lower() and "***" not in line and "len=*" not in line:
            return _fail(f"unsafe password log line: {line}")

    if not driver.events:
        return _fail("dry-run driver recorded no events")
    _ok(f"FSM reached DONE in {svc._ticks} ticks, events={len(driver.events)}")
    return True


def main() -> int:
    checks = [
        smoke_example_rejects_placeholder,
        smoke_load_valid_accounts,
        smoke_fsm_to_done,
    ]
    failed = 0
    for fn in checks:
        result = fn()
        if result is not True:
            failed += 1
    if failed:
        return 1
    print("[SMOKE_LOGIN] all checks passed", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
