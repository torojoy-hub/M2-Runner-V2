# -*- coding: utf-8 -*-
"""C-002 Service Isolation: manager + pause tokens + service lifecycle."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable

from .event_bus import EventBus, RunnerState, SnapshotTick


@dataclass(frozen=True)
class PauseToken:
    owner: str
    reason: str
    created_at: float
    expires_at: float
    key: str = ""


class PauseTokenManager:
    def __init__(self) -> None:
        self._tokens: list[PauseToken] = []

    def purge(self, now: float | None = None) -> None:
        t = float(now if now is not None else time.time())
        self._tokens = [x for x in self._tokens if float(x.expires_at) > t]

    def add(self, *, owner: str, reason: str, ttl_sec: float, key: str = "", now: float | None = None) -> PauseToken:
        t = float(now if now is not None else time.time())
        ttl = max(0.05, float(ttl_sec))
        tok = PauseToken(owner=str(owner), reason=str(reason), created_at=t, expires_at=t + ttl, key=str(key or ""))
        self._tokens.append(tok)
        return tok

    def release(self, *, owner: str | None = None, key: str | None = None) -> int:
        if owner is None and key is None:
            return 0
        before = len(self._tokens)
        if owner is not None and key is not None:
            self._tokens = [t for t in self._tokens if not (t.owner == owner and t.key == key)]
        elif owner is not None:
            self._tokens = [t for t in self._tokens if t.owner != owner]
        else:
            self._tokens = [t for t in self._tokens if t.key != key]
        return before - len(self._tokens)

    def is_paused(self, now: float | None = None) -> bool:
        self.purge(now)
        return bool(self._tokens)

    def tokens(self, now: float | None = None) -> list[PauseToken]:
        self.purge(now)
        return list(self._tokens)


class Service:
    name: str = "service"

    def start(self) -> None:  # pragma: no cover
        return

    def stop(self) -> None:  # pragma: no cover
        return

    def tick(self, snap: SnapshotTick, now: float) -> None:  # pragma: no cover
        return


class ServiceManager:
    """Central boundary: snapshot in, PipeWriter out, pause tokens, service lifecycle."""

    def __init__(
        self,
        cfg: dict,
        *,
        bus: EventBus,
        writer: Any,
        mem: Any,
        combat: Any,
        log: Callable[[str], None],
        services: list[Service],
    ) -> None:
        self.cfg = cfg
        self.bus = bus
        self.writer = writer
        self.mem = mem
        self.combat = combat
        self.log = log
        self.pause_tokens = PauseTokenManager()
        self.services = list(services)
        self._started = False
        self._combat_skip_log_at: dict[str, float] = {}

    def _log_combat_skip(self, reason: str, now: float, detail: str = "") -> None:
        last = self._combat_skip_log_at.get(reason, 0.0)
        if now - last < 4.0:
            return
        self._combat_skip_log_at[reason] = now
        msg = f"[V2_COMBAT_SKIP] reason={reason}"
        if detail:
            msg += f" {detail}"
        self.log(msg)

    def _recover_stale_combat(self, now: float) -> None:
        """After map/scene change: clear stale pause flags when runner is still RUNNING."""
        combat = self.combat
        if not combat or self.pause_tokens.is_paused(now):
            return
        if self.bus.runner_state != RunnerState.RUNNING:
            return
        st = str(getattr(combat, "state", "") or "")
        if st in ("STOPPED", "NO_MEMORY", "NO_WRITER", "DLL_ROUTE_MISMATCH"):
            return
        if not getattr(combat, "_fsm", None):
            return
        if getattr(combat, "paused_for_dialog", False):
            combat.resume_from_dialog()
            self.log("[V2_COMBAT_RECOVER] resume_from_dialog stale_dialog_flag")
            return
        if not getattr(combat, "running", False):
            combat.running = True
            combat.state = "RUNNING"
            fsm = combat._fsm
            if fsm is not None and getattr(fsm, "state", None) and str(fsm.state.value) == "PAUSED":
                fsm.resume()
            self.log(f"[V2_COMBAT_RECOVER] running=True prev_state={st} reason=stale_not_running")

    def start(self) -> None:
        if self._started:
            return
        self._started = True
        for s in self.services:
            try:
                s.start()
            except Exception as exc:
                self.log(f"[V2_MGR] service start failed name={getattr(s, 'name', '?')} err={exc}")

    def stop(self) -> None:
        for s in reversed(self.services):
            try:
                s.stop()
            except Exception as exc:
                self.log(f"[V2_MGR] service stop failed name={getattr(s, 'name', '?')} err={exc}")
        self._started = False

    def tick(self, snap: SnapshotTick) -> None:
        now = time.time()
        self.pause_tokens.purge(now)
        for s in self.services:
            if getattr(s, "name", "") == "combat":
                continue
            try:
                s.tick(snap, now)
            except Exception as exc:
                self.log(f"[V2_MGR] service tick failed name={getattr(s, 'name', '?')} err={exc}")
        self._apply_pause_state(now)
        self._recover_stale_combat(now)
        for s in self.services:
            if getattr(s, "name", "") != "combat":
                continue
            if self.pause_tokens.is_paused(now):
                toks = self.pause_tokens.tokens(now)
                tok_desc = ""
                if toks:
                    t0 = toks[0]
                    tok_desc = f"owner={t0.owner} key={t0.key or t0.reason}"
                self._log_combat_skip("pause_token", now, tok_desc)
                continue
            try:
                s.tick(snap, now)
            except Exception as exc:
                self.log(f"[V2_MGR] combat tick failed err={exc}")

    def _apply_pause_state(self, now: float) -> None:
        paused = self.pause_tokens.is_paused(now)

        # Do not override supply/user pause states. Only own PAUSED_QUIZ <-> RUNNING.
        if self.bus.runner_state in (RunnerState.PAUSED_SUPPLY, RunnerState.PAUSED_USER, RunnerState.STOPPING, RunnerState.STOPPED):
            return

        if paused:
            if self.bus.runner_state != RunnerState.PAUSED_QUIZ:
                self.bus.set_runner_state(RunnerState.PAUSED_QUIZ, "pause_token")
            if self.combat and not getattr(self.combat, "paused_for_dialog", False):
                self.combat.pause_for_dialog("quiz")
        else:
            if self.bus.runner_state == RunnerState.PAUSED_QUIZ:
                self.bus.set_runner_state(RunnerState.RUNNING, "pause_cleared")
            if self.combat:
                combat_st = str(getattr(self.combat, "state", "") or "")
                if getattr(self.combat, "paused_for_dialog", False) or combat_st == "PAUSED_DIALOG_P0":
                    self.combat.resume_from_dialog()

