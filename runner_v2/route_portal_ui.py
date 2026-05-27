# -*- coding: utf-8 -*-
"""Route / portal dump tab for Runner V2 UI (REQ-R015)."""
from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from typing import Any

from .config import ROOT
LOGS_PATHFIND = ROOT / "logs" / "pathfind"

from .pathfind_dump_util import (
    copy_dump_to_logs,
    count_portal_lines,
    format_fingerprint_line,
    pf_dump_temp_path,
    read_preview,
    scene_id_from_fingerprint,
    wait_for_dump_file,
)

LOG_TAG = "[V2_ROUTE_UI]"


def build_route_portal_tab(parent: ttk.Frame, app: Any) -> None:
    parent.columnconfigure(0, weight=1)
    parent.rowconfigure(4, weight=1)

    app._route_fp_var = tk.StringVar(value="地图指纹: —")
    app._route_xy_var = tk.StringVar(value="坐标: —")
    app._route_status_var = tk.StringVar(value="步骤: 锁定窗口 → 连接 DLL → 站在目标地图 → 导出")
    app._route_scene_var = tk.StringVar(value="17")
    app._route_last_dump_var = tk.StringVar(value="导出文件: —")

    r = 0
    ttk.Label(parent, text="\u25B8 传送门导出（当前地图）", style="Section.TLabel").grid(
        row=r, column=0, sticky="w", pady=(0, 4)
    )
    r += 1
    ttk.Label(
        parent,
        text="站在要记录的地图里，点一次「导出传送门」。游戏会把本图所有传送门写到文本，无需 CE 量坐标。",
        wraplength=720,
        foreground="#444",
    ).grid(row=r, column=0, sticky="w", pady=(0, 6))
    r += 1

    info = ttk.LabelFrame(parent, text="当前地图", padding=6)
    info.grid(row=r, column=0, sticky="ew", pady=(0, 6))
    info.columnconfigure(0, weight=1)
    ttk.Label(info, textvariable=app._route_fp_var, font=("Consolas", 9)).grid(row=0, column=0, sticky="w")
    ttk.Label(info, textvariable=app._route_xy_var, font=("Consolas", 9)).grid(row=1, column=0, sticky="w", pady=(2, 0))
    ttk.Label(info, textvariable=app._route_status_var, foreground="#006400").grid(row=2, column=0, sticky="w", pady=(4, 0))
    r += 1

    ctrl = ttk.Frame(parent)
    ctrl.grid(row=r, column=0, sticky="ew", pady=(0, 6))
    ttk.Button(ctrl, text="连接 DLL", width=10, command=lambda: connect_route_dll(app)).pack(
        side="left", padx=(0, 6)
    )
    ttk.Button(
        ctrl,
        text="刷新地图",
        width=12,
        command=lambda: refresh_route_map(app, log_event=True),
    ).pack(side="left", padx=(0, 6))
    ttk.Label(ctrl, text="scene_id:").pack(side="left")
    ttk.Entry(ctrl, textvariable=app._route_scene_var, width=6).pack(side="left", padx=4)
    ttk.Button(ctrl, text="从指纹填入", width=10, command=lambda: fill_scene_from_fp(app)).pack(side="left", padx=(0, 8))
    ttk.Button(ctrl, text="导出传送门", width=12, command=lambda: start_portal_dump(app)).pack(side="left", padx=(0, 6))
    ttk.Button(ctrl, text="打开文件夹", width=12, command=open_pathfind_logs).pack(side="left")
    r += 1

    ttk.Label(parent, textvariable=app._route_last_dump_var, font=("Consolas", 8), foreground="#555").grid(
        row=r, column=0, sticky="w", pady=(0, 4)
    )
    r += 1

    prev_frame = ttk.LabelFrame(parent, text="导出预览（前 40 行）", padding=4)
    prev_frame.grid(row=r, column=0, sticky="nsew")
    prev_frame.columnconfigure(0, weight=1)
    prev_frame.rowconfigure(0, weight=1)
    app._route_preview = tk.Text(
        prev_frame,
        height=14,
        wrap="none",
        font=("Consolas", 9),
        bg="#FAFAFA",
        fg="#333",
    )
    app._route_preview.grid(row=0, column=0, sticky="nsew")
    sc = ttk.Scrollbar(prev_frame, command=app._route_preview.yview)
    sc.grid(row=0, column=1, sticky="ns")
    app._route_preview.configure(yscrollcommand=sc.set)


def open_pathfind_logs() -> None:
    LOGS_PATHFIND.mkdir(parents=True, exist_ok=True)
    path = str(LOGS_PATHFIND.resolve())
    if os.name == "nt":
        os.startfile(path)  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", path])


