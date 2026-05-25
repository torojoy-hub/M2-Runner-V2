from __future__ import annotations

import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def parse_rect(s: str) -> tuple[float, float, float, float, float, float] | None:
    try:
        vals = [float(x) for x in s.split(",")]
        if len(vals) != 6:
            return None
        return tuple(vals)  # type: ignore[return-value]
    except Exception:
        return None


def edge_point(rect: tuple[float, float, float, float, float, float], direction: str, inset_ratio: float = 0.035) -> tuple[float, float, float]:
    x1, x2, y1, y2, z1, z2 = rect
    xmin, xmax = sorted((x1, x2))
    ymin, ymax = sorted((y1, y2))
    width = max(1.0, xmax - xmin)
    height = max(1.0, ymax - ymin)
    inset_x = width * inset_ratio
    inset_y = height * inset_ratio
    cx = (xmin + xmax) / 2.0
    cy = (ymin + ymax) / 2.0
    z = (z1 + z2) / 2.0
    if direction == "east":
        return xmax - inset_x, cy, z
    if direction == "west":
        return xmin + inset_x, cy, z
    if direction == "south":
        return cx, ymin + inset_y, z
    if direction == "north":
        return cx, ymax - inset_y, z
    return cx, cy, z


def main() -> None:
    src = ROOT / "ROUTE_EXECUTION_EDGE_CANDIDATES_V2.csv"
    rows: list[dict[str, str]] = []
    with src.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            rect = parse_rect(row.get("from_stg_rect", ""))
            direction = row.get("world_grid_direction", "")
            out = dict(row)
            if rect and direction in {"east", "west", "north", "south"}:
                x, y, z = edge_point(rect, direction)
                out["walk_to_x"] = f"{x:.3f}"
                out["walk_to_y"] = f"{y:.3f}"
                out["walk_to_z"] = f"{z:.3f}"
                out["walk_point_method"] = "stg_edge_inset_3.5pct"
                out["execution_status"] = "static_walk_point_candidate"
            else:
                out["walk_to_x"] = ""
                out["walk_to_y"] = ""
                out["walk_to_z"] = ""
                out["walk_point_method"] = ""
                out["execution_status"] = "needs_manual_or_portal_dump"
            rows.append(out)

    out_csv = ROOT / "ROUTE_EXECUTION_POINTS.csv"
    with out_csv.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    md = [
        "# Route Execution Points",
        "",
        f"- rows: {len(rows)}",
        "- walk_to_x/y/z are static candidates derived from STG region edge and world-grid direction.",
        "- Portal dump remains the final authority; these points are for first-pass route execution tests.",
        "",
        "| from | to | dir | walk_to | from_stg_slot | status |",
        "|---|---|---|---|---:|---|",
    ]
    for row in rows[:300]:
        walk = f"{row['walk_to_x']},{row['walk_to_y']},{row['walk_to_z']}" if row["walk_to_x"] else ""
        md.append(
            f"| {row['from_name']} | {row['to_name']} | {row['world_grid_direction']} | {walk} | {row['from_stg_slot']} | {row['execution_status']} |"
        )
    (ROOT / "ROUTE_EXECUTION_POINTS.md").write_text("\n".join(md) + "\n", encoding="utf-8-sig")
    print(f"wrote {len(rows)} route execution points")


if __name__ == "__main__":
    main()
