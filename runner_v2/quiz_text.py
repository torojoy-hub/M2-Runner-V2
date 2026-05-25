# -*- coding: utf-8 -*-
"""Parse anti-cheat quiz question text into a numeric answer.

This is only a fallback for already-visible quiz dialogs. The primary path is
the memory hook capture from 0x007498F0.
"""

from __future__ import annotations

import re


_ARITH_RE = re.compile(
    r"(\d{1,8})\s*(\+|-|\u2212|\uff0d|\u2014|\*|x|X|\u00d7|/|\u00f7|加|减|減|乘|除)\s*(\d{1,8})"
)


def _right_digit(number: int, pos: int) -> int | None:
    s = str(abs(int(number)))
    if pos <= 0 or pos > len(s):
        return None
    return int(s[-pos])


def parse_question_text(text: str) -> int | None:
    q = re.sub(r"\s+", " ", str(text or "")).strip()
    if not q:
        return None

    m = _ARITH_RE.search(q)
    if m:
        left = int(m.group(1))
        op = m.group(2)
        right = int(m.group(3))
        if op in ("+", "加"):
            return left + right
        if op in ("-", "\u2212", "\uff0d", "\u2014", "减", "減"):
            return left - right
        if op in ("*", "x", "X", "\u00d7", "乘"):
            return left * right
        if op in ("/", "\u00f7", "除") and right != 0:
            return int(left / right)

    if re.search(r"link|连接|連接|拼接|串接|接起", q, re.IGNORECASE):
        nums = re.findall(r"\d{1,8}", q)
        if len(nums) >= 2:
            return int(nums[-2] + nums[-1])

    m = re.search(r"(\d{1,12}).{0,40}(?:right|右).{0,20}(\d{1,2})", q, re.IGNORECASE)
    if m:
        return _right_digit(int(m.group(1)), int(m.group(2)))

    return None
