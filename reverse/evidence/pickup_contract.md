# Ground Pickup Contract (R-008)

**Status:** `PARTIAL` — static contract **READY**; production auto-pickup **NOT_READY** (freeze/bind/async gaps).

**Last updated:** 2026-05-26

## Summary

| Item | Contract |
|------|----------|
| Primary entry | `ItemSystem_TakeGroundItem` — RVA **`0x006219F0`**, thiscall `ECX=itemSys`, arg `ground_id` |
| Low-level send | `ItemSystem_SendGrabItem` — RVA **`0x00621ED0`**, same args; packet id **0x300B** |
| itemSys resolve | `itemSys = [[game_m2.exe + 0xE3DEB4] + 0x48]` |
| Bot dispatch | `M2_CMD_GROUND_PICKUP` → pipe thread → **`TimerProc` / main thread** → `timer_do_pickup` → `0x6219F0` |
| ground_id source | `DWORD[entry + 0x00]` in list at `itemSys + 0x118` |
| Default policy | **`auto_pickup_enabled=false`** — manual / `tools/pickup_debug.py` only until RT freeze proof |

---

## Functions & parameters

### `ItemSystem_TakeGroundItem` (`sub_A219F0`, RVA `0x006219F0`)

```text
int __thiscall TakeGroundItem(TCtItemSystem* this, DWORD ground_item_id);
```

**Behavior (IDA 2026-05-26):**

1. Player dead check (`sub_6506A0`) → **return 0**
2. If `[itemSys+0x134] == ground_id` and pending state not cleared (`sub_4BFEF0`) → **return 0** (duplicate in-flight)
3. Walk ground list `itemSys+0x118`; find entry where `[entry+0]==ground_id` and `[entry+0x70]!=0`
4. Range: `dist² = sub_4DCAF0(item_pos, player_pos)` vs **`225000.0`** (~474 world units) → **return 0** if too far
5. Owner / party checks on `[entry+0x3C]`, `[entry+0x54]`, `[entry+0x58]` → **return 0** if not lootable
6. Config lookup `sub_4B8C10(entry)` → **return 0** if missing
7. Bind item (`sub_6FFF60`) → `sub_A22090` confirm dialog, stores id in `[itemSys+0x134]` → **return 0**
8. Else `sub_A21ED0(this, ground_id)` → **return 1**

Positions used in step 4:

```text
player_pos = sub_571610(player + 0x10DB0)   // logic coord path
item_pos   = sub_571610(sub_6814A0([entry + 0x70]))
```

### `ItemSystem_SendGrabItem` (`sub_A21ED0`, RVA `0x00621ED0`)

```text
void __thiscall SendGrabItem(TCtItemSystem* this, DWORD ground_item_id);
```

- Builds `TIsMsgGrabItem`, sends on client network path.
- Writes **`[itemSys + 0x134] = ground_item_id`** during send (CE 2026-05-22).
- Cleared on finish paths `sub_A1F250` / `sub_A1F430` when server/packet completes.
- **Bypasses** client range/owner checks — bot must not call directly without pre-validation.

### Deprecated / unsafe routes (do not use in bot)

| Route | Risk |
|-------|------|
| `pickup_worker_thread` → direct `0x621ED0` on **CreateThread** worker | Off main thread; race with UI/network |
| Python **remote shellcode** on game thread | DLL explicitly disabled (`SET_PICKUP_SHELL` ignored) |
| Pipe-thread direct call to `0x6219F0` | **MAIN_THREAD_REQUIRED** — freeze risk |

---

## Ground list & entry layout

**Container:** `itemSys + 0x118`

| Offset | Meaning |
|--------|---------|
| `+0x14` | sentinel node pointer |
| `+0x18` | item count (observed) |

**Iteration:** `657A90` begin, `657AC0` end, `65DE70` value, `65DE90` next, `65DED0` compare.

**Entry (payload at `node+0x08` inline):**

| Entry offset | Field |
|--------------|-------|
| `+0x00` | **ground_id** — pickup argument |
| `+0x04` | config/template id |
| `+0x3C` | owner id list |
| `+0x54` | ownership mode |
| `+0x58` | owner/state object |
| `+0x70` | visual handle → world position via `6814A0` |

**ground_id lifecycle:**

