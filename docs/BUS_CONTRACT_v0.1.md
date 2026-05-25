# RUNNER V2 总线契约 v0.1

见 `runner_v2/event_bus.py` 中的数据类型定义。

## 模块

| 文件 | 角色 |
|------|------|
| `event_bus.py` | 快照 / Intent / 全局状态 |
| `memory_radar.py` | 只读刷新 → `SnapshotTick` |
| `pipe_writer.py` | 写队列 + `call_sync`（攻击/用药/答题经单线程管道） |
| `quiz_guard.py` | 答题盾 |
| `snapshot_util.py` | 快照 ↔ `MonsterRow` |
| `app.py` | 总装：`radar → bus → quiz → supply → combat.tick(snap)` |

## 配置

- `bus_architecture_enabled`: true（默认）启用总线主循环；false 回退旧 `combat.tick()` 自扫怪。
- `combat_attack_via_writer` / `potion_via_writer`: true（默认）管道写走 `PipeWriter.call_sync`。

## 启动日志

应出现：`[V2_BUILD] bus_arch=2026-05-23 radar+writer+plugins`
