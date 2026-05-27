# -*- coding: utf-8 -*-
"""C-003: deprecated quiz_guard removed; runtime uses QuizService only."""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "runner_v2"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_quiz_guard_file_deleted() -> None:
    assert not (RUNNER / "quiz_guard.py").exists(), "runner_v2/quiz_guard.py must be deleted"


def test_app_wires_quiz_service_only() -> None:
    app_py = RUNNER / "app.py"
    text = app_py.read_text(encoding="utf-8")
    assert "QuizService" in text
    assert "quiz_guard" not in text.lower()
    assert "QuizGuard" not in text

    tree = ast.parse(text, filename=str(app_py))
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
    assert not any("quiz_guard" in name for name in imports)


def test_runner_v2_no_quiz_guard_references() -> None:
    offenders: list[str] = []
    for path in RUNNER.rglob("*.py"):
        if path.name.startswith("__"):
            continue
        rel = path.relative_to(RUNNER)
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "quiz_guard" in text or "QuizGuard" in text:
            offenders.append(str(rel))
    assert offenders == [], f"stale quiz_guard references: {offenders}"


def test_quiz_service_importable() -> None:
    from runner_v2.services.quiz_service import QuizService

    assert QuizService.name == "quiz"


def main() -> int:
    test_quiz_guard_file_deleted()
    test_app_wires_quiz_service_only()
    test_runner_v2_no_quiz_guard_references()
    test_quiz_service_importable()
    print("smoke_c003_no_quiz_guard: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
