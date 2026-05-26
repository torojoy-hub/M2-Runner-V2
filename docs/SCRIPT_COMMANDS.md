# Script Commands Reference (P7-A)

> **状态：** Schema + parser + validator + dry-run only — **不执行** Intent，不接 Service/DLL/RPM。  
> **编辑器：** 中文显示 → 保存为 **英文** YAML（见 `CN_TO_EN` in `runner_v2/script/commands.py`）。

---

## 1. 命令总表

| 中文名 | 英文命令 | 主要参数 | 生成 Intent | 成功条件（目标） | 默认超时(s) | V1 支持 |
|--------|----------|----------|-------------|------------------|-------------|---------|
| 开始战斗 | `combat_on` | — | `combat.start` | CombatService.running=true | — | 是 |
| 停止战斗 | `combat_off` | — | `combat.stop` | CombatService.running=false | — | 是 |
| 回城 | `go_home` | `method?` | `route.go_home` | 回到城镇/安全区 | 60 | 是 |
| 跑到坐标 | `route_to` | `map?`, **`x`**, **`y`**, `timeout?` | `route.goto` | 到达坐标邻域 | 120 | 是 |
| 跑到 NPC | `route_to_npc` | **`name`**, `timeout?` | `route.goto_npc` | NPC 可交互 | 120 | 是 |
| NPC 对话 | `npc_talk` | `action?`, `index?` | `npc.talk` | UI/菜单状态匹配 | 30 | 是 |
| 购买物品 | `trade_buy` | `mode?`, `items?` | `trade.buy` | 背包数量增加 | 60 | 是 |
| 出售物品 | `trade_sell` | `mode?`, `items?` | `trade.sell` | 背包数量减少 | 60 | 是 |
| 等待 | `wait` | `seconds?` / `until?`, `timeout?` | `script.wait` | 时间到或条件真 | — | 是 |
| 如果 | `if` | **`when`**, **`then`**, `else?` | `script.if` | 分支执行 | — | 是 |
| 循环 | `loop` | **`steps`**, `max?`, `while?` | `script.loop` | 迭代结束 | — | 是 |
| 重启脚本 | `restart_script` | — | `script.restart` | PC 回到 step 0 | — | 是 |
| 停止脚本 | `stop_script` | — | `script.stop` | 脚本停机 | — | 是 |
| 设置变量 | `set` | **`var`**, **`value`** | `script.set_var` | 变量绑定 | — | 是 |
| 记录日志 | `log` | **`message`** | `script.log` | 日志输出 | — | 是 |
| 监听聊天 | `listen_chat` | `channel?`, `sender?`, `pattern?`, `save?` | `chat.listen` | 匹配 pattern | 300 | 是* |
| 发送聊天 | `send_chat` | `channel?`, **`text`** | `chat.send` | 消息入队 | 10 | 是* |
| 跟随目标 | `follow_target` | `x?`, `y?`, `range?`, `timeout?` | `route.follow` | 进入 range | 60 | 是* |
| 等待队友 | `wait_teammate` | `role?`, `name?`, `range?`, `timeout?` | `team.wait_nearby` | 队友进范围 | 60 | 是* |

\* 命令可校验/ dry-run；**Route/NPC/Trade/Chat/Team 服务尚未接入**（P7-A 不接真实服务）。

---

## 2. 禁止命令（validator 报错）

| 命令 | 原因 |
|------|------|
| `call_dll` | 绕过 Intent / 直接 DLL |
| `read_memory` | 禁止 RPM |
| `write_memory` | 禁止 WPM |
| `click` | 禁止直接键鼠 |
| `keypress` | 禁止直接键鼠 |
| `use_item_raw` | 禁止绕过 Potion/Supply 契约 |

---

## 3. YAML 形态

### 3.1 简单步骤

```yaml
steps:
  - combat_on
  - wait: 5
  - log:
      message: "hello"
```

### 3.2 带参数

```yaml
  - route_to:
      map: 云梦湖
      x: 0
      y: 0
      timeout: 120
```

### 3.3 条件与循环

```yaml
  - if:
      when: hp_pct < 30
      then:
        - combat_off
        - go_home:
            method: hotkey
      else:
        - combat_on

  - loop:
      max: 10
      steps:
        - wait:
            seconds: 1
```

---

## 4. 条件变量（`if` / `wait.until`）

仅允许只读 snapshot 变量（见 `runner_v2/script/conditions.py`）：

`hp_pct`, `mp_pct`, `current_map`, `x`, `y`, `bag_free_slots`, `red_count`, `blue_count`, `monster_count`, `target_id`, `combat_running`, `last_action_sec`, `script_step_elapsed_sec`, `last_chat_text`, `last_chat_sender`, `teammate_nearby`

---

## 5. Dry-run 日志格式

```
[V2_SCRIPT_DRYRUN] step=1 command=combat_off intent=combat.stop params={}
[V2_SCRIPT_DRYRUN] step=2 command=route_to intent=route.goto params={"x": 0, "y": 0, ...}
```

工具：`python tools/smoke_script_schema.py`

---

## 6. 模块路径

| 模块 | 职责 |
|------|------|
| `runner_v2/script/schema.py` | AST + ScriptIntent |
| `runner_v2/script/commands.py` | 命令注册表 + Intent 映射 |
| `runner_v2/script/conditions.py` | 条件变量校验 |
| `runner_v2/script/parser.py` | YAML → AST |
| `runner_v2/script/validator.py` | 静态检查 |
| `runner_v2/script/dry_run.py` | 打印 dry-run 行 |

示例脚本：`examples/scripts/basic_supply.yaml`, `examples/scripts/team_priest_follow.yaml`
