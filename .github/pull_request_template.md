## Task Source

Issue/task:

## Scope

- [ ] Runtime code
- [ ] DLL code
- [ ] Config
- [ ] Docs
- [ ] Reverse evidence
- [ ] CI/tools
- [ ] Release packaging

## Contract Status

- [ ] Uses only `READY` contracts by default
- [ ] `PARTIAL` features are gated behind config
- [ ] `NOT_READY` features are not enabled

## Checks Run

```powershell
python tools/ci/check_no_old_arch.py
python tools/ci/check_contract_sync.py
python tools/ci/smoke_import.py
python -m py_compile runner_v2/*.py
```

## Evidence

Paste key logs or link evidence files:

```text

```

## Risk

Describe crash/freeze/sell-wrong-item risks:
