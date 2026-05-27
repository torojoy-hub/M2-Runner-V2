# Runner V2 Script Planning Template

> 用途：先用这份文档填写脚本需求，再交给开发组实现。  
> 原则：编辑器显示中文，保存/执行时转换为英文脚本命令。脚本层只发 Intent，不直接调用 DLL、RPM、键鼠。

---

## 1. 脚本基础信息

| 项 | 填写 |
|----|------|
| 脚本名称 |  |
| 使用职业 |  |
| 队伍角色 | 队长 / 打手 / 祭祀 / 后勤 / 其他 |
| 目标地图 |  |
| 目标坐标 |  |
| 主要用途 | 挂机 / 补给 / 跑图 / 交易 / 组队协作 / 其他 |
| 失败后策略 | 重启脚本 / 回城 / 停止脚本 / 等待人工 |

---

## 2. 命令分类

脚本编辑器必须按功能分类展示命令。底层保存为英文命令，但 UI 给用户看的名称必须是中文。

### 2.1 流程控制类

| 编辑器中文显示 | 底层英文命令 | 用途 |
|----------------|--------------|------|
| 等待 | `wait` | 等待时间或条件 |
| 如果 | `if` | 条件判断入口 |
| 否则 | `else` | 条件不满足时执行 |
| 循环 | `loop` | 循环执行步骤 |
| 跳出循环 | `break` | 退出当前循环 |
| 继续循环 | `continue` | 跳到下一轮循环 |
| 重启脚本 | `restart_script` | 从脚本第一步重来 |
| 停止脚本 | `stop_script` | 停止当前脚本 |

### 2.2 战斗动作类

| 编辑器中文显示 | 底层英文命令 | 用途 |
|----------------|--------------|------|
| 开始战斗 | `combat_on` | 开启战斗服务 |
| 停止战斗 | `combat_off` | 暂停战斗服务 |
| 设置目标策略 | `set_target_policy` | 设置打怪目标规则 |

### 2.3 移动/地图动作类

| 编辑器中文显示 | 底层英文命令 | 用途 |
|----------------|--------------|------|
| 回城 | `go_home` | 使用快捷键/道具回城 |
| 跑到坐标 | `route_to` | 移动到指定地图坐标 |
| 跑到 NPC | `route_to_npc` | 移动到指定 NPC 附近 |
| 跟随目标 | `follow_target` | 向指定坐标/玩家移动 |

### 2.4 NPC/交易动作类

| 编辑器中文显示 | 底层英文命令 | 用途 |
|----------------|--------------|------|
| NPC 对话 | `npc_talk` | 选择 NPC 菜单 |
| 打开商店 | `open_shop` | 打开购买/贩卖界面 |
| 购买物品 | `trade_buy` | 买药/弹药/补给 |
| 出售物品 | `trade_sell` | 卖指定物品 |
| 发起玩家交易 | `player_trade_open` | 对目标玩家发起交易 |
| 放入交易物品 | `player_trade_put` | 把指定物品放入交易窗口 |
| 确认玩家交易 | `player_trade_confirm` | 点击玩家交易确认 |
| 等待交易完成 | `player_trade_wait_done` | 等待双方确认并关闭交易 |

### 2.5 队伍/聊天事件类

| 编辑器中文显示 | 底层英文命令 | 用途 |
|----------------|--------------|------|
| 监听聊天 | `listen_chat` | 监听队伍/附近/聊天框指令 |
| 发送聊天 | `send_chat` | 发送队伍协作消息 |
| 等待队友 | `wait_teammate` | 等待指定队友进入范围 |
| 等待队长 | `wait_leader` | 等待队长进入范围或发出指令 |
| 等待交易窗口 | `wait_trade_window` | 等待玩家交易窗口打开 |

### 2.6 变量类

| 编辑器中文显示 | 底层英文命令 | 用途 |
|----------------|--------------|------|
| 设置变量 | `set` | 设置脚本变量 |
| 增加变量 | `increment` | 数值变量加一或加 N |
| 清空变量 | `clear_var` | 删除脚本变量 |

### 2.7 判断条件类

判断条件不是动作命令，不能单独作为 step 执行，只能放在 `if` / `wait until` / `loop while` 中。

