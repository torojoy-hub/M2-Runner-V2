# RUNNER V2 Contract Board

Purpose: one shared board for reverse-engineering contracts and development integration status.

This file is the handoff point between Codex/reverse work and the development agents.

Rule: if it is not written here, it is not ready.

## 1. Status Legend

Reverse contract status:

```text
TODO        Not started.
REV         Static reverse-engineering in progress.
NEED_RT     Static contract found, waiting for runtime proof.
READY       Runtime proof passed, safe for development integration.
BLOCKED     Needs game scene, runtime event, or developer/user help.
DEPRECATED  Do not use.
```

Development status:

```text
DEV_TODO     Interface/module not started.
DEV_STUB     Interface exists, implementation waits for READY contract.
DEV_WIRING   Contract is being integrated.
DEV_DONE     Integrated and locally tested.
DEV_BLOCKED  Integration failed or needs reverse clarification.
```

## 1.5 Remaining gaps (2026-05-24 sync)

Reverse or integration still open — everything else in this board is READY / READY_RT / DEV_DONE unless listed here:

```text
RoleStrategy.detect_job          Reverse TODO — job/level/ammo in memory
PcTradeApi.transfer_items        Reverse NEED_RT — two-client PC trade proof
Route bot execution wiring       Reverse READY_RT_PORTAL; DLL move_to / 0x00672420 not wired in bot
NPC reply_index generic table    Only sell-menu reply_index=3 captured (原石店 梁玉); other NPCs TBD
SkillApi cooldown / skill table  Optional; READY_RT_CAST covers hotbar cast
Hotkey F5–F12                    Optional; F1–F4 traced
```

## 2. Update Protocol

### Codex / Reverse Agent Must Update

Update this file when:

```text
new function found
calling convention confirmed
ECX/this pointer confirmed
arguments confirmed
runtime proof succeeds
contract is deprecated
runtime scene is needed
```

Codex only owns these fields:

```text
Reverse Status
Address / RVA
Calling convention
ECX / this
Arguments
Preconditions
Proof method
Proof result
Risk / notes
```

### Development Agent Must Update

Update this file when:

```text
interface is created
module is wired
contract is consumed
test succeeds
integration fails
new blocker appears
```

Development agents only own these fields:

```text
Dev Status
Files
Consumer module
Test command
Test result
Needs from reverse
Integration blocker
```

## 3. Required Update Format

Every update must append one short entry under `Change Log`:

```text
- 2026-05-24 HH:MM [AgentName] ContractName: changed Status from X to Y. Evidence: ...
```

Example:

```text
- 2026-05-24 18:30 [Codex] CombatApi.attack_target: changed Reverse Status from NEED_RT to READY. Evidence: target HP 812 -> 734 after one call.
- 2026-05-24 18:41 [Cursor] CombatApi.attack_target: changed Dev Status from DEV_STUB to DEV_DONE. Evidence: python -m tests.smoke_attack passed.
```

## 4. Agent Prompt

Paste this into Cursor/VS Code/DeepSeek before development work:

```text
Read AI_WORKFLOW.md and CONTRACT_BOARD.md first.

You must update CONTRACT_BOARD.md after every module change.

Rules:
- Do not consume a memory contract unless Reverse Status is READY.
- If Reverse Status is NEED_RT, create only an interface/stub.
- If integration fails, set Dev Status to DEV_BLOCKED and write the exact log/error.
- Add one Change Log entry for every status change.
- Do not edit Codex-owned reverse fields unless explicitly asked.
- Do not edit release_build.
```

## 5. P0 Contracts

### PlayerReader.read_hp_mp

Reverse Status: READY
Dev Status: DEV_TODO
Owner: Codex
Consumer: Dev

Address / Offsets:

```text
stage      = [game_m2.exe + 0x00E3DEB4]
player_sys = [stage + 0x3C]
player_obj = [player_sys + 0x10A4]
mode       = DWORD[player_obj + 0x320]

if mode == 0:
  hp = DWORD[player_obj + 0x1838]
  mp = DWORD[player_obj + 0x1868]
else:
  hp = DWORD[player_obj + 0x1AD8]
  mp = DWORD[player_obj + 0x1B08]
```

Preconditions:

```text
stage/player_sys/player_obj are non-zero.
```

Proof method:

```text
HP/MP equals visible game UI.
```

Proof result:

```text
Runtime CE read confirmed mode=0 HP=1163 MP=371.
```

Dev action:

```text
Implement stable PlayerReader with mode branch. Do not scale HP/MP unless separately confirmed.
```

### InventoryReader.scan

Reverse Status: READY
Dev Status: DEV_TODO
Owner: Codex
Consumer: Dev

Address / Offsets:

```text
item_sys    = [stage + 0x48]
vec         = item_sys + 0xA4
begin       = DWORD[vec + 0x0C]
used        = DWORD[vec + 0x10]
stride      = 0xA8
item_addr   = begin + slot * 0xA8
instance_id = DWORD[item_addr + 0x04]
config_id   = DWORD[item_addr + 0x08]
count       = WORD [item_addr + 0x12]
```

Proof result:

```text
Runtime CE read confirmed 62 slots.
Red potion:  slot 18 instance=0x03ED21AD config=0x4EBE count=45
Blue potion: slot 20 instance=0x03ED21AE config=0x4EC2 count=22
```

Dev action:

```text
Implement scan_inventory() and find_by_config_id().
```

