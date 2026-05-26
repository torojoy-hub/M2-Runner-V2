# Runner V2 — Current & Target Architecture

> **阶段：** 架构收敛（冻结功能开发）  
> **基准日期：** 2026-05-26  
> **原则：** 单主线、无 fallback、无跨层调用

### 状态分级（与 MODULE_STATUS 同步）

| 状态 | 含义 |
|------|------|
| **ARCH_READY** | 架构路径正确、已接入主线；**未完成真实游戏长跑** |
| **RUNTIME_READY** | 真实游戏验收通过；可作生产基线 |
| **EXPERIMENT** | tools/smoke only；**主程序禁止 import** |
| **DEPRECATED** | 已删或禁止恢复 |
| **MISSING** | 目标有、实现无 |

**当前：** 攻击链为 `ATTACK_BASELINE_CANDIDATE` / **ARCH_READY**；**全仓库尚无 RUNTIME_READY 模块**（smoke ≠ 生产基线）。

---

## 1. 五层目标架构

```
┌─────────────────────────────────────────────────────────────┐
│  L1  UI 层                                                   │
│  app.py · ScriptEditor (未建)                                │
└───────────────────────────┬─────────────────────────────────┘
                            │ 配置 / 启停 / 日志
┌───────────────────────────▼─────────────────────────────────┐
│  L2  脚本策略层 (未建)                                         │
│  script/editor · runtime · parser · commands · validator       │
│  产出 Intent，不碰 DLL/RPM/键鼠                                 │
└───────────────────────────┬─────────────────────────────────┘
                            │ Intent[]
┌───────────────────────────▼─────────────────────────────────┐
│  L3  编排层 (部分存在)                                         │
│  orchestrator · service_manager · pause_token · intent ·       │
│  priority · runtime_snapshot                                   │
│  当前：manager.py (ServiceManager + PauseTokenManager)         │
└───────────────────────────┬─────────────────────────────────┘
                            │ tick(snap)
┌───────────────────────────▼─────────────────────────────────┐
│  L4  服务层                                                  │
│  combat · quiz · potion · pickup · supply · route · npc ·     │
│  trade · skill (stub)                                          │
└───────────────────────────┬─────────────────────────────────┘
                            │ 经 PipeWriter / MemoryReader
┌───────────────────────────▼─────────────────────────────────┐
│  L5  底层契约层                                              │
│  memory (process_memory/) · pipe_client · offsets · 单生产 DLL │
└─────────────────────────────────────────────────────────────┘
```

---

## 2. 当前实际主链路（2026-05-26）

```
RunnerV2App (app.py)
  └─ worker thread
       └─ BusRunnerLoop.run_once()
            ├─ MemoryRadar.get_snapshot()  → EventBus
            └─ ServiceManager.tick(snap)
                 ├─ QuizService
                 ├─ PotionService
                 ├─ PickupService
                 ├─ SkillService (stub)
                 ├─ SupplyService
                 └─ CombatService → CoreCombatEngine.tick()
                      └─ CombatFsm
                           └─ SyncWriterAttackGateway
                                └─ PipeWriter.run_pipe(perform_pipe_attack)
                                     └─ M2PipeClient.attack()  [M2_CMD_ATTACK]
                                          └─ DLL timer wrapper @ 0x292F50
```

**攻击唯一主线：** `timer_wrapper_0522`（`attack_profile.py` 冻结，配置值被忽略）  
**攻击状态：** `ATTACK_BASELINE_CANDIDATE` / **ARCH_READY** — 非 RUNTIME_READY（待 300 kill / 60 min / 未卡死）

**编排唯一入口：** `ServiceManager.tick()`（`runner_loop.py` 不写业务判断）

---

## 3. 模块职责

### L1 — UI

| 模块 | 路径 | 职责 |
|------|------|------|
| RunnerV2App | `runner_v2/app.py` | 窗口、配置、启停、日志、绑定进程；**不写战斗/答题业务** |
| ScriptEditor | *未实现* | 脚本编辑、校验、下发 Intent |

### L2 — 脚本策略（目标）

| 模块 | 路径 | 职责 |
|------|------|------|
| editor | `script/editor.py` | UI 绑定、脚本文件 I/O |
| parser | `script/parser.py` | 文本 → AST |
| validator | `script/validator.py` | 静态检查命令与参数 |
| commands | `script/commands.py` | 命令注册表 |
| runtime | `script/runtime.py` | AST → Intent 序列，按 tick 提交编排层 |

### L3 — 编排（目标 + 现状）

| 模块 | 路径 | 状态 | 职责 |
|------|------|------|------|
| ServiceManager | `runner_v2/manager.py` | **ARCH_READY** | 服务生命周期、pause token、tick 顺序 |
| PauseTokenManager | `runner_v2/manager.py` | **ARCH_READY** | 跨服务暂停（quiz/supply/combat） |
| orchestrator | `core/orchestrator.py` | **MISSING** | Intent 队列、优先级仲裁、执行调度 |
| intent | `core/intent.py` | **MISSING** | Intent 类型定义 |
| priority | `core/priority.py` | **MISSING** | 服务/Intent 优先级表 |
| runtime_snapshot | `core/runtime_snapshot.py` | **MISSING** | 统一快照类型（现用 `core/snapshot.py` + bus `SnapshotTick`） |

