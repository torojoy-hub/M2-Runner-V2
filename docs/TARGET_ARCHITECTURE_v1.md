# RUNNER V2 目标架构 v1

与 `docs/BUS_CONTRACT_v0.1.md` 对齐：所有玩法模块只读 `SnapshotTick`，写操作只经 `PipeWriter`。

---

## 现状（2026-05）

| 已有 | 缺口 |
|------|------|
| 单窗口 `ProcessMemory` + DLL 管道 | 多窗口 / 多 `mem` 上下文 |
| `MemoryRadar` → `SnapshotTick` | 队伍/交易/职业字段未进快照 |
| `CombatEngineV2` 最近目标 + 单攻 | 职业技能优先级、拉怪、集火 |
| `PotionManager` 固定红蓝阈值 | 按职业配置 HP/MP/弹药 |
| `SupplyManager` 单角色回城卖买 | 战斗号↔后勤号交易协作 |
| `QuizGuard` | — |
| `trade_sell` / NPC 补给（单号） | 玩家间交易、后勤分发 |

---

## 目标模块地图

```
                    ┌─────────────────────┐
                    │  Scheduler (中央)    │
                    │  多 hwnd / 多 mem    │
                    └──────────┬──────────┘
                               │ RoleAssignment / TaskQueue
         ┌─────────────────────┼─────────────────────┐
         ▼                     ▼                     ▼
   ┌───────────┐         ┌───────────┐         ┌───────────┐
   │ Fighter   │         │ Fighter   │         │ Logistics │
   │ bus+radar │         │ bus+radar │         │ bus+radar │
   └─────┬─────┘         └─────┬─────┘         └─────┬─────┘
         │                     │                     │
         └────────── IPC / 共享状态文件 / 命名管道 ───┘
                               │
                    PartySync · TradeOrchestrator
```

---

## 1. 职业策略系统 `ClassStrategyPlugin`

**职责**：在战斗插件之前/之内，根据职业与场面输出「本 tick 该怎么打」。

| 能力 | 输入 | 输出（Intent 或策略上下文） |
|------|------|---------------------------|
| 职业识别 | 内存职业 ID / 技能栏 / 装备 | `ClassProfile` |
| 技能优先级 | 冷却、MP、距离、怪物类型 | `SkillIntent` 或跳过普攻 |
| 普攻/技能/远/近 | `ClassProfile.attack_mode` | 攻击 API 参数、最大距离 |
| 弹药消耗 | 背包箭/弹数量、技能消耗 | 停打 / 请求后勤 |
| HP/MP 阈值 | 职业配置表 | 覆盖全局 `hp_threshold` |
| 主动怪/被动怪 | 怪物 flag / 名字表 / 距离 | 先打主动 / 无视被动 |
| 拉怪/避怪/集火/换目标 | 队伍目标、仇恨、人数 | `TargetPolicy` → combat |

**配置示例**（`configs/class_profiles.json`）：

```json
{
  "archer": {
    "class_ids": [3],
    "attack_mode": "ranged",
    "max_dist": 280,
    "hp_threshold": 120,
    "mp_threshold": 80,
    "ammo_config_ids": [20200],
    "ammo_min": 200,
    "skill_rotation": [{"skill_id": 101, "mp_min": 50}, {"skill_id": 0}],
    "target_policy": "nearest_active_first"
  }
}
```

**实现阶段**：P2（依赖快照扩展 `player.class_id`、可选 `monster.aggro`）。

---

## 2. 队伍系统 `PartyPlugin`

| 能力 | 说明 |
|------|------|
| 队员识别 | 同屏实体列表 / 队伍结构体内存（待逆向） |
| 队长/队员分工 | `RoleConfig`: `leader` \| `member` \| `logistics` |
| 跟随/集合/等待 | `PartyCommand`: FOLLOW \| RALLY \| HOLD |
| 共享目标 / 各自刷 | `target_mode`: shared \| solo |
| 状态同步 | 经 `PartyBus`（见下）广播位置、目标 ID、状态 |

**快照扩展** `snapshot.v2`：

- `party: PartySnapshot`（成员列表、队长 pid、命令、共享 `focus_target_id`）

**实现阶段**：P3（需内存/管道读取队伍块）。

---

## 3. 交易协作系统 `TradeOrchestrator`

**流程**（状态机，可挂在后勤号或中央调度器）：

```
Fighter: BACKPACK_FULL → find_logistics → TRADE_REQUEST
Logistics: ACCEPT → RECEIVE_JUNK → SELL_AT_NPC → BUY_SUPPLIES → TRADE_RETURN
Fighter: RECEIVE_SUPPLIES → RESUME_COMBAT
```

| 步骤 | Fighter | Logistics |
|------|---------|-----------|
| 触发 | `supply` 或背包槽位 > 阈值 | 空闲 / 监听请求 |
| 找号 | 调度器分配 `logistics_hwnd` | — |
| 发起交易 | 游戏内交易 UI / 内存调用 | 接受 |
| 转移 | 标记垃圾 `config_id` 列表 | 确认入包 |
| 卖买 | — | 复用 `SupplyManager` + `trade_sell` |
| 反向分发 | 收红蓝箭弹 | 按队伍配置扔交易栏 |

