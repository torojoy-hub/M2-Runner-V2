# -*- coding: utf-8 -*-
"""Smoke test for RPM MonsterReader.scan (FakeMem binary tree)."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner_v2.core.contracts.types import StagePointers
from runner_v2.core.monsters import RpmMonsterScanner
from runner_v2.core.offsets import MonsterObject, MonsterTree


class FakeMem:
    """Sparse memory backed by address -> u32/float/bytes maps."""

    pid = 1

    def __init__(self) -> None:
        self._u32: dict[int, int] = {}
        self._f: dict[int, float] = {}
        self._blob: dict[int, bytes] = {}
        self._build_tree_fixture()

    def module_base(self, _name: str) -> tuple[int, int]:
        return 0x400000, 0x1000000

    def read_u32(self, address: int) -> int | None:
        return self._u32.get(int(address))

    def read_u16(self, address: int, count: int = 1) -> int | None:
        v = self.read_u32(address)
        return v

    def read_ptr(self, address: int, pointer_size: int = 4) -> int | None:
        if pointer_size != 4:
            return None
        return self.read_u32(address)

    def read_float(self, address: int) -> float | None:
        return self._f.get(int(address))

    def read_bytes(self, address: int, size: int) -> bytes | None:
        addr = int(address)
        if addr in self._blob:
            return self._blob[addr][:size]
        return b"\x00" * size

    def _set_u32(self, addr: int, value: int) -> None:
        self._u32[int(addr)] = int(value) & 0xFFFFFFFF

    def _set_f(self, addr: int, value: float) -> None:
        self._f[int(addr)] = float(value)

    def _pack_node(self, addr: int, left: int, right: int, mid: int, obj: int) -> None:
        blob = struct.pack("<IIIIB", left, right, mid, obj, 0)
        blob += b"\x00" * 3
        self._blob[int(addr)] = blob
        self._set_u32(addr + MonsterTree.NODE_LEFT, left)
        self._set_u32(addr + MonsterTree.NODE_RIGHT, right)
        self._set_u32(addr + MonsterTree.NODE_ID, mid)
        self._set_u32(addr + MonsterTree.NODE_OBJ, obj)
        self._blob[int(addr) + MonsterTree.NODE_IS_NIL] = b"\x00"

    def _pack_monster(
        self,
        obj: int,
        *,
        mid: int,
        hp: int,
        max_hp: int,
        level: int,
        x: float,
        y: float,
        z: float = 0.0,
    ) -> None:
        self._set_u32(obj + MonsterObject.HP, hp)
        self._set_u32(obj + MonsterObject.MAX_HP, max_hp)
        self._set_u32(obj + MonsterObject.LEVEL, level)
        self._set_f(obj + MonsterObject.WORLD_X, x)
        self._set_f(obj + MonsterObject.WORLD_Y, y)
        self._set_f(obj + MonsterObject.WORLD_Z, z)

    def _build_tree_fixture(self) -> None:
        monster_sys = 0x5000
        monster_map = monster_sys + MonsterTree.MONSTER_MAP_FROM_SYSTEM
        head = 0x6000
        node_a = 0x7100
        node_b = 0x7000
        obj_a = 0x8100
        obj_b = 0x8000

        self._set_u32(monster_map + MonsterTree.MAP_HEAD, head)
        self._set_u32(monster_map + MonsterTree.MAP_COUNT, 2)
        self._set_u32(head + MonsterTree.ROOT_FROM_HEAD, node_b)

        self._pack_node(node_a, 0, 0, 0x1001, obj_a)
        self._pack_node(node_b, node_a, 0, 0x1002, obj_b)

        self._pack_monster(
            obj_a,
            mid=0x1001,
            hp=100,
            max_hp=100,
            level=5,
            x=-4827.0,
            y=2900.0,
        )
        self._pack_monster(
            obj_b,
            mid=0x1002,
            hp=130,
            max_hp=130,
            level=10,
            x=-4233.0,
            y=3009.0,
        )

        self.monster_system = monster_sys

    monster_system: int = 0


def main() -> int:
    mem = FakeMem()
    stage = StagePointers(stage=0x12CC6C4A, monster_system=mem.monster_system, ok=True)
    result = RpmMonsterScanner().scan(mem, stage)

    assert result.ok is True
    assert result.source == "rpm_tree"
    assert result.contract_ready is True
    assert result.visited_nodes >= 2
    assert len(result.monsters) == 2

    by_id = {m.monster_id: m for m in result.monsters}
    m1 = by_id[0x1001]
    m2 = by_id[0x1002]
    assert m1.obj == 0x8100 and m1.hp == 100 and m1.max_hp == 100 and m1.level == 5
    assert abs(m1.x - (-4827.0)) < 0.1 and abs(m1.y - 2900.0) < 0.1
    assert m2.obj == 0x8000 and m2.hp == 130 and m2.max_hp == 130 and m2.level == 10
    assert abs(m2.x - (-4233.0)) < 0.1 and abs(m2.y - 3009.0) < 0.1

    print("smoke_monster_scan_ready: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
