# RUNNER V2 Memory Baseline For Rebuild

Last整理: 2026-05-24

目的: 这份文档只放“重构时可以采用的内存契约”。旧 `MEMORY_MAP.md` 信息很多但编码混乱、夹杂实验结论，重构期间优先看本文件。

## 0. Rebuild Rules

1. 以 `game_m2.exe` 模块基址为准，所有 RVA 都按 `game_base + offset` 计算。
2. 主入口统一从 `stage = [game_m2.exe + 0x00E3DEB4]` 开始。
3. `0x00E438DC` 是静态指针槽，必须先解引用成 `client_ptr`，不能写成 `[game_base + 0x00E438DC + 0xA4]`。
4. 背包、HP/MP、交易、怪物扫描全部集中到 memory 层，不允许在各业务模块散落硬编码。
5. `0x00A210B0` 不是裸背包格使用函数，禁止把背包 slot 直接塞进去。
6. 攻击、用药、交易这类会改变游戏状态的调用必须通过 DLL pipe 或受控 remote call，不能在多个线程同时裸调。

## 1. Confirmed Static Entries

| Name | RVA | Usage | Status |
| --- | ---: | --- | --- |
| Stage static slot | `0x00E3DEB4` | `stage = [base + rva]` | confirmed |
| Client static slot | `0x00E438DC` | `client_ptr = [base + rva]` | confirmed |
| Trade session handle | `0x00E429FC` | non-zero means trade session opened | confirmed |
| Player static X | `0x00DED268` | float world X fallback | confirmed |
| Player static Y | `0x00DED26C` | float world Y fallback | confirmed |
| Hover world X/Y/Z | `0x00DED274/278/27C` | mouse hover world position | useful, not core |
| Hover screen X/Y | `0x00E3F364/368` | mouse hover screen position | useful, not core |

## 2. Stage Children

```text
stage = [game_m2.exe + 0x00E3DEB4]
```

| Child | Offset | Meaning | Status |
| --- | ---: | --- | --- |
| Action system | `stage + 0x38` | current target / action calls | confirmed |
| Player system | `stage + 0x3C` | player object container | confirmed |
| Monster system | `stage + 0x44` | monster map/tree | confirmed |
| Item system | `stage + 0x48` | inventory + ground items | confirmed |
| Skill system | `stage + 0x68` | runtime skill system | found, layout pending |
| Trade system | `stage + 0x6C` | NPC trade/sell/buy | confirmed |
| PathFind | `stage + 0xD0` | map/path/portal data | confirmed entry, layout partial |

## 3. Player / HP / MP

```text
player_system = [stage + 0x3C]
player_obj    = [player_system + 0x10A4]
mode          = DWORD[player_obj + 0x320]
```

HP/MP offsets:

| Condition | HP | MP | Status |
| --- | ---: | ---: | --- |
| `mode == 0` | `player_obj + 0x1838` | `player_obj + 0x1868` | confirmed in current memory.py |
| `mode != 0` | `player_obj + 0x1AD8` | `player_obj + 0x1B08` | confirmed fallback branch |

Current warning:

```text
Old supply logs like hp=45 mp=27 are wrong for the visible 1157/369 character.
Rebuild must use mem.read_hp_mp() only.
```

## 4. Player ID / Current Target

Player ID:

```text
client_ptr = [game_m2.exe + 0x00E438DC]
player_id  = DWORD[client_ptr + 0xA4]
```

Current target:

```text
action          = [stage + 0x38]
current_target  = DWORD[action + 0x534]
```

Important:

```text
current_target == monster_id only means target locked/selected.
It does not prove the character is actually attacking or causing HP drop.
```

## 5. Monster Tree

Monster system and map:

```text
monster_system = [stage + 0x44]
monster_map    = monster_system + 0x94
head/root data  = map offsets 0x18 / 0x1C
```

Node:

| Field | Offset |
| --- | ---: |
| left | `0x00` |
| right | `0x08` |
| id | `0x0C` |
| object pointer | `0x10` |
| is_nil | `0x15` |

Monster object:

| Field | Offset | Status |
| --- | ---: | --- |
| alive marker 00 | `obj + 0x00` | confirmed values below |
| type marker | `obj + 0x10` | strict validation only |
| alive/dead marker 28 | `obj + 0x28` | confirmed values below |
| HP | `obj + 0x564` | confirmed |
| Max HP | `obj + 0x940` | confirmed |
| Level | `obj + 0xA00` | confirmed |
| Name ptr | `obj + 0x18C` | confirmed enough for display |
| Model ptr | `obj + 0x1C8` | optional |
| World X/Y/Z | `obj + 0x2F08/2F0C/2F10` | confirmed |

