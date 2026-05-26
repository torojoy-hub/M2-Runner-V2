# -*- coding: utf-8 -*-
"""Emit dry-run Intent log lines without executing services or touching the game."""
from __future__ import annotations

import json
from typing import Any, Callable

from .commands import build_intent
from .schema import CommandStep, IfStep, LoopStep, ScriptDocument, ScriptIntent


LogFn = Callable[[str], None]


def dry_run_document(
    doc: ScriptDocument,
    log: LogFn | None = None,
    *,
    max_loop_expand: int = 3,
) -> list[ScriptIntent]:
    """Walk AST and collect Intents; expand loops up to max_loop_expand for preview."""
    out: list[ScriptIntent] = []
    counter = {"n": 0}

    def emit(step_label: str, command: str, params: dict[str, Any]) -> None:
        counter["n"] += 1
        n = counter["n"]
        payload = build_intent(command, params, source=step_label)
        intent = ScriptIntent(
            kind=str(payload["kind"]),
            params=dict(payload.get("params") or {}),
            source=str(payload.get("source") or step_label),
        )
        out.append(intent)
        line = (
            f"[V2_SCRIPT_DRYRUN] step={n} command={command} "
            f"intent={intent.kind} params={_fmt_params(intent.params)}"
        )
        if log:
            log(line)

    _walk(doc.steps, emit, path_prefix="steps", loop_depth=0, max_loop_expand=max_loop_expand)
    return out


def _walk(
    steps: list[Any],
    emit: Callable[[str, str, dict[str, Any]], None],
    *,
    path_prefix: str,
    loop_depth: int,
    max_loop_expand: int,
) -> None:
    for node in steps:
        if isinstance(node, CommandStep):
            label = node.path or f"{path_prefix}/{node.command}"
            emit(label, node.command, dict(node.params))
        elif isinstance(node, IfStep):
            label = node.path or f"{path_prefix}/if"
            emit(
                label,
                "if",
                {
                    "when": node.when,
                    "then_count": len(node.then_steps),
                    "else_count": len(node.else_steps),
                    "preview": "then-branch",
                },
            )
            _walk(
                node.then_steps,
                emit,
                path_prefix=f"{label}/then",
                loop_depth=loop_depth,
                max_loop_expand=max_loop_expand,
            )
            if node.else_steps:
                emit(
                    label,
                    "if",
                    {
                        "when": node.when,
                        "preview": "else-branch",
                    },
                )
                _walk(
                    node.else_steps,
                    emit,
                    path_prefix=f"{label}/else",
                    loop_depth=loop_depth,
                    max_loop_expand=max_loop_expand,
                )
        elif isinstance(node, LoopStep):
            label = node.path or f"{path_prefix}/loop"
            repeats = node.max_iter if node.max_iter is not None else max_loop_expand
            repeats = min(repeats, max_loop_expand)
            emit(
                label,
                "loop",
                {
                    "max": node.max_iter,
                    "while": node.while_expr,
                    "expand_preview": repeats,
                },
            )
            for r in range(max(1, repeats)):
                _walk(
                    node.steps,
                    emit,
                    path_prefix=f"{label}/iter{r}",
                    loop_depth=loop_depth + 1,
                    max_loop_expand=max_loop_expand,
                )


def _fmt_params(params: dict[str, Any]) -> str:
    try:
        return json.dumps(params, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError):
        return repr(params)