**与现有代码**：`supply.py` 的 `_trade_ok`、`trade_sell_libmem` 可抽为 `TradeSession` 底层；玩家间交易需 DLL/内存新命令（`CMD_TRADE_*`）。

**实现阶段**：P4（单对单交易验证 → 多号调度）。

---

## 4. 后勤职业系统 `LogisticsPlugin`

| 能力 | 复用 |
|------|------|
| 自动找 NPC | `navigation.py` + 路线表 |
| 卖垃圾 | `SupplyManager._tick_sell` |
| 买红蓝箭弹 | NPC 商店表 + `use_item` / 购买内存调用 |
| 仓库存取 | 新状态机 `WAREHOUSE` |
| 回集合点 | `PartyCommand.RALLY` + 坐标预设 |

**角色绑定**：`runner_role: "logistics"` 时主循环不跑 `CombatPlugin`，只跑 `LogisticsPlugin + TradeOrchestrator`。

**实现阶段**：P4–P5。

---

## 5. 多账号调度 `MultiAccountScheduler`

| 能力 | 设计要点 |
|------|----------|
| 多窗口绑定 | `WindowSlot { hwnd, pid, mem, bus, radar, writer, role }` |
| 独立内存上下文 | 每 slot 一个 `ProcessMemory`，禁止跨 pid 读 |
| 中央调度 | 单线程 `Scheduler.tick()` 轮询各 slot 或每 slot 一线程 + 队列 |
| 角色通信 | `RunnerIPC`: 本地 JSON 文件 / `\\.\pipe\M2Runner_Squad` / Redis（后期） |
| 异常恢复 | WATCHDOG: 掉线重绑 hwnd、死亡复活、卡图传送、答题/补给挂起 |

**进程模型（推荐）**：

- **方案 A**：单进程多 slot（UI 选多个窗口，调度器内循环）— 实现快，GIL 需注意管道锁。
- **方案 B**：每号子进程 + 父进程调度 — 隔离好，IPC 必须。

**实现阶段**：P5（先 A 双开验证）。

---

## 推荐实施顺序

| 阶段 | 内容 | 产出 |
|------|------|------|
| **P0** ✅ | 总线 + 雷达 + 写队列 + 单号战斗/吃药/答题 | 当前主干 |
| **P1** | 快照 v2 字段预留；`ClassProfile` 配置只改阈值/距离 | 弓/法师/近战不同 `max_dist`、HP/MP |
| **P2** | `ClassStrategyPlugin`：职业 ID 识别 + 技能轮转骨架 + 弹药下限 | 战斗前策略层 |
| **P3** | `PartyBus` + 队员列表（能读则读）+ FOLLOW/HOLD | 双号跟随 |
| **P4** | `TradeOrchestrator` 双号垃圾转移 + 后勤卖买 | 战斗号不清包手工 |
| **P5** | `MultiAccountScheduler` 3+ 窗口 + 掉线恢复 | 完整编队 |
| **P6** | 集火/拉怪/主动怪表 + 仓库 + 反向分发 | 目标清单全覆盖 |

---

## 插件注册约定（目标主循环）

```python
# app._loop (目标形态)
for slot in scheduler.active_slots():
    snap = slot.radar.refresh()
    slot.bus.publish_snapshot(snap)
    for plugin in slot.plugins:          # 按 priority 排序
        if plugin.tick(snap, slot.bus):  # True = 消费本 tick
            break
    if slot.bus.allows_combat():
        slot.combat.tick(snap)
```

插件优先级建议：`WatchdogPlugin(0)` → `QuizGuard(10)` → `PartyPlugin(20)` → `ClassStrategy(30)` → `TradeOrchestrator(40)` → `Supply/Logistics(50)` → `Combat(60)`。

---

## 风险与前置调研

1. **队伍/交易内存**：需逆向 `game_m2.exe` 队伍结构、交易请求函数（MEMORY_REBUILD_PACK 可补表）。
2. **DLL 扩展**：玩家交易、技能释放、跟随移动可能需要新 `CMD_*`。
3. **同步**：多号同时写管道必须 per-pid `PipeWriter`（已满足设计）。
4. **反作弊**：多开 + 自动交易注意频率与人工复核点。

---

## 下一步（建议立刻可做）

1. 在 `event_bus.py` 增加 `ClassSnapshot` / `PartySnapshot` 占位（不改逻辑）。
2. 新增 `configs/class_profiles.json` + `ClassStrategyPlugin` 只实现：**读职业 ID（若已有偏移）+ 覆盖 HP/MP/max_dist**。
3. 定义 `RunnerIPC` 消息格式（`squad_state.json`）供 P3/P4 使用。

确认优先：**P1 职业配置** 还是 **P4 双号交易** 后，可按阶段直接开干。
