"""Traceable scientific-validation fixture register and evidence checks.

This validates provenance and review records. It does not establish biological truth.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas" / "scientific-validation-register.schema.json"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_repo_file(repo_root: Path, relative: str, field: str, fixture_id: str) -> Path:
    candidate = (repo_root / relative).resolve()
    root = repo_root.resolve()
    if candidate == root or root not in candidate.parents:
        raise ValueError(f"{fixture_id}.{field} must resolve inside the repository")
    return candidate


def validate_scientific_validation_register(
    register_path: Path, repo_root: Path | None = None
) -> dict[str, Any]:
    """Validate schema, provenance paths, hashes and accepted-review requirements."""
    register_path = register_path.resolve()
    root = (repo_root or register_path.parents[1]).resolve()
    register = json.loads(register_path.read_text(encoding="utf-8"))
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(register), key=lambda error: list(error.path))
    if errors:
        first = errors[0]
        location = ".".join(str(part) for part in first.absolute_path) or "<root>"
        raise ValueError(f"Schema validation failed at {location}: {first.message}")

    identifiers: set[str] = set()
    accepted = 0
    prepared = 0
    for fixture in register["fixtures"]:
        fixture_id = fixture["fixture_id"]
        if fixture_id in identifiers:
            raise ValueError(f"Duplicate fixture_id: {fixture_id}")
        identifiers.add(fixture_id)

        if fixture["data_classification"] in {"restricted", "identifiable", "deidentified"}:
            if fixture["fixture_path"] is not None:
                raise ValueError(
                    f"{fixture_id}: restricted or participant-derived files must not be stored in this repository"
                )
            if fixture["status"] == "accepted":
                raise ValueError(
                    f"{fixture_id}: this repository gate accepts only synthetic or explicitly public fixtures"
                )

        if fixture["data_classification"] == "synthetic":
            if fixture["permission_status"] not in {"not_required", "approved"}:
                raise ValueError(f"{fixture_id}: synthetic fixture permission status is inconsistent")
        elif fixture["permission_status"] == "not_required":
            raise ValueError(f"{fixture_id}: non-synthetic evidence requires an explicit permission decision")

        for path_field, hash_field in (
            ("fixture_path", "fixture_sha256"),
            ("expected_output_path", "expected_output_sha256"),
        ):
            relative = fixture[path_field]
            expected_hash = fixture[hash_field]
            if relative is None:
                if expected_hash is not None:
                    raise ValueError(f"{fixture_id}.{hash_field} cannot exist without {path_field}")
                if fixture["status"] in {"prepared", "under_review", "accepted"}:
                    raise ValueError(f"{fixture_id}: {path_field} is required at status {fixture['status']}")
                continue
            path = _safe_repo_file(root, relative, path_field, fixture_id)
            if not path.is_file():
                raise ValueError(f"{fixture_id}.{path_field} does not exist: {relative}")
            if expected_hash is None:
                raise ValueError(f"{fixture_id}.{hash_field} is required when {path_field} is supplied")
            actual_hash = _sha256(path)
            if actual_hash != expected_hash:
                raise ValueError(
                    f"{fixture_id}.{hash_field} mismatch for {relative}: expected {expected_hash}, got {actual_hash}"
                )

        if fixture["status"] == "accepted":
            reviewer = fixture["reviewer"]
            required_permission = (
                "not_required"
                if fixture["data_classification"] == "synthetic"
                else "approved"
            )
            if fixture["permission_status"] != required_permission:
                raise ValueError(
                    f"{fixture_id}: accepted fixture requires permission status {required_permission!r}"
                )
            if fixture["data_classification"] not in {"synthetic", "public"}:
                raise ValueError(f"{fixture_id}: accepted fixture must be synthetic or public")
            if not reviewer or reviewer["independent"] is not True:
                raise ValueError(f"{fixture_id}: accepted fixture requires an independent reviewer attestation")
            if reviewer["decision"] != "accepted":
                raise ValueError(f"{fixture_id}: reviewer decision must be accepted")
            if any(item["status"] == "open" for item in fixture["discrepancies"]):
                raise ValueError(f"{fixture_id}: unresolved discrepancies prevent acceptance")
            accepted += 1
        if fixture["status"] in {"prepared", "under_review", "accepted"}:
            prepared += 1

    return {
        "schema_version": "1.0",
        "fixture_count": len(register["fixtures"]),
        "prepared_or_later": prepared,
        "accepted_fixture_count": accepted,
        "independently_reviewed_fixture_count": sum(
            bool(item["reviewer"] and item["reviewer"]["independent"])
            for item in register["fixtures"]
        ),
        "duplicate_ids": False,
        "files_and_checksums_verified": True,
        "interpretation": (
            "This report validates register structure, file integrity, source-permission "
            "declarations and reviewer attestations. It does not independently verify "
            "the source, the reviewer's qualifications, biological correctness, clinical "
            "validity, or regulatory suitability. An empty register means no fixtures "
            "have yet been submitted for scientific validation."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("register", type=Path)
    parser.add_argument("--repo-root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = validate_scientific_validation_register(args.register, args.repo_root)
    rendered = json.dumps(report, indent=2, sort_keys=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
