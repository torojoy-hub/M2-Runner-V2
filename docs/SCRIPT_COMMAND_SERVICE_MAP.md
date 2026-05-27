# Script 命令 → 服务映射

> 用途：记录每条中文脚本命令的服务归属、实现状态、阻塞原因。
> 范围：只做映射，不写运行时代码。

---

## 术语

| 缩写 | 含义 |
|------|------|
| **READY** | 服务已在 ServiceManager 中运行，ScriptRuntime 可调用 |
| **PARTIAL** | 底层能力存在（如 DLL 函数、Shell 类），但未接入 ServiceManager |
| **BLOCKED** | 缺内存读取、缺 UI 交互、或完全未实现 |
| **P7-A** | Parser + Validator + Dry-run 已实现，但无 ScriptRuntime 消费 |

---

## 1. 触发器类（Trigger）

> 触发器不是动作命令，不能单独作为 step 执行，只能放在 `if` / `wait until` / `loop while` 中。

| 中文名 | 条件表达式 | 所属服务 | 状态 | 阻塞原因 / 所需能力 |
|--------|-----------|----------|------|---------------------|
| 血量低于 | `hp_pct < value` | **CombatService + Snapshot** | ✅ READY | `RuntimeSnapshot.player.hp` 已在每 tick 快照中可用 |
| 蓝量低于 | `mp_pct < value` | **CombatService + Snapshot** | ✅ READY | 同 hp_pct |
| 物品数量少于 | `item_count(name) < value` | **InventoryService** | ⛔ BLOCKED | 需要背包快照（RPM scan_inventory 已有，但未推出标准化快照变量） |
| 当前地图是 | `current_map == value` | **RouteService** | ⛔ BLOCKED | RouteService 未接入 ServiceManager；读 scene_id 的 offset 在 offsets.py 中待验证 |
| 到达坐标范围 | `distance_to(x, y) < value` | **RouteService** | ⛔ BLOCKED | 需要 RouteService + 玩家坐标链（当前已通过 snapshot.player.x/y 可用，但作为 if 条件的计算脚本侧需要实现） |
| 附近有队友 | `teammate_nearby(role, range)` | **TeamService** | ⛔ BLOCKED | 需要扫描附近玩家的 RPM 能力（未实现） |
| 收到聊天 | `chat_match(pattern)` | **ChatService** | ⛔ BLOCKED | ChatService 不存在；需要内存读聊天框文本 |
| 无动作超过 | `last_action_sec > value` | **ScriptRuntime** | ⛔ P7-A | Runtime 未实现 |
| 当前背包格数 | `bag_free_slots < value` | **InventoryService** | ⛔ BLOCKED | 同 item_count，缺背包快照标准化 |
| 战斗开关 | `combat_running` | **CombatService** | ✅ READY | CombatService 状态已在 app 层可控 |
| 交易窗口打开 | `trade_window_open` | **PlayerTradeService** | ⛔ BLOCKED | 需要逆向玩家交易窗口的内存地址 |
| 交易完成 | `trade_done` | **PlayerTradeService** | ⛔ BLOCKED | 同 player_trade_open |

---

## 2. 动作类（Action）

