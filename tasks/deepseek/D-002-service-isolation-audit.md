# D-002 Service Isolation Audit

Owner: trae-Deepseek

Do not implement features. Audit Cursor's C-002 diff only.

## Goal

Confirm the new service isolation prevents quiz residuals, pickup failures, and potion checks from blocking combat or corrupting combat state.

## Audit Checklist

- `QuizService` does not pause on `anti_ptr` alone.
- `a2=0` / no operands becomes residual/quarantined, not permanent pause.
- Every pause token has TTL and is released on done/fail/timeout.
- `PotionService` runs independently of combat pause.
- `PickupService` is disabled by default and cannot block combat.
- Combat no longer owns quiz input, potion usage, or pickup execution.
- All pipe calls still go through `PipeWriter` / `PipeGateway`.
- Attack route remains `M2_CMD_ATTACK_DIRECT_NOW` pipe-thread direct.
- No YOLO/VU/OCR dependency was reintroduced.

## Output

Write a short review response only. Do not create another long audit report unless explicitly asked.

Required final line:

```text
D-002 审计结论: PASS/PASS_WITH_NOTES/FAIL
```
