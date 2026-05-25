from __future__ import annotations

import csv
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCENE_DIR = Path(r"D:\M2神甲奇兵\data\scene")


STG_LINE = re.compile(
    r"^NAME=\s+(\S+)\s+"
    r"(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s+"
    r"(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s+"
    r"(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)"
)


def parse_stg(path: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    try:
        text = path.read_text(encoding="ascii", errors="ignore")
    except Exception:
        return rows
    grid_len = ""
    group_size = ""
    header = text.splitlines()[0] if text.splitlines() else ""
    m_grid = re.search(r"GRIDLEN=\s+([0-9.]+)", header)
    m_group = re.search(r"GROUPSIZE=\s+(\d+)", header)
    if m_grid:
        grid_len = m_grid.group(1)
    if m_group:
        group_size = m_group.group(1)
    idx = 0
    for line in text.splitlines():
        m = STG_LINE.match(line.strip())
        if not m:
            continue
        name, x1, x2, y1, y2, z1, z2 = m.groups()
        rows.append(
            {
                "scene_code": path.stem,
                "stg_file": path.name,
                "stg_slot": str(idx),
                "name": name,
                "x1": x1,
                "x2": x2,
                "y1": y1,
                "y2": y2,
                "z1": z1,
                "z2": z2,
                "grid_len": grid_len,
                "group_size": group_size,
            }
        )
        idx += 1
    return rows


def main() -> None:
    all_rows: list[dict[str, str]] = []
    for path in sorted(SCENE_DIR.glob("*.stg")):
        all_rows.extend(parse_stg(path))

    out = ROOT / "ROUTE_SCENE_STG_TABLE.csv"
    if all_rows:
        with out.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=list(all_rows[0].keys()))
            writer.writeheader()
            writer.writerows(all_rows)

    md = [
        "# Scene STG Table",
        "",
        f"- parsed STG entries: {len(all_rows)}",
        "",
        "| scene_code | slot | x1 | x2 | y1 | y2 | z1 | z2 | grid_len |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in all_rows[:300]:
        md.append(
            f"| {row['scene_code']} | {row['stg_slot']} | {row['x1']} | {row['x2']} | {row['y1']} | {row['y2']} | {row['z1']} | {row['z2']} | {row['grid_len']} |"
        )
    (ROOT / "ROUTE_SCENE_STG_TABLE.md").write_text("\n".join(md) + "\n", encoding="utf-8-sig")
    print(f"parsed stg entries={len(all_rows)}")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