def _route_log(app: Any, msg: str) -> None:
    app.log(f"{LOG_TAG} {msg}")


def _route_log_fail(app: Any, reason: str) -> None:
    _route_log(app, f"portal dump FAIL: {reason}")


def ensure_route_dll_session(app: Any, *, log: bool = False) -> bool:
    """Open game process + inject DLL pipe — does NOT start auto-combat."""
    if not getattr(app, "win", None):
        if log:
            app._route_status_var.set("请先「扫描」并「锁定」游戏窗口")
            _route_log_fail(app, "no locked window")
        return False

    mem = getattr(app, "mem", None)
    if mem is None:
        from .memory import ProcessMemory

        mem = ProcessMemory(app.cfg, app.log)
        pid = int(getattr(app.win, "pid", 0) or 0)
        if not mem.open(pid):
            if log:
                app._route_status_var.set("无法打开游戏进程")
                _route_log_fail(app, f"ProcessMemory.open failed pid={pid}")
            return False
        app.mem = mem
        if log:
            _route_log(app, f"attached process pid={pid} (combat not started)")

    if callable(getattr(mem, "is_dll_pipe_ready", None)) and mem.is_dll_pipe_ready():
        if log:
            app._route_status_var.set("DLL 已连接")
            _route_log(app, "DLL pipe ready")
        return True

    if not bool(app.cfg.get("dll_attack_enabled", True)):
        if log:
            app._route_status_var.set("配置已关闭 dll_attack_enabled")
            _route_log_fail(app, "dll_attack_enabled=false in config")
        return False

    ready = False
    if callable(getattr(mem, "ensure_dll_ready", None)):
        ready = bool(mem.ensure_dll_ready(timeout_sec=8.0))
    if not ready:
        if log:
            app._route_status_var.set("DLL 连接失败 — 重开游戏或管理员运行 Runner")
            _route_log_fail(app, "ensure_dll_ready timeout")
        return False

    if log:
        app._route_status_var.set("DLL 已连接（未启动打怪）")
        _route_log(app, "DLL pipe ready (combat not started)")
    return True


def connect_route_dll(app: Any) -> None:
    ensure_route_dll_session(app, log=True)


def _parse_scene_id(app: Any) -> int | None:
    raw = str(getattr(app, "_route_scene_var", tk.StringVar()).get() or "").strip()
    if not raw.isdigit():
        return None
    return int(raw)


def fill_scene_from_fp(app: Any) -> None:
    if getattr(app, "win", None):
        ensure_route_dll_session(app, log=False)
    fp = _read_fp(app)
    if fp is None:
        app._route_status_var.set("无法读取指纹 — 请先锁定并启动")
        _route_log_fail(app, "read_fingerprint unavailable (not injected?)")
        return
    sid = scene_id_from_fingerprint(str(getattr(fp, "fp_a4", "")), str(getattr(fp, "fp_504", "")))
    if sid is None:
        app._route_status_var.set("指纹里没有 snmXX，请手动填 scene_id")
        _route_log(app, "fill scene_id: no snmXX in fingerprint")
        return
    app._route_scene_var.set(str(sid))
    app._route_status_var.set(f"已从指纹填入 scene_id={sid}")
    _route_log(app, f"fill scene_id OK -> {sid}")


def refresh_route_map(app: Any, *, log_event: bool = False) -> None:
    """Update map/portal labels. Logs only when log_event=True (刷新地图 button)."""
    if getattr(app, "win", None):
        ensure_route_dll_session(app, log=False)
    fp = _read_fp(app, log_errors=log_event)
    app._route_fp_var.set(format_fingerprint_line(fp))
    app._route_xy_var.set(_read_xy(app, log_errors=log_event))
    if fp and getattr(fp, "ok", False):
        sid = scene_id_from_fingerprint(str(getattr(fp, "fp_a4", "")), str(getattr(fp, "fp_504", "")))
        if sid is not None and not str(app._route_scene_var.get() or "").strip().isdigit():
            app._route_scene_var.set(str(sid))
        if log_event:
            _route_log(app, f"refresh_map OK fp_a4={getattr(fp, 'fp_a4', '')!r}")
    elif log_event:
        mem = getattr(app, "mem", None)
        dll_inj = bool(mem and getattr(mem, "dll_injected", False))
        pipe_ok = bool(
            mem
            and callable(getattr(mem, "is_dll_pipe_ready", None))
            and mem.is_dll_pipe_ready()
        )
        detail = ""
        if fp is not None and not getattr(fp, "ok", False):
            detail = " (pipe 返回失败)"
        elif fp is None:
            detail = " (无响应 — DLL 未注入或管道未连)"
        _route_log(
            app,
            f"refresh_map FAIL: dll_injected={dll_inj} pipe_ready={pipe_ok}{detail}",
        )


