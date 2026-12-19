from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

from axiom.audit import compare_runs
from axiom.registry import get_dataset, register_dataset
from axiom.reproducibility import (
    export_experiment_package,
    rerun_workflow_from_snapshot,
    verify_workflow_snapshot,
)
from axiom.workflow import _dependency_fingerprint, run_workflow


def _run(tmp_path: Path) -> tuple[Path, str]:
    workspace = tmp_path / "workspace"
    source = tmp_path / "synthetic.csv"
    source.write_text("sample,value\nS1,10\n", encoding="utf-8")
    register_dataset(workspace, {
        "dataset_id": "SYNTH-REPRO",
        "title": "Synthetic reproducibility fixture",
        "data_classification": "synthetic",
        "license_or_terms": "Generated test data",
    }, source)
    workflow = {
        "workflow_version": "1.0",
        "workflow_id": "REPRO-TEST",
        "title": "Reproducibility test",
        "steps": [{
            "step_id": "profile",
            "operation": "csv_profile",
            "dataset_id": "SYNTH-REPRO",
            "output": "profile.json",
        }],
    }
    workflow_file = tmp_path / "workflow.json"
    workflow_file.write_text(json.dumps(workflow), encoding="utf-8")
    result = run_workflow(workspace, workflow, workflow_file)
    return workspace, result["run_id"]


def test_run_preserves_and_verifies_immutable_workflow_snapshot(tmp_path: Path) -> None:
    workspace, run_id = _run(tmp_path)
    result = verify_workflow_snapshot(workspace, run_id)
    assert result["status"] == "match"
    assert result["workflow"]["workflow_id"] == "REPRO-TEST"
    provenance = json.loads(
        (workspace / "artifacts" / run_id / f"{run_id}-provenance.json").read_text()
    )
    assert provenance["workflow_snapshot"]["sha256"] == hashlib.sha256(
        (workspace / "artifacts" / run_id / "workflow-definition.json").read_bytes()
    ).hexdigest()


def test_snapshot_tampering_is_detected_and_blocks_export(tmp_path: Path) -> None:
    workspace, run_id = _run(tmp_path)
    snapshot = workspace / "artifacts" / run_id / "workflow-definition.json"
    snapshot.write_text('{"workflow_id":"changed"}', encoding="utf-8")
    assert verify_workflow_snapshot(workspace, run_id)["status"] == "mismatch"
    try:
        export_experiment_package(workspace, run_id, tmp_path / "experiment.zip")
    except ValueError as exc:
        assert "snapshot" in str(exc)
    else:
        raise AssertionError("Tampered workflow snapshot must block export.")


def test_export_package_contains_manifest_and_verified_outputs(tmp_path: Path) -> None:
    workspace, run_id = _run(tmp_path)
    destination = tmp_path / "exports" / "experiment.zip"
    result = export_experiment_package(workspace, run_id, destination)
    assert destination.is_file()
    with zipfile.ZipFile(destination) as archive:
        names = set(archive.namelist())
        assert "manifest.json" in names
        assert "workflow-definition.json" in names
        assert "provenance.json" in names
        manifest = json.loads(archive.read("manifest.json"))
        for item in manifest["files"]:
            assert hashlib.sha256(archive.read(item["path"])).hexdigest() == item["sha256"]
    assert result["sha256"] == hashlib.sha256(destination.read_bytes()).hexdigest()


def test_dependency_fingerprint_is_deterministic_and_has_no_environment_values() -> None:
    first = _dependency_fingerprint()
    second = _dependency_fingerprint()
    assert first["sha256"] == second["sha256"]
    assert first["distributions"] == second["distributions"]
    assert "environment" not in first
    assert all(set(item) == {"name", "version"} for item in first["distributions"])


def test_provenance_records_inputs_and_runtime_fingerprint(tmp_path: Path) -> None:
    workspace, run_id = _run(tmp_path)
    provenance = json.loads(
        (workspace / "artifacts" / run_id / f"{run_id}-provenance.json").read_text()
    )
    assert provenance["inputs"][0]["dataset_id"] == "SYNTH-REPRO"
    assert len(provenance["runtime"]["dependency_fingerprint"]["sha256"]) == 64
    assert provenance["runtime"]["axiom_package_version"]


def test_export_refuses_modified_output_artifact(tmp_path: Path) -> None:
    workspace, run_id = _run(tmp_path)
    provenance = json.loads(
        (workspace / "artifacts" / run_id / f"{run_id}-provenance.json").read_text()
    )
    Path(provenance["outputs"][0]["path"]).write_text('{"tampered":true}', encoding="utf-8")
    try:
        export_experiment_package(workspace, run_id, tmp_path / "tampered.zip")
    except ValueError as exc:
        assert "output artifacts" in str(exc)
    else:
        raise AssertionError("Modified outputs must block experiment export.")


def test_snapshot_rerun_uses_same_workflow_inputs_and_outputs(tmp_path: Path) -> None:
    workspace, original_run_id = _run(tmp_path)
    rerun = rerun_workflow_from_snapshot(workspace, original_run_id)
    assert rerun["run_id"] != original_run_id
    assert rerun["workflow_sha256"] == json.loads(
        (workspace / "artifacts" / original_run_id / f"{original_run_id}-provenance.json").read_text()
    )["workflow_sha256"]
    original = json.loads(
        (workspace / "artifacts" / original_run_id / f"{original_run_id}-provenance.json").read_text()
    )
    assert rerun["outputs"][0]["sha256"] == original["outputs"][0]["sha256"]
    comparison = compare_runs(workspace, original_run_id, rerun["run_id"])
    assert comparison["reproducibility_assessment"]["exact_execution_reproduction"] is True


def test_snapshot_rerun_refuses_changed_registered_input(tmp_path: Path) -> None:
    workspace, run_id = _run(tmp_path)
    dataset = get_dataset(workspace, "SYNTH-REPRO")
    Path(dataset["source_path"]).write_text("sample,value\nS1,999\n", encoding="utf-8")
    try:
        rerun_workflow_from_snapshot(workspace, run_id)
    except ValueError as exc:
        assert "missing or has changed" in str(exc)
    else:
        raise AssertionError("Changed registered input must block snapshot rerun.")


def test_snapshot_rerun_refuses_modified_workflow_definition(tmp_path: Path) -> None:
    workspace, run_id = _run(tmp_path)
    snapshot = workspace / "artifacts" / run_id / "workflow-definition.json"
    snapshot.write_text('{"workflow_id":"tampered"}', encoding="utf-8")
    try:
        rerun_workflow_from_snapshot(workspace, run_id)
    except ValueError as exc:
        assert "snapshot" in str(exc)
    else:
        raise AssertionError("Modified workflow snapshot must block rerun.")
