# Runner V2 AI Workflow

This project uses GitHub as the handoff system. Chat can explain decisions, but code changes must move through branches, tasks, evidence, checks, and review.

## Roles

- User: final owner and release approval.
- Codex: architecture brain, task planner, contract reviewer, PR reviewer.
- Cursor-Reverse Agent: IDA/CE reverse evidence only.
- Cursor-Auto: runtime code implementation and smoke tests.
- trae-Deepseek: app/UI/config/main-loop integration.
- trae-AUTO: release packaging, cleanup, CI/project hygiene.

## Branches

- `main`: stable line only.
- `dev`: integration branch.
- `reverse/*`: reverse evidence work.
- `cursor/*`: runtime implementation.
- `deepseek/*`: UI/config/main-loop integration.
- `trae/*`: release and hygiene.
- `codex/*`: docs/review/planning.

## Contract States

- `READY`: verified and allowed in default runtime.
- `PARTIAL`: partially known; experimental switch required.
- `NOT_READY`: not connected to the main flow.

## Flow

1. Codex writes or approves a task.
2. Reverse work writes evidence under `reverse/evidence/`.
3. Codex reviews evidence and updates contract state.
4. Code workers implement only against `READY` contracts.
5. Pull requests run CI.
6. Codex reviews the PR.
7. User approves merge or release.

## Hard Rules

- No evidence, no memory contract.
- No `READY`, no default-on feature.
- No PR, no merge into `dev`.
- No CI, no merge into `main`.
- No old YOLO/VU/OCR architecture resurrection.
- `release_build/` is owned by trae-AUTO.
