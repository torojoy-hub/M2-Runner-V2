# P1 — DLL / 临时文件清单（archive · delete 候选）

> **本轮：** 只列清单，不批量删除。删除前确认游戏未加载、无脚本引用。  
> **唯一生产 DLL（配置 + 源码）：** `m2_attack_dll/m2_attack_dll2.dll`（由 `m2_attack_dll.c` 编译）

---

## 0. 扫描摘要（2026-05-26 审计）

| 扫描范围 | `.dll` 入库 | 备注 |
|----------|-------------|------|
| `m2_attack_dll/` | 0（gitignore） | 仅 7 个源/构建文件 |
| 项目根目录 | 0 | 无 `m2_attack_dll2.dll` 等入库 |
| `release_build/` | **不存在** | 无 release 目录 |

---

## 1. 当前 `m2_attack_dll/` 目录（仓库内）

| 文件 | 分类 | 动作 |
|------|------|------|
| `m2_attack_dll.c` | **生产源码** | **保留** |
| `m2_attack_dll.h` | **生产头文件** | **保留**（P1 后修正头注释） |
| `m2_attack_dll.def` | **生产链接** | **保留** |
| `offsets_from_python.h` | **生成物**（`tools/sync_dll_offsets.py`） | **保留** |
| `build.bat` | **生产构建** | **保留** |
| `build_and_copy.bat` | **生产构建 → 复制到 m2_attack_dll2.dll** | **保留** |
| `libmem.h` | 依赖头 | **保留** |

**目录内无 `.dll` 入库**（`.gitignore` 排除 `m2_attack_dll/*.dll`）。本地编译产物：

| 本地产物（通常 gitignore） | 分类 | 动作 |
|---------------------------|------|------|
| `m2_attack_dll2.dll` | **唯一生产二进制** | **保留**；必须与配置 `dll_attack_path` 一致 |
| `m2_out.dll` | build 中间名 | **可删**（`build_and_copy.bat` 中间文件） |
| `m2_attack_dll.obj` / `m2_out.exp` / `m2_out.lib` | MSVC 中间文件 | **可删** |

---

## 2. 禁止作为 `dll_attack_path` 的路径片段

| 片段 / 文件名 | 原因 |
|---------------|------|
| `m2_attack_dll3.dll` | 旧实验构建 |
| `m2_attack_dll4.dll` / `m2_attack_dll4_tmp.dll` | 旧实验 / 临时 |
| `m2_attack_dll5.dll` / `m2_attack_dll6.dll` | 旧副本 |
| `m2_attack_dll_v2.dll` | 旧命名 |
| `m2_attack_dll.dll`（无 `2`） | 非当前生产名 |
| `*_tmp*.dll` / `*.tmp0` | 临时 |
| `pipe_thread_direct_legacy`（route 内） | 旧 DLL 自报 route |

校验：`runner_v2/config.py::audit_production_dll_path()`、`tools/smoke_p1_memory_dll_contract.py`

---

## 3. 仓库其他位置（非 `m2_attack_dll/`）

### 3.1 应 **archive only**（勿作 runtime import）

| 路径 | 说明 |
|------|------|
| `MEMORY_REBUILD_PACK/dll_refs/m2_attack_dll.c` | 归档副本，非生产 |
| `MEMORY_REBUILD_PACK/dll_refs/*.dll` | 历史二进制 |
| `MEMORY_REBUILD_PACK/dll_refs/dll3.disasm.txt` / `dll4.disasm.txt` | 反汇编 dump（**当前磁盘无此文件**；仅文档/历史提及） |
| `MEMORY_REBUILD_PACK/dll_refs/_build_v2.bat` / `_build_v3.bat` | 旧构建脚本 |

### 3.2 根目录 / tools（引用旧 DLL 名 — 文档或一次性脚本）

| 路径 | 说明 | 动作 |
|------|------|------|
| `build_release.py` | 可复制 `m2_attack_dll.dll` / `dll3` 到 release | **勿改默认 config**；release 打包时注意只带 `m2_attack_dll2.dll` |
| `tools/build_audit_dll.py` | 编译到 `m2_attack_dll2.dll` | **保留** |
| `m2_attack_dll2.dll`（仓库根，若存在） | 易与配置路径混淆 | **delete 候选**；应只保留 `m2_attack_dll/m2_attack_dll2.dll` |

### 3.3 已删除 / 不应恢复（git 历史）

| 项 | 说明 |
|----|------|
| `m2_attack_dll/build_audit_fix.bat` | 已移除 |
| `m2_attack_dll/_build_*.bat` | 已移除 |
| `m2_attack_dll/*.disasm.txt` | 已移除 |

---

## 4. 配置唯一性（审计结果）

| 来源 | `dll_attack_path` |
|------|-------------------|
| `runner_v2/config.py` `DEFAULT_CONFIG` | `m2_attack_dll/m2_attack_dll2.dll` |
| `configs/runner_v2_config.json` | `m2_attack_dll/m2_attack_dll2.dll` |

无第二套 `dll_attack_path` 默认值。

---

## 5. 安全删除顺序（人工执行）

**DLL 运维硬规则（完整版）：** `docs/MEMORY_DLL_CONTRACT.md` §0 — 出现 `WARN already_injected` 则当前测试 **无效**，必须重启游戏并重新注入。

1. 关闭 `game_m2.exe`（释放已加载 DLL）
2. `cd m2_attack_dll && build_and_copy.bat` 生成最新 `m2_attack_dll2.dll`
3. 删除根目录重复 `m2_attack_dll2.dll`（若存在且与 `m2_attack_dll/` 下不一致）
4. 删除 `m2_out.dll`、`*.obj`、`*.exp`、`*.lib`
5. 将 `MEMORY_REBUILD_PACK/dll_refs/` 整目录视为只读 archive（不删除非磁盘紧张）

---

## 6. 分类清单（任务 3 交付）

| # | 类别 | 当前仓库状态 | 建议 |
|---|------|--------------|------|
| 1 | **生产 DLL** | `m2_attack_dll/m2_attack_dll2.dll`（本地编译，配置 SSOT） | **保留** |
| 2 | **旧 DLL** | 无入库；历史名 dll3~6 / `m2_attack_dll.dll` 仅文档或 PACK | **勿写入 config** |
| 3 | **tmp DLL** | 无入库；`m2_out.dll`、`*_tmp.dll` 为本地中间 | **可删**（游戏关闭后） |
| 4 | **disasm** | `m2_attack_dll/` 无；PACK 曾引用 dll3/4 disasm | **archive**（若再现则勿 runtime） |
| 5 | **临时 build bat** | PACK: `_build_v2.bat`、`_build_v3.bat`（产出 dll3）；`tools/build_audit_dll.py` 引用已删的 `build_audit_fix.bat` | **archive / 修脚本** |
| 6 | **根目录 DLL** | 扫描无 | 若本地出现 → **delete 候选** |

---

## 7. 相关文档

- `docs/MEMORY_DLL_CONTRACT.md` — 四一致、route、offset SSOT
- `docs/MODULE_STATUS.md` — P1 ARCH_READY 与验收项
