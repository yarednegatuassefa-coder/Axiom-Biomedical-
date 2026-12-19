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
    assert version == "3"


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


def test_completed_workflow_has_start_and_completion_events(tmp_path: Path) -> None:
    import sqlite3

    workspace, run_id = make_run(tmp_path, "start-events")
    with sqlite3.connect(workspace / "axiom-registry.sqlite3") as connection:
        events = connection.execute(
            "SELECT event_type FROM audit_chain WHERE subject_id=? ORDER BY sequence",
            (run_id,),
        ).fetchall()
    assert [item[0] for item in events] == ["workflow.started", "workflow.completed"]


def test_v2_registry_migration_preserves_existing_workflow_runs(tmp_path: Path) -> None:
    import sqlite3

    from axiom.registry import connect_registry, list_runs

    workspace = tmp_path / "v2-registry"
    workspace.mkdir()
    with sqlite3.connect(workspace / "axiom-registry.sqlite3") as connection:
        connection.executescript(
            """
            CREATE TABLE registry_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            INSERT INTO registry_metadata VALUES ('schema_version','2');
            CREATE TABLE datasets (
                dataset_id TEXT PRIMARY KEY, title TEXT NOT NULL, classification TEXT NOT NULL,
                source_path TEXT NOT NULL, sha256 TEXT NOT NULL, byte_size INTEGER NOT NULL,
                license_or_terms TEXT NOT NULL, registered_at TEXT NOT NULL, manifest_json TEXT NOT NULL
            );
            CREATE TABLE workflow_runs (
                run_id TEXT PRIMARY KEY, workflow_id TEXT NOT NULL, workflow_version TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('succeeded','failed')), started_at TEXT NOT NULL,
                completed_at TEXT NOT NULL, workflow_sha256 TEXT NOT NULL, provenance_path TEXT NOT NULL,
                summary_json TEXT NOT NULL, provenance_sha256 TEXT
            );
            CREATE TABLE audit_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT, occurred_at TEXT NOT NULL,
                event_type TEXT NOT NULL, subject_id TEXT NOT NULL, details_json TEXT NOT NULL
            );
            CREATE TABLE audit_chain (
                sequence INTEGER PRIMARY KEY, occurred_at TEXT NOT NULL, event_type TEXT NOT NULL,
                subject_id TEXT NOT NULL, details_json TEXT NOT NULL,
                previous_hash TEXT NOT NULL, event_hash TEXT NOT NULL UNIQUE
            );
            INSERT INTO workflow_runs VALUES (
                'bbbbbbbbbbbbbbbbbbbbbbbb','legacy-workflow','1.0','succeeded',
                '2026-01-01T00:00:00+00:00','2026-01-01T00:00:01+00:00',
                'abc','/tmp/legacy-provenance.json','{}','def'
            );
            """
        )
    db = connect_registry(workspace)
    db.close()
    rows = list_runs(workspace)
    assert len(rows) == 1
    assert rows[0]["run_id"] == "b" * 24
    assert rows[0]["status"] == "succeeded"
    assert rows[0]["server_instance_id"] == "legacy"


def test_interrupted_run_is_recovered_and_can_be_inspected_and_rerun(tmp_path: Path) -> None:
    import sqlite3

    from axiom.audit import get_run_detail, verify_run_integrity
    from axiom.registry import (
        get_dataset,
        record_workflow_run_start,
        recover_interrupted_runs,
        sha256_file,
    )
    from axiom.reproducibility import rerun_workflow_from_snapshot, verify_workflow_snapshot

    workspace = tmp_path / "workbench"
    dataset_path = tmp_path / "input.csv"
    dataset_path.write_text("sample,value\nS1,7\n", encoding="utf-8")
    register_dataset(workspace, {
        "dataset_id": "DATA-INTERRUPTED",
        "title": "Synthetic interrupted-run input",
        "data_classification": "synthetic",
        "license_or_terms": "Synthetic test fixture",
    }, dataset_path)
    workflow = {
        "workflow_version": "1.0",
        "workflow_id": "INTERRUPTED-TEST",
        "title": "Interrupted run test",
        "steps": [{
            "step_id": "profile", "operation": "csv_profile",
            "dataset_id": "DATA-INTERRUPTED", "output": "profile.json",
        }],
    }
    run_id = "a" * 24
    run_dir = workspace / "artifacts" / run_id
    run_dir.mkdir(parents=True)
    snapshot = run_dir / "workflow-definition.json"
    snapshot.write_text(json.dumps(workflow), encoding="utf-8")
    dataset_record = get_dataset(workspace, "DATA-INTERRUPTED")
    start_manifest = {
        "run_id": run_id,
        "workflow_snapshot": {"path": snapshot.name, "sha256": sha256_file(snapshot)},
        "inputs": [{
            "dataset_id": "DATA-INTERRUPTED",
            "sha256": dataset_record["sha256"],
            "classification": "synthetic",
        }],
        "runtime": {"python": "3.12"},
        "server_instance_id": "old-instance",
    }
    (run_dir / "run-start.json").write_text(json.dumps(start_manifest), encoding="utf-8")
    record_workflow_run_start(workspace, {
        "run_id": run_id,
        "workflow_id": workflow["workflow_id"],
        "workflow_version": workflow["workflow_version"],
        "started_at": "2026-12-19T10:00:00+00:00",
        "workflow_sha256": sha256_file(snapshot),
        "provenance_path": str(run_dir / f"{run_id}-provenance.json"),
        "server_instance_id": "old-instance",
    })
    recovered = recover_interrupted_runs(workspace, "new-instance")
    assert recovered == [{"run_id": run_id, "status": "interrupted"}]
    detail = get_run_detail(workspace, run_id)
    assert detail["record"]["status"] == "interrupted"
    assert detail["provenance"]["inputs"][0]["dataset_id"] == "DATA-INTERRUPTED"
    assert verify_workflow_snapshot(workspace, run_id)["status"] == "match"
    integrity = verify_run_integrity(workspace, run_id)
    assert integrity["provenance_registry_anchor"] == "not_available_interrupted"
    rerun = rerun_workflow_from_snapshot(workspace, run_id)
    assert rerun["status"] == "succeeded"
    with sqlite3.connect(workspace / "axiom-registry.sqlite3") as connection:
        status = connection.execute(
            "SELECT status FROM workflow_runs WHERE run_id=?", (run_id,)
        ).fetchone()[0]
    assert status == "interrupted"


