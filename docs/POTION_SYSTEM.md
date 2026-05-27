# Runner V2 — Potion System Contract (P3)

> **阶段结论：** **ARCH_READY**（主线已定；**非 RUNTIME_READY**）  
> **前提：** P0 `ATTACK_BASELINE_READY` · P1 `PASS_WITH_NOTES` · P2 Quiz `PASS_WITH_NOTES`  
> **禁止：** 第二套吃药 FSM、`core/potion_manager` 接主程序、Python 直调 `0x00A20920` / 远程 stub 吃药、默认开启 `use_item_action` fallback

---

## 1. 唯一主线（READY）

```text
app.py (start combat)
  → ServiceManager.services[] 含 PotionService
  → PotionService.start() → potion.PotionManager.start()
  → 独立线程 RunnerV2Potion._run()  [非 ServiceManager.tick 驱动]
       → PotionManager.tick()  每 auto_potion_check_interval_sec
            → mem.read_hp_mp()
            → _scan_inventory() → mem.scan_inventory_libmem() (= scan_inventory_rpm)
            → _find_potion_item(items, config_ids)   # 按 config_id 筛选
            → _use_potion() → writer.run_pipe:
                 默认: PipeGateway.use_item_self(instance_id)  # param1=instance_id
                 可选: use_item_action(config_id)  # 仅 auto_potion_use_action_first 或 instance 失败
            → sleep(verify_delay) → mem.read_hp_mp()  # HP/MP 上升验证
```

### 1.1 八问（审计 2026-05-26）

| # | 问题 | 答案 |
|---|------|------|
| 1 | **入口** | `PotionService` → `potion.PotionManager`（`services/potion_service.py` 仅包装 start/stop；`tick(snap)` **空操作**） |
| 2 | **HP/MP 读取** | `ProcessMemory.read_hp_mp()` — stage → player_system → player_obj → hp/mp 偏移（`process_memory/io.py`） |
| 3 | **背包扫描** | `scan_inventory_rpm()`（item_system 向量 RPM）；`scan_inventory_libmem` 为 **别名**，非 libmem 远程 |
| 4 | **药品筛选** | `config_id`：`hp_potion_config_ids` / `mp_potion_config_id`（+ `supply_*_item_id` fallback）；`instance_id>0` 且 `count>0` |
| 5 | **使用接口** | **READY：** `M2_CMD_USE_ITEM_SELF` → DLL `call_use_item_self(mode,slot,item_id)` @ **RVA 0x006210B0**（传 **instance_id**） |
| 6 | **cooldown** | `PotionManager._last_use_at` + `auto_potion_use_cooldown_sec`；检查间隔 `auto_potion_check_interval_sec` |
| 7 | **成功验证** | pipe_ok 后 `read_hp_mp()`：`hp_after > hp_before`（红）或 `mp_after > mp_before`（蓝）；日志 `verify ... ok=True` |

**与 `ServiceManager`：** 答题 pause **不**停吃药线程（`smoke_c004_potion_independent`）；combat 在 `pause_tokens` 时 skip tick，吃药独立线程照常。

**非主线：** `core/potion_manager.PotionManagerShell` — **未** 被 `app.py` / `PotionService` 引用（`tools/smoke_potion_manager.py` only）。

---

## 2. 参数契约

| 物品 | decimal | hex | 用途 |
|------|---------|-----|------|
| 红药丸 | **20158** | **0x4EBE** | HP；`ItemFilterIds.RED_POTION` / 默认 HP 列表首项 |
| 蓝香丸 | **20162** | **0x4EC2** | MP；`ItemFilterIds.BLUE_POTION` / `mp_potion_config_id` 默认 |

### 2.1 调用时传什么？

| 阶段 | 字段 | 说明 |
|------|------|------|
| **筛选背包** | `config_id` | 只用于 `_find_potion_item` 匹配 |
| **USE_ITEM_SELF（READY）** | `instance_id` | `gw.use_item_self(iid)` → DLL `param1=instance_id`，`mode=0` `slot=0` |
| **USE_ITEM_ACTION（非默认 READY）** | `config_id` | `gw.use_item_action(cid)` → DLL `sub_6538B0` thiscall（**与攻击同 RVA 族**，用药 config_id） |
| **禁止 Python 直调** | `0x00A20920` | `UseItemCall.INSTANCE_LOOKUP_RVA` — **pending**，无生产接线 |

### 2.2 路径状态

| API / 地址 | 状态 | 生产调用？ |
|------------|------|------------|
| `use_item_self(instance_id)` → DLL **0x006210B0** | **READY** | **是**（默认先） |
| `use_item_action(config_id)` → DLL **0x002538B0** | **EXPERIMENT** | 仅 `auto_potion_use_action_first` 或 `action_fallback` |
| `scan_inventory_rpm` | **READY** | **是**（吃药扫描） |
| `PipeGateway.scan_inventory` | **EXPERIMENT** | supply/pickup 用；**吃药未 fallback** |
| `0x00A20920` instance lookup | **DEPRECATED** | 文档 pending；**禁止** Python 直调 |
| `ProcessMemory` remote thread stub | **DEPRECATED** | pickup/shellcode；**非**吃药 |
| `core/potion_manager` Path B | **EXPERIMENT** | 未接主程序 |
| `PotionService.tick(snap)` | **DEPRECATED** | 空实现；线程 `_run` 为准 |