| 中文名 | 英文 DSL | 所属服务 | 状态 | 阻塞原因 / 所需能力 |
|--------|----------|----------|------|---------------------|
| 回城 | `go_home` | **RouteService** | ⛔ BLOCKED | RouteService 未接入 ServiceManager；DLL 有 `call_move_to` 但无回城函数（回城靠热键/卷轴，需键鼠交互） |
| 跑到坐标 | `route_to` | **RouteService** | ⛔ BLOCKED | DLL 有 `call_move_to(x,y,z)` 可走 TimerProc（已可用但未通过 ServiceManager 封装）；RouteService 未启动 |
| 跑到 NPC | `route_to_npc` | **RouteService** | ⛔ BLOCKED | 底层依赖 route_to + NPC 坐标配置表（config.py 已有 supply_npc_x/y/z），缺 ServiceManager 包装 |
| NPC 对话 | `npc_talk` | **TradeService** | ✅ READY | `PipeGateway.npc_reply()` 已有；`SupplyManager` 已在使用。ServiceManager 未启动 TradeService 但命令本身可用 |
| 打开商店 | `open_shop` | **TradeService** | ⛔ BLOCKED | 需要知道 NPC 菜单索引（当前 `supply_npc_local_idx` 硬编码），缺少通用 NPC 菜单表 |
| 购买物品 | `trade_buy` | **TradeService** | ✅ READY | `PipeGateway.trade_buy()` 已有；`SupplyManager._tick_buy()` 已在使用 |
| 出售物品 | `trade_sell` | **TradeService** | ✅ READY | `PipeGateway.trade_sell()` 已有；`SupplyManager._tick_sell()` 已在使用。默认只允许 `sell_list` 模式，防误卖 |
| 发起玩家交易 | `player_trade_open` | **PlayerTradeService** | ⛔ BLOCKED | 需要逆向玩家交易窗口；`core/trade_manager.py` 有 Shell 但未接 DLL |
| 放入交易物品 | `player_trade_put` | **PlayerTradeService** | ⛔ BLOCKED | 同 player_trade_open |
| 确认玩家交易 | `player_trade_confirm` | **PlayerTradeService** | ⛔ BLOCKED | 同 player_trade_open |
| 等待交易完成 | `player_trade_wait_done` | **PlayerTradeService** | ⛔ BLOCKED | 同 player_trade_open |
| 发送聊天 | `send_chat` | **ChatService** | ⛔ BLOCKED | ChatService 不存在；需要 PostMessage/SendInput 聊天框输入 |
| 跟随目标 | `follow_target` | **RouteService** | ⛔ BLOCKED | 依赖 route_to + 指定坐标；RouteService 未启动 |
| 记录日志 | `log` | **ScriptRuntime** | ⛔ P7-A | Dry-run 已实现，Runtime 未实现 |
| 设置变量 | `set` | **ScriptRuntime** | ⛔ P7-A | Schema 已定义，Runtime 未实现 |
| 断言条件 | `assert` | **ScriptRuntime** | ⛔ P7-A | Schema 已定义，Runtime 未实现 |
| 标记检查点 | `checkpoint` | **ScriptRuntime** | ⛔ P7-A | Schema 已定义，Runtime 未实现 |

---

## 3. 战斗类（Combat）

| 中文名 | 英文 DSL | 所属服务 | 状态 | 阻塞原因 / 所需能力 |
|--------|----------|----------|------|---------------------|
| 开启战斗 | `combat_on` | **CombatService** | ✅ READY | `CoreCombatEngine.start()` 已在 app.py 启动；`app.py` 中 `self.combat.start()` 后 `running=True` |
| 关闭战斗 | `combat_off` | **CombatService** | ✅ READY | `CoreCombatEngine.stop()` 可用（脚本调 `combat.stop` Intent → `self._combat.stop()`） |
| 设置目标策略 | `set_target_policy` | **CombatService** | ⛔ PARTIAL | `TargetingPolicy` 已定义（`core/contracts/types.py`），但目前只从 `config.py` 静态读取而非运行时切换；需要 `combat.set_policy` 方法写入 cfg |

---

## 4. 变量类（Variable）

| 中文名 | 英文 DSL | 所属服务 | 状态 | 阻塞原因 / 所需能力 |
|--------|----------|----------|------|---------------------|
| 定义变量 | `set` | **ScriptRuntime** | ⚠️ P7-A | Schema + Validator 已实现，Runtime 未启动 |
| 变量加减 | `increment` | **ScriptRuntime** | ⚠️ P7-A | Schema 未定义 `increment`（`SCRIPT_PLANNING_TEMPLATE.md` 有列出但 `commands.py` 未注册；需在 P7-B 补 `CommandSpec`） |
| 清空变量 | `clear_var` | **ScriptRuntime** | ⚠️ P7-A | Schema 未定义（同 increment；需在 P7-B 补注册） |
| 变量引用 | `{{var}}` | **ScriptRuntime** | ⚠️ P7-A | 模板语法已设计但 Runtime 未实现变量插值 |

---

## 5. 流程控制类（Control Flow）

| 中文名 | 英文 DSL | 所属服务 | 状态 | 阻塞原因 / 所需能力 |
|--------|----------|----------|------|---------------------|
| 等待 | `wait` | **ScriptRuntime** | ⚠️ P7-A | Parser + Validator 已实现。Runtime 未实现 `wait seconds` 和 `wait until condition` |
| 如果 | `if` | **ScriptRuntime** | ⚠️ P7-A | Parser + Validator 已实现。Runtime 未实现条件分支 |
| 否则 | `else` | **ScriptRuntime** | ⚠️ P7-A | 同 if |
| 循环 | `loop` | **ScriptRuntime** | ⚠️ P7-A | Parser + Validator 已实现（强制 max_iter）。Runtime 未实现 |
| 跳出循环 | `break` | **ScriptRuntime** | ⚠️ P7-A | 未在 commands.py 注册（需在 P7-B 补） |
| 继续循环 | `continue` | **ScriptRuntime** | ⚠️ P7-A | 未在 commands.py 注册（需在 P7-B 补） |

---

