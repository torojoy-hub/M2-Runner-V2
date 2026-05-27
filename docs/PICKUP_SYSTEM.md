# Runner V2 — Pickup System Contract (P4)

> **阶段结论：** **ARCH_READY**（结构在；**默认关闭**；**非 RUNTIME_READY**）  
> **前提：** P0–P3 如上；P1 登记 `pickup_helper::_build_shellcode` **0x00400000** 例外  
> **本轮：** 只审计边界与风险；**不开启** `auto_pickup_enabled`；不扩大 runtime `0x00400000` 依赖

---

## 1. 唯一主线（设计意图 — READY 路径）

```text
app.py → ServiceManager.services[PickupService]
  → PickupService.tick(snap)   [主循环每 tick；gate 后调度]
       → combat.pickup_helper.auto_pickup_allowed()  [run_pipe: scan_inventory 空余]
       → PipeWriter.schedule_idle_pickup(cfg, helper)
  → PipeWriter 线程 _PickupJob
       → PipeGateway.run_pickup → PickupHelper.pickup_once_via_gateway()
            → gw.scan_ground_items()     [M2_CMD_SCAN_GROUND · pipe 线程]
            → 选最近合法 ground_id
            → gw.ground_pickup(gid)      [M2_CMD_GROUND_PICKUP]
            → DLL: pipe_submit_main_cmd → TimerProc 主线程 timer_do_pickup(gid)
                 → g_game_base + ITEM_PICKUP_FUNC (0x006219F0)  [非 shellcode]
            → sleep(verify_delay)        [阻塞 PipeWriter 线程]
            → gw.scan_ground_items()     [验证是否还在地上]
```

**`PickupHelper` 实例：** 挂在 `CoreCombatEngine.pickup_helper`（`core_combat_plugin.py`），**非** 第二套服务实现。

### 1.1 六问

| # | 问题 | 答案 |
|---|------|------|
| 1 | **谁扫描地面** | `PickupHelper.pickup_once_via_gateway` → `PipeGateway.scan_ground_items` → `M2PipeClient.scan_ground_items` → DLL `scan_ground`（pipe 线程） |
| 2 | **谁决定拾取** | Python：距离 `pickup_max_dist_sq` + `item_allow_names` / `item_block_names` + blacklist + 背包空余 |
| 3 | **谁执行拾取** | DLL **`timer_do_pickup`**（游戏主线程 TimerProc）；`g_game_base + 0x006219F0` |
| 4 | **是否走 shellcode** | **默认否**：`pickup_use_remote_shellcode=false`；且 DLL **`SET_PICKUP_SHELL` 忽略** 注入地址 |
| 5 | **是否走 DLL TimerProc** | **是** — `GROUND_PICKUP` 经 `pipe_submit_main_cmd` 与 **攻击同属 Timer 队列** |
| 6 | **是否阻塞攻击** | **不阻塞 combat tick**；但 **共享 PipeWriter 单线程 + TimerProc**，高负载时可 **间接拖慢** `run_pipe` 攻击同步 |

### 1.2 默认关闭证明

| 开关 | `config.py` DEFAULT | `runner_v2_config.json` | 效果 |
|------|---------------------|-------------------------|------|
| `auto_pickup_enabled` | `True` | **`false`** | JSON 覆盖 → **当前不调度拾取** |
| `pickup_use_remote_shellcode` | 无键 | **`false`** | 不分配远程 shellcode |

`PickupService.tick` 首行：`if not auto_pickup_enabled: return`。  
`CoreCombatPlugin.start` 仅 `auto_pickup_enabled` 时 `setup_shellcode`。

---

## 2. `0x00400000` 风险审计（`_build_shellcode`）

| 项 | 说明 |
|----|------|
| **是否 runtime 硬编码** | **是** — `game_base = int(DEFAULT_GAME_IMAGE_BASE)`（`0x00400000`）拼 `StaticRVA.STAGE` 与 `GroundPickupCall.TAKE_GROUND_ITEM_RVA` |
| **何时触发** | `CoreCombatPlugin.start` 且 `auto_pickup_enabled` 且 **`pickup_use_remote_shellcode=true`** → `setup_shellcode` → `alloc_remote_executable` + `set_pickup_shellcode` |
| **`auto_pickup=false` 时** | **完全不触发** `setup_shellcode`（start 不调用）；`PickupService` 不调度 |
| **开启拾取风险** | 若强行开 shellcode：ASLR 下 **0x00400000 绝对址错误** → 远程线程执行野址 → **卡死/崩溃**；且 DLL **已拒绝** shellcode，生产仍走 `timer_do_pickup` |
| **改 `module_base+RVA` 需** | `mem.module_base("game_m2.exe")`；`StaticRVA.STAGE`；`GroundPickupCall.TAKE_GROUND_ITEM_RVA` / `PICKUP_SEND_RVA`；注入前在 **游戏进程** 分配可执行页；与 P1 §4.1.1 一致 |

**P4 立场：** **禁止** 为通过 RUNTIME 而重新启用 `pickup_use_remote_shellcode`；RUNTIME 必须 **无** `0x00400000` shellcode 路径。

---

## 3. 旧路径 / 测试脚本清单

