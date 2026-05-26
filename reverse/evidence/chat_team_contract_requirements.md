# R-011 · Chat / Team / Scene Data Contract — Requirements Audit

**Status:** `REQUIREMENTS_ONLY` (no addresses committed for Chat; no runtime changes this round)  
**Date:** 2026-05-26  
**Consumer:** P7 script DSL (`listen_chat`, `send_chat`, `wait_teammate`, `route_to`, `follow_target`)  
**Scope:** Reverse / memory **capability checklist** for team-coordination scripts — **not** full implementation.

---

## Reference scenario (acceptance narrative)

**Captain** types in chat:

```text
祭祀,跟我来[-3717,3320]
```

**Priest script** must:

1. Confirm sender is **leader** (captain).
2. Parse coordinates from text.
3. `route_to` / `follow_target` to `(-3717, 3320)`.
4. On arrival, `send_chat` → `祭祀已到位`.

**Captain script** must:

1. `send_chat` with the command string.
2. `wait_teammate` `role=祭祀` `range=150`.
3. Continue next steps when priest is in range.

Example YAML (dry-run only today): `examples/scripts/team_priest_follow.yaml`.

---

## Status legend

| Tag | Meaning |
|-----|---------|
| **READY** | Static + RT evidence sufficient to define contract field(s) and safe read path |
| **UNKNOWN** | Not in board/evidence; hypothesis only |
| **NEED_CE** | Needs live Cheat Engine / session proof (values, stability, encoding) |
| **NEED_IDA** | Needs IDA decompile / xref / structure layout before CE is efficient |

**Note:** `READY` here means **reverse contract can be written**; Dev `ChatService` / wired `TeamScanGateway` may still be **NOT_READY**.

---

## Capability → script command map

| Script need | Command / variable | Primary service |
|-------------|-------------------|-----------------|
| Read chat + sender + channel | `listen_chat`, `last_chat_*` | **ChatService** |
| Send team message | `send_chat` | **ChatService** |
| Leader check | `listen_chat.sender=leader` | **ChatService** + **TeamService** |
| Parse `祭祀,跟我来[x,y]` | ScriptRuntime regex | **ChatService** (text in) |
| Move to parsed XY | `follow_target` / `route_to` | **RouteService** + **Scene** |
| Wait priest in range | `wait_teammate` | **TeamService** |
| Self position / map gate | `x`, `y`, `current_map`, `scene_id` | **Scene** + existing **PlayerReader** |

---

## A. ChatService

### A.1 Requirements table

| # | Capability | Script use | Status | Evidence / next step |
|---|------------|------------|--------|----------------------|
| A1 | Read **latest** chat line text (UTF-8 or game encoding) | `listen_chat.pattern`, `last_chat_text` | **UNKNOWN** | No `ChatApi` on `CONTRACT_BOARD.md`. **NEED_IDA:** chat log buffer / UI list ctrl. **NEED_CE:** capture one team line after manual send. |
| A2 | Read **sender display name** (and/or stable id) | `sender: leader`, `last_chat_sender` | **UNKNOWN** | Team player **name** at `player_obj+0x158` is **READY** for *nearby scan*, not proven for *chat attribution*. **NEED_IDA:** chat message struct links sender oid/name. |
| A3 | Read **channel** (队伍 / 附近 / 系统 / 私聊) | `listen_chat.channel: team` | **UNKNOWN** | **NEED_IDA:** channel enum on send/recv path. **NEED_CE:** send same text on team vs nearby; diff memory or packet flag. |
| A4 | **Send** chat on chosen channel | `send_chat` | **UNKNOWN** | **NEED_IDA:** send function (likely UI edit + submit). **NEED_CE:** breakpoint on send; no `PostMessage`/`SendInput` in bot — prefer DLL Intent or game call. |
| A5 | Distinguish **self vs other** | Avoid reacting to own `send_chat` | **UNKNOWN** | **NEED_CE:** compare sender id/name to local `player_obj+0x11C` / name ptr. |
| A6 | **Message sequence / id** (dedupe) | Prevent re-trigger on stale line | **UNKNOWN** | **NEED_CE:** does buffer append-only? Is there a monotonic index? |
| A7 | **History depth** / ring buffer | How far back can we read | **UNKNOWN** | **NEED_CE:** scroll UI vs fixed N lines in memory. |
| A8 | Regex capture → script vars (`save: x/y`) | Priest coord parse | **READY** (script layer) | Parser/validator only (`runner_v2/script/`). No game memory. |

