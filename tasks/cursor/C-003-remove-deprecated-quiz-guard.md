# C-003 Remove Deprecated Quiz Guard

Owner: Cursor-Auto

Do not start until C-002 service isolation is reviewed.

## Goal

Remove deprecated quiz guard code after `QuizService` is the active runtime path.

## Background

D-002 audit note:

```text
quiz_guard.py is marked DEPRECATED but still has modified submit/timeout/quarantine logic.
app.py uses QuizService, so quiz_guard.py is not executed but increases review cost.
```

## Required Work

- Delete `runner_v2/quiz_guard.py` if no active import remains.
- Remove any stale imports/references.
- Keep `QuizService` as the only quiz runtime path.
- Do not modify DLL.
- Do not modify attack route.
- Add or update a smoke/import check proving the app no longer imports `quiz_guard`.

## Stop Condition

```text
可审 diff: C-003 remove deprecated quiz_guard
```
