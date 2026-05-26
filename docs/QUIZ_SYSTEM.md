# Runner V2 — Quiz System Contract (P2)

> **阶段结论：** **ARCH_READY**（主线已冻结；**非 RUNTIME_READY**）  
> **前提：** P0 `ATTACK_BASELINE_READY` · P1 `PASS_WITH_NOTES`  
> **禁止：** 恢复 `quiz_guard.py`、第二套答题 FSM、YOLO/VU/OCR 默认路径、pipe/键盘双 fallback 默认开启

---

## 1. 唯一主线（READY）

```text
BusRunnerLoop.run_once()
  → MemoryRadar.refresh_dialog_main() / get_snapshot()
  → PipeWriter.schedule_dialog_refresh → PipeGateway.read_dialog()
       → M2PipeClient.quiz_state() + read_quiz_capture()  [DLL]
  → ServiceManager.tick(snap)
  → QuizService.tick(snap)
       → 检测：snap.dialog (quiz_active ∧ countdown>0 ∧ anti_ptr>0)
       → 操作数：dlg.a2/a3/op；缺失时 run_pipe(read_quiz_capture)
       → 答案：quiz_input.compute_answer(a2, a3, op)
       → 输入+确认：quiz_input.type_and_submit_answer()
            → 点击输入框坐标 → 清场 → 数字键 → 点击 OK 坐标
       → 清理：dialog 不 active → _clear_state() → PauseToken release
  → ServiceManager._apply_pause_state()
       → pause token 存在 → PAUSED_QUIZ + combat.pause_for_dialog("quiz")
       → token 清空 → RUNNING + combat.resume_from_dialog()
```

### 1.1 主线八问（审计 2026-05-26）

| # | 问题 | 位置 |
|---|------|------|
| 1 | **入口** | `QuizService.tick` ← `ServiceManager.tick` ← `BusRunnerLoop.run_once`；`app.py` 注册 `QuizService` |
| 2 | **检测来源** | `DialogSnapshot` ← `PipeWriter._dialog_cache` ← `PipeGateway.read_dialog()` → `quiz_state()` |
| 3 | **操作数来源** | 快照 `a2/a3/op`；不足时 `QuizService._poll_operands()` → `read_quiz_capture()` |
| 4 | **答案计算** | `quiz_input.compute_answer`（op 1–4 算术/拼接/右数位） |
| 5 | **输入方式** | `SendInput` + `PostMessage` WM_CHAR（数字）；**非** pipe fill、**非** paste |
| 6 | **确认方式** | `PostMessage` 左键点击 `dialog_ok_point`（默认 600,477）；**非** pipe submit、**非** `dialog_send_enter`（未接线） |
| 7 | **清理状态** | `QuizService._clear_state`：release pause、`typed_key=None`、residual 计时清零 |
| 8 | **恢复 combat** | `ServiceManager._apply_pause_state`：无 pause token → `RUNNING` + `resume_from_dialog()` |

### 1.2 `quiz_guard.py` 删除证明

| 检查 | 结果 |
|------|------|
| 文件 `runner_v2/quiz_guard.py` | **不存在** |
| `runner_v2/**/*.py` 含 `quiz_guard` / `QuizGuard` | **0**（`tools/smoke_c003_no_quiz_guard.py` 断言） |
| `core_combat_plugin.py` | **无** quiz 逻辑 |
| 主循环 | **仅** `QuizService` |

---

## 2. 路径状态表（READY / EXPERIMENT / DEPRECATED）

| 路径 | 状态 | import 主程序？ | 配置可启用？ | 处置 |
|------|------|-----------------|--------------|------|
| **QuizService + quiz_input** | **READY** | 是 | `dialog_p0_enabled` + `dialog_auto_answer_enabled` | **保留** |
| **DLL `quiz_state` / `read_quiz_capture`** | **READY** | 是（经 PipeGateway） | 隐式（需 DLL 注入） | **保留** |
| `quiz_text.parse_question_text` | **EXPERIMENT** | **否** | 无 | 删除候选 / 仅 tools |
| `ProcessMemory.read_quiz_question_text` | **EXPERIMENT** | **否** | 无 | RPM 文本；非主线 |
| `PipeGateway.quiz_submit` / `quiz_submit_sync` | **EXPERIMENT** | **否** | **无接线** | 非 READY；勿标 pipe submit |
| `dialog_keyboard_submit_*` | **DEPRECATED** | **否** | 存在但 **代码未读** | 文档标废弃；下轮删键 |
| `dialog_pipe_submit_enabled` | **DEPRECATED** | **否** | JSON 有；**未读** | 同上 |
| `dialog_send_enter` | **DEPRECATED** | **否** | 默认 True 但 **quiz_input 未用** | 同上 |
| `dialog_math_roi` / `question_class_names` | **DEPRECATED** | **否** | YOLO/VU 遗留键 | 无 OCR 路径 |
| `quiz_guard.py` | **DEPRECATED** | — | — | **已删除** |
| `quiz_hook.py`（根 stub） | **DEPRECATED** | 否 | — | → `tools/quiz_hook.py` 开发用 |
| `tools/quiz_hook.py` | **EXPERIMENT** | tools only | — | libmem hook 实验 |
| `MEMORY_REBUILD_PACK/.../quiz_*` | **DEPRECATED** | 否 | — | archive |
| `core_combat_plugin` 内嵌答题 | **DEPRECATED** | 否 | — | 已迁出 |
| OCR / YOLO / VU 答题 | **DEPRECATED** | **禁止** | — | CI `check_no_old_arch` |
| PostMessage 点击/按键（主线） | **READY** | 是 | `dialog_input_point` / `dialog_ok_point` | 答题 UI **允许**；非“模拟攻击” |

---

