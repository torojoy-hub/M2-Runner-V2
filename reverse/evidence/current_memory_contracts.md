# Current Memory Contract Audit (R-001)

Audit date: 2026-05-24  
Scope: read-only — `CONTRACT_BOARD.md`, `runner_v2/core/offsets.py`, `runner_v2/core/*`, `m2_attack_dll/`, `runner_v2/config.py` (reference only).  
No changes to `app.py`, `config.py`, `runner_loop.py`, `memory.py`, or DLL.

Legend:

- **Audit status**: `READY` | `PARTIAL` | `NOT_READY` (runtime proof + safe automation)
- **Board**: value in `CONTRACT_BOARD.md` reverse section
- **Config**: alignment with `runner_v2/config.py` / `DOC_MANIFEST.json` static keys
- **Consistency**: `MATCH` | `DRIFT` | `N/A`

---

## Severity summary

| Severity | Count | Meaning |
|----------|-------|---------|
| **S1 Critical** | 2 | Advertised READY but automation unsafe or execution missing |
| **S2 High** | 5 | Board/config/code disagree on semantics or readiness |
| **S3 Medium** | 6 | PARTIAL coverage; optional paths stale |
| **S4 Low** | 4 | Documented gaps; non-blocking for core loop |

---

## S1 — Critical

### 1. Map gate / PathFind / bot move (priority #10)

| Field | Value |
|-------|-------|
| **Audit status** | **PARTIAL** (detect READY; execute NOT_READY) |
| **Board** | `RouteApi.go_to_map` → **READY_RT_PORTAL** (manual portal CE only) |
| **Config** | **N/A** — no `route_*` / `pathfind_*` keys in `config.py` |
| **Consistency** | **DRIFT** — board name implies go_to_map; only fingerprint RT is done |

| Item | Detail |
|------|--------|
| Walk RVA | `0x00672420` (`SetPathfindDest`) — static READY in board |
| Portal chain | `0x00D97700` → `0x00674D90` … — static READY |
| DLL `call_move_to` | **Stub** — logs only (`m2_attack_dll.c`) |
| Pointer chain | `pathfind = [stage+0xD0]`, `stage = [game_m2.exe+0x00E3DEB4]` |
| Evidence | Bidirectional CE 大梁↔雲夢湖; pathfind/coords/snm change |
| Risk | Calling stub move from bot = no navigation; wrong READY assumption for full RouteApi |

---

### 2. Trade buy parameter semantics (priority #8)

| Field | Value |
|-------|-------|
| **Audit status** | **PARTIAL** |
| **Board** | `TradeApi.buy_item` → **READY**, arg1 = **item_config_id**, RT `trade_buy(20158/20162)` |
| **Config** | `supply_hp_item_id` / `supply_mp_item_id` = **20158 / 20162** (config ids) |
| **Consistency** | **DRIFT** — `trade_manager.py` param/doc says **shop_item_no**, not `item_config_id` |

| Item | Detail |
|------|--------|
| Function | `0x00C78B00` (RVA `0x00878B00`) |
| Convention | thiscall, ECX = `[stage+0x6C]` |
| Parameters | Board: `(item_config_id, count)`; DLL: `push item_no`; offsets.py: `shop_item_no_or_idx` |
| Evidence | IDA msg 0x330B + user buy medicine OK when ids match shop list |
| Risk | Using 20158 as **shop slot index** on another NPC shop → wrong item / silent fail |

---

## S2 — High

### 3. Attack / lock (priority #1)

| Field | Value |
|-------|-------|
| **Audit status** | **READY** |
| **Board** | `CombatApi.attack_target` → **READY** |
| **Config** | `attack_function_offset` = `AttackCall.CORE_RVA` (`0x002538B0`) |
| **Consistency** | **MATCH** |

| Item | Detail |
|------|--------|
| Address | `game_m2.exe+0x002538B0` → abs `0x006538B0` |
| Convention | thiscall, ECX = `[stage+0x38]` action |
| Args | `(target_id, skill_id, flag)` |
| Proof | HP 812→734 (changelog); live via `PipeGateway` / `RpmAttackGateway` |
| Risk | Wrong target_id → attack air; pipe timeout → missed hit |

---

### 4. Use-item / potion Path B (priority #2)

