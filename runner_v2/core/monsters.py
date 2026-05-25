# -*- coding: utf-8 -*-
"""
Module 5 — Monster scan framework.

Contract: MonsterReader.scan (CONTRACT_BOARD) — Reverse Status READY.
RPM tree walk per AUTO_REVERSE_REPORT §14; no v00/v28 signature filters on tree path.
"""
from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field
from typing import Protocol

from .contracts.gateways import MemoryReader
from .contracts.types import MonsterRecord, StagePointers
from .offsets import MonsterObject, MonsterTree
from .monster_liveness import row_alive
from .string_io import monster_name_encoding, read_game_string


@dataclass
class MonsterScanResult:
    monsters: list[MonsterRecord] = field(default_factory=list)
    ok: bool = False
    source: str = "stub"
    reason: str = ""
    visited_nodes: int = 0
    contract_ready: bool = False


class MonsterScanner(Protocol):
    """Pluggable scan backend."""

    def scan(self, mem: MemoryReader, stage: StagePointers) -> MonsterScanResult:
        ...


def _read_byte(mem: MemoryReader, addr: int) -> int | None:
    raw = mem.read_bytes(int(addr), 1)
    if not raw:
        return None
    return int(raw[0])


def _read_c_string(mem: MemoryReader, ptr: int, max_len: int, encoding: str) -> str:
    if not ptr or max_len <= 0:
        return ""
    raw = mem.read_bytes(int(ptr), max_len)
    if not raw:
        return ""
    end = raw.find(b"\x00")
    if end >= 0:
        raw = raw[:end]
    if not raw:
        return ""
    try:
        return raw.decode(encoding, errors="ignore").strip()
    except Exception as exc:
        from ..log_util import log_exception_module

        log_exception_module(
            f"[V2_CORE] monster_decode({encoding})", exc, key=f"mdec_{encoding}", interval_sec=120.0
        )
        return ""


def _row_from_node(mem: MemoryReader, node: int) -> MonsterRecord | None:
    monster_id = int(mem.read_u32(node + MonsterTree.NODE_ID) or 0)
    obj = int(mem.read_ptr(node + MonsterTree.NODE_OBJ) or 0)
    if not monster_id or not obj:
        return None

    hp = int(mem.read_u32(obj + MonsterObject.HP) or 0)
    max_hp = int(mem.read_u32(obj + MonsterObject.MAX_HP) or 0)
    level = int(mem.read_u32(obj + MonsterObject.LEVEL) or 0)
    x = mem.read_float(obj + MonsterObject.WORLD_X)
    y = mem.read_float(obj + MonsterObject.WORLD_Y)
    z = mem.read_float(obj + MonsterObject.WORLD_Z)
    if x is None or y is None:
        return None
    x, y = float(x), float(y)
    z = float(z or 0.0)

    if not row_alive(mem, obj, hp, max_hp):
        return None
    if not math.isfinite(x) or not math.isfinite(y):
        return None
    if abs(x) >= 100000 or abs(y) >= 100000:
        return None

    name_ptr = int(mem.read_ptr(obj + MonsterObject.NAME_PTR) or 0)
    enc = monster_name_encoding(getattr(mem, "cfg", None))
    name = read_game_string(mem, name_ptr, 96, enc) if name_ptr else ""

    return MonsterRecord(
        monster_id=monster_id,
        obj=obj,
        x=x,
        y=y,
        z=z,
        hp=hp,
        max_hp=max_hp,
        level=level,
        name=name,
        dist=999999.0,
        alive=True,
    )


def _dedupe_rows(rows: list[MonsterRecord]) -> list[MonsterRecord]:
    best: dict[int, MonsterRecord] = {}
    for row in rows:
        prev = best.get(row.monster_id)
        if prev is None or row.hp > prev.hp:
            best[row.monster_id] = row
    return list(best.values())


class StubMonsterScanner:
    """Empty scan for tests or when memory is unavailable."""

    def scan(self, mem: MemoryReader, stage: StagePointers) -> MonsterScanResult:
        _ = mem
        if not stage.ok:
            return MonsterScanResult(
                ok=False,
                source="stub",
                reason=stage.reason or "bad_stage",
                contract_ready=False,
            )
        if not stage.monster_system:
            return MonsterScanResult(
                ok=False,
                source="stub",
                reason="no_monster_system",
                contract_ready=False,
            )
        return MonsterScanResult(
            monsters=[],
            ok=True,
            source="stub",
            reason="stub_only",
            contract_ready=False,
        )


class RpmMonsterScanner:
    """In-process RPM monster tree scan (MonsterReader.scan READY)."""

    def __init__(self, max_nodes_floor: int = 128):
        self._max_nodes_floor = int(max_nodes_floor)

    def scan(self, mem: MemoryReader, stage: StagePointers) -> MonsterScanResult:
        if not stage.ok:
            return MonsterScanResult(
                ok=False,
                source="rpm_tree",
                reason=stage.reason or "bad_stage",
                contract_ready=True,
            )
        monster_system = int(stage.monster_system or 0)
        if not monster_system:
            return MonsterScanResult(
                ok=False,
                source="rpm_tree",
                reason="no_monster_system",
                contract_ready=True,
            )

        monster_map = monster_system + MonsterTree.MONSTER_MAP_FROM_SYSTEM
        head = int(mem.read_ptr(monster_map + MonsterTree.MAP_HEAD) or 0)
        count = int(mem.read_u32(monster_map + MonsterTree.MAP_COUNT) or 0)
        root = int(mem.read_ptr(head + MonsterTree.ROOT_FROM_HEAD) or 0) if head else 0

        if not head or not root:
            return MonsterScanResult(
                ok=False,
                source="rpm_tree",
                reason="no_tree_root",
                visited_nodes=0,
                contract_ready=True,
            )

        visited: set[int] = set()
        max_nodes = max(int(count) * 4 + 8, self._max_nodes_floor)
        rows: list[MonsterRecord] = []

        def walk(node: int) -> None:
            if not node or node in visited or len(visited) >= max_nodes:
                return
            visited.add(int(node))
            is_nil = _read_byte(mem, node + MonsterTree.NODE_IS_NIL)
            if is_nil is not None and is_nil != 0:
                return
            left = int(mem.read_ptr(node + MonsterTree.NODE_LEFT) or 0)
            right = int(mem.read_ptr(node + MonsterTree.NODE_RIGHT) or 0)
            if left:
                walk(left)
            row = _row_from_node(mem, node)
            if row:
                rows.append(row)
            if right:
                walk(right)

        walk(root)
        monsters = _dedupe_rows(rows)
        return MonsterScanResult(
            monsters=monsters,
            ok=True,
            source="rpm_tree",
            reason="",
            visited_nodes=len(visited),
            contract_ready=True,
        )


class MonsterScanFramework:
    """Entry point for monster enumeration (one backend per framework instance)."""

    def __init__(self, scanner: MonsterScanner | None = None):
        self._scanner: MonsterScanner = scanner or StubMonsterScanner()

    @property
    def backend_name(self) -> str:
        return type(self._scanner).__name__

    def scan(self, mem: MemoryReader, stage: StagePointers) -> MonsterScanResult:
        return self._scanner.scan(mem, stage)


def create_monster_scanner(*, use_rpm: bool = False) -> MonsterScanner:
    if use_rpm:
        return RpmMonsterScanner()
    return StubMonsterScanner()
