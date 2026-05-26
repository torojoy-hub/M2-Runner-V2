# -*- coding: utf-8 -*-
"""Merge test_A patch into configs/runner_v2_config.json (backs up first)."""
from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / "configs" / "runner_v2_config.json"
PATCH = ROOT / "configs" / "test_A_quiz_attack.patch.json"


def main() -> int:
    if not CFG.is_file():
        print(f"missing config: {CFG}", file=sys.stderr)
        return 1
    if not PATCH.is_file():
        print(f"missing patch: {PATCH}", file=sys.stderr)
        return 1

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = CFG.with_name(f"runner_v2_config.json.bak_test_A_{stamp}")
    shutil.copy2(CFG, backup)
    print(f"backup: {backup}")

    cfg = json.loads(CFG.read_text(encoding="utf-8"))
    patch = json.loads(PATCH.read_text(encoding="utf-8"))
    for k, v in patch.items():
        if k.startswith("_"):
            continue
        cfg[k] = v

    CFG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"merged {len([k for k in patch if not k.startswith('_')])} keys into {CFG}")
    print("keys:", ", ".join(k for k in patch if not k.startswith("_")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
