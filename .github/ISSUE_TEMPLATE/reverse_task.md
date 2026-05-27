---
name: Reverse Task
about: Confirm an M2 memory/DLL contract with IDA/CE evidence
title: "[REVERSE] "
labels: reverse
---

Owner: Cursor-Reverse Agent

## Goal

Confirm the memory/DLL contract for:

## Allowed Files

- `reverse/evidence/`
- `reverse/ida_notes/`
- `reverse/ce_notes/`
- `reverse/tables/`
- `docs/CONTRACT_BOARD.md` only if Codex has approved the status change

## Forbidden Files

- `runner_v2/`
- `m2_attack_dll/`
- `configs/`
- `release_build/`

## Required Evidence

- Status: `READY`, `PARTIAL`, or `NOT_READY`
- Function address and RVA
- Calling convention
- Parameter meaning
- Pointer chain
- Verification method
- Runtime evidence/logs
- Crash/freeze risk

## Acceptance

- Evidence is written to `reverse/evidence/<feature>.md`
- No runtime code was changed
- Unverified functions remain `PARTIAL` or `NOT_READY`
