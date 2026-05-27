# T-002 Workflow Guardrails

Owner: trae-AUTO

Do not change runtime behavior.

## Goal

Add lightweight project guardrails so agents stop dirtying the architecture.

## Tasks

- Add/update a CI or smoke script that fails if old YOLO/VU/OCR runtime imports return.
- Add/update a check that services do not directly import each other.
- Add/update a check that `m2_attack_dll/` is not modified by service-isolation PRs.
- Add/update task board links for:
  - C-002 service isolation
  - D-002 service audit
  - R-010 coordinate/quiz/pickup contracts
- Do not touch DLL logic.
- Do not touch combat logic.

## Output

Short diff only. No long report.
