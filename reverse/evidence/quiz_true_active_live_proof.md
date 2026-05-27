# Quiz True-Active Live Proof (R-010 P1)

**Verdict:** `PARTIAL` — POPUP + user-close OK on **UI**; **`38C` did not clear** (stuck at 2)  
**Session:** 2026-05-26 · PID **38412** (restarted 20:26:51; was 31608)

---

## Session status

| Channel | Status |
|---------|--------|
| CE attached `game_m2.exe` | ✅ |
| CE monitor thread | ✅ `logs/r010_ce_poll.log` |
| CE breakpoint `game_m2.exe+3498F0` | ✅ (captures a2/a3/op at build_question) |
| Pipe `M2RunnerV2_Attack_31608` | ❌ not found |
| SharedMem `M2RunnerV2_SharedMem_31608` | ❌ not found |
| Python OpenProcess RPM | ❌ access denied (CE reads OK) |

**Baseline (20:15 CE):** `anti=0x1813256A`, **`anti+0x38C = 0`** → NO_QUIZ

**Interpretation:** injected module is **not** (or not yet) **`m2_attack_dll` pipe build** — `READ_QUIZ_CAPTURE` / `QUIZ_STATE` pipe tests blocked. Live proof for items **1–3** uses **CE hook + 38C poll** instead.

---

## Acceptance (pending quiz event)

| # | Test | Method | Result |
|---|------|--------|--------|
| 1 | Capture ≤1s | CE BPT `+3498F0` → log `HOOK_7498F0 dt_ms=` | **FAIL** (POPUP 20:29:50, no HOOK line) |
| 2 | Post-close NO_QUIZ | CE `cd==0` / `CLOSE` line | **FAIL** — after **点勾** submit, UI hidden but **`38C=2`** |
| 3 | `anti+0x38C` zero | CE after submit | **FAIL** — still **2** (static “briefly >0” observed as **stale**) |
| 4 | anti residual no pause | Runner log if running | **SKIP** (Runner not on pipe path this session) |

---

## Operator: trigger quiz now

挂机打怪直到答题弹出即可；CE 会自动写：

`logs/r010_ce_poll.log`

期望行：

```text
POPUP cd=... anti=...
HOOK_7498F0 dt_ms=... a2=... a3=... op=...    ← item 1 (dt_ms must be ≤1000)
CLOSE anti=... mem38C=0
SESSION_DONE
```

---

## Optional: enable pipe path

若要用 `READ_QUIZ_CAPTURE`，请注入 **`m2_attack_dll2.dll`**（Runner 附加或 `build_and_copy.bat`），确认存在命名管道：

`\\.\pipe\M2RunnerV2_Attack_31608`

---

## Live events

### POPUP (20:29:50)

| Field | Value |
|-------|-------|
| POPUP | `cd=59`, `anti=0x1711653A` |
| HOOK | **miss** — no `HOOK_7498F0` (build ran before poll) |
| Pipe | no `M2RunnerV2_Attack_38412` |

### User submit — 点勾 (`sub_749720` path)

| Field | Value |
|-------|-------|
| User action | **确认提交（点勾）**，非单纯关窗 |
| UI | `child+0x2F = 0` → dialog **hidden** after submit |
| Memory gate | **`anti+0x38C = 2`** — **not cleared** on success hide |
| `anti` | still `0x1711653A` |
| Monitor | no `CLOSE` / `SESSION_DONE` (expects `cd==0`) |

**Implication:** matches static contract row *“Submit success (`749720`) — **may stay >0 briefly**; hide (`749860`); treat as NO_QUIZ only when **38C==0**”* — but RT shows **stale `38C=2` persists** after UI hidden. Automation should **not** rely on `38C` alone right after submit; add **`UI_visible`** and/or **post-submit quarantine** (Runner already has ~2.5s residual window when operands missing).

## Log (appended live)

See [`logs/r010_ce_poll.log`](../../logs/r010_ce_poll.log)

```text
20:29:50 POPUP cd=59 anti=1711653A
20:33:24 USER_CLOSE_REPORTED cd=2 anti=1711653A child=FC8AAC child+2F=0 anti+354=1
… USER_SUBMIT_CHECKMARK cd=2   ← operator: 点勾确认
```

---

## Prior NOT_READY (no game)

2026-05-26 earlier — no process.