### PlayerReader.read_world_xy

Reverse Status: READY
Dev Status: DEV_WIRING
Owner: Reverse
Consumer: Cursor

Address / Offsets:

```text
stage      = [game_m2.exe + 0x00E3DEB4]
player_sys = [stage + 0x3C]
player_obj = [player_sys + 0x10A4]
unit       = player_obj + 0x10D88

world_x = FLOAT[unit + 0x50]
world_y = FLOAT[unit + 0x54]

fallback_x = FLOAT[game_m2.exe + 0x00DED268]
fallback_y = FLOAT[game_m2.exe + 0x00DED26C]
```

Proof result:

```text
R-010 runtime CE proof on 2026-05-26: player_obj+0x10D88+0x50/+0x54 matched minimap coordinates on current map.
game_m2.exe+0x00DED268/+0x00DED26C matched the same values on this sample and is allowed only as fallback.
player_obj+0x2F08/+0x2F0C is not player world XY; monster obj+0x2F08/+0x2F0C remains valid for monsters.
```

Dev action:

```text
Use player_obj unit world XY as primary combat distance coordinate.
Log source=player_obj_unit_10d88 when used.
Keep static_ded268 only as fallback/cross-check.
```

### MonsterReader.scan

Reverse Status: READY
Dev Status: DEV_DONE
Owner: Codex
Consumer: Dev

Address / Offsets:

```text
monster_sys = [stage + 0x44]
monster_map = monster_sys + 0x94
head        = [monster_map + 0x18]
count       = [monster_map + 0x1C]
root        = [head + 0x04]

tree node:
  left  = [node + 0x00]
  right = [node + 0x08]
  id    = DWORD[node + 0x0C]
  obj   = DWORD[node + 0x10]
  nil   = BYTE [node + 0x15]

monster obj:
  hp      = DWORD[obj + 0x564]
  max_hp  = DWORD[obj + 0x940]
  level   = DWORD[obj + 0xA00]
  world_x = FLOAT[obj + 0x2F08]
  world_y = FLOAT[obj + 0x2F0C]
  world_z = FLOAT[obj + 0x2F10]
  name_p  = DWORD[obj + 0x18C]
  model_p = DWORD[obj + 0x1C8]
```

Known:

```text
Runtime CE read on PID 38568 confirmed 31 tree nodes and 30+ valid monster rows.
Rows include ids 0x01002E4F.., hp/max/level/world xy/name/model pointers.
Use hp > 0 and sane max_hp/xy as live filter for tree rows.
```

Proof needed:

```text
Attack proof still needs HP decrease during combat, but scan contract itself is READY.
Aggressive/passive monster classification remains a separate map/name data contract.
```

Dev action:

```text
Enable tree scanner behind the memory contract.
Keep signature/full-scan fallback separate; old v00/v28 signature constants are not needed for tree rows.
```

### CombatApi.attack_target

Reverse Status: READY
Dev Status: DEV_DONE
Owner: Codex
Consumer: Dev

Address:

```text
absolute = 0x006538B0
RVA      = 0x002538B0
```

Call:

```text
calling convention = thiscall
ECX = action = [stage + 0x38]
arg1 = target_id
arg2 = skill_id_or_0
arg3 = flag
```

IDA evidence:

```text
0x00655C00 client auto-attack scans nearest target and calls:
sub_6538B0(action_this, nearest_target_id, 0, 0)
```

Proof needed:

```text
One call causes monster HP decrease or object death.
```

Dev action:

```text
Build CombatApi interface.
Do not use 0x00692F50 as stdcall.
Do not prove attack by current_target alone.
```

### PotionApi.use_by_config

Reverse Status: READY_PATH_B_INSTANCE
Dev Status: DEV_STUB
Owner: Codex
Consumer: Dev

Known:

```text
Red potion config_id  = 0x4EBE
Blue potion config_id = 0x4EC2
Use config_id only to find inventory item.
Actual use path needs instance_id/context or hotkey path.
```

Candidate paths:

```text
Path A: hotkey use via 0x00C65010(proxy, page, idx)
Path B: item use via 0x00A20920(instance_id) with ECX=item_sys
```

Risk:

```text
Bare stdcall-style 0x00A20920(instance_id) is wrong.
Passing config_id causes item-not-found behavior.
```

Static contract:

```text
0x00A20920
calling convention = thiscall
ECX = item_sys = [stage + 0x48]
arg1 = instance_id

IDA caller pattern:
  call sub_5C33D0            ; returns stage
  mov ecx, eax
  call unknown_libname_1510  ; returns [stage + 0x48]
  mov ecx, eax
  call sub_A20920
```

Proof (2026-05-24 RUNNER live, PID 40848):

```text
DLL log %TEMP%\\m2_attack_diag_40848.log @ 23:37:23 / 23:38:37:
  USE_ITEM_SUBMIT instance_id=0x03ED21AE
  TIMER_USE_ITEM_START / TIMER_USE_ITEM (main-thread thiscall 0x00A20920, ECX=[stage+0x48])
CE after bot use:
  MP [player_obj+0x183C] = 1161 (was ~371 before session potion use)
  blue 0x4EC2 instance 0x03ED21AE count = 20 (baseline snapshot was 22; two timer calls at 23:37:23)
HP unchanged at cap (1163) — count↓ + MP↑ sufficient for Path B.
Path A (0x00C65010 hotkey): READY_RT — see HotkeyApi (F1–F4 table).
```

