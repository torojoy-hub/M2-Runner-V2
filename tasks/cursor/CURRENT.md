# Cursor Current Task

Owner: Cursor-Auto  
Updated: 2026-05-26

## Active: P7-A — Script Schema + Dry-run

**状态：** parser / validator / dry-run **就绪** — 见 `docs/SCRIPT_COMMANDS.md`

**不接：** Service、DLL、RPM、键鼠、eval、`app.py` 主流程

**Smoke：** `python tools/smoke_script_schema.py`

---

## Done: P4 — Pickup System

**结论：** **ARCH_READY** / **PASS_WITH_NOTES** — 见 `docs/PICKUP_SYSTEM.md`

**主线：** `PickupService` → `PickupHelper` → pipe `scan_ground`/`ground_pickup` → DLL **TimerProc** `timer_do_pickup`（**非** shellcode 默认路径）

**默认：** `auto_pickup_enabled=false` — **不开启拾取**

**禁止：** 扩大 `0x00400000` shellcode、第二套拾取 FSM、本轮 RUNTIME 实机

---

## Done: P3 — Potion System

**结论：** **ARCH_READY** / **PASS_WITH_NOTES** — 见 `docs/POTION_SYSTEM.md`

**主线：** `PotionService` → `potion.PotionManager`（独立线程）→ `read_hp_mp` → `scan_inventory_rpm` → `use_item_self(instance_id)` → verify

**禁止：** 第二 FSM、`0x00A20920` 直调、默认 `use_item_action` fallback、mock 代 RUNTIME

---

## Done: P2 — Quiz System

**结论：** **ARCH_READY**（非 RUNTIME_READY）— 见 `docs/QUIZ_SYSTEM.md`

**主线：** `QuizService` → DLL `quiz_state`/`read_quiz_capture` → `compute_answer` → 键盘+坐标确认 → 清理 pause → 恢复 combat

**禁止：** `quiz_guard`、第二 FSM、pipe/OCR fallback 默认开

---

## Done: P1 — Memory / DLL Contract

**前提：** P0 攻击基线 ~1h 稳定；C-006D PASS；版本已备份。  
**本轮：** 不写业务功能；不改 FSM / 答题 / 吃药 / 拾取 / 补给 / `app.py` 主流程。

### 状态

| 项 | 结果 |
|----|------|
| 唯一生产 DLL 配置 | `m2_attack_dll/m2_attack_dll2.dll` — **PASS** |
| DLL 运维硬规则入文档 | `docs/MEMORY_DLL_CONTRACT.md` §0 — **DONE** |
| build_info / route 拒攻 | `process_memory/dll.py` + `core_combat_plugin` — **已实现** |
| 产物清单 | `docs/P1_DLL_ARTIFACT_INVENTORY.md` — **只列不删** |
| smoke | `tools/smoke_p1_memory_dll_contract.py` — **OK** |

### DLL 运维硬规则（任何 DLL 改动必守）

1. 执行 `m2_attack_dll/build_and_copy.bat`
2. **完全关闭** `game_m2.exe`
3. **重新打开**游戏
4. **重启 Runner**，对新进程 **重新注入** DLL
5. 检查 Runner 启动日志

若出现：

```text
[V2_DLL] TEST_INVALID WARN already_injected ...
```

则：

- 当前 DLL 测试 **无效**
- 以 **进程内已加载 DLL** 为准；磁盘 `m2_attack_dll2.dll` 可能未生效
- **不允许 PASS**；不得在此基础上分析攻击/答题等业务
- 必须重启游戏并重新注入后再测

**原因：** Windows 不会在替换磁盘 DLL 后自动更新已注入模块。  
**准绳：** `docs/MEMORY_DLL_CONTRACT.md` §0 · `runner_v2/core/dll_ops.py`

---

## Attack Route（冻结 — 勿在 P1 改动）

```text
Python:  client.attack()  →  M2_CMD_ATTACK
DLL:     pipe_submit_main_cmd → TimerProc → wrapper @ 0x292F50
Profile: attack_path=timer_wrapper_0522 (resolve_attack_path 强制)
Route:   attack=dual_path;direct=pipe_thread;timer=M2_CMD_ATTACK+wrapper
```

**拒绝（`[V2_FATAL]` + `DLL_ROUTE_MISMATCH`）：**

```text
attack=pipe_thread_direct_legacy;timer_attack=false
```

**禁止：** `attack_direct_now` fallback · 第二攻击路径 · 新 DLL 命令 · 新 fallback。

---

## P1 交付索引

| 文档 | 用途 |
|------|------|
| `docs/MEMORY_DLL_CONTRACT.md` | 契约 SSOT、§0 运维、四一致、offset |
| `docs/MODULE_STATUS.md` | P1 ARCH_READY 表 |
| `docs/P1_DLL_ARTIFACT_INVENTORY.md` | 旧 DLL / tmp / archive 清单 |
| `tools/smoke_p1_memory_dll_contract.py` | 配置路径 + already_injected 无效 |

---

## 已完成主线（勿回退）

- **C-002** Service isolation（Quiz / Potion / Pickup / PauseToken）
- **C-006C** DLL route 与 `timer_wrapper_0522` 对齐
- **C-006D** 切图后 combat IDLE 诊断 + stale `combat.running` 恢复

---

## 下一任务候选（非 P1）

- P0 攻击 **RUNTIME_READY**：300 kill / 60 min 长跑证据
- `pickup_helper` shellcode 改 `module_base()`（P2，非 P1）
- `tasks/cursor/C-003` quiz_guard 清理（若未关）

---

## Stop Condition（P1）

审计交付完成时回复：

```text
P1 Memory/DLL Contract 审计交付完成（见 chat 六项）
```
