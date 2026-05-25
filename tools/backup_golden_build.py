"""
备份「拾取+攻击」稳定版快照。

用法（在 RUNNER V2 根目录）:
  python tools/backup_golden_build.py
  python tools/backup_golden_build.py --label pickup_attack_perfect
"""
from __future__ import annotations

import argparse
import json
import zipfile
from datetime import datetime
from pathlib import Path

try:
    from tools._dev_bootstrap import ensure_project_root
except ImportError:
    from _dev_bootstrap import ensure_project_root

ROOT = ensure_project_root()
BACKUPS = ROOT / "backups"
VERSION_FILE = ROOT / "version.json"

SKIP_DIRS = {
    "__pycache__",
    ".git",
    ".venv",
    "node_modules",
    "backups",
    "release_build",
    "MEMORY_REBUILD_PACK",
}
SKIP_SUFFIX = {".pyc", ".pyo"}


def read_version() -> str:
    if VERSION_FILE.is_file():
        try:
            return str(json.loads(VERSION_FILE.read_text(encoding="utf-8")).get("version", ""))
        except Exception:
            pass
    return datetime.now().strftime("%Y.%m.%d.%H%M")


def should_skip(path: Path) -> bool:
    if any(p in SKIP_DIRS for p in path.parts):
        return True
    if path.suffix.lower() in SKIP_SUFFIX:
        return True
    return False


def main() -> None:
    parser = argparse.ArgumentParser(description="备份 Runner V2 黄金快照")
    parser.add_argument("--label", default="pickup_attack_perfect", help="备份标签")
    args = parser.parse_args()

    ver = read_version()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    BACKUPS.mkdir(parents=True, exist_ok=True)
    zip_path = BACKUPS / f"M2-Runner-V2_{args.label}_v{ver}_{ts}.zip"

    count = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in ROOT.rglob("*"):
            if item.is_dir():
                continue
            rel = item.relative_to(ROOT)
            if should_skip(item):
                continue
            zf.write(item, rel.as_posix())
            count += 1

        note = (
            f"label={args.label}\n"
            f"version={ver}\n"
            f"created={ts}\n"
            f"files={count}\n"
            "note=golden backup: pickup + attack stable\n"
        )
        zf.writestr("BACKUP_README.txt", note)

    size_kb = zip_path.stat().st_size // 1024
    print(f"[BACKUP] wrote {zip_path}")
    print(f"[BACKUP] {count} files, {size_kb} KB")


if __name__ == "__main__":
    main()
