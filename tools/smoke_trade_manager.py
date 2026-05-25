# -*- coding: utf-8 -*-
"""Smoke test for Module 9 TradeManager shell."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.core.contracts.types import InventorySlot, RuntimeSnapshot, TradeProof, TradeResult
from runner_v2.core.offsets import ItemFilterIds
from runner_v2.core.trade_manager import (
    ITEM_CONFIG_BLUE_PILL,
    ITEM_CONFIG_RED_PILL,
    TradeManagerShell,
    TradePolicy,
)


class MockTradeGateway:
    def __init__(self, handle: int = 0x12345):
        self._handle = handle
        self.sells: list[tuple[int, int]] = []
        self.buys: list[tuple[int, int]] = []
        self.replies: list[int] = []

    def trade_handle(self) -> int:
        return self._handle

    def sell_item(self, item_addr: int, count: int) -> TradeResult:
        self.sells.append((item_addr, count))
        return TradeResult(ok=True, proof=TradeProof.ITEM_COUNT_CHANGE, detail="mock")

    def buy_item(self, item_config_id: int, count: int) -> TradeResult:
        self.buys.append((item_config_id, count))
        return TradeResult(ok=True, proof=TradeProof.ITEM_COUNT_CHANGE, detail="mock")

    def npc_reply(self, reply_index: int) -> bool:
        self.replies.append(reply_index)
        return True


def main() -> int:
    snap = RuntimeSnapshot(
        trade_handle=0,
        inventory=[
            InventorySlot(0, 0x2000, 1, 0x9999, 5),
        ],
    )
    mgr = TradeManagerShell()
    r0 = mgr.tick(snap)
    assert r0.blocked_reason == "trade_handle_zero"

    snap2 = RuntimeSnapshot(
        trade_handle=0x12345,
        inventory=[
            InventorySlot(0, 0x2000, 1, ItemFilterIds.RED_POTION, 5),
            InventorySlot(1, 0x3000, 2, 0x9999, 3),
        ],
    )
    gw = MockTradeGateway()
    mgr2 = TradeManagerShell(policy=TradePolicy(open_trade_poll_interval_sec=0.0), gateway=gw, sell_contract_ready=True)
    r1 = mgr2.tick(snap2)
    assert r1.sells_ok == 1
    assert gw.sells == [(0x3000, 3)]

    buy_red = mgr2.try_buy(ITEM_CONFIG_RED_PILL, 2)
    assert buy_red.ok
    assert gw.buys == [(20158, 2)]

    buy_blue = mgr2.try_buy_blue(5)
    assert buy_blue.ok
    assert gw.buys[-1] == (ITEM_CONFIG_BLUE_PILL, 5)

    gw_zero = MockTradeGateway(handle=0)
    mgr3 = TradeManagerShell(gateway=gw_zero)
    assert not mgr3.try_buy(20162, 1).ok
    assert mgr3.try_buy(20162, 1).detail == "trade_handle_zero"

    class OpenAfterReplyGw(MockTradeGateway):
        def __init__(self) -> None:
            super().__init__(handle=0)
            self._menu_open = False

        def npc_reply(self, reply_index: int) -> bool:
            ok = super().npc_reply(reply_index)
            if ok:
                self._menu_open = True
                self._handle = 0xC1C
            return ok

        def trade_handle(self) -> int:
            return int(self._handle) if self._menu_open else 0

    gw_open = OpenAfterReplyGw()
    open_r = TradeManagerShell(
        policy=TradePolicy(open_trade_poll_interval_sec=0.0),
        gateway=gw_open,
    ).try_open_npc_trade()
    assert open_r.ok
    assert gw_open.replies == [3]

    print("smoke_trade_manager: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
