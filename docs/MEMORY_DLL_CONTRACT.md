# Runner V2 — Memory & DLL Contract

> **单一真相源：** `runner_v2/core/offsets.py` + `m2_attack_dll/m2_attack_dll.c` + `m2_attack_dll/offsets_from_python.h`  
> **同步工具：** `tools/sync_dll_offsets.py`  
> **禁止：** 在业务代码中硬编码 `0x00400000` 绝对地址；运行时必须 `module_base("game_m2.exe") + RVA`

---

## 0. DLL 运维硬规则（任何 DLL 改动必守）

**禁止** 只对照「源码 + 磁盘 `m2_attack_dll2.dll`」就宣布 PASS。Windows **不会**在替换磁盘 DLL 后自动更新已加载进 `game_m2.exe` 的模块。

### 0.1 有效测试前置（五步，缺一即无效）

| # | 动作 | 未做则 |
|---|------|--------|
| 1 | 已执行 `m2_attack_dll/build_and_copy.bat` | 磁盘产物可能不是本次源码 |
| 2 | **游戏进程已完全退出并重新打开** | 进程内仍是旧 DLL |
| 3 | **Runner 重新启动**并对新进程 **重新注入** | pipe 连到旧模块 |
| 4 | 启动日志中 **build time + route** 与本次编译一致；**file mtime/pe** 与磁盘 `m2_attack_dll2.dll` 一致 | 四一致 FAIL |
| 5 | 日志 **不得** 出现 `WARN already_injected` | 见 §0.2 |

### 0.2 `WARN already_injected` → 测试无效

日志出现（含前缀）：

```
[V2_DLL] TEST_INVALID WARN already_injected pid=...
```

则：

- **当前测试结果无效** — 不得标 PASS、不得写 RUNTIME_READY、不得关审计项  
- **禁止** 在此基础上继续分析攻击/答题/拾取等业务逻辑（根因可能是旧 DLL，不是业务）  
- **必须**：完全退出 `game_m2.exe` → 必要时再跑 `build_and_copy.bat` → 新开游戏 → 重启 Runner → 确认无 `WARN already_injected` 后再测  

日志校验辅助：`runner_v2/core/dll_ops.py::runtime_dll_logs_invalid()` / `assert_runtime_dll_logs_valid()`；smoke：`tools/smoke_p1_memory_dll_contract.py`。

### 0.3 审计时允许看的证据

| 有效 | 无效（单独不足） |
|------|------------------|
| 新进程启动日志（mtime/pe/build/route/attack_path） | 仅 `m2_attack_dll.c` diff |
| 注入后 `build_info` 与磁盘 mtime 同批次 | 仅磁盘 DLL 存在 |
| 无 `TEST_INVALID WARN already_injected` | 热替换 DLL 未重启游戏 |

---

## 1. 生产 DLL（唯一）

| 项 | 值 |
|----|-----|
| 源码 | `m2_attack_dll/m2_attack_dll.c` |
| 头文件 | `m2_attack_dll/m2_attack_dll.h` |
| 构建 | `m2_attack_dll/build_and_copy.bat` |
| **配置路径** | `dll_attack_path`: `m2_attack_dll/m2_attack_dll2.dll` |
| 目标名（远期） | `dll/m2_bridge.dll` — **P1 收敛时重命名，当前不得多份并行配置** |

### 1.1 Build route 字符串（DLL 自报）

**当前源码定义（`M2_DLL_ROUTE`）：**
```
attack=dual_path;direct=pipe_thread;timer=M2_CMD_ATTACK+wrapper
```

**Python 主路径实际使用：**
- `M2_CMD_ATTACK` → `pipe_submit_main_cmd` → **TimerProc 主线程** → wrapper @ `0x292F50`
- **不使用** `M2_CMD_ATTACK_DIRECT_NOW`（Python 侧已禁用）

