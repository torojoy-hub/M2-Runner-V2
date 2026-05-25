from __future__ import annotations

import argparse
import csv
import os
import re
import struct
import zlib
from collections import defaultdict, deque
from pathlib import Path


GAME_DATA = Path(r"D:\M2神甲奇兵\data")
TABLE_DIR = GAME_DATA / "table"
OUT_DIR = Path(__file__).resolve().parents[1]


def decompress_btb(path: Path) -> bytes:
    raw = path.read_bytes()
    return zlib.decompress(raw[4:])


def read_btb_table(path: Path) -> list[list[str]]:
    data = decompress_btb(path)
    rows, cols = struct.unpack_from("<II", data, 0x0C)
    off = 0x14
    table: list[list[str]] = []
    for _ in range(rows):
        row: list[str] = []
        for _ in range(cols):
            length = struct.unpack_from("<I", data, off)[0]
            off += 4
            cell = data[off : off + length]
            off += length
            row.append(cell.decode("big5", "replace") if cell else "")
        table.append(row)
    return table


def scan_len_strings(data: bytes) -> list[str]:
    out: list[str] = []
    off = 0
    while off < len(data) - 4:
        length = struct.unpack_from("<I", data, off)[0]
        if 0 <= length <= 120 and off + 4 + length <= len(data):
            cell = data[off + 4 : off + 4 + length]
            if length == 0 or cell.count(0) == 0:
                out.append(cell.decode("big5", "replace") if cell else "")
                off += 4 + length
                continue
        off += 1
    return out


def parse_transfer() -> tuple[dict[str, str], list[dict[str, str]]]:
    data = decompress_btb(TABLE_DIR / "transfer.btb")
    tokens = [x for x in scan_len_strings(data) if x]

    categories: dict[str, str] = {}
    idx = 0
    while idx + 1 < len(tokens):
        if tokens[idx].isdigit() and not tokens[idx + 1].isdigit():
            categories[tokens[idx]] = tokens[idx + 1]
            idx += 2
            if len(categories) >= 4:
                break
        else:
            idx += 1

    records: list[dict[str, str]] = []
    tail = tokens[idx:]
    if tail and len(tail) % 7:
        # The transfer file has one non-record marker after the category block.
        for skip in range(min(8, len(tail))):
            if (len(tail) - skip) % 7 == 0:
                tail = tail[skip:]
                break

    for rec in range(0, len(tail) - 6, 7):
        row = tail[rec : rec + 7]
        if not row[0].isdigit():
            continue
        records.append(
            {
                "transfer_id": row[0],
                "scene_id": row[1],
                "unknown_target": row[2],
                "category_id": row[3],
                "category": categories.get(row[3], ""),
                "name": row[4],
                "cost_or_level": row[5],
                "enabled": row[6],
            }
        )
    return categories, records


def parse_scenes() -> list[dict[str, str]]:
    table = read_btb_table(TABLE_DIR / "scenefn.btb")
    scenes: list[dict[str, str]] = []
    for row in table:
        scene_id = row[0]
        scene_code = row[1]
        map_resource = row[14]
        names = row[2:6]
        coords = [(row[71], row[72]), (row[73], row[74]), (row[75], row[76]), (row[77], row[78])]
        anchors = [
            (row[42], row[43], row[44], row[45]),
            (row[46], row[47], row[48], row[49]),
            (row[50], row[51], row[52], row[53]),
            (row[54], row[55], row[56], row[57]),
        ]
        for slot, name in enumerate(names):
            if not name:
                continue
            x, y = coords[slot]
            ax, ay, az1, az2 = anchors[slot]
            scenes.append(
                {
                    "scene_id": scene_id,
                    "scene_code": scene_code,
                    "map_resource": map_resource,
                    "slot": str(slot),
                    "name": name,
                    "grid_x": x,
                    "grid_y": y,
                    "anchor_x": ax,
                    "anchor_y": ay,
                    "anchor_z1": az1,
                    "anchor_z2": az2,
                    "portal_count_or_mode": row[41],
                }
            )
    return scenes