## 3. 残留隔离机制

| 残留 | 机制 |
|------|------|
| **pause token** | `inactive` / `residual` / 服务关闭 → `_pause.release(owner="quiz")`；TTL `dialog_max_pause_sec` |
| **typed state** | `_typed_key`；inactive → `None`；同题 `(anti,a2,a3,op)` 不重复提交 |
| **old a2/a3/op** | 随 `DialogSnapshot` 刷新；inactive 后不再答题 |
| **stale anti_ptr** | 无 operands ≥2.5s → `dialog_residual_ignore_sec` 隔离 + `_clear_state(residual)` |
| **combat paused** | token 清空 → `resume_from_dialog()`；C-006D `_recover_stale_combat` 兜底 |
| **PAUSED_QUIZ** | `_apply_pause_state` 仅在 token 存在时设置；清除后 → `RUNNING` |
| **repeated submit** | `_typed_key == key` 时直接 return |

**窗已关但 DLL 仍报旧题：** 以 `quiz_active ∧ countdown>0 ∧ anti>0` 为准；若不满足走 inactive 清理。operands 长期无效走 residual 隔离，**不**无限 pause、**不**重复键入旧答案。

**未接线（文档化缺口）：** `dialog_stale_silence_sec` / `dialog_stale_log_sec` 等键当前 **未被 QuizService 读取**；下轮可接或标 DEPRECATED。

---

## 4. 输入 / 确认定版（单 READY 路径）

| 步骤 | 实现 | 技术 |
|------|------|------|
| 聚焦窗口 | `find_window_by_pid` | Win32 |
| 点输入框 | `_click_point(dialog_input_point)` | `PostMessage` LB DOWN/UP |
| 清空 | `_clear_input` | VK_END + Backspace |
| 数字 | `_send_numeric_keys` | `SendInput` + `PostMessage` WM_CHAR |
| 确认 | `_click_point(dialog_ok_point)` | `PostMessage` LB DOWN/UP |

**非 READY（不得默认）：** pipe `CMD_QUIZ_FILL_AND_SUBMIT`、paste、仅 Enter（`dialog_send_enter` 未实现）、OCR 读屏。

---

## 5. 配置一致性（2026-05-26 审计）

### 5.1 主线门禁（QuizService 实际读取）

| 键 | `config.py` DEFAULT | `runner_v2_config.json` | 说明 |
|----|---------------------|-------------------------|------|
| `dialog_p0_enabled` | `True` | `false` | **JSON 覆盖关闭答题** |
| `dialog_auto_answer_enabled` | `True` | `false` | 同上 |
| `dialog_max_pause_sec` | — | `0` | DEFAULT 用 25.0；JSON 为 0 → TTL 0 |
| `dialog_residual_ignore_sec` | — | `60` | residual 隔离 |
| `dialog_input_point` | `None` → 默认坐标 | `[420,455]` | 主线用坐标 |
| `dialog_ok_point` | `None` → 默认坐标 | `[600,477]` | 主线用坐标 |

### 5.2 未接线 / 误导键（勿当 READY）

| 键 | DEFAULT | 问题 |
|----|---------|------|
| `dialog_keyboard_submit_enabled` | `False` | **无任何 `.py` 读取** |
| `dialog_keyboard_fallback_on_pipe_fail` | `True` | **未读取**；且与「禁 fallback」冲突 |
| `dialog_pipe_submit_enabled` | 仅 JSON | **未读取** |
| `dialog_keyboard_submit_first` | 仅 JSON | **未读取** |
| `dialog_send_enter` | `True` | **quiz_input 未用 Enter 确认** |

### 5.3 推荐生产默认（文档目标，下轮可对齐 DEFAULT/json）

```text
dialog_p0_enabled = true
dialog_auto_answer_enabled = true
dialog_keyboard_* = false / 删除
dialog_pipe_submit_enabled = false
dialog_keyboard_fallback_on_pipe_fail = false
dialog_input_point / dialog_ok_point = 实测坐标
```

**真实可用路径（当前代码）：** 键盘数字 + 坐标确认（经 PostMessage/SendInput）。**Pipe submit 不是 READY。**

---

## 6. RUNTIME_READY 验收标准（真实游戏，非 mock）

连续 **10 次** 有效答题，每次满足：

1. 答案正确（与 `compute_answer` 一致）  
2. 数字成功输入（日志 `[V2_QUIZ] typing answer=...`）  
3. OK 坐标点击成功（日志 `[V2_QUIZ] answer submitted`）  
4. 结束后 **≤3s** `runner_state=RUNNING` 且 combat 恢复攻击  
5. 无同一 `(anti,a2,a3,op)` 重复 submit 环  
6. 无 residual operands 长期 pause（无 `[V2_QUIZ_SVC] waiting operands` 超过 2.5s 仍 pause）  
7. 无 `PAUSED_QUIZ` 残留（窗关后心跳 `runner=RUNNING`）  
8. 日志有 `_clear_state` / `pause_cleared` / `resume from dialog` 证据  
9. 同轮不影响攻击/吃药/拾取（攻击仍 `[V2_PROGRESS]`）  
10. DLL 运维 §0 满足（无 `WARN already_injected`）

**证据文件：** 运行日志 + 可选 `tools/r010_quiz_live_proof.py`（非 mock，人工执行）。

---

## 7. P2 审计结论

| 项 | 状态 |
|----|------|
| 唯一主线 | **已建立**（QuizService） |
| 旧路径 | 已列 §2；`quiz_guard` 已删 |
| 配置 | **PARTIAL** — 存在未接线键；JSON 与 DEFAULT 不一致 |
| 业务代码改动（P2 本轮） | **无**（仅文档） |

**smoke：** `tools/smoke_c003_no_quiz_guard.py`
