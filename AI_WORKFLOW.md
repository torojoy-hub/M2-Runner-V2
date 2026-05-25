# RUNNER V2 AI Workflow

Purpose: keep Codex, Cursor, VS Code, DeepSeek, and other coding agents aligned during the M2 Runner V2 rebuild.

This file is the working rulebook for AI-assisted development. Read it before changing code.

## 1. Project Goal

Build a stable M2 pure-memory multi-role automation runner.

Target final shape:

```text
process attach
-> memory/pipe read runtime state
-> role-specific combat strategy
-> monster scan and attack
-> item pickup
-> quiz handling
-> potion and supply decisions
-> route/map movement
-> NPC trade/sell/buy
-> team logistics and player-to-player trade
-> return to target map/spot
-> repeat
```

Long-term target is not a single click bot. It is a multi-character system:

```text
combat characters farm
support/logistics characters sell junk, buy supplies, distribute items
team roles coordinate by map, distance, inventory, and resource state
```

## 2. Source Of Truth

Use these files first, in this order:

```text
MEMORY_REBUILD_PACK/AUTO_REVERSE_REPORT_20260524.md
MEMORY_REBUILD_PACK/docs/MEMORY_BASELINE_REBUILD.md
MEMORY_REBUILD_PACK/README_MEMORY_PACK.md
```

Rules:

```text
If old notes conflict with AUTO_REVERSE_REPORT_20260524.md, trust the newer report.
If code conflicts with confirmed memory docs, trust the docs and verify with IDA/CE.
If a fact is not in the confirmed docs, mark it pending instead of coding it as truth.
```

Do not use these as source of truth:

```text
old app.py architecture
old combat.py architecture
old runner_v2_config.json Chinese labels
temporary DLL names
one-off tool scripts unless the confirmed docs cite them
```

## 3. Non-Negotiable Memory Facts

Do not break these:

```text
stage      = [game_m2.exe + 0x00E3DEB4]
client_ptr = [game_m2.exe + 0x00E438DC]
player_id  = [client_ptr + 0xA4]
action     = [stage + 0x38]
player_sys = [stage + 0x3C]
item_sys   = [stage + 0x48]
trade      = [stage + 0x6C]
```

HP/MP:

```text
player_obj = [[stage + 0x3C] + 0x10A4]
mode       = DWORD[player_obj + 0x320]

if mode == 0:
  hp = DWORD[player_obj + 0x1838]
  mp = DWORD[player_obj + 0x1868]
else:
  hp = DWORD[player_obj + 0x1AD8]
  mp = DWORD[player_obj + 0x1B08]
```

Inventory:

```text
vec         = [stage + 0x48] + 0xA4
begin       = DWORD[vec + 0x0C]
used        = DWORD[vec + 0x10]
stride      = 0xA8
item_addr   = begin + slot * 0xA8
instance_id = DWORD[item_addr + 0x04]
config_id   = DWORD[item_addr + 0x08]
count       = WORD [item_addr + 0x12]
```

Attack:

```text
Use 0x006538B0 as the attack/action core.
Calling convention: thiscall
ECX = action
args = target_id, skill_id_or_0, flag
```

Do not use `0x00692F50` as a raw stdcall attack function.

Potion:

```text
config_id is for scanning/filtering.
instance_id is the item-use lookup key.
Do not pass config_id directly into a use-item call.
```

Trade:

```text
sell = 0x00C78D60(ecx=trade, item_addr, count)
buy  = 0x00C78B00(ecx=trade, shop_item_no_or_idx, count)
trade_handle = DWORD[game_m2.exe + 0x00E429FC]
trade_handle must be non-zero for NPC buy/sell.
```

## 4. Architecture Rule

Keep core logic small and separated.

Recommended new module layout:

```text
runner_v2/
  core/
    offsets.py       # constants only
    process.py       # attach/base/module/pid
    memory_io.py     # RPM/WPM/libmem helpers
    pipe.py          # DLL pipe client
    stage.py         # stage/client/player_id/action/trade pointers
    player.py        # HP/MP/position/current target
    inventory.py     # bag vector and item search
    monsters.py      # monster scan, alive filter, distance sort
    combat.py        # attack_target and combat proof helpers
    loot.py          # ground item scan/pickup
    potion.py        # potion policy and use API wrapper
    trade.py         # NPC trade/buy/sell contracts
    quiz.py          # quiz detect/compute/submit contract
    route.py         # map graph and route planning
    team.py          # team/player coordination, later
    roles.py         # class/job strategy profiles, later
```

Do not put everything back into one large `app.py` or one large `combat.py`.

## 5. Agent Work Rules

Before changing code, write a short local plan:

```text
Goal:
Files to touch:
Files not to touch:
Inputs:
Outputs:
Test command:
```

Change only the module required by the task.

Do not perform broad cleanup while fixing one bug.

Do not rename files or move architecture unless the task is explicitly a refactor task.

Do not edit `release_build/` unless the user explicitly asks for release sync.

Do not commit or push unless the user explicitly asks.