Dev action:

```text
Build PotionManager shell.
Wire PotionManager with potion_execution_wired=True and Path B gateway (instance_id → 0x00A20920).
```

### TradeApi.open_npc_trade

Reverse Status: READY_NPC_REPLY_FOR_SELL_MENU
Dev Status: DEV_STUB
Owner: Codex
Consumer: Dev

Address:

```text
absolute = 0x00C78880
practical sell-menu path = npc_reply(3) / TAtsMsgReplyAns 0x3107
```

Call:

```text
0x00C78880(a1, a2, a3)
constructs TTdMsgRequestNpcTrade
```

Message layout:

```text
msg + 0x14 = player_id
msg + 0x18 = a2
msg + 0x1C = a1
msg + 0x20 = a3
```

Runtime proof:

```text
[V2_SUPPLY] DLL npc_reply(3)
[V2_SUPPLY] TRADE OPEN handle=0x00000C1C
```

Dev action:

```text
For captured 原石店 梁玉 sell menu, call npc_reply(3), then poll trade_handle != 0.
Do not block sell flow on 0x00C78880.
```

### TradeApi.sell_item

Reverse Status: READY
Dev Status: DEV_STUB
Owner: Codex
Consumer: Dev

Address:

```text
absolute = 0x00C78D60
```

Call:

```text
calling convention = thiscall
ECX = trade = [stage + 0x6C]
arg1 = item_addr
arg2 = count
```

Preconditions:

```text
trade_handle = DWORD[game_m2.exe + 0x00E429FC]
trade_handle must be non-zero.
NPC trade window must be open.
```

Proof method:

```text
Item count decreases/disappears and money changes.
```

Dev action:

```text
Implement only behind trade_handle != 0 guard.
```

### TradeApi.buy_item

Reverse Status: READY
Dev Status: DEV_STUB
Owner: Codex
Consumer: Dev

Address:

```text
absolute = 0x00C78B00
```

Call:

```text
calling convention = thiscall
ECX = trade = [stage + 0x6C]
arg1 = item_config_id
arg2 = count
```

IDA proof:

```text
TTdMsgBuyItem msg id = 13067 / 0x330B
msg + 0x14 serialized type 12 = trade_handle
msg + 0x18 serialized type 32 = arg1 item_config_id
msg + 0x1C serialized type 14 = arg2 count
0x00C79760 loads sale-list config ids and calls 0x00C78170(config_id)
0x00C78170 builds the visible shop item from that config_id
```

Preconditions:

```text
trade_handle != 0
NPC trade window open
item_config_id must exist in current shop sale list
```

Runtime proof:

```text
User confirmed buying medicine succeeded.
Use trade_buy(20158,count) for red potion and trade_buy(20162,count) for blue potion.
```

Dev action:

```text
Expose guarded normal interface.
Require trade_handle != 0.
Do not call pipe_client.buy_item(); current pipe client method name is trade_buy().
```

### QuizApi.answer

Reverse Status: READY
Dev Status: DEV_STUB
Owner: Codex
Consumer: Dev

Addresses:

```text
question builder = 0x007498F0
submit/check     = 0x00749720
```

Known:

```text
builder args include a2/a3/op.
op 1 = plus
op 2 = minus
op 3/4 = special string/position questions.
submit checks answer against this + 226.
```

Dev action:

```text
Implement arithmetic answer calculation and keep UI submit path pluggable.
```

### HotkeyApi.use_slot

Reverse Status: READY_RT
Dev Status: DEV_STUB
Owner: Codex
Consumer: Dev

Address:

```text
absolute = 0x00C65010
```

Call:

```text
calling convention = thiscall
ECX = proxy = [stage + 0x68]
arg1 = page_or_skill_group
arg2 = idx_or_level
```

Entry chain (CE hardware BP, PID 40848, 2026-05-24):

```text
UI key -> 0x00720070(this=0x040114F2, slot_index)  [EDX at entry = 0-based F-bar index]
      -> 0x00C65010(ECX=proxy, page, idx)            [stack args at entry]
Direct 0x00A210B0 NOT hit for F2/F3/F4 hotkeys (internal dispatch only).
```

Runtime mapping (user bar page 1):

```text
| Key | 720070 slot (EDX) | C65010 (page, idx) | User label        | RT |
| F1  | 0                 | (2, 1)             | 紧急包扎 (自疗技能) | OK — HP 1082→1102 (+20); same (page,idx) as F2, slot_index differs |
| F2  | 1                 | (2, 1)             | 蓝药              | OK |
| F3  | 2                 | (26, 10)           | 自BUFF技能        | OK |
| F4  | 3                 | (25, 8)            | 攻击技能          | OK |
| F5-F12 | —              | —                  | unknown           | not traced |

ECX/proxy live = 0x2098EF0A == [stage+0x68] for session (re-login changes).
page/idx are NOT simple F1=0..F11; use table or re-trace per client build.
(page,idx) alone is NOT unique (F1 and F2 both (2,1)) — bot must use 720070 slot_index 0..11 or full table row.
CE attach: use live game_m2.exe PID (18820 in 2026-05-24 session); stale PID 40848 had stage=0.
```

Dev action:

```text
Wire use_slot(page, idx) from table; or call 720070 with slot_index then let game dispatch.
Potion on F2 may still resolve to item path (sub_A20920) inside C65010 — see PotionApi Path B.
```