| Field | Value |
|-------|-------|
| **Audit status** | **READY** (Path B); Path A hotkey separate READY_RT |
| **Board** | `PotionApi` → **READY_PATH_B_INSTANCE** |
| **Config** | `hp_potion_config_ids`, `mp_potion_config_id` / `0x4EC2`; `auto_potion_*` enabled |
| **Consistency** | **DRIFT** — `offsets.py` `UseItemCall` still says **ECX pending** |

| Item | Detail |
|------|--------|
| Address | `0x00A20920` (RVA `0x00A20920`) |
| Convention | thiscall, ECX = `[stage+0x48]` item_sys |
| Arg | `instance_id` (not config_id) |
| Proof | MP/count CE + DLL `USE_ITEM_SUBMIT` / `TIMER_USE_ITEM` |
| Risk | Direct RPM call without valid ECX → crash; prefer DLL timer path |

---

### 5. Team scan players

| Field | Value |
|-------|-------|
| **Audit status** | **PARTIAL** |
| **Board** | `TeamApi.scan_players` → **READY** |
| **Config** | No dedicated team scan keys |
| **Consistency** | **DRIFT** — no `core/players.py` scanner; `StubTeamScanGateway` only |

| Item | Detail |
|------|--------|
| Chain | `player_sys=[stage+0x3C]`, map `+0x94`, tree `head+0x18`, `count+0x1C` |
| Proof | CE PID 38568, 21 rows (changelog) |
| Risk | Board READY overstates in-process integration |

---

### 6. PlayerReader / InventoryReader dev vs reverse

| Field | Value |
|-------|-------|
| **Audit status** | **READY** (memory contract) |
| **Board** | Reverse **READY**, Dev **DEV_TODO** (§5 headers) vs §7 **DEV_DONE** |
| **Config** | `memory_object_tree_enabled`, stage/client offsets from `StaticRVA` / `StageChild` |
| **Consistency** | **DRIFT** — same file contradicts dev readiness |

---

### 7. Trade sell: item_addr vs slot_index

| Field | Value |
|-------|-------|
| **Audit status** | **PARTIAL** |
| **Board** | `sell_item` arg1 = **item_addr** |
| **Config** | `DOC_MANIFEST` notes slot_index + `item+0x12` count issues |
| **Consistency** | **DRIFT** — DLL `call_trade_sell(slot_index, count)` resolves slot→addr internally |

| Item | Detail |
|------|--------|
| Address | `0x00C78D60` |
| Precondition | `[game_m2.exe+0x00E429FC] != 0` |
| Risk | `TradeManagerShell` passes `slot.item_addr` from RPM scan — must match DLL expectation |

---

## S3 — Medium (priority features)

### 8. Quiz detect (priority #3)

| Field | Value |
|-------|-------|
| **Audit status** | **PARTIAL** (true-active contract 2026-05-26) |
| **Board** | `QuizApi.answer` → **READY** (memory detect); automation gating **PARTIAL** |
| **Config** | `dialog_auto_answer_enabled=True`, `dialog_p0_*` |
| **Consistency** | **DRIFT** — board READY vs true-active PARTIAL |

| Item | Detail |
|------|--------|
| **TRUE_ACTIVE gate** | **`DWORD[anti+0x38C] > 0`** — not `anti_ptr` alone (`quiz_true_active.md`) |
| Builder hook | `0x007498F0` (RVA `0x003498F0`), wrapper `0x007498B0` |
| Capture | DLL hook → `g_quiz_a2/a3/op`; `g_quiz_new` one-shot; `read_quiz_capture` pipe |
| NO_QUIZ | `[anti+0x38C]==0` → `M2_STATUS_NO_QUIZ`; globals cleared |
| Proof | `MEMORY_MAP` §11–12 + IDA decompile 2026-05-26 |
| Risk | Hook after popup → `a2=0`; raw `read_quiz_anti_ptr()` always non-zero when logged in |

---

### 9. Quiz input (priority #4)

| Field | Value |
|-------|-------|
| **Audit status** | **READY** |
| **Board** | (under QuizApi) |
| **Config** | `dialog_input_point` optional (vision fallback) |
| **Consistency** | **MATCH** |

| Item | Detail |
|------|--------|
| Field | `anti+0x384` → GUiIMEEdit object |
| Write | `*(edit+0x08)` wchar buffer (`write_edit_string`) |
| Risk | IME buffer layout change → write fail (return code 4) |

---

### 10. Quiz confirm (priority #5)