Markers:

```text
alive_00 = 0x00FF050C
dead_00  = 0x00FB8F90
alive_28 = 0x00FF047C
dead_28  = 0x00FA9D54
type_10  = 0x40A00000
```

Rebuild validation:

```text
strict=False:
  accept if v00 == alive_00 OR v28 in {alive_28, dead_28}
  reject if both do not match
  reject invalid coordinates
  reject hp/max_hp impossible values
```

## 6. Inventory Vector

```text
item_system = [stage + 0x48]
vec         = item_system + 0xA4
begin       = [vec + 0x0C]
used        = [vec + 0x10]
capacity    = [vec + 0x14]
stride      = 0xA8
```

Each item:

```text
item_addr   = begin + slot_index * 0xA8
instance_id = DWORD[item_addr + 0x04]
config_id   = DWORD[item_addr + 0x08]
count       = WORD [item_addr + 0x12]
if count == 0 and config_id != 0: treat count as 1
```

Confirmed potion IDs:

| Item | config_id | Hex |
| --- | ---: | ---: |
| 红药丸 | `20158` | `0x4EBE` |
| 蓝香丸 | `20162` | `0x4EC2` |

Other supply item names to preserve in config/table:

```text
回归大梁卷轴
木箭
铁箭
火枪弹
木制弩箭
铁质弩箭
火炮巨弹
神仙水
太阳能电池
```

## 7. Attack Calls

Confirmed attack candidates:

| Function | RVA | Absolute at base 0x00400000 | Calling | Status |
| --- | ---: | ---: | --- | --- |
| Attack wrapper | `0x00292F50` | `0x00692F50` | `stdcall(target_id, skill_id, flag)` | previously worked |
| Action direct | `0x002538B0` | `0x006538B0` | `thiscall action_system(target_id, skill_id, flag)` | wrapper/internal/direct candidate |

DLL attack mode:

```text
mode 0 = WRAPPER 0x00292F50
mode 1 = DIRECT  0x002538B0 with ECX=[stage+0x38]
```

Regression note:

```text
Attack used to work. Do not rediscover from zero.
Current symptom "target lock animation but no damage" is likely config/DLL version/combat state-machine regression.
Use monster HP drop as final proof of attacking; current_target alone is insufficient.
```

DLL comparison summary:

```text
m2_attack_dll3.dll and m2_attack_dll4.dll:
  same exports
  same attack timer semantics
  not obvious source of attack regression

m2_attack_dll4_tmp.dll:
  contains newer experimental commands:
    CMD_SET_ATTACK_MODE
    CMD_SET_ATTACK_OFFSET
    CMD_SET_RATE_LIMIT
    TIMER_ATTACK_RAPID
    TIMER_SET_CURRENT_TARGET
  Do not treat tmp DLL as stable baseline until tested.
```

## 8. Use Item / Potion

Stable facts:

```text
Backpack scan uses config_id to find potion.
Backpack item +0x04 is instance_id.
0x00A210B0 must not be used as raw backpack slot call.
```

Candidate use-item APIs:

| Function | RVA | Meaning | Status |
| --- | ---: | --- | --- |
| `sub_6538B0` | `0x002538B0` | action thiscall `(target_player_id, item_config_id, 0)` | partially confirmed, still unstable |
| `sub_A210B0` | `0x006210B0` | shortcut/self use path `(mode, slot/page, id)` | do not use for raw backpack slot |
| Timer item instance path | `0x00620920` | instance-id use path in DLL TimerProc | caused instability before; verify before using |

Recommended rebuild contract:

```text
PotionManager should not own reverse logic.
It should call memory/pipe API:
  use_potion_by_config(config_id)

memory/pipe layer should:
  1. scan inventory
  2. find item with config_id
  3. decide stable use path
  4. return success only after HP/MP increases or item count changes
```

Current status:

```text
Automatic potion is not confirmed stable.
Game has shown "找不到相关资料" and crashes during previous experiments.
Treat use-item function contract as pending.
```

## 9. Trade / Sell / Buy

Trade session:

```text
trade_system = [stage + 0x6C]
trade_handle = DWORD[game_m2.exe + 0x00E429FC]
trade_handle != 0 means trade session is open
```

Sell:

```text
SellItem RVA = 0x00878D60
Absolute   = 0x00C78D60 when base=0x00400000
Calling:
  ECX = trade_system
  push count
  push item_addr
  call 0x00C78D60
```

Buy:

