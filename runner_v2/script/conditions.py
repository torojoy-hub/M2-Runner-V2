# -*- coding: utf-8 -*-
"""Script condition variables and expression checks (static only)."""
from __future__ import annotations

import re

# Safe snapshot variables (from SCRIPT_PLANNING_TEMPLATE.md).
ALLOWED_VARIABLES: frozenset[str] = frozenset(
    {
        "hp_pct",
        "mp_pct",
        "current_map",
        "x",
        "y",
        "bag_free_slots",
        "red_count",
        "blue_count",
        "monster_count",
        "target_id",
        "combat_running",
        "last_action_sec",
        "script_step_elapsed_sec",
        "last_chat_text",
        "last_chat_sender",
        "teammate_nearby",
    }
)

# Identifiers in expressions: var names or script vars set via `set`.
_IDENT_RE = re.compile(r"\b([a-z_][a-z0-9_]*)\b", re.IGNORECASE)
_BOOL_LITERALS = frozenset({"true", "false"})


def extract_identifiers(expr: str) -> list[str]:
    if not expr or not str(expr).strip():
        return []
    return _IDENT_RE.findall(str(expr))


def validate_condition_expr(expr: str, *, path: str) -> list[str]:
    """Return validation error messages for a when/until expression."""
    errors: list[str] = []
    text = str(expr or "").strip()
    if not text:
        errors.append(f"{path}: condition expression is empty")
        return errors
    for ident in extract_identifiers(text):
        low = ident.lower()
        if low in _BOOL_LITERALS:
            continue
        if low not in ALLOWED_VARIABLES:
            errors.append(
                f"{path}: unknown variable '{ident}' in condition (not in ALLOWED_VARIABLES)"
            )
    return errors