| Field | Value |
|-------|-------|
| **Audit status** | **READY** |
| **Board** | submit `0x00749720` |
| **Config** | `question_confirm_class_names` (YOLO path) |
| **Consistency** | **MATCH** |

| Item | Detail |
|------|--------|
| Function | `0x00749720` (RVA `0x00349720`) |
| Convention | thiscall ECX=anti, arg=control_id from `anti+0x388` |
| Risk | Submit exception → dialog stuck (freeze until timeout) |

---

### 11. Quiz op 3 / op 4

| Field | Value |
|-------|-------|
| **Audit status** | **PARTIAL** |
| **Board** | op 1/2 documented; 3/4 "special" |
| **Config** | `_compute_quiz_answer` in `core_combat_plugin.py` |
| **Consistency** | **MATCH** (limited) |

---

### 12. Inventory traversal (priority #6)

| Field | Value |
|-------|-------|
| **Audit status** | **READY** |
| **Board** | `InventoryReader.scan` → **READY** |
| **Config** | Indirect via memory tree / potion filter ids |
| **Consistency** | **MATCH** |

| Item | Detail |
|------|--------|
| Chain | `[stage+0x48]` → vec `@+0xA4`, begin/used, stride `0xA8` |
| Fields | `+0x04` instance_id, `+0x08` config_id, `+0x12` count (u16) |
| Implementation | `runner_v2/core/inventory.py` |
| Risk | `item_addr` in snapshot = vector slot base — sell must use same addressing |

---

### 13. NPC open trade (sell menu)

| Field | Value |
|-------|-------|
| **Audit status** | **PARTIAL** |
| **Board** | `open_npc_trade` → **READY_NPC_REPLY_FOR_SELL_MENU** |
| **Config** | Supply flow uses reply **3** (not in config keys — hardcoded in supply) |
| **Consistency** | **DRIFT** — `trade_manager` uses `sell_menu_reply_index` default 3; generic reply table **NOT_READY** |

---

## S4 — Low

| Feature | Audit | Board | Notes |
|---------|-------|-------|-------|
| Hotkey F5–F12 | NOT_READY | F1–F4 READY_RT | Optional |
| Skill cooldown table | NOT_READY | READY_RT_CAST | Cast only |
| PcTrade transfer | NOT_READY | NEED_RT | Two-client proof |
| RoleStrategy job | NOT_READY | TODO | Memory fields unknown |
| Monster scan | READY | READY | `RpmMonsterScanner` in core |
| Pathfind inline scene string | PARTIAL | Documented unreliable | Use pathfind ptr + coords |

---

## Priority list (R-001 order) — audit rollup

| # | Feature | Audit | Board | Config | Consistent? |
|---|---------|-------|-------|--------|-------------|
| 1 | Attack/lock | READY | READY | MATCH | Yes |
| 2 | Use-item/potion | READY | READY_PATH_B | MATCH* | *offsets ECX comment stale |
| 3 | Quiz detect | READY | READY | MATCH | Yes |
| 4 | Quiz input | READY | READY | MATCH | Yes |
| 5 | Quiz confirm | READY | READY | MATCH | Yes |
| 6 | Inventory | READY | READY | MATCH | Yes |
| 7 | Sell | PARTIAL | READY | DRIFT | addr vs slot_index path |
| 8 | Buy | PARTIAL | READY | DRIFT | config_id vs shop_item_no naming |
| 9 | Monster | READY | READY | MATCH | Yes |
| 10 | Map/PathFind | PARTIAL | READY_RT_PORTAL | N/A | Portal RT only; move NOT_READY |

---

## Stale documentation (no runtime change)

1. `CONTRACT_BOARD.md` §5 `PlayerReader` / `InventoryReader` still **DEV_TODO** while §7 says **DEV_DONE**.
2. `CONTRACT_BOARD.md` changelog line: CombatFsm "NEED_RT attack block" vs current `CombatApi` **DEV_DONE**.
3. `runner_v2/core/offsets.py` `UseItemCall` ECX comment vs board **READY_PATH_B**.
4. `runner_v2/core/trade_manager.py` module doc: `try_buy(shop_item_no)` vs board **item_config_id**.
5. `DOC_MANIFEST.json` `route.status`: `graph_ready_portal_rectangles_needed` — aligns with PARTIAL route, not full READY.

---

## Recommended board labels (documentation only)