```text
BuyItem RVA = 0x00878B00
Calling:
  ECX = trade_system
  push count
  push item_no_or_shop_index
  call 0x00C78B00
```

DLL current `trade_sell(slot_index,count)` converts:

```text
item_addr = inventory_begin + slot_index * 0xA8
```

Rebuild rule:

```text
For sale candidates, carry both:
  slot_index
  item_addr

Use slot_index for existing DLL trade_sell.
Use item_addr for direct memory trade_sell_libmem.
```

Status:

```text
Sell function and parameters are confirmed by CE breakpoint notes.
Full auto-sell flow still needs integration validation:
  NPC dialog reply -> trade_handle non-zero -> sell selected items.
```

## 10. Ground Items / Pickup

Entry points from DLL source:

```text
item_system = [stage + 0x48]
ground list container = item_system + 0x118
ground_id  = DWORD[entry + 0x00]
config_id  = DWORD[entry + 0x04]
```

Pickup candidate:

```text
ITEM_PICKUP_FUNC RVA = 0x006219F0
ItemSystem_TakeGroundItem(this=item_system, ground_id)
```

Status:

```text
Ground scan through DLL pipe produced item rows in logs.
Pickup has worked intermittently but should be validated in the new minimal rebuild.
```

## 11. Quiz / AntiCheat

Known offsets/functions:

```text
Quiz question builder RVA = 0x003498F0  ; absolute 0x007498F0
Quiz confirm submit RVA   = 0x00349720  ; absolute 0x00749720
anti object roughly from GameUI chain
countdown = anti + 0x38C
retry     = anti + 0x374
```

Captured fields:

```text
a2, a3, op
op:
  1 = +
  2 = -
  3 = concatenate
  4 = digit/select style
```

Status:

```text
Hook/capture path has worked before.
Integration trigger has been unreliable.
For rebuild, keep quiz service isolated from combat and potion.
```

## 12. PathFind / Map / Route

Confirmed entry:

```text
pathfind = [stage + 0xD0]
```

Dump candidate:

```text
0x00D96800(pathfind, filename) thiscall
RVA = 0x00996800
```

Useful route files:

```text
ROUTE_SCENE_TABLE.csv
ROUTE_TRANSFER_TABLE.csv
ROUTE_GRAPH_SEED.csv
ROUTE_FROM_START.csv
ROUTE_EXECUTION_EDGE_CANDIDATES.csv
ROUTE_EXECUTION_EDGE_CANDIDATES_V2.csv
ROUTE_SCENE_STG_TABLE.csv
ROUTE_SCENE_AREA_STATIC_BINDINGS.csv
ROUTE_EXECUTION_POINTS.csv
```

Status:

```text
Static route graph exists.
Live portal binding / reliable A->E execution still pending.
```

## 13. Pipe API Baseline

Stable-ish pipe commands to keep:

```text
ping
attack(target_id, skill_id, flag)
scan_monsters()
read_player()
quiz_state()
read_quiz_capture()
quiz_submit(answer)
scan_ground_items()
ground_pickup(ground_id)
scan_inventory()
trade_check()
trade_sell(slot_index,count)
trade_buy(item_no,count)
npc_reply(reply_index)
read_fingerprint()
move_to(x,y,z)
```

Threading rule:

```text
All pipe send/recv must be serialized by one lock.
Potion service and combat worker must not interleave pipe requests.
```

## 14. Minimal Rebuild Order

Do not rebuild all features at once.

1. Memory bootstrap:
   `stage`, `client_ptr`, `player_id`, `read_hp_mp`, `read_player_xy`.
2. Monster scan:
   `scan_monsters` + nearest live target + HP visible.
3. Attack minimal loop:
   call `attack(target_id,0,0)` and prove HP drop.
4. Inventory:
   scan inventory and identify red/blue potions by config_id.
5. Potion:
   implement only after use-item path is verified.
6. Trade:
   open NPC trade, verify handle, sell one known junk item.
7. Pickup:
   scan one ground item, pick it, verify inventory/count.
8. Quiz:
   independent service, no combat coupling.
9. Route/supply:
   only after combat/potion/trade are stable.

## 15. Current Do-Not-Trust List

```text
Do not trust current app.py/combat.py as clean architecture.
Do not trust runner_v2_config.json Chinese strings; some are mojibake.
Do not trust config.py defaults blindly; config/json have diverged before.
Do not trust m2_attack_dll4_tmp.dll as baseline.
Do not trust "current_target locked" as attack success.
Do not use 0x00A210B0 as raw backpack item usage.
```

