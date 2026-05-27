# Cursor Current Task

Owner: Cursor-Auto  
Updated: 2026-05-27

## 收口审计（本轮 — 不新增功能）

**约束：** 本轮审计**不**再改战斗逻辑、DLL、答题逻辑、`app.py` 主循环；仅维护本文与交付分类。

---

## 当前稳定主线（一句话）

| 域 | 状态 |
|----|------|
| **攻击** | 稳定主线 **`attack_path=timer_wrapper_0522`** → `M2_CMD_ATTACK` → DLL Timer `0x292F50`（**ATTACK_BASELINE_READY**，非 RUNTIME_READY） |
| **答题** | **实机成功至少 1 次**；无限重答 / `PAUSED_DIALOG_P0` 残留已修（post-submit 不再按时间清 `_typed_key`）；**success 计数**已改为清理时立即 finalize；**连续长跑验收进行中** |
| **登录** | **P1 infra 完成**（`runner_v2/login/` + dry-run + `HwndInputDriver`）；**未接 `app.py`**，坐标仍为占位 |
| **拾取** | **事件化**（`pickup_events.py` + `PickupService` 集成）；**`auto_pickup_enabled=false` 默认关闭**，不得默认开启 |
| **R015 地图/门** | UI + pipe 链路已接；**`pf_dump` 实机 FAIL**（pipe `result≠1` 或 `%TEMP%` 无有效 txt → `logs/pathfind` **0 bytes**）；**AC 实机未 PASS** |
| **R014B move_to** | 此前实机 **PASS**（`SetPathfindDest` 主线程）；与 R015 导出独立 |

---

## DLL 运维（任何实机前必做）

1. `m2_attack_dll\build_and_copy.bat`
2. **完全退出** `game_m2.exe`
3. 重开游戏 → Runner **重新注入**（勿信 `attached existing dll` 即最新磁盘 DLL）
4. 失败时查 `%TEMP%\attack_diag_<pid>.log` 中 `PF_DUMP` / `MOVE_TO` 行

---

## 改动文件分类表

### A — Runtime（Runner 主进程 / 注入后生效）

| 文件 | 主题 | 实机 |
|------|------|------|
| `runner_v2/core/offsets.py` | `SET_PATHFIND_DEST` RVA | 已 PASS（R014B） |
| `runner_v2/core/combat_fsm.py` | FSM 小改 | 随攻击基线 |
| `runner_v2/core/dll_ops.py` | DLL route / 诊断 | 注入后 |
| `runner_v2/core_combat_plugin.py` | 战斗插件 | 攻击基线 |
| `runner_v2/m2_pipe_client.py` | `pf_dump` 校验 `result==1`、quiz 包 | 答题 / R015 |
| `runner_v2/manager.py` | quiz pause 恢复、`PAUSED_DIALOG_P0` 强制 resume | 答题 |
| `runner_v2/pipe_gateway.py` | dialog / quiz / move_to / pf | 答题 / 路线 |
| `runner_v2/pipe_writer.py` | `force_dialog_refresh` | 答题 |
| `runner_v2/process_memory/dll.py` | `pf_dump` / `move_to` 封装 | R015 / R014B |
| `runner_v2/services/quiz_service.py` | 答题 FSM、post-submit 清理、tracker finalize | **连续验收中** |
| `runner_v2/services/pickup_service.py` | 拾取事件队列 | 默认关 |
| `runner_v2/pickup_helper.py` | 拾取辅助 | 默认关 |
| `runner_v2/pickup_events.py` | 拾取事件模型 | 默认关 |
| `runner_v2/event_bus.py` | 事件字段 | 随服务 |
| `runner_v2/config.py` | `dialog_post_submit_clear_sec`、`pickup_*` 默认 | 配置 |
| `runner_v2/quiz_runtime_tracker.py` | 答题统计 / P2 进度 UI 数据 | 答题 |
| `runner_v2/quiz_ui.py` | 答题 Tab 只读面板 | UI |
| `runner_v2/route_portal_ui.py` | 地图/门 Tab、`连接 DLL` | R015 |
| `runner_v2/pathfind_dump_util.py` | dump 等待/复制 | R015 |
| `runner_v2/login/*` | 登录 P1（**未接 app**） | 仅 smoke |
| `runner_v2/app.py` | **仅 UI**：答题 Tab、地图/门 Tab、去掉 `_drain_logs` 里 10Hz `refresh_route_map` | 不重改主循环 |

### B — Runtime（DLL — 需重编译 + 重注入）

| 文件 | 主题 | 实机 |
|------|------|------|
| `m2_attack_dll/m2_attack_dll.c` | `MOVE_TO` 主线程、`PF_DUMP` V2/V1、quiz hook、diag | **R015 待 PASS** |
| `m2_attack_dll/m2_attack_dll.h` | 命令/结构 | 同上 |
| `m2_attack_dll/m2_attack_dll.def` | 导出 | 同上 |
| `m2_attack_dll/offsets_from_python.h` | 偏移同步 | 同上 |
| `m2_attack_dll/build_and_copy.bat` | 构建脚本 | 运维 |

### C — Docs / Evidence（不进进程）

