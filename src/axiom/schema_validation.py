from __future__ import annotations

import json
from functools import lru_cache
from importlib.resources import files
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker


@lru_cache(maxsize=8)
def _validator(schema_name: str) -> Draft202012Validator:
    if schema_name not in {"dataset-manifest.schema.json", "workflow.schema.json"}:
        raise ValueError(f"Unknown Axiom schema: {schema_name}")
    schema_text = (
        files("axiom.schemas").joinpath(schema_name).read_text(encoding="utf-8")
    )
    schema = json.loads(schema_text)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def validate_json_schema(payload: Any, schema_name: str) -> list[str]:
    """Return deterministic Draft 2020-12 JSON Schema validation errors."""
    validator = _validator(schema_name)
    errors = []
    for error in validator.iter_errors(payload):
        path = ".".join(str(part) for part in error.absolute_path) or "$"
        errors.append(f"{path}: {error.message}")
    return sorted(errors)
