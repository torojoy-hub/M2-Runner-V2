# -*- coding: utf-8 -*-
"""Dry-run: emit ScriptIntent lines only (no real actions)."""
from __future__ import annotations

import json
from typing import Any, TextIO

from .conditions import resolve_item_name
from .schema import (
    CommandStep,
    ElseStep,
    IfStep,
    LoopStep,
    ScriptDocument,
    ScriptIntent,
    StructuredCondition,
    TriggerHandler,
)


def dry_run_document(
    doc: ScriptDocument,
    *,
    stream: TextIO | None = None,
) -> list[ScriptIntent]:
    intents: list[ScriptIntent] = []
    source = str(doc.meta.get("source", doc.name or "script"))

    if doc.vars:
        intents.append(
            ScriptIntent(
                kind="script.vars",
                params={"vars": dict(doc.vars)},
                source=source,
            )
        )
    if doc.default_trigger:
        intents.append(
            ScriptIntent(
                kind="script.default_trigger",
                params=dict(doc.default_trigger),
                source=source,
            )
        )
    if doc.watchdog:
        intents.append(
            ScriptIntent(
                kind="script.watchdog",
                params={
                    "no_action_sec": doc.watchdog.no_action_sec,
                    "action": doc.watchdog.action,
                },
                source=source,
            )
        )

    for handler in doc.trigger_handlers:
        intents.extend(_dry_run_trigger(handler, doc=doc, source=source, stream=stream))

    intents.extend(_dry_run_steps(doc.steps, doc=doc, source=source, stream=stream, depth=0))
    return intents


def _dry_run_trigger(
    handler: TriggerHandler,
    *,
    doc: ScriptDocument,
    source: str,
    stream: TextIO | None,
) -> list[ScriptIntent]:
    intents: list[ScriptIntent] = []
    cond_params = _condition_params(handler.when, doc.vars)
    intents.append(
        ScriptIntent(
            kind="trigger.register",
            params={"when": cond_params, "handler_index": handler.index},
            source=handler.path or source,
        )
    )
    _emit(stream, intents[-1])
    intents.extend(
        _dry_run_steps(handler.do_steps, doc=doc, source=handler.path, stream=stream, depth=1)
    )
    return intents


def _dry_run_steps(
    steps: list[Any],
    *,
    doc: ScriptDocument,
    source: str,
    stream: TextIO | None,
    depth: int,
) -> list[ScriptIntent]:
    intents: list[ScriptIntent] = []
    for step in steps:
        if isinstance(step, CommandStep):
            intent = ScriptIntent(
                kind=f"cmd.{step.command}",
                params=_enrich_params(step.command, step.params, doc.vars),
                source=step.path or source,
            )
            intents.append(intent)
            _emit(stream, intent)

        elif isinstance(step, IfStep):
            intents.append(
                ScriptIntent(
                    kind="flow.if",
                    params={"when": _condition_params(step.when, doc.vars)},
                    source=step.path,
                )
            )
            _emit(stream, intents[-1])
            intents.extend(
                _dry_run_steps(
                    step.then_steps, doc=doc, source=step.path, stream=stream, depth=depth + 1
                )
            )
            if step.else_steps:
                intents.append(
                    ScriptIntent(kind="flow.else", params={}, source=f"{step.path}:else")
                )
                _emit(stream, intents[-1])
                intents.extend(
                    _dry_run_steps(
                        step.else_steps,
                        doc=doc,
                        source=step.path,
                        stream=stream,
                        depth=depth + 1,
                    )
                )

        elif isinstance(step, ElseStep):
            intents.append(ScriptIntent(kind="flow.else", params={}, source=step.path))
            _emit(stream, intents[-1])
            intents.extend(
                _dry_run_steps(step.steps, doc=doc, source=step.path, stream=stream, depth=depth + 1)
            )

        elif isinstance(step, LoopStep):
            lp: dict[str, Any] = {}
            if step.max_iter is not None:
                lp["max"] = step.max_iter
            if step.while_cond is not None:
                lp["while"] = _condition_params(step.while_cond, doc.vars)
            intents.append(ScriptIntent(kind="flow.loop", params=lp, source=step.path))
            _emit(stream, intents[-1])
            intents.extend(
                _dry_run_steps(step.steps, doc=doc, source=step.path, stream=stream, depth=depth + 1)
            )
            intents.append(ScriptIntent(kind="flow.loop_end", params={}, source=step.path))
            _emit(stream, intents[-1])

    return intents


def _condition_params(cond: StructuredCondition, script_vars: dict[str, Any]) -> dict[str, Any]:
    d = cond.to_dict()
    if cond.kind == "item_count":
        resolved = resolve_item_name(cond, script_vars)
        if resolved:
            d["item_resolved"] = resolved
    return d


def _enrich_params(cmd: str, params: dict[str, Any], script_vars: dict[str, Any]) -> dict[str, Any]:
    out = dict(params)
    for key in list(out.keys()):
        if key.endswith("_var"):
            var_name = str(out[key])
            if var_name in script_vars:
                out[f"{key[:-4]}_resolved"] = script_vars[var_name]
    if cmd == "wait" and "until" in out and isinstance(out["until"], dict):
        try:
            from .conditions import parse_condition

            c = parse_condition(out["until"], path="dry_run:until")
            out["until"] = _condition_params(c, script_vars)
        except Exception:
            pass
    return out


def _emit(stream: TextIO | None, intent: ScriptIntent) -> None:
    if stream is None:
        return
    line = {
        "kind": intent.kind,
        "params": intent.params,
        "source": intent.source,
    }
    stream.write(json.dumps(line, ensure_ascii=False) + "\n")
