# 开发/诊断脚本（tools/）

所有脚本从 **`runner_v2.core.offsets`** 读取常量，勿再硬编码 `0x400000` / `0xE3DEB4` 等。

## 运行方式

在项目根目录（`RUNNER V2`）执行：

```bat
python tools\pickup_test_v2.py
python tools\pickup_debug.py
python tools\detect_scene.py
python tools\quiz_hook.py
python tools\test_libmem_hook.py
python tools\pf_dump_test.py
python tools\pickup_test_libmem.py
```

根目录同名文件为 **兼容转发**（`python pickup_test_v2.py` 仍可用）。

## 偏移来源

| 用途 | offsets 符号 |
|------|----------------|
| 模块基址 | `DEFAULT_GAME_IMAGE_BASE` |
| stage / 坐标 | `StaticRVA.STAGE`, `PLAYER_WORLD_*` |
| 地面拾取 | `GroundPickupCall.TAKE_GROUND_ITEM_RVA` |
| 用药 | `UseItemCall.INSTANCE_LOOKUP_RVA` |
| 答题 Hook | `QuizCall.CAPTURE_RVA` → 绝对 `0x007498F0` |
| 攻击 wrapper 测试 | `AttackCall.WRAPPER_RVA_LEGACY` |
| pathfind 指纹 | `PathfindProbe`, `StageChild.PATHFIND` |

辅助函数：`image_abs(rva)` = 基址 + RVA。

## 维护脚本

| 脚本 | 作用 |
|------|------|
| `tools/sync_dll_offsets.py` | 从 `offsets.py` 生成 `m2_attack_dll/offsets_from_python.h`（编译前自动调用） |
| `tools/sync_csv_pack.py` | 根目录 CSV → `MEMORY_REBUILD_PACK/tables/` 快照 |

进程权限与远程 shellcode：`runner_v2/win_process.py`（最小 OpenProcess + RW→RX）。
