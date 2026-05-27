# Runner V2 Task Board

## P0 Hygiene

- [ ] Keep GitHub `main` stable and `dev` as integration.
- [ ] Keep old YOLO/VU/OCR architecture out of runtime.
- [ ] Keep NOT_READY features disabled by default.

## Reverse Queue

- [ ] R-001 current memory contract audit.
- [ ] R-002 quiz input field and confirm function. Current runtime: auto-complete works; stale quiz state remains after completion.
- [ ] R-003 use-item/potion final contract.
- [ ] R-004 sell/buy final contract.
- [ ] R-005 map gate/PathFind contract.
- [ ] R-006 skill system contract by class.
- [ ] R-007 monster behavior table: aggressive/passive/linked.
- [x] R-008 pickup stability contract. Result: PARTIAL; keep pickup disabled by default until freeze repro is resolved.
- [ ] R-009 supply NPC/shop item table.
- [ ] R-010 [coordinates/quiz/pickup contracts](../tasks/reverse/R-010-coordinates-quiz-pickup-contracts.md) - P0 coordinates READY; P1 quiz true-active PARTIAL; P2 pickup PARTIAL.

## Code Queue

- [ ] C-001 code audit without changes.
- [x] [C-002](../tasks/cursor/CURRENT.md) service isolation: manager + pause tokens + quiz/potion/pickup services. D-002 PASS.
- [x] [C-003](../tasks/cursor/C-003-remove-deprecated-quiz-guard.md) remove deprecated quiz_guard after C-002. Audit PASS.
- [x] C-004 independent potion smoke test. Audit PASS.

## Integration Queue

- [ ] [D-001](../tasks/deepseek/D-001-config-freeze-audit.md) config freeze audit.
- [x] [D-002](../tasks/deepseek/D-002-service-isolation-audit.md) service isolation audit. Result: PASS.

## Release Queue

- [ ] T-001 project hygiene.
- [ ] T-002 workflow guardrails.