| 文件 | 用途 |
|------|------|
| `docs/REQ_ROUTE_PORTAL_DUMP_UI.md` | R015 需求 |
| `docs/PICKUP_EVENT_DESIGN.md` | 拾取事件设计 |
| `docs/SCRIPT_COMMAND_SERVICE_MAP.md` | 脚本映射 |
| `docs/MODULE_STATUS.md` | 模块状态（+7 行本轮） |
| `reverse/evidence/r014b_pathfind_moveto.md` | R014B 证据 |
| `reverse/evidence/r015_route_portal_ui_acceptance.md` | R015 AC 表（待填实机） |
| `reverse/evidence/chat_service_contract.md` | 聊天契约更新 |

### D — Tools / Smoke（开发机 `python tools/...`）

| 文件 | 用途 |
|------|------|
| `tools/smoke_quiz_pause_clear.py` | 答题 pause 清理 |
| `tools/smoke_quiz_tracker.py` | tracker |
| `tools/smoke_pickup_event.py` | 拾取事件 |
| `tools/smoke_login_infra.py` | 登录 dry-run |
| `tools/smoke_login_real_probe.py` | 登录 HWND P1 |
| `tools/smoke_r015_route_portal_ui.py` | R015 无头链 |
| `tools/m2_dump_pathfind_portals.py` | 门户 dump CLI |
| `tools/r014a_route_portal_probe.py` | 路线 probe |
| `tools/pf_dump_test.py` | pf_dump 测试 |
| `tools/smoke_p1_memory_dll_contract.py` | P1 契约 |
| `tools/sync_dll_offsets.py` | 偏移同步 |

### E — Config / Gitignore（本地）

| 文件 | 用途 |
|------|------|
| `configs/accounts.example.yaml` | 登录示例（无真密码） |
| `.gitignore` | `+ configs/accounts.yaml` |

---

## 哪些是 runtime 代码

**算 runtime（游戏 + Runner 跑起来会用）：**

- 上表 **A + B** 全部
- `app.py` 中：ServiceManager 装配、`QuizService`/`PickupService`、Writer/Radar 主循环 — **未改主循环逻辑**；本轮只加 Tab / 去掉地图 10Hz 刷屏

**不算 runtime（仓库内但进程不加载）：**

- **C** 全部、`tools/*`、`configs/accounts.example.yaml`

**隔离 runtime（可 import，未接 app）：**

- `runner_v2/login/*` 全套

---

## 哪些只是 docs / tools

- **Docs：** `docs/REQ_*`、`docs/PICKUP_*`、`docs/SCRIPT_*`、`docs/MODULE_STATUS.md`
- **Evidence：** `reverse/evidence/r014b_*`、`r015_*`、`chat_service_contract.md`
- **Tools/Smoke：** `tools/smoke_*`、`m2_dump_pathfind_portals.py`、`r014a_route_portal_probe.py` 等

---

## 哪些需要实机验收

| 优先级 | 项 | 通过标准 | 当前 |
|--------|-----|----------|------|
| P0 | 攻击基线长跑 | 300 kill / 60 min，无永久 IDLE | 基线已有，**非 RUNTIME_READY** |
| P0 | 答题连续 | 无无限重答；框消失后 `RUNNING` + success 计数 +1 | **进行中**（代码已修，待长跑） |
| P1 | R015 `pf_dump` | `[V2_ROUTE_UI] portal dump OK`，`logs/pathfind/*.txt` **>0** 且含 `Portal=` | **FAIL**（0 bytes / pipe fail） |
| P1 | R014B `move_to` | 角色走到目标、dist 下降 | **此前 PASS** |
| P2 | 拾取事件 | 手动开 `auto_pickup_enabled` 后事件→拾取闭环 | **未默认测** |
| P2 | 登录 P2 | 真实 hwnd + 坐标 + `LoginService` 到 DONE | **未开始**（P1 仅 infra） |

---

## Smoke 速查（本机无游戏）

```powershell
python tools/smoke_login_infra.py
python tools/smoke_login_real_probe.py
python tools/smoke_quiz_pause_clear.py
python tools/smoke_quiz_tracker.py
python tools/smoke_pickup_event.py
python tools/smoke_script_schema.py
python tools/smoke_p1_memory_dll_contract.py
```

R015 / pf_dump **必须实机**（DLL + 站在目标地图）。

---

## 已完成主线（勿回退）

- **C-002** Service isolation
- **C-006C** `timer_wrapper_0522` DLL route
- **C-006D** combat IDLE / stale dialog 恢复
- **C-003** 无 `quiz_guard`（`QuizService` 唯一）

---

## Active / 下一候选

| 任务 | 说明 |
|------|------|
| **答题连续验收** | 重启 Runner 后长跑，看 success/P2 与无 `PAUSED_DIALOG_P0` |
| **R015 实机** | 重编译 DLL → 重注入 → 地图/门导出非空 txt |
| **登录 P2** | 坐标配置 + 脚本接 `HwndInputDriver`（仍不进 app） |
| **拾取** | 仅在有计划时手动开启并审事件队列 |

---

## Stop Condition（收口审计）

审计交付完成时回复：

```text
项目收口审计完成（见 chat 分类表 + tasks/cursor/CURRENT.md）
```
