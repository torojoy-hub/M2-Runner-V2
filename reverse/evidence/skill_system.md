# Skill System — Static + Runtime Evidence (B-line)

Date: 2026-05-24  
Scope: read-only reverse. Sources: `SKILL_*.csv`, `JOB_SKILL_*.csv`, `MEMORY_MAP.md`, `CONTRACT_BOARD.md`, CE session PID 18820 (Hotkey/Skill cast).

---

## 1. 遍历「所有职业技能」

### 1.1 全游戏技能（6051 行）

| 文件 | 行数 | 用途 |
|------|------|------|
| `SKILL_TABLE_RAW.csv` | 6051 × 65 | 全列 `skill.btb` |
| `SKILL_TABLE_COMPACT.csv` | 6051 | `skill_id`, `name`, `icon`, `c003`…`c064` |
| `SKILL_NAME_GROUPS.csv` | 2393 | 同名/同图标聚合（多等级 ID 段） |

生成：`tools/m2_skill_table_dump.py`（读 `skill.btb`）。

### 1.2 职业技能树（579 行）

| 文件 | 含义 |
|------|------|
| `JOB_SKILL_TABLE_COMPACT.csv` | 每行 = 一条职业树节点 |
| `job_or_class_c003` | 职业/分支 ID（例：10=战士系、12=…） |
| `category_c004` | 树分类（5=被动系、10=主动、11=制作…） |
| `raw_tail_c025_to_c209` | 该节点下各**等级**对应的 `skill_id` 列表 + 需求等级数字段 |

示例（`jobskill_id=2`，緊急包紮）：

```text
job_or_class_c003 = 3
raw_tail 内含: 1006|1007|1008|1009|1010| … | 8|14|18|32|45|65535|…
```

- 前半段 `1006…` = 可学/可升级的 **skill.btb ID**
- 后半段 `8|14|18|…` = 等级需求候选（待逐职业确认列位）

按职业过滤：

```text
grep / filter JOB_SKILL_TABLE_COMPACT where job_or_class_c003 == <你的职业ID>
```

### 1.3 当前角色「已学技能」列表

| 项 | 状态 |
|----|------|
| 静态全表 | **DONE** |
| 运行时容器 | **NOT_READY** |

文档称 `skill_system = [stage + 0x68]`（`TCtSkillSystem`），但 CE 已证明 **同一偏移也是 Hotkey `proxy`**（`0x00C65010` 的 ECX）。  
已学技能向量/映射的布局尚未钉死；建议：

1. DLL/CE dump `[stage+0x68]` 对象头 0x200 字节  
2. 在进程内存搜 `SKILL_TABLE_COMPACT` 里已知 ID（如 F4 攻击链解析出的 config id）  
3. 学/忘一门技能前后 diff

---

## 2. 技能 ID

| 层级 | ID 来源 | 说明 |
|------|---------|------|
| 配置表 | `skill.btb` **c000** → `skill_id` | 稳定；每等级一行（如 1041–1050 均为「亂打」） |
| 职业树 | `jobskill.btb` **c000** | 树节点 ID；`raw_tail` 链到具体 `skill_id` |
| 快捷栏 | `720070` 槽 `record+28` 等 | **不是**直接 skill_id；经 `C65010(page,idx)` 解析 |
| 施放链 | `6F0660(slot,mode)` | **候选** resolved skill/config id |
| 战斗核心 | `6538B0` **arg2** | `skill_id` 或 `0`（用当前普攻/默认动作） |

已验证热键映射（会话 18820，**槽位**比 page/idx 更可靠）：

| 键 | slot_index | C65010(page, idx) | 行为 |
|----|------------|-------------------|------|
| F1 | 0 | (2, 1) | 緊急包紮，HP +20 |
| F2 | 1 | (2, 1) | 蓝药（与 F1 同 page/idx） |
| F3 | 2 | (26, 10) | 自 Buff，耗蓝 |
| F4 | 3 | (25, 8) | 攻击，MP 371→345（约 26） |

---

## 3. 技能冷却

| 来源 | 状态 |
|------|------|
| 运行时 CD 表 / 剩余秒数 | **NOT_READY** |
| 静态表列 | 未命名；`c006`–`c015` / `tail_*` 仅为候选 |
| IDA | `sub_6F0740(slot, mode)` → **gating/cost/cooldown candidate**（未做 CE 前后对比） |

建议 CE 流程：

1. BP `0x00A210B0` 或 `0x00C65010`，对同一技能连按两次  
2. 第二次前 UI 灰显时，扫 `proxy` / `action=[stage+0x38]` / `player_obj` 附近 float/dword 递减字段  
3. 对照 `6F0740` 返回值与 UI CD 秒数  

`SkillApi` 合同：`READY_RT_CAST`（能放、能扣蓝），**不含** CD 表。

---

## 4. 技能可用状态

分三层：

| 层 | 机制 | 证据 |
|----|------|------|
| 资源/条件 | `sub_66A450` | MP/HP/EP/豆子不足、物品不足、武器类型、No data |
| 快捷栏记录 type | `C65010` 内 `type = *(cfg+0x28)` | type∈{1,12,13,14} → 走 `6538B0`；否则 `66A450` + `654A70` |
| UI 灰显 / CD | 内存字段 | **NOT_READY** |

`6F0740` / `6F0820` 可能合并「能否施放 + 消耗 + CD」；需对 F3（自 Buff）/ F4（攻）/ 缺蓝 三态各打一次。

---

## 5. 技能释放函数与参数

