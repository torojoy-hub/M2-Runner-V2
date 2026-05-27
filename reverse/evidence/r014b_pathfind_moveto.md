# R-014B — PathFind / MoveTo 真实调用定位

**Status:** `READY_RT` — **P0 寻路链 CE 第 3 轮 PASS**（`672420`/`743F0`/`701140`）；**P4 DLL move_to 实机** 仍由实现方验收  
**Date:** 2026-05-26

---

## 人话结论

| 问题 | 答案 |
|------|------|
| 真移动函数是哪个？ | **点地/寻路目标**：**`SetPathfindDest`** @ **`+0x00672420`**（与左键点地同路） |
| WASD 走路？ | **也走寻路执行** — 按住 W 时 **`PerformDestMove`（玩家 unit）有命中**；`672420` 全局断点含大量 **NPC**，须 **`ECX==player+0x10D88`** 过滤 |
| Bot 优先接哪条？ | **优先 `672420`**（到固定坐标）；**不要** 用模拟 WASD 当 Route READY |
| 和点地一样吗？ | **是** — 左键点地 `sub_701140` 里 `sub_672420(..., mode=0)` |
| `this` 是谁？ | **`player_obj + 0x10D88`**（与读坐标用的 Actor Unit 同一块） |
| 必须主线程吗？ | **是** — 已走现有 **`M2_CMD_MOVE_TO` → TimerProc**（与拾取/喝药同队列） |
| 能用鼠标模拟当 READY 吗？ | **不能** — 验收必须 DLL 调 `672420` |

---

## 补充：WASD vs 点地（用户确认游戏里两种都能走）

游戏里至少 **两种** 移动方式，**不要混成一种**：

| 方式 | 玩家操作 | 推测底层（IDA 字符串/符号，待 CE） | Bot 建议 |
|------|----------|-----------------------------------|----------|
| **点地 / 自动寻路** | 鼠标左键点地面 | `sub_701140` → **`sub_672420` SetPathfindDest** → `InitPathFind_` / `PerformDestMove` | **P0 接这条** — 适合 `move_to(x,y)`、跟队长坐标 |
| **WASD** | 键盘方向 | `TCtGameStage_OnKeyDown` / `GUiSystem_IsKeyDown`；`TSimMoveObj::AddPath`；网络侧 `MSnNode_GMove` / `GMoveTo` | **仅作对照研究**；不宜 `SendInput` 冒充 READY |

**给验收同事的 CE 对照（建议，Agent 不执行）：**

1. 断点 **`game_m2.exe+672420`**：点地走一步 → **应有命中**；单按 W 走 → 记录 **是否命中**（预期 **很少或没有**，每帧方向走可能不经过 SetPathfindDest）。
2. 若 WASD 不命中 672420：对 **`TCtGameStage_OnKeyDown`**（字符串 @ `0x100188C`）或 **`TSimMoveObj`** 相关函数下断，找 **按住 W 时** 谁在被调。
3. **验收结论写法**：点地 = `672420`；WASD = `???`（填 CE 结果）；**禁止** 未验证就把键盘模拟标 READY。

**脚本含义：** `follow_target` / `route_to` 目标是 **到某个世界坐标**，与 **点地寻路** 一致；WASD 适合 **微调/绕障碍**，不适合作为唯一导航方案（无目标点、难判 `arrived`）。

### CE 对照实测（2026-05-26）

| 轮次 | PID / stage | 断点写法 | 命中 | 结论 |
|------|-------------|----------|------|------|
| 1 | 39568 / `0` | `game_m2.exe+672420` | 0 | 错档 |
| 2 | 29248 / `0x1844AAFA`，`xy≈(-4490,3953)` | 同上 → **VA `0xA72420`** | 0 | 进图有效，但 **地址算错** |
| 3 | **29248** / `0x1844AAFA` | **`0x672420` / `0x6743F0` / `0x701140`** | **1255 / 215 / 203** | **PASS** |

**第 3 轮结论（PID 29248，W 5s → 点地 1 次）：**

| 断点 | 总命中 | 玩家相关 | 说明 |
|------|--------|----------|------|
| `SetPathfindDest` `0x672420` | **1255+** | `ECX=0x1A14A1CA`（**= player+0x10D88**）在点地/寻路样本中出现 | 同址 **大量 NPC**（`ECX` 为 `0x265…`/`0x29C…`，`ESP≈0x001AF778`） |
| `PerformDestMove` `0x6743F0` | **215** | `EAX=0x1A14A1CA`（玩家 unit） | W 按住阶段 **~5778–5797** 有连续命中 |
| 左键分发 `0x701140` | **203** | `EAX=0x1A14A27A` | **~5814–5816** 成簇 → **点地** |

**指针链 RT：** `player_obj=0x1A139442` → **`unit=0x1A14A1CA`**（与 P1 `player+0x10D88` 一致）。

**Bot 结论：** `move_to` / 跟坐标 **继续用 `672420`（RVA `0x272420`）**；CE 断点用 **`0x672420` 绝对 VA**，勿写 `game_m2.exe+672420`。WASD **不能** 当作与寻路无关的另一套 READY，但 **不必** 另找键盘专用函数才能走路。

