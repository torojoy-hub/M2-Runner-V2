# Runner V2 — Module Status Registry

> **状态分级（2026-05-26 修订）**  
> 禁止再用笼统的 **READY**。只使用下列五档：

| 状态 | 含义 |
|------|------|
| **ARCH_READY** | 架构路径正确、主线已接入 app/主循环，但**未完成真实游戏长跑验收** |
| **RUNTIME_READY** | 已完成真实游戏闭环/长跑验收，可作为**生产基线** |
| **EXPERIMENT** | 存在但未接主链路 / stub / 仅 tools·smoke |
| **DEPRECATED** | 已删除、禁止恢复、或仅 archive 参考 |
| **MISSING** | 目标架构要求存在，仓库中尚无实现 |

**阶段审计结论（与上表正交，用于 P0/P1 里程碑）：**

| 标签 | 含义 |
|------|------|
| **ATTACK_BASELINE_READY** | P0 攻击基线：主线路稳定长跑（约 1h）+ smoke/日志证据；**≠ RUNTIME_READY** |
| **PASS_WITH_NOTES** | P1 契约审计通过，留有文档化例外/后续项 |

**升级规则：**

- smoke / 单元测试 **≠** RUNTIME_READY  
- 只有文档列出的**真实游戏验收**通过后，才可标 RUNTIME_READY  
- **当前仓库内：无任何模块标 RUNTIME_READY**（截至 2026-05-26）

---

## 汇总：每个子系统有几套实现

| 子系统 | 套数 | ARCH_READY | RUNTIME_READY | EXPERIMENT | DEPRECATED | MISSING |
|--------|------|------------|---------------|------------|------------|---------|
| **攻击** | 6 | 1 链 · **ATTACK_BASELINE_READY** | 0 | 3 | 2 | 0 |
| **内存/DLL** | 8 模块 + 1 DLL | 8 + DLL · **PASS_WITH_NOTES** | 0 | 0 | 1 pack | 0 |
| **编排** | 3 | 2 | 0 | 0 | 1 | 1 orchestrator |
| **Combat FSM** | 1 | 1 | 0 | 0 | 0 | 0 |
| **Quiz** | 4 | 2 | 0 | 1 | 1 已删 | 0 |
| **Potion** | 3 | 2 | 0 | 1 | 0 | 0 |
| **Pickup** | 2 + tools | 2 | 0 | 若干 | 0 | 0 |
| **Supply** | 2 | 2 | 0 | 0 | 1 loop 旧路径 | 0 |
| **Trade/NPC/Route** | 3 shell | 0 | 0 | 3 | 0 | 3 service |
| **Skill** | 1 | 0 | 0 | 1 | 0 | 0 |
| **Script** | 0 / 5 | 0 | 0 | 0 | 0 | 5 |
| **UI / 主循环** | 3 | 3 | 0 | 0 | 0 | 1 ScriptEditor |

---

## P0 — 攻击系统

**子系统结论：** **ATTACK_BASELINE_READY**（架构仍为 **ARCH_READY** 级组件；**不得标 RUNTIME_READY**）

| 组件 | 路径 | 状态 | 保留/删除 |
|------|------|------|-----------|
| 攻击链整体 | timer_wrapper_0522 全线 | **ATTACK_BASELINE_READY** | **保留** |
| `attack_profile` | `core/attack_profile.py` | **ARCH_READY** | **保留** |
| `perform_pipe_attack` | `core/pipe_attack.py` | **ARCH_READY** | **保留** |
| `SyncWriterAttackGateway` | `core/combat_gateway.py` | **ARCH_READY** | **保留** |
| `CombatFsm` | `core/combat_fsm.py` | **ARCH_READY** | **保留** |
| `CoreCombatEngine` | `core_combat_plugin.py` | **ARCH_READY** | **保留** |
| `RpmAttackGateway` | `core/combat_gateway.py` | **EXPERIMENT** | 见 §EXPERIMENT 网关约束 |
| `RecordingAttackGateway` | `core/combat_gateway.py` | **EXPERIMENT** | 见 §EXPERIMENT 网关约束 |
| `NullAttackGateway` | `core/combat_fsm.py` | **EXPERIMENT** | 见 §EXPERIMENT 网关约束 |
| `M2PipeClient.attack_direct_now` | `m2_pipe_client.py` | **DEPRECATED** | Python 不得调用 |
| `PipeGateway.attack_direct` | `pipe_gateway.py` | **DEPRECATED** | 删除候选 |
| `ProcessMemory._attack_via_pipe` | `process_memory/dll.py` | **DEPRECATED** | 删除候选 |
| DLL `M2_CMD_ATTACK_DIRECT_NOW` | `m2_attack_dll.c` | **DEPRECATED** | 协议保留；Python 禁用 |
| `LockOnlyAttackGateway` | — | **DEPRECATED** | 已删除 |
| config `attack_path: direct_now` | config | **DEPRECATED** | 被 profile 忽略 |

