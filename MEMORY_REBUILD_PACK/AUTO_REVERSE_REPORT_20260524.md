# M2 Runner V2 Auto Reverse Report

Date: 2026-05-24
Tools: IDA Pro MCP + Cheat Engine MCP
Mode: read-only static/runtime analysis. No remote calls, no blocking breakpoints.

## 1. Current Runtime Snapshot

Process:

```text
pid        = 40712
base       = 0x00400000
stage      = [base + 0x00E3DEB4] = 0x12D46C4A
client_ptr = [base + 0x00E438DC] = 0x0375B392
player_id  = [client_ptr + 0xA4] = 67491
```

Stage children, live CE read:

```text
[stage + 0x38] = 0x13702A4A  action system
[stage + 0x3C] = 0x118B05AA  player system
[stage + 0x40] = 0x203D9F5A  unknown/live candidate, do not use as monster until confirmed
[stage + 0x44] = 0x1158060A  monster system per previous tree scanner
[stage + 0x48] = 0x1187EFA2  item system
[stage + 0x68] = 0x14882B0A  skill/system candidate
[stage + 0x6C] = 0x14882C0A  trade system
[stage + 0x70] = 0x14882F0A  route/ui/path candidate, pending
[stage + 0xD0] = 0x11D15D9A  PathFind per previous docs
```

Player:

```text
player_obj = [[stage + 0x3C] + 0x10A4] = 0x2041252A
mode       = DWORD[player_obj + 0x320] = 0

mode == 0:
  hp = DWORD[player_obj + 0x1838] = 1163
  mp = DWORD[player_obj + 0x1868] = 371

mode != 0:
  hp = DWORD[player_obj + 0x1AD8]
  mp = DWORD[player_obj + 0x1B08]
```

Important: the alternate values seen now are `469/181`, not the active HP/MP. If logs show `hp=45 mp=27`, the code is dividing/scaling or using the wrong fields.

Current target:

```text
action         = [stage + 0x38]
current_target = DWORD[action + 0x534] = 0
```

`current_target != 0` only proves target lock/selection. It does not prove damage/attack.

## 2. Inventory Runtime Snapshot

Inventory vector:

```text
item_system = [stage + 0x48]
vec         = item_system + 0xA4
begin       = DWORD[vec + 0x0C] = 0x209A0A9A
used        = DWORD[vec + 0x10] = 0x209A334A
stride      = 0xA8
slots       = (used - begin) / 0xA8 = 62
```

Per item:

```text
item_addr   = begin + slot * 0xA8
instance_id = DWORD[item_addr + 0x04]
config_id   = DWORD[item_addr + 0x08]
count       = WORD [item_addr + 0x12]
```

Potion entries currently confirmed:

```text
slot 18 addr=0x209A166A instance=0x03ED21AD config=0x4EBE count=45  red potion / 红药丸
slot 20 addr=0x209A17BA instance=0x03ED21AE config=0x4EC2 count=22  blue potion / 蓝香丸
```

Rule for PotionManager:

```text
config_id is only for filtering the backpack.
instance_id/item slot context is needed for use-item functions.
```

## 3. Attack Functions

### 0x00692F50

IDA confirms this is not a raw stdcall attack function. It is a thiscall wrapper:

```text
0x00692F50(this, target_id, skill_id, flag)
prologue: 55 8B EC 83 EC 0C
retn 0Ch
```

Assembly core:

```text
mov [ebp+var_C], ecx
call sub_5C33D0
mov ecx, eax
call unknown_libname_1131
...
mov ecx, [ebp+var_4]
call sub_6538B0
```

Conclusion:

```text
Calling 0x00692F50 as stdcall(target, skill, flag) is unsafe/wrong.
It requires ECX to be valid, and internally calls 0x006538B0.
This is a likely reason for "target lock animation but no real attack".
```

### 0x006538B0

IDA confirms this is the real action/attack core:

```text
0x006538B0(action_this, target_id, skill_id, flag)
calling convention: thiscall
ECX = action system
arg1 = target_id
arg2 = skill_id, or 0 for default/current normal action path
arg3 = flag
```

