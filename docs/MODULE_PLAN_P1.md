# P1 模块计划 — 12 模块地图

依据：`AI_WORKFLOW.md`、`CONTRACT_BOARD.md`、`AUTO_REVERSE_REPORT_20260524.md`、`MEMORY_BASELINE_REBUILD.md`

## 硬约束

- 每次开发前先读取：`AI_WORKFLOW.md` + `CONTRACT_BOARD.md`
- 每次模块修改后必须更新：`CONTRACT_BOARD.md` 的 Dev Status/Files/Test Result/Blocker，并追加 Change Log
- Reverse Status 不是 `READY` 的契约禁止接入实现；只允许接口/stub
- 不改 `app.py` 主循环
- 不以旧 `runner_v2/combat.py` 为架构真源
- 攻击：`AttackCall.CORE_RVA`（`0x006538B0` thiscall，ECX=action）
- 用药：仅 `instance_id` 调用；`config_id` 仅筛选

## 12 模块 ↔ 代码路径

| # | 模块 | 路径 | 状态 |
|---|------|------|------|
| 1 | 项目拆模块 | `runner_v2/core/` 包 + `contracts/` | 本轮 |
| 2 | 进程绑定/配置/日志 | `core/session.py` | 本轮 |
| 3 | stage/player/inventory 读取 | `core/stage.py` `player.py` `inventory.py` | 本轮 |
| 4 | 背包物品筛选 | `core/item_filter.py` | 本轮 |
| 5 | 怪物扫描框架 | `core/monsters.py` | DEV_STUB（NEED_RT） |
| 6 | 最近怪选择策略 | `core/targeting.py` | DEV_DONE |
| 7 | 战斗状态机外壳 | `core/combat_fsm.py` | DEV_DONE（攻击待 READY） |
| 8 | PotionManager 外壳 | `core/potion_manager.py` | DEV_DONE（用药待 READY） |
| 9 | TradeManager 外壳 | `core/trade_manager.py` | DEV_DONE（买/开店待 READY） |
| 10 | RouteManager 外壳 | `core/route_manager.py` | DEV_STUB（RouteApi TODO） |
| 11 | RoleStrategy 外壳 | `core/role_strategy.py` | DEV_STUB（职业识别 TODO） |
| 12 | TeamManager 外壳 | `core/team_manager.py` | DEV_STUB（队员扫描 NEED_RT） |

共享：`core/offsets.py`、`core/memory_io.py`、`core/contracts/types.py`

## 迭代规则

每次只充实**一个**模块的实现体；其余保持 Protocol + 空壳 `tick()`。

## 测试

```bash
cd "RUNNER V2"
python -m tools.smoke_core_modules
```
