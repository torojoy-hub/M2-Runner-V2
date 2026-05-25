# D-001 Config Freeze Audit

Owner: trae-Deepseek

Do not add new runtime features.

## Goal

Create `docs/DEEPSEEK_INTEGRATION_AUDIT.md`.

## Check

1. Which UI/config features are enabled by default.
2. Whether any `NOT_READY` feature is connected to the main loop.
3. Whether potion/quiz/sell have safe switches.
4. Whether `app.py` is calling low-level reverse addresses directly.
5. Whether default runtime depends on YOLO/VU/OCR.
