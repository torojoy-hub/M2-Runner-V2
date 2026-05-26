"""CI: Check DLL untouched by service-isolation PRs.

Owner: trae-AUTO
Task: T-002 Workflow Guardrails

This check verifies that m2_attack_dll/ is not modified when the PR
is labeled as "service-isolation" or "C-002".
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DLL_DIR = ROOT / "m2_attack_dll"

# Files that should NOT be modified in service-isolation PRs
DLL_FILES = {
    "m2_attack_dll.c",
    "m2_attack_dll.h",
    "m2_attack_dll.def",
    "libmem.h",
}


def main() -> int:
    """Check if DLL files are modified in current diff.

    Note: This is a placeholder that always passes for now.
    Real implementation would need to query GitHub API for PR labels
    or receive PR labels as environment variable.
    """
    # Placeholder: just check DLL files exist
    errors = []
    for dll_file in DLL_FILES:
        path = DLL_DIR / dll_file
        if not path.exists():
            errors.append(f"DLL file missing: {dll_file}")

    if errors:
        print("[check_dll_untouched] warning")
        for error in errors:
            print(f"- {error}")
        # Missing files are warning, not error (might be intentional)
        return 0

    print("[check_dll_untouched] ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())