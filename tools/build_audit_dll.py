# -*- coding: utf-8 -*-
"""
编译「审计修复版」m2_attack_dll2.dll（Runner 默认 dll_attack_path）。

用法（仓库根目录 RUNNER V2）：
  python tools/build_audit_dll.py

需要：Visual Studio 含 MSVC x86（脚本会尝试自动 vcvarsall x86）。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DLL_DIR = ROOT / "m2_attack_dll"
BAT = DLL_DIR / "build_audit_fix.bat"
OUT_DLL = DLL_DIR / "m2_attack_dll2.dll"


def main() -> int:
    if not BAT.is_file():
        print(f"[build_audit_dll] missing: {BAT}")
        return 1
    print(f"[build_audit_dll] running {BAT}")
    proc = subprocess.run(
        ["cmd", "/c", str(BAT)],
        cwd=str(DLL_DIR),
        capture_output=False,
    )
    if proc.returncode != 0:
        print("[build_audit_dll] FAILED")
        return proc.returncode
    if not OUT_DLL.is_file():
        print(f"[build_audit_dll] FAILED: {OUT_DLL} not found")
        return 1
    size = OUT_DLL.stat().st_size
    print(f"[build_audit_dll] OK: {OUT_DLL} ({size} bytes)")
    print("[build_audit_dll] Restart game + Runner to load new DLL.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
