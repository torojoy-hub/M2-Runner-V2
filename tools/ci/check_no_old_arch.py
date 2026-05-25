from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]

FORBIDDEN_FILES = {
    ROOT / "runner_v2" / "vision.py",
    ROOT / "runner_v2" / "vu.py",
    ROOT / "runner_v2" / "auto_answer.py",
    ROOT / "runner_v2" / "combat.py",
}

FORBIDDEN_IMPORTS = (
    "ultra" + "lytics",
    "c" + "v2",
    "vu" + "x64",
    "runner_v2.vis" + "ion",
    "runner_v2.v" + "u",
    "runner_v2.auto_" + "answer",
)

SCAN_DIRS = (
    ROOT / "runner_v2",
    ROOT / "tools",
)


def main() -> int:
    errors: list[str] = []

    for file_path in sorted(FORBIDDEN_FILES):
        if file_path.exists():
            errors.append(f"forbidden legacy file exists: {file_path.relative_to(ROOT)}")

    for scan_dir in SCAN_DIRS:
        if not scan_dir.exists():
            continue
        for path in scan_dir.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            if path.resolve() == Path(__file__).resolve():
                continue
            lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
            for token in FORBIDDEN_IMPORTS:
                for lineno, line in enumerate(lines, start=1):
                    stripped = line.strip()
                    if not (stripped.startswith("import ") or stripped.startswith("from ")):
                        continue
                    if token in stripped:
                        errors.append(
                            f"forbidden legacy import {token!r} in {path.relative_to(ROOT)}:{lineno}"
                        )

    if errors:
        print("[check_no_old_arch] failed")
        for error in errors:
            print(f"- {error}")
        return 1

    print("[check_no_old_arch] ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
