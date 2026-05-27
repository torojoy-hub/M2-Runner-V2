# D-001 Config Freeze Audit

Owner: trae-Deepseek

Do not add new runtime features.

## 2026-05-26 Route Override

The earlier "all state-changing commands through TimerProc" conclusion is superseded for **attack only**.

Current authority: `tasks/cursor/CURRENT.md`.

Final route:

```text
Attack                  -> legacy pipe-thread direct (`M2_CMD_ATTACK_DIRECT_NOW`)
Potion / trade / NPC     -> TimerProc/main-thread queue
Pickup                   -> disabled by default until isolated READY proof
Quiz input/confirm       -> keyboard/UI path unless separately proven
```

Do not ask Cursor to keep attack inside TimerProc.

## Goal

Create `docs/DEEPSEEK_INTEGRATION_AUDIT.md` (v2 completed).

## Check

1. Which UI/config features are enabled by default.
2. Whether any `NOT_READY` feature is connected to the main loop.
3. Whether potion/quiz/sell have safe switches.
4. Whether `app.py` is calling low-level reverse addresses directly.
5. Whether default runtime depends on YOLO/VU/OCR.

## v2 delta

- Added **audit 0**: DLL game function routing (TimerProc vs pipe thread) + Runtime thread safety column.
- Corrected potion.py description: use_item_self/action now goes through DLL pipe → TimerProc (not PostMessage).
- Added **audit 6**: `is_dead()` debounce logic review.
- Added **audit 7**: unresolved issues list.
- **Defaults recommended**: `auto_potion_enabled=false`, `dialog_auto_answer_enabled=false`, `auto_pickup_enabled=false`.

## Files read (v2)

- `m2_attack_dll/m2_attack_dll.c` — full TimerProc refactor diff
- `m2_attack_dll/m2_attack_dll.h` — unified BUSY/DONE state machine
- `runner_v2/process_memory/scan.py` — `is_dead()` debounce
- `runner_v2/process_memory/types.py` — `_dead_confirm_state`
- `runner_v2/core/combat_fsm.py` — minor int() fix
- `runner_v2/config.py` — `monster_dead_confirm_reads: 3`
- `runner_v2/potion.py` — verified pipe path, no PostMessage
- `runner_v2/pipe_gateway.py` — verified use_item_self/action pipe routes