If the worktree is dirty, assume changes belong to another agent or the user.

## 6. Coding Standards

Code symbols should be English.

Documentation can be Chinese.

All memory offsets must live in one offsets module or one clearly named table.

Every remote call wrapper must document:

```text
absolute address
RVA
calling convention
ECX value if thiscall
arguments
preconditions
proof method
```

Example:

```text
attack_target(target_id, skill_id=0):
  addr = game_m2.exe + 0x002538B0
  call = thiscall
  ecx  = action
  args = target_id, skill_id, 0
  proof = target HP decreases
```

## 7. Proof Rules

A feature is not "done" until it has a proof signal.

Use these proof signals:

```text
HP/MP read: value matches visible game UI
inventory read: slots/counts match visible bag
attack: target monster HP decreases or monster death state changes
pickup: item leaves ground and appears in bag/log
potion: HP/MP increases and item count decreases
sell: item count decreases/disappears and money changes
buy: item count increases and money changes
quiz: answer matches computed result and dialog closes
route: map id/scene changes as expected
trade: trade_handle non-zero and transaction OK message/state appears
```

Do not treat these as proof:

```text
current_target changed
animation played
mouse clicked
log says ok=True without runtime state change
function returned non-zero without state change
```

## 8. Current Confirmed Capabilities

Confirmed enough to implement:

```text
attach process
read stage/client/player_id
read HP/MP
read inventory
find items by config_id
find potion instance_id from inventory
read current target
attack via 0x006538B0
sell item when NPC trade is open
buy item when NPC trade is open and shop index is known
quiz arithmetic calculation from function parameters
PathFind static dump direction
```

Confirmed but needs wrapper/runtime polish:

```text
use item / potion
hotkey trigger
NPC trade open
shop item number mapping
route execution
player-to-player trade
team member state
job/skill cooldown and strategy
```

## 9. Current Do-Not-Use List

Do not build new code around these assumptions:

```text
0x00692F50 is stdcall attack
0x00A210B0 is raw backpack use-item
0x00A20920 can use config_id
current_target proves attack
trade buy/sell works when trade_handle == 0
YOLO/VU is required for combat
external mouse click is the primary attack path
```

## 10. Development Phases

Phase 1: pure memory single-character core.

```text
process attach
stage/player/inventory read
monster scan
nearest target
attack via 0x006538B0
pickup whitelist
quiz detect/answer
basic potion policy
```

Phase 2: supply loop.

```text
return town
open NPC trade
sell junk
buy red/blue/ammo/special supply
return target map
```

Phase 3: role strategies.

```text
job detection
skill priority
cooldown/resource checks
melee/ranged/caster behavior
ammo strategy
active/passive monster rules
```

Phase 4: team and logistics.

```text
multi-window attach
team member state
follow/gather
player-to-player trade
combat character transfers junk to logistics character
logistics character sells/buys/distributes supplies
```

Phase 5: robustness.

```text
death recovery
disconnect/relogin hooks
stuck detection
map transition recovery
rate limiting
structured logging
minimal UI
```

## 11. Prompt For Cursor / VS Code

Use this prompt when asking another AI agent to modify code:

```text
You are working on RUNNER V2 rebuild.

Read AI_WORKFLOW.md first.
Then read:
1. MEMORY_REBUILD_PACK/AUTO_REVERSE_REPORT_20260524.md
2. MEMORY_REBUILD_PACK/docs/MEMORY_BASELINE_REBUILD.md

Task:
<write one narrow task here>

Rules:
- Touch only the files needed for this task.
- Do not edit release_build.
- Do not use old app.py/combat.py as architecture truth.
- Do not use 0x00692F50 as stdcall attack.
- Do not pass config_id directly to use-item.
- Every memory call wrapper must include address, calling convention, args, preconditions, and proof method.

Before editing, state:
Goal, files to touch, files not to touch, test command.

After editing, provide:
changed files, diff summary, test result, remaining risk.
```

## 12. MCP (IDA + Cheat Engine)

Cursor uses project MCP config:

```text
.cursor/mcp.json
```

Servers (same as VS Code Roo Cline `mcp_settings.json`):

```text
cheatengine   -> cheatengine-mcp-bridge (read game_m2.exe memory at runtime)
ida_pro_mcp   -> ida_pro_mcp (static disassembly / xrefs in IDA)
```

Before asking the agent to verify offsets or functions:

```text
1. Start game_m2.exe and attach Cheat Engine MCP bridge (CE pipe must be up).
2. Open game_m2.exe in IDA with ida_pro_mcp plugin active.
3. Reload MCP in Cursor: Settings -> MCP -> refresh, or restart Cursor.
```

Use MCP for:

```text
confirm absolute address / RVA / calling convention
read runtime DWORD/struct chains
trace callers and string xrefs in IDA
update MEMORY_REBUILD_PACK/AUTO_REVERSE_REPORT after confirmation
```

Do not treat MCP output as confirmed until it matches `MEMORY_BASELINE_REBUILD.md` rules and has a runtime proof signal (section 7).