def test_recovery_finalizes_provenance_written_before_process_termination(tmp_path: Path) -> None:
    import sqlite3

    from axiom.audit import verify_run_integrity
    from axiom.registry import record_workflow_run_start, recover_interrupted_runs, sha256_file

    workspace = tmp_path / "workbench"
    run_id = "c" * 24
    run_dir = workspace / "artifacts" / run_id
    run_dir.mkdir(parents=True)
    provenance_path = run_dir / f"{run_id}-provenance.json"
    record_workflow_run_start(workspace, {
        "run_id": run_id, "workflow_id": "RECOVERY-TEST", "workflow_version": "1.0",
        "started_at": "2026-12-19T10:00:00+00:00", "workflow_sha256": "1" * 64,
        "provenance_path": str(provenance_path), "server_instance_id": "old-instance",
    })
    snapshot_path = run_dir / "workflow-definition.json"
    snapshot_path.write_text('{"workflow_id":"RECOVERY-TEST"}', encoding="utf-8")
    provenance = {
        "run_id": run_id, "workflow_id": "RECOVERY-TEST", "workflow_version": "1.0",
        "workflow_sha256": "1" * 64,
        "workflow_snapshot": {
            "path": snapshot_path.name,
            "sha256": sha256_file(snapshot_path),
        },
        "status": "succeeded", "completed_at": "2026-12-19T10:00:05+00:00",
        "outputs": [], "steps": [],
    }
    provenance_path.write_text(json.dumps(provenance), encoding="utf-8")
    recovered = recover_interrupted_runs(workspace, "new-instance")
    assert recovered == [{"run_id": run_id, "status": "succeeded"}]
    result = verify_run_integrity(workspace, run_id)
    assert result["provenance_registry_anchor"] == "match"
    assert result["provenance_chain_anchor"] == "match"
    with sqlite3.connect(workspace / "axiom-registry.sqlite3") as connection:
        status = connection.execute(
            "SELECT status FROM workflow_runs WHERE run_id=?", (run_id,)
        ).fetchone()[0]
    assert status == "succeeded"

 
def test_recovery_does_not_mark_runs_from_current_process_as_interrupted(tmp_path: Path) -> None:
    from axiom.registry import list_runs, record_workflow_run_start, recover_interrupted_runs

    workspace = tmp_path / "workbench"
    run_id = "d" * 24
    run_dir = workspace / "artifacts" / run_id
    run_dir.mkdir(parents=True)
    record_workflow_run_start(workspace, {
        "run_id": run_id, "workflow_id": "ACTIVE-RUN", "workflow_version": "1.0",
        "started_at": "2026-12-19T10:00:00+00:00", "workflow_sha256": "2" * 64,
        "provenance_path": str(run_dir / f"{run_id}-provenance.json"),
        "server_instance_id": "current-instance",
    })
    assert recover_interrupted_runs(workspace, "current-instance") == []
    assert list_runs(workspace)[0]["status"] == "running"


def test_missing_dataset_is_recorded_as_a_failed_workflow_run(tmp_path: Path) -> None:
    from axiom.registry import list_runs

    workspace = tmp_path / "workbench"
    workflow = {
        "workflow_version": "1.0",
        "workflow_id": "MISSING-DATASET",
        "title": "Missing dataset test",
        "steps": [{
            "step_id": "profile", "operation": "csv_profile",
            "dataset_id": "DOES-NOT-EXIST", "output": "profile.json",
        }],
    }
    workflow_file = tmp_path / "missing-workflow.json"
    workflow_file.write_text(json.dumps(workflow), encoding="utf-8")
    with pytest.raises(ValueError, match="Dataset not found"):
        run_workflow(workspace, workflow, workflow_file)
    runs = list_runs(workspace)
    assert len(runs) == 1
    assert runs[0]["status"] == "failed"
    assert runs[0]["provenance_sha256"]