Important internal behavior:

```text
sub_61A3D0(target_id) resolves target object
arg2 == 0 may use current/default action id from target/context
success path builds and sends action packet via sub_4FBC20(...)
then sets action state fields, including action_this + 0x4AC and +0xA4
```

Recommended rebuild contract:

```text
action = [stage + 0x38]
remote thiscall:
  ecx = action
  push flag
  push skill_id_or_0
  push target_id
  call game_m2.exe + 0x002538B0
```

Validation must be monster HP drop, not only current_target.

### 0x00655C00

IDA found an in-client auto-target/auto-attack caller:

```text
0x00655C00(action_this, delta_tick)
calling convention: thiscall
```

Important behavior:

```text
if global auto flag is enabled:
  action_this + 0x4B0 accumulates tick time
  after > 90, it scans candidate monsters
  picks nearest valid target
  calls sub_6538B0(action_this, nearest_target_id, 0, 0)
```

Conclusion:

```text
This is strong evidence that normal physical attack should call:
  0x006538B0(ecx=action, target_id, 0, 0)

It also confirms nearest-target logic exists in the client.
For rebuild, implement nearest target in our scanner first; do not spam click.
```

Target resolver:

```text
0x0061A3D0(target_id)
resolves player / NPC / monster object by id range
monster ids observed in logs use the 0x01000000-ish range
NPC ids are handled around 0x01800000..0x019FFFFF
```

## 4. Use Item / Potion

### 0x00A20920

IDA shows this is a use-item-by-instance path and it stores/uses ECX:

```text
0x00A20920(item_sys, instance_id)
calling convention: thiscall
ECX = item_sys = [stage + 0x48]
retn 4
```

Key assembly:

```text
mov [ebp+var_194], ecx
...
mov ecx, [ebp+var_194]
add ecx, 0A4h
call sub_A46290
```

Conclusion:

```text
This is not safe as plain stdcall(instance_id).
Passing config_id such as 0x4EC2 causes "item not found / 找不到相关资料".
```

Use rules:

```text
1. Scan backpack by config_id:
   red  = 0x4EBE
   blue = 0x4EC2
2. Use the matching item instance_id/item object path, not config_id.
3. Remote call 0x00A20920 as thiscall with ECX=item_sys.
4. Runtime proof still required: HP/MP increases and count decreases.
```

Supporting IDA detail:

```text
0x00A46290(container + 0xA4, instance_id)
iterates item records and compares DWORD[item + 0x04] == instance_id
returns 0 on found, -1 on not found
```

This confirms `instance_id`, not `config_id`, is the lookup key for this item-use path.

### Real callers of 0x00A20920

IDA callers:

```text
0x00720070  hotbar/action slot handler
0x00806510  inventory double-click/use handler
0x00A25370  special item use wrapper
```

Important caller pattern:

```text
v = sub_5C33D0()
item_sys = unknown_libname_1510(v) ; returns [stage + 0x48]
ecx = item_sys
sub_A20920(instance_id)
```

`sub_A25370(this, instance_id, extra_id, flag)` is especially useful:

```text
if flag:
  this[113] = sub_A22820(extra_id)
else:
  this[113] = 0
this[112] = extra_id
return sub_A20920(instance_id)
```

Conclusion:

```text
Before sub_A20920, the game obtains item_sys from stage and passes it as ECX.
Bare remote-call stubs that only push instance_id fail because ECX is missing.
```

### 0x00A210B0

IDA confirms this is a slot/shortcut/equipment-skill dispatcher:

```text
0x00A210B0(mode, slot_or_page, config_or_skill_id)
calling convention shown as stdcall, but path is complex
```

It searches shortcut/equipment/skill slots, then may call:

```text
sub_6538B0(action_this, player_id, resolved_skill_or_item_id, 0)
sub_654A70(...)
```

Conclusion:

```text
Do not treat 0x00A210B0 as raw backpack slot use.
It is a UI/shortcut dispatcher and can fail if slot/page/config do not match.
```