### A.2 Proposed contract shape (target — not proven)

```text
ChatSnapshot:
  seq: int              # monotonic if exists; else hash(text+sender+ts)
  channel: enum         # team | nearby | system | whisper | unknown
  sender_name: str
  sender_player_id: int # 0 if unknown
  text: str             # normalized for pattern match
  is_self: bool
  received_at: float     # host monotonic clock when polled
```

### A.3 ChatService reverse backlog (priority)

| Priority | Task | Method |
|----------|------|--------|
| P0 | Locate **recv path** storing last N messages | **NEED_IDA** → **NEED_CE** |
| P0 | Map **channel** field on recv | **NEED_CE** A/B team vs nearby |
| P1 | Locate **send** callable (Intent-only wrapper later) | **NEED_IDA** |
| P1 | Prove **sender_id** or name ptr stable for team lines | **NEED_CE** |
| P2 | **Dedup** policy (seq vs text+time) | **NEED_CE** soak test |

---

## B. TeamService

### B.1 Requirements table

| # | Capability | Script use | Status | Evidence / next step |
|---|------------|------------|--------|----------------------|
| B1 | **Nearby player list** (id, x, y) | `wait_teammate`, distance checks | **READY** (scan chain) | `TeamApi.scan_players` — `player_sys+0x94` tree, unit xy `+0x10D88+0x50/54` (`CONTRACT_BOARD.md`, CE PID 38568, 21 rows). Dev: `StubTeamScanGateway` only. |
| B2 | **Player display name** | Match `role=祭祀` by name config | **READY** (per-object) | `name_ptr` @ `player_obj+0x158`, Big5/ASCII noted on board. **NEED_CE:** encoding for Chinese names. |
| B3 | **Player runtime id** | Dedup, leader match | **READY** | `DWORD[player_obj+0x11C]`; resolver `sub_61A290` / `sub_62BD10`. |
| B4 | **Job / class** (祭祀 / 战士 / …) | `wait_teammate.role: 祭祀` | **UNKNOWN** | Board: *"job/level fields per scanned player"* still needed. **NEED_IDA** on `player_obj` or party struct. **NEED_CE:** party window vs scan list correlation. |
| B5 | **Party / team membership** (who is on *my* team) | Filter scan list to teammates only | **UNKNOWN** | Scan is **nearby**, not party roster. **NEED_IDA:** party list object. **NEED_CE:** teammate leaves range but stays in party UI. |
| B6 | **Leader player id** / `is_leader` | `listen_chat.sender: leader` | **UNKNOWN** | `TeamState.leader_id` exists in shell but **not** wired from memory. **NEED_IDA:** party leader flag. **NEED_CE:** captain vs member on two clients. |
| B7 | **Teammate world coordinates** | `wait_teammate range=150` | **READY** (same as B1 xy) | Use scan row unit coords; validate vs captain **READY** player coords (`player_world_coords.md`). |
| B8 | **Distance** captain ↔ priest | `range=150` | **READY** (derived) | `hypot(dx,dy)` once both positions + **same map** (see D3). |
| B9 | **Role → config mapping** | Until B4 found: `name` / manual `leader_id` | **READY** (config) | Script sets `leader_id` or matches `sender_name` string — no memory. |

### B.2 `wait_teammate` minimum contract

```text
wait_teammate(role?, name?, range, timeout) succeeds when:
  EXISTS member IN team_or_nearby_filter
  AND (role match OR name match)
  AND distance(self, member) <= range
  AND same_scene(self, member)   # see D3 — NEED_CE
```

