# C-004 Independent Potion Smoke Test

Owner: Cursor-Auto

## Goal

Prove `PotionService` / `PotionManager` run independently of combat and quiz pause.

## Required Checks

- `ServiceManager`: quiz pause token present → `PotionService.tick` runs, `CombatService` skipped.
- `PotionManager.tick`: low HP / low MP → `PipeGateway.use_item_action(config_id)`.
- No combat pause flag consulted inside potion logic.
- Independent background thread starts via `PotionService.start()`.

## Constraints

- Do not modify DLL or attack route.
- Do not enable pickup.

## Smoke

```bash
python tools/smoke_c004_potion_independent.py
```

## Stop Condition

```text
可审 diff: C-004 independent potion smoke test
```
