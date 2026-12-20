from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from axiom.scientific_validation import validate_scientific_validation_register

ROOT = Path(__file__).resolve().parents[1]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fixture(root: Path, *, status: str = "prepared", classification: str = "public") -> dict:
    fixture_file = root / "tests" / "fixtures" / "fixture.vcf"
    expected_file = root / "tests" / "fixtures" / "expected.json"
    fixture_file.parent.mkdir(parents=True, exist_ok=True)
    fixture_file.write_text("##fileformat=VCFv4.3\n", encoding="utf-8")
    expected_file.write_text('{"expected":"reviewed"}\n', encoding="utf-8")
    return {
        "fixture_id": "BIO-TEST-001",
        "capability": "vcf",
        "title": "Test reference fixture",
        "biological_scope": "Synthetic test representation only",
        "source_reference": "https://example.org/dataset/record",
        "source_version": "1.0",
        "retrieved_at": "2026-12-20T10:00:00Z",
        "data_classification": classification,
        "license_or_permission": "Example terms recorded for validator tests",
        "permission_status": "approved" if classification == "public" else "not_required",
        "fixture_path": "tests/fixtures/fixture.vcf",
        "fixture_sha256": _sha(fixture_file),
        "expected_output_path": "tests/fixtures/expected.json",
        "expected_output_sha256": _sha(expected_file),
        "expected_output_method": "Independent reference implementation and documented adjudication",
        "status": status,
        "reviewer": None,
        "discrepancies": [],
        "limitations": ["Test-only fixture; not biological validation."],
    }


def _write_register(root: Path, fixture: dict | None) -> Path:
    path = root / "register.json"
    path.write_text(json.dumps({
        "schema_version": "1.0",
        "policy": "Test policy.",
        "fixtures": [] if fixture is None else [fixture],
    }), encoding="utf-8")
    return path


def test_empty_register_is_valid_but_reports_zero_validated_fixtures(tmp_path: Path) -> None:
    register = _write_register(tmp_path, None)
    report = validate_scientific_validation_register(register, tmp_path)

    assert report["fixture_count"] == 0
    assert report["accepted_fixture_count"] == 0
    assert "empty register means no fixtures" in report["interpretation"]


def test_prepared_fixture_verifies_file_checksums(tmp_path: Path) -> None:
    (tmp_path / "tests" / "fixtures").mkdir(parents=True)
    fixture = _fixture(tmp_path)
    register = _write_register(tmp_path, fixture)

    report = validate_scientific_validation_register(register, tmp_path)

    assert report["fixture_count"] == 1
    assert report["prepared_or_later"] == 1
    assert report["accepted_fixture_count"] == 0


def test_checksum_mismatch_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "tests" / "fixtures").mkdir(parents=True)
    fixture = _fixture(tmp_path)
    fixture["fixture_sha256"] = "0" * 64
    register = _write_register(tmp_path, fixture)

    with pytest.raises(ValueError, match="mismatch"):
        validate_scientific_validation_register(register, tmp_path)


def test_accepted_fixture_requires_independent_review_and_no_open_discrepancies(tmp_path: Path) -> None:
    (tmp_path / "tests" / "fixtures").mkdir(parents=True)
    fixture = _fixture(tmp_path, status="accepted")
    register = _write_register(tmp_path, fixture)

    with pytest.raises(ValueError, match="independent reviewer"):
        validate_scientific_validation_register(register, tmp_path)


def test_accepted_fixture_requires_resolved_discrepancies(tmp_path: Path) -> None:
    (tmp_path / "tests" / "fixtures").mkdir(parents=True)
    fixture = _fixture(tmp_path, status="accepted")
    fixture["reviewer"] = {
        "reviewer_id": "reviewer-test",
        "qualification": "Independent domain specialist",
        "affiliation": "External test institution",
        "independent": True,
        "conflict_statement": "No conflicts declared",
        "reviewed_at": "2026-12-20T10:00:00Z",
        "decision": "accepted",
        "evidence_reference": "review-record-001",
    }
    fixture["discrepancies"] = [{
        "id": "D-1",
        "description": "Unresolved output difference",
        "status": "open",
        "resolution": None,
        "evidence_reference": "comparison-001",
    }]
    register = _write_register(tmp_path, fixture)

    with pytest.raises(ValueError, match="unresolved discrepancies"):
        validate_scientific_validation_register(register, tmp_path)


def test_accepted_fixture_with_permission_review_and_hashes_passes(tmp_path: Path) -> None:
    (tmp_path / "tests" / "fixtures").mkdir(parents=True)
    fixture = _fixture(tmp_path, status="accepted")
    fixture["reviewer"] = {
        "reviewer_id": "reviewer-test",
        "qualification": "Independent domain specialist",
        "affiliation": "External test institution",
        "independent": True,
        "conflict_statement": "No conflicts declared",
        "reviewed_at": "2026-12-20T10:00:00Z",
        "decision": "accepted",
        "evidence_reference": "review-record-001",
    }
    register = _write_register(tmp_path, fixture)

    report = validate_scientific_validation_register(register, tmp_path)

    assert report["accepted_fixture_count"] == 1
    assert report["independently_reviewed_fixture_count"] == 1


def test_accepted_synthetic_fixture_does_not_require_external_source_license(tmp_path: Path) -> None:
    (tmp_path / "tests" / "fixtures").mkdir(parents=True)
    fixture = _fixture(tmp_path, status="accepted", classification="synthetic")
    fixture["permission_status"] = "not_required"
    fixture["reviewer"] = {
        "reviewer_id": "reviewer-test",
        "qualification": "Independent domain specialist",
        "affiliation": "External test institution",
        "independent": True,
        "conflict_statement": "No conflicts declared",
        "reviewed_at": "2026-12-20T10:00:00Z",
        "decision": "accepted",
        "evidence_reference": "review-record-002",
    }
    register = _write_register(tmp_path, fixture)

    report = validate_scientific_validation_register(register, tmp_path)

    assert report["accepted_fixture_count"] == 1


def test_restricted_data_cannot_be_committed_as_fixture(tmp_path: Path) -> None:
    (tmp_path / "tests" / "fixtures").mkdir(parents=True)
    fixture = _fixture(tmp_path, classification="restricted")
    register = _write_register(tmp_path, fixture)

    with pytest.raises(ValueError, match="must not be stored"):
        validate_scientific_validation_register(register, tmp_path)


def test_paths_cannot_escape_repository(tmp_path: Path) -> None:
    (tmp_path / "tests" / "fixtures").mkdir(parents=True)
    fixture = _fixture(tmp_path)
    fixture["fixture_path"] = "../../outside.vcf"
    register = _write_register(tmp_path, fixture)

    with pytest.raises(ValueError, match="inside the repository"):
        validate_scientific_validation_register(register, tmp_path)


def test_duplicate_fixture_ids_are_rejected(tmp_path: Path) -> None:
    (tmp_path / "tests" / "fixtures").mkdir(parents=True)
    fixture = _fixture(tmp_path)
    register = tmp_path / "register.json"
    register.write_text(json.dumps({
        "schema_version": "1.0", "policy": "test", "fixtures": [fixture, fixture]
    }), encoding="utf-8")

    with pytest.raises(ValueError, match="Duplicate fixture_id"):
        validate_scientific_validation_register(register, tmp_path)
