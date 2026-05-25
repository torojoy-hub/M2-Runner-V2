# Audit items 9–23 (Runner V2)

| # | Issue | Status | Notes |
|---|--------|--------|-------|
| 9 | DLL shared mem/pipe ACL | **Fixed** | `init_pipe_security_attributes()` on `CreateFileMapping` and `CreateNamedPipe` (`m2_attack_dll.c`). Recompile DLL. |
| 10 | `DLL_PROCESS_DETACH` deadlock | **Fixed** | Removed `WaitForSingleObject` on pipe thread during detach; signal shutdown only. Recompile DLL. |
| 11 | Shared mem size comments | **Fixed** | Header documents `M2SharedMem` = 44 bytes, mapping = 128; static assert in `.c`. |
| 12 | Injector `finally` handle | **Fixed** | `handle = None` before `try` (`m2_dll_injector.py`). |
| 13 | Config duplicate keys | **Fixed** | Canonical: `attack_function_offset`, `memory_player_max_jump_dist`. Legacy `dll_attack_offset` / `memory_player_max_jump` migrated on load, stripped on save. |
| 14 | `load_config` swallows JSON errors | **Fixed** | Logs error + uses defaults; message says `(using defaults)`. |
| 15 | `item_table` thread safety | **Fixed** | Reads under `_LOCK` after load. |
| 16 | Supply RPM bypasses PipeWriter | **Fixed** | Default `supply_inventory_prefer_pipe=True`; RPM only if `supply_inventory_rpm_fallback=True`. |
| 17 | `ensure_dll_ready` no block | **Fixed** | `dll_block_start_if_not_ready` (default `true`) aborts start in `app.py`. |
| 18 | Navigation blocks pipe 2s | **Mitigated** | Runtime uses `writer.run_pipe()`; `navigation_move_pipe_timeout_sec` default 0.8. Legacy `MEMORY_REBUILD_PACK/runtime_refs/navigation.py` not used by Bus V2 loop. |
| 19 | `sell_attempted` skips retry | **Fixed** | Field removed; sell retries when trade reopens. |
| 20 | Supply infinite loop | **Fixed** | `supply_max_duration_sec` (default 300) aborts run via `_abort_supply()`. |
| 21 | Monster filter two paths | **Fixed** | All paths call `core/monster_liveness.row_alive()` (HP sanity + `is_dead` markers). Signature scan in `_validate_monster` is discovery-only; liveness is unified. |
| 22 | Version drift | **Fixed** | Single source: `version.json` → `version_v2.txt` (`build_release`) and `runner_v2.__version__` at import. |
| 23 | `build_release` missing CSVs | **Fixed** | `COPY_CSV_GLOB = "*.csv"` copies all root CSVs (routes/skills/NPC tables). |

## User action

Recompile DLL after items 9–11:

```bat
一键编译DLL.bat
```
