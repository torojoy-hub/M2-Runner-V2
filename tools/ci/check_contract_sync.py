from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs" / "runner_v2_config.json"

UNSAFE_DEFAULT_FALSE = (
    "vu_enabled",
    "external_attack_enabled",
    "external_attack_visual_required",
    "remote_attack_enabled",
    "remote_attack_danger_ack",
)


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        return {}
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def main() -> int:
    errors: list[str] = []
    cfg = load_config()

    for key in UNSAFE_DEFAULT_FALSE:
        if cfg.get(key) is True:
            errors.append(f"{key} must default to false")

    if errors:
        print("[check_contract_sync] failed")
        for error in errors:
            print(f"- {error}")
        return 1

    print("[check_contract_sync] ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