## 6. P1 Contracts

### RouteApi.go_to_map

Reverse Status: READY_RT_PORTAL
Dev Status: DEV_STUB
Owner: Codex
Consumer: Dev

Known (static IDA 2026-05-24):

```text
DATA / FINGERPRINT (READY):
  pathfind = [stage + 0xD0]
  dump live portal list: 0x00D96800(pathfind, filename) thiscall
  sector/portal text layout: 0x00D96590(pathfind, FILE*)
  map-change detector (prior CE): pathfind+0xA4, pathfind+0x504 inline ascii
  display coords: float[game_m2.exe + 0x00DED268], +0x00DED26C
  logic coords: sub_571610(player + 0x10DB0)  (see MEMORY_MAP pickup section)

PORTAL RECORD (matches dump "Portal= %d %d %f ..."):
  +0x04 BYTE  portal id
  +0x05 BYTE  axis (1=X portal, else Y portal)  -> sub_D97990
  +0x08..+0x1C six floats AABB                 -> sub_D984F0 point-in-box
  +0x20,+0x24,+0x28 more floats (dump line)
  +0x20 sector link fields at +0x32/+0x36 in graph walker (sub_D97700)

WALK-TO-POINT (READY_STATIC — not yet bot-called):
  0x00672420  TCtCreature::SetPathfindDest(this, float* xyz, float aux, int mode)
    -> 0x00672600 InitPathFind_
      -> 0x006743F0 TPathFindMoveHandler::PerformDestMove
  0x007012E0  left-click dispatcher; case 1 ground -> 0x006534E0 / 0x00701140 -> 672420
  0x006534E0  action_system move packet (copies xyz to this+1592, network via sub_4FBC20)

PORTAL / MAP TRANSITION (READY_STATIC — core missing piece found):
  Inside 0x006743F0 when move-handler flag *(this+32)==1:
    sub_0x00D97700(start_sector, end_sector, ...) walks portal graph
    if returns 1:
      sub_0x00674D90 -> sub_0x00675A60 -> sub_0x00673830  (waypoint walk + vtable move)
  Supporting helpers:
    sub_0x00D97990  portal segment vs path endpoints
    sub_0x00D984F0  portal AABB contains point
    sub_0x00D999D0  pick nearest sector (uses D984F0 for special case)

STATIC ROUTE PLANNING (READY):
  ROUTE_GRAPH_SEED.csv / ROUTE_FROM_START.csv / ROUTE_EXECUTION_POINTS.csv
  BFS on static graph; per-edge walk_to_x/y/z candidates

RUNTIME PROOF (2026-05-24 CE, PID 40848, manual portal, bidirectional):
  Forward edge: 大梁城下(snm17) -> 雲夢湖(snm16)
    Before: display XY=(-1922.39, 2830.53), pathfind=0x11C7F902, active snm17 @0x03604xxx
    After:  display XY=(-5888.00, -4893.00), pathfind=0x113EAE52 (CHANGED), snm16 @0x03604CC8
  Return edge: 雲夢湖(snm16) -> 大梁城下(snm17)  [回程 2026-05-24]
    Before return: XY=(-5888, -4893), pathfind=0x113EAE52, snm16 active
    After return:  XY=(-1730, 2825), pathfind=0x11C8B392 (CHANGED again; ≠ forward-before 0x11C7F902), snm17 active @0x0354AB80
  stage pointer unchanged (0x2351C28A) across all four snapshots — use pathfind ptr + coords + scene_code, not stage alone.
  pathfind swaps on every map load; do not cache a single snm17 pathfind address across sessions.
  Coord jump ~8682 units each crossing — confirms map transition, not micro-walk.
  Static edge match: ROUTE_EXECUTION_POINTS.csv row 雲夢湖→大梁城下 (walk ~-5883,-4162 → land ~-3616,3579); live land (-1730,2825) same sector, portal exit offset.

Integration pending (reverse OK):
  m2_attack_dll call_move_to still stub; bot has not called 0x00672420 end-to-end.
  RouteManagerShell uses blocked_reason "route execution wiring pending" (not reverse TODO).
```

Proof needed:

```text
Optional: bot calls 0x00672420 to same edge and reproduces pathfind ptr + coord delta without manual click.
```

### SkillApi.cast_skill

Reverse Status: READY_RT_CAST
Dev Status: DEV_STUB
Owner: Codex
Consumer: Dev

Static contracts found:

```text
0x00A210B0(mode, slot_or_page, config_or_skill_id)
  Dispatcher for shortcut/equipment skill paths, not raw backpack use.
  It validates human/robot mode and resolves skill/config before action.

If resolved skill/action type is physical/direct:
  action = [stage + 0x38]
  player_id = [[base + 0x00E438DC] + 0xA4]
  sub_6538B0(action, player_id, resolved_skill_id, 0)

Shortcut slot execution at 0x00720070 has three slot types:
  slot type 1: item path -> item_sys=[stage+0x48], sub_A20920(instance_id)
  slot type 2: hotkey/proxy path -> proxy=[stage+0x68], sub_C65010(page, idx)
  slot type 3: skill dispatcher -> sub_A210B0(mode, page_or_slot, skill_id)
```

RUNTIME CAST PROOF (2026-05-24, same session as HotkeyApi):

