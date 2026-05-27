# 装备前缀 / 词缀系统 — 静态遍历 + IDA 路线（2026-05-24）

**IDA MCP 已连通**（`game_m2.exe`，`127.0.0.1:13337`）。下面 **§4** 含静态扫址 + **§4.5** MCP 反编译结论。`sub_A3D030`（表批量加载）体积极大，Hex-Rays 对该函数整体 decompile 会失败，请用 **§4.2 精确跳转地址** 或按表序号在 `sub_A3D030` 内分段看。

---

## 1. 结论：游戏内「装备前缀」分两层


| 层             | 数据表              | 规模                     | 含义                                                                     |
| ------------- | ---------------- | ---------------------- | ---------------------------------------------------------------------- |
| **套装/系列显示名**  | `itemext1.btb`   | 13 行                   | 如 `神族` 、`鋼骨` 、`鬼冥` 、`詛咒` ；列 3–7 链到 `items.btb` 模板 ID（如 279=神族冠）        |
| **词缀/随机属性条目** | `itemext.btb`    | **1854** 行             | 主键 `prefix_stat_id`（9000 段、25000 段等）；列 8+ 为属性数值（100/200/210… 为属性类型码候选） |
| **运行时实例**     | 背包 `item` 0xA8   | 每装备一条                  | `item+0x58..0x7C` ← 网络包 `+0x108..`（词缀 ID / 数值，见 MEMORY_MAP §13）        |
| **UI 文案**     | `gamestring.btb` | 2074=`前綴`，10239=`鎖定詞綴` | 界面标签，不是具体前缀名                                                           |


**注意**：`itemext1` 里的「神族」是**套装系列名**，与掉落后随机词缀（`itemext` 25000+ 数值行）不是同一张表。

### 1.1 为什么你现在「只看到套装、看不到前缀/词缀」

游戏里这三块 **UI 区域和数据源不同**，CSV 里能搜到的中文短名几乎都在 **套装表**，随机词缀在表里是 **数字 ID + 属性码**，不会另起一行叫「锋利的前缀」：


| 你在游戏里看到的                   | 数据来源                                                       | 静态 CSV 里有没有中文名                                           |
| -------------------------- | ---------------------------------------------------------- | -------------------------------------------------------- |
| **神族 / 鋼骨** 等短名            | `itemext1.btb` → `TEquipHideSuitTable`                     | 有 → `EQUIP_PREFIX_SETS_ITEMEXT1.csv`                     |
| **装备标题第一行**（模板名 + 可能的后缀文案） | `itemext.btb` **子表 6** `TEquipPostfixTable`，`entry+44` 字符串 | 需按 **postfix id** 查表（尚未全量导出）                             |
| **随机词缀（绿/橙属性行）**           | 同上 **Postfix 表** + `item` 上 **最多 3 条** 词缀槽                 | `itemext` 子表 5 行是 **规则/数值**（`stats` 列 100/200…），不是 UI 短名 |


**随机词缀不会出现在 `itemext1` CSV 里**；若装备是白装/仅套装模板、`[item+0x48]==0`，tooltip 的 **「Option」** 区只会显示 gamestring **1749**（无词缀），你也看不到第二条「前缀名」列表。

**IDA 已确认的分工（2026-05-24 MCP）**

- **数值结算** `sub_A45390`：遍历 `item+0x3C` 词缀向量，用 `**sub_5C3380` → Postfix 表** `GetEquipPrefixEntry(0x4B8C10)`，不是 Prefix 表。
- **Prefix 表**（`TIsItemExtInfo+0x14`，`push 5` @ `0x00A3D49A`）：`sub_A40B40` 用 `prefix_entry+0x20` 链到 postfix id，做规则/部位判定。
- **Tooltip 装备窗** `sub_839FC0` @ `0x00839FC0`：
  - 标题：`*(item+8)` → Postfix 表 → 画 `entry+44`（`0x83A5D8`）。
  - 词缀区标题 gamestring **1746** =「Option」；`*(item+0x48)` = 已 roll 条数；循环 `sub_A49590(item+0x3C, slot)`，每条再 `sub_A49810` 取 **postfix id**（节点 `+0x14`）交给 `sub_8395B0` → `sub_836430` 画行。
  - 空槽 / 无词缀：**1749**。
- **详细属性页** `sub_83DC40`：用 `sub_8398D0` 读出 UI 快照里的 **prefix_stat_id**（`this+4`），再 `sub_A40130` 查 Prefix 表 `entry+0x14` 得到部位类型（武器/盾…），与套装条数 `sub_A3FFD0`（gamestring **1757**）分开显示。

