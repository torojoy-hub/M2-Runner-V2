# R-014A — RouteService 最小实测（走到传送门 + 切图）

**Status:** `FAIL_A` — 自动走路 **未接线**；读 scene/坐标 **静态 READY**，本轮 Agent 环境 **OpenProcess err=5** 未跑通实机  
**Date:** 2026-05-26  
**Tool:** `tools/r014a_route_portal_probe.py` → `logs/r014a_route_probe.log`  
**Scope:** 不接 ScriptRuntime / 战斗 FSM / 拾取 / 补给 / YOLO；**不改** DLL 攻击路径

---

## 验收结论

| 验收项 | 结果 |
|--------|------|
| A 点自动移动到传送门 | **未测 / 预期 FAIL** — `M2_CMD_MOVE_TO` → `call_move_to` **stub** |
| 成功切到 B 地图 | **未测** — 依赖 move + PathFind 进门 |
| 日志证明 scene_id 变化 | **有历史 CE 手册证据**；本轮 bot 无 E2E 日志 |
| 失败定位 | **A — move_to 不生效**（代码级确认）；非 B/C/D |

---

## 1. scene_id / map_id 读取方式

| 层级 | 方式 | 状态 |
|------|------|------|
| **scene_id（逻辑）** | 无独立 `map_id` DWORD；用 **scene_id**（表 `ROUTE_SCENE_TABLE.csv`）+ **scene_code**（`snm17` 等） | 表 **READY** |
| **运行时指纹** | `pathfind = [game_m2.exe+0xE3DEB4] → [stage+0xD0]`；读 **`pathfind+0x0A4`**、**`+0x504`** ASCII（`PathfindProbe`） | **PARTIAL**（换图会变；勿跨会话缓存 pathfind 指针） |
| **DLL pipe** | `M2_CMD_READ_FINGERPRINT` → `call_read_fingerprint` 填 `fp_a4` / `fp_504` | **READY**（只读） |
| **映射** | `snm17`→17 大梁城下，`snm16`→16 雲夢湖，`snb28`→28 商店街 | `tools/detect_scene.py` / probe 同款 |

```text
stage     = read_ptr(game_m2.exe + 0x00E3DEB4)
pathfind  = read_ptr(stage + 0xD0)
fp_a4     = ascii(pathfind + 0x0A4, 32)
fp_504    = ascii(pathfind + 0x504, 32)
scene_id  = match fp_* against snmXX table
```

**切图判定（CE 2026-05-24 手册）：** `fp_a4` 活动串 `snm17`↔`snm16` **且** `pathfind` 指针 **整块更换** **且** 显示坐标跳变；`stage` 指针可不变。

---

## 2. 玩家 x / y 读取方式

| 优先级 | 链 / 偏移 | 说明 |
|--------|-----------|------|
| **1（战斗/距离）** | `player_obj + 0x10D88 + 0x50 / +0x54` float | `PlayerReader.read_world_xy()`，`source=player_obj_unit_10d88` |
| **2** | stage → `player_system+0x3C` → `player_obj+0x10A4` 再读上式 | `resolve_player_obj_ptr()` |
| **3（fallback）** | `game_m2.exe + 0x00DED268 / 0x00DED26C` | 显示坐标；与 logic 可能略有差 |

代码：`runner_v2/core/player.py`，`runner_v2/core/offsets.py`（`StaticRVA.PLAYER_WORLD_*_FALLBACK`）。

---

## 3. move_to / pathfind 调用方式

| 路径 | 入口 | 状态 |
|------|------|------|
| **Python** | `ProcessMemory.move_to(x,y,z)` → `M2PipeClient.move_to`（坐标 ×1000 整型发包） | 管道 **READY** |
| **PipeGateway** | `PipeGateway.move_to(x,y,z)` | 同上 |
| **RouteManager** | `RouteManagerShell.tick` → `RouteGateway.go_to` | **`route_execution_wired=False`** 默认只规划不执行 |
| **DLL** | `M2_CMD_MOVE_TO` → `call_move_to` | **STUB** — 仅 `diag_log("MOVE_TO ... (stub)")` |
| **游戏内真函数（未接）** | `TCtCreature::SetPathfindDest` **RVA `0x00672420`** thiscall；门户图 `0x00D97700` 在 `PerformDestMove` 内 | 静态 **READY**；bot **未调用** |

```1438:1440:m2_attack_dll/m2_attack_dll.c
static void call_move_to(float x, float y, float z) {
    diag_log("MOVE_TO x=%.0f y=%.0f z=%.0f (stub)", x, y, z);
}
```

**Pathfind 规划（静态表）：** `ROUTE_EXECUTION_POINTS.csv` / `tools/m2_route_query.py` — 与运行时 `SetPathfindDest` **无关**，仅 CSV 候选点。

---

## 4. 目标坐标（本轮推荐场景）

**边：** 大梁城下 (scene **17**, `snm17`) → 雲夢湖 (scene **16**, `snm16`)  
**来源：** `ROUTE_EXECUTION_POINTS.csv` 行 466，`execution_status=static_walk_point_candidate`

| 字段 | 值 |
|------|-----|
| walk_to_x | **-1666.480** |
| walk_to_y | **3579.071** |
| walk_to_z | **115.363** |
| 门户方向 | east（表内 `world_grid_direction`） |

