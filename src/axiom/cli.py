from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REQUIRED_FIELDS = {
    "manifest_version", "dataset_id", "title", "description",
    "data_classification", "data_origin", "access_basis",
    "consent_or_authority_reference", "contains_direct_identifiers",
    "contains_indirect_identifiers", "permitted_uses", "prohibited_uses",
    "license_or_terms", "created_at", "created_by",
}


def validate_manifest(payload: Any) -> list[str]:
    """Structural guardrail only; not a legal, privacy, security, or scientific audit."""
    errors: list[str] = []
    if not isinstance(payload, dict):
        return ["Manifest root must be a JSON object."]

    missing = sorted(REQUIRED_FIELDS - payload.keys())
    if missing:
        errors.append("Missing required fields: " + ", ".join(missing))

    if payload.get("manifest_version") != "1.0":
        errors.append("manifest_version must be the string '1.0'.")

    for field in ("dataset_id", "title", "description", "data_origin",
                  "access_basis", "consent_or_authority_reference",
                  "license_or_terms", "created_at", "created_by"):
        if field in payload and (not isinstance(payload[field], str) or not payload[field].strip()):
            errors.append(f"{field} must be a non-empty string.")

    if payload.get("data_classification") not in {
        "synthetic", "public", "deidentified", "restricted", "identifiable"
    }:
        errors.append("data_classification must be synthetic, public, deidentified, restricted, or identifiable.")

    for field in ("contains_direct_identifiers", "contains_indirect_identifiers"):
        if field in payload and not isinstance(payload[field], bool):
            errors.append(f"{field} must be a boolean.")

    for field in ("permitted_uses", "prohibited_uses"):
        if field in payload and (
            not isinstance(payload[field], list)
            or not all(isinstance(item, str) and item.strip() for item in payload[field])
        ):
            errors.append(f"{field} must be an array of non-empty strings.")

    if (
        payload.get("data_classification") == "synthetic"
        and (
            payload.get("contains_direct_identifiers") is True
            or payload.get("contains_indirect_identifiers") is True
        )
    ):
        errors.append("Synthetic data manifest must not declare identifiers.")

    if payload.get("data_classification") in {"restricted", "identifiable"}:
        errors.append("Restricted or identifiable data are blocked by this starter validator; a separately approved secure data environment and governance review are required.")

    if payload.get("access_basis") in {"unknown", "none", ""}:
        errors.append("A documented access basis is required.")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(prog="axiom", description="Axiom research-workbench utilities")
    subparsers = parser.add_subparsers(dest="command", required=True)
    validate = subparsers.add_parser("validate-manifest", help="Check a dataset manifest")
    validate.add_argument("path", type=Path)
    args = parser.parse_args()

    try:
        payload = json.loads(args.path.read_text(encoding="utf-8"))
    except OSError as exc:
        print(f"ERROR: cannot read manifest: {exc}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}", file=sys.stderr)
        return 2

    errors = validate_manifest(payload)
    if errors:
        print("Manifest rejected:")
        for error in errors:
            print(f"- {error}")
        return 1

    print(f"Manifest structurally valid: {args.path}")
    print("Reminder: structural validity does not establish lawful access or scientific validity.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