| 编辑器中文显示 | 底层条件名 | 用途 |
|----------------|------------|------|
| 血量低于 | `hp_pct < value` | 判断 HP 百分比 |
| 蓝量低于 | `mp_pct < value` | 判断 MP 百分比 |
| 背包空格少于 | `bag_free_slots < value` | 判断背包空间 |
| 物品数量少于 | `item_count(name) < value` | 判断指定物品数量 |
| 当前地图是 | `current_map == value` | 判断地图 |
| 到达坐标范围 | `distance_to(x, y) < value` | 判断是否到点 |
| 附近有队友 | `teammate_nearby(role, range)` | 判断队友是否到位 |
| 收到聊天 | `chat_match(pattern)` | 判断聊天指令 |
| 交易窗口打开 | `trade_window_open` | 判断玩家交易窗口是否打开 |
| 交易完成 | `trade_done` | 判断玩家交易是否完成 |
| 无动作超过 | `last_action_sec > value` | watchdog 判断 |

### 2.8 调试/安全类

| 编辑器中文显示 | 底层英文命令 | 用途 |
|----------------|--------------|------|
| 记录日志 | `log` | 输出脚本日志 |
| 断言条件 | `assert` | 条件不满足则失败 |
| 标记检查点 | `checkpoint` | 记录当前步骤 |

---

## 3. 可读取变量

脚本条件只能读取这些安全变量，不能直接读内存地址。

变量也必须按分类显示。编辑器里“变量”只能被条件、赋值、显示引用；不能作为动作步骤执行。

### 3.1 人物状态变量

| 中文变量 | 英文变量 | 说明 |
|----------|----------|------|
| 当前血量百分比 | `hp_pct` | 0-100 |
| 当前蓝量百分比 | `mp_pct` | 0-100 |
| 当前血量 | `hp` | 当前 HP |
| 最大血量 | `hp_max` | 最大 HP |
| 当前蓝量 | `mp` | 当前 MP |
| 最大蓝量 | `mp_max` | 最大 MP |

### 3.2 地图/坐标变量

| 中文变量 | 英文变量 | 说明 |
|----------|----------|------|
| 当前地图 | `current_map` | 地图名或 scene id |
| 当前场景 ID | `scene_id` | scene id |
| 当前 X | `x` | 玩家 X |
| 当前 Y | `y` | 玩家 Y |

### 3.3 背包/物品变量

| 中文变量 | 英文变量 | 说明 |
|----------|----------|------|
| 背包空格 | `bag_free_slots` | 剩余背包格 |
| 背包已用格 | `bag_used` | 已用背包格 |
| 红药数量 | `red_count` | 红药丸/配置药品数量 |
| 蓝药数量 | `blue_count` | 蓝香丸/配置药品数量 |
| 回城卷轴数量 | `return_scroll_count` | 回归大梁卷轴数量 |

### 3.4 战斗变量

| 中文变量 | 英文变量 | 说明 |
|----------|----------|------|
| 怪物数量 | `monster_count` | 当前雷达怪物数 |
| 当前目标 | `target_id` | 当前锁定目标 |
| 战斗是否开启 | `combat_running` | true/false |

### 3.5 脚本/事件变量

| 中文变量 | 英文变量 | 说明 |
|----------|----------|------|
| 距上次动作秒数 | `last_action_sec` | watchdog 用 |
| 当前脚本步骤耗时 | `script_step_elapsed_sec` | step timeout 用 |
| 最近聊天内容 | `last_chat_text` | 聊天触发用 |
| 最近聊天发送者 | `last_chat_sender` | 队长指令识别 |
| 队友是否在附近 | `teammate_nearby` | 队伍协作用 |

---

## 4. Watchdog 默认策略

| 项 | 默认值 |
|----|--------|
| 无动作秒数 | 30 |
| 处理动作 | `restart_script` |
| 是否释放 pause token | 是 |
| 是否停止战斗 | 是 |
| 是否清当前步骤 | 是 |

示例：

```yaml
watchdog:
  no_action_sec: 30
  action: restart_script
```

---

## 5. 单人补给脚本模板

中文流程：

| 步骤 | 中文动作 | 参数 |
|------|----------|------|
| 1 | 停止战斗 |  |
| 2 | 回城 | 快捷键 |
| 3 | 跑到 NPC | 梁玉 |
| 4 | NPC 对话 | 打开商店 |
| 5 | 出售物品 | 指定 sell_list |
| 6 | 购买物品 | 红药丸 100，蓝香丸 100 |
| 7 | 跑到坐标 | 云梦湖 x=0 y=0 |
| 8 | 开始战斗 |  |

英文脚本草案：

```yaml
name: 基础补给循环
version: 1

watchdog:
  no_action_sec: 30
  action: restart_script

steps:
  - combat_off
  - go_home:
      method: hotkey
  - route_to_npc:
      name: 梁玉
  - npc_talk:
      action: open_shop
  - trade_sell:
      mode: sell_list
      items: []
  - trade_buy:
      mode: keep_count
      items:
        红药丸: 100
        蓝香丸: 100
  - route_to:
      map: 云梦湖
      x: 0
      y: 0
  - combat_on
```