| Contract | Suggested audit label | Reason |
|----------|----------------------|--------|
| RouteApi.go_to_map | **READY_RT_PORTAL** + footnote execute **NOT_READY** | Already partially there |
| TradeApi.buy_item | **READY** with arg name **item_config_id** only | Align code comment to board |
| TeamApi.scan_players | **READY_STATIC** or keep READY + dev needs gateway | CE proof ≠ core wiring |
| QuizApi.answer | **READY** | Input/confirm/detect complete for op1/2 |

---

## R-001 Addendum — Thread safety (state-changing functions)

Addendum date: 2026-05-24  
Source: `m2_attack_dll.h`, `m2_attack_dll.c` (`main_cmd_needs_timer`, `pipe_submit_main_cmd`, `timer_execute_busy_request`, pipe worker `switch(req.cmd)`).

### Policy (audit rule)

```text
1. Every state-changing game function MUST declare:
     Thread requirement: MAIN_THREAD_REQUIRED | PIPE_THREAD_SAFE | READ_ONLY

2. Until DLL TimerProc queue refactor is declared COMPLETE:
     Any entry with Thread requirement = MAIN_THREAD_REQUIRED
     → Automation readiness MUST NOT exceed PARTIAL
     (even if today’s path already uses SetTimer → TimerProc on the game thread).

3. READ_ONLY scans may remain READY when memory proof exists.

4. Foreign-process RPM/CreateRemoteThread direct calls to MAIN_THREAD_REQUIRED
     addresses are NOT PIPE_THREAD_SAFE → Automation PARTIAL or NOT_READY.
```

### Term definitions

| Label | Meaning |
|-------|---------|
| **MAIN_THREAD_REQUIRED** | Calling the game engine function on the pipe worker thread (or any non–game-main thread) can freeze/crash or corrupt state. |
| **PIPE_THREAD_SAFE** | Automation may call from Runner **pipe/writer thread**: DLL only enqueues (`pipe_submit_main_cmd` + `SetTimer` → `TimerProc`). Engine still runs on game main thread. |
| **READ_ONLY** | No durable game mutation; safe on pipe thread (still avoid racing unpaused game if possible). |

**TimerProc refactor “complete”** (future): single documented main-thread executor, no split paths (e.g. `MOVE_TO` on pipe thread), no RVA drift between timer helper and contract, BUSY/timeout semantics frozen — then MAIN_THREAD_REQUIRED features may be re-rated above PARTIAL.

---

### State-changing functions (required set)

#### 1. Attack / lock

| Field | Value |
|-------|-------|
| **Function** | `0x006538B0` direct thiscall (`AttackCall.CORE_RVA`); legacy wrapper `0x00692F50` |
| **Thread requirement** | **MAIN_THREAD_REQUIRED** |
| **Current dispatch** | `M2_CMD_ATTACK` / `M2_CMD_ATTACK_DIRECT_NOW` → `pipe_submit_main_cmd` → `TimerProc` → `timer_do_attack_*` |
| **Automation readiness** | **PARTIAL** (TimerProc refactor incomplete) |
| **Non-pipe paths** | `RpmAttackGateway` / external RPM → **MAIN_THREAD_REQUIRED** invoked off-game-thread → **NOT_READY** for unsupervised automation |
| **config.py** | `combat_attack_via_writer` — aligns with pipe queue |
| **Crash/freeze risk** | Direct call off main thread: **high**; queue timeout with stuck BUSY: **medium** |

---

#### 2. Use item (potion / action)

| Path | Function | Thread requirement | Dispatch today | Automation |
|------|----------|-------------------|----------------|------------|
| **Path B (contract)** | `0x00A20920` thiscall, ECX=`[stage+0x48]`, arg=`instance_id` | **MAIN_THREAD_REQUIRED** | `M2_CMD_USE_ITEM_SELF` → `timer_do_use_item_instance` uses **`0x00620920`** in source | **PARTIAL** |
| **Path action (scroll/skill-like item)** | `0x006538B0` via `call_use_item_action` | **MAIN_THREAD_REQUIRED** | `M2_CMD_USE_ITEM_ACTION` → TimerProc → `call_use_item_action` | **PARTIAL** |
| **Shortcut UI** | `0x00A210B0` / hotkey chain | **MAIN_THREAD_REQUIRED** | Not unified in pipe queue table for all keys | **PARTIAL** |

