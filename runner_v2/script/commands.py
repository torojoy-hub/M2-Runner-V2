# -*- coding: utf-8 -*-
"""Script command registry: English names, params, Intent mapping (schema only)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ParamSpec:
    name: str
    required: bool = False
    types: tuple[str, ...] = ("any",)
    description: str = ""


@dataclass(frozen=True)
class CommandSpec:
    name_en: str
    name_zh: str
    intent_kind: str
    params: tuple[ParamSpec, ...] = ()
    success_condition: str = ""
    default_timeout_sec: float | None = None
    v1_supported: bool = True
    notes: str = ""

    def param_map(self) -> dict[str, ParamSpec]:
        return {p.name: p for p in self.params}


# Chinese display name → English command (editor export target).
CN_TO_EN: dict[str, str] = {
    "开始战斗": "combat_on",
    "停止战斗": "combat_off",
    "回城": "go_home",
    "跑到坐标": "route_to",
    "跑到 NPC": "route_to_npc",
    "NPC 对话": "npc_talk",
    "购买物品": "trade_buy",
    "出售物品": "trade_sell",
    "等待": "wait",
    "如果": "if",
    "循环": "loop",
    "重启脚本": "restart_script",
    "停止脚本": "stop_script",
    "设置变量": "set",
    "记录日志": "log",
    "等待队友": "wait_teammate",
    "跟随目标": "follow_target",
    "监听聊天": "listen_chat",
    "发送聊天": "send_chat",
}

FORBIDDEN_COMMANDS: frozenset[str] = frozenset(
    {
        "call_dll",
        "read_memory",
        "write_memory",
        "click",
        "keypress",
        "use_item_raw",
    }
)

CONTROL_COMMANDS: frozenset[str] = frozenset({"if", "loop"})

COMMANDS: dict[str, CommandSpec] = {}


def _reg(spec: CommandSpec) -> CommandSpec:
    COMMANDS[spec.name_en] = spec
    return spec


_reg(
    CommandSpec(
        "combat_on",
        "开始战斗",
        "combat.start",
        success_condition="CombatService.running=true",
        v1_supported=True,
    )
)
_reg(
    CommandSpec(
        "combat_off",
        "停止战斗",
        "combat.stop",
        success_condition="CombatService.running=false",
        v1_supported=True,
    )
)
_reg(
    CommandSpec(
        "go_home",
        "回城",
        "route.go_home",
        params=(
            ParamSpec("method", False, ("str",), "hotkey | item"),
        ),
        success_condition="map changed to town or home flag",
        default_timeout_sec=60.0,
        v1_supported=True,
    )
)
_reg(
    CommandSpec(
        "route_to",
        "跑到坐标",
        "route.goto",
        params=(
            ParamSpec("map", False, ("str",), "target map name"),
            ParamSpec("x", True, ("int", "float"), "world X"),
            ParamSpec("y", True, ("int", "float"), "world Y"),
            ParamSpec("timeout", False, ("int", "float"), "seconds"),
        ),
        success_condition="distance to (x,y) within threshold",
        default_timeout_sec=120.0,
        v1_supported=True,
    )
)
_reg(
    CommandSpec(
        "route_to_npc",
        "跑到 NPC",
        "route.goto_npc",
        params=(
            ParamSpec("name", True, ("str",), "NPC name"),
            ParamSpec("timeout", False, ("int", "float"), "seconds"),
        ),
        success_condition="NPC dialog in range",
        default_timeout_sec=120.0,
        v1_supported=True,
    )
)
_reg(
    CommandSpec(
        "npc_talk",
        "NPC 对话",
        "npc.talk",
        params=(
            ParamSpec("action", False, ("str",), "e.g. open_shop"),
            ParamSpec("index", False, ("int",), "menu index"),
        ),
        success_condition="NPC UI state matches action",
        default_timeout_sec=30.0,
        v1_supported=True,
    )
)
_reg(
    CommandSpec(
        "trade_buy",
        "购买物品",
        "trade.buy",
        params=(
            ParamSpec("mode", False, ("str",), "keep_count | buy_list"),
            ParamSpec("items", False, ("dict", "list"), "item -> count"),
        ),
        success_condition="inventory counts increased",
        default_timeout_sec=60.0,
        v1_supported=True,
    )
)
_reg(
    CommandSpec(
        "trade_sell",
        "出售物品",
        "trade.sell",
        params=(
            ParamSpec("mode", False, ("str",), "sell_list | sell_all_junk"),
            ParamSpec("items", False, ("list", "dict"), "items to sell"),
        ),
        success_condition="inventory counts decreased",
        default_timeout_sec=60.0,
        v1_supported=True,
    )
)
_reg(
    CommandSpec(
        "wait",
        "等待",
        "script.wait",
        params=(
            ParamSpec("seconds", False, ("int", "float"), "fixed delay"),
            ParamSpec("until", False, ("str",), "condition expression"),
            ParamSpec("timeout", False, ("int", "float"), "max wait for until"),
        ),
        success_condition="seconds elapsed or until true",
        v1_supported=True,
    )
)
_reg(
    CommandSpec(
        "if",
        "如果",
        "script.if",
        params=(
            ParamSpec("when", True, ("str",), "condition expression"),
            ParamSpec("then", True, ("list",), "nested steps"),
            ParamSpec("else", False, ("list",), "nested steps"),
        ),
        success_condition="branch taken per snapshot",
        v1_supported=True,
        notes="Control flow; no Intent until branch chosen at runtime",
    )
)
_reg(
    CommandSpec(
        "loop",
        "循环",
        "script.loop",
        params=(
            ParamSpec("steps", True, ("list",), "nested steps"),
            ParamSpec("max", False, ("int",), "max iterations (required for v1 validator)"),
            ParamSpec("while", False, ("str", "bool"), "loop condition"),
        ),
        success_condition="max iterations or while false",
        v1_supported=True,
        notes="Validator requires non-empty steps; max recommended",
    )
)
_reg(
    CommandSpec(
        "restart_script",
        "重启脚本",
        "script.restart",
        success_condition="PC reset to step 0",
        v1_supported=True,
    )
)
_reg(
    CommandSpec(
        "stop_script",
        "停止脚本",
        "script.stop",
        success_condition="runtime halted",
        v1_supported=True,
    )
)
_reg(
    CommandSpec(
        "set",
        "设置变量",
        "script.set_var",
        params=(
            ParamSpec("var", True, ("str",), "variable name"),
            ParamSpec("value", True, ("any",), "value or template"),
        ),
        success_condition="variable bound in script context",
        v1_supported=True,
    )
)
_reg(
    CommandSpec(
        "log",
        "记录日志",
        "script.log",
        params=(ParamSpec("message", True, ("str",), "log text"),),
        success_condition="log line emitted",
        v1_supported=True,
    )
)
_reg(
    CommandSpec(
        "listen_chat",
        "监听聊天",
        "chat.listen",
        params=(
            ParamSpec("channel", False, ("str",), "team | nearby | all"),
            ParamSpec("sender", False, ("str",), "leader | any"),
            ParamSpec("pattern", False, ("str",), "regex"),
            ParamSpec("save", False, ("dict",), "capture groups -> vars"),
        ),
        success_condition="pattern matched or timeout",
        default_timeout_sec=300.0,
        v1_supported=True,
        notes="ChatService not wired in P7-A",
    )
)
_reg(
    CommandSpec(
        "send_chat",
        "发送聊天",
        "chat.send",
        params=(
            ParamSpec("channel", False, ("str",), "team"),
            ParamSpec("text", True, ("str",), "message"),
        ),
        success_condition="message queued",
        default_timeout_sec=10.0,
        v1_supported=True,
        notes="ChatService not wired in P7-A",
    )
)
_reg(
    CommandSpec(
        "follow_target",
        "跟随目标",
        "route.follow",
        params=(
            ParamSpec("x", False, ("int", "float", "str"), "coord or {{var}}"),
            ParamSpec("y", False, ("int", "float", "str"), "coord or {{var}}"),
            ParamSpec("range", False, ("int", "float"), "stop distance"),
            ParamSpec("timeout", False, ("int", "float"), "seconds"),
        ),
        success_condition="within range of target",
        default_timeout_sec=60.0,
        v1_supported=True,
    )
)
_reg(
    CommandSpec(
        "wait_teammate",
        "等待队友",
        "team.wait_nearby",
        params=(
            ParamSpec("role", False, ("str",), "class name e.g. 祭祀"),
            ParamSpec("name", False, ("str",), "player name"),
            ParamSpec("range", False, ("int", "float"), "distance"),
            ParamSpec("timeout", False, ("int", "float"), "seconds"),
        ),
        success_condition="teammate within range",
        default_timeout_sec=60.0,
        v1_supported=True,
        notes="TeamService not wired in P7-A",
    )
)


def normalize_command_name(name: str) -> str:
    """Map Chinese label or English name to canonical English command."""
    raw = str(name or "").strip()
    if not raw:
        return ""
    if raw in COMMANDS:
        return raw
    return CN_TO_EN.get(raw, raw)


def build_intent(command: str, params: dict[str, Any], *, source: str) -> dict[str, Any]:
    """Build Intent payload for dry-run logging (no side effects)."""
    spec = COMMANDS.get(command)
    if not spec:
        return {"kind": "script.unknown", "params": {"command": command, **params}, "source": source}
    if command in CONTROL_COMMANDS:
        return {
            "kind": spec.intent_kind,
            "params": {"control": command, **params},
            "source": source,
        }
    out_params = dict(params)
    if spec.default_timeout_sec is not None and "timeout" not in out_params:
        out_params.setdefault("_default_timeout_sec", spec.default_timeout_sec)
    return {"kind": spec.intent_kind, "params": out_params, "source": source}