---

## 2. 静态表已导出（可全量遍历）


| 文件     | 路径                                                          |
| ------ | ----------------------------------------------------------- |
| 词缀/属性行 | `reverse/evidence/EQUIP_PREFIX_ITEMEXT_COMPACT.csv`（1854 行） |
| 套装前缀名  | `reverse/evidence/EQUIP_PREFIX_SETS_ITEMEXT1.csv`（13 行）     |


源表目录：`D:\M2神甲奇兵\data\table\`


| btb            | rows × cols                                |
| -------------- | ------------------------------------------ |
| `itemext.btb`  | 1854 × 18                                  |
| `itemext1.btb` | 13 × 17                                    |
| `itemext2.btb` | 3 × 13                                     |
| `items.btb`    | 16438 × 132（模板名；与 itemext ID 同号时互为模板/词缀定义） |
| `itemnote.btb` | 15301 × 2（装备说明；含「傳說」「華麗」等描述词，非短前缀表）        |


### 2.1 `itemext.btb` 样本

```text
9000   tier 2,5,1,0,1,1  stats 100|110|120|130|140|200|210|220|200|200
25000  tier 1,5,1,2,1,7  stats 10|20|22|28|35|100
25001  tier 2,4,1,2,2,8  stats 16|22|28|32|0|52
```

- ID 范围约 **9000–69660**；**25000–25999** 约 800 行（高阶词缀带候选）。
- `c001..c007`：品阶/部位/权重类（待 IDA 对照加载函数命名）。
- `c008..c017`：属性类型 + 数值（与 `gamestring` 2072=`部位` 等 UI 可能联动）。

### 2.2 `itemext1.btb`（可见「装备前缀」中文名）


| set_id | display_name | part_ids（items 模板）      |
| ------ | ------------ | ----------------------- |
| 3–7    | 神族           | 279, 1246, 2246, 4248 … |
| 8      | 鋼骨           | 55045–55049             |
| 9      | 神鬼           | 55050–55054             |
| 10     | 鬼冥           | 55055–55059             |
| 11     | 詛咒           | 55030–55034             |
| 12     | 鬼烙           | 55035–55039             |
| 13     | 鬼盜           | 55040–55044             |


---

## 3. 运行时（MEMORY_MAP 已有）

```text
item 实例 stride = 0xA8
item + 08 = template_id (items.btb)
item + 58..7C = 词缀/随机属性（来自网络 +108..+152）

关键函数：
  00A1DA20  登录全量物品 → 填实例
  00A25F00  单件更新 → 0084FC80 入背包向量
  00A46310  按 instance_id (+04) 查找
  itemSys + A4  主背包向量