## 5. Hotkey Function

IDA confirms:

```text
0x00C65010(proxy, page, idx)
calling convention: thiscall
ECX = hotkey/actionbar proxy
arg1 = page
arg2 = idx
```

Behavior:

```text
sub_C65B10(player/current state, page, idx) validates slot
sub_C63220(page) gets page data
slot value is read from page_data + idx + 53 dwords
case 0 item/skill path may call sub_6538B0(action_this, player_id, slot_item_id, 0)
other cases dispatch to special UI/trade/message functions
```

Still pending:

```text
Need runtime confirmation of page/idx mapping for F1-F12.
```

Known hotkey callers:

```text
0x00720070  generic slot execution
0x007323F0  skill UI / current skill path
0x00945BB0  skill UI execution
```

Caller pattern:

```text
proxy = GetExecutingProxy(sub_5C33D0())
sub_C65010(proxy, page_or_skill, idx_or_level)
```

`GetExecutingProxy` is a simple accessor:

```text
sub_5C33D0() returns stage
GetExecutingProxy(stage) returns DWORD[stage + 0x68]
```

Therefore:

```text
ECX/proxy = [stage + 0x68]
```

## 6. Trade / NPC Shop

IDA confirms request/open NPC trade:

```text
0x00C78880(a1, a2, a3)
decompiler labels stdcall, assembly ends retn 0Ch
```

Message layout:

```text
msg + 0x14 = player_id = DWORD[dword_12438DC + 0xA4]
msg + 0x18 = a2
msg + 0x1C = a1
msg + 0x20 = a3
```

Serializer `0x00C789C0` writes these as:

```text
field0 = msg + 0x14, size 25
field1 = msg + 0x18, size 25
field2 = msg + 0x1C, size 16
field3 = msg + 0x20, size 4
```

Conclusion:

```text
This is the likely pure-memory "open NPC trade" request.
The three parameters still need runtime capture against a known NPC/menu choice.
```

IDA confirms sell:

```text
0x00C78D60(trade_this, item_addr, count)
calling convention: thiscall
ECX = trade system
arg1 = item_addr
arg2 = count
requires DWORD[base + 0x00E429FC] != 0
```

IDA confirms buy:

```text
0x00C78B00(trade_this, shop_item_no_or_idx, count)
calling convention: thiscall
ECX = trade system
arg1 = shop item number/index
arg2 = count
requires DWORD[base + 0x00E429FC] != 0
```

Current runtime:

```text
trade        = [stage + 0x6C] = 0x14882C0A
trade_handle = [base + 0x00E429FC] = 0
```

Conclusion:

```text
Sell/buy functions are confirmed.
Runtime validation needs NPC trade window open so trade_handle becomes non-zero.
```

Additional wrappers:

```text
0x00C7CB50(this, a2, a3) -> sub_C78B00(this - 36, a2, a3)
0x00C7CB80(this, a2, a3) -> sub_C78D60(this - 36, a2, a3)
```

If a vtable/UI callback lands on `trade + 0x90` style object, the wrapper subtracts 36 dwords/units before using the real trade system. Direct memory API should call `0x00C78B00/0x00C78D60` with `ECX=[stage+0x6C]`.

## 7. Quiz Functions

Question builder:

```text
0x007498F0(this, a2, a3, op, seconds, retry_count)
calling convention: thiscall
op 1 = plus
op 2 = minus
op 3 = string/link style
op 4 = positional/right-count question
```

Answer submit/confirm:

```text
0x00749720(this, answer)
calling convention: thiscall
compares answer with DWORD[this + 226]
input widget/object pointer likely at this + 225
```

Conclusion:

```text
The arithmetic answer can be computed from a2/a3/op if hooked at builder time.
The submit function validates against this+226.
```

## 8. PathFind / Route

IDA result:

```text
0x00D96800(filename)
decompiled as stdcall wrapper:
  fopen(filename, ...)
  sub_D96590(stream)
  fclose(stream)
```

The callee confirms the path/portal dump layout:

```text
0x00D96590(pathfind_this, FILE*)
calling convention: thiscall

prints:
  Sector_Num= %d Portal_Num= %d GridLen= %f Is3D= %d
  sector rows: %d %f %f %f %f %f %f
  portal rows: Portal= %d %d %f %f %f %f %f %f %d %d
```

Conclusion: previous docs are directionally correct. `0x00D96800` is a file-wrapper/export helper, while `0x00D96590` is the real PathFind dump method and needs a valid `ECX=pathfind_this` if called directly.

Current runtime candidates:

```text
[stage + 0x70] = 0x14882F0A  candidate
[stage + 0xD0] = 0x11D15D9A  previous confirmed PathFind entry
```

Rebuild status:

```text
Route tables exist and are usable as static seed data.
Direct A -> E routing should be built as graph search over route/portal tables first.
Pure memory route execution still needs one more runtime confirmation of the move/portal call.
```

## 9. DLL / Pipe Risk Notes

Known DLL state from previous comparison:

```text
m2_attack_dll3.dll and m2_attack_dll4.dll:
  same size/export shape, attack-related strings mostly same

m2_attack_dll4_tmp.dll / dll5/dll6/v2:
  newer command strings exist:
    CMD_SET_ATTACK_MODE
    CMD_SET_ATTACK_OFFSET
    CMD_SET_RATE_LIMIT
    TIMER_SET_CURRENT_TARGET
    TIMER_ATTACK_RAPID
```

Risk:

```text
If Python pipe client sends new commands to old m2_attack_dll4.dll, they may be ignored.
If DLL calls 0x00692F50 as stdcall, attack may only lock target or fail silently.
```

Recommended DLL contract for rebuild:

```text
scan_monsters/read_player/pickup/quiz can stay pipe/RPM.
attack_direct should call 0x006538B0 as thiscall with ECX=action.
use_item_action should not pass config_id into 0x00A20920.
```

## 10. Rebuild Priorities

1. Freeze this folder as the memory source of truth:
   `MEMORY_REBUILD_PACK/`

2. Build a small `m2_mem_core` layer only:

```text
read_stage()
read_player()
read_hp_mp()
scan_inventory()
scan_monsters()
attack_target(target_id, skill_id=0)
use_item_by_config(config_id)
sell_item(item_addr, count)
buy_item(shop_no, count)
```

3. Add tests/smoke logs for each function before wiring UI:

```text
HP/MP equals visible UI
inventory count equals visible bag
attack proof = monster HP decreases
potion proof = MP/HP increases and count decreases
sell proof = item disappears/money changes
buy proof = item count increases/money decreases
```

4. Do not rebuild on these assumptions:

```text
current_target means attack is working
0x00692F50 is stdcall
0x00A20920 takes config_id
0x00A210B0 is raw backpack use
trade buy/sell can work with trade_handle == 0
stage+0x40 is monster tree without a second proof
```

## 11. Player-to-Player Trade

Static IDA candidates found:

```text
0x00C7C350(target_player_oid)
  Request PC trade.
  Sends local player id and target player oid.
  Sets dword_1242A00 = target_player_oid.

0x00C7CDC0(trade_this, msg, a3)
  Incoming/open PC trade handler.
  Sets trade globals:
    dword_1242A00 = msg[5]
    dword_12429FC = msg[6]
    dword_1242A04 = msg[7]
    dword_1242A08 = msg[11]

0x00C7CF50(item_addr_or_item_no, count)
  Add item to PC trade.
  Sends player_id, dword_12429FC, item, count.

0x00C7D200(item_addr_or_item_no)
  Remove item from PC trade.
  Sends player_id, dword_12429FC, item.

0x00C7D420(money)
  Add money / confirm-money style function.
  Sends player_id, dword_12429FC, money.

0x00C7C910()
  Cancel/reject/close candidate.
  Sends dword_1242A00, player_id, dword_12429FC then clears trade globals.
```

Globals:

