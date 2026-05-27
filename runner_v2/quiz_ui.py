# -*- coding: utf-8 -*-
"""Quiz history & P2 progress UI (read-only)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any

from .quiz_runtime_tracker import P2_RUNTIME_READY_STREAK, QuizRuntimeTracker


def build_quiz_panels(parent: ttk.Frame, app: Any) -> None:
    parent.columnconfigure(0, weight=1)
    parent.rowconfigure(3, weight=1)

    r = 0
    ttk.Label(parent, text="\u25B8 答题检测", style="Section.TLabel").grid(
        row=r, column=0, sticky="w", pady=(0, 4)
    )
    r += 1
    ttk.Label(parent, text="检测: DLL anti+38C + pipe quiz_state").grid(row=r, column=0, sticky="w")
    r += 1
    ttk.Label(
        parent,
        text="输入: PostMessage（Tracker 只读，不触发答题）",
        foreground="#006400",
    ).grid(row=r, column=0, sticky="w")
    r += 1
    ttk.Separator(parent, orient="horizontal").grid(row=r, column=0, sticky="ew", pady=8)
    r += 1

    stats = ttk.LabelFrame(parent, text="答题统计追踪", padding=6)
    stats.grid(row=r, column=0, sticky="ew", pady=(0, 6))
    stats.columnconfigure(1, weight=1)
    app._quiz_stat_vars = {
        "total": tk.StringVar(value="0"),
        "success": tk.StringVar(value="0"),
        "fail": tk.StringVar(value="0"),
        "streak": tk.StringVar(value="0"),
        "p2": tk.StringVar(value=f"0/{P2_RUNTIME_READY_STREAK}"),
        "residual": tk.StringVar(value="0"),
        "last": tk.StringVar(value="—"),
        "fail_reason": tk.StringVar(value="—"),
        "ready": tk.StringVar(value="未就绪"),
    }
    rows = [
        ("总触发", "total"),
        ("成功", "success"),
        ("失败", "fail"),
        ("连续成功", "streak"),
        ("P2 进度", "p2"),
        ("残留次数", "residual"),
        ("最近结果", "last"),
        ("最近失败", "fail_reason"),
        ("P2 RUNTIME", "ready"),
    ]
    for i, (label, key) in enumerate(rows):
        ttk.Label(stats, text=f"{label}:").grid(row=i // 2, column=(i % 2) * 2, sticky="w", padx=(0, 4), pady=1)
        ttk.Label(stats, textvariable=app._quiz_stat_vars[key], font=("Segoe UI", 9, "bold")).grid(
            row=i // 2, column=(i % 2) * 2 + 1, sticky="w", padx=(0, 12), pady=1
        )
    r += 1

    hist = ttk.LabelFrame(parent, text="答题历史记录", padding=4)
    hist.grid(row=r, column=0, sticky="nsew")
    hist.columnconfigure(0, weight=1)
    hist.rowconfigure(0, weight=1)

    cols = ("time", "question", "answer", "typed", "submit", "resume", "stale", "dur", "result")
    tree = ttk.Treeview(hist, columns=cols, show="headings", height=12)
    headings = {
        "time": "时间",
        "question": "题目",
        "answer": "答案",
        "typed": "输入",
        "submit": "提交",
        "resume": "恢复",
        "stale": "残留",
        "dur": "耗时",
        "result": "结果",
    }
    widths = {"time": 72, "question": 88, "answer": 48, "typed": 48, "submit": 40, "resume": 40, "stale": 40, "dur": 48, "result": 56}
    for c in cols:
        tree.heading(c, text=headings[c])
        tree.column(c, width=widths.get(c, 60), stretch=(c == "question"))
    tree.grid(row=0, column=0, sticky="nsew")
    sb = ttk.Scrollbar(hist, orient="vertical", command=tree.yview)
    sb.grid(row=0, column=1, sticky="ns")
    tree.configure(yscrollcommand=sb.set)
    app._quiz_history_tree = tree
    app._quiz_ui_row_ids: list[str] = []


def refresh_quiz_panels(app: Any) -> None:
    tracker: QuizRuntimeTracker | None = getattr(app, "quiz_tracker", None)
    if tracker is None:
        return
    stats = tracker.snapshot_stats()
    vars_map = getattr(app, "_quiz_stat_vars", None)
    if vars_map:
        vars_map["total"].set(str(stats.total_triggered))
        vars_map["success"].set(str(stats.success))
        vars_map["fail"].set(str(stats.fail))
        vars_map["streak"].set(str(stats.streak))
        vars_map["p2"].set(f"{stats.p2_progress}/{P2_RUNTIME_READY_STREAK}")
        vars_map["residual"].set(str(stats.residual_count))
        vars_map["last"].set(stats.last_result or "—")
        vars_map["fail_reason"].set(stats.last_fail_reason or "—")
        if stats.p2_runtime_ready:
            vars_map["ready"].set("READY ✓")
        else:
            vars_map["ready"].set(f"需要连续 {P2_RUNTIME_READY_STREAK} 次")

    tree = getattr(app, "_quiz_history_tree", None)
    if tree is None:
        return
    records = tracker.snapshot_records()
    rev = (len(records), records[-1].timestamp if records else 0.0)
    if rev == getattr(app, "_quiz_ui_last_rev", (0, 0.0)):
        return
    app._quiz_ui_last_rev = rev
    for iid in getattr(app, "_quiz_ui_row_ids", []):
        try:
            tree.delete(iid)
        except tk.TclError:
            pass
    app._quiz_ui_row_ids = []
    import time as _time

    for rec in reversed(records):
        ts = _time.strftime("%H:%M:%S", _time.localtime(rec.timestamp))
        iid = tree.insert(
            "",
            "end",
            values=(
                ts,
                rec.question_text,
                rec.expected_answer if rec.expected_answer is not None else "—",
                rec.typed_answer if rec.typed_answer is not None else "—",
                "Y" if rec.submit_ok else "N",
                "Y" if rec.resume_ok else "N",
                "Y" if rec.stale_residue else "N",
                f"{rec.duration_sec:.1f}s",
                rec.result,
            ),
        )
        app._quiz_ui_row_ids.append(iid)