**唯一攻击链（架构已冻结）：**  
`timer_wrapper_0522` → `client.attack()` → `M2_CMD_ATTACK` → timer wrapper `0x292F50`

**`ATTACK_BASELINE_READY` 已满足（约 1h 稳定基线 + C-006D PASS）：** 主线路冻结、实机可打、无静默 `attack_direct_now` fallback。

**升级为 RUNTIME_READY 的条件（尚未满足，须全部）：**

1. 真实游戏 **300 kill** 或 **60 分钟** 连续运行（正式计数）  
2. 无永久 `WAIT_DEATH` 卡死  
3. 日志有 `[V2_PROGRESS]` 与 `[V2_DEATH]`  
4. DLL 四一致 + 无 `WARN already_injected`（见 P1）  
5. 无静默 fallback 到 direct_now / RPM 攻击  

---

## § EXPERIMENT 网关约束（Rpm / Recording / Null）

以下三类 **仅 tests/tools 可用**：

| 网关 | 允许 | 禁止 |
|------|------|------|
| `RpmAttackGateway` | `tools/smoke_*`, `tools/demo_*` | **`app.py` / `core_combat_plugin` / 任何生产 import** |
| `RecordingAttackGateway` | smoke 断言 | 主程序 import |
| `NullAttackGateway` | FSM 单测 / smoke | 主程序 import |

**配置禁止启用：** 不得存在 cfg 开关把 gateway 切到 Rpm / Recording / Null；`create_attack_gateway(..., writer=...)` 必须走 SyncWriter。

---

## P1 — 内存 / DLL 契约

**子系统结论：** **PASS_WITH_NOTES**

| 组件 | 路径 | 状态 | 保留/删除 |
|------|------|------|-----------|
| ProcessMemory | `process_memory/` | **ARCH_READY** | **保留** |
| `memory.py` shim | `runner_v2/memory.py` | **ARCH_READY** | 保留至重命名 |
| `M2PipeClient` | `m2_pipe_client.py` | **ARCH_READY** | **保留** |
| `m2_dll_injector` | `m2_dll_injector.py` | **ARCH_READY** | **保留** |
| `MemoryRadar` | `memory_radar.py` | **ARCH_READY** | **保留** |
| `core/offsets.py` | `core/offsets.py` | **ARCH_READY** | **保留** |
| `ensure_dll_attack_route` | `process_memory/dll.py` | **ARCH_READY** | **保留** |
| `PRODUCTION_DLL_REL_PATH` / `audit_production_dll_path` | `config.py` | **ARCH_READY** | **保留** |
| 生产 DLL 源/产物 | `m2_attack_dll.c` → `m2_attack_dll2.dll` | **ARCH_READY** | **保留** |
| P1 产物清单 | `docs/P1_DLL_ARTIFACT_INVENTORY.md` | **ARCH_READY** | 只列不删 |
| `libmem_wrapper.py` | `runner_v2/libmem_wrapper.py` | **EXPERIMENT** | 评估删除 |
| `MEMORY_REBUILD_PACK/` | 根目录 | **DEPRECATED** | archive only |
| `DEFAULT_GAME_IMAGE_BASE` | `offsets.py` | **ARCH_READY** | 文档/`image_abs()`  only；**非** runtime 读内存 |
| `pickup_helper::_build_shellcode` | `pickup_helper.py` | **PARTIAL** | **唯一** runtime `0x00400000` 例外；`auto_pickup_enabled` 默认关；Pickup RUNTIME_READY 前须改 `module_base+RVA` |

### DLL 运维硬规则（先于四一致）

见 `MEMORY_DLL_CONTRACT.md` **§0**。摘要：**禁止** 只看源码+磁盘 DLL；必须 `build_and_copy.bat` → **完全退出并重启游戏** → **重启 Runner 注入** → 日志 build/route/mtime 一致 → **不得** 出现 `WARN already_injected`。出现则 **测试无效**，不得 PASS，不得继续业务根因分析。

### DLL 四一致硬门槛（任一不一致 → **FAIL**）

启动攻击前，以下 **四项必须一致**，否则 `[V2_FATAL]` 并拒攻：

