# R-006 Skill System Contract

Owner: Cursor-Reverse Agent

Do not modify runtime code.

## Goal

Build the memory/function contract needed for class-specific combat strategy.

## Scope

- Enumerate all player skills by class.
- Confirm skill ID/config ID.
- Confirm target type: `TARGET_MONSTER`, `SELF`, `AREA`, `BUFF`, `PASSIVE`.
- Confirm cooldown/readiness memory.
- Confirm MP cost if available.
- Confirm release function and call parameters.
- Confirm whether release must run on game main thread.

## Output

Create or update:

- `reverse/evidence/skill_system_contract.md`

Each skill row must include:

- class/job
- skill name
- skill id/config id
- target type
- cooldown source
- use function/RVA
- parameters
- thread requirement
- status: `READY`, `PARTIAL`, `NOT_READY`