### 5.1 推荐 Bot 路径（已 CE）

```text
0x00720070(stage_ui, slot_index)     ; slot_index 0..11 对应 F1..F12 等
  slot type 2 → 0x00C65010(proxy, page, idx)   ; proxy = [stage+0x68]
  slot type 3 → 0x00A210B0(mode, page_or_slot, skill_or_config_id)
```

`C65010`：**thiscall**，`ECX=proxy`，`arg1=page_code`（非 0），`arg2=slot_index`（非 0，非简单 0..9）。

### 5.2 技能/快捷 UI 分发

```text
0x00A210B0(mode, bar_slot_code, shortcut_item_id)   ; stdcall
  mode: 0=人形, 1=神甲/机器人；须 == sub_620080(player)
  bar_slot_code: 快捷栏编码（<100 / 100..199 / >=200 分段）
  shortcut_item_id: UI 记录内 id，须与槽位解析一致
```

内部分支（`MEMORY_MAP`）：

```text
若解析目标 type ∈ {1, 12, 13, 14}:
  0x006538B0(action, player_id, resolved_id, 0)
else:
  0x00654A70(player + 0x10D88, resolved_id)
```

### 5.3 战斗 Action 核心（普攻 / 对目标技能）

```text
0x006538B0(action, target_id, skill_id, flag)   ; thiscall, ECX = [stage+0x38]
  target_id: 对象 ID（自施时可为 player_id）
  skill_id:  具体技能 ID，或 0 = 当前默认攻击
  flag:      通常为 0
```

**禁止**把 `0x00692F50` 当 `stdcall(target, skill, flag)`；其为 thiscall 包装，内部仍进 `6538B0`。

### 5.4 非自目标 / 组件路径

```text
0x00654A70(action, actor_component, skill_id)
  actor_component 例: player + 0x10D88
```

### 5.5 编码拆槽（快捷配置）

```text
0x006F1070(encoded, &low, &mid, &high)
  high = encoded / 1000
  mid  = (encoded - 1000*high) / 100
  low  = encoded % 100
0x006F0660(slot, mode) → id 候选
0x006F0820(slot, mode) → detail 候选
0x006F0740(slot, mode) → gating/CD 候选
```

---

## 6. 目标型 / 自身型 / 范围型

### 6.1 运行时 dispatch（已确认）

| 类型 | 典型路径 | 参数特征 |
|------|----------|----------|
| **自身/对己** | 记录 type ∈ {1,12,13,14} → `6538B0(action, **player_id**, skill_id, 0)` | `target_id` = 玩家 ID；F1 包扎、F3 Buff 走 `720070`→`C65010` |
| **单体目标** | `6538B0(action, **monster/player target_id**, skill_id, 0)` | F4 攻击；`61A3D0(target_id)` 解析目标 |
| **非自目标组件** | `654A70(player+0x10D88, skill_id)` | 不经 `6538B0` 的 target 参数 |
| **范围/AOE** | — | **NOT_READY**：未见单独 `area_radius` 形参；可能藏在 skill 配置 + 发包 `4FBC20` 内 |

### 6.2 静态表候选列（未终审）

对比 `SKILL_TABLE_COMPACT` 样本：

| skill_id | 名 | c003 | c004 | c005 | c006 | c007 | c008 | c009 | c010 | 推测 |
|----------|-----|------|------|------|------|------|------|------|------|------|
| 1006 | 緊急包紮 | 0 | 0 | 1 | 0 | 0 | 1 | 1 | 0 | 自身/治疗 |
| 1041 | 亂打 | 0 | 0 | 1 | 2 | 2 | 1 | 1 | 1 | 对敌主动 |
| 1091 | 冥想 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 0 | 自身 Buff |
| 1101 | 祝禱 | 1 | 0 | 2 | 0 | 0 | 0 | 1 | 1 | 可能对友/不同子类 |

**结论**：目标/范围/自身 **不能** 仅靠静态列写死；必须用 CE 对三类技能各抓一次 `A210B0` / `6538B0` / `654A70` 命中栈。

### 6.3 Bot 实用规则（当前）

```text
补给、包扎、自 Buff → HotkeyApi / 720070 + C65010（已 READY_RT）
对怪攻击           → 同上或 CombatApi 6538B0(target_id, skill_id)
范围技能           → 待补：先 CE 证明再写 SkillApi.cast_aoe
勿用 A210B0 传背包格 index
```

---

## 7. 合同与缺口对照

| 能力 | CONTRACT_BOARD | 本文件 |
|------|----------------|--------|
| 施放链 + 耗蓝 | `SkillApi` **READY_RT_CAST** | §5、F3/F4 表 |
| 全职业技能静态遍历 | 隐含 READY（表齐全） | §1 |
| CD / 可用位 / 已学列表 | §1.5 gaps | §3–4、§1.3 |
| 目标/范围分型 | gaps | §6 |

---

## 8. 建议下一轮 CE（按优先级）

1. **三类技能各按一次**：自身 Buff（F3）、单体（F4）、范围（需你指定栏位）→ 记录是否进入 `6538B0` vs `654A70`，`arg1` 目标 ID。  
2. **连按 CD**：同一技能两次，扫递减字段 + `6F0740`。  
3. **dump `[stage+0x68]`** 并搜已知 `skill_id`。  
4. 可选：BP `0x006F0660` / `0x006F0740`，对照 `SKILL_TABLE_COMPACT` 的 `skill_id`。

---

*No game code modified. Align with `CONTRACT_BOARD.md` SkillApi / HotkeyApi sections.*
