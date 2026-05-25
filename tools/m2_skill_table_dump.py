from __future__ import annotations

import csv
import struct
import zlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TABLE_DIR = Path(r"D:\M2神甲奇兵\data\table")


def read_btb_table(name: str) -> list[list[str]]:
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


def dump_raw(name: str, out_name: str) -> list[list[str]]:
    table = read_btb_table(name)
    max_cols = max(len(row) for row in table)
    rows = []
    for row in table:
        rows.append({f"c{i:03d}": row[i] if i < len(row) else "" for i in range(max_cols)})
    write_csv(ROOT / out_name, rows)
    return table


def compact_skill_rows(table: list[list[str]]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for row in table:
        def c(idx: int) -> str:
            return row[idx] if idx < len(row) else ""

        # Columns are not fully named yet. These are stable, observed fields plus
        # resource-check candidates already located in sub_66A450.
        rows.append(
            {
                "skill_id": c(0),
                "name": c(1),
                "icon": c(2),
                "c003": c(3),
                "c004": c(4),
                "c005": c(5),
                "c006": c(6),
                "c007": c(7),
                "c008": c(8),
                "c009": c(9),
                "c010": c(10),
                "c011": c(11),
                "c012": c(12),
                "c013": c(13),
                "c014": c(14),
                "c015": c(15),
                "item_req_1_id_c016": c(16),
                "item_req_1_count_c020": c(20),
                "item_req_2_id_c024": c(24),
                "item_req_2_count_c028": c(28),
                "item_req_3_id_c032": c(32),
                "item_req_3_count_c036": c(36),
                "item_req_4_id_c040": c(40),
                "item_req_4_count_c044": c(44),
                "item_req_5_id_c048": c(48),
                "item_req_5_count_c052": c(52),
                "tail_c053": c(53),
                "tail_c054": c(54),
                "tail_c055": c(55),
                "tail_c056": c(56),
                "tail_c057": c(57),
                "tail_c058": c(58),
                "tail_c059": c(59),
                "tail_c060": c(60),
                "tail_c061": c(61),
                "tail_c062": c(62),
                "tail_c063": c(63),
                "tail_c064": c(64),
            }
        )
    return rows


def compact_jobskill_rows(table: list[list[str]]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for row in table:
        def c(idx: int) -> str:
            return row[idx] if idx < len(row) else ""

        rows.append(
            {
                "jobskill_id_or_skill_id": c(0),
                "name": c(1),
                "icon": c(2),
                "job_or_class_c003": c(3),
                "category_c004": c(4),
                "flags_c005_to_c024": "|".join(c(i) for i in range(5, 25)),
                "raw_tail_c025_to_c209": "|".join(c(i) for i in range(25, len(row))),
            }
        )
    return rows


def write_md(skill_compact: list[dict[str, str]], job_compact: list[dict[str, str]]) -> None:
    sample = skill_compact[:80]
    lines = [
        "# M2 Skill Tables",
        "",
        f"- skill.btb rows: {len(skill_compact)}",
        f"- jobskill.btb rows: {len(job_compact)}",
        "",
        "## Files",
        "",
        "- SKILL_TABLE_RAW.csv: all 65 skill.btb columns",
        "- SKILL_TABLE_COMPACT.csv: stable id/name/icon plus resource-check candidate fields",
        "- JOB_SKILL_TABLE_RAW.csv: all 210 jobskill.btb columns",
        "- JOB_SKILL_TABLE_COMPACT.csv: compact job skill index",
        "",
        "## Important Columns",
        "",
        "| field | meaning | status |",
        "|---|---|---|",
        "| c000 | skill id | stable |",
        "| c001 | skill name | stable |",
        "| c002 | icon/resource | stable |",
        "| c016/c020, c024/c028, c032/c036, c040/c044, c048/c052 | item requirement id/count candidates used by sub_66A450 | needs per-skill confirmation |",
        "",
        "## Sample Skills",
        "",
        "| skill_id | name | icon | c003 | c004 | c005 |",
        "|---:|---|---|---|---|---|",
    ]
    for row in sample:
        lines.append(
            f"| {row['skill_id']} | {row['name']} | {row['icon']} | {row['c003']} | {row['c004']} | {row['c005']} |"
        )
    (ROOT / "SKILL_TABLES.md").write_text("\n".join(lines) + "\n", encoding="utf-8-sig")


def main() -> None:
    skill = dump_raw("skill.btb", "SKILL_TABLE_RAW.csv")
    jobskill = dump_raw("jobskill.btb", "JOB_SKILL_TABLE_RAW.csv")
    skill_compact = compact_skill_rows(skill)
    job_compact = compact_jobskill_rows(jobskill)
    write_csv(ROOT / "SKILL_TABLE_COMPACT.csv", skill_compact)
    write_csv(ROOT / "JOB_SKILL_TABLE_COMPACT.csv", job_compact)
    write_md(skill_compact, job_compact)
    print(f"skill.btb rows={len(skill)} cols={len(skill[0]) if skill else 0}")
    print(f"jobskill.btb rows={len(jobskill)} cols={len(jobskill[0]) if jobskill else 0}")
    print("wrote SKILL_TABLE_RAW.csv SKILL_TABLE_COMPACT.csv JOB_SKILL_TABLE_RAW.csv JOB_SKILL_TABLE_COMPACT.csv SKILL_TABLES.md")


if __name__ == "__main__":
    main()