### L4 — 服务

| 服务 | 路径 | 状态 | 职责 |
|------|------|------|------|
| CombatService | `services/combat_service.py` | **ARCH_READY** | 暂停感知下驱动 `CoreCombatEngine` |
| QuizService | `services/quiz_service.py` | **ARCH_READY** | 答题（smoke only；非 RUNTIME_READY） |
| PotionService | `services/potion_service.py` | **ARCH_READY** | 低 HP/MP 吃药（smoke only） |
| PickupService | `services/pickup_service.py` | **ARCH_READY** | 地面拾取（smoke only；cfg 默认关） |
| SupplyService | `services/supply_service.py` | **ARCH_READY** | 回城补给 FSM（smoke only） |
| SkillService | `services/skill_service.py` | **EXPERIMENT** | 空 stub |
| RouteService | *未实现* | **MISSING** | 跑图 Intent 执行 |
| NpcService | *未实现* | **MISSING** | NPC 对话/菜单 |
| TradeService | *未实现* | **MISSING** | 买卖（`TradeManager` shell 待迁入） |

### L5 — 底层契约

| 模块 | 路径 | 状态 | 职责 |
|------|------|------|------|
| ProcessMemory | `process_memory/` | **ARCH_READY** | 唯一 RPM + 注入入口 |
| M2PipeClient | `m2_pipe_client.py` | **ARCH_READY** | 命名管道协议 |
| PipeWriter / PipeGateway | `pipe_writer.py`, `pipe_gateway.py` | **ARCH_READY** | 单线程 pipe I/O |
| Offsets | `core/offsets.py` | **ARCH_READY** | RVA 常量（禁止业务硬编码绝对址） |
| Combat FSM | `core/combat_fsm.py` | **ARCH_READY** | 选怪→攻击→等死 |
| 生产 DLL | `m2_attack_dll/m2_attack_dll2.dll` | **ARCH_READY** | 四一致校验；非 RUNTIME_READY |
| RpmAttackGateway 等 | `core/combat_gateway.py` | **EXPERIMENT** | **仅 tests/tools**；app 禁止 import |

---

## 4. 禁止跨层调用规则

| 规则 | 说明 |
|------|------|
| Script → 仅 Intent | 脚本层不得 `import m2_pipe_client`、不得 `execute_thiscall` |
| Service → 不互调 | `QuizService` 不得直接调 `PotionService`；通过 PauseToken / Orchestrator |
| Service → Memory 经适配 | 使用 `mem` / `writer` 注入，不新建第二套 RPM |
| Orchestrator → 唯一调度 | 只有一个 tick 入口决定「此刻执行谁」 |
| Memory → 唯一入口 | 所有读写在 `process_memory/` + `PipeWriter` |
| DLL → 单一生产物 | 仅 `m2_attack_dll2.dll`；旧 DLL / 多份 bin 不得进配置 |
| app.py → 无业务 | 只装配服务、传 cfg、启停线程 |
| runner_loop → 无业务 | 只 `radar → bus → manager.tick → heartbeat` |
| 攻击 → 单路径 | 禁止 `attack_direct_now` fallback；`RpmAttackGateway`/`RecordingAttackGateway`/`NullAttackGateway` **仅 tests/tools**，配置禁止启用 |
| DLL 运维硬规则 | `build_and_copy.bat` → 重启游戏 → 重启 Runner 注入；**禁止** `WARN already_injected`（见 `MEMORY_DLL_CONTRACT.md` §0） |
| DLL 四一致 | file mtime · build time · build route · Python `attack_path` 任一不一致 → **FAIL** / 拒攻 |
| 禁止 PostMessage/键鼠绕过 | 答题键盘输入为既有契约；不得用其替代内存攻击/拾取 |

---

## 5. 与目标目录的差异（待收敛）

| 目标路径 | 当前路径 | 动作 |
|----------|----------|------|
| `memory/game_client.py` | `process_memory/` + `memory.py` shim | 重命名/合并为 GameClient 门面 |
| `memory/contracts.py` | `core/contracts/` + `core/offsets.py` | 合并为单一 contracts 模块 |
| `memory/radar.py` | `memory_radar.py` | 迁入 memory 包 |
| `memory/pipe_client.py` | `m2_pipe_client.py` | 迁入 memory 包 |
| `dll/m2_bridge.dll` | `m2_attack_dll/m2_attack_dll2.dll` | 最终单名；当前名保留至 P1 完成 |
| `core/service_manager.py` | `manager.py` | 重命名对齐 |
| `core/orchestrator.py` | *无* | 从 manager 演化，非再叠一层 |

---

## 6. 收敛顺序（P0–P7）

见 `docs/MODULE_STATUS.md` 与各阶段验收标准；**当前阻塞项为 P0 攻击 300 kill / 60 min 长跑与 P1 DLL 运行态一致**。

---

## 7. 相关文档

- `docs/MODULE_STATUS.md` — ARCH_READY / RUNTIME_READY / EXPERIMENT / DEPRECATED / MISSING 清单
- `docs/MEMORY_DLL_CONTRACT.md` — 偏移、DLL route、build 校验
- `docs/SCRIPT_SYSTEM.md` — 脚本系统目标设计
- `docs/BUS_CONTRACT_v0.1.md` — 总线快照契约（现行）