---

## 6. 队伍聊天指令脚本模板

目标场景：

队长在聊天框输入：

```text
祭祀,跟我来[-3717,3320]
```

祭祀职业看到后，自动走到目标坐标。队长等待祭祀进入身边范围后，再继续下一步。

### 6.1 需要的底层能力

| 能力 | 归属服务 | 状态 |
|------|----------|------|
| 读取聊天文本 | ChatService | 待逆向/待实现 |
| 解析队长指令 | ScriptRuntime | 可实现 |
| 判断发送者是否队长 | TeamService / ScriptRuntime | 可实现 |
| 跑到坐标 | RouteService | 待实现 |
| 扫描附近队友 | TeamService / PlayerRadar | 待逆向/待实现 |
| 等待队友进入范围 | ScriptRuntime + TeamService | 可实现 |

### 6.2 中文流程

祭祀脚本：

| 步骤 | 中文动作 | 参数 |
|------|----------|------|
| 1 | 监听聊天 | 频道=队伍/附近，发送者=队长 |
| 2 | 如果聊天匹配 | `祭祀,跟我来[坐标]` |
| 3 | 跟随目标 | 解析出的 X/Y |
| 4 | 发送聊天 | `祭祀已到位` |

队长脚本：

| 步骤 | 中文动作 | 参数 |
|------|----------|------|
| 1 | 发送聊天 | `祭祀,跟我来[x,y]` |
| 2 | 等待队友 | 职业=祭祀，范围=150 |
| 3 | 继续下一步 | 例如 NPC 对话/打怪/传送 |

### 6.3 英文脚本草案：祭祀

```yaml
name: 祭祀跟随队长指令
version: 1
role: 祭祀

watchdog:
  no_action_sec: 30
  action: restart_script

steps:
  - loop:
      while: true
      steps:
        - listen_chat:
            channel: team
            sender: leader
            pattern: "祭祀,跟我来\\[(-?\\d+),(-?\\d+)\\]"
            save:
              x: target_x
              y: target_y

        - follow_target:
            x: "{{target_x}}"
            y: "{{target_y}}"
            range: 80
            timeout: 30

        - send_chat:
            channel: team
            text: "祭祀已到位"
```

### 6.4 英文脚本草案：队长

```yaml
name: 队长等待祭祀到位
version: 1
role: 队长

steps:
  - send_chat:
      channel: team
      text: "祭祀,跟我来[-3717,3320]"

  - wait_teammate:
      role: 祭祀
      range: 150
      timeout: 30

  - log:
      message: "祭祀已到位，继续下一步"
```

---

## 7. 双角色玩家交易脚本模板

目标场景：

- A 号：打怪角色，回城后把物品交易给后勤人员。
- B 号：后勤角色，收到交易后确认，随后找 NPC 出售，再返回指定地点。

### 7.1 关键原则

| 原则 | 说明 |
|------|------|
| 交易流程属于 ScriptRuntime | A/B 两边流程由脚本编排 |
| 交易动作属于 PlayerTradeService | 发起交易、放物品、确认交易是原子动作 |
| 售卖属于 TradeService | B 号拿到物品后走 NPC/商店出售 |
| A/B 用变量识别目标 | 例如 `$后勤人员$ = 2003年的后勤` |
| 不做自动垃圾判断 | 第一版只交易明确 `give_list` |

### 7.2 A 号脚本：回城后交给后勤

中文流程：

| 步骤 | 中文动作 | 参数 |
|------|----------|------|
| 1 | 定义变量 | 后勤人员 = 角色名 |
| 2 | 停止战斗 |  |
| 3 | 回城 | 快捷键 |
| 4 | 跑到目标玩家 | 后勤人员 |
| 5 | 发起玩家交易 | 后勤人员 |
| 6 | 放入交易物品 | give_list |
| 7 | 确认玩家交易 |  |
| 8 | 等待交易完成 | 20 秒 |
| 9 | 继续下一步 | 例如回挂机点 |

英文脚本草案：

```yaml
name: A号交货给后勤
version: 1

vars:
  后勤人员: 2003年的后勤

watchdog:
  no_action_sec: 30
  action: restart_script

steps:
  - combat_off

  - go_home:
      method: hotkey
      timeout: 15

  - follow_target:
      player_var: 后勤人员
      range: 80
      timeout: 30

  - player_trade_open:
      target_var: 后勤人员
      timeout: 10

  - player_trade_put:
      mode: give_list
      items:
        - 苹果
        - 木箭
      timeout: 20

  - player_trade_confirm:
      timeout: 5

  - player_trade_wait_done:
      timeout: 20

  - log:
      message: "已完成交货"
```

