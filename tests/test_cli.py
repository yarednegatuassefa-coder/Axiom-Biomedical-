from axiom.cli import validate_manifest
from axiom.demo_pipeline import run_synthetic_demo


def valid_manifest():
    return {
        "manifest_version": "1.0",
        "dataset_id": "SYNTH-001",
        "title": "Synthetic demonstration cohort",
        "description": "Fabricated rows for software testing.",
        "data_classification": "synthetic",
        "data_origin": "Generated locally for testing",
        "access_basis": "Synthetic data; no human subjects or source records",
        "consent_or_authority_reference": "Not applicable - synthetic data",
        "contains_direct_identifiers": False,
        "contains_indirect_identifiers": False,
        "permitted_uses": ["software testing", "pipeline demonstration"],
        "prohibited_uses": ["clinical decision-making"],
        "license_or_terms": "Internal synthetic fixture",
        "created_at": "2026-12-19",
        "created_by": "Axiom Biomedical",
    }


def test_accepts_synthetic_manifest():
    assert validate_manifest(valid_manifest()) == []


def test_blocks_identifiable_data_in_starter():
    payload = valid_manifest()
    payload["data_classification"] = "identifiable"
    assert any("blocked" in error for error in validate_manifest(payload))


def test_requires_documented_access_basis():
    payload = valid_manifest()
    payload["access_basis"] = "unknown"
    assert any("access basis" in error for error in validate_manifest(payload))


def test_rejects_synthetic_manifest_with_identifiers():
    payload = valid_manifest()
    payload["contains_direct_identifiers"] = True
    assert any("must not declare identifiers" in error for error in validate_manifest(payload))


def test_synthetic_demo_is_reproducible(tmp_path):
    manifest = valid_manifest()
    first = run_synthetic_demo(manifest, tmp_path / "first", seed=17)
    second = run_synthetic_demo(manifest, tmp_path / "second", seed=17)
    assert first["run_id"] == second["run_id"]
    assert (tmp_path / "first" / "synthetic_observations.csv").read_bytes() == (
        tmp_path / "second" / "synthetic_observations.csv"
    )
    assert (tmp_path / "first" / "analysis_report.json").read_bytes() == (
        tmp_path / "second" / "analysis_report.json"
    )


def test_demo_rejects_non_synthetic_manifest(tmp_path):
    manifest = valid_manifest()
    manifest["data_classification"] = "deidentified"
    try:
        run_synthetic_demo(manifest, tmp_path / "output")
    except ValueError as exc:
        assert "Only synthetic" in str(exc)
    else:
        raise AssertionError("Expected non-synthetic input to be rejected")