**CE 手册参考（人工进门）：** 大梁侧约 `(-1922, 2830)` → 雲夢湖约 `(-5888, -4893)`（显示坐标）。

**前置：** 角色当前应在 **scene_id=17**；若在其它图，需改 `--target-x/y` 或换边。

---

## 5. 到达判定

| 机制 | 参数 | 位置 |
|------|------|------|
| **RouteManager** | `RoutePolicy.arrive_radius`（默认 **5.0** 世界单位） | `runner_v2/core/route_manager.py` |
| **R-014A probe** | `--arrive-radius` 默认 **200**（门户静态点较粗） | `tools/r014a_route_portal_probe.py` |
| 判定式 | `hypot(px-x, py-y) <= arrive_radius` | 仅 2D |

**注意：** 到达静态 walk 点 **≠** 已进入 Portal AABB；进门由游戏 PathFind 在 `PerformDestMove` 内检测门户矩形（`0x00D984F0`）。

---

## 6. 传送门触发方式

| 方式 | 说明 |
|------|------|
| **游戏内（证明过的）** | 玩家 **手动** 走到门户邻格 → 客户端 PathFind **`sub_D97700`** 走门户图 → `sub_674D90` 链 → **自动切图** |
| **Bot（未实现）** | 需 `SetPathfindDest` 指向门户附近 + 移动处理器 `*(move_handler+32)==1` 时走门户分支；或模拟左键地面点击 `0x007012E0` case 1 |
| **点击/键盘** | 手册路径：**地面左键** 派发 `0x007012E0` → `0x006534E0` 发包；**无** 独立「按 F 进门」契约 |
| **静态数据** | Portal AABB 文本布局 `0x00D96590`；live dump `0x00D96800(pathfind, filename)` |

---

## 7. 切图后 scene / map 变化日志（期望格式）

**历史 CE（CONTRACT_BOARD / DOC_INDEX，人工）：**

```text
BEFORE: scene_code=snm17  pathfind=0x11C7F902  XY=(-1922, 2830)
AFTER:  scene_code=snm16  pathfind=0x113EAE52  XY=(-5888, -4893)
```

**R-014A probe 应打（实机）：**

```text
[R014A] scene_id=17 (大梁城下) pathfind=0x........ fp_a4='...snm17...'
[R014A] pipe move_to returned True
[R014A] player xy=(...., ....) dist_to_target=...
[R014A] SCENE_CHANGE: 17 -> 16 (雲夢湖)
```

**本轮：** Agent shell `OpenProcess` **err=5**，未生成有效 `logs/r014a_route_probe.log`。

---

## 8. 是否需要点击 / 键盘

| 操作 | R-014A 是否需要 |
|------|-----------------|
| 鼠标左键点地 | **游戏默认** 移动入口；bot 若接 `672420` 可 **不必** 点地 |
| 键盘 | **不需要**（无契约） |
| 手动进门对照实验 | 用户可只点地走到门；与 bot 分离 |

---

## 9. 纯内存 / DLL pipe？

| 能力 | 通道 |
|------|------|
| 读 stage / pathfind / 坐标 | **RPM**（`ProcessMemoryIO`）或 **DLL 只读** fingerprint |
| `move_to` | **仅 DLL pipe** 设计；当前 **stub**，无 RPM 直调 |
| `SetPathfindDest` | 未来应 **主线程/游戏线程队列** 调用（同攻击 timer 风险）；**禁止** 在 pipe worker 裸调 |

**R-014A 最小集：** 读 = RPM 或 pipe 只读均可；走 = **必须** 实现 DLL `call_move_to`（或等价队列调 `0x00672420`）。

---

## 失败树（本轮）

```text
A. move_to 不生效  ← 当前卡死（DLL stub + RouteManager execution_wired=false）
B. 到点但不进门     ← 未到达 A，未验证
C. 进门但 scene 读不到 ← fingerprint 未测
D. 切图后坐标错     ← 未测
```

---

## 实机复现步骤（用户侧）

1. **管理员** PowerShell，`cd` 到 `RUNNER V2`。
2. 游戏进 **大梁城下**，站离传送门可走过去的位置。
3. 查 PID：`Get-Process game_m2`（选 `stage≠0` 的实例，曾用 **19432**）。
4. 只读基线：  
   `python tools/r014a_route_portal_probe.py --pid <PID> --duration 10`
5. 移动测试：  
   `python tools/r014a_route_portal_probe.py --pid <PID> --move --duration 90`
6. 看 `logs/r014a_route_probe.log` 与 DLL diag 是否仅有 `MOVE_TO ... (stub)`。
7. **对照：** 同一位置 **手动点地** 进门 → 再跑步骤 4，应看到 `scene_id` 17→16（证明 **C 可读**，**B/A 分离**）。

---

## 与 RouteService 差距（后续 P0）

1. 实现 `call_move_to` → 队列调用 `0x00672420`（非攻击路径，但需线程安全）。
2. `RouteGateway` 实装 + `route_execution_wired=True`。
3. 到达后可选：检测 `pathfind+0xA4` 变化作为 `on_map_changed`。
4. **不纳入本轮：** ScriptRuntime、补给、拾取、YOLO。

---

## 变更记录

| 日期 | 说明 |
|------|------|
| 2026-05-26 | 初版：九项输出 + probe 工具；验收 FAIL_A；Agent 无进程权限未 live |