### 7.3 B 号脚本：接收后出售并返回

中文流程：

| 步骤 | 中文动作 | 参数 |
|------|----------|------|
| 1 | 触发器 | 当交易窗口打开 |
| 2 | 等待 | 20 秒内等待 A 放入物品 |
| 3 | 确认玩家交易 |  |
| 4 | 跑到 NPC | 售卖 NPC |
| 5 | NPC 对话 | 打开商店 |
| 6 | 出售物品 | sell_list 或 received_items |
| 7 | 返回指定地点 | 后勤待机点 |

英文脚本草案：

```yaml
name: B号后勤接货出售
version: 1

vars:
  售卖NPC: 梁玉
  待机地图: 大梁城
  待机X: 2047
  待机Y: 2299

triggers:
  - when:
      type: trade_window_open
    do:
      - wait:
          sec: 2
          timeout: 20

      - player_trade_confirm:
          timeout: 5

      - player_trade_wait_done:
          timeout: 20

      - route_to_npc:
          name_var: 售卖NPC
          timeout: 30

      - npc_talk:
          action: open_shop
          timeout: 10

      - trade_sell:
          mode: sell_list
          items:
            - 苹果
            - 木箭
          timeout: 30

      - route_to:
          map_var: 待机地图
          x_var: 待机X
          y_var: 待机Y
          timeout: 30
```

### 7.4 需要逆向/服务支持

| 能力 | 服务 | 状态 |
|------|------|------|
| 找到目标玩家坐标 | TeamService / PlayerRadar | 待确认 |
| 发起玩家交易 | PlayerTradeService | 待逆向 |
| 判断交易窗口打开 | PlayerTradeService | 待逆向 |
| 放入交易物品 | PlayerTradeService | 待逆向 |
| 点击交易确认 | PlayerTradeService | 待逆向 |
| 判断交易完成 | PlayerTradeService | 待逆向 |
| NPC 出售 | TradeService | 已有部分契约 |

### 7.5 第一版安全限制

| 限制 | 原因 |
|------|------|
| 只交易明确 give_list | 防止误交好装备 |
| 只卖明确 sell_list | 防止误卖好装备 |
| 交易超时必须退出 | 防止 A/B 双方互等死锁 |
| 双方都要 watchdog | 防止窗口残留/地图切换卡住 |
| 不允许脚本直接传 item_addr | 防止污染内存契约 |

---

## 8. 需要用户填写的表

### 8.1 职业行为表

| 职业 | 默认脚本 | 是否听队长聊天 | 战斗策略 | 补给策略 |
|------|----------|----------------|----------|----------|
| 队长 |  | 是/否 |  |  |
| 祭祀 |  | 是/否 |  |  |
| 打手 |  | 是/否 |  |  |
| 后勤 |  | 是/否 |  |  |

### 8.2 NPC 表

| NPC 名称 | 地图 | X | Y | 功能 | 菜单动作 |
|----------|------|---|---|------|----------|
| 梁玉 |  |  |  | 买卖 | open_shop |

### 8.3 商品表

| 物品名 | config_id | item_no | 目标数量 | 来源 NPC |
|--------|-----------|---------|----------|----------|
| 红药丸 | 20158 |  | 100 |  |
| 蓝香丸 | 20162 |  | 100 |  |

### 8.4 出售规则

第一版建议只卖明确 sell_list，不做自动垃圾判断。

| 物品名 | 是否出售 | 保留数量 | 备注 |
|--------|----------|----------|------|
| 苹果 | 是 | 0 | 示例 |
| 红药丸 | 否 | 100 | 补给 |
| 蓝香丸 | 否 | 100 | 补给 |
| 回归大梁卷轴 | 否 | 1 | 回城 |

---

## 9. 第一版不做

| 项 | 原因 |
|----|------|
| 任意 Python 代码 | 安全风险、污染架构 |
| 直接 DLL 调用命令 | 破坏分层 |
| 直接读写内存地址 | 破坏契约 |
| 自动判断垃圾装备 | 容易误卖好装备 |
| 复杂拖拽编辑器 | 先做文本/表单规划 |
| 复杂 A* 跑图 | 先用已知点/地图门 |

---

## 10. 第一版验收

| 项 | 标准 |
|----|------|
| 脚本解析 | 能读取 YAML |
| 中文映射 | 中文 UI 命令能转英文 DSL |
| dry-run | 能打印将要执行的 Intent |
| watchdog | 30 秒无动作能 restart_script |
| 禁止跨层 | Script 不 import DLL/RPM/键鼠模块 |
| 聊天协作 | 能解析聊天命令草案并生成 route intent |
