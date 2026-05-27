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


def _parse_position_token(token: str) -> int | None:
    token = str(token or "").strip()
    if not token:
        return None
    if token.isdigit():
        return int(token)
    table = {
        "一": 1,
        "二": 2,
        "两": 2,
        "兩": 2,
        "三": 3,
        "四": 4,
        "五": 5,
        "六": 6,
        "七": 7,
        "八": 8,
        "九": 9,
        "十": 10,
    }
    return table.get(token)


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

    right_pos = re.search(
        r"(?:right|右|右边|右邊|倒数|倒數).{0,16}(?:第)?([0-9]{1,2}|[一二两兩三四五六七八九十])",
        q,
        re.IGNORECASE,
    )
    if not right_pos:
        right_pos = re.search(
            r"(?:第)?([0-9]{1,2}|[一二两兩三四五六七八九十]).{0,8}(?:个|位|數|数)?.{0,16}(?:right|右|右边|右邊|倒数|倒數)",
            q,
            re.IGNORECASE,
        )
    if right_pos:
        pos = _parse_position_token(right_pos.group(1))
        nums = [n for n in re.findall(r"\d{2,12}", q)]
        if pos and nums:
            return _right_digit(int(max(nums, key=len)), pos)

    if re.search(r"link|连接|連接|拼接|串接|接起", q, re.IGNORECASE):
        nums = re.findall(r"\d{1,8}", q)
        if len(nums) >= 2:
            return int(nums[-2] + nums[-1])

    m = re.search(r"(\d{1,12}).{0,40}(?:right|右).{0,20}(\d{1,2})", q, re.IGNORECASE)
    if m:
        return _right_digit(int(m.group(1)), int(m.group(2)))

    return None
