from __future__ import annotations

import csv
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def rows(path: str) -> list[dict[str, str]]:
    with (ROOT / path).open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def fnum(v: str) -> float | None:
    try:
        return float(v)
    except Exception:
        return None


def center(rect: dict[str, str]) -> tuple[float, float]:
    return ((float(rect["x1"]) + float(rect["x2"])) / 2.0, (float(rect["y1"]) + float(rect["y2"])) / 2.0)


def contains(rect: dict[str, str], x: float, y: float) -> bool:
    x1, x2 = sorted((float(rect["x1"]), float(rect["x2"])))
    y1, y2 = sorted((float(rect["y1"]), float(rect["y2"])))
    return x1 <= x <= x2 and y1 <= y <= y2


def bind_area(area: dict[str, str], rects: list[dict[str, str]]) -> dict[str, str]:
    ax = fnum(area.get("anchor_x", ""))
    ay = fnum(area.get("anchor_y", ""))
    if ax is None or ay is None:
        return {}
    same_scene = [r for r in rects if r["scene_code"] == area["scene_code"]]
    if not same_scene:
        return {}
    contained = [r for r in same_scene if contains(r, ax, ay)]
    if contained:
        pick = contained[0]
        score = "contains_anchor"
    else:
        pick = min(same_scene, key=lambda r: math.dist((ax, ay), center(r)))
        score = "nearest_center"
    cx, cy = center(pick)
    out = dict(area)
    out.update(
        {
            "stg_slot": pick["stg_slot"],
            "stg_rect": f"{pick['x1']},{pick['x2']},{pick['y1']},{pick['y2']},{pick['z1']},{pick['z2']}",
            "stg_center": f"{cx:.3f},{cy:.3f}",
            "stg_bind_method": score,
            "stg_grid_len": pick["grid_len"],
        }
    )
    return out


def main() -> None:
    scene_rows = rows("ROUTE_SCENE_TABLE.csv")
    stg_rows = rows("ROUTE_SCENE_STG_TABLE.csv")
    bound = [x for area in scene_rows if (x := bind_area(area, stg_rows))]
    out_path = ROOT / "ROUTE_SCENE_AREA_STATIC_BINDINGS.csv"
    with out_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(bound[0].keys()))
        writer.writeheader()
        writer.writerows(bound)

    md = [
        "# Route Scene Area Static Bindings",
        "",
        f"- bound areas: {len(bound)}",
        "",
        "| area | scene | slot | anchor | stg_slot | stg_rect | method |",
        "|---|---|---:|---|---:|---|---|",
    ]
    for r in bound[:300]:
        md.append(
            f"| {r['name']} | {r['scene_id']} {r['scene_code']} | {r['slot']} | {r['anchor_x']},{r['anchor_y']} | {r['stg_slot']} | {r['stg_rect']} | {r['stg_bind_method']} |"
        )
    (ROOT / "ROUTE_SCENE_AREA_STATIC_BINDINGS.md").write_text("\n".join(md) + "\n", encoding="utf-8-sig")
    print(f"bound areas={len(bound)}")
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()