| # | 检查项 | 来源 |
|---|--------|------|
| 1 | **file mtime** | 磁盘 `m2_attack_dll2.dll` |
| 2 | **build time** | DLL `build_info` 回报 |
| 3 | **build route** | 须含 timer / M2_CMD_ATTACK / wrapper 语义；拒 `pipe_thread_direct_legacy` |
| 4 | **Python attack_path** | 必须为 `timer_wrapper_0522`（`resolve_attack_path`） |

**RUNTIME_READY 条件：** 四一致 + 攻击子系统 **RUNTIME_READY** — 届时 DLL 契约可一并升级（当前 P1 为 **PASS_WITH_NOTES**，非 RUNTIME_READY）。

### P1 notes（PASS_WITH_NOTES）

- DLL **route / build / mtime / already_injected** 运维门禁已建立（`MEMORY_DLL_CONTRACT.md` §0、`process_memory/dll.py`、`core/dll_ops.py`）
- **唯一生产 DLL 路径：** `m2_attack_dll/m2_attack_dll2.dll`（`config.py::PRODUCTION_DLL_REL_PATH`）
- **Python 主程序无 `attack_direct_now` 调用**（仅 `m2_pipe_client.py` 定义 + tools/docs）
- **`pickup_helper.py::_build_shellcode` 仍有 runtime `0x00400000` 例外**（见 `MEMORY_DLL_CONTRACT.md` §4.1.1）
- **PickupService 进入 RUNTIME_READY 前** 必须改为 `module_base("game_m2.exe") + RVA`（`core/offsets.py` SSOT）

P1 收敛方式：配置/DLL 路径 SSOT + 文档/校验；**无业务逻辑代码变更**。`config.py` `DEFAULT_CONFIG` 中与 P1 无关的业务默认值保持 git HEAD（pre-existing）。

---

## P2 — 答题

**子系统结论：** **ARCH_READY**（主线已定；配置/死键 **PARTIAL** — 见 `docs/QUIZ_SYSTEM.md`）

| 组件 | 路径 | 状态 | 保留/删除 |
|------|------|------|-----------|
| `QuizService` | `services/quiz_service.py` | **ARCH_READY** | **唯一主线** |
| `quiz_input` | `quiz_input.py` | **ARCH_READY** | 输入/确认 READY 实现 |
| `PipeGateway.read_dialog` / `read_quiz_capture` | `pipe_gateway.py` | **ARCH_READY** | DLL 检测/操作数 |
| `quiz_text` | `quiz_text.py` | **EXPERIMENT** | 无 import；删除候选 |
| `quiz_guard.py` | — | **DEPRECATED** | 已删除；`smoke_c003` 证明 |
| `quiz_hook` | `tools/quiz_hook.py` | **EXPERIMENT** | 开发 hook；非主程序 |
| `quiz_submit` / `quiz_submit_sync` | pipe 栈 | **EXPERIMENT** | **未接** QuizService |
| `dialog_keyboard_*` / `dialog_pipe_submit_*` | config | **DEPRECATED** | 键存在、**代码未读** |
| `dialog_send_enter` / `dialog_math_roi` | config | **DEPRECATED** | YOLO/OCR 遗留；未接线 |

### P2 主线（READY）

`QuizService` → `quiz_state`/`read_quiz_capture` → `compute_answer` → `type_and_submit_answer`（坐标+键）→ `_clear_state` → `PauseToken`/`PAUSED_QUIZ`/`resume_from_dialog`

### P2 notes

- `quiz_guard.py` **已删除**；`runner_v2/` **无** import（`smoke_c003_no_quiz_guard.py`）
- **无**第二套答题 FSM；`core_combat_plugin` 仅 `pause_for_dialog` / `resume_from_dialog`
- 输入/确认 **仅** 键盘数字 + OK 坐标（PostMessage/SendInput）；**pipe submit 非 READY**
- 残留：inactive/residual/`_typed_key`/pause TTL — 见 `QUIZ_SYSTEM.md` §3
- **配置：** `runner_v2_config.json` 当前 `dialog_p0_enabled=false` → 答题关；与 `config.py` DEFAULT 不一致

**RUNTIME_READY：** 见 `docs/QUIZ_SYSTEM.md` §6（10 次真实游戏闭环）。

---

## P3 — 吃药

**子系统结论：** **ARCH_READY**（主线已定；**PASS_WITH_NOTES** — 见 `docs/POTION_SYSTEM.md`）