```

**CE 验证**：拿一件带随机词缀的装备，对比 tooltip 与 `item+58`  dword/word，反查 `itemext.btb` 的 `prefix_stat_id`。

---

## 4. 已从 `game_m2.exe` 静态反查（无需 IDA 也能用）

### 4.1 加载器：`LoadItemExtTable` + `TIsItemExtInfo`


| 字符串 VA       | 含义                                               |
| ------------ | ------------------------------------------------ |
| `0x00FFE208` | `TEquipPrefixTable()` — **装备前缀表**                |
| `0x00FFE1C4` | `TEquipPostfixTable()` — 装备后缀表                   |
| `0x00FFE17C` | `TEquipProbabilityTable()`                       |
| `0x00FFE0A0` | `TEquipHideSuitTable()` — 套装（`itemext1` table 0） |
| `0x00FFE058` | `TEquipHideRefineTable()` — `itemext1` table 1   |
| `0x00FB10DC` | `TIsItemExtInfo()` 单例                            |
| `0x00FB10F0` | `m_pItemExtInfo==0`                              |
| `0x00FFE3B8` | 源文件 `..\TakeThat\TIsItemExtInfo.cpp`             |


`**itemext.btb` 在加载器里的子表序号**（同一文件多表）：


| table # | 类型名                          |
| ------- | ---------------------------- |
| 0       | `TOptionGrowthTable`         |
| 1       | `TOptionRemovalProbTable`    |
| 2       | `TOptionLimitBreakProbTable` |
| 3       | `TOptionExpTable`            |
| 4       | `TOptionCostTable`           |
| **5**   | `**TEquipPrefixTable`**      |
| 6       | `TEquipPostfixTable`         |
| 7       | `TEquipProbabilityTable`     |
| 8       | `TOptionEffectTable`         |
| 9       | `TOptionJobLimitTable`       |
| 10      | `TOptionJobLimitTable`（另一分支） |


`itemext1.btb`：table 0 = `TEquipHideSuitTable`，table 1 = `TEquipHideRefineTable`（神族/鋼骨等 **13 行**）。

`itemext2.btb`：table 0–8 = 符文 `TRunes*` 系列。

### 4.2 代码引用（IDA 已核对）


| 含义                                | VA               | 函数 / 说明                                                                           |
| --------------------------------- | ---------------- | --------------------------------------------------------------------------------- |
| `**LoadItemExtTable`（按子表 id 加载）** | `**0x004B87C0`** | `sub_4B87C0`：`GUtTableLoader`，在 btb 索引里找 `*(node+16)==table_id`，成功则 `vtable+4` 灌表 |
| `**itemext` 全表注册**                | `**0x00A3D030`** | `sub_A3D030`：对 `TIsItemExtInfo` 依次 `push table#` → `LoadItemExtTable`             |
| **加载子表 5 = 前缀**                   | `**0x00A3D49A`** | `push 5` → `call 0x41AE00` → `call 0x4B87C0`；失败串 `0xFFE21C`                       |
| **加载子表 6 = 后缀**                   | `**0x00A3D554`** | `push 6` → 同上；写入 `TIsItemExtInfo+0x18`                                            |
| **前缀表对象写入**                       | —                | 成功时指针在 `**TIsItemExtInfo+0x14`**                                                  |
| `**TIsItemExtInfo` 构造**           | `**0x005E4440`** | `sub_5E4440`：`sub_A3C840`(88B) → `sub_607630("TIsItemExtInfo()")` → `sub_A3D030`  |
| **物品更新写实例**                       | `**0x00A1CAA0`** | `sub_A1CAA0`：`TCtItemSystem::_OnUpdateItemsMsg`，见 §4.5 字段映射                       |
| 字符串 `TEquipPrefixTable()`         | `0x00FFE208`     | 唯一 data xref：`**0x00A3D53A**`（`push` 给 `sub_A43CB0` 日志，不是 `push 5` 本身）            |
| `TEquipHideSuitTable`             | `0x00A3D939`     | 仍在 `sub_A3D030` 内                                                                 |
| Load 失败日志区                        | `0x00A3E1BC`     | `sub_A3D030` 尾部                                                                   |


`0x0041AE00` 仅为 `this+8` 取工厂指针的小 stub，不是表类构造函数。

### 4.3 `itemext.btb` 行筛选（候选「前缀属性行」）

列 `**c004 == 5**` 共 **170 行**（与 `TEquipPrefixTable` 序号一致），已导出：

`reverse/evidence/EQUIP_PREFIX_TABLE5_TEquipPrefix.csv`

ID 段：`9004`… 与 `25015`…`25018`… 及高段 `69658` 等；`c003==1` 占绝大多数行（1840/1854，为启用位）。

**注意**：`c004` 不是 UI 里的「神族」；显示名套装仍在 `**itemext1` + `items.btb` 模板名**。

### 4.4 RTTI（结构体名）


| 符号                                     | VA                          |
| -------------------------------------- | --------------------------- |
| `TEquipPrefixTable@@`                  | `0x011F5108`                |
| `TEquipPrefixTableEntry@@`             | `0x011EE6CC`                |
| `PrefixTable@@` / `PrefixTableEntry@@` | `0x011F510E` / `0x011EE6D2` |


在 IDA **Structures** 搜 `TEquipPrefixTableEntry` 可对上行字段（当前库未自动导入该结构，需从 RTTI / btb 列手工建）。

### 4.5 MCP 反编译要点（2026-05-24）

`**sub_4B87C0` — LoadItemExtTable**

```c
// 简化：遍历 btb 文件节点，匹配 table_id == a3
for (i = first; i && *(i+16) != a3; i = next);
if (i) { vtable[1](this, i); log("LoadTable", "%s %d ok.", path, a3); return 1; }
```

`**sub_5E4440` → `sub_A3D030**`

- 全局 `TCtCommonData`（或同类）在 `**this+767*4**` 挂 `TIsItemExtInfo*`。
- `sub_A3D030` 内对 `**itemext.btb**` 连续 `sub_4B87C0(holder, "..\\data\\table\\itemext.btb", N)`，`N=5` 即前缀表。

`**sub_A1CAA0` — 运行时 `item+0x58` 来源（更新包路径）**


