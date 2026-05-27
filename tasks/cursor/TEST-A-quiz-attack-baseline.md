# 实机测试 A：攻击基线 + 自动答题

**目标：** 在 6h 攻击单体 OK 前提下，只开自动答题，验证是否污染攻击基线。  
**失败时：** 不修代码 → 保存日志 → 标注失败类型 A–G。

---

## 1. 前置

| 项 | 要求 |
|----|------|
| DLL | `m2_attack_dll/m2_attack_dll2.dll` 已注入；日志 `[V2_DLL] attack_path=timer_wrapper_0522` |
| 攻击基线 | 此前 **仅打怪 ≥6h** 无卡死（拾取/吃药/补给/答题均关） |
| 脚本系统 | **不接真实执行**（P7 dry-run only） |

---

## 2. 配置（测试 A）

在 `configs/runner_v2_config.json` 中确保：

| 键 | 值 |
|----|-----|
| `attack_path` | `timer_wrapper_0522` |
| `auto_pickup_enabled` | `false` |
| `auto_potion_enabled` | `false` |
| `supply_enabled` | `false` |
| `dialog_p0_enabled` | `true` |
| `dialog_auto_answer_enabled` | `true` |

**建议一并设置（避免误判）：**

| 键 | 建议值 | 原因 |
|----|--------|------|
| `dialog_keyboard_fallback_on_pipe_fail` | `false` | 避免 pipe 失败后键盘二次提交 |
| `dialog_max_pause_sec` | `25` | 当前仓库 JSON 若为 `0`，pause token 约 0.05s 即过期，易抖动/重复提交 |

一键合并（会先备份 JSON）：

```powershell
cd "RUNNER V2"
python tools/apply_test_a_config.py
```

补丁源：`configs/test_A_quiz_attack.patch.json`

**坐标：** 确认 `dialog_input_point` / `dialog_ok_point` 与当前分辨率一致（仓库 JSON 已有示例坐标）。

---

## 3. 启动与时长

1. **备份** `logs/runner_v2.log`（或清空后新开一轮，便于切片）。
2. 启动 Runner → 绑定游戏 → 开始战斗。
3. **连续运行 ≥2 小时**（建议 2–3h），挂机图需能自然弹出验证码/答题。

---

## 4. 观察项（每次答题）

人工或日志核对：

| # | 检查 | 日志关键字 |
|---|------|------------|
| 1 | 识别到题（operands） | 无长期 `[V2_QUIZ_SVC] waiting operands`；有 `typing answer=` |
| 2 | 算对并输入 | `[V2_QUIZ] typing answer=<n>` |
| 3 | 点确认 | `[V2_QUIZ] answer submitted` |
| 4 | **≤3s 恢复攻击** | 随后出现 `[V2_CORE] resume from dialog`；`[V2_COMBAT_SKIP] pause_token` 停止 |

**不应出现：**

- 同一题反复 `typing answer`（repeated submit loop）
- 题窗已关仍长期 `pause_token` / `paused_for_dialog`（PAUSED_QUIZ 残留）
- 长期 `waiting operands` / `residual quarantined`（old operands / stale anti_ptr）
- 游戏无响应（卡死）

---

## 5. 通过条件

- [ ] ≥2h 未卡死  
- [ ] ≥3 次完整答题（识别 → 输入 → 确认 → 恢复）  
- [ ] 无 PAUSED_QUIZ / `paused_for_dialog` **残留**（关窗后仍不打）  
- [ ] 单次答题后攻击中断 **≤30s**  

---

## 6. 结束后日志

```powershell
python tools/extract_quiz_log_context.py --context 30
python tools/check_test_a_log.py
```

产出：

- `logs/test_A_quiz_slices/slice_*.log` — 每段锚点 ±30 行  
- `logs/test_A_quiz_slices/summary.txt` — 汇总  

**保留：** 完整 `logs/runner_v2.log` + 上述切片目录。

---

## 7. 失败分类（不修代码）

| 类型 | 现象 | 日志线索 |
|------|------|----------|
| **A** | 不识别题 | 仅 `waiting operands`，无 `typing answer` |
| **B** | 算错答案 | `typing answer=` 与游戏正确答案不符 |
| **C** | 输入错误 | 有点击/输入日志但框内数字错 |
| **D** | 不点确认 | 有 `typing` 无 `answer submitted`；或 `submit failed` |
| **E** | 答题后残留 | 关窗后仍 `pause_token` / `pause dialog` 无 `resume` |
| **F** | 游戏卡死 | 客户端冻结；日志停更 |
| **G** | 攻击不恢复 | 无 `resume from dialog`；长期 `[V2_COMBAT_SKIP]` |

在 issue/备注中写：`TEST-A FAIL <字母>` + 时间戳 + 切片文件路径。

---

## 8. 主路径（代码，供对照）

`QuizService` → snapshot `quiz_active` / operands → `compute_answer` → `quiz_input.type_and_submit_answer` → `PauseTokenManager` → `manager._apply_pause_state` → `CoreCombatPlugin.pause_for_dialog` / `resume_from_dialog`。

详见 `docs/QUIZ_SYSTEM.md`。