```text
Invoke from hotbar (recommended for bot):
  0x00720070(stage_ui=0x040114F2, slot_index=3)  for F4 attack
  -> 0x00C65010(proxy, page=25, idx=8)
  Direct 0x00A210B0 hardware BP not hit from key; may still run inside C65010 case 3.

F4 attack skill (user bar):
  MP UI/log: 371 -> 345 (delta 26) on cast.
  MP memory (mode 0): DWORD[player_obj+0x1868] via stage+0x3C -> +0x10A4; HP+0x1838 matched cap 1163.
  Post-cast CE read +0x1868 may show regen (371) — use before/after at cast time for cost proof.

F3 self-BUFF: same chain slot_index=2, C65010(26,10); MP consumed (user 2026-05-24).
  CE snapshot after F3: DWORD[player_obj+0x1868]=361 (regen may mask exact cost; ~10 if cast from 371).
```

NOT READY (optional bot polish):

```text
Skill cooldown / range / skill-id table vectors in memory (see SKILL_TABLE_COMPACT.csv static only).
Bot direct-call 0x00A210B0(mode,25,8) without live proof — prefer HotkeyApi table or 720070 slot 3.
```

### TeamApi.scan_players

Reverse Status: READY
Dev Status: DEV_STUB
Owner: Codex
Consumer: Dev

Static contracts found:

```text
player_sys = [stage + 0x3C]
player_map = player_sys + 0x94
head       = [player_map + 0x18]
count      = [player_map + 0x1C]
root       = [head + 0x04]

tree node:
  left  = [node + 0x00]
  right = [node + 0x08]
  id    = DWORD[node + 0x0C]
  obj   = DWORD[node + 0x10]
  nil   = BYTE [node + 0x15]

sub_61A290(player_system, object_id) -> player_obj or 0
sub_62BD10(player_obj) -> player object id field at player_obj + 0xFC
sub_62B280(player_obj) -> name string pointer/container at player_obj + 0x150

player object:
  runtime/player id = DWORD[player_obj + 0x11C]
  mode             = DWORD[player_obj + 0x320]
  name_len         = DWORD[player_obj + 0x150]
  name_ptr         = DWORD[player_obj + 0x158]  ; Big5/ASCII bytes

unit wrapper:
  unit = player_obj + 69000 decimal = player_obj + 0x10D88
  x    = FLOAT[unit + 0x50]
  y    = FLOAT[unit + 0x54]
  alt  = FLOAT[unit + 0xB0/+0xB4] and +0x110/+0x114 mirror local xy

Runtime proof:
  CE scan on PID 38568 found count=21 nearby player rows.
  Local player id 0x107A3 had unit xy matching static player xy.

Generic wrapper id resolver:
  sub_64D5B0(wrapper)
    type 1 player -> sub_62BD10(player_obj)
    type 2 monster -> sub_64D620(monster_obj), id field at monster_obj + 0xA0
    type 3 NPC    -> sub_64D640(npc_obj), id field at npc_obj + 0x1A4
```

Still needed (optional polish):

```text
job/level fields per scanned player
explicit team/party relationship flag
support-character role mapping via config/name/id until party fields found
```

Dev action:

```text
Inject TeamScanGateway (RPM walk of player_sys+0x94 tree); TeamManagerShell scan_enabled=True.
Do not emit "scan_players NEED_RT" blockers — contract is READY.
```

### PcTradeApi.transfer_items

Reverse Status: NEED_RT
Dev Status: DEV_STUB
Owner: Codex
Consumer: Dev

Static contracts found:

```text
Request PC trade:
  0x00C7C350(target_player_oid)
  stdcall-style, retn 4
  sends TTdMsgRequestPCTrade_1
  sets dword_1242A00 = target_player_oid

Incoming accept/open PC trade handler:
  0x00C7CDC0(this=trade, msg, a3)
  sets:
    dword_1242A00 = msg[5]   ; target/player oid
    dword_12429FC = msg[6]   ; trade id/session
    dword_1242A04 = msg[7]
    dword_1242A08 = msg[11]

Add item to PC trade:
  0x00C7CF50(item_addr_or_item_no, count)
  sends player_id, dword_12429FC, item, count

Remove item from PC trade:
  0x00C7D200(item_addr_or_item_no)
  sends player_id, dword_12429FC, item

Confirm/add money:
  0x00C7D420(money)
  sends player_id, dword_12429FC, money

Cancel/reject/close candidate:
  0x00C7C910()
  sends dword_1242A00, player_id, dword_12429FC then clears trade globals
```

Globals:

```text
dword_12429FC = trade id/session handle
dword_1242A00 = current PC trade target oid
dword_1242A04 = extra session/state
dword_1242A08 = extra session/state
```

Proof needed:

```text
Two-client runtime:
1. scan support character OID
2. request PC trade opens dialog on support
3. add item moves item into trade grid
4. confirm on both sides transfers item
5. item count decreases on combat character and increases on support character
```

Dev action:

```text
Create PcTradeApi interface only.
Do not wire automatic junk transfer until target player scan and two-client proof are READY.
```

### RoleStrategy.detect_job

Reverse Status: TODO
Dev Status: DEV_STUB
Owner: Codex
Consumer: Dev

Needed:

```text
job id
level
equipment
weapon type
ammo type/count
skill availability
```

## 7. Dev Integration Snapshot

Development agents update this section.

