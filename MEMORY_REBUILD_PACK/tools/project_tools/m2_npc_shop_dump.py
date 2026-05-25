from __future__ import annotations

import csv
import struct
import zlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TABLE_DIR = Path(r"D:\M2神甲奇兵\data\table")


def read_btb(name: str) -> list[list[str]]:
    data = zlib.decompress((TABLE_DIR / name).read_bytes()[4:])
    rows, cols = struct.unpack_from("<II", data, 0x0C)
    off = 0x14
    table: list[list[str]] = []
    for _ in range(rows):
        row: list[str] = []
        for _ in range(cols):
            length = struct.unpack_from("<I", data, off)[0]
            off += 4
            raw = data[off : off + length]
            off += length
            row.append(raw.decode("big5", "replace") if raw else "")
        table.append(row)
    return table


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8-sig")
        return
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def load_global_npc() -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for row in read_btb("globalnpc.btb"):
        npc_id = row[0]
        out[npc_id] = {
            "npc_id": npc_id,
            "npc_name": row[1] if len(row) > 1 else "",
            "model": row[2] if len(row) > 2 else "",
            "gender_or_type_c003": row[3] if len(row) > 3 else "",
            "raw_c004": row[4] if len(row) > 4 else "",
            "raw_c005": row[5] if len(row) > 5 else "",
            "raw_c006": row[6] if len(row) > 6 else "",
            "raw_c007": row[7] if len(row) > 7 else "",
            "raw_c008": row[8] if len(row) > 8 else "",
            "raw_c009": row[9] if len(row) > 9 else "",
        }
    return out


def load_scene_names() -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        with (ROOT / "ROUTE_SCENE_TABLE.csv").open("r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                out.setdefault(row["scene_id"], row["name"])
    except Exception:
        pass
    return out


def local_npcs(global_npc: dict[str, dict[str, str]], scene_names: dict[str, str]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for path in sorted(TABLE_DIR.glob("localnpc*.btb"), key=lambda p: int(p.stem.replace("localnpc", ""))):
        scene_id = path.stem.replace("localnpc", "")
        table = read_btb(path.name)
        for row in table:
            npc_id = row[1] if len(row) > 1 else ""
            g = global_npc.get(npc_id, {})
            rows.append(
                {
                    "scene_id": scene_id,
                    "scene_name_hint": scene_names.get(scene_id, ""),
                    "local_index": row[0] if len(row) > 0 else "",
                    "npc_id": npc_id,
                    "npc_name": g.get("npc_name", ""),
                    "model": g.get("model", ""),
                    "x": row[2] if len(row) > 2 else "",
                    "y": row[3] if len(row) > 3 else "",
                    "z": row[4] if len(row) > 4 else "",
                    "dir_or_range_c005": row[5] if len(row) > 5 else "",
                    "range_c006": row[6] if len(row) > 6 else "",
                    "flag_c007": row[7] if len(row) > 7 else "",
                    "action_or_script_c009": row[9] if len(row) > 9 else "",
                    "global_raw_c004": g.get("raw_c004", ""),
                    "global_raw_c005": g.get("raw_c005", ""),
                    "global_raw_c006": g.get("raw_c006", ""),
                    "global_raw_c007": g.get("raw_c007", ""),
                    "global_raw_c008": g.get("raw_c008", ""),
                    "global_raw_c009": g.get("raw_c009", ""),
                }
            )
    return rows


def sale_lists() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    table = read_btb("salelist.btb")
    for idx, row in enumerate(table):
        rows.append(
            {
                "sale_list_id_or_index": str(idx),
                "item_count": str(len([x for x in row if x])),
                "item_ids": "|".join(x for x in row if x),
            }
        )
    return rows


def repair_npcs() -> list[dict[str, str]]:
    rows = []
    for row in read_btb("npcrepair.btb"):
        rows.append({"npc_id": row[0], "repair_cost_or_group": row[1] if len(row) > 1 else ""})
    return rows


def main() -> None:
    global_npc = load_global_npc()
    scene_names = load_scene_names()
    npc_rows = local_npcs(global_npc, scene_names)
    sales = sale_lists()
    repairs = repair_npcs()
    repair_set = {r["npc_id"] for r in repairs}
    for row in npc_rows:
        row["is_repair_npc"] = "1" if row["npc_id"] in repair_set else "0"

    write_csv(ROOT / "NPC_LOCAL_TABLE.csv", npc_rows)
    write_csv(ROOT / "NPC_SALELIST_TABLE.csv", sales)
    write_csv(ROOT / "NPC_REPAIR_TABLE.csv", repairs)

    daliang = [r for r in npc_rows if r["scene_id"] in {"28", "17"}]
    md = [
        "# NPC / Shop Tables",
        "",
        f"- local npc rows: {len(npc_rows)}",
        f"- sale list rows: {len(sales)}",
        f"- repair npc rows: {len(repairs)}",
        "",
        "## 大梁相关 NPC",
        "",
        "| scene | local | npc_id | name | x | y | z | repair |",
        "|---|---:|---:|---|---:|---:|---:|---:|",
    ]
    for r in daliang:
        md.append(
            f"| {r['scene_id']} {r['scene_name_hint']} | {r['local_index']} | {r['npc_id']} | {r['npc_name']} | {r['x']} | {r['y']} | {r['z']} | {r['is_repair_npc']} |"
        )
    (ROOT / "NPC_SHOP_TABLES.md").write_text("\n".join(md) + "\n", encoding="utf-8-sig")
    print(f"local npc rows={len(npc_rows)}")
    print(f"sale lists={len(sales)} repair npcs={len(repairs)}")


if __name__ == "__main__":
    main()