**拒绝的旧 route（触发 `[V2_FATAL]`）：**
```
attack=pipe_thread_direct_legacy;timer_attack=false
```

**校验函数：** `core/attack_profile.py::mainline_dll_route_ok()`

### 1.2 启动日志验收（P1）

必须同时出现：

```
[V2_DLL] file mtime=... pe=... attack_path=timer_wrapper_0522 path=.../m2_attack_dll2.dll
[V2_DLL] build <date> <time> file=m2_attack_dll.c route=attack=dual_path;...timer...wrapper
[V2_CORE] attack_path=timer_wrapper_0522 attack_cmd=M2_CMD_ATTACK timer_attack=true attack_offset=00292F50
```

| 字段 | 含义 | 实现位置 |
|------|------|----------|
| file **mtime** | 磁盘 DLL 修改时间 | `process_memory/dll.py::_log_dll_file_info` |
| **pe** | PE TimeDateStamp | 同上（读 PE 头） |
| **build** date/time | DLL 编译时间（pipe） | `_log_dll_build_info` → `M2_CMD_BUILD_INFO` |
| **route** | `M2_DLL_ROUTE` 自报 | 同上 |
| **attack_path** | Python 主路径（须 `timer_wrapper_0522`） | 注入前 `_log_dll_file_info` + `core/attack_profile.py` |

**route 与 attack_path 不一致：** `mainline_dll_route_ok(route)` 为 false → `[V2_FATAL]` + `_dll_route_ok=False` → `ensure_dll_attack_route()` / `CoreCombatPlugin` 拒攻（`DLL_ROUTE_MISMATCH`）。逻辑：`dll.py::_apply_dll_route_check`。

**已注入旧 DLL：** 若 `is_dll_injected(pid)` 为 true，打 `TEST_INVALID WARN already_injected`（见 **§0.2**）— **该次运行不得 PASS**；须重启游戏并重新注入后再验收。此后 `build_info` 的 route 仍不对则 `[V2_FATAL]`。

**配置路径 SSOT：** `config.py::PRODUCTION_DLL_REL_PATH` + `audit_production_dll_path()`；与 `configs/runner_v2_config.json` 必须一致。非法路径打 `[V2_DLL] WARN config dll_attack_path: ...`（不阻断注入，但不得作为生产配置）。

**file mtime 必须 ≥ 源码最后修改时间**；build time 必须匹配本次编译；游戏进程必须重启后注入（不可在旧 DLL 已加载进程上测试）。

**旧 DLL / 临时文件清单（不自动删）：** `docs/P1_DLL_ARTIFACT_INVENTORY.md`

### 1.3 编译命令

```bat
cd m2_attack_dll
build_and_copy.bat
```

---

## 2. Pipe 协议（Python ↔ DLL）

| 组件 | 路径 |
|------|------|
| 客户端 | `runner_v2/m2_pipe_client.py` |
| 注入 | `runner_v2/m2_dll_injector.py` |
| 写线程 | `runner_v2/pipe_writer.py` |
| 网关 | `runner_v2/pipe_gateway.py` |
| 管道名 | `\\.\pipe\M2RunnerV2_Attack_{pid}` |

### 2.1 攻击相关命令

| CMD | 值 | Python 调用 | 执行线程 | 状态 |
|-----|-----|-------------|----------|------|
| `M2_CMD_ATTACK` | 1 | `client.attack()` | TimerProc → wrapper | **生产** |
| `M2_CMD_ATTACK_DIRECT_NOW` | — | `client.attack_direct_now()`（**仅定义，Python 主程序禁止调用**） | pipe thread direct | **DEPRECATED** |
| `M2_CMD_SET_ATTACK_MODE` | — | flush_dll_config | pipe | **生产** |
| `M2_CMD_SET_ATTACK_OFFSET` | — | flush_dll_config | pipe | **生产** |
| `M2_CMD_SET_RATE_LIMIT` | — | flush_dll_config | pipe | **生产** |
| `M2_CMD_BUILD_INFO` | — | `client.build_info()` | pipe | **生产** |