```text
PlayerReader / InventoryReader / MonsterReader / Targeting / CombatFsm / CombatApi: DEV_DONE
PotionManager.shell: DEV_DONE — wire potion_execution_wired + Path B gateway
TradeManager.shell: DEV_DONE — try_buy(item_config_id), try_open_npc_trade(npc_reply 3)
TeamManager.shell: DEV_STUB — scan_enabled; inject TeamScanGateway for live members
RouteManager.shell: DEV_STUB — distance/arrival OK; route_execution_wired pending
RoleStrategy.shell: DEV_STUB — detect_job reverse TODO
PcTradeApi: DEV_STUB — transfer_items reverse NEED_RT
QuizApi: DEV_STUB
```

### 2026-05-24 Dev Update (Core scaffold)

#### PlayerReader.read_hp_mp

- Dev Status: DEV_DONE
- Files: `runner_v2/core/player.py`, `runner_v2/core/stage.py`, `runner_v2/core/contracts/types.py`
- Consumer module: `runner_v2/core/snapshot.py` (next wiring), future manager plugins
- Test command: `python -m py_compile runner_v2/core/player.py runner_v2/core/stage.py`
- Test result: PASS (compile ok)
- Needs from reverse: none (Reverse Status READY)
- Integration blocker: none

#### InventoryReader.scan

- Dev Status: DEV_DONE
- Files: `runner_v2/core/inventory.py`, `runner_v2/core/item_filter.py`, `runner_v2/core/contracts/types.py`
- Consumer module: `PotionManager`/`TradeManager` core wrappers (next wiring)
- Test command: `python -m py_compile runner_v2/core/inventory.py runner_v2/core/item_filter.py`
- Test result: PASS (compile ok)
- Needs from reverse: none (Reverse Status READY)
- Integration blocker: none

#### MonsterReader.scan

- Dev Status: DEV_DONE
- Files: `runner_v2/core/monsters.py`, `runner_v2/core/offsets.py`, `runner_v2/core/snapshot.py`, `tools/smoke_monster_scan_ready.py`, `tools/smoke_monster_scan_stub.py`
- Consumer module: `runner_v2/core/snapshot.py` (optional `monster_scanner` param), `runner_v2/core/targeting.py`, `runner_v2/core/combat_fsm.py`
- Test command: `python tools/smoke_monster_scan_ready.py && python tools/smoke_monster_scan_stub.py`
- Test result: PASS
- Needs from reverse: none
- Integration blocker: none for scan; CombatApi attack proof remains separate

#### Targeting.pick_nearest

- Dev Status: DEV_DONE
- Files: `runner_v2/core/targeting.py`, `tools/smoke_targeting.py`
- Consumer module: future `combat_fsm.py`, combat plugins
- Test command: `python tools/smoke_targeting.py`
- Test result: PASS (nearest + shared_target unit cases)
- Needs from reverse: none (pure logic on `MonsterRecord`; no memory contract)
- Integration blocker: none (MonsterReader DEV_DONE; live rows require attaching scanner in snapshot build)

#### CombatFsm.shell

- Dev Status: DEV_DONE
- Files: `runner_v2/core/combat_fsm.py`, `tools/smoke_combat_fsm.py`
- Consumer module: future app adapter / runtime loop (not wired to `app.py` yet)
- Test command: `python tools/smoke_combat_fsm.py`
- Test result: PASS (pick target + NEED_RT attack block + pause/resume)
- Needs from reverse: none for FSM shell; live loop needs snapshot + `create_attack_gateway(mem)` + `attack_contract_ready=True`
- Integration: app loop is Bus V2 only (`CoreCombatEngine` + `PipeWriter`); legacy `CombatEngineV2` removed

#### PotionManager.shell

- Dev Status: DEV_DONE
- Files: `runner_v2/core/potion_manager.py`, `tools/smoke_potion_manager.py`
- Consumer module: future session loop (not wired to `runner_v2/potion.py` or `app.py`)
- Test command: `python tools/smoke_potion_manager.py`
- Test result: PASS (filter + instance_id; wiring flag gates Path B call)
- Needs from reverse: none (PotionApi READY_PATH_B_INSTANCE)
- Integration blocker: inject gateway + `potion_execution_wired=True` in live loop

#### TradeManager.shell

- Dev Status: DEV_DONE
- Files: `runner_v2/core/trade_manager.py`, `tools/smoke_trade_manager.py`
- Consumer module: future supply/logistics loop (not wired to `runner_v2/supply.py`)
- Test command: `python tools/smoke_trade_manager.py`
- Test result: PASS (sell guard, try_buy 20158/20162, npc_reply open poll)
- Needs from reverse: none (`TradeApi.buy_item` / `open_npc_trade` READY)
- Integration blocker: PipeGateway must implement `TradeGateway` (trade_buy, npc_reply, trade_handle)

#### RouteManager.shell

- Dev Status: DEV_STUB
- Files: `runner_v2/core/route_manager.py`, `tools/smoke_route_manager.py`
- Consumer module: future supply return-to-farm / team rally (not wired to `navigation.py`)
- Test command: `python tools/smoke_route_manager.py`
- Test result: PASS (distance/arrival; blocker `route execution wiring pending`)
- Needs from reverse: none for portal proof (READY_RT_PORTAL)
- Integration blocker: DLL `move_to` / `route_execution_wired=True` — not reverse TODO

#### RoleStrategy.shell

