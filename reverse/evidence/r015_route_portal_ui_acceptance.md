# REQ-R015 地图/门 UI 一期 — 验收记录

**范围：** `runner_v2/route_portal_ui.py`、`pathfind_dump_util.py`、`ProcessMemory.pf_dump`、`m2_pipe_client.pf_dump`、`M2_CMD_PF_DUMP` / `call_pf_dump`（主线程 Timer）。  
**不含：** 战斗、答题、吃药、拾取、补给；自动过图；`ROUTE_EXECUTION_POINTS.csv` 回写。

**链路：**

```
UI「导出传送门」→ mem.pf_dump(scene_id) → pipe M2_CMD_PF_DUMP
  → DLL pipe_submit_main_cmd → call_pf_dump → %TEMP%\m2_pf_dump_scene{N}_{pid}_{tick}.txt
  → copy_dump_to_logs → logs/pathfind/{stamp}_scene{N}_pathfind_portals.txt
```

**无头复现（等同 UI 导出）：**

```powershell
python tools/smoke_r015_route_portal_ui.py --auto-pid --scene-id 17 --inject
```

---

## AC1–AC6 验收表

| ID | 验收项 | 通过标准 | 结果 | 证据 |
|----|--------|----------|------|------|
| **AC1** | Runner 存在「地图/门」页签 | `app.py` `_build_route_tab` → `build_route_portal_tab` | **PASS** | 代码：`runner_v2/app.py` L459–462 |
| **AC2** | 「刷新地图」显示指纹 + 坐标 | `fp_a4`/`fp_504` 非空且 `ok`；坐标 `(x,y)` 或明确失败文案 | **待实机** | 主日志 `[V2_ROUTE_UI] refresh_map OK fp_a4=...` |
| **AC3** | 「从指纹填入」scene_id | 指纹含 `snm17` 等 → 填入 `17` | **待实机** | 主日志 `[V2_ROUTE_UI] fill scene_id OK -> 17` |
| **AC4** | 「导出传送门」→ `logs/pathfind/` 非空 txt | 文件 `>0` 字节，含 `Portal=` 行 | **待实机** | 见下方样例路径 |
| **AC5** | 主日志明确 OK / FAIL | 成功：`portal dump OK -> ...`；失败：`portal dump FAIL: <原因>` | **PASS（代码）** | 加固于 `route_portal_ui._route_log*` |
| **AC6** | 未改战斗/答题/吃药/拾取/补给 | 本任务 diff 仅 R015 所列文件 + smoke/doc | **PASS** | git diff 范围检查 |

---

## 实机导出 scene 17（操作员填写）

**前置：** 关游戏 → `m2_attack_dll\build_and_copy.bat` → 开游戏 → Runner 扫描/锁定/启动（注入）。

**UI 步骤：**

1. 站 **大梁**（scene 17 / `snm17`）
2. 「地图/门」→ **刷新地图** → 确认指纹与坐标
3. **从指纹填入** 或确认 `scene_id=17`
4. **导出传送门** → 预览区有 `Portal=` 行

**主日志期望：**

```
[V2_ROUTE_UI] pf_dump scene_id=17 pid=XXXXX
[V2_ROUTE_UI] portal dump OK -> ...\logs\pathfind\YYYYMMDD_HHMMSS_scene17_pathfind_portals.txt (... bytes, portals=N)
```

**样例文件路径（导出成功后填写）：**

```
logs/pathfind/<YYYYMMDD_HHMMSS>_scene17_pathfind_portals.txt
```

**实机日志摘录（粘贴）：**

```
（在此粘贴 Runner 主日志中含 [V2_ROUTE_UI] 的行）
```

---

## 加固摘要（本交付）

| 模块 | 变更 |
|------|------|
| `pathfind_dump_util.py` | `wait_for_dump_file`、`count_portal_lines`、复制失败时 `read_bytes` 回写 |
| `route_portal_ui.py` | 统一 `portal dump OK/FAIL` 日志；等待 temp；强制复制到 `logs/pathfind` |
| `tools/smoke_r015_route_portal_ui.py` | 无头验收脚本 |
| `tools/m2_dump_pathfind_portals.py` | 复用 `pathfind_dump_util` |

---

## 已知限制（一期）

- `scene_id` 仅作 dump 标签；须与当前地图 PathFind 数据一致（通常用 `snmXX` 解析值）。
- 不做自动过图、不解析目标地图名、不写 CSV。
- `Portal=0` 行仍可能出现；以非零 Portal 行为准选门点（R-014C）。
