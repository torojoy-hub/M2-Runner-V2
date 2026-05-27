# -*- coding: utf-8 -*-
"""
唯一管道执行层 — 只在 PipeWriter 线程内调用 pipe_client。

全项目禁止在其它线程直接调用 mem.pipe_client（RPM 读内存除外）。
"""
from __future__ import annotations

import time
from typing import Any, Callable, TypeVar

from .core.contracts.types import AttackProof, AttackResult, TradeResult
from .core.pipe_attack import PipeAttackCounters, perform_pipe_attack
from .core.stage import read_stage
from .event_bus import DialogSnapshot
from .log_util import log_exception
from .pickup_helper import PickupHelper

T = TypeVar("T")


class PipeGateway:
    """Serialize all DLL pipe I/O on the writer thread."""

    def __init__(self, mem: Any, log: Callable[[str], None]):
        self.mem = mem
        self.log = log
        self._attack_counters = PipeAttackCounters()
        self._last_rate_limit_log = 0.0
        self._last_pipe_target_id = 0

    def _client(self):
        return getattr(self.mem, "pipe_client", None) if self.mem else None

    def _pipe(self, call: Callable[[Any], T], default: T) -> T:
        client = self._client()
        if not client:
            return default
        try:
            return call(client)
        except OSError:
            return default
        except Exception as exc:
            log_exception(self.log, "[V2_GATEWAY] pipe call", exc)
            return default

    @property
    def stats(self) -> dict[str, int]:
        c = self._attack_counters
        return {"attacks_ok": c.attacks_ok, "attacks_fail": c.attacks_fail}

    def write_current_target(self, target_id: int, *, force: bool = False) -> bool:
        if not force and not bool(getattr(self.mem, "cfg", {}).get("attack_write_current_target_enabled", False)):
            return False
        tid = int(target_id) & 0xFFFFFFFF
        if not tid:
            return False
        if tid == self._last_pipe_target_id:
            return True
        write_target = getattr(self.mem, "write_current_target_id", None)
        if not callable(write_target):
            return False
        try:
            ok = bool(write_target(tid))
            if ok:
                self._last_pipe_target_id = tid
            return ok
        except OSError:
            return False
        except Exception as exc:
            log_exception(self.log, "[V2_GATEWAY] write_target", exc)
            return False

    def attack_direct(self, target_id: int, skill_id: int = 0, flag: int = 0) -> AttackResult:
        tid = int(target_id) & 0xFFFFFFFF
        if not tid:
            return AttackResult(ok=False, detail="invalid target_id", proof=AttackProof.TARGET_LOCK_ONLY)

        self.write_current_target(tid)

        stage = read_stage(self.mem)
        if not stage.ok or not stage.action:
            return AttackResult(
                ok=False,
                detail=stage.reason or "no_action",
                proof=AttackProof.TARGET_LOCK_ONLY,
            )

        client = self._client()
        if not client:
            return AttackResult(ok=False, detail="no_pipe", proof=AttackProof.TARGET_LOCK_ONLY)

        res = perform_pipe_attack(
            client,
            tid,
            int(skill_id),
            int(flag),
            counters=self._attack_counters,
            cfg=getattr(self.mem, "cfg", {}) or {},
        )
        if res.detail == "pipe_rate_limited":
            now = time.time()
            if now - self._last_rate_limit_log >= 2.0:
                self._last_rate_limit_log = now
                self.log("[V2_PIPE_GW] attack rate_limited")
        return res

    def set_rate_limit(self, min_interval_ms: int, max_per_minute: int) -> bool:
        def _call(c):
            rsp = c.set_rate_limit(int(min_interval_ms), int(max_per_minute))
            return bool(rsp and getattr(rsp, "ok", False))

        return self._pipe(_call, False)

    def set_attack_mode(self, mode: int) -> bool:
        def _call(c):
            rsp = c.set_attack_mode(int(mode))
            return bool(rsp and getattr(rsp, "ok", False))

        return self._pipe(_call, False)

    def set_attack_offset(self, offset: int) -> bool:
        def _call(c):
            rsp = c.set_attack_offset(int(offset))
            return bool(rsp and getattr(rsp, "ok", False))

        return self._pipe(_call, False)

    def read_dialog(self) -> DialogSnapshot:
        dialog = DialogSnapshot()

        def _call(c):
            qstate = c.quiz_state()
            cap = c.read_quiz_capture()
            if qstate:
                dialog.quiz_active = bool(qstate.active and qstate.countdown > 0)
                dialog.countdown = int(qstate.countdown)
                dialog.a2 = int(getattr(qstate, "a2", 0) or 0)
                dialog.a3 = int(getattr(qstate, "a3", 0) or 0)
                dialog.op = int(getattr(qstate, "op", 0) or 0)
                dialog.anti_ptr = int(getattr(qstate, "anti_ptr", 0) or 0)
            if cap and cap.ok and int(cap.a2 or 0) > 0 and int(cap.op or 0) > 0:
                dialog.a2, dialog.a3, dialog.op = cap.a2, cap.a3, cap.op
            elif qstate and dialog.quiz_active and int(dialog.a2 or 0) > 0 and int(dialog.op or 0) > 0:
                pass  # qstate operands already applied
            return dialog

        return self._pipe(_call, dialog)

    def read_quiz_capture(self) -> tuple[int, int, int]:
        def _call(c):
            cap = c.read_quiz_capture()
            if cap and cap.ok and cap.a2 > 0 and cap.op > 0:
                return int(cap.a2), int(cap.a3), int(cap.op)
            qs = c.quiz_state()
            if qs and qs.active and int(qs.a2 or 0) > 0 and int(qs.op or 0) > 0:
                return int(qs.a2), int(qs.a3), int(qs.op)
            return 0, 0, 0

        return self._pipe(_call, (0, 0, 0))

    def read_quiz_operand_diag(self) -> dict[str, int | bool | str]:
        """Fresh qstate vs capture operands (quiz debug)."""

        def _call(c):
            qs = c.quiz_state()
            cap = c.read_quiz_capture()
            out: dict[str, int | bool | str] = {
                "qstate_a2": 0,
                "qstate_a3": 0,
                "qstate_op": 0,
                "qstate_active": False,
                "hook_installed": False,
                "capture_a2": 0,
                "capture_a3": 0,
                "capture_op": 0,
                "capture_ok": False,
                "capture_parse_ok": True,
                "capture_diag_reason": -1,
                "capture_diag_label": "",
            }
            if qs is not None:
                out["qstate_a2"] = int(getattr(qs, "a2", 0) or 0)
                out["qstate_a3"] = int(getattr(qs, "a3", 0) or 0)
                out["qstate_op"] = int(getattr(qs, "op", 0) or 0)
                out["qstate_active"] = bool(getattr(qs, "active", False))
                out["hook_installed"] = bool(getattr(qs, "hook_installed", False))
            if cap is not None:
                out["capture_a2"] = int(getattr(cap, "a2", 0) or 0)
                out["capture_a3"] = int(getattr(cap, "a3", 0) or 0)
                out["capture_op"] = int(getattr(cap, "op", 0) or 0)
                out["capture_ok"] = bool(getattr(cap, "ok", False))
                out["capture_parse_ok"] = bool(getattr(cap, "parse_ok", True))
                out["capture_diag_reason"] = int(getattr(cap, "diag_reason", -1) or -1)
                if not out["hook_installed"]:
                    out["hook_installed"] = bool(getattr(cap, "hook_installed", False))
            reason = int(out["capture_diag_reason"])
            labels = {
                0: "ok",
                1: "no_hook",
                2: "hook_not_fired",
                3: "inactive",
                4: "zero_operands",
            }
            out["capture_diag_label"] = labels.get(reason, "unknown" if reason >= 0 else "")
            active = bool(out["qstate_active"])
            has_ops = int(out["qstate_a2"] or 0) > 0 and int(out["qstate_op"] or 0) > 0
            if active and not has_ops and not out["hook_installed"]:
                out["capture_diag_label"] = "active_no_hook"
            elif active and not has_ops and out["capture_diag_label"] == "hook_not_fired":
                out["capture_diag_label"] = "active_hook_not_fired"
            elif active and not has_ops and out["capture_diag_label"] == "ok":
                out["capture_diag_label"] = "active_no_operands"
            if cap is not None and not bool(out["capture_parse_ok"]):
                out["capture_diag_label"] = "parse_error"
            return out

        return self._pipe(_call, {})

    def quiz_submit(self, answer: int) -> bool:
        return self._pipe(lambda c: bool(c.quiz_submit(int(answer))), False)

    def use_item_self(self, instance_id: int, mode: int = 0, slot: int = 0) -> bool:
        return self._pipe(
            lambda c: bool(c.use_item_self(int(mode), int(slot), int(instance_id))),
            False,
        )

    def use_item_action(self, config_id: int) -> bool:
        return self._pipe(lambda c: bool(c.use_item_action(int(config_id))), False)

    def set_pickup_shellcode(self, addr: int) -> int:
        return self._pipe(lambda c: int(c.set_pickup_shellcode(int(addr))), -1)

    def scan_ground_items(self):
        return self._pipe(lambda c: c.scan_ground_items(), None)

    def ground_pickup(self, ground_id: int) -> bool:
        return self._pipe(lambda c: bool(c.ground_pickup(int(ground_id))), False)

    def run_pickup(self, cfg: dict, helper: PickupHelper) -> bool:
        return bool(helper.pickup_once_via_gateway(self, cfg, time.time()))

    def scan_inventory(self):
        return self._pipe(lambda c: c.scan_inventory(), None)

    def read_player(self):
        return self._pipe(lambda c: c.read_player(), None)

    def move_to(self, x: float, y: float, z: float = 0.0) -> bool:
        ok = self._pipe(lambda c: bool(c.move_to(float(x), float(y), float(z))), False)
        self.log(f"[V2_ROUTE] move_to x={float(x):.1f} y={float(y):.1f} z={float(z):.1f} ok={ok}")
        return ok

    def trade_check(self) -> tuple[bool, int]:
        return self._pipe(lambda c: c.trade_check(), (False, 0))

    def trade_buy(self, item_no: int, count: int = 1) -> bool:
        return self._pipe(lambda c: bool(c.trade_buy(int(item_no), int(count))), False)

    def trade_sell(self, slot_index: int, count: int = 1) -> bool:
        return self._pipe(lambda c: bool(c.trade_sell(int(slot_index), int(count))), False)

    def npc_reply(self, reply_index: int) -> bool:
        return self._pipe(lambda c: bool(c.npc_reply(int(reply_index))), False)


class PipeTradeGateway:
    """TradeGateway — buy_item param is NPC shop_item_no (see supply_shop_item_no in config)."""

    def __init__(self, pipe_gw: PipeGateway):
        self._gw = pipe_gw

    def trade_handle(self) -> int:
        ok, handle = self._gw.trade_check()
        return int(handle) if ok else 0

    def sell_item(self, item_addr: int, count: int) -> TradeResult:
        _ = item_addr
        ok = self._gw.trade_sell(0, int(count))
        return TradeResult(ok=ok, detail="trade_sell" if ok else "trade_sell_failed")

    def buy_item(self, shop_item_no: int, count: int) -> TradeResult:
        ok = self._gw.trade_buy(int(shop_item_no), int(count))
        detail = f"trade_buy shop_no={int(shop_item_no)}" if ok else "trade_buy_failed"
        return TradeResult(ok=ok, detail=detail)

    def npc_reply(self, reply_index: int) -> bool:
        return bool(self._gw.npc_reply(int(reply_index)))