def node_key(row: dict[str, str]) -> str:
    return f"{row['scene_id']}:{row['slot']}:{row['name']}"


def build_edges(scenes: list[dict[str, str]], transfers: list[dict[str, str]]) -> list[dict[str, str]]:
    edges: list[dict[str, str]] = []
    by_scene: dict[str, list[dict[str, str]]] = defaultdict(list)
    by_grid: dict[tuple[int, int], list[dict[str, str]]] = defaultdict(list)

    for row in scenes:
        by_scene[row["scene_id"]].append(row)
        if re.fullmatch(r"-?\d+", row["grid_x"]) and re.fullmatch(r"-?\d+", row["grid_y"]):
            gx, gy = int(row["grid_x"]), int(row["grid_y"])
            if gx >= 0 and gy >= 0:
                by_grid[(gx, gy)].append(row)

    def add(src: dict[str, str], dst: dict[str, str], kind: str, confidence: str, note: str = "") -> None:
        edges.append(
            {
                "from": node_key(src),
                "to": node_key(dst),
                "from_name": src["name"],
                "to_name": dst["name"],
                "kind": kind,
                "confidence": confidence,
                "note": note,
            }
        )

    for rows in by_scene.values():
        for a in rows:
            ax, ay = int(a["grid_x"]), int(a["grid_y"])
            for b in rows:
                if a is b:
                    continue
                bx, by = int(b["grid_x"]), int(b["grid_y"])
                if abs(ax - bx) + abs(ay - by) == 1:
                    add(a, b, "same_scene_grid_adjacent", "high")

    for (gx, gy), rows in by_grid.items():
        for a in rows:
            for b in rows:
                if a is not b:
                    add(a, b, "same_world_grid", "medium", f"grid=({gx},{gy})")
        for nx, ny in ((gx + 1, gy), (gx - 1, gy), (gx, gy + 1), (gx, gy - 1)):
            for a in rows:
                for b in by_grid.get((nx, ny), []):
                    add(a, b, "world_grid_adjacent", "medium", f"grid=({gx},{gy})->({nx},{ny})")

    scene_name_index: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in scenes:
        scene_name_index[row["scene_id"]].append(row)

    for tr in transfers:
        scene_rows = scene_name_index.get(tr["scene_id"], [])
        for dst in scene_rows:
            if tr["name"] == dst["name"] or tr["name"] in dst["name"] or dst["name"] in tr["name"]:
                src = {
                    "scene_id": tr["scene_id"],
                    "slot": "transfer",
                    "name": tr["name"],
                    "grid_x": dst["grid_x"],
                    "grid_y": dst["grid_y"],
                }
                add(src, dst, "transfer_node_to_scene", "high", f"transfer_id={tr['transfer_id']}")
                add(dst, src, "scene_to_transfer_node", "medium", f"transfer_id={tr['transfer_id']}")
    return edges


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def find_route(edges: list[dict[str, str]], start: str, target: str) -> list[dict[str, str]]:
    graph: dict[str, list[tuple[str, dict[str, str]]]] = defaultdict(list)
    labels: dict[str, str] = {}
    for edge in edges:
        graph[edge["from"]].append((edge["to"], edge))
        labels[edge["from"]] = edge["from_name"]
        labels[edge["to"]] = edge["to_name"]

    starts = [node for node, label in labels.items() if start in label]
    targets = {node for node, label in labels.items() if target in label}
    queue = deque((node, []) for node in starts)
    seen = set(starts)
    while queue:
        node, path = queue.popleft()
        if node in targets:
            return path
        for nxt, edge in graph.get(node, []):
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, path + [edge]))
    return []


