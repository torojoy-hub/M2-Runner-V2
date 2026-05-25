# MEMORY_REBUILD_PACK — 归档说明

**此目录不是 Bus V2 运行路径。** 正式代码在仓库根目录：

- `runner_v2/` — 运行时
- `m2_attack_dll/` — DLL 源码
- `*.csv` — 数据表（根目录为唯一维护副本）

## 目录用途

| 子目录 | 说明 |
|--------|------|
| `runtime_refs/` | 旧版 Python 参考副本，勿修改后当生产代码 |
| `tables/` | CSV 历史快照，可能与根目录不同步 |
| `tools/` | 旧工具副本 |
| `dll_refs/` | 旧 DLL 片段 |

## 数据表

编辑路线/NPC/技能表请只改**项目根目录**下的 `*.csv`。  
发布打包由 `build_release.py` 的 `COPY_CSV_GLOB` 复制根目录 CSV。

同步快照到本 pack（可选）：

```bat
python tools/sync_csv_pack.py
```
