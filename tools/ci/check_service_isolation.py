"""CI: Check service isolation — services must not directly import each other.

Owner: trae-AUTO
Task: T-002 Workflow Guardrails
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Services that should be isolated from each other
ISOLATED_SERVICES = {
    "potion_manager",
    "pickup_helper",
    "supply",
    "trade_manager",
    "route_manager",
    "team_manager",
}

# Allowed imports for each service (public interfaces only)
ALLOWED_IMPORTS = {
    "potion_manager": {"event_bus", "pipe_writer", "pipe_gateway", "config", "log_util"},
    "pickup_helper": {"event_bus", "pipe_writer", "pipe_gateway", "config", "log_util"},
    "supply": {"event_bus", "pipe_writer", "pipe_gateway", "config", "log_util", "navigation", "item_table"},
    "trade_manager": {"event_bus", "pipe_writer", "pipe_gateway", "config", "log_util", "item_table"},
    "route_manager": {"event_bus", "config", "log_util"},
    "team_manager": {"event_bus", "pipe_writer", "pipe_gateway", "config", "log_util"},
}

SCAN_DIR = ROOT / "runner_v2"


def _service_name(path: Path) -> str | None:
    """Extract service name from file path."""
    name = path.stem
    if name in ISOLATED_SERVICES:
        return name
    if name.startswith("_"):
        return None
    return None


def _check_imports(path: Path, service: str) -> list[str]:
    """Check that service only imports allowed modules."""
    errors = []
    allowed = ALLOWED_IMPORTS.get(service, set())
    text = path.read_text(encoding="utf-8", errors="ignore")
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not (stripped.startswith("import ") or stripped.startswith("from ")):
            continue
        # Extract module name
        if stripped.startswith("from "):
            # from X import Y
            parts = stripped.split()
            if len(parts) >= 2:
                module = parts[1].split(".")[0]
            else:
                continue
        else:
            # import X
            parts = stripped.split()
            if len(parts) >= 2:
                module = parts[1].split(".")[0]
            else:
                continue
        # Check if importing another isolated service directly
        if module in ISOLATED_SERVICES and module != service:
            errors.append(
                f"service {service} directly imports isolated service {module} "
                f"in {path.relative_to(ROOT)}:{lineno}"
            )
        # Check if importing non-allowed module (optional strict mode)
        # Currently only warn on cross-service imports
    return errors


def main() -> int:
    errors: list[str] = []

    if not SCAN_DIR.exists():
        print("[check_service_isolation] ok (no runner_v2)")
        return 0

    for path in SCAN_DIR.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        if path.resolve() == Path(__file__).resolve():
            continue
        service = _service_name(path)
        if service is None:
            continue
        errors.extend(_check_imports(path, service))

    if errors:
        print("[check_service_isolation] failed")
        for error in errors:
            print(f"- {error}")
        return 1

    print("[check_service_isolation] ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())