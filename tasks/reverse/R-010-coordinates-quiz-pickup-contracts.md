# R-010 Coordinates / Quiz / Pickup Contracts

Owner: Cursor-Reverse Agent

Do not modify runtime code in this task (evidence + task status only).

**Last updated:** 2026-05-26

## Goal

Close the current contract gaps that block stable automation.

---

## P0. Player Coordinate Contract 鈥?**READY**

Problem (resolved):

Runtime could read wrong player XY (e.g. `player_obj+0x2F08` or stale assumptions about `DED268`), making monsters look out of radius.

Evidence:

- User CE (2026-05-26): minimap matches **B** and **C**; values identical.
- Pointer chain confirmed: `[[game_m2.exe+0xE3DEB4]+0x3C]+0x10A4` 鈫?`player_obj`.
- `player_obj+0x2F08` does **not** match minimap on player object (monster `obj+0x2F08` still valid for mobs).
- `static_ded268/6c` = same floats as `player_obj+0x10D88+0x50/54` on tested map (display/cache mirror of unit coords).

Deliverable:

```text
Status: READY
player_x offset: player_obj + 0x10D88 + 0x50  (unit world X)
player_y offset: player_obj + 0x10D88 + 0x54  (unit world Y)
fallback:       game_m2.exe + 0x00DED268 / +0x00DED26C (same values as unit on RT sample)
coordinate system proof: B/C match minimap; monster distance uses monster_obj+0x2F08 vs player unit+0x50 (same world family per CONTRACT_BOARD TeamApi RT)
maps tested: 1 (user current map, 2026-05-26) 鈥?optional: re-run Lua on 2 more maps after teleport; if B鈮燙 after map change, prefer B only
```

Detail: `reverse/evidence/player_world_coords.md`

Dev note (out of scope for reverse): Runner/DLL aligned to unit path only; log `source=player_obj_unit_10d88` or `static_ded268`.

---

## P1. Quiz True-Active Contract 鈥?**PARTIAL** (evidence 2026-05-26)

Problem:

`anti_ptr != 0` is **not** quiz-active (persistent object). Residual countdown / missed hook 鈫?`a2=0` pauses or wastes cycles.

Evidence doc: **`reverse/evidence/quiz_true_active.md`**

Deliverable:

```text
Status: PARTIAL
true_active condition: UI visible AND DWORD[anti + 0x38C] > 0  (NOT anti_ptr alone; 38C alone can stale after submit)
true_active UI visible: anti child visibility from 7497D0/749860 path; live proof saw child+0x2F=0 while 38C stayed 2
answerable condition: true_active AND (a2>0 && op>0 && op<=4) from hook/capture OR quiz_text parse(anti+0x378)
operand source (priority): READ_QUIZ_CAPTURE (g_quiz_new one-shot @ hook 0x3498F0) 鈫?QUIZ_STATE fields 鈫?RPM text anti+378
NO_QUIZ condition: UI hidden OR [anti+0x38C]==0; pipe anti_ptr=0 when pipe path is available; raw resolve_anti() still non-zero
residual-clear proof: cd==0 clears DLL globals; RESIDUAL=cd>0 without operands 鈫?no pause (QuizService 2.5s quarantine)
failure mode: hook not armed before popup -> a2=0 while cd>0; 38C can linger after hide(749860) and was observed stale at 2
acceptance: 1s operands PARTIAL (hook timing); post-close NO_QUIZ PARTIAL until UI-visible predicate is integrated; anti-only pause forbidden READY in contract
```

Open RT: `reverse/evidence/quiz_true_active_live_proof.md` -> **2026-05-26 PARTIAL**. Popup observed, but CE hook missed operands and post-submit UI hidden while `anti+0x38C` stayed 2.

---

## P2. Pickup Stability Contract 鈥?**PARTIAL** (R-008 done 2026-05-26)

Detail: `reverse/evidence/pickup_contract.md`

Problem:

Pickup can freeze the game when enabled.

Required evidence:

- Confirm pickup function address and parameters.
- Confirm required thread context: `PIPE_THREAD_SAFE` or `MAIN_THREAD_REQUIRED`.
- Confirm whether ground item object/id becomes invalid after scan.
- Confirm safe timeout/failure behavior.

Deliverable:

```text
Status: PARTIAL
function/RVA: Ground take ~0x006219F0 (ITEM_PICKUP_FUNC / GroundPickupCall.TAKE_GROUND_ITEM_RVA)
params: ground item id (from memory scan / pipe cmd payload) 鈥?invalid id 鈫?no-op or exception (static audit)
thread requirement: MAIN_THREAD_REQUIRED 鈥?M2_CMD_GROUND_PICKUP 鈫?pipe_submit_main_cmd 鈫?TimerProc 鈫?timer_do_pickup
freeze risk: medium 鈥?user reports freeze when pickup enabled; not fully reproduced with call stack in repo
safe retry/cooldown rule: keep auto_pickup_enabled=false by default (CURRENT.md); cooldown via pickup_helper config; no parallel pickup on pipe thread
```

Open for RT: `tasks/reverse/R-008-pickup-stability-contract.md` 鈥?ground id lifecycle, return codes, freeze repro log.

Detail: `current_memory_contracts.md` 搂 Pickup (ground item).

---

## Rollup

| Track | Status | Blocks automation? |
|-------|--------|-------------------|
| P0 Coordinates | **READY** | No (contract closed; optional multi-map CE) |
| P1 Quiz true-active | **PARTIAL** | Yes 鈥?residual pause / a2=0 / pipe submit unproven |
| P2 Pickup | **PARTIAL** | Yes 鈥?keep pickup off until R-008 RT |

## Output Location

- Player: `reverse/evidence/player_world_coords.md`
- Quiz true-active: `reverse/evidence/quiz_true_active.md`
- Quiz live proof: `reverse/evidence/quiz_true_active_live_proof.md`
- Pickup: `reverse/evidence/pickup_contract.md`
- Summary: `reverse/evidence/current_memory_contracts.md` 搂 R-010
