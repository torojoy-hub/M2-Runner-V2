# -*- coding: utf-8 -*-
"""Load login accounts from YAML (passwords never logged)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


class AccountStoreError(ValueError):
    pass


@dataclass(frozen=True)
class Account:
    id: str
    username: str
    password: str
    server: str = ""
    character_slot: int = 1
    label: str = ""

    def public_view(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "username": self.username,
            "server": self.server,
            "character_slot": self.character_slot,
        }

    def __repr__(self) -> str:
        return f"Account(id={self.id!r}, username={self.username!r}, password='***')"


def load_accounts(path: str | Path) -> list[Account]:
    """Load account list from YAML. Raises AccountStoreError on invalid files."""
    p = Path(path)
    if not p.is_file():
        raise AccountStoreError(f"accounts file not found: {p}")

    try:
        raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise AccountStoreError(f"invalid YAML: {p}: {exc}") from exc

    if not isinstance(raw, dict):
        raise AccountStoreError("root must be a mapping")

    entries = raw.get("accounts")
    if not isinstance(entries, list) or not entries:
        raise AccountStoreError("'accounts' must be a non-empty list")

    out: list[Account] = []
    seen: set[str] = set()
    for idx, item in enumerate(entries):
        if not isinstance(item, dict):
            raise AccountStoreError(f"accounts[{idx}] must be a mapping")
        acc_id = str(item.get("id") or "").strip()
        username = str(item.get("username") or "").strip()
        password = str(item.get("password") or "")
        if not acc_id:
            raise AccountStoreError(f"accounts[{idx}].id is required")
        if acc_id in seen:
            raise AccountStoreError(f"duplicate account id: {acc_id}")
        if not username:
            raise AccountStoreError(f"accounts[{idx}].username is required")
        if not password or password in ("REPLACE_ME", "your_password_here"):
            raise AccountStoreError(
                f"accounts[{idx}].password must be set (use a local accounts.yaml, not the example)"
            )
        seen.add(acc_id)
        out.append(
            Account(
                id=acc_id,
                username=username,
                password=password,
                server=str(item.get("server") or "").strip(),
                character_slot=int(item.get("character_slot") or 1),
                label=str(item.get("label") or "").strip(),
            )
        )
    return out
