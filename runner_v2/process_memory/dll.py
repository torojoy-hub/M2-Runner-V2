# -*- coding: utf-8 -*-
from __future__ import annotations

import time
import struct
from typing import Any, Callable

from ..log_util import log_exception
from .types import MonsterRow


class ProcessMemoryDLL:
    def _log_dll_file_info(self, dll_path, *, attack_path: str | None = None) -> None:
        try:
            st = dll_path.stat()
            mtime = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))
            pe_time = "?"
            with dll_path.open("rb") as f:
                head = f.read(0x1000)
            if len(head) >= 0x40:
                pe_off = struct.unpack_from("<I", head, 0x3C)[0]
                if pe_off + 12 <= len(head):
                    ts = struct.unpack_from("<I", head, pe_off + 8)[0]
                    pe_time = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))
            ap = attack_path if attack_path is not None else "?"
            self.log(
                f"[V2_DLL] file mtime={mtime} pe={pe_time} "
                f"size={int(st.st_size)} attack_path={ap} path={dll_path}"
            )
        except Exception as exc:
            log_exception(self.log, "[V2_DLL] file_info", exc)

    def _fatal_dll_route_mismatch(self) -> None:
        self._dll_route_ok = False
        self.log(
            "[V2_FATAL] attack_path=timer_wrapper_0522 but DLL route is not timer wrapper; "
            "rebuild/restart game required"
        )

    def _apply_dll_route_check(self, route: str | None, *, build_ok: bool) -> bool:
        from ..core.attack_profile import ATTACK_PATH_MAINLINE, mainline_dll_route_ok, resolve_attack_path

        if resolve_attack_path(self.cfg) != ATTACK_PATH_MAINLINE:
            self._dll_route_ok = True
            return True
        if build_ok and mainline_dll_route_ok(route):
            self._dll_route_ok = True
            return True
        self._fatal_dll_route_mismatch()
        return False

    def _log_dll_build_info(self) -> bool:
        client = getattr(self, "pipe_client", None)
        if not client or not hasattr(client, "build_info"):
            from ..core.attack_profile import ATTACK_PATH_MAINLINE, resolve_attack_path

            if resolve_attack_path(self.cfg) == ATTACK_PATH_MAINLINE:
                self.log("[V2_DLL] build info unsupported (old DLL; rebuild/reinject required)")
                self._fatal_dll_route_mismatch()
            return False
        try:
            info = client.build_info()
        except Exception as exc:
            log_exception(self.log, "[V2_DLL] build_info", exc)
            self._fatal_dll_route_mismatch()
            return False
        if info and getattr(info, "ok", False):
            self.log(
                "[V2_DLL] build "
                f"{info.build_date} {info.build_time} "
                f"file={info.build_file or '?'} route={info.route or '?'}"
            )
            return self._apply_dll_route_check(info.route, build_ok=True)
        self.log("[V2_DLL] build info unsupported (old DLL; rebuild/reinject required)")
        return self._apply_dll_route_check(None, build_ok=False)

    @property
    def dll_route_ok(self) -> bool | None:
        return self._dll_route_ok

    def ensure_dll_attack_route(self) -> bool:
        """Inject if needed, read build_info, validate timer wrapper route."""
        if self._dll_route_ok is False:
            return False
        if self._dll_route_ok is True:
            return True
        if not self.pipe_client:
            self._try_inject_dll()
        if self._dll_route_ok is False:
            return False
        return True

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
            from ..config import audit_production_dll_path, resolve_path
            from ..core.attack_profile import resolve_attack_path

            for err in audit_production_dll_path(self.cfg):
                self.log(f"[V2_DLL] WARN config dll_attack_path: {err}")

            dll_path = resolve_path(self.cfg.get("dll_attack_path", ""))
            if not dll_path.exists():
                self.log(f"[V2_DLL] not found: {dll_path}")
                return False

            attack_path = resolve_attack_path(self.cfg)
            self._log_dll_file_info(dll_path, attack_path=attack_path)

            if is_dll_injected(self.pid):
                timeout_ms = int(self.cfg.get("dll_attack_pipe_timeout_ms", 2000))
                scan_to = int(self.cfg.get("pipe_scan_monsters_timeout_ms", 2000))
                client = M2PipeClient(self.pid, self.log, timeout_ms, scan_timeout_ms=scan_to)
                rsp = client.ping() if client else None
                if not rsp or not rsp.ok:
                    try:
                        client.close()
                    except Exception as exc:
                        log_exception(self.log, "[V2_DLL] client.close", exc)
                    self.log(
                        f"[V2_DLL] TEST_INVALID WARN already_injected pid={self.pid} — "
                        f"pipe ping failed; exit game and reinject"
                    )
                    self.pipe_client = None
                    self.dll_injected = False
                    return False

                info = None
                try:
                    info = client.build_info()
                except Exception as exc:
                    log_exception(self.log, "[V2_DLL] build_info", exc)

                from ..core.attack_profile import mainline_dll_route_ok, resolve_attack_path
                from ..core.dll_ops import verify_pipe_build_matches_disk

                route_ok = mainline_dll_route_ok(getattr(info, "route", None) if info else None)
                if resolve_attack_path(self.cfg) != "timer_wrapper_0522":
                    route_ok = True

                ok_match, reason = verify_pipe_build_matches_disk(
                    info, dll_path, route_ok=route_ok
                )
                if ok_match and info:
                    self.pipe_client = client
                    self.dll_injected = True
                    self._dll_config_pending = True
                    self.log(
                        f"[V2_DLL] attached existing dll "
                        f"build={info.build_date} {info.build_time} "
                        f"route={info.route or '?'} verified"
                    )
                    self._apply_dll_route_check(info.route, build_ok=True)
                    return True

                try:
                    client.close()
                except Exception as exc:
                    log_exception(self.log, "[V2_DLL] client.close", exc)
                self.log(
                    f"[V2_DLL] TEST_INVALID WARN already_injected pid={self.pid} — "
                    f"reason={reason}; in-process DLL may not match disk file={dll_path.name}; "
                    f"exit game_m2.exe, rebuild if needed, restart game and Runner"
                )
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
                    self._log_dll_build_info()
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
        """经 PipeWriter 下发 DLL rate_limit + attack path knobs（Bus V2）。"""
        if self._dll_route_ok is False:
            return False
        if self._dll_config_applied and not self._dll_config_pending:
            return True
        if not self.pipe_client:
            return False

        from ..core.attack_profile import ATTACK_PATH_MAINLINE, attack_path_profile, resolve_attack_path

        prof = attack_path_profile(self.cfg)
        rate_ms = int(prof["rate_min_ms"])
        rate_max = int(prof["rate_max_per_minute"])
        path = resolve_attack_path(self.cfg)

        if writer is not None and getattr(writer, "gateway", None):
            gw = writer.gateway

            def _apply() -> bool:
                ok_rate = gw.set_rate_limit(rate_ms, rate_max)
                ok_mode = gw.set_attack_mode(int(self.cfg.get("dll_attack_mode", 0)))
                ok_off = gw.set_attack_offset(int(self.cfg.get("dll_attack_offset", 0x292F50)))
                return bool(ok_rate and ok_mode and ok_off)

            ok = bool(writer.run_pipe(_apply, timeout=3.0))
            if ok:
                self.log(
                    f"[V2_DLL] attack_path={path} set_rate_limit min_ms={rate_ms} "
                    f"max_min={rate_max} ok (writer)"
                )
                self._dll_config_applied = True
                self._dll_config_pending = False
            else:
                self.log(f"[V2_DLL] flush_dll_config FAILED path={path} (writer)")
            return ok

        return self._apply_dll_config_direct()

    def _apply_dll_config_direct(self) -> bool:
        """仅当 Writer 尚未启动时的回退（应尽量避免）。"""
        if not self.pipe_client:
            self.log("[V2_DLL] set_rate_limit: no pipe_client, skip")
            return False

        from ..core.attack_profile import attack_path_profile, resolve_attack_path

        prof = attack_path_profile(self.cfg)
        rate_ms = int(prof["rate_min_ms"])
        rate_max = int(prof["rate_max_per_minute"])
        path = resolve_attack_path(self.cfg)
        rsp = self.pipe_client.set_rate_limit(rate_ms, rate_max)
        ok = bool(rsp and rsp.ok)
        if ok:
            ok = bool(self.pipe_client.set_attack_mode(int(self.cfg.get("dll_attack_mode", 0))) and ok)
            ok = bool(self.pipe_client.set_attack_offset(int(self.cfg.get("dll_attack_offset", 0x292F50))) and ok)
        if ok:
            self.log(
                f"[V2_DLL] attack_path={path} set_rate_limit min_ms={rate_ms} "
                f"max_min={rate_max} ok (direct WARN: use flush_dll_config(writer))"
            )
            self._dll_config_applied = True
            self._dll_config_pending = False
        else:
            self.log(f"[V2_DLL] flush_dll_config FAILED path={path} (direct)")
        return ok

    def _attack_via_pipe(self, target_id: int, skill_id: int, flag: int) -> int | None:
        """通过 DLL 管道 M2_CMD_ATTACK（timer wrapper 0x292F50）"""
        if self._dll_route_ok is False:
            return None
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
                self.log(f"[V2_DLL_PIPE] direct error status={rsp.status} result={rsp.result} target_id={target_id}")
                return None

            self.log(f"[V2_DLL_PIPE] attack ok target_id={target_id} result={rsp.result}")
            return int(rsp.result)

        except Exception as exc:
            log_exception(self.log, "[V2_DLL_PIPE] attack", exc)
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

    def pf_dump(self, scene_id: int) -> bool:
        """导出当前 PathFind 门户列表到 %TEMP%（需游戏内已加载该图）"""
        return bool(
            self._pipe_call(
                lambda: self.pipe_client.pf_dump(int(scene_id)),
                False,
            )
        )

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

