# -*- coding: utf-8 -*-
"""Script DSL: YAML parse, validate, dry-run only (P7-A)."""
from .commands import (
    COMMANDS,
    CN_TO_EN,
    FORBIDDEN_COMMANDS,
    build_intent,
    normalize_command_name,
)
from .dry_run import dry_run_document
from .parser import ScriptParseError, parse_file, parse_yaml
from .schema import CommandStep, IfStep, LoopStep, ScriptDocument, ScriptIntent
from .validator import ValidationIssue, ValidationResult, validate_document

__all__ = [
    "COMMANDS",
    "CN_TO_EN",
    "FORBIDDEN_COMMANDS",
    "CommandStep",
    "IfStep",
    "LoopStep",
    "ScriptDocument",
    "ScriptIntent",
    "ScriptParseError",
    "ValidationIssue",
    "ValidationResult",
    "build_intent",
    "dry_run_document",
    "normalize_command_name",
    "parse_file",
    "parse_yaml",
    "validate_document",
]
