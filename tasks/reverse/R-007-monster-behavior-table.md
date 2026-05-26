# R-007 Monster Behavior Table

Owner: Cursor-Reverse Agent

Do not modify runtime code.

## Goal

Create the table needed for target priority and class-specific combat.

## Behavior Types

- `PASSIVE`: does not initiate combat; only the attacked monster responds.
- `AGGRESSIVE`: actively attacks player.
- `LINKED`: peaceful before being attacked, but nearby same group/faction joins after one is attacked.

Known seed:

- `变种鸡`: `LINKED`

## Output

Create or update:

- `reverse/evidence/monster_behavior_table.md`

Required columns:

- map id/name
- monster id/config id
- monster name
- behavior type
- link group
- observed trigger range if known
- evidence
- status: `READY`, `PARTIAL`, `NOT_READY`

