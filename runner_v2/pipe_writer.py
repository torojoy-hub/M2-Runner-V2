# -*- coding: utf-8 -*-
"""管道写队列：全项目唯一 DLL 写入口（Bus V2）。"""
from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, TypeVar, Union

T = TypeVar("T")

from .event_bus import DialogSnapshot
from .log_util import log_exception
from .pipe_gateway import PipeGateway

PRIORITY = {
    "sync": 1,
    "dialog": 3,
    "pickup": 6,
}


@dataclass(order=True)
class _QueueItem:
    """PriorityQueue tie-break: priority, then seq; payload never compared."""

    priority: int
    seq: int
    payload: Any = field(compare=False, default=None)


@dataclass
class _PickupJob:
    cfg: dict
    helper: Any


@dataclass
class _DialogRefreshJob:
    pass


class PipeWriter:
    """单线程消费：sync 优先于 dialog/pickup；全管道经 PipeGateway。"""

    def __init__(self, mem, log: Callable[[str], None]):
        self.mem = mem
        self.log = log
        self._q: queue.PriorityQueue = queue.PriorityQueue()
        self._seq = 0
        self._seq_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._gateway: PipeGateway | None = None
        self._last_pickup_schedule = 0.0
        self._last_dialog_refresh = 0.0
        self._dialog_lock = threading.Lock()
        self._dialog_cache = DialogSnapshot()

    @property
    def gateway(self) -> PipeGateway | None:
        return self._gateway

    @property
    def gateway_stats(self) -> dict[str, int]:
        if self._gateway is not None:
            return self._gateway.stats
        return {"attacks_ok": 0, "attacks_fail": 0}

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._gateway = PipeGateway(self.mem, self.log)
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="RunnerV2PipeWriter", daemon=True)
        self._thread.start()
        self.log("[V2_WRITER] started (all pipe I/O on this thread)")

    def stop(self) -> None:
        self._stop.set()
        try:
            self._q.put_nowait(_QueueItem(99, self._next_seq(), None))
        except Exception as exc:
            log_exception(self.log, "[V2_WRITER] stop queue", exc)
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None
        self._gateway = None
        self.log("[V2_WRITER] stopped")

    def _next_seq(self) -> int:
        with self._seq_lock:
            self._seq += 1
            return self._seq

    def get_dialog_snapshot(self) -> DialogSnapshot:
        with self._dialog_lock:
            return DialogSnapshot(
                quiz_active=self._dialog_cache.quiz_active,
                countdown=self._dialog_cache.countdown,
                a2=self._dialog_cache.a2,
                a3=self._dialog_cache.a3,
                op=self._dialog_cache.op,
                anti_ptr=self._dialog_cache.anti_ptr,
            )

    def schedule_dialog_refresh(self, cfg: dict | None = None, *, force: bool = False) -> None:
        _ = cfg
        iv = 2.0
        if self.mem and getattr(self.mem, "cfg", None):
            iv = float(self.mem.cfg.get("radar_dialog_scan_sec", 2.0))
        now = time.time()
        if not force and now - self._last_dialog_refresh < iv:
            return
        self._last_dialog_refresh = now
        self._q.put(_QueueItem(PRIORITY["dialog"], self._next_seq(), _DialogRefreshJob()))

    def force_dialog_refresh(self) -> None:
        """Bypass radar throttle — use right after quiz submit so cache clears quickly."""
        self.schedule_dialog_refresh(force=True)

    def run_pipe(self, fn: Callable[[], T], timeout: float = 3.0) -> T | None:
        """在 Writer 线程执行管道操作（战斗攻击/答题/补给同步用）。"""
        if self._thread and threading.current_thread() is self._thread:
            return fn()
        done = threading.Event()
        out: list[T] = []
        err: list[BaseException] = []

        def task() -> None:
            try:
                out.append(fn())
            except BaseException as e:
                err.append(e)
            finally:
                done.set()

        self._q.put(_QueueItem(PRIORITY["sync"], self._next_seq(), task))
        if not done.wait(max(0.1, float(timeout))):
            self.log("[V2_WRITER] run_pipe timeout")
            return None
        if err:
            raise err[0]
        return out[0] if out else None

    call_sync = run_pipe

    def schedule_idle_pickup(self, cfg: dict, helper: Any) -> None:
        if not bool(cfg.get("auto_pickup_enabled", False)):
            return
        if not bool(cfg.get("pickup_global_scan_enabled", False)):
            return
        iv = float(cfg.get("pickup_scan_interval_sec", 2.5))
        now = time.time()
        if now - self._last_pickup_schedule < iv:
            return
        self._last_pickup_schedule = now
        self._q.put(_QueueItem(PRIORITY["pickup"], self._next_seq(), _PickupJob(cfg=dict(cfg), helper=helper)))

    def quiz_submit_sync(self, answer: int, timeout: float = 2.5) -> bool:
        """同步答题提交（主路径）；返回管道真实结果。"""
        gw = self._gateway
        if not gw:
            return False
        got = self.run_pipe(lambda: gw.quiz_submit(int(answer)), timeout=timeout)
        return bool(got)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                item = self._q.get(timeout=0.25)
            except queue.Empty:
                continue
            if item.payload is None:
                break
            try:
                if callable(item.payload):
                    item.payload()
                else:
                    self._dispatch(item.payload)
            except Exception as exc:
                log_exception(self.log, "[V2_WRITER] dispatch", exc)

    def _dispatch(self, payload: Any) -> None:
        gw = self._gateway
        if gw is None:
            return
        if isinstance(payload, _DialogRefreshJob):
            dlg = gw.read_dialog()
            with self._dialog_lock:
                self._dialog_cache = dlg
            return
        if isinstance(payload, _PickupJob):
            if gw.run_pickup(payload.cfg, payload.helper):
                self.log("[V2_PICKUP] ok (writer)")
            return
