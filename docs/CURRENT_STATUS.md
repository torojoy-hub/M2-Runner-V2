# Runner V2 Current Status

Last updated: 2026-05-27

## Current Rule

No more patch stacking. Development is now status-gated by subsystem:

1. Freeze a stable baseline.
2. Define one mainline path.
3. Mark old paths as EXPERIMENT or DEPRECATED.
4. Prove runtime readiness with real game tests.
5. Do not call a module RUNTIME_READY from smoke tests alone.

Runtime defaults must stay pure memory / DLL pipe / verified RPM contracts. YOLO, VU, OCR, lock-only attack, and direct pipe-thread attack are not allowed in the production mainline.

## Global Milestone Status

| Phase | Area | Status | Notes |
|------|------|--------|-------|
| P0 | Attack baseline | ATTACK_BASELINE_READY | `timer_wrapper_0522` mainline ran about 1 hour and was backed up. Not yet general RUNTIME_READY for every map/state. |
| P1 | Memory/DLL contract | PASS_WITH_NOTES | Single production DLL path and route/build/mtime gates established. `pickup_helper` still has one runtime `0x00400000` shellcode exception. |
| P2 | Quiz system | PASS_WITH_NOTES | QuizService mainline documented. Runtime 10-question validation not done. Config has dead/conflicting legacy keys. |
| P3 | Potion system | PASS_WITH_NOTES | PotionManager independent thread documented. Runtime 10-use HP/MP validation not done. |
| P4 | Pickup system | PASS_WITH_NOTES | Mainline and risks documented. Pickup remains disabled for stability; not RUNTIME_READY. |
| P5 | Supply/Trade/NPC | REPLANNING_TO_SCRIPT | Supply, trade, return-home, NPC flow will move into ScriptRuntime. Do not grow SupplyManager into a giant FSM. |
| P6 | Route/map/path | NEEDS_SERVICE_AND_REVERSE | Required for script execution, return to farm, NPC route, and team follow. |
| P7 | Script system | PLANNING_READY | Script planning template exists. D-003 audit PASS. Next: schema + validator + dry-run only. |
| R-011 | Chat/team/scene contracts | REQUIREMENTS_READY | Reverse shopping list exists at `reverse/evidence/chat_team_contract_requirements.md`. Runtime not implemented. |

## Current Stable Baseline

| Item | Value |
|------|-------|
| Baseline name | Normal runtime about 1 hour |
| Backup | `backups/RUNNER_V2_2026-05-26_23-41-06_正常运行1小时` |
| Attack path | `timer_wrapper_0522` |
| Attack command | `M2_CMD_ATTACK` |
| DLL route expected | timer / M2_CMD_ATTACK / wrapper |
| Rate limit | 800 ms / 30 per minute |
| Direct attack | Deprecated for Python runtime |
| Pickup | Disabled |
| Quiz | Architecturally documented, not runtime ready |
| Potion | Architecturally documented, not runtime ready |
| Supply | To be replaced by script-level flow |

## Status Definitions

| Status | Meaning |
|--------|---------|
| ARCH_READY | Mainline architecture is defined or connected, but real game runtime validation is incomplete. |
| RUNTIME_READY | Real game validation has passed the documented criteria. |
| ATTACK_BASELINE_READY | Attack-only baseline is stable enough to protect as the current floor. |
| PASS_WITH_NOTES | Audit accepted with documented non-blocking exceptions. |
| REQUIREMENTS_READY | Requirements/evidence shopping list is ready; runtime contract still missing. |
| REPLANNING_TO_SCRIPT | Existing logic must be moved into the script layer instead of expanded in place. |
| NEEDS_SERVICE_AND_REVERSE | Needs both service design and memory/DLL/route contracts. |
| EXPERIMENT | Exists only for tools/smoke/reverse exploration, not production. |
| DEPRECATED | Must not be used by mainline runtime. |

## Current Architecture Direction

Final layering:

```text
UI / ScriptEditor
  -> ScriptRuntime
  -> Orchestrator / ServiceManager / PauseTokenManager
  -> Combat / Quiz / Potion / Pickup / Route / NPC / Trade / PlayerTrade / Chat / Team services
  -> Memory / Pipe / DLL contracts
```

Script layer owns流程:

- return home
- route to NPC
- player-to-player trade
- buy/sell
- route back to farm
- combat on/off
- 30-second no-action watchdog

Service layer owns原子动作:

- move to target
- talk to NPC
- buy/sell item
- open/confirm player trade
- read chat/team state
- start/stop combat

## Current Script Planning Decisions

| Decision | Current answer |
|----------|----------------|
| Script file style | YAML-like structured DSL |
| Editor display | Chinese command names |
| Saved command names | English internal commands |
| Variables | User-defined text/number variables; no item ID mapping required in v1 |
| Item count trigger | Resolve variable value to item display name, then count by inventory name |
| Trigger format | Structured conditions, no free-form `eval` |
| Watchdog | Default 30 seconds no action -> `restart_script` |
| Sell/trade safety | v1 only explicit `sell_list` / `give_list`; no automatic junk judgment |
| Real execution | Not in P7-B; first implement parser/validator/dry-run only |

Example user-facing concept:

```text
变量：
  红药 = 天仙露
  蓝药 = 大鸡腿

触发器：
  当【红药】数量 < 5 时：
    执行【回城】
```

Internal structured script:

```yaml
vars:
  红药: 天仙露
  蓝药: 大鸡腿

triggers:
  - when:
      type: item_count
      item_var: 红药
      op: "<"
      value: 5
    do:
      - go_home:
          method: hotkey
```

## Team / Chat Cooperation Plan

Target scenario:

```text
Leader says: 祭祀,跟我来[-3717,3320]
Priest reads it, follows the coordinate, then reports ready.
Leader waits until priest is nearby, then continues.
```

Required future services:

| Service | Responsibility | Status |
|---------|----------------|--------|
| ChatService | Read/send chat, sender, channel, command text | NEED_REVERSE |
| TeamService | Team member name/id/job/position/distance/leader | NEED_REVERSE |
| RouteService | Move to coordinate/player/NPC | NEEDS_SERVICE_AND_REVERSE |
| PlayerTradeService | Player trade open/put/confirm/done | NEED_REVERSE |
| ScriptRuntime | Listen triggers, variables, watchdog, step progression | P7-B pending |

## Immediate Next Work

### Cursor

Do P7-B only:

1. `runner_v2/script/` schema/parser/validator/dry-run.
2. `docs/SCRIPT_COMMANDS.md`.
3. Examples for supply, priest follow, leader wait, player trade A/B.
4. `tools/smoke_script_schema.py`.
5. No DLL, no RPM, no PostMessage, no runtime execution, no app.py main loop changes.

### Reverse Agent

Use `reverse/evidence/chat_team_contract_requirements.md` as the shopping list. No runtime changes yet.

Priority after script dry-run:

1. Chat recent message / sender / channel.
2. Team member list / role / coordinate / distance.
3. Current scene/map and route/path execution.
4. Player trade window/open/put/confirm/done.

### DeepSeek / Gemini

Audit only:

1. Script layer does not call DLL/RPM/keyboard/mouse directly.
2. No `eval`.
3. Trigger conditions are structured.
4. Chinese command mapping is clear.
5. Player trade and sell rules are explicit lists, not auto-junk logic.

## Blockers / Notes

| Area | Note |
|------|------|
| Pickup | Blocks RUNTIME_READY until shellcode `0x00400000` path is removed or permanently disabled. |
| Quiz | Needs real game 10-question run before RUNTIME_READY. |
| Potion | Needs real game 10-use HP/MP validation before RUNTIME_READY. |
| Supply | Do not expand SupplyManager; move process logic into scripts. |
| Map-switch IDLE | Not blocking now; future script watchdog handles 30s no-action restart. |
| DLL tests | Any `WARN already_injected` invalidates DLL test evidence. Restart game and reinject. |