**Audit note (S1):** CONTRACT_BOARD documents **`0x00A20920`**; `timer_do_use_item_instance` hardcodes **`0x00620920`** — treat potion automation as **PARTIAL** until RVA unified and executed only on TimerProc after refactor sign-off.

---

#### 3. Trade — sell

| Field | Value |
|-------|-------|
| **Function** | `0x00C78D60` (`TradeCall.SELL_RVA`) |
| **Thread requirement** | **MAIN_THREAD_REQUIRED** |
| **Current dispatch** | `M2_CMD_TRADE_SELL` → `pipe_submit_main_cmd` → TimerProc → `call_trade_sell` |
| **Automation readiness** | **PARTIAL** |
| **Precondition** | `trade_handle != 0`; ECX=`[stage+0x6C]` |
| **Risk** | Sell with bad `item_addr`/slot resolution → wrong stack gone (**high** business logic); thread violation **high** if called from pipe without queue |

---

#### 4. Trade — buy

| Field | Value |
|-------|-------|
| **Function** | `0x00C78B00` (`TradeCall.BUY_RVA`) |
| **Thread requirement** | **MAIN_THREAD_REQUIRED** |
| **Current dispatch** | `M2_CMD_TRADE_BUY` → `pipe_submit_main_cmd` → TimerProc → `call_trade_buy` |
| **Automation readiness** | **PARTIAL** |
| **Risk** | Wrong `item_no` / config_id confusion → **medium**; thread **high** if bypassing queue |

---

#### 5. NPC reply (open sell menu / dialog answer)

| Field | Value |
|-------|-------|
| **Function** | `call_npc_reply` → network `sub_4FBC20` / `TAtsMsgReplyAns` **0x3107** |
| **Thread requirement** | **MAIN_THREAD_REQUIRED** |
| **Current dispatch** | `M2_CMD_NPC_REPLY` → `pipe_submit_main_cmd` → TimerProc → `call_npc_reply` |
| **Automation readiness** | **PARTIAL** |
| **config / supply** | Hardcoded **reply_index=3** for captured sell menu — not a generic table |
| **Risk** | Wrong reply index → wrong dialog branch (**medium**); off-thread send **high** |

**Related READ_ONLY:** `M2_CMD_TRADE_CHECK` → `call_trade_check()` on **pipe thread** — **READ_ONLY** (dword at `game_m2.exe+0x00E429FC`).

---

#### 6. Quiz — submit (fill + confirm)

| Field | Value |
|-------|-------|
| **Functions** | Write: `anti+0x384` edit buffer; confirm **`0x00749720`** (`QUIZ_CONFIRM_FUNC` RVA `0x00349720`), ECX=`anti`, id=`anti+0x388` |
| **Detect/capture** | Hook **`0x007498F0`** → `g_quiz_a2/a3/op` (READ_ONLY capture) |
| **Thread requirement** | **MAIN_THREAD_REQUIRED** (submit path) |
| **Current dispatch** | `M2_CMD_QUIZ_FILL_AND_SUBMIT` → `pipe_submit_main_cmd` → TimerProc → `call_quiz_fill_and_submit` |
| **Automation readiness** | **PARTIAL** |
| **config.py** | `dialog_auto_answer_enabled` — uses pipe + optional keyboard fallback (keyboard **not** PIPE_THREAD_SAFE for IME buffer) |
| **Risk** | `write_edit_string` fail + confirm exception → dialog stuck (**medium**); hook stale after restart (**medium**) |

**Related READ_ONLY:** `M2_CMD_QUIZ_STATE`, `M2_CMD_READ_QUIZ_CAPTURE` on pipe thread.

---

#### 7. Pickup (ground item) — **R-008 PARTIAL** (2026-05-26)

| Field | Value |
|-------|-------|
| **Function** | `ItemSystem_TakeGroundItem` RVA **`0x006219F0`**; send `0x00621ED0` |
| **Params** | thiscall `ECX=itemSys` (`[stage+0x48]`), stack `ground_id` = `[entry+0x00]` |
| **List** | `itemSys+0x118` intrusive list; scan in DLL `scan_ground_items` |
| **Thread requirement** | **MAIN_THREAD_REQUIRED** — `M2_CMD_GROUND_PICKUP` → TimerProc → `timer_do_pickup` |
| **Engine return** | `1` = SendGrabItem invoked; `0` = dead/range/owner/bind/duplicate/not found |
| **Runner verify** | Rescan after delay — pipe OK alone insufficient (`rsp.result` drift) |
| **Automation readiness** | **PARTIAL** — manual/debug OK; **auto default off** |
| **config.py** | `auto_pickup_enabled=false`, `pickup_via_writer`, `pickup_use_remote_shellcode=false` |
| **Risk** | Bind confirm UI unhandled; stale `ground_id`; user freeze reports (**medium**); direct `0x621ED0` on worker thread (**high**, legacy dead path) |

