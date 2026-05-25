# P2/P3 级问题摘要（26 项）

对照仓库现状（Bus V2 主线：`runner_v2/` + `m2_attack_dll/`）。  
**P0/P1** 见 `docs/AUDIT_STATUS.md`。

---

## 一、架构问题（约 8 项）

| # | 问题 | 现状 | 风险 | 建议 |
|---|------|------|------|------|
| A1 | **Offsets 三处维护** | ① `runner_v2/core/offsets.py`（设计上的 SSOT）② `config.py` 再导出一份十六进制字符串 ③ `m2_attack_dll.c` 内 `#define OFFSET_*` | 改偏移易漏改 DLL，运行时与扫描不一致 | 短期：改偏移只改 `offsets.py`，用脚本生成 `.h` 片段或 CI diff；长期：DLL 偏移由 pipe `SET_ATTACK_OFFSET` 下发，C 里只保留协议常量 |
| A2 | **数据类型四重定义** | `MonsterRow`（memory）、`MonsterRecord`（contracts）、`MonsterSnapshot`（event_bus）、`M2MonsterData`（DLL 68B） | 字段/语义漂移，映射层负担 | 保留 bus 层 `MonsterSnapshot`；contracts 作 FSM 输入；`mappers.py` 为唯一转换；避免在新代码里直接传 `MonsterRow` 出 memory 模块 |
| A3 | **攻击逻辑重复** | `SyncWriterAttackGateway`（生产）、`RpmAttackGateway`（测试）、`memory.py` 内远程调用、`pipe_attack.py`、DLL Timer/直调 | 双路径易绕过 PipeWriter 限流 | 生产路径仅 `CoreCombatEngine` → `create_attack_gateway(writer=…)`；`remote_attack_enabled` 默认 false；工具显式 opt-in `RpmAttackGateway` |
| A4 | **新旧架构并存** | Bus V2（`MemoryRadar` + `PipeWriter` + `CoreCombatEngine`）与 `MEMORY_REBUILD_PACK/runtime_refs/*` 旧副本、config 中已废弃键 | 误改旧文件、文档与运行不一致 | 将 `MEMORY_REBUILD_PACK` 标为只读归档；新功能只改 `runner_v2/`；逐步删 `runtime_refs` 或加 README「非运行路径」 |
| A5 | `memory.scan_monsters` 仍可走签名全扫 | `scan_monsters_signature` 与 RPM 树并存 | 性能/误判 | 默认 `radar_use_rpm_tree_only=true`；签名扫仅调试开关 |
| A6 | `ProcessMemory` 职责过重 | 单文件 ~1600 行：读写、扫怪、注入、交易、shellcode | 难测难改 | 按域拆模块（read / scan / dll_session），保持对外 API |
| A7 | 配置偏移与 `offsets.py` 双轨 | `DEFAULT_CONFIG` 大量 `monster_*_offset` 字符串 | 与 A1 叠加 | 新键优先引用 `MonsterObject.HP` 等；旧字符串键只作覆盖项 |
| A8 | DLL 与 Python 协议版本 | `M2_PIPE_VERSION` 固定 | 升级不兼容 | 启动时 ping 校验 version/magic |

---

## 二、代码质量（约 8 项）

| # | 问题 | 现状 | 建议 |
|---|------|------|------|
| Q1 | **`except Exception` 过多** | `runner_v2/` 约 **110** 处；含 `MEMORY_REBUILD_PACK` 全仓 **200+** | 边界层（pipe/UI/文件）保留宽捕获+日志；核心 FSM/数值路径改为具体异常或 `Result` 类型 |
| Q2 | **封装违反** | `pickup_helper` / `supply` 直接 `OpenProcess`；`memory` 暴露大量内部状态 | 统一经 `ProcessMemory` / `PipeWriter`；shellcode 注入收拢到 `session` 或 `pickup_helper` 单入口 |
| Q3 | **死代码** | `MEMORY_REBUILD_PACK/runtime_refs/*` 与根 `tools/*` 重复；config `_OBSOLETE_*` 仍可能被旧 JSON 写入 | 归档目录加 `ARCHIVE.md`；`save_config` 已 strip 废弃键 |
| Q4 | **缩进/风格不一致** | 部分文件 tab/space 混用（历史） | 对 `runner_v2` 跑 `ruff format` 一次（单独 PR） |
| Q5 | 宽泛 `except` 吞掉根因 | 多处 `pass` 或只 log 前缀 | 至少 `log(..., exc_info=True)` 或计数指标 |
| Q6 | `RoleStrategy.detect_job` TODO 桩 | `role_strategy.py` 恒返回 blocked | 文档标明未实现，避免 UI 误开 |
| Q7 | 重复工具脚本 | `tools/` 与 `MEMORY_REBUILD_PACK/tools/project_tools/` 同名 | 根 `tools/` 为唯一维护点；pack 内改为 symlink 说明或删除副本 |
| Q8 | 类型注解不完整 | 部分 `mem`/`cfg` 为裸类型 | 渐进补 `ProcessMemory`、`dict[str, Any]` |

---

## 三、数据问题（约 6 项）

