# -*- coding: utf-8 -*-
from __future__ import annotations

import ctypes
import struct
import time

from ..log_util import log_exception
from .types import (
    MEMORY_BASIC_INFORMATION,
    MEM_COMMIT,
    PAGE_GUARD,
    PAGE_NOACCESS,
    MonsterRow,
)


class ProcessMemoryScan:
    def iter_regions(self, start: int, end: int):
        mbi = MEMORY_BASIC_INFORMATION()
        addr = int(start)
        while addr < end:
            ret = self.kernel32.VirtualQueryEx(self.handle, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi))
            if not ret:
                addr += 0x10000
                continue
            base = int(mbi.BaseAddress or 0)
            size = int(mbi.RegionSize or 0)
            prot = int(mbi.Protect or 0)
            if int(mbi.State) == MEM_COMMIT and not (prot & PAGE_NOACCESS) and not (prot & PAGE_GUARD):
                yield max(base, start), min(base + size, end)
            addr = max(addr + 0x1000, base + max(size, 0x1000))

    def scan_monsters(self, force=False, skip_pipe: bool = False) -> list[MonsterRow]:
        with self._io_lock:
            return self._scan_monsters_locked(force=force, skip_pipe=skip_pipe)

    def _scan_monsters_locked(self, force=False, skip_pipe: bool = False) -> list[MonsterRow]:
        if self.cfg.get("memory_object_tree_enabled", True):
            rows = self.scan_monster_tree(force=force, skip_pipe=skip_pipe)
            if rows:
                return rows
            now = time.time()
            if self._last_tree_pipe_failed and now < self._pipe_scan_fail_until:
                return self.rows
            if not self.cfg.get("memory_tree_fallback_full_scan_enabled", False):
                return self.rows
            if now < self._full_scan_blocked_until and not force:
                return self.rows
            return self.scan_monsters_signature(force=force)
        return self.scan_monsters_signature(force=force)

    def scan_monsters_signature(self, force=False) -> list[MonsterRow]:
        now = time.time()
        if not force and now - self.last_full_scan_at < float(self.cfg.get("memory_full_scan_interval_sec", 18.0)):
            return self.refresh_monsters()
        self.last_full_scan_at = now
        rows: list[MonsterRow] = []
        if not self.handle:
            return rows
        start = self.parse_hex(self.cfg.get("memory_scan_start", "00000000"))
        end = self.parse_hex(self.cfg.get("memory_scan_end", "40000000"))
        max_bytes = int(float(self.cfg.get("memory_max_scan_mb", 768)) * 1024 * 1024)
        max_results = int(self.cfg.get("memory_max_results", 96))
        sig00 = struct.pack("<i", int(self.cfg.get("monster_alive_00", 16712972)))
        sig28 = struct.pack("<i", int(self.cfg.get("monster_alive_28", 16712828)))
        scanned = 0
        hits00 = 0
        hits28 = 0
        reject = {"strict": 0, "loose": 0}
        try:
            for rs, re in self.iter_regions(start, end):
                if scanned >= max_bytes or len(rows) >= max_results:
                    break
                size = min(re - rs, 4 * 1024 * 1024)
                buf = self.read(rs, size)
                scanned += size
                if not buf:
                    continue
                pos = 0
                while len(rows) < max_results:
                    idx = buf.find(sig00, pos)
                    if idx < 0:
                        break
                    hits00 += 1
                    obj = rs + idx
                    row = self._validate_monster(obj, strict=True) or self._validate_monster(obj, strict=False)
                    if row:
                        rows.append(row)
                    else:
                        reject["strict"] += 1
                    pos = idx + 4
                pos = 0
                while len(rows) < max_results:
                    idx = buf.find(sig28, pos)
                    if idx < 0:
                        break
                    hits28 += 1
                    obj = rs + idx - 0x28
                    if obj >= rs:
                        row = self._validate_monster(obj, strict=True) or self._validate_monster(obj, strict=False)
                        if row:
                            rows.append(row)
                        else:
                            reject["loose"] += 1
                    pos = idx + 4
        except Exception as exc:
            log_exception(self.log, "[V2_MEM] signature_scan", exc)
        self.rows = self._dedupe(rows)
        self.last_scan_debug = {"hits00": hits00, "hits28": hits28, **reject}
        self.log(
            f"[V2_MEM] full_scan rows={len(self.rows)} hits00={hits00} hits28={hits28} "
            f"scanned_mb={scanned/1024/1024:.1f}"
        )
        return self.rows

    def scan_monster_tree(self, force=False, skip_pipe: bool = False) -> list[MonsterRow]:
        now = time.time()
        interval = float(self.cfg.get("memory_tree_scan_interval_sec", self.cfg.get("memory_refresh_interval_sec", 0.10)))
        if not force and now - self.last_scan_at < interval:
            return self.rows
        self.last_scan_at = now

        prefer_rpm = bool(self.cfg.get("memory_prefer_rpm_tree", True))
        if skip_pipe:
            prefer_rpm = True

        pipe_enabled = bool(self.cfg.get("memory_pipe_scan_monsters_enabled", False))
        pipe_every = float(self.cfg.get("memory_pipe_scan_every_sec", 5.0))
        last_pipe = float(getattr(self, "_last_pipe_monster_scan_at", 0.0))
        try_pipe = (
            not skip_pipe
            and not prefer_rpm
            and pipe_enabled
            and bool(self.cfg.get("dll_attack_enabled", False))
            and self.dll_injected
            and self.pipe_client
        )
        if (
            not skip_pipe
            and prefer_rpm
            and pipe_enabled
            and self.dll_injected
            and self.pipe_client
            and (now - last_pipe) >= pipe_every
        ):
            try_pipe = True

        if try_pipe:
            rows = self._scan_monsters_via_pipe()
            self._last_pipe_monster_scan_at = now
            if rows is not None:
                self._last_tree_pipe_failed = False
                return rows
            cache_sec = float(self.cfg.get("memory_use_cached_rows_on_pipe_fail_sec", 8.0))
            self._last_tree_pipe_failed = True
            self._pipe_scan_fail_until = time.time() + cache_sec
            self._full_scan_blocked_until = time.time() + max(cache_sec, 45.0)
            if self.rows and prefer_rpm:
                pass
            elif self.rows:
                return self.rows
            now = time.time()
            if now - getattr(self, "_last_dll_scan_fail_log", 0) >= 60.0:
                self._last_dll_scan_fail_log = now
                self.log("[V2_DLL_PIPE] scan_monsters pipe slow/fail, using RPM tree")

        rows: list[MonsterRow] = []
        module = self.cfg.get("game_module", "game_m2.exe")
        stage_offset = self.cfg.get("stage_static_offset", "00E3DEB4")
        stage_addr = self.static_addr(module, stage_offset)
        stage = self.read_ptr(stage_addr) if stage_addr else 0
        if not stage:
            self.rows = []
            base, size = self.module_base(module)
            self.last_scan_debug = {
                "reason": "no_stage",
                "module": module,
                "module_base": base,
                "module_size": size,
                "stage_static": stage_addr,
            }
            self._log_tree_failure(
                "no_stage",
                f"module={module} base={base:08X} size={size} stage_static={stage_addr:08X}",
            )
            return self.rows
        monster_system_offset = self.parse_hex(self.cfg.get("stage_monster_system_offset", "44"))
        monster_system_addr = stage + monster_system_offset
        monster_system = self.read_ptr(monster_system_addr)
        if not monster_system:
            self.rows = []
            self.last_scan_debug = {
                "reason": "no_monster_system",
                "stage": stage,
                "monster_system_addr": monster_system_addr,
            }
            self._log_tree_failure(
                "no_monster_system",
                f"stage={stage:08X} read={monster_system_addr:08X} off={monster_system_offset:X}",
            )
            return self.rows
        monster_map = monster_system + self.parse_hex(self.cfg.get("monster_map_offset", "94"))
        head = self.read_ptr(monster_map + self.parse_hex(self.cfg.get("monster_map_head_offset", "18")))
        count = self.read_u32(monster_map + self.parse_hex(self.cfg.get("monster_map_count_offset", "1C"))) or 0
        root = self.read_ptr(head + 4) if head else 0
        if not head or not root:
            self.rows = []
            self.last_scan_debug = {
                "reason": "no_tree_root",
                "stage": stage,
                "monster_system": monster_system,
                "monster_map": monster_map,
                "head": head or 0,
                "root": root or 0,
                "count": count,
            }
            self._log_tree_failure(
                "no_tree_root",
                f"count={count} stage={stage:08X} monster_system={monster_system:08X} "
                f"map={monster_map:08X} head={(head or 0):08X} root={(root or 0):08X}",
            )
            return self.rows
        visited: set[int] = set()
        max_nodes = max(int(count) * 4 + 8, int(self.cfg.get("monster_tree_max_nodes", 512)))

        def walk(node: int | None) -> None:
            if not node or node in visited or len(visited) >= max_nodes:
                return
            visited.add(int(node))
            is_nil = self.read(node + self.parse_hex(self.cfg.get("monster_node_is_nil_offset", "15")), 1)
            if is_nil and is_nil[0] != 0:
                return
            walk(self.read_ptr(node + self.parse_hex(self.cfg.get("monster_node_left_offset", "0"))))
            row = self._read_tree_monster(node)
            if row:
                rows.append(row)
            walk(self.read_ptr(node + self.parse_hex(self.cfg.get("monster_node_right_offset", "8"))))

        walk(root)
        self.rows = self._dedupe_tree(rows)
        self.last_scan_debug = {
            "source": "rpm_tree",
            "stage": stage,
            "monster_system": monster_system,
            "monster_map": monster_map,
            "head": head or 0,
            "root": root or 0,
            "count": count,
            "visited": len(visited),
        }
        log_interval = float(self.cfg.get("memory_tree_log_interval_sec", 1.0))
        if now - self.last_tree_log_at >= log_interval:
            self.last_tree_log_at = now
            self.log(
                f"[V2_MEM_TREE] count={count} rows={len(self.rows)} "
                f"visited={len(visited)} stage={stage:08X} monster_system={monster_system:08X} "
                f"head={(head or 0):08X} root={(root or 0):08X}"
            )
        return self.rows

    def _log_tree_failure(self, reason: str, detail: str) -> None:
        now = time.time()
        interval = float(self.cfg.get("memory_tree_fail_log_interval_sec", 1.5))
        if now - self.last_tree_fail_log_at < interval:
            return
        self.last_tree_fail_log_at = now
        self.log(f"[V2_MEM_TREE_FAIL] reason={reason} {detail}")

    def _read_tree_monster(self, node: int) -> MonsterRow | None:
        monster_id = self.read_u32(node + self.parse_hex(self.cfg.get("monster_node_id_offset", "0C"))) or 0
        obj = self.read_ptr(node + self.parse_hex(self.cfg.get("monster_node_obj_offset", "10"))) or 0
        if not monster_id or not obj:
            return None
        hp = self.read_u32(obj + self.parse_hex(self.cfg.get("monster_hp_offset", "564"))) or 0
        max_hp = self.read_u32(obj + self.parse_hex(self.cfg.get("monster_max_hp_offset", "940"))) or 0
        level = self.read_u32(obj + self.parse_hex(self.cfg.get("monster_level_offset", "A00"))) or 0
        x = self.read_float(obj + self.parse_hex(self.cfg.get("monster_world_x_offset", "2F08")))
        y = self.read_float(obj + self.parse_hex(self.cfg.get("monster_world_y_offset", "2F0C")))
        z = self.read_float(obj + self.parse_hex(self.cfg.get("monster_world_z_offset", "2F10"))) or 0.0
        if x is None or y is None or abs(x) > 100000 or abs(y) > 100000:
            return None
        from ..core.monster_liveness import row_alive

        if not row_alive(self, int(obj), int(hp), int(max_hp)):
            return None
        name_ptr = self.read_ptr(obj + self.parse_hex(self.cfg.get("monster_name_ptr_offset", "18C"))) or 0
        model_ptr = self.read_ptr(obj + self.parse_hex(self.cfg.get("monster_model_ptr_offset", "1C8"))) or 0
        from ..core.string_io import monster_name_encoding

        enc = monster_name_encoding(self.cfg)
        name = self.read_c_string(
            name_ptr, int(self.cfg.get("monster_name_max_len", 96)), enc
        )
        model = self.read_c_string(model_ptr, int(self.cfg.get("monster_model_max_len", 96)), "ascii")
        return MonsterRow(
            obj=int(obj),
            x=float(x),
            y=float(y),
            z=float(z),
            id=int(monster_id),
            hp=int(hp),
            max_hp=int(max_hp),
            level=int(level),
            name=name,
            model=model,
            seen_at=time.time(),
        )

    def refresh_monsters(self) -> list[MonsterRow]:
        now = time.time()
        if now - self.last_refresh_at < float(self.cfg.get("memory_refresh_interval_sec", 0.20)):
            return self.rows
        self.last_refresh_at = now
        fresh = []
        for row in self.rows:
            r = self._validate_monster(row.obj, strict=True) or self._validate_monster(row.obj, strict=False)
            if r:
                r.sx, r.sy = row.sx, row.sy
                r.seen_at = row.seen_at
                fresh.append(r)
        self.rows = fresh
        return self.rows

    def _validate_monster(self, obj: int, strict: bool = True) -> MonsterRow | None:
        v00 = self.read_i32(obj)
        v10 = self.read_i32(obj + 0x10)
        v28 = self.read_i32(obj + 0x28)
        alive00 = int(self.cfg.get("monster_alive_00", 16712972))
        alive28 = int(self.cfg.get("monster_alive_28", 16712828))
        dead28 = int(self.cfg.get("monster_dead_28", 16424276))
        if strict and v00 != alive00:
            return None
        if strict:
            if v10 != int(self.cfg.get("monster_type_10", 1084227584)):
                return None
            if v28 != alive28:
                return None
        else:
            # Some maps vary in secondary fields. Loose mode accepts either
            # stable marker, then relies on coordinates and HP sanity below.
            if v00 != alive00 and v28 not in (alive28, dead28):
                return None
        x = self.read_float(obj + self.parse_hex(self.cfg.get("monster_x_offset", "B0")))
        y = self.read_float(obj + self.parse_hex(self.cfg.get("monster_y_offset", "B4")))
        z = self.read_float(obj + self.parse_hex(self.cfg.get("monster_z_offset", "B8"))) or 0.0
        if x is None or y is None or abs(x) > 100000 or abs(y) > 100000:
            return None
        if not strict and abs(x) < 1 and abs(y) < 1:
            return None
        hp = self.read_u32(obj + self.parse_hex(self.cfg.get("monster_hp_offset", "564"))) or 0
        max_hp = self.read_u32(obj + self.parse_hex(self.cfg.get("monster_max_hp_offset", "940"))) or 0
        from ..core.monster_liveness import row_alive

        if not row_alive(self, int(obj), int(hp), int(max_hp)):
            return None
        level = self.read_u32(obj + self.parse_hex(self.cfg.get("monster_level_offset", "A00"))) or 0
        return MonsterRow(obj=obj, x=x, y=y, z=z, hp=int(hp), max_hp=int(max_hp), level=int(level), seen_at=time.time())

    def _is_dead_raw(self, obj: int) -> bool:
        """Instant OR on obj+0x00 / obj+0x28 death signatures (may flash while alive)."""
        v00 = self.read_i32(obj)
        v28 = self.read_i32(obj + 0x28)
        dead00 = int(self.cfg.get("monster_dead_00", 16486288))
        dead28 = int(self.cfg.get("monster_dead_28", 16424276))
        return v00 == dead00 or v28 == dead28

    def _dead_confirm_reads_needed(self) -> int:
        return max(1, int(self.cfg.get("monster_dead_confirm_reads", 3)))

    def _dead_confirm_sec_needed(self) -> float:
        return max(0.0, float(self.cfg.get("memory_death_confirm_sec", 0.45)))

    def _prune_dead_confirm_state(self, keep_obj: int | None = None) -> None:
        if len(self._dead_confirm_state) <= 128:
            return
        now = time.time()
        stale = [k for k, v in self._dead_confirm_state.items() if now - float(v.get("last_at", 0)) > 30.0]
        for k in stale:
            if keep_obj is not None and int(k) == int(keep_obj):
                continue
            self._dead_confirm_state.pop(k, None)

    def is_dead(self, obj: int) -> bool:
        """Debounced death: raw signature must hold for N reads and min duration."""
        obj_key = int(obj) & 0xFFFFFFFF
        if not obj_key:
            return False
        raw = bool(self._is_dead_raw(obj_key))
        if not raw:
            self._dead_confirm_state.pop(obj_key, None)
            return False

        now = time.time()
        ent = self._dead_confirm_state.get(obj_key)
        if ent is None:
            ent = {"streak": 1, "first_at": now, "last_at": now}
            self._dead_confirm_state[obj_key] = ent
        else:
            ent["streak"] = int(ent.get("streak", 0)) + 1
            ent["last_at"] = now

        need_reads = self._dead_confirm_reads_needed()
        need_sec = self._dead_confirm_sec_needed()
        streak = int(ent["streak"])
        elapsed = now - float(ent.get("first_at", now))
        if streak < need_reads:
            self._prune_dead_confirm_state(keep_obj=obj_key)
            return False
        if need_sec > 0 and elapsed < need_sec:
            self._prune_dead_confirm_state(keep_obj=obj_key)
            return False
        return True

    def is_alive_row(self, row: MonsterRow) -> bool:
        from ..core.monster_liveness import row_alive

        return row_alive(self, int(row.obj), int(row.hp), int(row.max_hp))

    def _dedupe(self, rows: list[MonsterRow]) -> list[MonsterRow]:
        out = []
        seen = set()
        for r in rows:
            key = (round(r.x, 1), round(r.y, 1))
            if key in seen:
                continue
            seen.add(key)
            out.append(r)
        return out

    def _dedupe_tree(self, rows: list[MonsterRow]) -> list[MonsterRow]:
        out: list[MonsterRow] = []
        seen: set[int] = set()
        for row in rows:
            key = int(row.id) if row.id else int(row.obj)
            if key in seen:
                continue
            seen.add(key)
            out.append(row)
        return out