### 2.2 攻击配置默认值（`config.py`）

| 键 | 默认值 | 说明 |
|----|--------|------|
| `attack_path` | `timer_wrapper_0522` | 被 `resolve_attack_path()` 强制 |
| `dll_attack_mode` | `0` | wrapper 模式 |
| `dll_attack_offset` | `0x292F50` | wrapper RVA |
| `dll_attack_rate_min_interval_ms` | `800` | 与 0522 对齐 |
| `dll_attack_rate_max_per_minute` | `30` | |
| `attack_global_min_interval_sec` | `0.8` | FSM 侧间隔 |

---

## 3. 攻击函数契约

| 名称 | RVA | 用途 | Python/DLL |
|------|-----|------|------------|
| Wrapper (0522) | `0x00292F50` | 主线程 timer 攻击 | **M2_CMD_ATTACK** |
| Direct core | `0x002538B0` (`sub_6538B0`) | pipe-thread legacy | **禁止 Python 调用** |
| `AttackCall.CORE_RVA` | `0x002538B0` | RpmAttackGateway tools | **EXPERIMENT only** |

**Calling convention（direct）：** thiscall，`ECX = action`（来自 stage+0x38）

**Wrapper proof：** 目标 HP 下降 → `[V2_PROGRESS]`；HP≤0 → `[V2_DEATH] reason=hp_zero`

---

## 4. 内存读取契约

### 4.1 模块与基址

```python
GAME_MODULE = "game_m2.exe"
base, size = mem.module_base(GAME_MODULE)  # 运行时 ASLR 基址
addr = base + StaticRVA.STAGE             # 正确
# 错误: 0x00400000 + rva  作为运行时唯一路径
```

`DEFAULT_GAME_IMAGE_BASE = 0x00400000` **仅用于（非运行时读内存路径）：**
- `offsets.py::image_abs()` 开发/文档工具
- 逆向 evidence / 注释中的绝对址示例

### 4.1.1 Runtime `0x00400000` 状态（P1 — 未完全清零）

| 项 | 说明 |
|----|------|
| **唯一 runtime 硬编码例外** | `runner_v2/pickup_helper.py::_build_shellcode` 使用 `DEFAULT_GAME_IMAGE_BASE`（`0x00400000`）+ RVA 构造远程 shellcode |
| **当前默认** | `config.py` / 用户 JSON 中 `auto_pickup_enabled` 通常为 **False**（拾取默认关闭）；例外路径在启用远程 shellcode 拾取时才会执行 |
| **P1 结论** | **不得** 声称「runtime 已无 `0x00400000`」；P1 仅登记例外 |
| **关闭条件** | **Pickup** 进入 **RUNTIME_READY** 之前，必须改为 `module_base("game_m2.exe") + RVA`（见 `docs/PICKUP_SYSTEM.md` §2） |
| **P4 默认** | `pickup_use_remote_shellcode=false` + `auto_pickup_enabled=false` → shellcode **不触发** |

其余 `runner_v2/` 运行时代码须 `module_base(GAME_MODULE) + RVA` / `static_addr()`，禁止 `0x00400000 + offset` 作为唯一读内存路径。

### 4.2 关键静态 RVA（`StaticRVA`）

| 符号 | RVA | 用途 |
|------|-----|------|
| `STAGE` | `0x00E3DEB4` | 游戏 stage 指针槽 |
| `CLIENT_PTR_SLOT` | `0x00E438DC` | client 指针 |
| `TRADE_SESSION_HANDLE` | `0x00E429FC` | 交易会话 |
| `PLAYER_WORLD_X_FALLBACK` | `0x00DED268` | 玩家 X fallback |
| `PLAYER_WORLD_Y_FALLBACK` | `0x00DED26C` | 玩家 Y fallback |

### 4.3 Stage 子系统偏移（`StageChild`）

