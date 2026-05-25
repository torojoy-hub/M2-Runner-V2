"""Add project root to sys.path for manual dev scripts under tools/."""
from __future__ import annotations

import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
ROOT = TOOLS_DIR.parent


def ensure_project_root() -> Path:
    for p in (ROOT, TOOLS_DIR):
        s = str(p)
        if s not in sys.path:
            sys.path.insert(0, s)
    return ROOT
