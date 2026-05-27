# -*- coding: utf-8 -*-
"""Extract ±N log lines around each quiz-related event (实机测试 A 事后分析)."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOG = ROOT / "logs" / "runner_v2.log"

ANCHOR_RE = re.compile(
    r"\[V2_QUIZ\]|\[V2_QUIZ_SVC\]|"
    r"\[V2_CORE\] (?:pause dialog|resume from dialog)|"
    r"\[V2_COMBAT_SKIP\] reason=pause_token|"
    r"residual quarantined|submit failed|waiting operands",
    re.IGNORECASE,
)


def load_lines(path: Path) -> list[str]:
    if not path.is_file():
        return []
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


def extract_slices(lines: list[str], *, context: int) -> list[tuple[int, list[str]]]:
    hits: list[int] = []
    for i, line in enumerate(lines):
        if ANCHOR_RE.search(line):
            hits.append(i)
    if not hits:
        return []

    merged: list[tuple[int, int]] = []
    for idx in hits:
        start = max(0, idx - context)
        end = min(len(lines), idx + context + 1)
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))

    return [(s, lines[s:e]) for s, e in merged]


def main() -> int:
    ap = argparse.ArgumentParser(description="Extract quiz log context slices")
    ap.add_argument("--log", type=Path, default=DEFAULT_LOG, help="runner log file")
    ap.add_argument("--context", type=int, default=30, help="lines before/after anchor")
    ap.add_argument(
        "--out-dir",
        type=Path,
        default=ROOT / "logs" / "test_A_quiz_slices",
        help="output directory",
    )
    args = ap.parse_args()

    lines = load_lines(args.log)
    if not lines:
        print(f"no log or empty: {args.log}", file=sys.stderr)
        return 1

    slices = extract_slices(lines, context=args.context)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    summary_path = args.out_dir / "summary.txt"
    parts: list[str] = [
        f"log={args.log}",
        f"total_lines={len(lines)}",
        f"anchor_slices={len(slices)}",
        "",
    ]

    for n, (start, chunk) in enumerate(slices, 1):
        out_file = args.out_dir / f"slice_{n:03d}_line{start + 1}.log"
        body = "\n".join(chunk) + "\n"
        out_file.write_text(body, encoding="utf-8")
        parts.append(f"--- slice {n} (file={out_file.name}, from line {start + 1}) ---")
        parts.extend(chunk)
        parts.append("")

    summary_path.write_text("\n".join(parts), encoding="utf-8")
    print(f"anchors={len(slices)} written to {args.out_dir}")
    print(f"summary: {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