| # | 问题 | 现状 | 建议 |
|---|------|------|------|
| D1 | **CSV 重复副本** | 根目录 19 个 `*.csv` + `MEMORY_REBUILD_PACK/tables/` 同名 19 份 | 运行只读根目录；pack 表标「快照日期」；`build_release` 已 `COPY_CSV_GLOB` |
| D2 | **硬编码绝对路径** | `runner_v2` 内 **无** `C:\Users\...`；路径用 `Path(__file__).parents` | 保持；禁止在新代码写绝对路径 |
| D3 | **版本文件漂移** | 已统一：`version.json` → `version_v2.txt` + `runner_v2.__version__` | 发布前只改 `version.json`；`build_release.read_version()` 同步 |
| D4 | `ITEM_ID_TABLE.csv` 单点 | `item_table.py` 相对 `runner_v2/../` | 与 D1 一致，避免双份不同步 |
| D5 | 路线/技能 CSV 未接运行时 | 多 CSV 仅打包/工具用 | 导航接 `ROUTE_*` 前在 docs 列「未接线」 |
| D6 | 配置 JSON 与 DEFAULT 漂移 | 用户 `configs/runner_v2_config.json` 可能含废弃键 | 保存一次配置触发 `normalize` + strip |

---

## 四、安全问题（约 4 项）

| # | 问题 | 位置 | 现状 | 建议 |
|---|------|------|------|------|
| S1 | **OpenProcess 权限过高** | `pickup_helper.py`：`0x1F0FFF`（PROCESS_ALL_ACCESS） | 仅需 VM 写/读/操作 + query | 改为与 `m2_dll_injector` 相同位掩码；失败再降级 |
| S2 | **OpenProcess 权限过高** | `memory.py` 打开进程含 `PROCESS_CREATE_THREAD` | 注入需要；日常读内存可拆分「只读句柄」与「注入句柄」 | 扫怪/读坐标用最小权限句柄 |
| S3 | **RWX 远程分配** | `memory.py` / `pickup_helper`：`PAGE_EXECUTE_READWRITE` (0x40) | shellcode 注入常见做法，易被 AV/EDR 标记 | 先 RW 写入再 `VirtualProtectEx` → RX；或 DLL 内固定缓冲区 |
| S4 | **RWX 本地分配** | `m2_attack_dll.c` quiz hook `VirtualAlloc(..., PAGE_EXECUTE_READWRITE)` | 仅 DLL 进程内 | 同上改为 RW→RX；减少 RWX 页 |

---

## 五、Bus V2 已缓解（不计入待办）

- 单管道线程：`PipeWriter` + `PipeGateway`
- 攻击：`SyncWriterAttackGateway`；`bus_v2_block_legacy_pipe_attack`
- 怪物存活：`monster_liveness.row_alive()` 统一
- 配置别名：`attack_function_offset` / `memory_player_max_jump_dist` 规范键
- DLL 管道/共享内存 ACL、DETACH 不死锁（需重编译）

---

## 六、建议处理顺序（P2 优先）

1. **S1/S3**：收紧 `pickup_helper` OpenProcess + shellcode 分配策略（小 diff、安全收益高）
2. **A1**：offsets 生成/校验脚本（防回归）
3. **A4/Q3**：归档 `MEMORY_REBUILD_PACK/runtime_refs`，文档标明非运行路径
4. **Q1**：先改 `memory.py` / `supply.py` 热点路径的异常处理（占 except 半数）
5. **D1**：删除或同步 pack 内 CSV 副本（一次性）
6. **A6**：`memory.py` 拆分（大 refactor，单独里程碑）

---

## 七、统计速查

| 指标 | 数量 |
|------|------|
| `except Exception`（`runner_v2/`） | ~110 |
| `except Exception`（全仓 `.py`） | ~200+ |
| 重复 CSV 对 | 19 |
| Offsets 维护点 | 3（Python SSOT + config 字符串 + DLL `#define`） |
| 怪物相关类型 | 4 |
| 攻击网关实现 | 2 生产/测试 + DLL 内 2 模式 |

---

## 七、2026-05-24 已落地改动

| 类别 | 改动 |
|------|------|
| 架构 A1 | `tools/sync_dll_offsets.py` + `offsets_from_python.h`；`build_audit_fix.bat` 编译前同步 |
| 安全 S1/S3 | `runner_v2/win_process.py`；`pickup_helper` / `memory.execute_*` 使用最小权限 + RW→RX |
| 安全 S4 | DLL `m2_alloc_executable()`（Quiz hook 不再 RWX 分配） |
| 数据 D1 | `MEMORY_REBUILD_PACK/ARCHIVE.md` + `tools/sync_csv_pack.py` |
| 质量 Q5 | `runner_v2/log_util.py`；pickup 边界日志带 traceback 摘要 |
| 归档 A4 | `ARCHIVE.md` 标明 pack 非运行路径 |
| 架构 A6 | `runner_v2/process_memory/`；`memory.py` 兼容 shim |
| 归档 Q3 | 已删 `runtime_refs/*.py`，保留 `README.md` |
| 质量 Q1 | `log_util`（`log_exception` / `log_exception_throttled` / `log_exception_module`）；**`runner_v2/` 全模块** 边界异常已记录（热路径解码用节流 30–120s） |

**仍保留静默 `except`（仅可选依赖）：** `process_memory/types.py`、`windows.py` 的 `psutil` / `pywin32` 导入失败（`pragma: no cover`）。

*文档生成：对照仓库静态扫描，随代码演进需更新。*
