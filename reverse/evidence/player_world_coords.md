# 玩家世界坐标契约（战斗距离）

**状态**：`READY`（2026-05-26 用户 CE：B 与 C 与小地图一致且数值相同）

## 运行时结论（CE 定案）

| 候选 | 地址 | 结果 |
|------|------|------|
| **B（主用）** | `FLOAT[player_obj + 0x10D88 + 0x50/54]` | ✅ 与小地图一致 |
| **C（等价）** | `FLOAT[game_m2.exe + 0x00DED268/6C]` | ✅ 与 B 相同、与小地图一致 |
| A（勿用） | `FLOAT[player_obj + 0x2F08/0x2F0C` | ❌ **不是**玩家世界坐标（怪物 `obj+0x2F08` 仍有效，玩家对象同偏移含义不同） |

说明：B 与 C 在当前图上同值，说明 `DED268` 很可能是 **unit 坐标的镜像/缓存**。战斗距离优先 **B**（跟 `player_obj` 链走，与 HP/模式同源）；C 可作校验或链断时的 fallback。换图后若 B≠C，以 B 为准。

## 指针链（不变）

```text
stage       = [game_m2.exe + 0x00E3DEB4]
player_sys  = [stage + 0x3C]
player_obj  = [player_sys + 0x10A4]
```

**Runner 读取优先级（契约，已与代码对齐 2026-05-26）**

| 优先级 | 读取 | 日志 source |
|--------|------|-------------|
| 1 | `FLOAT[player_obj + 0x10D88 + 0x50/54]` | `player_obj_unit_10d88` |
| 2 | `FLOAT[game_m2.exe + 0xDED268/6C]` | `static_ded268`（可与 B 同值） |
| — | ~~`player_obj + 0x2F08`~~ | 玩家侧禁用 |

## Runner 实现落点

- `runner_v2/core/player.py` — 仅 `player_obj+0x10D88+0x50`（已去掉 +0x2F08）
- `runner_v2/process_memory/io.py` — 先 player_obj，链断则 `static_ded268` fallback
- `configs/runner_v2_config.json` — `memory_player_allow_static_fallback: true` + `static_ded268` 对
- `m2_attack_dll` — `read_player_world_from_obj` 仅 unit 路径；链断仍用 `DED268`

## CE 验证步骤（逆向组）

1. 记下小地图坐标 `(mx, my)`。
2. 链：`[[game_m2.exe+0xE3DEB4]+0x3C]+0x10A4` → `player_obj`。
3. 读 `player_obj+0x2F08/0x2F0C` 与 `player_obj+0x10D88+0x50/0x54`，对比小地图。
4. 读 `game_m2.exe+0xDED268`，若与小地图差很大 → 确认废弃作距离。
5. 找一只怪，读 `monster_obj+0x2F08`，算 `hypot(px-mx, py-my)` 应与游戏内距离一致。

## 零基础：CE Lua 一键抄数（推荐）

前提：**角色已进地图**（不是登录界面），CE 左上角电脑图标选 **`game_m2.exe`** 并 Attach。

1. CE 菜单 **Table → Show Cheat Table Lua Script**（或 **Ctrl+Alt+L**）。
2. 清空编辑框，粘贴下面整段，点 **Execute**。
3. 看下方 **Lua Engine** 输出，把整段复制发群里；同时发小地图上的 **X,Y**（整数即可）。

```lua
local base = getAddress("game_m2.exe")
if base == nil then
  print("FAIL: 未找到 game_m2.exe，请先 Attach 进程")
  return
end

local function rp(addr)
  if addr == nil or addr == 0 then return nil end
  return readPointer(addr)
end

local stage = rp(base + 0xE3DEB4)
local psys  = stage and rp(stage + 0x3C) or nil
local pobj  = psys and rp(psys + 0x10A4) or nil

print(string.format("base=%X stage=%s psys=%s player_obj=%s",
  base,
  stage and string.format("%X", stage) or "nil",
  psys and string.format("%X", psys) or "nil",
  pobj and string.format("%X", pobj) or "nil"))

if not pobj then
  print("FAIL: player_obj 指针链断了（未进图或偏移不对）")
  return
end

local ax = readFloat(pobj + 0x2F08)
local ay = readFloat(pobj + 0x2F0C)
print(string.format("A player_obj+2F08  X=%.3f  Y=%.3f", ax, ay))

local bx = readFloat(pobj + 0x10D88 + 0x50)
local by = readFloat(pobj + 0x10D88 + 0x54)
print(string.format("B player_obj+10D88+50  X=%.3f  Y=%.3f", bx, by))

local cx = readFloat(base + 0xDED268)
local cy = readFloat(base + 0xDED26C)
print(string.format("C game+DED268  X=%.3f  Y=%.3f", cx, cy))

print("请对照小地图坐标，看 A/B/C 哪组最接近")
```

若输出 `player_obj 指针链断了`：换一张已加载的地图再试，或确认 Attach 的是正在玩的 `game_m2.exe`（不是别的进程）。

### 不用 Lua：地址列表手动加（可选）

**Add Address Manually** → 勾选 **Pointer** → 模块 **`game_m2.exe`**，偏移依次 **`E3DEB4` → `3C` → `10A4` → `2F08`**，类型 **Float**（即 A 的 X）。  
Y 把最后一级改成 **`2F0C`**。B 最后一级改成 **`10DD8`**（=10D88+50）和 **`10DDC`**（=10D88+54）。  
C 不用指针：地址填 **`game_m2.exe+DED268`**，类型 Float。

## 与 targeting 的关系

`attach_distances` 使用 `runtime.player.x/y`（来自 `read_player` → `_resolve_player_xy`）。  
**距离算法无 bug 时仍“假远”**，根因是玩家坐标契约错误，不是 `hypot` 公式。
