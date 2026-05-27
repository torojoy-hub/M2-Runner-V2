# Runner V2 — Script System Design

> **状态：** 未实现（P7）  
> **原则：** Script 只产出 Intent；不直接调用 DLL、RPM、键鼠（除 Intent 声明的合法副作用由 Service 执行）

---

## 1. ScriptEditor 定位

| 属性 | 说明 |
|------|------|
| 所属层 | L1 UI（与 `app.py` 同层或 Tab 嵌入） |
| 用户 | 挂机脚本作者（自己，非玩家） |
| 输入 | `.m2script` 文本或 UI 块编辑 |
| 输出 | 校验通过的脚本 AST + 运行时 Intent 流 |
| 不做 | 不编译为 Python exec；不内嵌攻击/内存调用 |

**与 app.py 关系：** ScriptEditor 是配置/策略 UI 扩展；启停仍由 `RunnerV2App` 控制；脚本 runtime 在 worker 线程内由编排层消费 Intent。

---

## 2. 计划模块

| 文件 | 职责 |
|------|------|
| `script/parser.py` | 词法/语法 → AST |
| `script/commands.py` | 命令定义、参数 schema、文档 |
| `script/validator.py` | 静态检查（未知命令、类型、循环深度） |
| `script/runtime.py` | AST + 游戏状态 → `Intent`；每 tick 提交至多 N 个 Intent |
| `script/editor.py` | 编辑器 UI、高亮、即时 validate |

**P7-A（当前）：** `runner_v2/script/` — parser / validator / dry-run only；无 `ScriptEditor`；无 runtime 执行。

---

## 3. Intent 模型（目标，待 `core/intent.py`）

```python
# 草案 — 非实现代码，仅供收敛设计

@dataclass(frozen=True)
class Intent:
    kind: str           # "combat.start" | "supply.run" | "route.goto" | ...
    params: dict
    priority: int       # 见 core/priority.py
    ttl_sec: float      # 过期丢弃
    source: str         # "script:line:42"
```

**编排规则（目标 `core/orchestrator.py`）：**

1. ScriptRuntime 只 **enqueue** Intent  
2. Orchestrator 按 priority 选最高可执行 Intent  
3. 映射到 **一个** Service 方法（如 `SupplyService.run_cycle()`）  
4. Service 通过 `PauseTokenManager` 协调互斥（quiz > supply > combat 等）  
5. Intent 完成/失败后出队；ScriptRuntime 推进下一条

**与现况：** 今天由 `ServiceManager.tick()` 硬编码顺序代替 Orchestrator；P7 前不得叠两套调度。

---

## 4. 命令草案（`script/commands.py`）

### 4.1 战斗 / 挂机

| 命令 | 参数 | 生成 Intent | 执行 Service |
|------|------|-------------|--------------|
| `combat_on` | — | `combat.start` | CombatService |
| `combat_off` | — | `combat.stop` | CombatService |
| `set_target_policy` | `nearest`, `tier=...` | `combat.set_policy` | CombatService（cfg 快照） |

### 4.2 生存

| 命令 | 参数 | Intent | Service |
|------|------|--------|---------|
| `potion_auto` | `hp_pct`, `mp_pct` | `potion.configure` | PotionService |
| `pickup_auto` | `on\|off`, `radius` | `pickup.configure` | PickupService |

### 4.3 补给 / 交易

| 命令 | 参数 | Intent | Service |
|------|------|--------|---------|
| `supply_when` | `hp_items<5`, `bag_pct>85` | `supply.configure` | SupplyService |
| `supply_run` | — | `supply.run_once` | SupplyService |
| `sell_junk` | `keep=...` | `trade.sell_filtered` | TradeService (P5) |
| `buy_potions` | `red=50`, `blue=50` | `trade.buy` | TradeService |

### 4.4 跑图 / NPC

| 命令 | 参数 | Intent | Service |
|------|------|--------|---------|
| `goto` | `map`, `x`, `y` | `route.goto` | RouteService (P6) |
| `npc_talk` | `idx` | `npc.reply` | NpcService (P5) |

### 4.5 控制流

| 命令 | 说明 |
|------|------|
| `wait` | `seconds` 或 `until hp_pct>50` → Intent 延迟，不阻塞 pipe 线程 |
| `if` / `else` | 条件读 snapshot，分支 AST |
| `loop` | 带 max_iter 防死循环（validator 强制） |
| `label` / `goto` | 可选；默认可禁止 goto 只允许 loop |

---

## 5. 示例脚本

```text
# farm_basic.m2script — 示例，非可运行文件

config potion_auto hp_pct=30 mp_pct=20
config pickup_auto on radius=120

combat_on

loop forever:
    wait 60
    if bag_pct > 85 or hp_items < 5:
        combat_off
        supply_run
        goto map=17 x=0 y=0
        combat_on
```

**编译产物（逻辑）：**

1. `parser` → AST  
2. `validator` → OK  
3. `runtime` 在 `loop forever` 上注册周期 Intent；`if` 分支在 tick 时根据 `RuntimeSnapshot` 决定 enqueue `supply.run_once`

---

## 6. Script → Intent 数据流

```
ScriptEditor 保存 .m2script
       │
       ▼
  parser.parse ──► validator.validate ──► ScriptRuntime.load(ast)
       │
       ▼ (each BusRunnerLoop tick, 或独立 script_tick)
  ScriptRuntime.poll_intents(snapshot) ──► List[Intent]
       │
       ▼
  Orchestrator.submit(intents)     ◄── 今天缺失，由 ServiceManager 代替
       │
       ▼
  Service.tick / one-shot action
       │
       ▼
  Memory / PipeWriter（唯一底层）
```

---

## 7. 与冻结规则的一致性

| 规则 | Script 系统遵守方式 |
|------|---------------------|
| 不新增攻击路径 | 脚本只有 `combat_on/off`，无 `attack_direct` 命令 |
| 不新增 fallback | 命令失败 = Intent 失败日志，不切路径 |
| 不 mock | 验收用真实 snapshot + 真实 Service |
| 不改 app 主流程 | ScriptEditor 以 Tab/插件接入，不替换 worker 结构 |

---

## 8. P7 验收标准

1. ScriptEditor 可编辑、validate、保存脚本  
2. 至少 3 条端到端场景：纯挂机 / 挂机+自动补给 / 挂机+跑图回点  
3. 脚本执行全程无 `import m2_pipe_client`、无 `execute_thiscall`  
4. Intent 队列可观测（日志 `[V2_INTENT] kind=... source=script:line:N`）  
5. 与 PauseToken 无死锁（quiz 中断 supply 等）

---

## 9. 前置依赖

| 阶段 | 必须先 READY |
|------|--------------|
| P7 | P0 攻击、P1 DLL、P2–P5 对应 Service |
| Orchestrator | P5 完成后从 `ServiceManager` 演化，避免双调度 |

详见 `docs/CURRENT_ARCHITECTURE.md`、`docs/MODULE_STATUS.md`。
