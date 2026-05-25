# Runner V2 Current Status

Last updated: 2026-05-25

## Current Rule

Runtime should prefer pure memory, DLL pipe, RPM/libmem, and verified contracts. Vision/VU/YOLO/OCR legacy paths must stay out of the default runtime.

## Known Status

| Area | Status | Notes |
| --- | --- | --- |
| GitHub repository | READY | `torojoy-hub/M2-Runner-V2` has `main` and `dev`. |
| Project hygiene | PARTIAL | CI and templates added; needs PR discipline. |
| Attack/lock | READY/PARTIAL | Usable in recent runtime; contract evidence should be refreshed. |
| HP/MP read | PARTIAL | Runtime logs show correct and incorrect paths; needs contract audit. |
| Potion | PARTIAL | Service exists, final safe use contract still needs confirmation. |
| Quiz detect/answer | READY/PARTIAL | Detect and answer work; input/confirm not ready. |
| Quiz input/confirm | NOT_READY | Must not default to unsafe DLL submit loops. |
| Pickup | PARTIAL | Needs stability audit. |
| Sell/buy | PARTIAL | Needs final function/parameter evidence. |
| Map/path/teleport | NOT_READY | Reverse work still required. |

## Next Required Work

1. Cursor-Reverse writes `reverse/evidence/current_memory_contracts.md`.
2. Cursor-Auto writes `docs/CODE_AUDIT.md` without code changes.
3. Deepseek audits current app/config default switches.
4. TRAE-AUTO keeps packaging separate from runtime work.
