# -*- coding: utf-8 -*-
import json
from pathlib import Path


def _package_version() -> str:
    try:
        data = json.loads((Path(__file__).resolve().parents[1] / "version.json").read_text(encoding="utf-8"))
        return str(data.get("version", "unknown"))
    except Exception as exc:
        from .log_util import log_exception_module

        log_exception_module("[V2] version.json", exc, key="version_json")
        return "unknown"


__version__ = _package_version()
