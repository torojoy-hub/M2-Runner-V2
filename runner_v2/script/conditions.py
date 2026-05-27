# -*- coding: utf-8 -*-
"""Structured conditions (triggers) — no eval, no free expressions."""
from __future__ import annotations

from typing import Any

from .schema import StructuredCondition

# Trigger kinds (not executable commands).
TRIGGER_KINDS: frozenset[str] = frozenset(
    {
        "item_count",
        "hp_pct",
        "mp_pct",
        "bag_free_slots",
        "current_map",
        "distance_to",
        "teammate_nearby",
        "chat_match",
        "trade_window_open",
        "trade_done",
        "last_action_sec",
        "combat_running",
        "monster_count",
        "script_step_elapsed_sec",
    }
)

UNARY_TRIGGER_KINDS: frozenset[str] = frozenset(
    {"trade_window_open", "trade_done", "combat_running"}
)

VALID_OPS: frozenset[str] = frozenset({"lt", "lte", "eq", "gte", "gt", "ne"})

# Snapshot fields readable in conditions (not script vars).
SNAPSHOT_FIELDS: frozenset[str] = frozenset(
    {
        "hp_pct",
        "mp_pct",
        "hp",
        "hp_max",
        "mp",
        "mp_max",
        "current_map",
        "scene_id",
        "x",
        "y",
        "bag_free_slots",
        "bag_used",
        "red_count",
        "blue_count",
        "return_scroll_count",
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


class ConditionParseError(ValueError):
    pass


def parse_condition(data: Any, *, path: str) -> StructuredCondition:
    if isinstance(data, str):
        raise ConditionParseError(
            f"{path}: free-form expression not allowed; use structured condition "
            f"(e.g. type: hp_pct, op: lt, value: 30)"
        )
    if not isinstance(data, dict):
        raise ConditionParseError(f"{path}: condition must be a mapping")

    kind = str(data.get("type") or data.get("trigger") or data.get("kind") or "").strip()
    if not kind:
        raise ConditionParseError(f"{path}: condition requires 'type' or 'trigger' field")
    if kind not in TRIGGER_KINDS:
        raise ConditionParseError(f"{path}: unknown trigger kind '{kind}'")

    op = data.get("op")
    op_s = str(op).strip() if op is not None else None
    if op_s:
        if op_s not in VALID_OPS:
            raise ConditionParseError(f"{path}: invalid op '{op_s}'")

    cond = StructuredCondition(
        kind=kind,
        op=op_s,
        value=data.get("value"),
        item=_opt_str(data.get("item")),
        item_var=_opt_str(data.get("item_var")),
        role=_opt_str(data.get("role")),
        range=_opt_num(data.get("range")),
        x=_opt_num(data.get("x")),
        y=_opt_num(data.get("y")),
        pattern=_opt_str(data.get("pattern")),
        map_name=_opt_str(data.get("map") or data.get("map_name")),
        map_var=_opt_str(data.get("map_var")),
    )
    return cond


def validate_condition(
    cond: StructuredCondition,
    *,
    script_vars: dict[str, Any],
    path: str,
) -> list[str]:
    errors: list[str] = []
    kind = cond.kind

    if kind in UNARY_TRIGGER_KINDS:
        if cond.op is not None:
            errors.append(f"{path}: trigger '{kind}' must not have 'op'")
        return errors

    if kind in ("item_count",):
        if not cond.item and not cond.item_var:
            errors.append(f"{path}: item_count requires 'item' or 'item_var'")
        if cond.item_var and cond.item_var not in script_vars:
            errors.append(f"{path}: unknown item_var '{cond.item_var}'")
    elif kind in ("hp_pct", "mp_pct", "bag_free_slots", "last_action_sec", "monster_count"):
        if not cond.op:
            errors.append(f"{path}: '{kind}' requires 'op'")
        if cond.value is None:
            errors.append(f"{path}: '{kind}' requires 'value'")
    elif kind == "current_map":
        if cond.op and cond.op != "eq":
            errors.append(f"{path}: current_map only supports op: eq")
        if not cond.map_name and not cond.map_var:
            errors.append(f"{path}: current_map requires 'map' or 'map_var'")
        if cond.map_var and cond.map_var not in script_vars:
            errors.append(f"{path}: unknown map_var '{cond.map_var}'")
    elif kind == "distance_to":
        if cond.x is None or cond.y is None:
            errors.append(f"{path}: distance_to requires 'x' and 'y'")
        if not cond.op:
            errors.append(f"{path}: distance_to requires 'op'")
        if cond.value is None:
            errors.append(f"{path}: distance_to requires 'value' (max distance)")
    elif kind == "teammate_nearby":
        if not cond.op:
            errors.append(f"{path}: teammate_nearby requires 'op'")
        if cond.value is None and cond.range is None:
            errors.append(f"{path}: teammate_nearby requires 'value' or 'range'")
    elif kind == "chat_match":
        if not cond.pattern:
            errors.append(f"{path}: chat_match requires 'pattern'")

    if cond.op and cond.op not in VALID_OPS:
        errors.append(f"{path}: invalid op '{cond.op}'")

    return errors


def resolve_item_name(cond: StructuredCondition, script_vars: dict[str, Any]) -> str | None:
    if cond.item:
        return cond.item
    if cond.item_var:
        return str(script_vars.get(cond.item_var, ""))
    return None


def _opt_str(v: Any) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    return s if s else None


def _opt_num(v: Any) -> float | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    return None