Detail: `reverse/evidence/pickup_contract.md`

---

#### 8. Move / PathFind

| Field | Value |
|-------|-------|
| **Function (target)** | `0x00672420` `SetPathfindDest` (+ portal chain `0x00D97700` …) |
| **Thread requirement** | **MAIN_THREAD_REQUIRED** (when implemented) |
| **Current dispatch** | `M2_CMD_MOVE_TO` handled on **pipe worker** → `call_move_to` **stub only**; **NOT** in `main_cmd_needs_timer()` |
| **Automation readiness** | **NOT_READY** (stub + wrong thread model if enabled as-is) |
| **READ_ONLY related** | `M2_CMD_READ_FINGERPRINT`, pathfind pointer reads — **READ_ONLY** |
| **Risk** | If `call_move_to` later calls `672420` from pipe thread without queue → **critical** freeze risk |

---

### Summary table (thread + automation cap)

| Feature | Engine thread | Pipe API | Automation (pre-refactor cap) | Prior audit (memory proof) |
|---------|---------------|----------|----------------------------------|----------------------------|
| Attack | MAIN_THREAD_REQUIRED | PIPE_THREAD_SAFE | **PARTIAL** | was READY |
| Use item (B) | MAIN_THREAD_REQUIRED | PIPE_THREAD_SAFE* | **PARTIAL** | was READY (*RVA drift) |
| Trade sell | MAIN_THREAD_REQUIRED | PIPE_THREAD_SAFE | **PARTIAL** | was PARTIAL |
| Trade buy | MAIN_THREAD_REQUIRED | PIPE_THREAD_SAFE | **PARTIAL** | was PARTIAL |
| NPC reply | MAIN_THREAD_REQUIRED | PIPE_THREAD_SAFE | **PARTIAL** | open PARTIAL |
| Quiz submit | MAIN_THREAD_REQUIRED | PIPE_THREAD_SAFE | **PARTIAL** | detect READY |
| Pickup | MAIN_THREAD_REQUIRED | PIPE_THREAD_SAFE | **PARTIAL** | (not in R-001 top 10) |
| Move/PathFind | MAIN_THREAD_REQUIRED | **violates if on pipe** | **NOT_READY** | portal RT PARTIAL |

### Revised R-001 priority rollup (with thread cap)

| # | Feature | Memory proof | Automation (thread cap) | Thread |
|---|---------|--------------|-------------------------|--------|
| 1 | Attack | READY | **PARTIAL** | MAIN → queue OK |
| 2 | Use item | READY* | **PARTIAL** | MAIN → queue OK |
| 3 | Quiz detect | READY | **PARTIAL** | READ_ONLY OK |
| 4 | Quiz input | READY | **PARTIAL** | MAIN (submit) |
| 5 | Quiz confirm | READY | **PARTIAL** | MAIN → queue OK |
| 6 | Inventory scan | READY | **READY** | READ_ONLY |
| 7 | Sell | PARTIAL | **PARTIAL** | MAIN → queue OK |
| 8 | Buy | PARTIAL | **PARTIAL** | MAIN → queue OK |
| 9 | Monster scan | READY | **READY** | READ_ONLY |
| 10 | Map/PathFind | PARTIAL | **NOT_READY** | move not queued |

### Quiz pipe submit verification (2026-05-24)

**Question:** Does `M2_CMD_QUIZ_FILL_AND_SUBMIT` actually fill `edit_obj` and press confirm?

**Verdict: Cannot 100% confirm → treat pipe quiz automation as NOT_READY.**

