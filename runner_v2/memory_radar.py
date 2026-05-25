# -*- coding: utf-8 -*-
"""积木1 · 内存雷达：高频只读，产出 SnapshotTick。"""
from __future__ import annotations

import math
import threading
import time
from typing import Callable

from .event_bus import (
    DialogSnapshot,
    MonsterSnapshot,
    PlayerSnapshot,
    SnapshotTick,
)
from .log_util import log_exception, log_exception_throttled
from .memory import MonsterRow, ProcessMemory


class MemoryRadar:
    def __init__(self, cfg: dict, mem: ProcessMemory | None, log: Callable[[str], None], writer=None):
        self.cfg = cfg
        self.mem = mem
        self.log = log
        self.writer = writer
        self._tick_id = 0
        self._last_good: SnapshotTick | None = None
        self._pipe_fail_streak = 0
        self._last_monster_scan_at = 0.0
        self._last_player_scan_at = 0.0
        self._last_dialog_scan_at = 0.0
        self._cached_monsters: list[MonsterSnapshot] = []
        self._cached_scan_source = "none"
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._latest: SnapshotTick | None = None
        self._combat_active = False
        self.background_enabled = bool(cfg.get("radar_background_enabled", True))
        self._exc_log_state: dict = {}

    def set_combat_active(self, active: bool) -> None:
        self._combat_active = bool(active)

    def refresh_dialog_main(self) -> None:
        """请求 Writer 刷新答题快照（不直接碰 pipe）。"""
        if self.writer:
            self.writer.schedule_dialog_refresh(self.cfg)

    def start_background(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        with self._lock:
            self._latest = SnapshotTick(tick_id=0, ts=time.time())
        hz = float(self.cfg.get("radar_background_hz", 15.0))
        self.log(f"[V2_RADAR] background on main_loop=non-blocking scan~{hz:.0f}Hz (pipe via writer only)")
        self._thread = threading.Thread(target=self._bg_loop, name="RunnerV2Radar", daemon=True)
        self._thread.start()

    def stop_background(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None

    def get_snapshot(self) -> SnapshotTick:
        dlg = DialogSnapshot()
        if self.writer:
            dlg = self.writer.get_dialog_snapshot()
        with self._lock:
            snap = self._latest
        if snap is None:
            return SnapshotTick(tick_id=0, ts=time.time(), dialog=dlg)
        self._tick_id = int(snap.tick_id) + 1
        return SnapshotTick(
            tick_id=self._tick_id,
            ts=time.time(),
            stale=bool(snap.stale),
            stale_reason=str(snap.stale_reason or ""),
            dll_ok=bool(snap.dll_ok),
            pipe_call_count=int(snap.pipe_call_count),
            player=snap.player,
            monsters=list(snap.monsters),
            monster_count=int(snap.monster_count),
            scan_source=str(snap.scan_source or ""),
            scan_ms=float(snap.scan_ms),
            dialog=dlg,
        )

    def _bg_loop(self) -> None:
        while not self._stop.is_set():
            t0 = time.time()
            hz = float(
                self.cfg.get("radar_background_hz", 15.0)
                if self._combat_active
                else self.cfg.get("radar_background_hz_idle", 5.0)
            )
            try:
                snap = self._build_snapshot(
                    fast_scan=self._combat_active,
                    force_monster_scan=True,
                )
                with self._lock:
                    self._latest = snap
            except Exception as exc:
                log_exception(self.log, "[V2_RADAR] background", exc)
            wait = max(0.02, (1.0 / max(hz, 1.0)) - (time.time() - t0))
            if self._stop.wait(wait):
                break

    def refresh(self, *, fast_scan: bool = False) -> SnapshotTick:
        return self._build_snapshot(fast_scan=fast_scan)

    def _build_snapshot(
        self,
        *,
        fast_scan: bool = False,
        force_monster_scan: bool = False,
    ) -> SnapshotTick:
        self._tick_id += 1
        t0 = time.time()
        stale = False
        stale_reason = ""
        dll_ok = False
        pipe_cc = 0

        if not self.mem:
            return self._finalize(True, "no_mem", PlayerSnapshot(), [], DialogSnapshot(), False, 0, "none", t0, 0.0)

        dll_ok = bool(self.mem.dll_injected and self.mem.pipe_client)
        if dll_ok and self.mem.pipe_client:
            try:
                pipe_cc = int(getattr(self.mem.pipe_client, "_last_call_count", 0) or 0)
            except Exception as exc:
                log_exception_throttled(
                    self.log, "[V2_RADAR] pipe_cc", exc, self._exc_log_state, "pipe_cc", interval_sec=60.0
                )
                pipe_cc = 0

        if fast_scan:
            monster_iv = float(self.cfg.get("radar_monster_scan_sec_combat", 0.08))
        else:
            monster_iv = float(self.cfg.get("radar_monster_scan_sec", 0.2))
        player_iv = float(self.cfg.get("radar_player_scan_sec", 0.12))
        now = time.time()

        rows: list[MonsterRow] = []
        scan_source = self._cached_scan_source
        monster_scan_ms = 0.0
        if force_monster_scan or (now - self._last_monster_scan_at >= monster_iv):
            t_mon = time.time()
            try:
                skip_pipe = bool(self.cfg.get("radar_use_rpm_tree_only", True))
                rows = self.mem.scan_monsters(force=True, skip_pipe=skip_pipe) or []
                monster_scan_ms = (time.time() - t_mon) * 1000.0
                scan_source = str((self.mem.last_scan_debug or {}).get("source", "rpm_tree"))
                self._cached_monsters = self._rows_to_snapshots(rows, None)
                self._cached_scan_source = scan_source
                self._last_monster_scan_at = now
                self._pipe_fail_streak = 0
            except Exception as exc:
                log_exception_throttled(
                    self.log, "[V2_RADAR] monster_scan", exc, self._exc_log_state, "scan"
                )
                self._pipe_fail_streak += 1
                stale = True
                stale_reason = f"scan_error:{exc}"
                if self._last_good:
                    return self._reuse_stale(f"scan_fail:{self._pipe_fail_streak}")
        monsters = list(self._cached_monsters)

        player = PlayerSnapshot()
        if self._last_good:
            player = PlayerSnapshot(
                x=self._last_good.player.x,
                y=self._last_good.player.y,
                player_id=self._last_good.player.player_id,
                hp=self._last_good.player.hp,
                mp=self._last_good.player.mp,
                current_target_id=self._last_good.player.current_target_id,
            )

        if now - self._last_player_scan_at >= player_iv:
            self._last_player_scan_at = now
            xy = self.mem.read_player_xy()
            if xy:
                player.x, player.y = float(xy[0]), float(xy[1])
                px, py = player.x, player.y
                for m in monsters:
                    if math.isfinite(px) and math.isfinite(py):
                        m.dist = float(math.hypot(m.x - px, m.y - py))
            else:
                stale = True
                stale_reason = stale_reason or "player_invalid"
            try:
                hp_mp = self.mem.read_hp_mp()
                if hp_mp:
                    player.hp, player.mp = int(hp_mp[0]), int(hp_mp[1])
            except Exception as exc:
                log_exception_throttled(self.log, "[V2_RADAR] hp_mp", exc, self._exc_log_state, "hpmp")
            try:
                player.current_target_id = int(self.mem.read_current_target_id() or 0)
            except Exception as exc:
                log_exception_throttled(self.log, "[V2_RADAR] target_id", exc, self._exc_log_state, "tgt")

        dialog = DialogSnapshot()
        if self._last_good:
            dialog = self._last_good.dialog

        snap = self._finalize(
            stale, stale_reason, player, monsters, dialog, dll_ok, pipe_cc, scan_source, t0, monster_scan_ms
        )
        if not stale:
            self._last_good = snap
        return snap

    def _rows_to_snapshots(
        self,
        rows: list[MonsterRow],
        xy: tuple[float, float] | None,
    ) -> list[MonsterSnapshot]:
        px = py = 0.0
        if xy:
            px, py = float(xy[0]), float(xy[1])
        elif self.mem:
            p = self.mem.read_player_xy()
            if p:
                px, py = float(p[0]), float(p[1])
        from .core.mappers import monster_row_to_snapshot

        out: list[MonsterSnapshot] = []
        for row in rows:
            out.append(
                monster_row_to_snapshot(
                    row,
                    player_x=px,
                    player_y=py,
                    mem=self.mem,
                )
            )
        return out

    def _finalize(
        self,
        stale: bool,
        stale_reason: str,
        player: PlayerSnapshot,
        monsters: list[MonsterSnapshot],
        dialog: DialogSnapshot,
        dll_ok: bool,
        pipe_cc: int,
        scan_source: str,
        t0: float,
        monster_scan_ms: float,
    ) -> SnapshotTick:
        refresh_ms = (time.time() - t0) * 1000.0
        if monster_scan_ms > 120:
            self.log(
                f"[V2_RADAR] monster_scan={monster_scan_ms:.0f}ms refresh={refresh_ms:.0f}ms "
                f"rows={len(monsters)} source={scan_source}"
            )
        return SnapshotTick(
            tick_id=self._tick_id,
            ts=time.time(),
            stale=stale,
            stale_reason=stale_reason,
            dll_ok=dll_ok,
            pipe_call_count=pipe_cc,
            player=player,
            monsters=monsters,
            monster_count=len(monsters),
            scan_source=scan_source,
            scan_ms=float(monster_scan_ms),
            dialog=dialog,
        )

    def _reuse_stale(self, reason: str) -> SnapshotTick:
        base = self._last_good
        if not base:
            return SnapshotTick(tick_id=self._tick_id, ts=time.time(), stale=True, stale_reason=reason)
        return SnapshotTick(
            tick_id=self._tick_id,
            ts=time.time(),
            stale=True,
            stale_reason=reason,
            dll_ok=base.dll_ok,
            pipe_call_count=base.pipe_call_count,
            player=base.player,
            monsters=list(base.monsters),
            monster_count=base.monster_count,
            scan_source=f"cache:{base.scan_source}",
            scan_ms=0.0,
            dialog=base.dialog,
        )
