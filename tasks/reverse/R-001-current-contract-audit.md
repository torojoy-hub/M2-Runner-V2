# R-001 Current Memory Contract Audit

Owner: Cursor-Reverse Agent

Do not modify runtime code.

## Goal

Create `reverse/evidence/current_memory_contracts.md` and confirm the current state of each memory/DLL contract.

## Priority

1. Attack/lock function
2. Use-item/potion function
3. Quiz detect
4. Quiz input
5. Quiz confirm
6. Inventory traversal
7. Sell
8. Buy
9. Monster structure
10. Map gate / teleport / PathFind

## Required Format

Each feature must include:

- Status: `READY`, `PARTIAL`, or `NOT_READY`
- Function address/RVA
- Calling convention
- Parameters
- Pointer chain
- Verification evidence
- Crash/freeze risk
- Thread requirement: `MAIN_THREAD_REQUIRED` | `PIPE_THREAD_SAFE` | `READ_ONLY`
- Automation readiness (capped pre–TimerProc refactor): `READY` | `PARTIAL` | `NOT_READY`

See addendum: `reverse/evidence/current_memory_contracts.md` § **R-001 Addendum — Thread safety**.
