from __future__ import annotations

import argparse
import csv
from collections import defaultdict, deque
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_edges() -> list[dict[str, str]]:
    preferred = ROOT / "ROUTE_EXECUTION_POINTS.csv"
    path = preferred if preferred.exists() else ROOT / "ROUTE_GRAPH_SEED.csv"
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        if "from" not in row:
            row["from"] = f"{row.get('from_scene_id','')}:{row.get('from_slot','')}:{row.get('from_name','')}"
        if "to" not in row:
            row["to"] = f"{row.get('to_scene_id','')}:{row.get('to_slot','')}:{row.get('to_name','')}"
        if "kind" not in row:
            row["kind"] = row.get("edge_kind", "")
        if "note" not in row:
            row["note"] = ""
    return rows


def find_route(edges: list[dict[str, str]], start: str, target: str) -> list[dict[str, str]]:
    graph: dict[str, list[tuple[str, dict[str, str]]]] = defaultdict(list)
    names: dict[str, str] = {}
    for edge in edges:
        graph[edge["from"]].append((edge["to"], edge))
        names[edge["from"]] = edge["from_name"]
        names[edge["to"]] = edge["to_name"]

    starts = [node for node, name in names.items() if start in name or start in node]
    targets = {node for node, name in names.items() if target in name or target in node}
    if not starts:
        raise SystemExit(f"start not found: {start}")
    if not targets:
        raise SystemExit(f"target not found: {target}")

    queue = deque((node, []) for node in starts)
    seen = set(starts)
    while queue:
        node, path = queue.popleft()
        if node in targets:
            return path
        for nxt, edge in graph.get(node, []):
            if nxt in seen:
                continue
            seen.add(nxt)
            queue.append((nxt, path + [edge]))
    return []


def main() -> None:
    parser = argparse.ArgumentParser(description="Query M2 route graph by map/area name.")
    parser.add_argument("start", help="start area substring, e.g. 大梁城下")
    parser.add_argument("target", help="target area substring, e.g. 雲夢湖")
    args = parser.parse_args()

    edges = load_edges()
    route = find_route(edges, args.start, args.target)
    print(f"route {args.start} -> {args.target}")
    if not route:
        print("not found")
        return
    for idx, edge in enumerate(route, 1):
        print(
            f"{idx}. {edge['from_name']} -> {edge['to_name']} "
            f"kind={edge['kind']} confidence={edge['confidence']} {edge['note']}"
        )
        if edge.get("walk_to_x"):
            print(
                f"   walk_to=({edge['walk_to_x']},{edge['walk_to_y']},{edge['walk_to_z']}) "
                f"method={edge.get('walk_point_method','')}"
            )


if __name__ == "__main__":
    main()
