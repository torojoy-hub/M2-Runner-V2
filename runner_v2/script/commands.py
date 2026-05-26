# -*- coding: utf-8 -*-
"""Command registry — categories per SCRIPT_PLANNING_TEMPLATE (P7-B)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# Category keys (8 classes).
CAT_FLOW = "flow"
CAT_COMBAT = "combat"
CAT_MOVE = "move"
CAT_NPC_TRADE = "npc_trade"
CAT_TEAM_CHAT = "team_chat"
CAT_VARS = "vars"
CAT_TRIGGER = "trigger"  # condition kinds only — not step commands
CAT_DEBUG = "debug"

CATEGORY_LABELS: dict[str, str] = {
    CAT_FLOW: "流程控制类",
    CAT_COMBAT: "战斗动作类",
    CAT_MOVE: "移动/地图动作类",
    CAT_NPC_TRADE: "NPC/交易动作类",
    CAT_TEAM_CHAT: "队伍/聊天事件类",
    CAT_VARS: "变量类",
    CAT_TRIGGER: "触发器类",
    CAT_DEBUG: "调试/安全类",
}

FORBIDDEN_COMMANDS: frozenset[str] = frozenset(
    {
        "call_dll",
        "read_memory",
        "write_memory",
        "click",
        "keypress",
        "eval",
        "exec",
        "run_shell",
    }
)


@dataclass(frozen=True)
class CommandSpec:
    name: str
    category: str
    required_params: frozenset[str] = frozenset()
    optional_params: frozenset[str] = frozenset()
    timeout_param: bool = True


def _spec(
    name: str,
    category: str,
    *,
    required: tuple[str, ...] = (),
    optional: tuple[str, ...] = (),
    timeout_param: bool = True,
) -> CommandSpec:
    return CommandSpec(
        name=name,
        category=category,
        required_params=frozenset(required),
        optional_params=frozenset(optional),
        timeout_param=timeout_param,
    )


COMMAND_REGISTRY: dict[str, CommandSpec] = {
    # 1. 流程控制
    "wait": _spec("wait", CAT_FLOW, optional=("sec", "seconds", "until", "timeout")),
    "if": _spec("if", CAT_FLOW, required=("when",), optional=("then", "else"), timeout_param=False),
    "else": _spec("else", CAT_FLOW, optional=("steps",), timeout_param=False),
    "loop": _spec("loop", CAT_FLOW, optional=("max", "while", "steps"), timeout_param=False),
    "break": _spec("break", CAT_FLOW, timeout_param=False),
    "continue": _spec("continue", CAT_FLOW, timeout_param=False),
    "restart_script": _spec("restart_script", CAT_FLOW, timeout_param=False),
    "stop_script": _spec("stop_script", CAT_FLOW, timeout_param=False),
    # 2. 战斗
    "combat_on": _spec("combat_on", CAT_COMBAT, optional=("mode",)),
    "combat_off": _spec("combat_off", CAT_COMBAT),
    "set_target_policy": _spec(
        "set_target_policy",
        CAT_COMBAT,
        required=("policy",),
        optional=("tier", "radius"),
    ),
    # 3. 移动/地图
    "go_home": _spec("go_home", CAT_MOVE, optional=("method",)),
    "route_to": _spec(
        "route_to",
        CAT_MOVE,
        optional=("map", "x", "y", "map_var", "x_var", "y_var"),
    ),
    "route_to_npc": _spec(
        "route_to_npc",
        CAT_MOVE,
        optional=("name", "name_var"),
    ),
    "follow_target": _spec(
        "follow_target",
        CAT_MOVE,
        optional=("player", "player_var", "range"),
    ),
    # 4. NPC/交易
    "npc_talk": _spec("npc_talk", CAT_NPC_TRADE, optional=("npc", "name_var", "action")),
    "open_shop": _spec("open_shop", CAT_NPC_TRADE, optional=("npc", "name_var")),
    "trade_buy": _spec(
        "trade_buy",
        CAT_NPC_TRADE,
        optional=("mode", "items", "item", "count"),
    ),
    "trade_sell": _spec(
        "trade_sell",
        CAT_NPC_TRADE,
        optional=("mode", "items", "item", "count"),
    ),
    "player_trade_open": _spec(
        "player_trade_open",
        CAT_NPC_TRADE,
        optional=("target", "target_var"),
    ),
    "player_trade_put": _spec(
        "player_trade_put",
        CAT_NPC_TRADE,
        optional=("mode", "items"),
    ),
    "player_trade_confirm": _spec("player_trade_confirm", CAT_NPC_TRADE),
    "player_trade_wait_done": _spec("player_trade_wait_done", CAT_NPC_TRADE),
    # 5. 队伍/聊天
    "listen_chat": _spec("listen_chat", CAT_TEAM_CHAT, optional=("channel", "pattern")),
    "send_chat": _spec("send_chat", CAT_TEAM_CHAT, required=("text",), optional=("channel",)),
    "wait_teammate": _spec(
        "wait_teammate",
        CAT_TEAM_CHAT,
        optional=("role", "range"),
    ),
    "wait_leader": _spec("wait_leader", CAT_TEAM_CHAT, optional=("range",)),
    "wait_trade_window": _spec("wait_trade_window", CAT_TEAM_CHAT),
    # 6. 变量
    "set": _spec("set", CAT_VARS, required=("var", "value")),
    "increment": _spec("increment", CAT_VARS, required=("var",), optional=("by",)),
    "clear_var": _spec("clear_var", CAT_VARS, required=("var",)),
    # 8. 调试/安全
    "log": _spec("log", CAT_DEBUG, required=("message",), timeout_param=False),
    "assert": _spec(
        "assert",
        CAT_DEBUG,
        required=("when",),
        optional=("message",),
        timeout_param=False,
    ),
    "checkpoint": _spec(
        "checkpoint",
        CAT_DEBUG,
        required=("name",),
        optional=("message",),
        timeout_param=False,
    ),
}


def is_known_command(name: str) -> bool:
    return name in COMMAND_REGISTRY


def get_command(name: str) -> CommandSpec | None:
    return COMMAND_REGISTRY.get(name)


def commands_by_category() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {k: [] for k in CATEGORY_LABELS}
    for name, spec in sorted(COMMAND_REGISTRY.items()):
        out.setdefault(spec.category, []).append(name)
    return out


def validate_command_params(name: str, params: dict[str, Any]) -> list[str]:
    if name in FORBIDDEN_COMMANDS:
        return [f"forbidden command '{name}'"]
    spec = get_command(name)
    if spec is None:
        return [f"unknown command '{name}'"]
    errors: list[str] = []
    for req in spec.required_params:
        if req not in params:
            errors.append(f"missing required param '{req}'")
    if spec.timeout_param and "timeout" in params:
        t = params["timeout"]
        if not isinstance(t, (int, float)) or isinstance(t, bool):
            errors.append("timeout must be a number")
        elif float(t) < 0:
            errors.append("timeout must be >= 0")
    return errors
