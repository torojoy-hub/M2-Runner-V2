# -*- coding: utf-8 -*-
"""
potion.py — 角色 HP/MP 自动用药（独立常驻服务）

与战斗、答题、补给状态机解耦：
- 独立后台线程按固定间隔检查
- 不依赖 CoreCombatEngine 主循环；独立线程 + PipeWriter
- 背包扫描优先 ReadProcessMemory（不占管道锁），用药走 instance_id 路径
"""
from __future__ import annotations

from .log_util import log_exception, log_exception_module, log_exception_module, log_exception_module, log_exception_module

import threading
import time
from typing import Callable

# 常见红药 config_id（背包可能是丸/水/粉）
DEFAULT_HP_POTION_IDS = (20158, 20159, 20157)


class PotionManager:
    def __init__(self, log: Callable[[str], None], get_cfg: Callable[[], dict], mem, writer=None):
        self.log = log
        self.get_cfg = get_cfg
        self.mem = mem
        self.writer = writer
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_use_at = 0.0
        self._last_skip_log_at = 0.0
        self._last_status_log_at = 0.0

    @property
    def cfg(self) -> dict:
        return self.get_cfg()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="RunnerV2Potion", daemon=True)
        self._thread.start()
        self.log("[V2_POTION] service started (independent thread)")

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.5)
            self._thread = None
        self.log("[V2_POTION] service stopped")

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception as exc:
                log_exception(self.log, "[V2_POTION] tick", exc)
            wait_sec = float(self.cfg.get("auto_potion_check_interval_sec", 1.5))
            if self._stop.wait(max(0.2, wait_sec)):
                break

    def tick(self) -> None:
        if not bool(self.cfg.get("auto_potion_enabled", True)):
            return
        if not self.mem:
            self._skip_log("[V2_POTION] skip: no mem", 5.0)
            return

        now = time.time()
        use_cd = float(self.cfg.get("auto_potion_use_cooldown_sec", 2.0))
        if now - self._last_use_at < use_cd:
            return

        hp_threshold = int(self.cfg.get("hp_threshold", 150))
        mp_threshold = int(self.cfg.get("mp_threshold", 50))
        hp_potion_ids = self._hp_potion_ids()
        mp_potion_id = self._parse_item_config_id(
            self.cfg.get("mp_potion_config_id", self.cfg.get("supply_mp_item_id", 20162)),
            20162,
        )

        hp_mp = self.mem.read_hp_mp()
        if not hp_mp:
            self._skip_log("[V2_POTION] skip: read_hp_mp failed", 5.0)
            return
        player_hp, player_mp = hp_mp
        if now - self._last_status_log_at >= float(self.cfg.get("auto_potion_status_log_sec", 10.0)):
            self._last_status_log_at = now
            self.log(
                f"[V2_POTION] status HP={player_hp}/{hp_threshold} MP={player_mp}/{mp_threshold}"
            )

        items = self._scan_inventory()
        if not items:
            self._skip_log("[V2_POTION] skip: no items in inventory", 10.0)
            return

        need_hp = player_hp > 0 and player_hp < hp_threshold
        need_mp = player_mp > 0 and player_mp < mp_threshold

        if need_hp:
            item = self._find_potion_item(items, hp_potion_ids)
            if item:
                if not self.writer or not self.writer.gateway:
                    self._skip_log("[V2_POTION] skip: no PipeWriter", 5.0)
                else:
                    iid = int(item.get("instance_id", 0))
                    cid = int(item.get("config_id", 0))
                    ok, detail = self._use_potion("HP", cid, iid, player_hp)
                    self.log(
                        f"[V2_POTION] HP {player_hp}<{hp_threshold} cfg=0x{cid:04X} "
                        f"inst=0x{iid:08X} {detail}"
                    )
                    if ok:
                        self._last_use_at = now
                        return
            else:
                self._skip_log(
                    f"[V2_POTION] HP low but no red potion in bag (want {hp_potion_ids})",
                    15.0,
                )

        if need_mp:
            item = self._find_potion_item(items, (mp_potion_id,))
            if not item:
                self._skip_log(
                    f"[V2_POTION] MP low but no blue potion cfg=0x{mp_potion_id:04X} in bag",
                    15.0,
                )
                return
            if not self.writer or not self.writer.gateway:
                self._skip_log("[V2_POTION] skip: no PipeWriter", 5.0)
                return
            iid = int(item.get("instance_id", 0))
            cid = int(item.get("config_id", 0))
            ok, detail = self._use_potion("MP", cid, iid, player_mp)
            self.log(
                f"[V2_POTION] MP {player_mp}<{mp_threshold} cfg=0x{cid:04X} "
                f"inst=0x{iid:08X} {detail}"
            )
            if ok:
                self._last_use_at = now

    def _find_potion_item(self, items: list[dict], config_ids: tuple[int, ...]) -> dict | None:
        id_set = set(int(x) for x in config_ids)
        for item in items:
            cid = int(item.get("config_id", 0))
            if cid not in id_set:
                continue
            if int(item.get("count", 0)) <= 0 and cid:
                continue
            if int(item.get("instance_id", 0)) <= 0:
                continue
            return item
        return None

    def _scan_inventory(self) -> list[dict]:
        """优先 RPM 扫描（不占管道），失败再 fallback 管道"""
        if not self.mem:
            return []
        items: list[dict] = []
        try:
            lib = self.mem.scan_inventory_libmem()
            if lib:
                items = [
                    {
                        "config_id": int(it.get("config_id", 0)),
                        "instance_id": int(it.get("instance_id", 0)),
                        "count": int(it.get("count", 0)),
                    }
                    for it in lib
                    if int(it.get("config_id", 0))
                ]
                if items:
                    return items
        except Exception as exc:
            log_exception(self.log, "[V2_POTION] libmem scan", exc)

        return items

    def _use_potion(
        self,
        kind: str,
        config_id: int,
        instance_id: int,
        value_before: int,
    ) -> tuple[bool, str]:
        if not self.writer or not self.writer.gateway:
            return False, "path=none pipe_ok=False reason=no_writer"

        cid = int(config_id) & 0xFFFFFFFF
        iid = int(instance_id) & 0xFFFFFFFF
        if iid <= 0:
            return False, "path=none pipe_ok=False reason=no_instance_id"

        verify_delay = float(self.cfg.get("auto_potion_verify_delay_sec", 0.5))
        use_action_first = bool(self.cfg.get("auto_potion_use_action_first", False))
        gw = self.writer.gateway

        def _do_use() -> tuple[bool, str]:
            ok = False
            pth = "instance"
            if use_action_first:
                ok = gw.use_item_action(cid)
                pth = "action"
            if not ok:
                ok = gw.use_item_self(iid)
                pth = "instance"
            if not ok and not use_action_first:
                ok = gw.use_item_action(cid)
                pth = "action_fallback"
            return ok, pth

        result = self.writer.run_pipe(_do_use, timeout=3.0)
        if result is None:
            return False, "path=writer timeout pipe_ok=False"
        pipe_ok, path = result

        if not pipe_ok:
            return False, f"path={path} pipe_ok=False"

        time.sleep(max(0.2, verify_delay))
        after = self.mem.read_hp_mp() if self.mem else None
        if not after:
            return False, f"path={path} pipe_ok=True verify=read_failed"

        hp_after, mp_after = after
        if kind == "HP":
            verified = hp_after > value_before
            after_val = hp_after
        else:
            verified = mp_after > value_before
            after_val = mp_after

        return (
            verified,
            f"path={path} pipe_ok=True verify {kind.lower()}_before={value_before} "
            f"{kind.lower()}_after={after_val} ok={verified}",
        )

    def _hp_potion_ids(self) -> tuple[int, ...]:
        raw = self.cfg.get("hp_potion_config_ids")
        if isinstance(raw, (list, tuple)) and raw:
            ids = []
            for v in raw:
                try:
                    ids.append(int(v, 0) if isinstance(v, str) else int(v))
                except (TypeError, ValueError):
                    continue
            if ids:
                return tuple(ids)
        primary = self._parse_item_config_id(
            self.cfg.get("hp_potion_config_id", self.cfg.get("supply_hp_item_id", 20158)),
            20158,
        )
        out = [primary]
        for fallback in DEFAULT_HP_POTION_IDS:
            if fallback not in out:
                out.append(fallback)
        return tuple(out)

    @staticmethod
    def _parse_item_config_id(value, default: int) -> int:
        try:
            s = str(value).strip()
            if not s:
                return int(default)
            return int(s, 0)
        except Exception as exc:
            log_exception_module("[V2_POTION] parse_item_id", exc, key="potion_parse_id")
            return int(default)

    def _skip_log(self, msg: str, interval: float) -> None:
        now = time.time()
        if now - self._last_skip_log_at >= interval:
            self._last_skip_log_at = now
            self.log(msg)