| 偏移 | 子系统 |
|------|--------|
| `0x38` | ACTION |
| `0x3C` | PLAYER_SYSTEM |
| `0x44` | MONSTER_SYSTEM |
| `0x48` | ITEM_SYSTEM |
| `0x68` | SKILL_SYSTEM |
| `0x6C` | TRADE_SYSTEM |
| `0xD0` | PATHFIND |

### 4.4 玩家坐标（优先顺序）

1. `player_obj + PlayerLayout.ACTOR_UNIT + UNIT_WORLD_X/Y` (`0x10D88 + 0x50/0x54`)
2. `player_obj + WORLD_X/Y` (`0x2F08/0x2F0C`)
3. 静态 fallback `StaticRVA.PLAYER_WORLD_X/Y`

实现：`core/player.py::PlayerReader.read_world_xy`

### 4.5 怪物树（RPM + DLL scan）

| 层级 | 偏移类 |
|------|--------|
| 树遍历 | `MonsterTree` |
| 对象 HP/坐标 | `MonsterObject` |
| 存活标记 | `MonsterObject.MARKER_00/28` + config 签名值 |

DLL：`M2_CMD_SCAN_MONSTERS`；fallback RPM：`process_memory/scan.py`

---

## 5. 其他 DLL 能力（按服务归属）

| CMD | 服务归属 | 状态 |
|-----|----------|------|
| `QUIZ_STATE` / `QUIZ_FILL_AND_SUBMIT` | QuizService | READY |
| `SCAN_GROUND` / `GROUND_PICKUP` | PickupService | READY |
| `USE_ITEM_SELF` / `USE_ITEM_ACTION` | PotionService | READY |
| `SCAN_INVENTORY` | SupplyService | READY |
| `TRADE_SELL` / `TRADE_BUY` | TradeService (待建) | EXPERIMENT |
| `NPC_REPLY` | NpcService (待建) | EXPERIMENT |
| `MOVE_TO` | RouteService (待建) | stub |

**所有 pipe 写操作必须经 `PipeWriter.run_pipe()`**（Bus V2 单线程契约）。

---

## 6. 禁止事项（契约层）

1. 不得新增第二个生产 DLL 路径或配置开关切换攻击实现  
2. 不得在 Python 攻击失败时 fallback 到 `attack_direct_now` / RPM thiscall  
3. 不得在 `runner_v2/` 业务代码写死 `0x00400000 + RVA`（tests/tools 除外且须标注）  
4. 不得从 `MEMORY_REBUILD_PACK/` import 运行时逻辑  
5. 旧 DLL 注入进程必须重启；route 不匹配必须 `[V2_FATAL]` 并拒攻  
6. 不得用 PostMessage / 全局键鼠模拟替代内存攻击/拾取契约（答题键盘输入除外）

---

## 7. 证据与审计文件

| 路径 | 内容 |
|------|------|
| `reverse/evidence/current_memory_contracts.md` | 内存证据 |
| `MEMORY_REBUILD_PACK/AUTO_REVERSE_REPORT_20260524.md` | 逆向基准 |
| `CONTRACT_BOARD.md` | 模块 READY 标记 |
| `tools/smoke_c006c_dll_route.py` | route 校验 smoke |
| `tools/smoke_p1_memory_dll_contract.py` | 生产 DLL 路径 + attack_path SSOT |
| `docs/P1_DLL_ARTIFACT_INVENTORY.md` | archive/delete 候选清单 |
| `tools/ci/check_dll_untouched.py` | DLL 变更 CI |

---

## 8. 待修正文档/注释（非代码，P1 清理）

| 位置 | 问题 |
|------|------|
| `m2_attack_dll.h` 文件头 | 仍描述 ATTACK=pipe direct |
| `MEMORY_MAP.md` | 应用 RVA 表述替代绝对 0x00400000 |

以 **本文 + `core/offsets.py`** 为运行契约准绳。