def find_all_routes(edges: list[dict[str, str]], start: str) -> list[dict[str, str]]:
    graph: dict[str, list[tuple[str, dict[str, str]]]] = defaultdict(list)
    labels: dict[str, str] = {}
    for edge in edges:
        graph[edge["from"]].append((edge["to"], edge))
        labels[edge["from"]] = edge["from_name"]
        labels[edge["to"]] = edge["to_name"]

    starts = [node for node, label in labels.items() if start in label]
    queue = deque((node, []) for node in starts)
    seen = set(starts)
    routes: dict[str, dict[str, str]] = {}

    while queue:
        node, path = queue.popleft()
        if path:
            name = labels.get(node, node)
            if name not in routes:
                routes[name] = {
                    "target_name": name,
                    "target_node": node,
                    "steps": str(len(path)),
                    "first_from": path[0]["from_name"],
                    "first_to": path[0]["to_name"],
                    "first_kind": path[0]["kind"],
                    "path": " -> ".join([path[0]["from_name"]] + [edge["to_name"] for edge in path]),
                }
        for nxt, edge in graph.get(node, []):
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, path + [edge]))

    return sorted(routes.values(), key=lambda r: (int(r["steps"]), r["target_name"]))


def write_md(path: Path, scenes: list[dict[str, str]], transfers: list[dict[str, str]], edges: list[dict[str, str]]) -> None:
    route = find_route(edges, "大梁", "雲夢湖")
    lines = [
        "# M2 Route Graph Seed",
        "",
        f"- scene area nodes: {len(scenes)}",
        f"- transfer nodes: {len(transfers)}",
        f"- inferred edges: {len(edges)}",
        "",
        "## Key Scene IDs",
        "",
        "| name | scene_id | scene_code | map_resource | grid |",
        "|---|---:|---|---|---|",
    ]
    for row in scenes:
        if any(term in row["name"] for term in ("大梁", "雲夢湖", "豊河口")):
            lines.append(
                f"| {row['name']} | {row['scene_id']} | {row['scene_code']} | {row['map_resource']} | ({row['grid_x']},{row['grid_y']}) |"
            )
    lines += ["", "## 大梁到雲夢湖候选路径", ""]
    if route:
        for i, edge in enumerate(route, 1):
            lines.append(f"{i}. {edge['from_name']} -> {edge['to_name']} `{edge['kind']}` {edge['note']}")
    else:
        lines.append("No route found from current inferred graph.")
    lines.append("")
    lines.append("Note: `world_grid_adjacent` gives the map-door candidate chain. Exact portal rectangle still needs live PathFind dump per scene.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")


def write_routes_md(path: Path, routes: list[dict[str, str]], start: str) -> None:
    lines = [
        f"# Routes From {start}",
        "",
        f"- reachable named targets: {len(routes)}",
        "",
        "| target | steps | first step | path |",
        "|---|---:|---|---|",
    ]
    for row in routes[:300]:
        lines.append(
            f"| {row['target_name']} | {row['steps']} | {row['first_from']} -> {row['first_to']} | {row['path']} |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--from-name", default="大梁")
    parser.add_argument("--to-name", default="雲夢湖")
    args = parser.parse_args()

    _, transfers = parse_transfer()
    scenes = parse_scenes()
    edges = build_edges(scenes, transfers)

    write_csv(OUT_DIR / "ROUTE_SCENE_TABLE.csv", scenes)
    write_csv(OUT_DIR / "ROUTE_TRANSFER_TABLE.csv", transfers)
    write_csv(OUT_DIR / "ROUTE_GRAPH_SEED.csv", edges)
    write_md(OUT_DIR / "ROUTE_GRAPH_SEED.md", scenes, transfers, edges)
    all_routes = find_all_routes(edges, args.from_name)
    write_csv(OUT_DIR / "ROUTE_FROM_START.csv", all_routes)
    write_routes_md(OUT_DIR / "ROUTE_FROM_START.md", all_routes, args.from_name)

    route = find_route(edges, args.from_name, args.to_name)
    print(f"scene area nodes: {len(scenes)}")
    print(f"transfer nodes: {len(transfers)}")
    print(f"inferred edges: {len(edges)}")
    print(f"reachable from {args.from_name}: {len(all_routes)}")
    print(f"route {args.from_name} -> {args.to_name}:")
    if route:
        for i, edge in enumerate(route, 1):
            print(f"  {i}. {edge['from_name']} -> {edge['to_name']} [{edge['kind']}] {edge['note']}")
    else:
        print("  not found")


if __name__ == "__main__":
    main()