---

## 3. 旧路径 / 崩溃风险清单

| 路径 | 代码存在？ | 主程序调用？ | 崩溃/风险 | 处置 |
|------|------------|--------------|-----------|------|
| **0x00A20920** `INSTANCE_LOOKUP` | `offsets.py` 注释 | **否** | 历史：ECX 未满足易崩 | **禁止** 直调 |
| **0x006538B0** `use_item_action` | DLL + `m2_pipe_client` | **可选** | 与攻击共享 action；用药 item_id=**config_id** | 默认关；非 READY |
| **0x006210B0** `use_item_self` | DLL | **是** | 相对稳；DLL 有 SEH | **READY** |
| **libmem remote stub** | `io.py` CreateRemoteThread | pickup 等 | 非吃药路径 | 吃药 **禁止** |
| `scan_inventory_libmem` 名 | = `scan_inventory_rpm` | 是 | 无额外 libmem | 改名候选 |
| `action_fallback` | `potion._use_potion` | instance 失败时 | 可能误触 6538B0 | **默认关**；下轮可删 |
| `core/potion_manager` | 是 | **否** | N/A | EXPERIMENT / 合并候选 |
| combat 内吃药 | 已迁出 | 否 | — | DEPRECATED |

**注释漂移：** `potion.py` 头注释写「优先 libmem、instance 路径」— 实际为 **RPM 扫描 + pipe use_item_self**；以本文为准。

---

## 4. 配置一致性（2026-05-26）

### 4.1 键与读取方

| 键 | `config.py` DEFAULT | `runner_v2_config.json` | 读取 |
|----|---------------------|-------------------------|------|
| `auto_potion_enabled` | `True` | **`false`** | `PotionManager.tick` |
| `auto_potion_check_interval_sec` | `1.5` | `1.5` | 线程 wait |
| `auto_potion_use_cooldown_sec` | `2.0` | `2.0` | `_last_use_at` |
| `auto_potion_use_action_first` | **`False`** | `false` | `_use_potion` 顺序 |
| `hp_potion_config_ids` | `[20158,20159,20157]` | 同 | `_hp_potion_ids` |
| `hp_potion_config_id` | 无 DEFAULT | 无 | UI → 可选覆盖 |
| `mp_potion_config_id` | 无 DEFAULT | 无 | 默认 `supply_mp_item_id` **20162** |
| `hp_threshold` / `mp_threshold` | 无 DEFAULT | **无键** | 代码默认 **150 / 50** |
| `supply_hp_threshold` | `5` | — | **Supply 专用**，非吃药 |

### 4.2 结论

- **JSON 覆盖：** `auto_potion_enabled=false` → **当前运行自动吃药关闭**（用户配置，非 P3 代码改）。  
- **阈值：** 仅代码默认；UI 保存会写入 `hp_threshold`/`mp_threshold`（`app.py`），JSON 未持久化则用 150/50。  
- **无自相矛盾：** `use_action_first=false` 与「instance 优先」一致。  
- **缺口：** 注释称 pipe scan fallback，**代码未实现** pipe `scan_inventory` fallback。

---

## 5. cooldown / 防狂吃

| 机制 | 位置 |
|------|------|
| 用药冷却 | `_last_use_at` + `auto_potion_use_cooldown_sec`（HP 成功后 return，同 tick 不吃蓝） |
| 检查间隔 | 独立线程 `_stop.wait(check_interval)` |
| 状态日志节流 | `auto_potion_status_log_sec` |
| skip 日志节流 | `_skip_log(..., interval)` |

---

## 6. RUNTIME_READY 验收标准（真实游戏，非 mock）

连续 **10 次** 可触发用药（人为压低 HP 或 MP），每次：

1. 自动选中正确 **config_id**（红 20158 / 蓝 20162）并打出 `inst=0x........`  
2. 日志 `path=instance pipe_ok=True`（或明确记录 action 若启用 EXPERIMENT）  
3. `verify hp_before/after` 或 `mp_before/after` 显示 **上升**  
4. **无** 游戏卡死 / 崩溃 / 长期冻结  
5. Quiz `PAUSED_QUIZ` 期间仍能吃药（或明确记录策略例外）  
6. **无** 同一次低 HP 连发多次（cooldown 生效）  
7. 不影响攻击 FSM / DLL 攻击路径  
8. 满足 P1 DLL §0（无 `WARN already_injected`）  

**证据：** 运行日志 + 可选 `tools/smoke_c004_potion_independent.py`（mock gateway，**不能** 代 RUNTIME_READY）。

---

## 7. P3 审计结论

| 项 | 状态 |
|----|------|
| 唯一主线 | `PotionService` → `potion.PotionManager` 线程 |
| 第二 FSM | **无**（`PotionManagerShell` 未接 app） |
| 参数契约 | 筛 **config_id**，用 **instance_id**（READY） |
| P3 代码改动 | **无**（仅文档） |

**smoke：** `tools/smoke_c004_potion_independent.py`（隔离/配置逻辑，非实机）
