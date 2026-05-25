"""
build_release.py — M2 Runner V2 发布版打包脚本

用法:
  python build_release.py          # 完整打包
  python build_release.py --nozip  # 只复制文件，不压缩
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent.resolve()
RELEASE_DIR = ROOT / "release_build"
VERSION_FILE = ROOT / "version.json"
VERSION_TXT = ROOT / "version_v2.txt"

COPY_FILES = [
    "Start_RUNNER_V2.bat",
    "run_v2.py",
    "updater.py",
    "requirements_v2.txt",
    "INSTALL_RUNNER_V2_ENV.bat",
    "version.json",
    "version_v2.txt",
    ".gitignore",
    "README.md",
    "libmem.dll",
    "libmem.lib",
    "ITEM_ID_TABLE.csv",
    "一键编译DLL.bat",
]

COPY_DIRS = [
    ("runner_v2", "runner_v2"),
    ("configs", "configs"),
    ("tools", "tools"),
    ("docs", "docs"),
]

# 路线 / 技能 / NPC 等数据表（根目录 *.csv）
COPY_CSV_GLOB = "*.csv"

EXCLUDE_PATTERNS = {"__pycache__", ".git", ".venv", "node_modules"}

DLL_SOURCES = [
    ("m2_attack_dll", "m2_attack_dll"),
]

log = lambda m: print(f"[BUILD] {m}")


def read_version() -> str:
    if not VERSION_FILE.exists():
        log(f"ERROR: {VERSION_FILE} not found")
        sys.exit(1)
    data = json.loads(VERSION_FILE.read_text(encoding="utf-8"))
    ver = str(data["version"])
    VERSION_TXT.write_text(ver + "\n", encoding="utf-8")
    return ver


def sync_updater_config(version_data: dict) -> None:
    """Keep updater.py defaults aligned with version.json when placeholders are set."""
    owner = version_data.get("github_owner") or ""
    repo = version_data.get("github_repo") or ""
    if owner.startswith("YOUR_") or not repo:
        return
    log(f"updater target: {owner}/{repo} (configure updater.py if needed)")


def build_dll() -> None:
    for bat_name in ("build_audit_fix.bat", "build.bat"):
        build_bat = ROOT / "m2_attack_dll" / bat_name
        if not build_bat.exists():
            continue
        log(f"编译 DLL ({bat_name})...")
        try:
            proc = subprocess.run(
                ["cmd.exe", "/c", str(build_bat)],
                cwd=str(ROOT / "m2_attack_dll"),
                timeout=180,
            )
            if proc.returncode != 0:
                log(f"DLL 编译退出码 {proc.returncode} ({bat_name})")
            else:
                log(f"DLL 编译完成 ({bat_name})")
                return
        except subprocess.TimeoutExpired:
            log("DLL 编译超时")
        except Exception as e:
            log(f"DLL 编译失败: {e}")
    log("跳过 DLL 编译 (无 build bat 或未安装 MSVC)")


def copy_files() -> None:
    if RELEASE_DIR.exists():
        shutil.rmtree(RELEASE_DIR)
    RELEASE_DIR.mkdir(parents=True)

    for _src, dst in COPY_DIRS:
        (RELEASE_DIR / dst).mkdir(parents=True, exist_ok=True)
    (RELEASE_DIR / "m2_attack_dll").mkdir(parents=True, exist_ok=True)
    (RELEASE_DIR / "logs").mkdir(parents=True, exist_ok=True)
    (RELEASE_DIR / "exports").mkdir(parents=True, exist_ok=True)

    for fname in COPY_FILES:
        src = ROOT / fname
        if src.exists():
            shutil.copy2(src, RELEASE_DIR / fname)
            log(f"  {fname}")
        else:
            log(f"  [跳过] {fname} 不存在")

    for csv_path in sorted(ROOT.glob(COPY_CSV_GLOB)):
        if csv_path.is_file():
            shutil.copy2(csv_path, RELEASE_DIR / csv_path.name)
            log(f"  {csv_path.name}")

    for src_dir, dst_dir in COPY_DIRS:
        src_path = ROOT / src_dir
        dst_path = RELEASE_DIR / dst_dir
        if not src_path.exists():
            continue
        for item in src_path.rglob("*"):
            if item.is_dir():
                continue
            rel = item.relative_to(src_path)
            if any(p in EXCLUDE_PATTERNS for p in rel.parts):
                continue
            if item.suffix in (".py", ".json", ".csv", ".txt", ".md", ".bat"):
                target = dst_path / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, target)
        log(f"  {src_dir}/")

    for src_dir, dst_dir in DLL_SOURCES:
        src_path = ROOT / src_dir
        dst_path = RELEASE_DIR / dst_dir
        if not src_path.exists():
            continue
        for fname in (
            "m2_attack_dll.c",
            "m2_attack_dll.h",
            "m2_attack_dll.def",
            "build.bat",
            "build_audit_fix.bat",
        ):
            f = src_path / fname
            if f.exists():
                shutil.copy2(f, dst_path / fname)
                log(f"  {src_dir}/{fname}")

    for dll_name in ("m2_attack_dll.dll", "m2_attack_dll2.dll", "m2_attack_dll3.dll"):
        src = ROOT / "m2_attack_dll" / dll_name
        if src.exists():
            shutil.copy2(src, RELEASE_DIR / "m2_attack_dll" / dll_name)
            log(f"  m2_attack_dll/{dll_name}")


def create_zip(version: str) -> None:
    zip_name = ROOT / f"M2-Runner-V2_v{version}.zip"
    if zip_name.exists():
        zip_name.unlink()
    log(f"打包 ZIP: {zip_name.name}")
    with zipfile.ZipFile(zip_name, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in RELEASE_DIR.rglob("*"):
            if item.is_dir():
                continue
            rel = item.relative_to(RELEASE_DIR)
            zf.write(item, rel)
    size = zip_name.stat().st_size
    log(f"ZIP 完成: {zip_name.name} ({size // 1024} KB)")


def main() -> None:
    parser = argparse.ArgumentParser(description="M2 Runner V2 发布版打包")
    parser.add_argument("--nozip", action="store_true", help="不打包 ZIP")
    args = parser.parse_args()

    print("=" * 50)
    print("  M2 Runner V2 发布版打包")
    print("=" * 50)

    version_data = json.loads(VERSION_FILE.read_text(encoding="utf-8"))
    version = read_version()
    sync_updater_config(version_data)
    log(f"版本: {version}")

    build_dll()
    copy_files()
    if not args.nozip:
        create_zip(version)

    print()
    log("全部完成！")
    if not args.nozip:
        print(f"\n  输出: {ROOT / f'M2-Runner-V2_v{version}.zip'}")
    else:
        print(f"\n  发布目录: {RELEASE_DIR}")


if __name__ == "__main__":
    main()