**地址坑（必读）：** 本模块 `game_m2.exe` 基址 **`0x400000`**。IDA 里的 **`0x672420`** 已是 **VA**，不是 `base+0x672420`。

| 函数 | IDA VA | CE **错误** | CE **正确** |
|------|--------|-------------|-------------|
| `SetPathfindDest` | `0x672420` | `game_m2.exe+672420` → `0xA72420`（无 prologue） | **`0x672420`** 或 `game_m2.exe+272420` |
| `PerformDestMove` | `0x6743F0` | `+6743F0` → `0xA743F0` | **`0x6743F0`** |
| 左键点地分发 | `0x701140` | `+701140` → `0xB01140` | **`0x701140`** |

校验：`readBytes(0x672420,2)==55 8B`（`push ebp; mov ebp,esp`）；`0xA72420` 为 **BAD**。

---

## P0 — 点击地面 / 寻路函数链（IDA）

```text
用户左键点地
  sub_701140 (0x00701140)  UI 移动分发
    └─ sub_672420(ECX = creature+0x10D88, float*xyz, aux=0.0, mode=0)  ← 目标
         └─ sub_672600 InitPathFind_ (mode=1 时)
         └─ 或 sub_672A20 备用路径
  sub_6534E0 (0x006534E0)  action_system 发包（另一路，非本次 ECX）

自动寻路入口（mode=1）:
  sub_64E530 → sub_672420(..., mode=1)
```

| 符号（IDA） | RVA | VA @ base 0x400000 |
|-------------|-----|---------------------|
| `SetPathfindDest` | `0x00672420` | `0x00672420` |
| `InitPathFind_` | `0x00672600` | |
| `PerformDestMove` | `0x006743F0` | |
| 左键分发 | `0x00701140` | |
| Portal 图遍历 | `0x00D97700` | |

---

## P1 — 参数

| 参数 | 值（点地同款） |
|------|----------------|
| **ECX** | `unit = player_obj + 0x10D88` |
| **arg1** | `float xyz[3]` 世界坐标 |
| **arg2** | `0.0f`（aux） |
| **arg3** | `0`（mode = 地面点击；`1` = `sub_64E530` 自动寻路） |
| **map** | **无单独参数** — 靠当前 `pathfind` 场景 |

**指针链（读 `player_obj`）：**

```text
stage     = [game_m2.exe + 0x00E3DEB4]
player_obj = [[stage + 0x3C] + 0x10A4]
unit      = player_obj + 0x10D88   // SetPathfindDest 的 this
```

**内部前置（IDA）：** `*(unit+832)==1` 且 `*(unit+904)` 非 0 时走 `InitPathFind_`；否则走 `sub_672A20`。DLL 日志会打 `pf832` / `pf904`。

---

## P2 — 线程

| 路径 | 线程 |
|------|------|
| `M2_CMD_MOVE_TO` | pipe 线程 **只 submit** |
| 执行 | **TimerProc 主线程** `timer_execute_busy_request` → `call_move_to` |
| 与攻击 | 攻击仍在 pipe 线程 `6538B0`；移动 **不与** 攻击抢 pipe 线程 |

---

## P3 — DLL 接入（已实现）

**文件：** `m2_attack_dll/m2_attack_dll.c` — `call_move_to` 调 `SET_PATHFIND_DEST_RVA`（`offsets_from_python.h`）。

**Python：** `PipeGateway.move_to` 打 `[V2_ROUTE] move_to x=... ok=...`。

**部署：** 编译后复制 `m2_attack_dll2.dll`；**必须完全退出 `game_m2` 再开**（否则仍是旧 stub）。

```powershell
cd m2_attack_dll
.\build_and_copy.bat   # 需先关游戏
```

---

## P4 — 实机验收（用户执行）

```powershell
cd tools
python r014a_route_portal_probe.py --auto-pid --move --duration 90 --arrive-radius 80
```

**通过标准：**

1. DLL diag 出现 `MOVE_TO unit=0x... xyz=(...) ret=...`（**无 `(stub)`**）
2. 日志 `[V2_ROUTE] move_to x=... y=... ok=True`
3. `player xy` 每 2s 变化，最终 `dist_to_target <= 80`

**失败树：**

| 现象 | 可能 |
|------|------|
| 仍 `(stub)` | 未重载新 DLL |
| `ok=True` 人不动 | `pf832/pf904` 未满足 / 坐标不可达 / 需 mode=1 |
| 异常 | unit 链错或战斗态锁定移动 |

---

## 禁止项核对

- ❌ 鼠标模拟 — 未使用  
- ❌ stub 标 READY — 仅代码接好，**RT 未 PASS**  
- ❌ 脚本跑图 — 未接 ScriptRuntime  

---

## 变更记录

| 日期 | 说明 |
|------|------|
| 2026-05-26 | R-014B：IDA 定锚 672420；DLL call_move_to；offsets RouteCall |