## 6. 安全类（Watchdog / Safety）

| 中文名 | 英文 DSL | 所属服务 | 状态 | 阻塞原因 / 所需能力 |
|--------|----------|----------|------|---------------------|
| Watchdog 超时 | `watchdog` | **ScriptRuntime** | ⚠️ P7-A | `ScriptDocument.watchdog` 结构已定义，默认 30s / restart_script。Runtime 消费未实现 |
| 重启脚本 | `restart_script` | **ScriptRuntime** | ⚠️ P7-A | Parser + Validator 已实现。Runtime 未实现 |
| 停止脚本 | `stop_script` | **ScriptRuntime** | ⚠️ P7-A | Parser + Validator 已实现。Runtime 未实现 |

---

## 7. 服务状态总表

| 服务 | 代码位置 | ServiceManager 已启动 | 阻塞原因 | 优先级 |
|------|---------|----------------------|---------|--------|
| **CombatService** | `services/combat_service.py` | ✅ 已接入 | 无 | — |
| **PotionService** | `services/potion_service.py` | ✅ 已接入 | 无 | — |
| **QuizService** | `services/quiz_service.py` | ✅ 已接入 | 无 | — |
| **PickupService** | `services/pickup_service.py` | ✅ 已接入 | 无 | — |
| **SupplyService** | `services/supply_service.py` | ✅ 已接入 | 无（底层 trade_sell/buy/npc_reply 通过 PipeGateway 走 DLL TimerProc） | — |
| **TradeService** | `core/trade_manager.py`（Shell） | ❌ 未接入 | 需要创建 TradeService 包装 `core/trade_manager.py` Shell，注册到 ServiceManager | P4 |
| **RouteService** | `core/route_manager.py`（Shell） | ❌ 未接入 | 需要 RouteService 包装 + DLL `call_move_to` 对齐 | P5 |
| **PlayerTradeService** | `core/trade_manager.py`（Shell） | ❌ 未接入 | 需要逆向玩家交易窗口内存 + PlayerTradeService | P6 |
| **TeamService** | `core/team_manager.py`（Shell） | ❌ 未接入 | 需要扫描附近玩家的 RPM 能力 | P6 |
| **ChatService** | 不存在 | ❌ 不存在 | 需要读聊天框内存 + 键盘输入 | P6 |
| **SkillService** | `services/skill_service.py` | ✅ 已接入（空壳） | 需要逆向技能调用 | P7 |
| **ScriptRuntime** | `runner_v2/script/` | ❌ 不适用 | P7-A 只到 parser/validator/dry-run | P7 |
| **InventoryService** | 不存在 | ❌ 不存在 | 需要从现有 RPM scan_inventory 推出标准化快照 | P5 |

---

## 8. 编译路线（建议实现顺序）

```
第一阶段（READY — 脚本可直接触发）:
  CombatService   → combat_on / combat_off
  TradeService    → trade_buy / trade_sell / npc_talk

第二阶段（PARTIAL → READY — 需创建 Service + wiring）:
  RouteService    → route_to / route_to_npc / go_home
  InventoryService → item_count / bag_free_slots（if 条件用）

第三阶段（BLOCKED — 需逆向/新能力）:
  PlayerTradeService → player_trade_open / put / confirm
  TeamService        → teammate_nearby / wait_teammate
  ChatService        → listen_chat / send_chat

第四阶段（Runtime 执行）:
  ScriptRuntime  → 脚本的全部流程控制 + watchdog + Intent 队列
```

---

## 9. 附录：当前已可用的脚本命令

> 注：以下命令的底层能力已存在且被生产代码使用，ScriptRuntime 接入后可直接调用，不需要额外逆向或服务创建。

| 命令 | 底层路径 | 已在生产代码中使用 |
|------|---------|------------------|
| `combat_on` | `CoreCombatEngine.start()` | app.py 启动流程 |
| `combat_off` | `CoreCombatEngine.stop()` | app.py 停止流程 |
| `trade_buy` | `PipeGateway.trade_buy()` → `M2_CMD_TRADE_BUY` → TimerProc | SupplyManager |
| `trade_sell` | `PipeGateway.trade_sell()` → `M2_CMD_TRADE_SELL` → TimerProc | SupplyManager |
| `npc_talk` | `PipeGateway.npc_reply()` → `M2_CMD_NPC_REPLY` → TimerProc | SupplyManager |
| `use_item` | `PipeGateway.use_item_action()` → `M2_CMD_USE_ITEM_ACTION` → TimerProc | PotionManager |
| `route_to` | `PipeGateway.move_to()` → `M2_CMD_MOVE_TO` → TimerProc | 无（函数存在但未被上层服务调用） |