### B.3 TeamService reverse backlog

| Priority | Task | Method |
|----------|------|--------|
| P0 | Wire **scan_players** RPM gateway (no new reverse) | Dev only |
| P0 | **Party roster** vs **nearby scan** separation | **NEED_IDA** + **NEED_CE** |
| P1 | **Leader id** field | **NEED_IDA** + **NEED_CE** two-account |
| P1 | **Class/job** id or string | **NEED_IDA** + **NEED_CE** |
| P2 | Name encoding normalization (Big5 → UTF-8) | **NEED_CE** |

---

## C. Scene / Route

### C.1 Requirements table

| # | Capability | Script use | Status | Evidence / next step |
|---|------------|------------|--------|----------------------|
| C1 | **Self world X/Y** | `route_to`, `follow_target`, distance | **READY** | `player_obj+0x10D88+0x50/54`; fallback `game+0xDED268` (`player_world_coords.md`). |
| C2 | **Current map name** / **scene_id** | `current_map`, `route_to.map` | **PARTIAL → NEED_CE** | Pathfind inline scene strings (`pathfind+0xA4`, `+0x504`) — **unreliable** per R-001. **NEED_CE:** stable scene code at map change (portal RT: snm16/snm17). |
| C3 | **SetPathfindDest** / walk to XY | `route_to`, `follow_target` | **NEED_IDA** static **READY**; execute **NEED_CE** | RVA `0x00672420`; chain `pathfind=[stage+0xD0]`. DLL `call_move_to` **stub**. Bot E2E **NOT_READY**. |
| C4 | **Portal / map transition** | Long-distance `route_to` across maps | **READY_RT_PORTAL** (manual) | CE bidirectional 大梁↔雲夢湖; graph static CSVs. Bot automation **NEED_CE** optional. |
| C5 | **Map doors / teleport points** | Supply routes | **PARTIAL** | Portal AABB layout `0x00D96590` static; full graph **NEED_CE** per new map. |
| C6 | **Parsed chat coords valid on current map** | Priest run to `[-3717,3320]` | **UNKNOWN** | Chat does not include map name. **NEED_CE:** coords OOB on wrong map behavior. Script should gate: `current_map` or distance sanity. |
| C7 | **follow_target** with `{{var}}` | Priest script | **READY** (DSL) | Dry-run only; execution needs C3. |

### C.2 Route intent dependencies (captain / priest scenario)

```text
Captain: send_chat (C none) -> wait_teammate (B1,B7,B8,C1,C2?)
Priest:  listen_chat (A*) -> follow_target (C1,C3,C6) -> send_chat (A4)
```

### C.3 Scene/Route reverse backlog

| Priority | Task | Method |
|----------|------|--------|
| P0 | **scene_id** stable read at runtime | **NEED_CE** on portal cross |
| P0 | Bot-call **0x00672420** same-map walk to chat coords | **NEED_CE** + DLL wire |
| P1 | `current_map` string for script `route_to.map` | **NEED_CE** + table |
| P2 | Cross-map route planner integration | static graph + portal RT |

---

## D. Risks & failure modes

