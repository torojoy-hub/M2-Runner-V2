# RUNNER V2 文档导航

更新时间：2026-05-23

这份文件是开发和逆向协作的总入口。查资料先看这里，再跳到对应 CSV / MD / 工具脚本。

## 架构说明 · 纯内存

本版本为**纯内存挂机**，不依赖 YOLO、VU、ultralytics、vux64.dll。

### 能力矩阵

| 功能 | 实现方式 | 说明 |
| --- | --- | --- |
| 扫怪 | 内存怪物树扫描 | Libmem / DLL pipe |
| 攻击 | DLL 远程调用 | 0x00292F50 |
| 拾取 | DLL pipe | 物品白名单/黑名单过滤 |
| 用药 | DLL pipe | HP/MP 阈值自动使用 |
| 答题 | DLL Hook | Hook 007498F0，直接读取算式 |
| 移动 | DLL pipe / Libmem | move_to(x,y,z) |
| 交易 | DLL pipe / Libmem | SellItem, NPC交互 |

### 废弃文件

以下文件已标记为 **DEPRECATED**，计划删除：

- `runner_v2/vision.py` — YOLO 视觉辨识（已废弃）
- `runner_v2/vu.py` — VU 模拟框架（已废弃）
- `runner_v2/auto_answer.py` — OCR 答题（已被 DLL Hook 取代）

### PotionManager 独立线程

`PotionManager` 在独立后台线程运行，与战斗、答题、补给状态机解耦：
- 不依赖 CoreCombat 主循环；独立线程 + PipeWriter
- 仅依赖 `ProcessMemory` + 配置

### 路线图

静态表已就绪：
- `ROUTE_GRAPH_SEED.csv` — 图节点和边
- `ROUTE_FROM_START.csv` — 大梁出发可达目标
- `ROUTE_SCENE_TABLE.csv` — 地图 ID / 坐标
- `ROUTE_EXECUTION_EDGE_CANDIDATES.csv` — 地图门执行候选

**Portal 绑定为跑图阻塞项**（见下文"当前最重要结论"）。

## 先看什么

