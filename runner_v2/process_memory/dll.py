# -*- coding: utf-8 -*-
from __future__ import annotations

import time
from typing import Any, Callable

from ..log_util import log_exception
from .types import MonsterRow


class ProcessMemoryDLL:
    def _pipe_call(self, fn: Callable[[], Any], default: Any = None, prefix: str = "[V2_MEM_PIPE]"):
        if not self.dll_injected or not self.pipe_client:
            return default
        try:
            return fn()
        except Exception as exc:
            log_exception(self.log, prefix, exc)
            return default

    # ---- DLL Injection Attack Channel ----

    def _try_inject_dll(self) -> bool:
        """尝试注入 DLL 并建立管道连接"""
        if self._closing:
            return False
        if self.dll_injected and self.pipe_client:
            return True
        now = time.time()
        if now - self.last_inject_attempt_at < self.inject_cooldown_sec:
            return False
        self.last_inject_attempt_at = now
        try:
            from ..m2_dll_injector import inject_dll, is_dll_injected
            from ..m2_pipe_client import M2PipeClient
            from ..config import resolve_path

            dll_path = resolve_path(self.cfg.get("dll_attack_path", ""))
            if not dll_path.exists():
                self.log(f"[V2_DLL] not found: {dll_path}")
                return False

            # 检查是否已注入（通过管道探测）
            if is_dll_injected(self.pid):
                self.log(f"[V2_DLL] already injected pid={self.pid}")
                timeout_ms = int(self.cfg.get("dll_attack_pipe_timeout_ms", 2000))
                scan_to = int(self.cfg.get("pipe_scan_monsters_timeout_ms", 2000))
                client = M2PipeClient(self.pid, self.log, timeout_ms, scan_timeout_ms=scan_to)
                rsp = client.ping() if client else None
                if rsp and rsp.ok:
                    self.pipe_client = client
                    self.dll_injected = True
                    self._dll_config_pending = True
                    self.log(f"[V2_DLL] pipe connected call_count={rsp.call_count}")
                    return True
                try:
                    client.close()
                except Exception as exc:
                    log_exception(self.log, "[V2_DLL] client.close", exc)
                self.log("[V2_DLL] pipe ping failed (already injected)")
                self.pipe_client = None
                self.dll_injected = False
                return False

            # 执行注入
            self.log(f"[V2_DLL] injecting pid={self.pid} dll={dll_path}")
            result = inject_dll(self.pid, dll_path)
            if not result.ok:
                self.log(f"[V2_DLL] injection failed: {result.error}")
                return False

            self.log("[V2_DLL] injection ok, connecting pipe...")

            timeout_ms = int(self.cfg.get("dll_attack_pipe_timeout_ms", 2000))
            scan_to = int(self.cfg.get("pipe_scan_monsters_timeout_ms", 2000))
            client = M2PipeClient(self.pid, self.log, timeout_ms, scan_timeout_ms=scan_to)
            connected = False
            for attempt in range(20):
                if self._closing:
                    try:
                        client.close()
                    except Exception as exc:
                        log_exception(self.log, "[V2_DLL] closing client.close", exc)
                    return False
                time.sleep(0.5)
                try:
                    rsp = client.ping()
                except Exception as ping_err:
                    log_exception(self.log, f"[V2_DLL] ping #{attempt + 1}", ping_err)
                    rsp = None
                if rsp and rsp.ok:
                    self.pipe_client = client
                    self.dll_injected = True
                    self._dll_config_pending = True
                    self.log(f"[V2_DLL] pipe connected call_count={rsp.call_count} (attempt #{attempt + 1})")
                    connected = True
                    break
                try:
                    client.close()
                except Exception as exc:
                    log_exception(self.log, "[V2_DLL] retry client.close", exc)
                scan_to = int(self.cfg.get("pipe_scan_monsters_timeout_ms", 2000))
            client = M2PipeClient(self.pid, self.log, timeout_ms, scan_timeout_ms=scan_to)

            if not connected:
                self.log("[V2_DLL] pipe connect failed after 20 retries (~10s)")
                self.pipe_client = None
                self.dll_injected = False
                return False

            return True

        except Exception as exc:
            log_exception(self.log, "[V2_DLL] inject", exc)
            self.pipe_client = None
            self.dll_injected = False
            return False

    def flush_dll_config(self, writer=None) -> bool:
        """经 PipeWriter 下发 DLL rate_limit（Bus V2）。注入后由 app 在 writer.start 后调用。"""
        if self._dll_config_applied and not self._dll_config_pending:
            return True
        if not self.pipe_client:
            return False

        rate_ms = int(self.cfg.get("dll_attack_rate_min_interval_ms", 280))
        rate_max = int(self.cfg.get("dll_attack_rate_max_per_minute", 240))

        if writer is not None and getattr(writer, "gateway", None):
            gw = writer.gateway

            def _apply() -> bool:
                return gw.set_rate_limit(rate_ms, rate_max)

            ok = bool(writer.run_pipe(_apply, timeout=3.0))
            if ok:
                self.log(f"[V2_DLL] set_rate_limit min_ms={rate_ms} max_min={rate_max} ok (writer)")
                self._dll_config_applied = True
                self._dll_config_pending = False
            else:
                self.log(f"[V2_DLL] set_rate_limit min_ms={rate_ms} max_min={rate_max} FAILED (writer)")
            return ok

        return self._apply_dll_config_direct()

    def _apply_dll_config_direct(self) -> bool:
        """仅当 Writer 尚未启动时的回退（应尽量避免）。"""
        if not self.pipe_client:
            self.log("[V2_DLL] set_rate_limit: no pipe_client, skip")
            return False

        rate_ms = int(self.cfg.get("dll_attack_rate_min_interval_ms", 280))
        rate_max = int(self.cfg.get("dll_attack_rate_max_per_minute", 240))
        rsp = self.pipe_client.set_rate_limit(rate_ms, rate_max)
        ok = bool(rsp and rsp.ok)
        if ok:
            self.log(
                f"[V2_DLL] set_rate_limit min_ms={rate_ms} max_min={rate_max} ok "
                f"(direct WARN: use flush_dll_config(writer))"
            )
            self._dll_config_applied = True
            self._dll_config_pending = False
        else:
            self.log(f"[V2_DLL] set_rate_limit min_ms={rate_ms} max_min={rate_max} FAILED (direct)")
        return ok

    def _attack_via_pipe(self, target_id: int, skill_id: int, flag: int) -> int | None:
        """通过 DLL 管道通道调用攻击函数（SetTimer 方式）"""
        if not self.pipe_client:
            if not self._try_inject_dll():
                self.log(f"[V2_DLL_PIPE] no pipe_client, inject failed target_id={target_id}")
                return None

        try:
            rsp = self.pipe_client.attack(int(target_id), int(skill_id), int(flag))
            if rsp is None:
                self.log(f"[V2_DLL_PIPE] no response, connection lost target_id={target_id}")
                self.dll_injected = False
                self.pipe_client = None
                return None

            if rsp.rate_limited:
                self.log(f"[V2_DLL_PIPE] rate limited call_count={rsp.call_count} target_id={target_id}")
                return None

            if rsp.not_ready:
                self.log(f"[V2_DLL_PIPE] attack function not ready target_id={target_id}")
                return None

            if not rsp.ok:
                self.log(f"[V2_DLL_PIPE] SetTimer error status={rsp.status} result={rsp.result} target_id={target_id}")
                return None

            self.log(f"[V2_DLL_PIPE] SetTimer attack ok target_id={target_id} result={rsp.result}")
            return int(rsp.result)

        except Exception as exc:
            log_exception(self.log, "[V2_DLL_PIPE] attack", exc)
            return None

    def _attack_via_pipe_direct(self, target_id: int, skill_id: int, flag: int) -> int | None:
        """通过 DLL 管道通道直接调用 DIRECT thiscall 攻击函数（不经过 SetTimer）"""
        if not self.pipe_client:
            if not self._try_inject_dll():
                self.log(f"[V2_DLL_PIPE_DIRECT] no pipe_client, inject failed target_id={target_id}")
                return None

        try:
            rsp = self.pipe_client.attack_direct_now(int(target_id), int(skill_id), int(flag))
            if rsp is None:
                self.log(f"[V2_DLL_PIPE_DIRECT] no response, connection lost target_id={target_id}")
                self.dll_injected = False
                self.pipe_client = None
                return None

            if rsp.not_ready:
                self.log(f"[V2_DLL_PIPE_DIRECT] attack function not ready target_id={target_id}")
                return None

            if not rsp.ok:
                self.log(f"[V2_DLL_PIPE_DIRECT] error status={rsp.status} result={rsp.result} target_id={target_id}")
                return None

            self.log(f"[V2_DLL_PIPE_DIRECT] attack ok target_id={target_id} result={rsp.result}")
            return int(rsp.result)

        except Exception as exc:
            log_exception(self.log, "[V2_DLL_PIPE_DIRECT] attack", exc)
            return None

    def _scan_monsters_via_pipe(self) -> list[MonsterRow] | None:
        """通过 DLL 管道通道扫描怪物树"""
        try:
            rsp = self.pipe_client.scan_monsters()
            if not rsp.ok:
                return None

            rows = []
            for md in rsp.monsters:
                row = MonsterRow(
                    obj=int(md.obj),
                    x=float(md.x),
                    y=float(md.y),
                    z=float(md.z),
                    id=int(md.id),
                    hp=int(md.hp),
                    max_hp=int(md.max_hp),
                    level=int(md.level),
                    name=md.name,
                    seen_at=time.time(),
                )
                rows.append(row)

            self.rows = self._dedupe_tree(rows)
            self.last_scan_debug = {"source": "dll_pipe", "count": len(self.rows)}
            return self.rows

        except Exception as exc:
            log_exception(self.log, "[V2_DLL_PIPE] scan", exc)
            return None

    def _read_player_via_pipe(self) -> tuple[float, float] | None:
        """通过 DLL 管道通道读取玩家坐标"""
        try:
            pd = self.pipe_client.read_player()
            if pd is None:
                return None
            self._log_player_result(
                f"ok source=dll_pipe xy=({pd.x:.1f},{pd.y:.1f}) pid={pd.player_id}"
            )
            return pd.x, pd.y
        except Exception as exc:
            log_exception(self.log, "[V2_DLL_PIPE] read_player", exc)
            return None

    # ---- DLL Quiz / Pickup ----

    def quiz_state(self):
        """通过 DLL 查询答题状态（内存直读，不阻塞）"""
        return self._pipe_call(lambda: self.pipe_client.quiz_state(), None)

    def scan_ground_items(self):
        """通过 DLL 扫描地上物品"""
        return self._pipe_call(lambda: self.pipe_client.scan_ground_items(), None)

    def ground_pickup(self, ground_id: int) -> bool:
        """通过 DLL 拾取地上物品"""
        return bool(
            self._pipe_call(
                lambda: self.pipe_client.ground_pickup(int(ground_id)),
                False,
            )
        )

    def scan_inventory(self):
        """通过 DLL 扫描背包"""
        return self._pipe_call(lambda: self.pipe_client.scan_inventory(), None)

    def read_fingerprint(self):
        """读取 PathFind 地图指纹"""
        return self._pipe_call(lambda: self.pipe_client.read_fingerprint(), None)

    def move_to(self, x: float, y: float, z: float = 0) -> bool:
        """移动角色到指定世界坐标"""
        return bool(self._pipe_call(lambda: self.pipe_client.move_to(x, y, z), False))

    def use_item_self(self, mode: int = 0, slot: int = 0, item_id: int = 0) -> bool:
        """通过 DLL 对自身使用物品"""
        return bool(
            self._pipe_call(
                lambda: self.pipe_client.use_item_self(int(mode), int(slot), int(item_id)),
                False,
            )
        )

    def trade_check(self):
        """检查NPC交易会话是否已打开"""
        return self._pipe_call(lambda: self.pipe_client.trade_check(), (False, 0))

    def trade_sell(self, slot_index: int, count: int = 1) -> bool:
        """按背包槽位出售物品"""
        return bool(
            self._pipe_call(
                lambda: self.pipe_client.trade_sell(int(slot_index), int(count)),
                False,
            )
        )

    def trade_buy(self, item_no: int, count: int = 1) -> bool:
        """从商店购买物品"""
        return bool(
            self._pipe_call(
                lambda: self.pipe_client.trade_buy(int(item_no), int(count)),
                False,
            )
        )

    def npc_reply(self, reply_index: int) -> bool:
        """向NPC对话框发送回复索引"""
        return bool(
            self._pipe_call(
                lambda: self.pipe_client.npc_reply(int(reply_index)),
                False,
            )
        )

