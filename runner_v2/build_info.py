# -*- coding: utf-8 -*-
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class BuildInfo:
    version: str
    build_time: str


def _root() -> Path:
    return Path(__file__).resolve().parents[1]


def read_build_info() -> BuildInfo:
    path = _root() / "version.json"
    version = "unknown"
    build_time = ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        version = str(data.get("version") or "unknown")
        build_time = str(data.get("build_time") or "").strip()
    except Exception:
        pass

    if not build_time:
        try:
            build_time = datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            build_time = "unknown"
    return BuildInfo(version=version, build_time=build_time)


def build_label() -> str:
    info = read_build_info()
    return f"V{info.version}  Build {info.build_time}"