| 需求 | 直接看 | 用途 |
| --- | --- | --- |
| Cursor / VS Code 逆向 MCP | `.cursor/mcp.json` + `AI_WORKFLOW.md` §12 | IDA Pro MCP + Cheat Engine MCP（与 Roo `mcp_settings.json` 同源） |
| 当前所有关键内存地址 / 函数 | `MEMORY_MAP.md` | 主知识库，保留证据和逆向细节 |
| 地图 A 到 E 路线规划 | `ROUTE_GRAPH_SEED.csv` | 图节点和边，用来 BFS / A* |
| 从大梁出发能到哪些地图 | `ROUTE_FROM_START.csv` | 已算好的大梁出发目标路径 |
| 地图门执行候选 | `ROUTE_EXECUTION_EDGE_CANDIDATES.csv` | from/to scene、slot、grid、anchor，等绑定 Portal |
| 地图门执行候选 V2 | `ROUTE_EXECUTION_EDGE_CANDIDATES_V2.csv` | 增加 STG 静态分区绑定和方向 |
| 地图门候选走点 | `ROUTE_EXECUTION_POINTS.csv` | 给每条边生成 `walk_to_x/y/z` 静态候选点 |
| 地图 STG 分区 | `ROUTE_SCENE_STG_TABLE.csv` | 解析 scene/*.stg 的静态分区矩形 |
| 地图区域静态绑定 | `ROUTE_SCENE_AREA_STATIC_BINDINGS.csv` | area anchor -> STG rect |
| 地图名 / scene_id / 坐标 | `ROUTE_SCENE_TABLE.csv` | 查地图 ID、资源名、世界格、本地锚点 |
| 传送节点 | `ROUTE_TRANSFER_TABLE.csv` | `transfer.btb` 解出的传送节点 |
| 怪物主动 / 被动 | `MONSTER_MAP_AGGRESSIVE_TABLE.csv` | 地图怪物 + AI mode |
| 物品 ID | `ITEM_ID_TABLE.csv` | 全物品模板 ID |
| NPC / 店铺 | `NPC_LOCAL_TABLE.csv` | 全 localnpc 坐标 + globalnpc 名称 |
| 大梁店铺摘要 | `NPC_SHOP_TABLES.md` | 大梁商店街店铺 / 修理 NPC 坐标 |
| 技能 ID | `SKILL_TABLE_COMPACT.csv` | 全技能 ID、名称、图标、候选消耗字段 |
| 技能按名字聚合 | `SKILL_NAME_GROUPS.csv` | 同名技能等级 / ID 范围 |
| 职业技能表 | `JOB_SKILL_TABLE_COMPACT.csv` | `jobskill.btb` 精简索引 |

## 当前最重要结论

### 路线 / 地图门

```text
stage = [game_m2.exe + 0x00E3DEB4]
pathfind = [stage + 0xD0]
PathFind dump function = 0x00D96800(thiscall)
ECX = pathfind
arg1 = filename char*
```

大梁到云梦湖：

```text
大梁城下: scene_id=17, scene_code=snm17, slot=1, grid=(8,11), anchor=(-5596,5585,4000,4000)
雲夢湖:   scene_id=16, scene_code=snm16, slot=2, grid=(9,11), anchor=(-6046,-2161,3870,3880)
edge_kind=world_grid_adjacent
```

现在路线图谱已经能算路径；每条边要真正执行，还需要绑定实时 PathFind `Portal=` 矩形。

### 技能

```text
skill.btb = 6051 rows x 65 columns
jobskill.btb = 579 rows x 210 columns
stage + 0x68 = TCtSkillSystem
```

已确认：

```text
skill.btb c000 = skill_id
skill.btb c001 = skill name
skill.btb c002 = icon/resource
```

当前人物已学技能还要继续拆 `TCtSkillSystem` 运行时容器。

### 怪物主动 / 被动

```text
monster obj + 0x0F0 = monster template/species id
GlobalMonster cell27 != 0 => aggressive/special
GlobalMonster cell27 == 0 => passive
```

已生成每地图怪物候选表：

```text
MONSTER_MAP_AGGRESSIVE_TABLE.csv
```

### 物品 / 背包

```text
item instance stride = 0xA8
item + 0x08 = template/config id
WORD[item + 0x12] = stack count
```

已确认补给物品：

```text
红药丸 / 紅藥丸 = 20158 / 0x4EBE
蓝香丸 / 藍香丸 = 20162 / 0x4EC2
回归大梁卷轴 / 回歸大梁捲軸 = 21481 / 0x53E9
```

## 生成脚本

| 脚本 | 输出 | 说明 |
| --- | --- | --- |
| `tools/m2_route_graph_dump.py` | `ROUTE_*.csv/md` | 解析 `scenefn.btb`、`transfer.btb`，生成路线图谱 |
| `tools/m2_route_query.py` | 控制台路线步骤 | 按地图名查询 A -> E 路线 |
| `tools/m2_scene_stg_dump.py` | `ROUTE_SCENE_STG_TABLE.csv/md` | 批量解析 scene `.stg` 静态分区 |
| `tools/m2_static_area_binding.py` | `ROUTE_SCENE_AREA_STATIC_BINDINGS.csv/md` | 把 scene area 绑定到 STG 分区矩形 |
| `tools/m2_route_execution_points.py` | `ROUTE_EXECUTION_POINTS.csv/md` | 从 STG 边界推导每条边的候选走门点 |
| `tools/m2_dump_pathfind_portals.py` | `logs/pathfind/*_pathfind_portals.txt` | 调用游戏 PathFind dump 函数，导出 Portal |
| `tools/m2_skill_table_dump.py` | `SKILL_*.csv/md`、`JOB_SKILL_*.csv` | 解析技能表 |
| `tools/m2_npc_shop_dump.py` | `NPC_*.csv/md` | 解析 NPC、商店、修理静态表 |
| `tools/m2_memory_scanner.py` | 控制台扫描输出 | 旧版综合内存扫描工具 |
| `tools/memory_probe.py` | `logs/memory_probe/*.json` | 只读快照 / diff 工具 |

## 文件分组

### 主文档

```text
DOC_INDEX.md
MEMORY_MAP.md
SKILL_TABLES.md
ROUTE_GRAPH_SEED.md
ROUTE_FROM_START.md
ROUTE_EXECUTION_EDGE_CANDIDATES.md
MONSTER_MAP_AGGRESSIVE_TABLE.md
ITEM_ID_TABLE.md
```

### 路线 / 地图

```text
ROUTE_SCENE_TABLE.csv
ROUTE_TRANSFER_TABLE.csv
ROUTE_GRAPH_SEED.csv
ROUTE_FROM_START.csv
ROUTE_EXECUTION_EDGE_CANDIDATES.csv
```

### 技能

```text
SKILL_TABLE_RAW.csv
SKILL_TABLE_COMPACT.csv
SKILL_NAME_GROUPS.csv
SKILL_NAME_GROUPS.md
JOB_SKILL_TABLE_RAW.csv
JOB_SKILL_TABLE_COMPACT.csv
SKILL_TABLES.md
```

### 怪物

```text
MONSTER_MAP_AGGRESSIVE_TABLE.csv
MONSTER_MAP_AGGRESSIVE_TABLE.md
```

### 物品

```text
ITEM_ID_TABLE.csv
ITEM_ID_TABLE.md
```

## 下一步队列

| 优先级 | 任务 | 产物 |
| --- | --- | --- |
| P0 | DLL pipe 增加 `dump_pathfind_portals` | 每张地图 Portal 矩形 |
| P0 | 绑定 `ROUTE_EXECUTION_EDGE_CANDIDATES.csv` 到 Portal | 可执行地图门路线 |
| P0 | Codex 侧维护地图图谱和路线查询 | `tools/m2_route_query.py` / `ROUTE_*.csv` |
| P1 | DLL dump `stage+0x68` 技能系统对象 | 当前人物已学技能列表 |
| P1 | 给技能表继续命名 c003-c064 | 可判断技能消耗、类型、CD |
| P1 | localmonster 行结构命名 | 刷点坐标 / 密度 / 避战 |
## Latest Reverse Additions

```text
Auto sell / NPC trade:
MEMORY_MAP.md#npc-trade--auto-sell

Confirmed:
- stage + 0x6C = TCtTradeSystem*
- 0x00C78D60 = TCtTradeSystem::SellItem(this, item_instance_addr, count)
- TTdMsgSellItem msg id = 0x330E
- TTdMsgRequestNpcTrade msg id = 0x3308
```

```text
Current dev blockers:
MEMORY_MAP.md#dev-blockers--2026-05-23

Implementation note:
   Dev side is Libmem-first. Use these findings as Libmem remote read/write/execute contracts; DLL pipe is only one transport.

1. Quiz not triggering:
   verify current-pid DLL hook install for 0x007498F0; add fallback when hook capture is not fresh.

2. Auto potion:
   use 0x006538B0 action item path by config id; player_id = [[game_m2.exe+0x00E438DC]+0xA4], not [base+0x00E438DC+0xA4].

3. Auto sell:
   fix inventory scan count to WORD[item+0x12], preserve vector slot_index, and sell with count >= 1.
```
