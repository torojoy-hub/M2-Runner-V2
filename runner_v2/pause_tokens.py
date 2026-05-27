# -*- coding: utf-8 -*-
"""Manager-owned pause tokens with TTL (C-002)."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class PauseToken:
    owner: str
    reason: str
    created_at: float
    expires_at: float
    key: str = ""
    blocks_combat: bool = True


class PauseTokenManager:
    def __init__(self, log: Callable[[str], None] | None = None):
        self._log = log
        self._tokens: dict[str, PauseToken] = {}

    def purge_expired(self, now: float | None = None) -> int:
        t = float(now if now is not None else time.time())
        expired = [k for k, tok in self._tokens.items() if tok.expires_at <= t]
        for k in expired:
            self._tokens.pop(k, None)
        return len(expired)

    def add(
        self,
        owner: str,
        reason: str,
        ttl_sec: float,
        *,
        key: str = "",
        blocks_combat: bool = True,
    ) -> str:
        self.purge_expired()
        t = time.time()
        token_key = str(key or owner)
        tok = PauseToken(
            owner=str(owner),
            reason=str(reason),
            created_at=t,
            expires_at=t + max(0.05, float(ttl_sec)),
            key=token_key,
            blocks_combat=bool(blocks_combat),
        )
        self._tokens[token_key] = tok
        return token_key

    def release_owner(self, owner: str) -> None:
        owner_s = str(owner)
        drop = [k for k, t in self._tokens.items() if t.owner == owner_s]
        for k in drop:
            self._tokens.pop(k, None)

    def release_key(self, key: str) -> None:
        self._tokens.pop(str(key), None)

    def is_paused(self) -> bool:
        self.purge_expired()
        return bool(self._tokens)

    def blocks_combat(self) -> bool:
        self.purge_expired()
        return any(t.blocks_combat for t in self._tokens.values())

    def owners(self) -> list[str]:
        self.purge_expired()
        return [t.owner for t in self._tokens.values()]