```text
dword_12429FC = base + 0x00E429FC  trade session id/handle
dword_1242A00 = base + 0x00E42A00  current PC trade target oid
dword_1242A04 = base + 0x00E42A04  extra PC trade state
dword_1242A08 = base + 0x00E42A08  extra PC trade state
```

Status:

```text
Static functions found.
Runtime proof still required with two clients:
  request trade -> accept -> add item -> confirm -> item transferred.
```

## 12. Pending Automated Work

Safe/read-only:

```text
decompile sub_D96590 and nearby PathFind object methods
trace xrefs to 0x00692F50 and 0x006538B0 for exact in-client callers
trace xrefs to 0x00A20920 to identify correct ECX owner
trace xrefs to 0x00C65010 for proxy pointer source
dump static item names for current inventory config IDs
```

Needs runtime scene/window:

```text
NPC trade open: confirm trade_handle, shop item numbers, buy/sell proof
combat target alive: confirm attack call by HP drop
quiz visible: confirm this pointer and answer field without blocking breakpoint
```

## 13. Object / Skill Contracts Found After Recheck

### Object ID accessors

IDA confirms a common wrapper ID resolver:

```text
0x0064D5B0(wrapper)
  type = unknown_libname_1507(wrapper)
  type 1 player -> sub_62BD10(player_obj)
  type 2 monster -> sub_64D620(monster_obj)
  type 3 NPC    -> sub_64D640(npc_obj)
```

Concrete fields:

```text
0x0062BD10(player_obj) -> player object id field at player_obj + 0xFC
0x0064D620(monster_obj) -> monster object id field at monster_obj + 0xA0
0x0064D640(npc_obj) -> NPC object id field at npc_obj + 0x1A4
```

Player lookup/name:

```text
0x0061A290(player_system, object_id) -> player_obj or 0
  assembly shows ECX is player_system and object_id is a 32-bit stack arg.
  IDA decompiler's char arg is wrong here.

0x0062B280(player_obj) -> name string pointer/container at player_obj + 0x150
  implementation: sub_62B2A0(player_obj + 0x12C) -> player_obj + 0x150
```

Status:

```text
Enough for a player object resolver contract.
Nearby player collection/tree and job/position fields still need confirmation.
```

### Shortcut and skill dispatch

`0x00720070(this, slot_index)` is the generic shortcut slot executor.
For slot index `< 12`, it reads slot metadata from `this + slot_index + 214`.

Observed slot type paths:

```text
slot type 1:
  item shortcut
  resolves/validates item instance id against inventory
  item_sys = [stage + 0x48]
  calls 0x00A20920(item_sys, instance_id)

slot type 2:
  hotkey/proxy path
  proxy = [stage + 0x68]
  calls 0x00C65010(proxy, page_or_skill, idx_or_level)

slot type 3:
  skill/equipment dispatcher path
  item_sys = [stage + 0x48]
  calls 0x00A210B0(mode, page_or_slot, skill_or_config_id)
```

`0x00A210B0` is confirmed as a complex skill/shortcut dispatcher, not raw item use.
It validates dead state and human/robot mode, resolves skill entries, and can call:

```text
0x006538B0(action, player_id, resolved_skill_id, 0)
0x00654A70(...)
```

Skill helper mapping:

```text
0x006F1070(encoded, out_low, out_mid, out_high)
  high = encoded / 1000
  mid  = (encoded - 1000 * high) / 100
  low  = encoded - 1000 * high - 100 * mid

0x006F0660(slot, mode) -> skill/config id candidate
0x006F0820(slot, mode) -> skill detail/config candidate
0x006F0740(slot, mode) -> skill gating/cost/cooldown candidate
```

Rebuild rule:

```text
Use normal attack core 0x006538B0 for basic combat.
Use SkillApi only after runtime proof of a real skill cast, MP change, and cooldown/range fields.
Do not route potion use through 0x00A210B0.
```

## 14. Monster Tree Runtime Proof

CE was reattached to the live `game_m2.exe` process:

```text
pid        = 38568
base       = 0x00400000
stage      = 0x12CC6C4A
monsterSys = [stage + 0x44] = 0x1150060A
```

