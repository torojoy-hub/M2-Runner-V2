from __future__ import annotations

import importlib
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


MODULES = (
    "runner_v2.memory",
    "runner_v2.m2_pipe_client",
    "runner_v2.potion",
    "runner_v2.runner_loop",
)


def main() -> int:
    failed: list[str] = []
    for module_name in MODULES:
        try:
            importlib.import_module(module_name)
            print(f"[smoke_import] ok {module_name}")
        except Exception as exc:
            failed.append(f"{module_name}: {exc}")

    if failed:
        print("[smoke_import] failed")
        for item in failed:
            print(f"- {item}")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