| 实例 `item+`    | 网络项 `net+`（`sub_A27C20` 返回值）        |
| ------------- | ----------------------------------- |
| `0x58` (88)   | `+0x48` (72) — **词缀/随机属性 dword #1** |
| `0x5C`        | `+0x4C`                             |
| `0x60`        | `+0x50`                             |
| `0x64`        | `+0x54`                             |
| `0x68`        | `+0x58` (byte)                      |
| `0x6C`–`0x7A` | `+0x5C`–`+0x74` (words)             |


`sub_A372D0` 对迭代子节点做 `**ptr+8`**，与 MEMORY_MAP 里「登录全量包 +108」可能是**另一条报文布局**；CE 请以 `**_OnUpdateItemsMsg` 路径** 先验证 `item+58`。

**查表（已命名）**


| 函数                        | VA                    | 作用                                                                  |
| ------------------------- | --------------------- | ------------------------------------------------------------------- |
| `**GetEquipPrefixEntry`** | `**0x004B8C10**`      | `sub_4B8C10(table, prefix_stat_id)` → `TEquipPrefixTableEntry*` 或 0 |
| 表对象                       | `TIsItemExtInfo+0x14` | `sub_A3EA30` 构造，`vftable` @ `0x00FFE464`                            |
| 加载行                       | `0x004B89B0`          | `GUtTableLoader::LoadTable` → `0x00978740` 填 entry                  |
| 按 id 算属性%                 | `**0x00A3FB20**`      | `sub_A3FB20(table*, &prefix_id, &tier_idx, base_val)`               |
| 读整型属性                     | `**0x00A3FCF0**`      | `sub_A3FCF0(table*, &prefix_id, &tier_idx)`                         |


**运行时词缀向量（与 `item+0x58` 单字段并存）**


| `item+`     | 含义                                                                                   |
| ----------- | ------------------------------------------------------------------------------------ |
| `0x3C`（=60） | 词缀 `vector` 容器；`sub_A49590(container, i)` → 槽 `i` 的 **prefix_stat_id**（节点 `+4`）      |
| `0x48`      | **已 roll 词缀条数**（byte）；`0` 则 Option 区走「无词缀」                                           |
| `0x58`      | 网络同步 dword（`sub_A1CAA0` ← `net+0x48`）；可能与首槽或旧字段重叠，**CE 以 `+0x48` 条数 + `+0x3C` 向量为准** |


向量节点（`sub_667260` 后 `base+8`）：


| 节点+         | 读取函数         | 用途                                                       |
| ----------- | ------------ | -------------------------------------------------------- |
| `+4`        | `sub_A49590` | prefix / 规则表主键                                           |
| `+8`        | `sub_A49610` | tier 档                                                   |
| `+0x14`（20） | `sub_A49810` | **postfix_stat_id**（tooltip `sub_8392A0` 用 `5C3380` 查显示） |
| `+0x11`（17） | `sub_A49790` | 标志字节                                                     |


**查表（更正：结算与 tooltip 行多用 Postfix）**


| 函数                          | VA                          | 作用                                                                           |
| --------------------------- | --------------------------- | ---------------------------------------------------------------------------- |
| `GetEquipPrefixEntry`       | `0x004B8C10`                | `(GUtTableLoader*, id)` → entry*                                             |
| `sub_5C3380`                | —                           | `CommonData+0x404` → **Postfix** 表 loader                                    |
| `sub_5C3660`                | —                           | `CommonData+0xBFC` → `**TIsItemExtInfo*`**（其 `+0x14` Prefix、`+0x18` Postfix） |
| `sub_A3FB20` / `sub_A3FCF0` | `0x00A3FB20` / `0x00A3FCF0` | 对 **Postfix** entry 按 tier 算 % / 整型                                          |


`**TEquipPrefixTableEntry`（52B，`0x009785E0` 构造）**


| 偏移               | 来源        | 含义                                         |
| ---------------- | --------- | ------------------------------------------ |
| `+0x04`          | btb 列 0   | `**prefix_stat_id`**（map 主键）               |
| `+0x14`..`+0x28` | btb 列 2–7 | 6×int，对应 CSV `c001`..`c006`                |
| `+0x30`          | btb 列 8+  | `**tier 档位数**`（`sub_A3FB20` 用作上限）          |
| `+0x38`..`+0x4B` | 后续列       | 各档 **百分比×100**（伤害公式 `/100.0`）              |
| `+0x4C` 起        | 溢出档       | `tier_idx > +0x30` 时用 `+0x38+4*(idx-1-档位)` |


**tooltip 主路径**：`0x00839FC0` / `0x008392A0` / `0x0083DC40`（见 §1.1）；旧笔记 `0x00618560`+`gamestring` 不是装备 Option 三行词缀的主渲染链。