| 路径 | 状态 | import 主程序？ | 说明 |
|------|------|-----------------|------|
| `PickupService` + `PickupHelper.pickup_once_via_gateway` | **READY** | 是 | 唯一调度链 |
| DLL `timer_do_pickup` @ `g_game_base+0x6219F0` | **READY** | 经 pipe | 生产执行 |
| `pickup_helper._build_shellcode` + remote alloc | **DEPRECATED** | 可选 start | `0x00400000`；默认关 |
| DLL `SET_PICKUP_SHELL` | **DEPRECATED** | 可调用 | **故意忽略** addr |
| DLL `call_ground_pickup` / `pickup_worker_thread` | **DEPRECATED** | **无调用者** | 死代码（Send 0x621ED0  worker） |
| `ProcessMemory` CreateRemoteThread stub | **TOOLS_ONLY** | pickup 不用 | `io.py` 他用 |
| `pickup_only_when_idle` | **DEPRECATED** | **未读** | 由 `PickupService` combat state 代替 |
| `pickup_test_v2.py` / `pickup_debug.py` / `pickup_test_libmem.py` | **TOOLS_ONLY** | 根 stub → `tools/` | 非主循环 |
| `MEMORY_REBUILD_PACK/tools/pickup_*` | **DEPRECATED** | 否 | archive |
| 第二套 `PickupService` FSM | **无** | — | 不存在 |

---

## 4. 卡死风险分析（只分析，不改代码）

历史：**开启拾取后卡死，关闭后攻击稳定。** 可能叠加因素：

| # | 假设 | 证据 / 机制 | 可能性 |
|---|------|-------------|--------|
| 1 | **scan_ground 高频** | 每次拾取 **2×** `scan_ground` + 大量 `[V2_SCAN_GROUND]` debug；`pickup_scan_interval_sec` 2.5s 与 Service 双节流仍可在地上物多时不轻 | **中** |
| 2 | **ground_pickup 线程** | Python 路径走 **TimerProc 主线程** `timer_do_pickup`，非 pipe 线程 `call_ground_pickup`；主线程游戏逻辑 **与渲染同线程** → 异常可 **冻结窗口** | **高** |
| 3 | **shellcode 硬编码** | 默认 **未启用**；若用户开 `pickup_use_remote_shellcode` 则 **高风险** | **低（默认）** / **高（误开）** |
| 4 | **pipe pending** | `ground_pickup` → `pipe_submit_main_cmd` 等待 Timer；攻击亦用同队列；超时/忙等可堆积 | **中–高** |
| 5 | **与攻击抢 TimerProc** | `M2_CMD_ATTACK` 与 `M2_CMD_GROUND_PICKUP` 均 `pipe_submit_main_cmd` | **高** |
| 6 | **verification 阻塞** | `time.sleep(verify_delay)` 在 **PipeWriter 线程**；阻塞期间 **sync 攻击** `run_pipe` 排队 | **中** |

**结论（P4）：** 最可疑为 **(5) TimerProc 与攻击共队列** + **(2) 主线程 pickup asm** + **(6) Writer 线程 sleep 拖攻击**；非单一根因。默认 **保持 `auto_pickup_enabled=false`** 直至 RUNTIME 验收通过。

---

## 5. 与 Quiz / Supply / Combat 交互

| 场景 | 行为 |
|------|------|
| Quiz `PAUSED_QUIZ` | `allows_pickup()` 仍为 RUNNING/DEGRADED → **可调度**（若开启） |
| Combat `ATTACKING` 等 | `PickupService` **跳过**（state 列表） |
| Supply pause | 未单独禁 pickup；依赖 combat state + `allows_pickup` |
| `locked_target_id` | 有目标则 **不调度** |

---

## 6. 配置一致性

| 键 | DEFAULT | JSON | 读取 |
|----|---------|------|------|
| `auto_pickup_enabled` | `True` | **`false`** | PickupService / combat start |
| `pickup_use_remote_shellcode` | 无 | `false` | setup_shellcode |
| `pickup_scan_interval_sec` | `2.5` | （继承） | Service + Writer 双节流 |
| `pickup_max_attempts` / `pickup_fail_blacklist_sec` | 3 / 600 | — | blacklist |
| `pickup_only_when_idle` | `True` | — | **未读**（死键） |

**用户覆盖：** JSON 关闭拾取 = **当前生产行为与 P4 目标一致**。

---

## 7. P4 RUNTIME_READY 验收标准（真实游戏）

全部满足后方可标 RUNTIME_READY：

1. `auto_pickup_enabled=true`（且 `pickup_use_remote_shellcode=false`）  
2. 连续 **100 次** 成功拾取（日志 `[V2_PICKUP] ok gid=...`）  
3. 同会话攻击 **300 kill / 或 60min** 基线不退化（`[V2_PROGRESS]` 仍正常）  
4. **无** 游戏窗口卡死 / 无响应  
5. **无** pipe 忙等堆积（`run_pipe timeout` 不激增）  
6. **无** runtime `0x00400000` shellcode 路径（`module_base+RVA` 若将来做 shellcode，须先验收）  
7. `scan_ground` / pickup 日志 **限频**（无每 tick 洪泛）  
8. 失败 **blacklist/cooldown** 生效（`pickup_fail_blacklist_sec`）  
9. Quiz 答题 / Supply 回城期间 **不抢** TimerProc（或明确定义互斥策略并验收）  
10. P1 DLL §0（无 `WARN already_injected`）

**本轮不要求完成上述实机测试。**

---

## 8. P4 审计结论

| 项 | 状态 |
|----|------|
| 唯一主线 | `PickupService` → `PickupHelper` → pipe scan/pick → DLL `timer_do_pickup` |
| 第二套系统 | **无** |
| 0x00400000 | 仅 shellcode 分支；**默认不触发** |
| 业务代码改动（P4） | **无**（仅文档） |
| 建议 | **保持拾取关闭** 直至 Timer/Writer 隔离与 RUNTIME 100 次通过 |
