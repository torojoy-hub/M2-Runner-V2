"""Re-export root-level dev script entry (deprecated paths)."""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent


def run_tool(script_name: str) -> None:
    target = TOOLS / script_name
    if not target.is_file():
        raise SystemExit(f"Missing tool script: {target}")
    sys.argv[0] = str(target)
    runpy.run_path(str(target), run_name="__main__")
