# Pickup Event-Driven Design

Owner: trae-AUTO  
Date: 2026-05-26  
Status: Design Ready — Awaiting Implementation

---

## 1. 背景与问题

当前拾取实现存在以下问题：
- 高频盲扫地面物品（常驻全局扫描）
- 与攻击争抢 TimerProc 资源
- 拾取失败无限重试风险
- 拾取与战斗状态耦合（`pickup_only_when_idle` 已废弃）

目标：改为**事件驱动**模式，仅在怪物死亡后触发局部扫描。

---

## 2. 事件来源

### 2.1 事件发布者：CombatFsm

`CombatFsm` 在以下状态转换时发布 `pickup_candidate` 事件：

| 状态转换 | 触发条件 | 事件字段 |
|---------|---------|---------|
| `target_cleared` | 目标被成功击杀（`WAIT_DEATH` → `IDLE`） | monster_id, death_x, death_y, death_time |
| `hp_zero` | 检测到目标 HP = 0（保险） | 同上 |
| `target_gone` | 目标消失且上一帧 HP 极低 | 同上（降级） |

### 2.2 事件数据结构

```python
@dataclass
class PickupCandidateEvent:
    monster_id: int      # 怪物类型 ID
    death_x: float       # 死亡 X 坐标
    death_y: float       # 死亡 Y 坐标
    death_time: float    # 时间戳（time.time()）
    source: str          # "target_cleared" | "hp_zero" | "target_gone"
```

### 2.3 发布方式

通过 `EventBus` 发布：
```python
# core/combat_fsm.py
if transition in ("target_cleared", "hp_zero", "target_gone"):
    self._bus.publish(PickupCandidateEvent(...))
```

---

## 3. 拾取服务行为

### 3.1 服务订阅

`PickupService` 订阅 `PickupCandidateEvent`：
```python
# services/pickup_service.py
self._bus.subscribe(PickupCandidateEvent, self._on_pickup_candidate)
```

### 3.2 处理流程

```
收到 PickupCandidateEvent
    ↓
延迟 0.3~0.8s（抖动避免，可配置）
    ↓
局部 scan_ground_items(death_x, death_y, radius=100)
    ↓
过滤：只拾取白名单物品
    ↓
逐物品 ground_pickup(ground_id)
    ↓
去重：记录已拾取 ground_id
    ↓
达到 max_pickup_per_event 或 无物品 → 结束
```

### 3.3 关键参数（配置项）

| 配置键 | 默认值 | 说明 |
|--------|--------|------|
| `pickup_delay_min_sec` | 0.3 | 死亡后最小延迟 |
| `pickup_delay_max_sec` | 0.8 | 死亡后最大延迟（随机） |
| `pickup_scan_radius` | 100 | 扫描半径（游戏坐标） |
| `pickup_max_per_event` | 3 | 单事件最多拾取次数 |
| `pickup_whitelist_config_ids` | [] | 白名单物品列表 |

### 3.4 去重机制

- 内存中维护 `picked_ground_ids: set[int]`（TTL 30s）
- 每次 `ground_pickup` 前检查 `ground_id` 是否已拾取
- TTL 过期后自动清理，防止内存泄漏

---

## 4. 禁止事项

| 禁止项 | 理由 | 当前状态 |
|--------|------|---------|
| 常驻全局高频扫地 | 浪费资源，干扰攻击 | 旧实现有，新设计禁止 |
| 攻击中抢 TimerProc | 导致攻击延迟/失败 | 旧实现有，新设计禁止 |
| 拾取失败无限重试 | 卡死风险 | 旧实现有，新设计限制次数 |
| 拾取影响战斗状态机 | 解耦需求 | 新设计完全解耦 |
| 扩大 `0x00400000` 依赖 | P1 例外，禁止新增 | 新设计只用 `module_base + RVA` |

---

## 5. 验收标准

### 5.1 量化指标

| 指标 | 目标值 | 测量方法 |
|------|--------|---------|
| pickup scan 次数 / 死亡事件数 | ≈ 1:1 | 日志统计 `[PICKUP_SCAN]` vs `[MONSTER_DEATH]` |
| pickup scan 次数 / 游戏 tick | 不随 tick 增长 | 长时间挂机后 scan 次数 ≈ 死亡数 |
| 战斗中断次数 | 0 | 日志无 `[ATTACK_DELAYED_BY_PICKUP]` |
| 拾取卡死次数 | 0 | 日志无 `[PICKUP_STALL]` |

### 5.2 测试场景

1. **打怪 100 只**
   - 开启拾取：验证 scan 次数 ≈ 100（±10）
   - 关闭拾取：验证 scan 次数 = 0，战斗正常

2. **密集死亡场景**
   - 多只怪物同时死亡
   - 验证每个死亡事件独立触发拾取
   - 验证去重不跨事件泄漏

3. **长时间挂机**
   - 1 小时连续运行
   - 验证 scan 次数不随时间线性增长
   - 验证内存无泄漏（`picked_ground_ids` 清理）

---

## 6. 实现计划

### Phase 1：事件发布（CombatFsm）
- [ ] `CombatFsm` 添加 `PickupCandidateEvent` 发布逻辑
- [ ] 补充 `monster_id` 获取（从 `MonsterRecord`）
- [ ] 补充死亡坐标获取（从最后一帧 `MonsterSnapshot`）

### Phase 2：事件消费（PickupService）
- [ ] `PickupService` 订阅事件
- [ ] 实现延迟调度（`threading.Timer` 或 `loop.call_later`）
- [ ] 实现局部扫描（`scan_ground_items` 带中心点+半径）

### Phase 3：去重与限制
- [ ] 实现 `picked_ground_ids` 缓存（TTL 30s）
- [ ] 实现 `max_pickup_per_event` 限制
- [ ] 实现配置项读取

### Phase 4：验收测试
- [ ] 编写 `smoke_c007_pickup_event_driven.py`
- [ ] 真实游戏 100 kill 测试
- [ ] 长时间挂机测试

---

## 7. 与现有代码关系

| 现有组件 | 关系 | 变更 |
|---------|------|------|
| `pickup_helper.py` | 复用 | 保留 `ground_pickup`，移除高频扫描 |
| `pickup_service.py` | 主要修改 | 改为事件订阅模式 |
| `combat_fsm.py` | 新增发布 | 死亡时发布事件 |
| `event_bus.py` | 无变更 | 已有能力 |
| `m2_attack_dll.c` | 无变更 | 已有 `scan_ground_items` |

---

## 8. 风险与缓解

| 风险 | 缓解措施 |
|------|---------|
| 死亡坐标不准 | 使用最后一帧怪物坐标，允许 100 半径容错 |
| 物品掉落延迟 | 0.3~0.8s 延迟覆盖大部分情况 |
| 多只怪物重叠死亡 | 每个事件独立处理，去重只针对同一 ground_id |
| 配置项遗漏 | 默认值安全（关闭拾取） |

---

## 9. 文档索引

- `docs/PICKUP_SYSTEM.md` — 现有拾取系统文档
- `docs/MODULE_STATUS.md` §P4 — 拾取子系统状态
- `docs/MEMORY_DLL_CONTRACT.md` §4.1.1 — `0x00400000` 例外登记
