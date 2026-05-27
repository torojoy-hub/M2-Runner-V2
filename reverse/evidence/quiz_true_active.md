# Quiz True-Active Contract (R-010 P1)

**Status:** `PARTIAL` - `anti+0x38C` is not enough by itself; live proof showed UI hidden while 38C stayed 2. Need UI-visible + answerable operands.

**Last updated:** 2026-05-26  
**Scope:** evidence only (no runtime changes in this pass).

---

## Executive summary

| Question | Answer |
|----------|--------|
| What means quiz is really open? | **UI visible AND `DWORD[anti + 0x38C] > 0`**. `anti_ptr` alone is invalid; `38C` alone can stale after submit. |
| Where do `a2/a3/op` come from? | **Primary:** hook at **`0x007498F0`** (`RVA 0x003498F0`) 鈫?DLL `g_quiz_a2/a3/op` + one-shot `g_quiz_new`. **Fallback:** parse rendered text at **`anti+0x378`**. |
| When is it **NO_QUIZ**? | **UI hidden OR `[anti+0x38C] == 0`**. Pipe `M2_STATUS_NO_QUIZ` remains valid when pipe path is available. |
| Why `anti_ptr` misleads | `anti = [gameui+0x478]` is a **persistent** AntiCheat UI object; pointer is valid even with no active question. |
| Acceptance 鈥?s operands鈥?| **PARTIAL:** true if hook armed **before** `7498F0` runs; false if dialog already visible at inject or hook failed. |
| Acceptance residual anti no pause | **READY as policy:** never pause on `anti_ptr` alone; only pause on **UI visible + answerable operands**. |

---

## Object chain (static READY)

```text
stage   = [game_m2.exe + 0x00E3DEB4]
gameui  = [stage + 0x34]
anti    = [gameui + 0x478]          ; TCtAntiCheat / answer-quiz dialog controller
vtable  = [anti]                    ; CE pattern 94 8B FC 00 鈫?0x00FC8B94
```

Ctor / class: `0x00747A20` (`RVA 0x00347A20`).

---

## Field map (anti object)