Tree layout confirmed:

```text
monster_map = monsterSys + 0x94
head        = [monster_map + 0x18] = 0x14670D52
count       = [monster_map + 0x1C] = 31
root        = [head + 0x04] = 0x203DD98A

node:
  left  = [node + 0x00]
  right = [node + 0x08]
  id    = DWORD[node + 0x0C]
  obj   = DWORD[node + 0x10]
  nil   = BYTE [node + 0x15]
```

Monster object fields confirmed by 31-node traversal:

```text
hp      = DWORD[obj + 0x564]
max_hp  = DWORD[obj + 0x940]
level   = DWORD[obj + 0xA00]
world_x = FLOAT[obj + 0x2F08]
world_y = FLOAT[obj + 0x2F0C]
world_z = FLOAT[obj + 0x2F10]
name_p  = DWORD[obj + 0x18C]  ; Big5 string pointer
model_p = DWORD[obj + 0x1C8]  ; ASCII model pointer
```

Sample rows:

```text
id=0x01002E4F obj=0x20969EEA hp=100/100 lvl=5  xy=(-4827.0,2900.0)
id=0x0100324B obj=0x209A60D2 hp=130/130 lvl=10 xy=(-4233.0,3009.0)
id=0x0100329F obj=0x2101FE52 hp=125/125 lvl=9  xy=(-4494.8,2983.7)
id=0x01003D11 obj=0x2095C6CA hp=25/25   lvl=1  xy=(-4016.0,4117.0)
```

Decision:

```text
MonsterReader.scan is READY for tree scan.
Use hp > 0 plus sane max_hp/xy as live filter for tree rows.
Do not rely on old signature v00/v28 constants for the tree path.

Still separate:
  CombatApi.attack_target needs HP-decrease proof.
  Aggressive/passive classification needs map/name data or behavior proof.
```

## 15. Nearby Player Tree Runtime Proof

When nearby players were present, CE runtime scan found the player map:

```text
pid        = 38568
stage      = 0x21153682
playerSys  = [stage + 0x3C] = 0x12FA5062
player_map = playerSys + 0x94
head       = [player_map + 0x18]
count      = [player_map + 0x1C] = 21
root       = [head + 0x04]
```

Tree node layout matches monster tree style:

```text
left  = DWORD[node + 0x00]
right = DWORD[node + 0x08]
id    = DWORD[node + 0x0C]
obj   = DWORD[node + 0x10]
nil   = BYTE [node + 0x15]
```

Player object fields confirmed:

```text
runtime/player id = DWORD[player_obj + 0x11C]
mode              = DWORD[player_obj + 0x320]
name_len          = DWORD[player_obj + 0x150]
name_ptr          = DWORD[player_obj + 0x158]  ; Big5/ASCII bytes, length includes null
```

Player world position is not directly under `player_obj`; it is in a unit wrapper:

```text
unit = player_obj + 69000 decimal = player_obj + 0x10D88
x    = FLOAT[unit + 0x50]
y    = FLOAT[unit + 0x54]

Mirrors observed on local player:
  FLOAT[unit + 0xB0/+0xB4]
  FLOAT[unit + 0x110/+0x114]
```

Sample runtime rows:

```text
id=0x0107A3 obj=0x2096BB1A unit=0x2097C8A2 xy=(1914.2,2392.4)
  name bytes: 32 30 30 33 A6 7E AA BA A4 48 00

id=0x0107EC obj=0x223CA11A unit=0x223DAEA2 xy=(1534.0,3338.0)
  name bytes: A4 D6 A6 7E B4 E5 00

id=0x00CFA5 obj=0x20DAC552 unit=0x20DBD2DA xy=(1930.0,2519.0)
  name bytes: AF C7 C4 F5 B9 E4 B5 4D 00
```

Decision:

```text
TeamApi.scan_players is READY for nearby player enumeration by id/name/x/y.

Still separate:
  job/level fields are not confirmed.
  party/team relationship flag is not confirmed.
  support-character role should be mapped by config/name/id until party fields are found.
```
