# -*- coding: utf-8 -*-
"""
smoke_pure_memory.py — 纯内存挂机 Smoke 测试

检查项：
1. import runner_v2.app / core_combat_plugin / memory / potion 不 import ultralytics
2. load_config() 默认 external_attack_enabled == False
3. load_config() 默认 dll_attack_enabled == True
4. load_config() 默认 vu_enabled == False
5. ProcessMemory({}, print) 不异常
6. 可选：检测 configs/runner_v2_config.json 存在

运行：.venv\Scripts\python.exe tools\smoke_pure_memory.py
"""
from __future__ import annotations

import sys
from pathlib import Path

# 添加项目根目录到 sys.path
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, msg: str = ""):
    results.append((name, ok, msg))
    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {name}" + (f" — {msg}" if msg else ""))


def test_imports_no_ultralytics():
    """检查 runner_v2 核心模块不引入 ultralytics"""
    import sys
    before = set(sys.modules.keys())
    
    try:
        from runner_v2 import app
        from runner_v2 import core_combat_plugin
        from runner_v2 import memory
        from runner_v2 import potion
        ok = "ultralytics" not in sys.modules
        check("import runner_v2.* 不引入 ultralytics", ok, 
              "ultralytics 未被导入" if ok else "ultralytics 被导入")
    except Exception as e:
        check("import runner_v2.* 不引入 ultralytics", False, str(e))


def test_config_defaults():
    """检查 load_config() 默认值"""
    try:
        from runner_v2.config import load_config
        cfg = load_config()
        
        # external_attack_enabled 默认 False
        ext_atk = cfg.get("external_attack_enabled", True)
        check("load_config() external_attack_enabled == False", 
              ext_atk == False, f"实际值: {ext_atk}")
        
        # dll_attack_enabled 默认 True (注意 config.py 中有两次定义，后者覆盖前者)
        dll_atk = cfg.get("dll_attack_enabled", False)
        check("load_config() dll_attack_enabled == True", 
              dll_atk == True, f"实际值: {dll_atk}")
        
        # vu_enabled 默认 False
        vu_en = cfg.get("vu_enabled", True)
        check("load_config() vu_enabled == False", 
              vu_en == False, f"实际值: {vu_en}")
    except Exception as e:
        check("load_config() 默认值检查", False, str(e))


def test_process_memory_instantiation():
    """检查 ProcessMemory({}, print) 不异常"""
    try:
        from runner_v2.memory import ProcessMemory
        mem = ProcessMemory({}, print)
        check("ProcessMemory({}, print) 不异常", True)
    except Exception as e:
        check("ProcessMemory({}, print) 不异常", False, str(e))


def test_config_file_exists():
    """可选：检测 configs/runner_v2_config.json 存在"""
    config_path = ROOT / "configs" / "runner_v2_config.json"
    exists = config_path.exists()
    check("configs/runner_v2_config.json 存在", exists, 
          str(config_path) if exists else "文件不存在（首次运行会自动创建）")


def main():
    print("=" * 60)
    print("RUNNER V2 纯内存 Smoke 测试")
    print("=" * 60)
    print()
    
    test_imports_no_ultralytics()
    test_config_defaults()
    test_process_memory_instantiation()
    test_config_file_exists()
    
    print()
    print("=" * 60)
    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"结果: {passed}/{total} PASS")
    
    if passed == total:
        print("全部测试通过！")
        return 0
    else:
        print("存在失败的测试！")
        return 1


if __name__ == "__main__":
    sys.exit(main())