| Phase | What happens |
|-------|----------------|
| Spawn / drop | Entry inserted in `itemSys+118` list; `[entry+0]` assigned server id |
| Scan | `scan_ground_items` walks list; id valid while node present |
| Pickup request | `TakeGroundItem` / `SendGrabItem` uses id; `[itemSys+134]` caches pending id |
| Server ack / remove | `sub_A1C970` remove path; entry leaves list → **id stale** for reuse |
| Bind confirm pending | `[itemSys+134]` non-zero until confirm/cancel (`sub_A22050`) |

**Stale id rule:** Never reuse a `ground_id` after rescan shows item gone; blacklist failed ids (`pickup_fail_blacklist_sec`).

---

## Thread requirement

| Context | Safe? |
|---------|-------|
| Game **main thread** (TimerProc queue) | **Yes** — current DLL path |
| Pipe worker thread | **No** — only queues to TimerProc |
| Arbitrary worker / CreateThread | **No** — legacy `call_ground_pickup` exists but is **not** wired to `M2_CMD_GROUND_PICKUP` |

Evidence: `main_cmd_needs_timer(M2_CMD_GROUND_PICKUP)==TRUE`; `timer_execute_busy_request` logs `TIMER_MAIN_THREAD`.

---

## Return values & failure modes

### Engine `TakeGroundItem` return (int)

| Return | Meaning |
|--------|---------|
| **1** | `SendGrabItem` called (request sent; **not** guaranteed inventory gain yet) |
| **0** | Any guard failed: dead, duplicate pending, id not in list, too far, owner, bad config, bind dialog opened, exception |

### Pipe / Runner semantics

| Layer | Success signal |
|-------|----------------|
| DLL `timer_do_pickup` | `eax` from `0x6219F0` (0 or 1); exception → 0 |
| Pipe `M2_CMD_GROUND_PICKUP` | `M2_STATUS_OK` if TimerProc finished; **`rsp.result` forced to 1 on OK** — does **not** mirror engine ret faithfully |
| Runner `PickupHelper` | `ground_pickup` pipe OK **and** rescan shows item **gone** after `pickup_verify_delay_sec` |

### Failure cases (static)

| Case | Engine | Runner behavior |
|------|--------|-----------------|
| Invalid / unknown `ground_id` | 0 (not in list) | pipe may still OK; verify fails → blacklist |
| Item picked by other player | entry removed | scan miss → skip |
| Too far | 0 | verify fail / never sent |
| Bag full | likely 0 or async fail | item stays on ground → blacklist after max attempts |
| Bind item | 0 + confirm UI | **unhandled** — do not auto-pick bind loot |
| Quiz/combat overlap | unknown RT | user freeze reports — **no call stack in repo** |

---

## Automation readiness

| Criterion | Status |
|-----------|--------|
| Function / RVA / args | **READY** (IDA + CE + DLL) |
| List scan / ground_id field | **READY** (CE traversal 2026-05-22) |
| Thread model | **READY** (TimerProc only) |
| Return / failure decode | **READY** static; pipe result mapping **DRIFT** |
| Bind-item / confirm UI | **NOT_READY** |
| Freeze-free auto loop | **NOT_READY** (reports only; shellcode path disabled) |
| E2E “scan → pick → gone → inv+1” log | **NOT_READY** in workspace |

**Verdict: `PARTIAL`**

- **Allowed:** single-shot manual test via `tools/pickup_debug.py`; TimerProc pickup when combat idle; strict cooldown + rescan verify.
- **Not allowed by default:** `auto_pickup_enabled=true` in production until live freeze repro + bind-path policy.

---

## Safe retry / cooldown (recommended)

```text
pickup_scan_interval_sec >= 2.5
pickup_max_attempts <= 3 per ground_id
pickup_fail_blacklist_sec >= 600
pickup_only_when_idle = true
pickup_pipe_timeout_sec <= 3
Never enable pickup_use_remote_shellcode
Verify: rescan ground list after pickup_verify_delay_sec (0.12–0.25)
```

---

## References

- `MEMORY_MAP.md` §12 Ground Item / Pickup Runtime Chain
- `runner_v2/core/offsets.py` — `GroundPickupCall`
- `m2_attack_dll/m2_attack_dll.c` — `timer_do_pickup`, `scan_ground_items`
- `tasks/reverse/R-008-pickup-stability-contract.md`