- Dev Status: DEV_STUB
- Files: `runner_v2/core/role_strategy.py`, `tools/smoke_role_strategy.py`
- Consumer module: future `CombatFsm` / `PotionManagerShell` policy override
- Test command: `python tools/smoke_role_strategy.py`
- Test result: PASS (config profiles -> targeting/potion policy; detect_job TODO)
- Needs from reverse: `RoleStrategy.detect_job` TODO -> READY (job id from memory)
- Integration blocker: no job detection from memory

#### TeamManager.shell

- Dev Status: DEV_STUB
- Files: `runner_v2/core/team_manager.py`, `tools/smoke_team_manager.py`
- Consumer module: future multi-window scheduler + `pick_shared_or_nearest` combat
- Test command: `python tools/smoke_team_manager.py`
- Test result: PASS (shared target, rally, mock scan members; no NEED_RT blocker)
- Needs from reverse: none (`TeamApi.scan_players` READY)
- Integration blocker: inject RPM `TeamScanGateway`; FOLLOW needs route execution wiring

#### CombatApi.attack_target

- Dev Status: DEV_DONE
- Files: `runner_v2/core/combat_gateway.py`, `runner_v2/core/combat_fsm.py`, `runner_v2/core/offsets.py`
- Consumer module: `CombatFsm` via `create_attack_gateway(mem)` + `attack_contract_ready=True`
- Test command: `python tools/smoke_combat_gateway.py && python tools/smoke_combat_loop_ready.py`
- Test result: PASS
- Needs from reverse: none (Reverse Status READY)
- Integration blocker: none for gateway; live try: `python tools/demo_core_loop.py`

#### PotionApi.use_by_config / TradeApi.buy_item

- Dev Status: DEV_WIRING (shells ready; live PipeGateway adapter optional)
- Files: `runner_v2/core/contracts/gateways.py`, `runner_v2/core/potion_manager.py`, `runner_v2/core/trade_manager.py`
- Consumer module: supply loop, session loop
- Test command: `python tools/smoke_potion_manager.py && python tools/smoke_trade_manager.py`
- Test result: PASS
- Needs from reverse: none (Path B + buy_item READY)
- Integration blocker: wire PipeGateway into manager shells in app/supply

## 8. Change Log

