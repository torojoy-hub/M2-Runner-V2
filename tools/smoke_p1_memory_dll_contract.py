# -*- coding: utf-8 -*-
"""P1: Memory/DLL contract — config path SSOT, route helpers, no forbidden dll paths."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.config import (
    DEFAULT_CONFIG,
    PRODUCTION_DLL_REL_PATH,
    audit_production_dll_path,
    load_config,
)
from runner_v2.core.attack_profile import ATTACK_PATH_MAINLINE, resolve_attack_path
from runner_v2.core.dll_ops import assert_runtime_dll_logs_valid, runtime_dll_logs_invalid


def test_production_dll_path_default() -> None:
    assert DEFAULT_CONFIG["dll_attack_path"] == PRODUCTION_DLL_REL_PATH
    assert audit_production_dll_path(DEFAULT_CONFIG) == []


def test_production_dll_path_loaded_config() -> None:
    cfg = load_config()
    assert cfg.get("dll_attack_path") == PRODUCTION_DLL_REL_PATH
    assert audit_production_dll_path(cfg) == []


def test_forbidden_dll_path_rejected() -> None:
    bad = dict(DEFAULT_CONFIG)
    bad["dll_attack_path"] = "m2_attack_dll/m2_attack_dll3.dll"
    errs = audit_production_dll_path(bad)
    assert errs
    assert any("forbidden" in e or "must be" in e for e in errs)


def test_attack_path_mainline() -> None:
    assert resolve_attack_path({}) == ATTACK_PATH_MAINLINE
    assert resolve_attack_path({"attack_path": "legacy"}) == ATTACK_PATH_MAINLINE


def test_already_injected_invalidates_pass() -> None:
    bad = [
        "[V2_DLL] file mtime=2026-05-26 path=m2_attack_dll2.dll",
        "[V2_DLL] TEST_INVALID WARN already_injected pid=1234",
    ]
    invalid, reason = runtime_dll_logs_invalid(bad)
    assert invalid
    assert "already_injected" in reason
    try:
        assert_runtime_dll_logs_valid(bad)
        raise AssertionError("expected AssertionError")
    except AssertionError as exc:
        assert "already_injected" in str(exc)


def test_verified_attach_does_not_invalidate() -> None:
    ok = [
        "[V2_DLL] attached existing dll build=May 27 2026 02:39:44 route=attack=timer verified",
    ]
    assert runtime_dll_logs_invalid(ok) == (False, "")
    assert_runtime_dll_logs_valid(ok)


def test_verify_pipe_build_matches_disk() -> None:
    from types import SimpleNamespace

    from runner_v2.core.dll_ops import pe_timestamp_from_dll_path, verify_pipe_build_matches_disk
    from runner_v2.config import resolve_path, PRODUCTION_DLL_REL_PATH

    dll_path = resolve_path(PRODUCTION_DLL_REL_PATH)
    if not dll_path.is_file():
        return
    ts = pe_timestamp_from_dll_path(dll_path)
    assert ts is not None
    import time as _time

    dt = _time.strftime("%b %d %Y", _time.localtime(ts))
    tm = _time.strftime("%H:%M:%S", _time.localtime(ts))
    info = SimpleNamespace(
        ok=True,
        build_date=dt,
        build_time=tm,
        route="attack=dual_path;timer=wrapper",
    )
    ok, reason = verify_pipe_build_matches_disk(info, dll_path, route_ok=True)
    assert ok, reason


def test_clean_logs_ok() -> None:
    ok = ["[V2_DLL] build May 26 2026 route=attack=dual_path;timer=wrapper"]
    assert runtime_dll_logs_invalid(ok) == (False, "")
    assert_runtime_dll_logs_valid(ok)


def main() -> int:
    test_production_dll_path_default()
    test_production_dll_path_loaded_config()
    test_forbidden_dll_path_rejected()
    test_attack_path_mainline()
    test_already_injected_invalidates_pass()
    test_verified_attach_does_not_invalidate()
    test_verify_pipe_build_matches_disk()
    test_clean_logs_ok()
    print("smoke_p1_memory_dll_contract: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
