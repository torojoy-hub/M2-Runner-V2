#!/usr/bin/env python3
"""Copy root *.csv into MEMORY_REBUILD_PACK/tables/ (snapshot only)."""
from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DST = ROOT / "MEMORY_REBUILD_PACK" / "tables"


def main() -> int:
    DST.mkdir(parents=True, exist_ok=True)
    n = 0
    for src in sorted(ROOT.glob("*.csv")):
        if src.is_file():
            shutil.copy2(src, DST / src.name)
            n += 1
            print(f"  {src.name}")
    print(f"[sync_csv_pack] copied {n} files -> {DST}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
