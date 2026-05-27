# -*- coding: utf-8 -*-
"""Ground pickup shellcode + scan/pick (bus_v2 / PipeWriter)."""
from __future__ import annotations

import struct
import time
from typing import Any, Callable

from .core.offsets import DEFAULT_GAME_IMAGE_BASE, GroundPickupCall, StaticRVA
from .item_table import is_allowed as _item_is_allowed, match_blocked as _item_is_blocked
from .log_util import log_exception
from .pickup_events import filter_items_near_death
from .win_process import (
    PROCESS_ACCESS_SHELLCODE,
    alloc_remote_executable,
    close_handle,
    free_remote,
    open_process,
)


class PickupHelper:
    def __init__(self, log: Callable[[str], None]):
        self.log = log
        self.on_pickup_ok: Callable[[], None] | None = None
        self._shellcode_addr = 0
        self._shell_pid = 0
        self._picked_items: dict[int, float] = {}
        self._fail_counts: dict[int, int] = {}
        self._blacklist: dict[int, float] = {}
        self._low_space_log_at = 0.0

    def setup_shellcode(self, mem: Any, writer: Any = None) -> None:
        cfg = getattr(mem, "cfg", {}) or {} if mem else {}
        if not bool(cfg.get("pickup_use_remote_shellcode", False)):
            self.log(
                "[V2_PICKUP_SHELL] remote shellcode disabled — DLL internal pickup only"
            )
            return
        if self._shellcode_addr or not mem or not mem.pid:
            return
        pid = int(mem.pid)
        h = open_process(pid, PROCESS_ACCESS_SHELLCODE)
        if not h:
            self.log("[V2_PICKUP_SHELL] OpenProcess FAIL (minimal access)")
            return
        try:
            shellcode = self._build_shellcode()
            addr = alloc_remote_executable(h, shellcode, log=self.log)
            if not addr:
                return
            self._shellcode_addr = addr
            self._shell_pid = pid
            self.log(f"[V2_PICKUP_SHELL] allocated at 0x{self._shellcode_addr:x}")

            if writer and writer.gateway:
                rsp = writer.run_pipe(
                    lambda: writer.gateway.set_pickup_shellcode(self._shellcode_addr),
                    timeout=3.0,
                )
                if rsp == 1:
                    self.log(
                        f"[V2_PICKUP_SHELL] DLL accepted shellcode 0x{self._shellcode_addr:x}"
                    )
                elif rsp == 0:
                    self.log(
                        f"[V2_PICKUP_SHELL] DLL rejected 0x{self._shellcode_addr:x} "
                        f"(not executable — pickup disabled)"
                    )
                    self._shellcode_addr = 0
                else:
                    self.log(f"[V2_PICKUP_SHELL] pipe set_pickup_shellcode failed rsp={rsp}")
            else:
                self.log("[V2_PICKUP_SHELL] WARN: no writer, skip set_pickup_shellcode")
        except Exception as e:
            log_exception(self.log, "[V2_PICKUP_SHELL]", e)
        finally:
            close_handle(h)

    def reset_session(self) -> None:
        self._picked_items.clear()
        self._fail_counts.clear()
        self._blacklist.clear()
        self._low_space_log_at = 0.0

    def cleanup_shellcode(self) -> None:
        self.reset_session()
        if not self._shellcode_addr:
            return
        h = open_process(self._shell_pid, PROCESS_ACCESS_SHELLCODE)
        if h:
            try:
                free_remote(h, self._shellcode_addr)
            finally:
                close_handle(h)
        self._shellcode_addr = 0
        self._shell_pid = 0

    def auto_pickup_allowed(self, gw: Any, cfg: dict, now: float | None = None) -> bool:
        """背包空余 >= pickup_min_free_slots 时才允许调度自动拾取。"""
        if not bool(cfg.get("auto_pickup_enabled", False)):
            return False
        return self._inventory_has_free_slots(gw, cfg, now or time.time())

    def pickup_local_at_death(
        self,
        gw: Any,
        cfg: dict,
        *,
        death_x: float,
        death_y: float,
        now: float,
        log_scan: Callable[[str], None] | None = None,
    ) -> int:
        """One scan_ground; pick items within death radius only (P4-B)."""
        self._expire_pickup_state(now)
        emit = log_scan or self.log

        if not self._inventory_has_free_slots(gw, cfg, now):
            return 0

        radius = float(cfg.get("pickup_death_radius", 100.0))
        max_items = max(1, int(cfg.get("pickup_max_items_per_death", 5)))
        item_allow_names = cfg.get("item_allow_names", []) or []
        item_block_names = cfg.get("item_block_names", []) or []
        verify_delay = min(
            float(cfg.get("pickup_verify_delay_sec", 0.25)),
            float(cfg.get("pickup_verify_delay_max_sec", 0.12)),
        )
        max_try = max(1, int(cfg.get("pickup_max_attempts", 3)))

        try:
            ground = gw.scan_ground_items()
            if not ground or not ground.ok or not ground.items:
                emit(f"[V2_PICKUP_SCAN_LOCAL] radius={radius:.0f} hits=0")
                return 0

            local = filter_items_near_death(
                ground.items,
                death_x=death_x,
                death_y=death_y,
                radius=radius,
            )
            emit(f"[V2_PICKUP_SCAN_LOCAL] radius={radius:.0f} hits={len(local)}")
            if not local:
                return 0

            def _death_dist_sq(item) -> float:
                dx = float(item.x) - float(death_x)
                dy = float(item.y) - float(death_y)
                return dx * dx + dy * dy

            local.sort(key=_death_dist_sq)
            picked = 0
            for item in local:
                if picked >= max_items:
                    break
                gid = int(getattr(item, "ground_id", 0) or 0)
                if not gid or gid in self._picked_items or self._is_blacklisted(gid, now):
                    continue
                cfg_id = int(getattr(item, "config_id", 0) or 0)
                if _item_is_blocked(cfg_id, item_block_names):
                    continue
                if not _item_is_allowed(cfg_id, item_allow_names):
                    continue
                if not gw.ground_pickup(gid):
                    self._record_pickup_fail(gid, now, cfg, max_try)
                    continue
                if verify_delay > 0:
                    time.sleep(verify_delay)
                if self._ground_item_still_present(gw, gid):
                    self._record_pickup_fail(gid, now, cfg, max_try)
                    continue
                self._picked_items[gid] = now
                self._fail_counts.pop(gid, None)
                self._blacklist.pop(gid, None)
                picked += 1
                self.log(
                    f"[V2_PICKUP] ok gid={gid:08X} cfg=0x{cfg_id:04X} "
                    f"death_dist={_death_dist_sq(item):.0f}"
                )
                if self.on_pickup_ok:
                    try:
                        self.on_pickup_ok()
                    except Exception as e:
                        log_exception(self.log, "[V2_PICKUP] on_pickup_ok", e)
            return picked
        except Exception as e:
            log_exception(self.log, "[V2_PICKUP] local_at_death", e)
        return 0

    def pickup_once_via_gateway(self, gw: Any, cfg: dict, now: float) -> bool:
        """仅在 PipeWriter 线程调用。"""
        self._expire_pickup_state(now)

        if not self._inventory_has_free_slots(gw, cfg, now):
            return False

        item_allow_names = cfg.get("item_allow_names", []) or []
        item_block_names = cfg.get("item_block_names", []) or []
        max_dist_sq = int(cfg.get("pickup_max_dist_sq", 250000))
        max_try = max(1, int(cfg.get("pickup_max_attempts", 3)))
        verify_delay = min(
            float(cfg.get("pickup_verify_delay_sec", 0.25)),
            float(cfg.get("pickup_verify_delay_max_sec", 0.12)),
        )

        try:
            ground = gw.scan_ground_items()
            if not ground or not ground.ok or not ground.items:
                return False
            nearest = None
            nearest_dsq = max_dist_sq + 1
            for item in ground.items:
                gid = item.ground_id
                if not gid or gid in self._picked_items or self._is_blacklisted(gid, now):
                    continue
                cfg_id = item.config_id
                if _item_is_blocked(cfg_id, item_block_names):
                    continue
                if not _item_is_allowed(cfg_id, item_allow_names):
                    continue
                if item.dist_sq < nearest_dsq:
                    nearest = item
                    nearest_dsq = item.dist_sq
            if not nearest or nearest_dsq > max_dist_sq:
                return False

            gid = int(nearest.ground_id)
            if not gw.ground_pickup(gid):
                self._record_pickup_fail(gid, now, cfg, max_try)
                n = self._fail_counts.get(gid, 0)
                self.log(
                    f"[V2_PICKUP] FAIL pipe gid={gid:08X} cfg=0x{nearest.config_id:04X} "
                    f"try={n}/{max_try}"
                )
                return False

            if verify_delay > 0:
                time.sleep(verify_delay)

            if self._ground_item_still_present(gw, gid):
                self._record_pickup_fail(gid, now, cfg, max_try)
                n = self._fail_counts.get(gid, 0)
                self.log(
                    f"[V2_PICKUP] FAIL still on ground gid={gid:08X} "
                    f"cfg=0x{nearest.config_id:04X} try={n}/{max_try}"
                )
                return False

            self._picked_items[gid] = now
            self._fail_counts.pop(gid, None)
            self._blacklist.pop(gid, None)
            self.log(
                f"[V2_PICKUP] ok gid={gid:08X} cfg=0x{nearest.config_id:04X} "
                f"dsq={nearest.dist_sq}"
            )
            if self.on_pickup_ok:
                try:
                    self.on_pickup_ok()
                except Exception as e:
                    log_exception(self.log, "[V2_PICKUP] on_pickup_ok", e)
            return True
        except Exception as e:
            log_exception(self.log, "[V2_PICKUP]", e)
        return False

    @staticmethod
    def _ground_item_still_present(gw: Any, gid: int) -> bool:
        ground = gw.scan_ground_items()
        if not ground or not getattr(ground, "ok", False):
            return False
        want = int(gid)
        for item in ground.items or []:
            if int(getattr(item, "ground_id", 0) or 0) == want:
                return True
        return False

    def _expire_pickup_state(self, now: float) -> None:
        expired = [k for k, t in self._picked_items.items() if now - t > 120.0]
        for k in expired:
            self._picked_items.pop(k, None)
        expired_bl = [k for k, t in self._blacklist.items() if t <= now]
        for k in expired_bl:
            self._blacklist.pop(k, None)

    def _is_blacklisted(self, gid: int, now: float) -> bool:
        until = self._blacklist.get(int(gid))
        return bool(until and until > now)

    def _record_pickup_fail(
        self, gid: int, now: float, cfg: dict, max_try: int | None = None
    ) -> None:
        gid = int(gid)
        limit = max(1, int(max_try or cfg.get("pickup_max_attempts", 3)))
        n = self._fail_counts.get(gid, 0) + 1
        self._fail_counts[gid] = n
        if n >= limit:
            sec = float(cfg.get("pickup_fail_blacklist_sec", 600.0))
            self._blacklist[gid] = now + max(30.0, sec)
            self._fail_counts.pop(gid, None)
            self.log(
                f"[V2_PICKUP] blacklist gid={gid:08X} after {limit} failed attempts "
                f"({sec:.0f}s)"
            )

    def _inventory_has_free_slots(self, gw: Any, cfg: dict, now: float) -> bool:
        cap = max(1, int(cfg.get("pickup_inventory_capacity", 256)))
        min_free = max(0, int(cfg.get("pickup_min_free_slots", 6)))
        try:
            inv = gw.scan_inventory()
            if not inv or not getattr(inv, "ok", False):
                return True
            occupied = len(inv.items or [])
            free = cap - occupied
            if free >= min_free:
                return True
            if now - self._low_space_log_at >= 20.0:
                self._low_space_log_at = now
                self.log(
                    f"[V2_PICKUP] auto pickup OFF: free={free} < {min_free} "
                    f"(occupied={occupied}/{cap})"
                )
            return False
        except Exception as e:
            log_exception(self.log, "[V2_PICKUP] inventory scan", e)
            return True

    @staticmethod
    def _build_shellcode() -> bytes:
        game_base = int(DEFAULT_GAME_IMAGE_BASE)
        stage_off = int(StaticRVA.STAGE)
        pickup_func = game_base + int(GroundPickupCall.TAKE_GROUND_ITEM_RVA)
        stage_abs = game_base + stage_off
        code = bytearray()

        def e(b):
            code.append(b & 0xFF)

        def e32(v):
            code.extend(struct.pack("<I", v & 0xFFFFFFFF))

        e(0xA1)
        e32(stage_abs)
        e(0x85)
        e(0xC0)
        jz1 = len(code)
        e(0x74)
        e(0)
        e(0x8B)
        e(0x48)
        e(0x48)
        e(0x85)
        e(0xC9)
        jz2 = len(code)
        e(0x74)
        e(0)
        e(0xFF)
        e(0x74)
        e(0x24)
        e(0x04)
        e(0xB8)
        e32(pickup_func)
        e(0xFF)
        e(0xD0)
        e(0xC2)
        e(0x04)
        e(0x00)
        code[jz1 + 1] = len(code) - jz1 - 2
        code[jz2 + 1] = len(code) - jz2 - 2
        e(0x33)
        e(0xC0)
        e(0xC2)
        e(0x04)
        e(0x00)
        return bytes(code)
