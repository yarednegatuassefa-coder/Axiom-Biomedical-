from __future__ import annotations

import json
from pathlib import Path

import pytest

from axiom.audit import compare_runs, get_run_detail, verify_run_integrity
from axiom.registry import register_dataset
from axiom.workflow import run_workflow


def make_run(tmp_path: Path, run_label: str, csv_bytes: bytes = b"sample,value\nS1,10\n") -> tuple[Path, str]:
    workspace = tmp_path / "workbench"
    dataset_path = tmp_path / f"{run_label}.csv"
    dataset_path.write_bytes(csv_bytes)
    register_dataset(workspace, {
        "dataset_id": f"DATA-{run_label}",
        "title": f"Synthetic {run_label}",
        "data_classification": "synthetic",
        "license_or_terms": "Synthetic test fixture",
    }, dataset_path)
    workflow = {
        "workflow_version": "1.0",
        "workflow_id": "CSV-PROFILE-AUDIT",
        "title": "Audit test profile",
        "steps": [{
            "step_id": "profile",
            "operation": "csv_profile",
            "dataset_id": f"DATA-{run_label}",
            "output": "profile.json",
        }],
    }
    workflow_file = tmp_path / f"{run_label}-workflow.json"
    workflow_file.write_text(json.dumps(workflow), encoding="utf-8")
    provenance = run_workflow(workspace, workflow, workflow_file)
    return workspace, provenance["run_id"]


def test_run_detail_returns_registry_and_provenance(tmp_path: Path) -> None:
    workspace, run_id = make_run(tmp_path, "one")
    detail = get_run_detail(workspace, run_id)
    assert detail["record"]["run_id"] == run_id
    assert detail["provenance"]["status"] == "succeeded"
    assert detail["provenance"]["outputs"][0]["sha256"]


def test_integrity_verification_detects_output_tampering(tmp_path: Path) -> None:
    workspace, run_id = make_run(tmp_path, "tamper")
    detail = get_run_detail(workspace, run_id)
    output = Path(detail["provenance"]["outputs"][0]["path"])
    output.write_text('{"tampered":true}\n', encoding="utf-8")
    result = verify_run_integrity(workspace, run_id)
    assert result["all_outputs_match"] is False
    assert result["outputs"][0]["status"] == "mismatch"


def test_integrity_verification_detects_missing_output(tmp_path: Path) -> None:
    workspace, run_id = make_run(tmp_path, "missing")
    detail = get_run_detail(workspace, run_id)
    Path(detail["provenance"]["outputs"][0]["path"]).unlink()
    result = verify_run_integrity(workspace, run_id)
    assert result["outputs"][0]["status"] == "missing_or_unsafe"


def test_run_lookup_rejects_invalid_or_unknown_ids(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="24-character"):
        get_run_detail(tmp_path, "../outside")
    with pytest.raises(ValueError, match="not found"):
        get_run_detail(tmp_path, "a" * 24)


def test_provenance_path_must_stay_inside_run_artifact_directory(tmp_path: Path) -> None:
    workspace, run_id = make_run(tmp_path, "path")
    import sqlite3

    with sqlite3.connect(workspace / "axiom-registry.sqlite3") as connection:
        connection.execute(
            "UPDATE workflow_runs SET provenance_path=? WHERE run_id=?",
            (str(tmp_path / "outside.json"), run_id),
        )
    with pytest.raises(ValueError, match="safety check"):
        get_run_detail(workspace, run_id)


def test_comparison_reports_input_workflow_and_output_differences(tmp_path: Path) -> None:
    workspace, first = make_run(tmp_path, "first", b"sample,value\nS1,10\n")
    _, second = make_run(tmp_path, "second", b"sample,value\nS1,99\n")
    result = compare_runs(workspace, first, second)
    assert result["fields"]["workflow_id"]["same"] is True
    assert result["fields"]["inputs"]["same"] is False
    assert result["outputs"][0]["status"] == "different"
    assert "do not establish scientific validity" in result["interpretation"]


def test_provenance_digest_is_anchored_and_detects_tampering(tmp_path: Path) -> None:
    workspace, run_id = make_run(tmp_path, "provenance-tamper")
    detail = get_run_detail(workspace, run_id)
    assert detail["record"]["provenance_sha256"]
    provenance_path = Path(detail["provenance"]["outputs"][0]["path"]).parent / f"{run_id}-provenance.json"
    provenance_path.write_text(json.dumps({"run_id": run_id, "status": "altered"}), encoding="utf-8")
    result = verify_run_integrity(workspace, run_id)
    assert result["provenance_registry_anchor"] == "mismatch"


def test_audit_chain_detects_event_modification(tmp_path: Path) -> None:
    import sqlite3

    from axiom.registry import verify_audit_chain

    workspace, _ = make_run(tmp_path, "chain-tamper")
    assert verify_audit_chain(workspace)["valid"] is True
    with sqlite3.connect(workspace / "axiom-registry.sqlite3") as connection:
        connection.execute("UPDATE audit_chain SET details_json='{}' WHERE sequence=1")
    result = verify_audit_chain(workspace)
    assert result["valid"] is False
    assert any(error["issue"] == "event_hash_mismatch" for error in result["errors"])


def test_v1_registry_migration_backfills_existing_audit_events(tmp_path: Path) -> None:
    import sqlite3

    from axiom.registry import verify_audit_chain

    workspace, _ = make_run(tmp_path, "migration")
    with sqlite3.connect(workspace / "axiom-registry.sqlite3") as connection:
        connection.execute("DELETE FROM audit_chain")
        connection.execute("UPDATE registry_metadata SET value='1' WHERE key='schema_version'")
    result = verify_audit_chain(workspace)
    assert result["valid"] is True
    assert result["event_count"] >= 2
    with sqlite3.connect(workspace / "axiom-registry.sqlite3") as connection:
        version = connection.execute(
            "SELECT value FROM registry_metadata WHERE key='schema_version'"
        ).fetchone()[0]
    assert version == "2"


def test_registry_anchor_is_checked_against_chained_run_event(tmp_path: Path) -> None:
    import sqlite3

    workspace, run_id = make_run(tmp_path, "anchor-tamper")
    with sqlite3.connect(workspace / "axiom-registry.sqlite3") as connection:
        connection.execute(
            "UPDATE workflow_runs SET provenance_sha256=? WHERE run_id=?",
            ("0" * 64, run_id),
        )
    result = verify_run_integrity(workspace, run_id)
    assert result["provenance_registry_anchor"] == "mismatch"
    assert result["provenance_chain_anchor"] == "mismatch"