def _read_fp(app: Any, *, log_errors: bool = False):
    mem = getattr(app, "mem", None)
    if mem is None:
        return None
    read = getattr(mem, "read_fingerprint", None)
    if not callable(read):
        return None
    try:
        return read()
    except Exception as exc:
        if log_errors:
            _route_log(app, f"read_fingerprint error: {exc}")
        return None


def _read_xy(app: Any, *, log_errors: bool = False) -> str:
    mem = getattr(app, "mem", None)
    if mem is None:
        return "坐标: —（未连接）"
    read_xy = getattr(mem, "read_player_xy", None)
    if not callable(read_xy):
        return "坐标: —"
    try:
        got = read_xy()
        if got and len(got) >= 2:
            return f"坐标: ({float(got[0]):.1f}, {float(got[1]):.1f})"
    except Exception as exc:
        if log_errors:
            _route_log(app, f"read_player_xy error: {exc}")
    return "坐标: —"


def start_portal_dump(app: Any) -> None:
    if getattr(app, "_route_dump_busy", False):
        app._route_status_var.set("正在导出，请稍候…")
        return
    if not getattr(app, "win", None):
        app._route_status_var.set("请先「扫描」并「锁定」游戏窗口")
        _route_log_fail(app, "no locked window")
        return
    scene_id = _parse_scene_id(app)
    if scene_id is None:
        app._route_status_var.set("请填写有效的 scene_id（数字）")
        _route_log_fail(app, "invalid scene_id")
        return
    app._route_dump_busy = True
    app._route_status_var.set("导出中…（请勿关游戏）")
    threading.Thread(target=_portal_dump_worker, args=(app, scene_id), daemon=True).start()


def _portal_dump_worker(app: Any, scene_id: int) -> None:
    ok = False
    msg = ""
    preview_path = None
    try:
        if not ensure_route_dll_session(app, log=False):
            msg = "DLL 未连接 — 请先「锁定」并点「连接 DLL」"
            _route_log_fail(app, msg)
            return
        mem = app.mem
        pf_dump = getattr(mem, "pf_dump", None)
        if not callable(pf_dump):
            msg = "当前 DLL 不支持 pf_dump，请重新编译 m2_attack_dll"
            _route_log_fail(app, msg)
            return
        pid = int(getattr(app.win, "pid", 0) or 0)
        _route_log(app, f"pf_dump scene_id={scene_id} pid={pid}")
        if not pf_dump(scene_id):
            diag = Path(os.environ.get("TEMP", ".")) / f"attack_diag_{pid}.log"
            msg = f"pf_dump 失败 — 查看 {diag} 中 PF_DUMP 行"
            _route_log_fail(app, msg)
            return

        src = wait_for_dump_file(scene_id, pid, min_bytes=1, timeout_sec=15.0)
        if src is None:
            diag = Path(os.environ.get("TEMP", ".")) / f"attack_diag_{pid}.log"
            msg = (
                f"未找到非空导出文件 (timeout) — 查 {diag}；"
                f"模式: %TEMP%\\m2_pf_dump_scene{scene_id}_{pid}_*.txt"
            )
            _route_log_fail(app, msg)
            return

        dest = copy_dump_to_logs(src, LOGS_PATHFIND, scene_id)
        if dest is None or not dest.exists() or dest.stat().st_size <= 0:
            msg = f"复制到 logs/pathfind 失败 (src={src})"
            _route_log_fail(app, msg)
            return

        portals = count_portal_lines(dest)
        preview_path = dest
        ok = True
        msg = f"完成: {dest} ({dest.stat().st_size} bytes, Portal行={portals})"
        _route_log(app, f"portal dump OK -> {dest} ({dest.stat().st_size} bytes, portals={portals})")
        if portals == 0:
            _route_log(app, "WARN: dump has 0 Portal= lines — wrong scene_id or empty map data")
    except Exception as exc:
        msg = f"导出异常: {exc}"
        _route_log_fail(app, str(exc))
    finally:

        def _finish() -> None:
            app._route_dump_busy = False
            app._route_status_var.set(msg if msg else ("完成" if ok else "导出失败"))
            if ok and preview_path:
                app._route_last_dump_var.set(f"导出文件: {preview_path}")
                app._route_preview.delete("1.0", "end")
                app._route_preview.insert("1.0", read_preview(preview_path))
            refresh_route_map(app, log_event=False)

        app.root.after(0, _finish)