| Check | Status | Notes |
|-------|--------|-------|
| `anti` resolve (`stage+0x34` → `gameui+0x478`) | Static OK | Matches `resolve_anti_ptr()` + 2022 CE table |
| `edit_obj = [anti+0x384]` | Static OK | Same as MEMORY_MAP live sample |
| `control_id = [anti+0x388]` | Static OK | Pushed to `0x00749720`; IDA compares arg to confirm widget |
| `QUIZ_CONFIRM_FUNC` RVA `0x00349720` | Static OK | `m2_attack_dll` / `offsets_from_python.h` agree |
| `write_edit_string` (edit+0x08 wchar) | **Unproven** | GUiIMEEdit; DLL comment says keyboard cannot write IME buffer; current code only tries +0x08 (older ref tried +0x30/+0x3C) |
| End-to-end “dialog cleared after pipe” | **No repo proof** | No `QUIZ_FILL submit ok` in workspace diag logs; CE not attached at audit time |
| Runner default path | **Keyboard first** | `config.py`: `dialog_keyboard_submit_first=True` → `quiz_guard` tries keyboard before pipe |

**Operational policy (recommended):**

```text
Pipe quiz submit (QUIZ_FILL_AND_SUBMIT): NOT_READY for production automation.
Main program: use keyboard submit only (_type_answer / dialog_keyboard_submit_first).
Re-open pipe path only after live proof: diag QUIZ_FILL write + submit ok AND quiz_state inactive within 3s.
```

---

### Board / config consistency (thread lens)

| Check | Result |
|-------|--------|
| `config.py` `combat_attack_via_writer` / `potion_via_writer` / `pickup_via_writer` | **MATCH** — expects pipe queue, not raw RPM |
| `CONTRACT_BOARD` QuizApi **READY** without thread footnote | **DRIFT** — should note automation **PARTIAL** until TimerProc refactor |
| `CONTRACT_BOARD` Combat/Potion **READY** | **DRIFT** vs automation cap — memory READY, automation **PARTIAL** |
| `m2_attack_dll.h` states pipe must not call engine directly | **MATCH** |

---

## R-010 rollup (2026-05-26) — `tasks/reverse/R-010-coordinates-quiz-pickup-contracts.md`

### P0 Player coordinates — **READY**

| Item | Contract |
|------|----------|
| Chain | `stage=[game+0xE3DEB4]` → `player_sys=[stage+0x3C]` → `player_obj=[psys+0x10A4]` |
| Primary XY | `FLOAT[player_obj+0x10D88+0x50]` / `+0x54` |
| Fallback XY | `FLOAT[game+0xDED268]` / `+0xDED26C` (RT: same as unit on user map) |
| Do not use | `player_obj+0x2F08` (player); monsters still `obj+0x2F08` |
| Proof | User CE + minimap; see `player_world_coords.md` |

### P1 Quiz true-active — **PARTIAL** (`reverse/evidence/quiz_true_active.md`)

| Signal | Contract |
|--------|----------|
| **TRUE_ACTIVE** | `DWORD[anti+0x38C] > 0` — **not** `anti_ptr != 0` |
| **ANSWERABLE** | TRUE_ACTIVE && `(a2>0 && op>0)` hook/capture **or** `anti+0x378` text parse |
| **NO_QUIZ** | `[anti+0x38C]==0` → `M2_STATUS_NO_QUIZ`; pipe clears `a2/a3/op`; response `anti_ptr=0` |
| Operands | Hook **`0x007498F0`** (`RVA 0x003498F0`); one-shot `READ_QUIZ_CAPTURE` |
| Residual | `cd>0` + missing operands → **no pause**; quarantine after 2.5s |
| RT gap | 1s operand rule needs hook-enabled DLL + inject before popup; live **NOT_READY** 2026-05-26 |

Live proof: `reverse/evidence/quiz_true_active_live_proof.md` — collector `tools/r010_quiz_live_proof.py`

### P2 Pickup — **PARTIAL** (R-008 closed 2026-05-26)

| Item | Value |
|------|-------|
| Entry | `0x006219F0` TakeGroundItem; `0x00621ED0` SendGrabItem |
| Thread | MAIN via TimerProc only |
| ground_id | `[entry+0x00]` while in `itemSys+118` list |
| Policy | **`auto_pickup_enabled=false`** — PARTIAL = manual/limited only |

See `reverse/evidence/pickup_contract.md`.

---

*Generated for task `tasks/reverse/R-001-current-contract-audit.md`. R-010 appendix 2026-05-26. R-008 pickup 2026-05-26. R-010 quiz true-active 2026-05-26. No runtime code modified.*
