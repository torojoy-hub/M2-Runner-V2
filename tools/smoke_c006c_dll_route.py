# -*- coding: utf-8 -*-
"""C-006C: DLL route must match timer_wrapper_0522 mainline; stale routes fatal."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.core.attack_profile import mainline_dll_route_ok
from runner_v2.process_memory.dll import ProcessMemoryDLL


def test_mainline_route_ok() -> None:
    assert mainline_dll_route_ok("attack=dual_path;direct=pipe_thread;timer=M2_CMD_ATTACK+wrapper")
    assert not mainline_dll_route_ok("attack=pipe_thread_direct_legacy;timer_attack=false")
    assert not mainline_dll_route_ok("")


def test_fatal_on_legacy_route() -> None:
    logs: list[str] = []

    class _Mem(ProcessMemoryDLL):
        def __init__(self):
            self.cfg = {}
            self.log = logs.append
            self.pipe_client = object()
            self._dll_route_ok = None

    mem = _Mem()

    class _Info:
        ok = True
        build_date = "May 26 2026"
        build_time = "09:48:20"
        build_file = "m2_attack_dll.c"
        route = "attack=pipe_thread_direct_legacy;timer_attack=false"

    mem.pipe_client = type("C", (), {"build_info": lambda self: _Info()})()
    ok = mem._log_dll_build_info()
    assert not ok
    assert mem._dll_route_ok is False
    assert any("[V2_FATAL]" in line and "timer wrapper" in line for line in logs)


def test_runner_loop_import() -> None:
    import runner_v2.runner_loop as rl

    assert rl.BusRunnerLoop is not None


def main() -> int:
    test_mainline_route_ok()
    test_fatal_on_legacy_route()
    test_runner_loop_import()
    print("smoke_c006c_dll_route: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
