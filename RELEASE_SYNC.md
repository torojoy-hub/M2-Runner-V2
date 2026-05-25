# RUNNER V2 Release Build 同步规则

更新时间：2026-05-23

本文档说明主目录与 `release_build/` 目录之间必须双份更新的文件路径。

## 必须同步的路径

### runner_v2/*.py（除 `__pycache__`）

主目录修改后，必须同步到 `release_build/runner_v2/`：

```
runner_v2/app.py
runner_v2/core_combat_plugin.py
runner_v2/runner_loop.py
runner_v2/memory_radar.py
runner_v2/pipe_writer.py
runner_v2/pipe_gateway.py
runner_v2/event_bus.py
runner_v2/quiz_guard.py
runner_v2/config.py
runner_v2/item_table.py
runner_v2/libmem_wrapper.py
runner_v2/logger.py
runner_v2/m2_dll_injector.py
runner_v2/m2_pipe_client.py
runner_v2/memory.py
runner_v2/potion.py
runner_v2/supply.py
runner_v2/windows.py
runner_v2/navigation.py  # NEW
runner_v2/__init__.py
```

**注意**：以下文件已废弃，可从 release 移除或标记废弃：
- `runner_v2/vision.py` — YOLO 视觉（DEPRECATED）
- `runner_v2/vu.py` — VU 模拟（DEPRECATED）
- `runner_v2/auto_answer.py` — OCR 答题（DEPRECATED）

### configs/runner_v2_config.json

```
configs/runner_v2_config.json
```

配置文件修改后必须同步。

### m2_attack_dll/*

```
m2_attack_dll/m2_attack_dll.c
m2_attack_dll/m2_attack_dll.h
m2_attack_dll/m2_attack_dll.def
m2_attack_dll/build.bat
m2_attack_dll/*.dll  # 编译产物
```

DLL 源码或编译产物修改后必须同步。

### 根目录文件

```
requirements_v2.txt
INSTALL_RUNNER_V2_ENV.bat
Start_RUNNER_V2.bat
run_v2.py
updater.py
version.json
libmem.dll
ITEM_ID_TABLE.csv
README.md
```

## 同步命令示例

### 从主目录同步到 release_build

```powershell
# 同步 runner_v2/*.py
Copy-Item -Path "runner_v2\*.py" -Destination "release_build\runner_v2\" -Force

# 同步 configs
Copy-Item -Path "configs\runner_v2_config.json" -Destination "release_build\configs\" -Force

# 同步 m2_attack_dll
Copy-Item -Path "m2_attack_dll\*" -Destination "release_build\m2_attack_dll\" -Force -Recurse

# 同步根目录文件
Copy-Item -Path "requirements_v2.txt", "INSTALL_RUNNER_V2_ENV.bat", "Start_RUNNER_V2.bat", "run_v2.py", "updater.py", "version.json", "libmem.dll", "ITEM_ID_TABLE.csv", "README.md" -Destination "release_build\" -Force
```

### 验证同步完整性

```powershell
# 比较 runner_v2 目录
Compare-Object (Get-ChildItem "runner_v2\*.py" -Name) (Get-ChildItem "release_build\runner_v2\*.py" -Name)

# 比较配置文件
fc "configs\runner_v2_config.json" "release_build\configs\runner_v2_config.json"
```

## 废弃文件处理

以下文件在 `release_build/` 中应删除或标记废弃：

```
release_build/runner_v2/vision.py     # 删除或添加 DEPRECATED 注释
release_build/runner_v2/vu.py         # 删除或添加 DEPRECATED 注释
release_build/runner_v2/auto_answer.py # 删除或添加 DEPRECATED 注释
```

建议：在文件顶部添加 `# DEPRECATED: 此文件已废弃，计划删除` 注释。

## 发布检查清单

发布前确认：

- [ ] `runner_v2/*.py` 已同步
- [ ] `configs/runner_v2_config.json` 已同步
- [ ] `m2_attack_dll/*` 已同步
- [ ] `requirements_v2.txt` 已同步
- [ ] `version.json` 版本号已更新
- [ ] 废弃文件已标记或删除
- [ ] Smoke 测试通过：`.venv\Scripts\python.exe tools\smoke_pure_memory.py`