| 组件 | 路径 | 状态 | 保留/删除 |
|------|------|------|-----------|
| `PotionService` | `services/potion_service.py` | **ARCH_READY** | 包装 start/stop |
| `PotionManager` | `potion.py` | **ARCH_READY** | **唯一主线**（独立线程） |
| `read_hp_mp` | `process_memory/io.py` | **ARCH_READY** | stage/player 链 |
| `scan_inventory_rpm` | `io.py` | **ARCH_READY** | 吃药扫描 |
| `use_item_self` → DLL `0x006210B0` | pipe 栈 | **READY** | 传 **instance_id** |
| `use_item_action` → DLL `0x002538B0` | pipe 栈 | **EXPERIMENT** | 默认关 |
| `0x00A20920` lookup | `offsets.UseItemCall` | **DEPRECATED** | 禁止直调 |
| `core/potion_manager.py` | `PotionManagerShell` | **EXPERIMENT** | 未接 app |

### P3 主线

`PotionService` → `PotionManager` 线程 → `read_hp_mp` → `scan_inventory_rpm` → 筛 `config_id` → `use_item_self(instance_id)` → verify HP/MP

### P3 notes

- 红 **20158/0x4EBE**、蓝 **20162/0x4EC2**；`runner_v2_config.json` 当前 `auto_potion_enabled=false`  
- 无第二 FSM；Quiz pause 不停吃药线程（`smoke_c004`）

**当前证据：** `smoke_c004` — 逻辑隔离 only

**RUNTIME_READY：** `docs/POTION_SYSTEM.md` §6（10 次实机）

---

## P4 — 拾取

**子系统结论：** **ARCH_READY** / **PASS_WITH_NOTES**（**默认关闭**；0x00400000 shellcode 例外登记 — 见 `docs/PICKUP_SYSTEM.md`）

| 组件 | 路径 | 状态 | 保留/删除 |
|------|------|------|-----------|
| `PickupService` | `services/pickup_service.py` | **ARCH_READY** | 调度 gate |
| `PickupHelper` | `pickup_helper.py` | **ARCH_READY** | 唯一执行逻辑 |
| `scan_ground` / `ground_pickup` | pipe + DLL | **READY** | DLL `timer_do_pickup` @ `g_game_base` |
| `_build_shellcode` | `pickup_helper.py` | **DEPRECATED** | `0x00400000`；`pickup_use_remote_shellcode=false` |
| DLL `SET_PICKUP_SHELL` | `m2_attack_dll.c` | **DEPRECATED** | 忽略注入 |
| DLL `call_ground_pickup` worker | `m2_attack_dll.c` | **DEPRECATED** | 无调用 |
| `pickup_only_when_idle` | config | **DEPRECATED** | 未读 |
| `pickup_test_*.py` / `pickup_debug.py` | 根/tools | **TOOLS_ONLY** | 非主程序 |

### P4 主线

`PickupService` → `schedule_idle_pickup` → `pickup_once_via_gateway` → `scan_ground` → `ground_pickup` → **TimerProc** `timer_do_pickup`

### P4 notes

- **默认关：** `runner_v2_config.json` `auto_pickup_enabled=false`  
- **与攻击共 TimerProc** — 卡死风险见 `PICKUP_SYSTEM.md` §4  
- **禁止扩大** `0x00400000` shellcode 依赖（P1 例外仅登记，非 RUNTIME）

**RUNTIME_READY：** `docs/PICKUP_SYSTEM.md` §7（100 次 + 不卡死 + 不伤攻击）

### P4 notes（事件化设计）

- **当前设计**：`docs/PICKUP_EVENT_DESIGN.md` — 事件驱动方案，怪物死亡后局部扫描
- **目标**：scan 次数 ≈ 死亡事件数，而非 tick 增长
- **阻塞项**：`CombatFsm` 需发布 `PickupCandidateEvent`，`PickupService` 需订阅并延迟执行
- **禁止**：常驻全局高频扫地、攻击中抢 TimerProc、无限重试

---

## P5 — 补给 / 交易 / NPC

| 组件 | 路径 | 状态 | 保留/删除 |
|------|------|------|-----------|
| `SupplyService` | `services/supply_service.py` | **ARCH_READY** | **保留** |
| `SupplyManager` | `supply.py` | **ARCH_READY** | **保留** |
| `TradeManager` shell | `core/trade_manager.py` | **EXPERIMENT** | → TradeService |
| `RouteManager` shell | `core/route_manager.py` | **EXPERIMENT** | → RouteService |
| `TradeService` / `NpcService` | — | **MISSING** | P5 新建 |
| supply 阻塞 `runner_loop` | — | **DEPRECATED** | 已移除 |