---

## 5. IDA Pro 遍历步骤（MCP 已可用）

### 5.1 一键起点（建议顺序）

```text
1. G  -> 0x00A3D49A   # push 5 / TEquipPrefixTable 加载
2. decompile 0x004B87C0
3. decompile 0x005E4440  # TIsItemExtInfo 构造
4. decompile 0x00A1CAA0  # item+58 网络映射（更新包）
5. 在 TIsItemExtInfo+14 表对象上 get_xrefs_to → 找 GetPrefixEntry
6. list_strings_filter "EquipPrefix"
```

### 5.2 找「前缀中文名」

- **套装系列名**：静态读 `EQUIP_PREFIX_SETS_ITEMEXT1.csv`（神族/鋼骨…）。  
- **随机前缀短名**：在 `TEquipPrefixTable` 查表函数里跟 **gamestring ID** 或第二列名称指针；可对 `PrefixTableEntry` 结构逐字段看。  
- **UI 标签**：`gamestring` 2074=`前綴`，10239=`鎖定詞綴`。

### 5.3 遍历输出物

1. `EQUIP_PREFIX_TABLE5_TEquipPrefix.csv` — 170 条 `TEquipPrefixTable` 行
2. `EQUIP_PREFIX_ITEMEXT_COMPACT.csv` — 全表 1854 行
3. CE：带词缀装备 → `item+58` 反查 `prefix_stat_id`

---

## 6. 与 Runner 的关系

- 当前 Bot **未** 读装备词缀；补给/交易只用 `template_id`（`item+08`）。  
- 若要做「按前缀筛选装备」，需完成 §4 + CE 对照后再写合同（读 `item+58` + 查 `itemext`）。

---

## 7. CE 验证步骤（推荐）

### 7.1 先确认这件装备有没有 roll 词缀

1. 找 **掉落橙/紫装或强化过** 的装备（白装/纯套装模板通常 `affix_count=0`）。
2. `item` = `背包容器.begin + slot×0xA8`（见 `MEMORY_MAP` §13）。
3. 读 `**[item+0x48]`**（byte）：
  - `0` → 游戏 Option 区会显示「无词缀」（1749），**不是** CSV 没数据。  
  - `1..3` → 继续 7.2。
4. 游戏里打开 tooltip，应能看到 **「Option」** 标题（gamestring 1746）下的 1–3 行；若没有，先换一件再测。

### 7.2 遍历三个词缀槽

对 `i = 0 .. [item+0x48]-1`：

1. `prefix_id` = 调用逻辑等价于 `sub_A49590(item+0x3C, i)` → 实为读 **向量第 i 项 `+4`**（可用 CE 结构体遍历 `item+0x3C` 指向的 vector）。
2. `postfix_id` = 同节点 `**+0x14**`（`sub_A49810`）。
3. 在 `EQUIP_PREFIX_TABLE5_TEquipPrefix.csv` 用 `**prefix_id**` 对 `stats` 列（100/200/210…）。
4. **UI 文案**需对 **postfix 表**（子表 6，运行时 `CommonData+0x404`），不是 itemext1 套装 CSV。

### 7.3 套装名 vs 词缀（避免误判）


| 现象                              | 解释                                                |
| ------------------------------- | ------------------------------------------------- |
| CSV/文档只有「神族」                    | 来自 `EQUIP_PREFIX_SETS_ITEMEXT1.csv`，**不是**随机词缀名   |
| CE 看到 `item+58` 有数但 `item+48=0` | 可能只有模板后缀/网络字段，**没有** Option 三槽                    |
| 游戏里有绿字属性                        | 看 Option 区 + `postfix_id`；属性类型码在 prefix 行 `stats` |


### 7.4 表指针（可选）

`TIsItemExtInfo`：`[[[game_m2.exe+0xE3DEB4]+0x48 模块基址按你 CE 模块]+0xBFC]` → `+0x14` Prefix、`+0x18` Postfix loader。

## 8. 下一步

1. **套装中文名**：`EQUIP_PREFIX_SETS_ITEMEXT1.csv`（你已能看到的那层）。
2. **导出 Postfix 子表 6** → 才能把 `postfix_id` / `entry+44` 与游戏绿字一行对应。
3. **Bot 合同**：若按词缀筛选，读 `item+0x48` + 向量 `+0x3C`，用 `5C3380`+`4B8C10`+`A3FB20`；**勿**只用 `item+0x08` 模板 id 或 itemext1 套装名。