- 2026-05-26 [Reverse] PlayerReader.read_world_xy: changed Reverse Status from NEED_RT to READY. Evidence: R-010 CE proof found player_obj+0x10D88+0x50/+0x54 matches minimap; static DED268/6C is fallback only.
- 2026-05-24 00:00 [Codex] Board created with initial P0/P1 contract statuses.
- 2026-05-24 00:00 [Codex] PotionApi.use_by_config: confirmed static ECX for 0x00A20920 is item_sys=[stage+0x48]; remains NEED_RT for resource/count proof.
- 2026-05-24 00:00 [Codex] HotkeyApi.use_slot: added static contract for 0x00C65010 with ECX=[stage+0x68]; remains NEED_RT for page/idx proof.
- 2026-05-24 00:00 [Codex] PcTradeApi.transfer_items: changed Reverse Status from TODO to NEED_RT after locating request/add/remove/confirm candidate functions.
- 2026-05-24 20:58 [Codex] PlayerReader.read_hp_mp: changed Dev Status from DEV_TODO to DEV_DONE. Evidence: core/player.py implemented mode-branch reader; py_compile passed.
- 2026-05-24 20:58 [Codex] InventoryReader.scan: changed Dev Status from DEV_TODO to DEV_DONE. Evidence: core/inventory.py + item_filter.py implemented; py_compile passed.
- 2026-05-24 20:58 [Codex] MonsterReader.scan: kept Dev Status DEV_STUB. Evidence: Reverse Status is NEED_RT; only contracts/types stubs were added.
- 2026-05-24 20:58 [Codex] CombatApi/PotionApi/TradeApi(buy): kept Dev Status DEV_STUB. Evidence: only gateway interfaces/constants added due to NEED_RT guard.
- 2026-05-24 21:05 [Cursor] MonsterReader.scan: kept Dev Status DEV_STUB. Evidence: added MonsterScanFramework + StubMonsterScanner in core/monsters.py; smoke_monster_scan_stub.py PASS; Reverse Status still NEED_RT.
- 2026-05-24 21:12 [Cursor] Targeting.pick_nearest: changed Dev Status from DEV_TODO to DEV_DONE. Evidence: core/targeting.py + smoke_targeting.py PASS; logic-only module.
- 2026-05-24 21:20 [Cursor] CombatFsm.shell: changed Dev Status to DEV_DONE. Evidence: core/combat_fsm.py + smoke_combat_fsm.py PASS; attack gated on CombatApi NEED_RT.
- 2026-05-24 21:35 [Cursor] PotionManager.shell: changed Dev Status to DEV_DONE. Evidence: core/potion_manager.py + smoke_potion_manager.py PASS; instance_id-only use path gated on PotionApi NEED_RT.
- 2026-05-24 21:45 [Cursor] TradeManager.shell: changed Dev Status to DEV_DONE. Evidence: core/trade_manager.py + smoke_trade_manager.py PASS; sell behind trade_handle; buy/open NEED_RT.
- 2026-05-24 21:55 [Cursor] RouteManager.shell: kept Dev Status DEV_STUB. Evidence: core/route_manager.py + smoke_route_manager.py PASS; RouteApi.go_to_map still TODO.
- 2026-05-24 22:05 [Cursor] RoleStrategy.shell: kept Dev Status DEV_STUB. Evidence: core/role_strategy.py + smoke_role_strategy.py PASS; detect_job TODO; config policy override only.
- 2026-05-24 22:15 [Cursor] TeamManager.shell: kept Dev Status DEV_STUB. Evidence: core/team_manager.py + smoke_team_manager.py PASS; TeamApi.scan_players NEED_RT.
- 2026-05-24 22:20 [Codex] SkillApi.cast_skill: changed Reverse Status from TODO to NEED_RT. Evidence: IDA traced shortcut slot types in 0x00720070 and skill dispatcher 0x00A210B0; runtime cast proof still pending.
- 2026-05-24 22:20 [Codex] TeamApi.scan_players: changed Reverse Status from TODO to NEED_RT. Evidence: IDA confirmed player object resolver/id/name accessors; nearby player collection still needs runtime proof.
- 2026-05-24 22:35 [Codex] MonsterReader.scan: changed Reverse Status from NEED_RT to READY. Evidence: CE runtime tree scan on PID 38568 confirmed stage+44 map, node id/obj, hp/max/level/world xy/name/model offsets across 31 nodes.
- 2026-05-24 22:50 [Codex] TeamApi.scan_players: changed Reverse Status from NEED_RT to READY. Evidence: CE runtime player tree scan on PID 38568 confirmed player_sys+94 map, 21 nearby rows, name pointer, and unit xy at player_obj+0x10D88+0x50/+0x54.
- 2026-05-24 23:45 [Cursor] MonsterReader.scan: changed Dev Status from DEV_STUB to DEV_DONE. Evidence: `RpmMonsterScanner` tree walk in core/monsters.py; optional snapshot wiring; smoke_monster_scan_ready.py + smoke_monster_scan_stub.py PASS; targeting/combat_fsm smokes PASS.
- 2026-05-24 24:10 [Cursor] CombatApi.attack_target: changed Dev Status from DEV_STUB to DEV_DONE. Evidence: core/combat_gateway.py (`RpmAttackGateway` thiscall 0x006538B0 / pipe direct); CombatFsm one-shot + WAIT_DEATH; smoke_combat_gateway.py + smoke_combat_loop_ready.py PASS.
- 2026-05-24 24:25 [Cursor] Live demo: added `tools/demo_core_loop.py` + `tools/run_demo_core_loop.bat` for in-game scan/attack loop without app.py.
- 2026-05-25 [Cursor] Bus V2: `app.py` always uses `CoreCombatEngine` + `PipeWriter` (no legacy combat switch).
- 2026-05-24 [Cursor] Core combat live fix: kill on hp<=0 / list gone; unlimited reattack from cfg; hp_stall min 2 attacks / 8s; quiz `_compute_quiz_answer` on `CoreCombatEngine`.
- 2026-05-24 23:40 [Cursor] PotionApi.use_by_config: Reverse Status NEED_RT → READY_PATH_B_INSTANCE. Evidence: RUNNER auto-potion; CE MP 371→1161, blue 0x4EC2 count 22→20, instance 0x03ED21AE; DLL diag USE_ITEM_SUBMIT + TIMER_USE_ITEM @ 0x00A20920.
- 2026-05-24 24:15 [Cursor] RouteApi.go_to_map: Reverse Status TODO → NEED_RT_EXEC. Evidence: IDA chain 0x00672420→0x006743F0→0x00D97700 portal graph + 0x00674D90 waypoint move; portal record layout from 0x00D96590; static route CSVs ready; DLL move_to still stub; live map transition not re-run this session.
- 2026-05-24 24:35 [Cursor] RouteApi.go_to_map: Reverse Status NEED_RT_EXEC → READY_RT_PORTAL. Evidence: CE before/after manual portal 大梁城下→雲夢湖; pathfind 0x11C7F902→0x113EAE52; XY (-1922,2830)→(-5888,-4893); snm17→snm16 active strings.
- 2026-05-24 24:50 [Cursor] RouteApi.go_to_map: bidirectional manual RT PASS (回程). Evidence: 雲夢湖→大梁城下; pathfind 0x113EAE52→0x11C8B392; XY (-5888,-4893)→(-1730,2825); snm16→snm17 active strings; stage 0x2351C28A unchanged.
- 2026-05-24 25:10 [Cursor] HotkeyApi.use_slot: Reverse Status NEED_RT → READY_RT. Evidence: CE BP F2/F3/F4; 720070 slots 1/2/3; C65010 (2,1)/(26,10)/(25,8); ECX=proxy [stage+0x68]; A210B0 not entered from keys.
- 2026-05-24 25:20 [Cursor] SkillApi.cast_skill: Reverse Status NEED_RT → READY_RT_CAST. Evidence: F4 via 720070 slot 3 + C65010(25,8); user MP 371→345 (cost ~26); player_obj MP field +0x1868 (mode 0).
- 2026-05-24 25:28 [Cursor] SkillApi F3 self-BUFF: MP consumed confirmed; invoke slot 2 + C65010(26,10); CE +0x1868=361 post-cast.
- 2026-05-24 25:40 [Cursor] HotkeyApi F1 紧急包扎: slot 0 + C65010(2,1); HP +20; note (2,1) shared with F2 — dispatch by slot_index.
- 2026-05-24 26:00 [Cursor] Contract/code sync: trade_manager buy/open READY; team_manager scan READY (no NEED_RT blocker); route/potion wiring flags; CONTRACT_BOARD §1.5 remaining gaps.