| Offset | IDA / CE name | Role |
|--------|---------------|------|
| `+0x358` 鈥?`+0x388` | child GUiText / GUiIMEEdit | static chrome + question + input + confirm |
| **`+0x378`** | question text object | rendered expression (`"12 + 3 = ?"` 鈥?; **text fallback** |
| **`+0x384`** | `GUiIMEEdit` | answer input; submit reads via `sub_417600` |
| **`+0x388`** | confirm control id | compared in `sub_749720` |
| **`+0x38C`** | **countdown seconds** | **TRUE-ACTIVE gate**; set in `sub_7498F0` as `countdown_param - 1` |
| **`+0x390`** | tick accumulator | `sub_7496A0`: +=delta; every >30 ticks 鈫?`--38C`, refresh text |

Child visibility (show/hide, secondary UI signal):

- Show: `sub_7497D0` 鈫?child at `anti+8` vfunc `+32` with `(visible=1)`
- Hide: `sub_749860` (vtable `+0x64`) 鈫?same vfunc with `(visible=0)`

---

## Core functions (IDA 2026-05-26)

| RVA | Absolute | Signature / role |
|-----|----------|------------------|
| `0x003498B0` | `0x007498B0` | `anti_quiz_show_wrapper(this, a2, a3, op, countdown, retry)` 鈫?calls `7498F0`, then show vfunc |
| **`0x003498F0`** | **`0x007498F0`** | **`anti_quiz_build_question(this, a2, a3, op, countdown, retry)`** 鈥?**hook target** |
| `0x003496A0` | `0x007496A0` | countdown tick; decrements `[this+0x38C]` |
| `0x00349720` | `0x00749720` | confirm submit; on success calls hide vfunc `+0x64` (`749860`) |
| `0x00349860` | `0x00749860` | hide/close path |
| `0x00349FC0` | `0x00749FC0` | refresh countdown label from `[this+0x38C]` |

`sub_7498F0` decompile (argument order on stack after thiscall `ECX=anti`):

```text
void __thiscall build_question(int this, int a2, int a3, int op, int countdown, char retry);
  [this+0x38C] = countdown - 1;
  clear [this+0x384] input;
  rebuild [this+0x378] question by op (1=+, 2=-, 3=link, 4=right-digit);
  refresh countdown/retry labels.
```

**Hook capture (DLL):** at `7498F0` entry, saves `ECX鈫抔_quiz_anti`, stack `a2/a3/op鈫抔_quiz_*`, sets `g_quiz_new=1`.

---

## Contract predicates

### 1) `QUIZ_TRUE_ACTIVE` (window still valid)

```text
QUIZ_TRUE_ACTIVE :=
    anti != 0
    AND DWORD[anti + 0x38C] > 0
```

Optional hardening (not yet RT-proven on all close paths):

```text
AND UI_visible(anti)   // child at anti+8, show flag from 7497D0/749860 path
```

**Forbidden as sole signal:**

```text
anti_ptr != 0          // ALWAYS true when logged in (persistent object)
countdown text non-empty without reading 38C
gameui+370 old dialog  // wrong dialog family (MEMORY_MAP 搂11)
```

### 2) `QUIZ_ANSWERABLE` (may pause / compute answer)

```text
QUIZ_ANSWERABLE :=
    QUIZ_TRUE_ACTIVE
    AND (
        (a2 > 0 AND op > 0 AND op <= 4)          // hook or QUIZ_STATE fields
        OR parse_question_text(anti+0x378) != NIL  // RPM text fallback
    )
```

Operand priority:

| Priority | Source | Latency | Stale risk |
|----------|--------|---------|------------|
| 1 | `M2_CMD_READ_QUIZ_CAPTURE` when `g_quiz_new==1` && `38C>0` | **Same frame as popup** if hook pre-armed | Low 鈥?`g_quiz_new` cleared after read |
| 2 | `M2_CMD_QUIZ_STATE` fields `a2/a3/op` when `active && cd>0` | Same poll | Medium 鈥?only populated while active |
| 3 | `read_quiz_question_text()` / `quiz_text.parse_question_text` | +1 pipe/RPM round | Medium 鈥?glyph/cache; weak on op 3/4 |
| 4 | CE breakpoint / outer wrapper `7498B0` | RT only | Session tag required after restart |

### 3) `NO_QUIZ` (must not pause)

```text
NO_QUIZ :=
    DWORD[anti + 0x38C] == 0
```

Pipe semantics (DLL `read_quiz_state`):

- `active = 0`, `countdown = 0`, `status = M2_STATUS_NO_QUIZ` (4)
- Clears `g_quiz_a2/a3/op`, `g_quiz_new`, `g_quiz_anti`
- Response **`anti_ptr = 0`** (even though `[gameui+478]` object still exists)

**Trap:** RPM `read_quiz_anti_ptr()` **always** returns object address when gameui loaded 鈥?**do not** use for NO_QUIZ.

### 4) `RESIDUAL` (anti/countdown without operands 鈥?do not pause)

```text
RESIDUAL :=
    QUIZ_TRUE_ACTIVE
    AND NOT QUIZ_ANSWERABLE
    // typical: cd>0, hook missed 鈫?a2=0/op=0, or stale session globals
```

Policy (matches `tasks/cursor/CURRENT.md` C-002): **no pause token** on RESIDUAL; quarantine 鈮?.5s then ignore.

---

## Lifecycle / cleanup

| Event | `[anti+38C]` | Hook globals | UI | Bot read |
|-------|--------------|--------------|-----|----------|
| New question (`7498F0`) | set to `countdown-1` (>0) | `g_quiz_new=1`, operands written | show (`7497D0`) | capture OK once |
| Countdown tick (`7496A0`) | decrements toward 0 | unchanged | label refresh | cd still >0 until 0 |
| Submit success (`749720`) | **may stay >0 briefly** | not auto-cleared on submit | hide (`749860`) | treat as NO_QUIZ only when **38C==0** |
| Time-up / fail teleport | 鈫?0 (observed CE idle) | cleared on `read_quiz_state` | hide | **NO_QUIZ** |
| DLL `read_quiz_state` when cd==0 | 鈥?| **zeroed** | 鈥?| pipe NO_QUIZ |
| Process restart | object reallocated | hook must re-arm | 鈥?| discard old CE globals |

**Close/fail/success unified cleanup鍒ゆ嵁 for automation:** poll until **`38C==0`** (and optionally UI hidden). Do not wait for `anti==0`.

---

## op 鈫?answer (static READY)

| op | Question shape | Answer |
|----|----------------|--------|
| 1 | `a2 + a3 = ?` | `a2 + a3` |
| 2 | `a2 - a3 = ?` | `a2 - a3` |
| 3 | `a2 and 鈥?link 鈥?a3 = ?` | concat / link rule (see `quiz_text`) |
| 4 | right-digit of `a2` | position `a3` from right |

---

## Acceptance checklist vs status

| Criterion | Verdict | Notes |
|-----------|---------|-------|
| Valid `a2/a3/op` within **1s** of popup | **PARTIAL** | Guaranteed iff **`install_quiz_hook()` before `7498F0`**; fails if quiz already on screen at inject |
| After close, next read = **NO_QUIZ** | **READY** (contract) | Use **`38C==0`** / pipe status 4; not raw `anti_ptr` |
| Old `anti_ptr` must not pause | **READY** (contract) | Pause only on **`QUIZ_ANSWERABLE`**; `anti_ptr` alone is **invalid** |

**Overall R-010 P1:** **`PARTIAL`** 鈥?static contract closed; live proof **`NOT_READY`** ([`quiz_true_active_live_proof.md`](quiz_true_active_live_proof.md)).

**Live proof blocker (2026-05-26):** shipped DLL `quiz_hook=false` 鈫?`READ_QUIZ_CAPTURE` cannot pass until hook-enabled build + inject-before-popup. Run `python tools/r010_quiz_live_proof.py`.

---

## CE / Lua verification (copy-paste)

Attach `game_m2.exe`, run on popup and after close:

```lua
local base = getAddress("game_m2.exe")
local stage = readPointer(base + 0xE3DEB4)
local gameui = stage and readPointer(stage + 0x34) or nil
local anti = gameui and readPointer(gameui + 0x478) or nil
if not anti then print("NO anti object"); return end

local cd = readInteger(anti + 0x38C)
local acc = readInteger(anti + 0x390)
print(string.format("anti=%X cd=%d acc=%d", anti, cd, acc))
if cd > 0 then
  print("QUIZ_TRUE_ACTIVE")
else
  print("NO_QUIZ")
end
-- Compare with Runner pipe QUIZ_STATE: active/countdown/a2/a3/op/anti_ptr
```

Optional: breakpoint `game_m2.exe+3498F0` (RVA) and log `ECX`, `[ESP+4]` a2, `[ESP+8]` a3, `[ESP+C]` op on hit.

---

## Implementation map (reference 鈥?out of scope to change here)

| Layer | Current behavior | Contract alignment |
|-------|-------------------|-------------------|
| DLL `read_quiz_state` | `active = (cd>0)`; clears globals when cd==0 | **MATCH** |
| DLL `READ_QUIZ_CAPTURE` | one-shot `g_quiz_new` | **MATCH** |
| `pipe_gateway.read_dialog` | merges QUIZ_STATE + capture | **MATCH** |
| `QuizService.tick` | `active = quiz_active && cd>0 && anti>0` | **`anti>0` redundant**; should use **`38C>0` only** |
| Residual | 2.5s wait, no pause token | **MATCH** C-002 |

---

## References

- `MEMORY_MAP.md` 搂11鈥?2 (AntiCheat / Answer Quiz)
- `m2_attack_dll/m2_attack_dll.c` 鈥?`install_quiz_hook`, `read_quiz_state`, `M2_CMD_QUIZ_*`
- `runner_v2/services/quiz_service.py` 鈥?pause token + residual quarantine
- `runner_v2/quiz_text.py` 鈥?text fallback
- `tasks/cursor/CURRENT.md` 鈥?valid quiz `(a2>0 && op>0)` rule
