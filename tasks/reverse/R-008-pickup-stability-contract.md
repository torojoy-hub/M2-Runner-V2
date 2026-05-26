# R-008 Pickup Stability Contract

Owner: Cursor-Reverse Agent

Do not modify runtime code.

**Completed:** 2026-05-26  
**Final status:** **`PARTIAL`**

## Goal

Determine whether automatic pickup can be made stable without freezing the game.

## Scope

- Confirm ground item structure.
- Confirm ground id lifecycle.
- Confirm pickup function/RVA and parameters.
- Confirm whether pickup must run through TimerProc/main thread.
- Confirm return value meaning.
- Confirm failure cases: item gone, too far, bag full, invalid id.

## Findings

Full evidence: **`reverse/evidence/pickup_contract.md`**

### Deliverable

```text
Status: PARTIAL
function/RVA: ItemSystem_TakeGroundItem 0x006219F0 (thiscall ECX=itemSys, arg=ground_id)
              ItemSystem_SendGrabItem    0x00621ED0 (low-level; bot must not call directly)
params: ground_id = DWORD[ground_entry + 0x00]; itemSys = [stage + 0x48]
thread requirement: MAIN_THREAD_REQUIRED — M2_CMD_GROUND_PICKUP → pipe_submit_main_cmd → TimerProc → timer_do_pickup
ground_id lifecycle: valid while node in itemSys+0x118 list; stale after server remove or failed pick; itemSys+0x134 pending cache
return values: TakeGroundItem → 1 if SendGrabItem called, 0 on all guard failures; async inventory confirm separate
failure modes: invalid id, too far (dist²>225000), dead, owner, bind dialog (return 0), bag full (async); pipe rsp.ok ≠ item gone
freeze risk: medium — user reports with auto pickup; shellcode/main-thread misuse documented; current DLL uses TimerProc only; no freeze call stack in repo
safe retry/cooldown rule: auto_pickup_enabled=false default; pickup_debug.py for manual; max 3 tries, blacklist 600s, rescan verify, idle-only
```

## Why not READY

1. No production E2E log proving stable auto loop under combat + quiz.
2. Bind-item confirm path opens UI — bot does not handle.
3. Pipe `result=1` on TimerProc OK does not equal engine pickup success — relies on rescan heuristic.
4. Freeze root cause not captured at failure time.

## Why not NOT_READY

Static contract sufficient for **manual / limited** pickup via existing pipe + debug tool; thread model and offsets confirmed (IDA + CE 2026-05-22).

## Output

- [x] `reverse/evidence/pickup_contract.md`
- [x] `reverse/evidence/current_memory_contracts.md` § R-008

## Open RT (optional)

1. One live session: `pickup_debug.py` → pick → rescan → note `TIMER_MAIN_THREAD` ret and inventory delta.
2. Repro freeze with pickup on + log tail + note combat/quiz state.
3. Confirm bind-item behavior on a known binding drop.
