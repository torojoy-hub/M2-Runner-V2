---
name: Code Task
about: Implement against approved READY contracts
title: "[CODE] "
labels: code
---

Owner: Cursor-Auto / trae-Deepseek

## Contract Source

- `docs/CONTRACT_BOARD.md`
- `reverse/evidence/`

## Goal

Implement:

## Allowed Files

-

## Forbidden Files

- `release_build/`
- Reverse evidence files unless the task is documentation-only
- Any old YOLO/VU/OCR architecture files

## Rules

- Use only `READY` contracts by default
- `PARTIAL` features must be behind an experimental config switch
- `NOT_READY` features must not be connected to the main loop
- Do not guess reverse-engineering addresses in code

## Acceptance

- Python compile passes
- Relevant smoke test passes
- Logs include the expected markers
- Default config stays safe
