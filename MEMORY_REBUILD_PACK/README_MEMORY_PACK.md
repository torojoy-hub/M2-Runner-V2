# MEMORY_REBUILD_PACK

Created: 2026-05-24

Purpose: one folder for M2 Runner memory/reverse-engineering materials used by the rebuild. Files here are copied snapshots; edit the rebuild project, not this archive, unless updating confirmed documentation.

## Read Order

1. `AUTO_REVERSE_REPORT_20260524.md`
   - Latest IDA/CE MCP read-only verification report.
   - Use this first for current attack/use-item/trade risk notes.

2. `docs/MEMORY_BASELINE_REBUILD.md`
   - Primary confirmed baseline for rebuild.
   - Use this before reading old notes.

3. `runtime_refs/memory.py`
   - Current Python memory implementation snapshot.
   - Use as reference only; do not copy blindly.

4. `runtime_refs/m2_pipe_client.py`
   - Current pipe client/API snapshot.

5. `dll_refs/m2_attack_dll.c`
   - Current DLL source snapshot.

6. `docs/MEMORY_MAP.md`
   - Old large research log.
   - Useful but mixed with experiments and encoding noise.

## Folder Layout

```text
docs/          Memory docs, baseline, old research notes, project indexes.
tables/        Static decoded data: items, monsters, NPCs, routes, skills.
tools/         One-off dump/test scripts and table generation tools.
runtime_refs/  Python runtime files related to memory, pipe, potion, supply.
dll_refs/      DLL source/header/build files and known DLL binaries.
```

## Rebuild Rule

Only treat facts as confirmed if they appear in:

```text
docs/MEMORY_BASELINE_REBUILD.md
```

Everything else is reference or lab material.

When this conflicts with `AUTO_REVERSE_REPORT_20260524.md`, prefer the newer report and re-check with IDA/CE before coding.

## Current Confirmed Core

```text
stage       = [game_m2.exe + 0x00E3DEB4]
client_ptr  = [game_m2.exe + 0x00E438DC]
player_id   = [client_ptr + 0xA4]
action      = [stage + 0x38]
player_sys  = [stage + 0x3C]
monster_sys = [stage + 0x44]
item_sys    = [stage + 0x48]
trade       = [stage + 0x6C]
pathfind    = [stage + 0xD0]
```

## Do Not Trust Blindly

```text
Current app.py/combat.py architecture
Current runner_v2_config.json Chinese strings
config.py defaults if they conflict with JSON
m2_attack_dll4_tmp.dll as stable DLL
current_target as proof of real attacking
0x00A210B0 as raw backpack item use
```