**当前证据：** `smoke_c005` — **仅 ARCH_READY**

**RUNTIME_READY 条件：** 真实游戏回城→卖垃圾→买药→回挂机点 **完整闭环**。

---

## P6 — 跑图

| 组件 | 路径 | 状态 |
|------|------|------|
| `RouteManager` | `core/route_manager.py` | **EXPERIMENT** |
| `RouteService` | — | **MISSING** |
| `move_to` DLL cmd | `m2_attack_dll.c` | **EXPERIMENT** |

**RUNTIME_READY 条件：** A→E 经 B/C/D 自动导航（真实游戏）。

---

## P7 — 脚本

| 组件 | 路径 | 状态 |
|------|------|------|
| `script/*` 五文件 | — | **MISSING** |
| `ScriptEditor` | — | **MISSING** |

见 `docs/SCRIPT_SYSTEM.md`。

---

## 编排 & 暂停

| 组件 | 路径 | 状态 | 说明 |
|------|------|------|------|
| `ServiceManager` | `manager.py` | **ARCH_READY** | 已接 app；无长跑验收 |
| `PauseTokenManager` | `manager.py` | **ARCH_READY** | 同上 |
| `pause_tokens.py` | `pause_tokens.py` | **DEPRECATED** | 删除候选 |
| `orchestrator/intent/priority` | — | **MISSING** | P7 前演化 |

---

## 主循环 & UI

| 组件 | 路径 | 状态 | 说明 |
|------|------|------|------|
| `BusRunnerLoop` | `runner_loop.py` | **ARCH_READY** | 结构正确；无 60min 长跑证明 |
| `RunnerV2App` | `app.py` | **ARCH_READY** | UI 壳；非 RUNTIME_READY |
| `EventBus` | `event_bus.py` | **ARCH_READY** | |
| `ScriptEditor` | — | **MISSING** | |

---

## RUNTIME_READY 总表（当前为空）

| 模块 | RUNTIME_READY | 阻塞项 |
|------|---------------|--------|
| 攻击 | **否** | **ATTACK_BASELINE_READY**；300 kill / 60 min 正式 RUNTIME 未完成 |
| Quiz / Potion / Pickup / Supply | **否** | 仅 smoke |
| DLL 契约 | **否** | P1 **PASS_WITH_NOTES**；随攻击 RUNTIME_READY 一并升级 |
| 其余 | **否** | 见各 P 节 |

---

## 建议删除清单（代码清理阶段，本轮仅规划）

| 优先级 | 项 | 理由 |
|--------|-----|------|
| P0 后 | `pipe_gateway.attack_direct` | 无引用 |
| P0 后 | `_attack_via_pipe` | 死代码 |
| P1 | `pause_tokens.py` | 重复 |
| P2 | `quiz_text.py` | 无引用 |
| P3 | `core/potion_manager.py` | 重复 shell |
| P1 | `MEMORY_REBUILD_PACK/` | archive only |
| 持续 | 根目录探测脚本 | → `tools/archive/` |

---

## 建议保留清单（架构主线 — 均为 ARCH_READY 级）

1. `app.py` — UI 壳  
2. `runner_loop.py` — 纯 tick  
3. `manager.py` — ServiceManager + PauseTokenManager  
4. `services/{combat,quiz,potion,pickup,supply}_service.py`  
5. `core_combat_plugin.py` + `combat_fsm.py` + `SyncWriterAttackGateway` 路径  
6. `attack_profile.py` + `pipe_attack.py`  
7. `process_memory/*` + pipe 栈 + `memory_radar.py`  
8. `core/offsets.py` + `core/contracts/`  
9. `m2_attack_dll.c` → **`m2_attack_dll2.dll` 唯一产物**  
10. smoke: `smoke_mainline_freeze`, `smoke_c002`–`c006c`, `smoke_c003`  

**注意：** 保留 ≠ RUNTIME_READY；保留只表示架构方向正确。

---

## 文档漂移（需同步）

| 文档 | 问题 |
|------|------|
| `docs/TARGET_ARCHITECTURE_v1.md` | 仍提 QuizGuard / 笼统 READY |
| `m2_attack_dll.h` | 头注释与 timer 主线不符 |
| `MEMORY_MAP.md` | 绝对址示例 |

**状态准绳：** 本文 + `CURRENT_ARCHITECTURE.md` + `MEMORY_DLL_CONTRACT.md`
