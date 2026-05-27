#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
R-010 P1 live proof collector — pipe QUIZ_STATE / READ_QUIZ_CAPTURE + RPM anti+0x38C.

Does not modify Runner runtime. Writes:
  reverse/evidence/quiz_true_active_live_proof.md

Usage:
  python tools/r010_quiz_live_proof.py
  python tools/r010_quiz_live_proof.py --pid 12345 --wait-min 30
  python tools/r010_quiz_live_proof.py --pid 12345 --out reverse/evidence/quiz_true_active_live_proof.md
"""
from __future__ import annotations

import argparse
import ctypes
import json
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

try:
    from tools._dev_bootstrap import ensure_project_root
except ImportError:
    from _dev_bootstrap import ensure_project_root

ROOT = ensure_project_root()

from runner_v2.m2_pipe_client import (  # noqa: E402
    M2PipeClient,
    STATUS_NO_QUIZ,
    STATUS_OK,
)

k32 = ctypes.windll.kernel32
PROCESS_VM_READ = 0x0010
PAGE_R = 0x0010


@dataclass
class Sample:
    t: float
    rel_ms: float
    event: str
    pipe_status: int | None = None
    active: bool = False
    countdown: int = 0
    a2: int = 0
    a3: int = 0
    op: int = 0
    anti_ptr: int = 0
    capture_ok: bool = False
    mem_38c: int = -1
    mem_anti: int = 0
    note: str = ""


@dataclass
class LiveProofReport:
    session_start: str = ""
    pid: int = 0
    dll_route: str = ""
    quiz_hook_in_route: bool = False
    pipe_connected: bool = False
    popup_detected: bool = False
    popup_t: float = 0.0
    capture_within_1s: bool = False
    capture_first_ms: float = -1.0
    capture_a2: int = 0
    capture_a3: int = 0
    capture_op: int = 0
    post_close_no_quiz: bool = False
    post_close_38c_zero: bool = False
    post_close_anti_ptr_pipe: int = -1
    post_close_mem_anti: int = 0
    post_close_polls_no_quiz: bool = False
    post_close_poll_count: int = 0
    residual_mem_anti_ok: bool = False
    runner_pause_after_close: bool | None = None
    runner_log_scanned: bool = False
    residual_anti_with_no_quiz: bool = False
    verdict: str = "NOT_READY"
    samples: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def find_game_pid() -> int:
    import subprocess

    out = subprocess.check_output(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "(Get-Process -Name game_m2 -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Id)",
        ],
        text=True,
    ).strip()
    return int(out) if out.isdigit() else 0


def scan_runner_log_pause(log_path: Path, since_epoch: float) -> tuple[bool, list[str]]:
    """Return (pause_observed, matching_lines) for quiz pause after since_epoch."""
    if not log_path.is_file():
        return False, []
    hits: list[str] = []
    try:
        text = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False, []
    markers = ("pause dialog=quiz", "PAUSED_QUIZ", "[V2_QUIZ_SVC] paused")
    for line in text.splitlines():
        if not any(m in line for m in markers):
            continue
        # crude: include lines from session (log may lack epoch; take tail after session start file mtime)
        hits.append(line.strip())
    # If log was modified during session, check last 80 lines only
    tail = text.splitlines()[-80:]
    pause = any(any(m in ln for m in markers) for ln in tail)
    return pause, [ln.strip() for ln in tail if any(m in ln for m in markers)][-5:]


def open_process(pid: int):
    h = k32.OpenProcess(PROCESS_VM_READ, False, pid)
    if not h:
        raise OSError(f"OpenProcess failed pid={pid}")
    return h


def read_u32(h, addr: int) -> int | None:
    if not addr:
        return None
    buf = ctypes.c_uint32(0)
    n = ctypes.c_size_t(0)
    ok = k32.ReadProcessMemory(
        h,
        ctypes.c_void_p(addr),
        ctypes.byref(buf),
        4,
        ctypes.byref(n),
    )
    if not ok or n.value != 4:
        return None
    return int(buf.value)


def resolve_anti_rpm(h, pid: int) -> tuple[int, int]:
    """Return (anti_ptr, mem_38c). module base assumed 0x400000."""
    mods = _enum_module_base(pid, "game_m2.exe")
    if not mods:
        return 0, -1
    base = mods
    stage = read_u32(h, base + 0xE3DEB4)
    if not stage:
        return 0, -1
    stage = read_u32(h, stage)
    if not stage:
        return 0, -1
    gameui = read_u32(h, stage + 0x34)
    if not gameui:
        return 0, -1
    anti = read_u32(h, gameui + 0x478)
    if not anti:
        return 0, -1
    cd = read_u32(h, anti + 0x38C)
    return int(anti), int(cd) if cd is not None else -1


def _enum_module_base(pid: int, name: str) -> int:
    import subprocess

    ps = (
        f"$p=Get-Process -Id {pid}; "
        f"$m=$p.Modules | Where-Object {{ $_.ModuleName -eq '{name}' }} | Select-Object -First 1; "
        f"if ($m) {{ [uint64]$m.BaseAddress.ToInt64() }}"
    )
    out = subprocess.check_output(
        ["powershell", "-NoProfile", "-Command", ps],
        text=True,
    ).strip()
    return int(out) if out.isdigit() else 0


def run_session(pid: int, wait_min: float, poll_ms: float, log=print) -> LiveProofReport:
    rep = LiveProofReport(session_start=datetime.now().isoformat(timespec="seconds"), pid=pid)
    t0 = time.time()
    log_path = ROOT / "logs" / "runner_v2.log"
    log_mtime_before = log_path.stat().st_mtime if log_path.is_file() else 0.0
    h = open_process(pid)

    pipe = M2PipeClient(pid, log=lambda m: None)
    if not pipe.ping():
        rep.notes.append("Pipe ping failed — is m2_attack_dll injected?")
        k32.CloseHandle(h)
        rep.verdict = "NOT_READY"
        return rep
    rep.pipe_connected = True

    bi = pipe.build_info()
    if bi.ok:
        rep.dll_route = bi.route
        rep.quiz_hook_in_route = "quiz_hook=true" in (bi.route or "").lower()
        if not rep.quiz_hook_in_route:
            rep.notes.append(
                "DLL route has quiz_hook=false — READ_QUIZ_CAPTURE will not fire unless hook enabled in DLL build."
            )
    else:
        rep.notes.append("BUILD_INFO unavailable (old DLL?)")

    def sample(event: str, rel: float = 0.0, **kw) -> Sample:
        mem_anti, mem_38c = resolve_anti_rpm(h, pid)
        s = Sample(t=time.time(), rel_ms=rel, event=event, mem_anti=mem_anti, mem_38c=mem_38c, **kw)
        rep.samples.append(asdict(s))
        log(
            f"[{event}] rel={rel:.0f}ms cd={s.countdown} a2={s.a2} op={s.op} "
            f"cap={s.capture_ok} mem38c={mem_38c} pipe_status={s.pipe_status} anti={s.anti_ptr:#x}"
        )
        return s

    sample("session_start", 0, note="baseline")

    prev_cd = 0
    popup_t = 0.0
    in_popup = False
    post_close_checked = False
    deadline = time.time() + wait_min * 60.0

    log(f"Monitoring pid={pid} for up to {wait_min:.0f} min (poll {poll_ms}ms)...")

    try:
        while time.time() < deadline:
            now = time.time()
            rel = (now - t0) * 1000.0

            qs = pipe.quiz_state()
            if qs is None:
                time.sleep(poll_ms / 1000.0)
                continue

            cd = int(qs.countdown or 0)
            active = bool(qs.active and cd > 0)
            pipe_st = STATUS_OK if active else STATUS_NO_QUIZ

            # Popup edge: cd 0 -> >0
            if not in_popup and prev_cd == 0 and cd > 0:
                in_popup = True
                popup_t = now
                rep.popup_detected = True
                rep.popup_t = popup_t
                sample(
                    "popup",
                    rel,
                    pipe_status=pipe_st,
                    active=True,
                    countdown=cd,
                    a2=int(qs.a2 or 0),
                    a3=int(qs.a3 or 0),
                    op=int(qs.op or 0),
                    anti_ptr=int(qs.anti_ptr or 0),
                    note="38C rose",
                )

                # 1s capture burst
                capture_deadline = now + 1.0
                first_cap_ms = -1.0
                while time.time() < capture_deadline:
                    cap = pipe.read_quiz_capture()
                    cap_rel = (time.time() - popup_t) * 1000.0
                    cap_ok = bool(cap.ok and cap.a2 > 0 and cap.op > 0)
                    sample(
                        "capture_poll",
                        cap_rel,
                        pipe_status=STATUS_OK if cap.ok else STATUS_NO_QUIZ,
                        active=True,
                        countdown=cd,
                        a2=int(cap.a2 or 0),
                        a3=int(cap.a3 or 0),
                        op=int(cap.op or 0),
                        capture_ok=cap_ok,
                        anti_ptr=int(qs.anti_ptr or 0),
                    )
                    if cap_ok and first_cap_ms < 0:
                        first_cap_ms = cap_rel
                        rep.capture_within_1s = True
                        rep.capture_first_ms = first_cap_ms
                        rep.capture_a2 = int(cap.a2)
                        rep.capture_a3 = int(cap.a3)
                        rep.capture_op = int(cap.op)
                        break
                    time.sleep(0.05)

                if first_cap_ms < 0:
                    rep.notes.append("No valid READ_QUIZ_CAPTURE within 1s of popup.")

            # Close edge: cd -> 0 after popup
            if in_popup and cd == 0:
                in_popup = False
                post_close_checked = True
                qs2 = pipe.quiz_state()
                mem_anti, mem_38c = resolve_anti_rpm(h, pid)
                st2 = STATUS_NO_QUIZ if qs2 and not (qs2.active and qs2.countdown > 0) else STATUS_OK
                rep.post_close_no_quiz = st2 == STATUS_NO_QUIZ
                rep.post_close_38c_zero = mem_38c == 0
                rep.post_close_anti_ptr_pipe = int(qs2.anti_ptr or 0) if qs2 else -1
                rep.post_close_mem_anti = int(mem_anti or 0)
                rep.residual_mem_anti_ok = bool(
                    rep.post_close_no_quiz and rep.post_close_38c_zero and mem_anti
                )
                if mem_anti and mem_38c == 0 and (qs2 and int(qs2.anti_ptr or 0) != 0):
                    rep.residual_anti_with_no_quiz = True
                sample(
                    "post_close",
                    rel,
                    pipe_status=st2,
                    active=False,
                    countdown=0,
                    a2=int(qs2.a2 or 0) if qs2 else 0,
                    a3=int(qs2.a3 or 0) if qs2 else 0,
                    op=int(qs2.op or 0) if qs2 else 0,
                    anti_ptr=int(qs2.anti_ptr or 0) if qs2 else 0,
                    note="after close",
                )
                # Next polls: confirm NO_QUIZ stable (acceptance #2)
                ok_polls = 0
                for i in range(3):
                    time.sleep(0.35)
                    qs_n = pipe.quiz_state()
                    ma, m38 = resolve_anti_rpm(h, pid)
                    no_q = qs_n and not (qs_n.active and (qs_n.countdown or 0) > 0)
                    sample(
                        f"post_close_poll_{i+1}",
                        (time.time() - t0) * 1000.0,
                        pipe_status=STATUS_NO_QUIZ if no_q else STATUS_OK,
                        active=bool(qs_n and qs_n.active),
                        countdown=int(qs_n.countdown or 0) if qs_n else 0,
                        anti_ptr=int(qs_n.anti_ptr or 0) if qs_n else 0,
                        mem_38c=m38,
                        mem_anti=ma,
                        note="post-close stability",
                    )
                    if no_q and m38 == 0:
                        ok_polls += 1
                rep.post_close_poll_count = 3
                rep.post_close_polls_no_quiz = ok_polls == 3
                if not rep.post_close_polls_no_quiz:
                    rep.notes.append(
                        f"Post-close stability: {ok_polls}/3 polls were NO_QUIZ with 38C==0."
                    )
                log("Post-close sample recorded — ending session.")
                break

            prev_cd = cd
            time.sleep(poll_ms / 1000.0)

    finally:
        k32.CloseHandle(h)
        pipe.close()
        if log_path.is_file() and log_path.stat().st_mtime >= log_mtime_before:
            rep.runner_log_scanned = True
            pause, hits = scan_runner_log_pause(log_path, t0)
            rep.runner_pause_after_close = pause
            if pause and hits:
                rep.notes.append(f"Runner log pause lines (tail): {hits}")
            elif rep.post_close_no_quiz and rep.residual_mem_anti_ok and not pause:
                rep.notes.append(
                    "Runner log: no quiz pause markers in tail — residual mem anti OK for item 4."
                )
        elif post_close_checked:
            rep.notes.append(
                "Runner log not updated — item 4 (no pause on residual) needs manual log check if Runner was running."
            )

    if not rep.popup_detected:
        rep.notes.append(f"No quiz popup within {wait_min:.0f} min monitoring window.")

    rep.verdict = _verdict(rep)
    return rep


def _verdict(rep: LiveProofReport) -> str:
    if not rep.pipe_connected or not rep.popup_detected:
        return "NOT_READY"
    if rep.capture_within_1s and rep.post_close_no_quiz and rep.post_close_38c_zero:
        return "READY"
    if rep.post_close_no_quiz and rep.post_close_38c_zero:
        return "PARTIAL"
    return "NOT_READY"


def write_report(rep: LiveProofReport, out_path: Path) -> None:
    lines = [
        "# Quiz True-Active Live Proof (R-010 P1)",
        "",
        f"**Verdict:** `{rep.verdict}`",
        f"**Session:** {rep.session_start}",
        f"**PID:** {rep.pid}",
        "",
        "## Preconditions",
        "",
        f"| Check | Result |",
        f"|-------|--------|",
        f"| Pipe connected | {rep.pipe_connected} |",
        f"| DLL route | `{rep.dll_route}` |",
        f"| quiz_hook in route | {rep.quiz_hook_in_route} |",
        "",
        "## Acceptance",
        "",
        f"| Criterion | Pass | Detail |",
        f"|-----------|------|--------|",
        f"| Popup detected | {rep.popup_detected} | t={rep.popup_t:.3f} |",
        f"| Capture ≤1s (a2>0, op>0) | {rep.capture_within_1s} | first_ms={rep.capture_first_ms:.1f} a2={rep.capture_a2} a3={rep.capture_a3} op={rep.capture_op} |",
        f"| Post-close NO_QUIZ | {rep.post_close_no_quiz} | pipe anti_ptr={rep.post_close_anti_ptr_pipe} |",
        f"| Post-close mem 38C==0 | {rep.post_close_38c_zero} | mem_anti={rep.post_close_mem_anti:#x} |",
        f"| Post-close 3× poll NO_QUIZ stable | {rep.post_close_polls_no_quiz} | |",
        f"| Residual mem anti while NO_QUIZ (OK) | {rep.residual_mem_anti_ok} | object persists; gate is 38C not anti |",
        f"| Runner pause after close (log) | {rep.runner_pause_after_close} | scanned={rep.runner_log_scanned} |",
        f"| Pipe anti_ptr residual at close | {rep.residual_anti_with_no_quiz} | pipe should force 0 on NO_QUIZ |",
        "",
        "## Notes",
        "",
    ]
    for n in rep.notes:
        lines.append(f"- {n}")
    lines.extend(["", "## Sample log (JSON)", "", "```json", json.dumps(rep.samples, indent=2), "```", ""])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="R-010 quiz live proof collector")
    ap.add_argument("--pid", type=int, default=0)
    ap.add_argument("--wait-min", type=float, default=25.0, help="Max minutes to wait for quiz")
    ap.add_argument("--poll-ms", type=float, default=150.0)
    ap.add_argument(
        "--out",
        type=Path,
        default=ROOT / "reverse" / "evidence" / "quiz_true_active_live_proof.md",
    )
    args = ap.parse_args()
    log = print

    pid = int(args.pid or 0)
    if pid <= 0:
        pid = find_game_pid()
    if pid <= 0:
        rep = LiveProofReport(
            session_start=datetime.now().isoformat(timespec="seconds"),
            verdict="NOT_READY",
            notes=["game_m2.exe not running — start game + inject DLL, then re-run this tool."],
        )
        write_report(rep, args.out)
        log(f"No game process. Wrote {args.out}")
        return 2

    rep = run_session(pid, args.wait_min, args.poll_ms, log=log)
    write_report(rep, args.out)
    log(f"Verdict: {rep.verdict} → {args.out}")
    return 0 if rep.verdict == "READY" else 1


if __name__ == "__main__":
    sys.exit(main())