| # | Risk | Impact on scenario | Status | Mitigation (design) |
|---|------|-------------------|--------|---------------------|
| D1 | **Chat history stale** — old `祭祀,跟我来[...]` re-triggers | Priest runs to wrong place | **UNKNOWN** | **NEED_CE:** seq/id; script: match only if `seq` increased or age &lt; N sec |
| D2 | **Self-echo** — priest hears own `祭祀已到位` | False parse | **UNKNOWN** | **NEED_CE** A5; filter `is_self` / ignore own name |
| D3 | **Coords cross-map** — captain on 云梦湖, coords from 大梁 | Priest pathfind fail / wrong sector | **UNKNOWN** | **NEED_CE**; script: require `current_map` match or captain include map in text |
| D4 | **Nearby list after map change** — ghosts or empty | `wait_teammate` false positive/negative | **UNKNOWN** | **NEED_CE** on portal; clear scan cache on `scene_id` change |
| D5 | **Encoding** — chat UI Big5/GBK vs UTF-8 script | Regex miss `祭祀` | **UNKNOWN** | **NEED_CE** capture bytes; normalize in ChatService |
| D6 | **Party vs nearby** — priest not in scan range 150 but in party | Captain waits forever | **UNKNOWN** | **NEED_IDA** party roster; or increase range / use party positions |
| D7 | **Leader detection wrong** — nearby player named like leader | Wrong obedience | **UNKNOWN** | Prefer **player_id** not display name; **NEED_CE** captain id |
| D8 | **38C-style stale state** (quiz lesson) | N/A chat; analogous **chat buffer not cleared** | **UNKNOWN** | Treat UI hidden vs memory non-zero separately if chat has dual state |
| D9 | **Regex injection / chat spam** | Multi-bot react | **UNKNOWN** | Rate limit; `seq` dedupe; optional whitelist sender id |
| D10 | **Route stub** — priest “arrives” in logs only | Captain proceeds incorrectly | **READY** (known) | Do not mark script RT READY until C3 E2E |

---

## E. Summary matrix (READY / UNKNOWN / NEED_*)

| Area | READY | UNKNOWN | NEED_CE | NEED_IDA |
|------|-------|---------|---------|----------|
| **ChatService** | Script regex only (A8) | A1–A7 | A1–A7 RT proof | A1–A4 structure |
| **TeamService** | B1–B3, B7–B8 (scan+xy+id); B9 config | B4–B6 | B4–B6, B2 encoding | B4–B6 layout |
| **Scene/Route** | C1; C4 static portal RT | C6 | C2–C3, C5–C6 | C3 call graph (done static) |
| **Risks** | D10 route stub known | D1–D9 | D1–D9 | D6 party struct |

**Overall R-011 contract readiness:** `NOT_READY` for automated team-chat scripts — **requirements captured**; Chat **greenfield**; Team **partial** (scan only); Route **partial** (coords READY, move NOT_READY).

---

## F. Suggested reverse tasks (hand to IDA/CE owner)

| ID | Title | Output artifact |
|----|-------|-----------------|
| R-011-A1 | Chat recv buffer + channel enum | `reverse/evidence/chat_recv_contract.md` |
| R-011-A2 | Chat send callable + encoding | `reverse/evidence/chat_send_contract.md` |
| R-011-B1 | Party roster + leader id + job field | `reverse/evidence/team_party_contract.md` |
| R-011-C1 | Stable `scene_id` + map name read | Update `current_memory_contracts.md` § route |
| R-011-C2 | E2E `SetPathfindDest` to arbitrary XY | DLL + CE proof row in `CONTRACT_BOARD.md` |

---

## G. Code / doc references (no changes required this round)

| Asset | Relevance |
|-------|-----------|
| `docs/SCRIPT_PLANNING_TEMPLATE.md` §6 | Scenario source |
| `docs/SCRIPT_COMMANDS.md` | `listen_chat`, `send_chat`, `wait_teammate` Intent names |
| `examples/scripts/team_priest_follow.yaml` | Dry-run example |
| `CONTRACT_BOARD.md` `TeamApi.scan_players` | B1–B3 |
| `reverse/evidence/player_world_coords.md` | C1 |
| `reverse/evidence/current_memory_contracts.md` | Route § S1, Team §5 |
| `runner_v2/core/team_manager.py` | Shell; `StubTeamScanGateway` |
| `runner_v2/core/contracts/types.py` | `TeamMember`, `RouteGoal` |

---

## H. Explicit non-goals (this audit)

- No new addresses committed for Chat APIs.
- No `app.py` / combat / quiz / potion / pickup changes.
- No DLL `PostMessage` / RPM chat reads in production path.
- No claim that `team_priest_follow.yaml` is runtime-executable end-to-end.
