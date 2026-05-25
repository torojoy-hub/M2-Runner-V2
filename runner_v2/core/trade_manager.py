# -*- coding: utf-8 -*-
"""
Module 9 — TradeManager shell (new architecture).

Does not import runner_v2.supply.SupplyManager.

Contract gates (CONTRACT_BOARD):
  - TradeApi.sell_item: Reverse READY — sell when trade_handle != 0
  - TradeApi.buy_item: Reverse READY — buy via item_config_id (20158 red / 20162 blue)
  - TradeApi.open_npc_trade: READY_NPC_REPLY_FOR_SELL_MENU — npc_reply(3) + poll handle
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from .contracts.gateways import TradeGateway
from .contracts.types import InventorySlot, RuntimeSnapshot, TradeProof, TradeResult
from .offsets import ItemFilterIds

# Shop config ids (decimal); match supply_hp_item_id / supply_mp_item_id defaults.
ITEM_CONFIG_RED_PILL = 20158  # 红药丸
ITEM_CONFIG_BLUE_PILL = 20162  # 蓝香丸

DEFAULT_KEEP_CONFIG_IDS: frozenset[int] = frozenset(
    {
        ItemFilterIds.RED_POTION,
        ItemFilterIds.BLUE_POTION,
        0x53F1,  # return scroll example from supply docs — config may override
    }
)


@dataclass
class TradePolicy:
    keep_config_ids: frozenset[int] = field(default_factory=lambda: DEFAULT_KEEP_CONFIG_IDS)
    sell_cooldown_sec: float = 0.5
    max_sells_per_tick: int = 3
    open_trade_poll_sec: float = 2.0
    open_trade_poll_interval_sec: float = 0.1
    sell_menu_reply_index: int = 3


@dataclass
class TradeTickResult:
    trade_handle: int = 0
    sells_attempted: int = 0
    sells_ok: int = 0
    buy_attempted: bool = False
    open_attempted: bool = False
    detail: str = ""
    blocked_reason: str = ""


class NullTradeGateway:
    """No remote calls — sell/buy/open disabled until PipeGateway is injected."""

    def trade_handle(self) -> int:
        return 0

    def sell_item(self, item_addr: int, count: int) -> TradeResult:
        _ = (item_addr, count)
        return TradeResult(ok=False, detail="sell skipped: gateway not wired")

    def buy_item(self, shop_item_no: int, count: int) -> TradeResult:
        _ = (shop_item_no, count)
        return TradeResult(ok=False, detail="buy skipped: gateway not wired")

    def npc_reply(self, reply_index: int) -> bool:
        _ = reply_index
        return False


class TradeManagerShell:
    """
    NPC trade helper driven by RuntimeSnapshot.

    sell_item path requires:
      - TradeApi.sell_item Reverse READY (use sell_contract_ready=True)
      - trade_handle != 0 on snapshot
      - injected TradeGateway that performs the actual call

    buy_item: TradeApi.buy_item READY — try_buy(shop_item_no, count).
      shop list index is NPC-specific (not config_id 20158/20162).

    open_npc_trade: npc_reply(sell_menu_reply_index), poll until trade_handle != 0.
    """

    def __init__(
        self,
        *,
        policy: TradePolicy | None = None,
        gateway: TradeGateway | None = None,
        sell_contract_ready: bool = True,
    ):
        self._policy = policy or TradePolicy()
        self._gateway = gateway or NullTradeGateway()
        self._sell_ready = bool(sell_contract_ready)
        self._last_sell_at = 0.0

    def tick(self, snap: RuntimeSnapshot) -> TradeTickResult:
        handle = int(snap.trade_handle or 0)
        out = TradeTickResult(trade_handle=handle)

        if handle == 0:
            out.blocked_reason = "trade_handle_zero"
            return out

        if not self._sell_ready:
            out.blocked_reason = "sell wiring disabled"
            return out

        now = time.time()
        if now - self._last_sell_at < self._policy.sell_cooldown_sec:
            out.blocked_reason = "sell_cooldown"
            return out

        sellables = self._junk_slots(snap.inventory)
        if not sellables:
            out.blocked_reason = "no_junk_to_sell"
            return out

        for slot in sellables[: self._policy.max_sells_per_tick]:
            count = max(1, int(slot.count))
            result = self._gateway.sell_item(int(slot.item_addr), count)
            out.sells_attempted += 1
            if result.ok:
                out.sells_ok += 1
                self._last_sell_at = time.time()
            else:
                out.detail = result.detail
                break

        if out.sells_ok > 0:
            out.detail = f"sold {out.sells_ok} stack(s)"
        return out

    def try_buy(self, shop_item_no: int, count: int = 1) -> TradeResult:
        """TradeApi.buy_item — arg1 is NPC shop_item_no (not backpack config_id)."""
        if count <= 0:
            return TradeResult(ok=False, detail="count must be positive")
        handle = int(self._gateway.trade_handle() or 0)
        if handle == 0:
            return TradeResult(ok=False, detail="trade_handle_zero")
        return self._gateway.buy_item(int(shop_item_no), int(count))

    def try_buy_red(self, count: int = 1) -> TradeResult:
        return self.try_buy(10, count)

    def try_buy_blue(self, count: int = 1) -> TradeResult:
        return self.try_buy(12, count)

    def try_open_npc_trade(
        self,
        *,
        reply_index: int | None = None,
        poll_sec: float | None = None,
    ) -> TradeResult:
        """
        Captured sell-menu path: npc_reply(3), then poll trade_handle != 0.

        Does not call 0x00C78880 directly; matches V2_SUPPLY / CONTRACT_BOARD proof.
        """
        idx = int(self._policy.sell_menu_reply_index if reply_index is None else reply_index)
        if not self._gateway.npc_reply(idx):
            return TradeResult(ok=False, detail=f"npc_reply({idx}) failed")

        deadline = time.time() + float(
            poll_sec if poll_sec is not None else self._policy.open_trade_poll_sec
        )
        interval = float(self._policy.open_trade_poll_interval_sec)
        while time.time() < deadline:
            handle = int(self._gateway.trade_handle() or 0)
            if handle != 0:
                return TradeResult(
                    ok=True,
                    proof=TradeProof.ITEM_COUNT_CHANGE,
                    detail=f"trade_handle=0x{handle:08X}",
                )
            time.sleep(interval)

        return TradeResult(
            ok=False,
            detail=f"trade_handle still zero after npc_reply({idx})",
        )

    def _junk_slots(self, inventory: list[InventorySlot]) -> list[InventorySlot]:
        keep = self._policy.keep_config_ids
        out: list[InventorySlot] = []
        for slot in inventory:
            if slot.config_id in keep:
                continue
            if slot.count <= 0 or slot.item_addr <= 0:
                continue
            out.append(slot)
        return out


def policy_from_config(cfg: dict) -> TradePolicy:
    keep: set[int] = set(DEFAULT_KEEP_CONFIG_IDS)
    raw_keep = cfg.get("trade_keep_config_ids") or cfg.get("supply_keep_item_ids")
    if isinstance(raw_keep, (list, tuple)):
        for v in raw_keep:
            try:
                keep.add(int(v, 0) if isinstance(v, str) else int(v))
            except (TypeError, ValueError):
                continue
    hp = cfg.get("supply_hp_item_id", ITEM_CONFIG_RED_PILL)
    mp = cfg.get("supply_mp_item_id", ITEM_CONFIG_BLUE_PILL)
    try:
        keep.add(int(hp, 0) if isinstance(hp, str) else int(hp))
        keep.add(int(mp, 0) if isinstance(mp, str) else int(mp))
    except (TypeError, ValueError):
        pass
    return TradePolicy(
        keep_config_ids=frozenset(keep),
        sell_cooldown_sec=float(cfg.get("trade_sell_cooldown_sec", 0.5)),
        max_sells_per_tick=int(cfg.get("trade_max_sells_per_tick", 3)),
        open_trade_poll_sec=float(cfg.get("trade_open_poll_sec", 2.0)),
        sell_menu_reply_index=int(cfg.get("trade_sell_menu_reply_index", 3)),
    )
