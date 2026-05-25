# -*- coding: utf-8 -*-
"""Write-side gateway protocols."""
from __future__ import annotations

from typing import Protocol

from .types import AttackResult, PotionResult, TradeResult


class MemoryReader(Protocol):
    """RPM read surface — implemented by adapters, not old combat."""

    pid: int

    def module_base(self, module_name: str) -> tuple[int, int]:
        """Return (base, size) or (0, 0)."""
        ...

    def read_u32(self, address: int) -> int | None:
        ...

    def read_u16(self, address: int, count: int = 1) -> int | None:
        ...

    def read_ptr(self, address: int, pointer_size: int = 4) -> int | None:
        ...

    def read_float(self, address: int) -> float | None:
        ...

    def read_bytes(self, address: int, size: int) -> bytes | None:
        ...


class AttackGateway(Protocol):
    """
    attack_target — game_m2.exe+0x002538B0, thiscall, ECX=action.
    proof: AttackProof.HP_DROP (not current_target alone).
    """

    def attack_target(self, target_id: int, skill_id: int = 0, flag: int = 0) -> AttackResult:
        ...


class PotionGateway(Protocol):
    """
    use_by_instance — lookup key instance_id only.
    proof: PotionProof.HP_MP_RISE_COUNT_DROP.
    """

    def use_by_instance(self, instance_id: int) -> PotionResult:
        ...


class TradeGateway(Protocol):
    """
    NPC sell/buy — precondition trade_handle != 0.
  sell: game_m2.exe+TradeCall.SELL_RVA, ecx=trade.
    """

    def trade_handle(self) -> int:
        ...

    def sell_item(self, item_addr: int, count: int) -> TradeResult:
        ...

    def buy_item(self, shop_item_no: int, count: int) -> TradeResult:
        ...

    def npc_reply(self, reply_index: int) -> bool:
        """NPC dialog answer — e.g. reply_index=3 for captured sell menu."""
        ...
