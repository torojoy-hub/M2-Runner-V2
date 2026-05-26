# -*- coding: utf-8 -*-
"""Script DSL: parse → validate → dry-run (P7-B; no runtime execution)."""
from .commands import COMMAND_REGISTRY, CATEGORY_LABELS, commands_by_category
from .dry_run import dry_run_document
from .parser import ScriptParseError, parse_yaml_file, parse_yaml_text
from .validator import ValidationError, validate_document

__all__ = [
    "COMMAND_REGISTRY",
    "CATEGORY_LABELS",
    "ScriptParseError",
    "ValidationError",
    "commands_by_category",
    "dry_run_document",
    "parse_yaml_file",
    "parse_yaml_text",
    "validate_document",
]
