# -*- coding: utf-8 -*-
"""PathFind portal dump helpers (UI + copy to logs/pathfind)."""
from __future__ import annotations

import os
import re
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Any

_SNM_RE = re.compile(r"snm(\d+)", re.IGNORECASE)
_PORTAL_RE = re.compile(r"^\s*Portal\s*=", re.IGNORECASE)


def _nonempty_pf_dumps(temp: Path, scene_id: int, pid: int) -> list[Path]:
    out: list[Path] = []
    for pattern in (
        f"m2_pf_dump_scene{int(scene_id)}_{int(pid)}_*.txt",
        f"m2_pf_dump_scene{int(scene_id)}_*.txt",
    ):
        for p in temp.glob(pattern):
            try:
                if p.is_file() and p.stat().st_size > 0:
                    out.append(p)
            except OSError:
                continue
    return sorted(out, key=lambda p: p.stat().st_mtime, reverse=True)


def pf_dump_temp_path(scene_id: int, pid: int = 0) -> Path:
    """Latest non-empty DLL dump under %TEMP%."""
    temp = Path(os.environ.get("TEMP", "."))
    if pid > 0:
        matches = _nonempty_pf_dumps(temp, scene_id, pid)
        if matches:
            return matches[0]
    legacy = temp / f"m2_pf_dump_scene{int(scene_id)}.txt"
    if legacy.exists():
        return legacy
    return temp / f"m2_pf_dump_scene{int(scene_id)}.txt"


def wait_for_dump_file(
    scene_id: int,
    pid: int,
    *,
    min_bytes: int = 1,
    timeout_sec: float = 8.0,
    poll_sec: float = 0.15,
) -> Path | None:
    deadline = time.monotonic() + float(timeout_sec)
    while time.monotonic() < deadline:
        path = pf_dump_temp_path(scene_id, pid)
        try:
            if path.exists() and path.stat().st_size >= min_bytes:
                return path
        except OSError:
            pass
        time.sleep(poll_sec)
    return None


def scene_id_from_fingerprint(fp_a4: str, fp_504: str = "") -> int | None:
    for text in (fp_a4 or "", fp_504 or ""):
        m = _SNM_RE.search(text)
        if m:
            return int(m.group(1))
    return None


def count_portal_lines(path: Path) -> int:
    try:
        text = path.read_text(encoding="ascii", errors="replace")
    except (PermissionError, OSError):
        for _ in range(10):
            time.sleep(0.2)
            try:
                text = path.read_text(encoding="ascii", errors="replace")
                break
            except (PermissionError, OSError):
                continue
        else:
            return 0
    return sum(1 for ln in text.splitlines() if _PORTAL_RE.search(ln))


def copy_dump_to_logs(src: Path, logs_dir: Path, scene_id: int) -> Path | None:
    if not src.exists() or src.stat().st_size <= 0:
        return None
    logs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = logs_dir / f"{stamp}_scene{int(scene_id)}_pathfind_portals.txt"

    for attempt in range(25):
        try:
            if dest.exists():
                dest.unlink()
            shutil.copy2(src, dest)
            if dest.stat().st_size > 0:
                return dest
        except (PermissionError, OSError):
            time.sleep(0.2)

    # Fallback: read bytes from temp (game may block copy2 but allow read).
    for attempt in range(15):
        try:
            data = src.read_bytes()
            if not data:
                return None
            dest.write_bytes(data)
            if dest.stat().st_size > 0:
                return dest
        except (PermissionError, OSError):
            time.sleep(0.2)
    return None


def read_preview(path: Path, max_lines: int = 40) -> str:
    for _ in range(15):
        try:
            lines = path.read_text(encoding="ascii", errors="replace").splitlines()
            body = "\n".join(lines[:max_lines])
            if len(lines) > max_lines:
                body += f"\n... ({len(lines) - max_lines} more lines)"
            return body
        except (PermissionError, OSError):
            time.sleep(0.2)
    return "(could not read dump file — still locked by game)"


def format_fingerprint_line(fp: Any) -> str:
    if fp is None or not getattr(fp, "ok", False):
        return "地图指纹: (读取失败 — 请先锁定窗口，再点「连接 DLL」或「刷新地图」)"
    a4 = str(getattr(fp, "fp_a4", "") or "—")
    p504 = str(getattr(fp, "fp_504", "") or "—")
    sid = scene_id_from_fingerprint(a4, p504)
    sid_s = str(sid) if sid is not None else "?"
    return f"地图指纹: {a4} / {p504}  →  scene_id≈{sid_s}"
