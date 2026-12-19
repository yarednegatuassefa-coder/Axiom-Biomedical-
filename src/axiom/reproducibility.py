from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any

from axiom.audit import get_run_detail, verify_run_integrity
from axiom.registry import get_dataset, sha256_file
from axiom.workflow import run_workflow


def verify_workflow_snapshot(workspace: Path, run_id: str) -> dict[str, Any]:
    detail = get_run_detail(workspace, run_id)
    run_dir = (workspace.expanduser().resolve() / "artifacts" / run_id).resolve()
    snapshot = (run_dir / "workflow-definition.json").resolve()
    if snapshot.parent != run_dir or not snapshot.is_file():
        return {"status": "missing", "expected_sha256": detail["provenance"].get("workflow_snapshot", {}).get("sha256")}
    expected = detail["provenance"].get("workflow_snapshot", {}).get("sha256")
    actual = sha256_file(snapshot)
    try:
        workflow = json.loads(snapshot.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {"status": "invalid", "actual_sha256": actual, "expected_sha256": expected}
    return {
        "status": "match" if expected and actual == expected else "mismatch",
        "actual_sha256": actual,
        "expected_sha256": expected,
        "workflow": workflow if expected and actual == expected else None,
    }



def rerun_workflow_from_snapshot(workspace: Path, run_id: str) -> dict[str, Any]:
    detail = get_run_detail(workspace, run_id)
    snapshot = verify_workflow_snapshot(workspace, run_id)
    if snapshot["status"] != "match" or not isinstance(snapshot.get("workflow"), dict):
        raise ValueError("Rerun refused: preserved workflow snapshot is missing or has changed.")
    recorded_inputs = detail["provenance"].get("inputs")
    if not isinstance(recorded_inputs, list) or not recorded_inputs:
        raise ValueError("Rerun refused: original run has no verified input snapshot.")
    for item in recorded_inputs:
        if not isinstance(item, dict):
            raise TypeError("Rerun refused: malformed input snapshot.")
        dataset_id, expected_hash = item.get("dataset_id"), item.get("sha256")
        if not isinstance(dataset_id, str) or not isinstance(expected_hash, str):
            raise TypeError("Rerun refused: incomplete input snapshot.")
        dataset = get_dataset(workspace, dataset_id)
        source = Path(dataset["source_path"])
        if not source.is_file() or sha256_file(source) != expected_hash:
            raise ValueError(
                f"Rerun refused: registered input {dataset_id} is missing or has changed."
            )
        if dataset["sha256"] != expected_hash:
            raise ValueError(
                f"Rerun refused: registry checksum for input {dataset_id} has changed."
            )
    run_dir = (workspace.expanduser().resolve() / "artifacts" / run_id).resolve()
    workflow_file = (run_dir / "workflow-definition.json").resolve()
    if workflow_file.parent != run_dir:
        raise ValueError("Rerun refused: workflow snapshot path failed its safety check.")
    return run_workflow(workspace, snapshot["workflow"], workflow_file)


def export_experiment_package(workspace: Path, run_id: str, destination: Path) -> dict[str, Any]:
    detail = get_run_detail(workspace, run_id)
    if detail["record"]["status"] != "succeeded":
        raise ValueError("Only successfully completed workflow runs can be exported.")
    run_dir = (workspace.expanduser().resolve() / "artifacts" / run_id).resolve()
    if run_dir.parent != (workspace.expanduser().resolve() / "artifacts").resolve():
        raise ValueError("Run artifact path failed its safety check.")
    snapshot = verify_workflow_snapshot(workspace, run_id)
    if snapshot["status"] != "match":
        raise ValueError("Cannot export: immutable workflow snapshot is missing or has changed.")
    integrity = verify_run_integrity(workspace, run_id)
    if integrity["provenance_registry_anchor"] != "match":
        raise ValueError("Cannot export: provenance does not match its registry checksum anchor.")
    if integrity["provenance_chain_anchor"] != "match" or not integrity["audit_chain"]["valid"]:
        raise ValueError("Cannot export: audit-chain verification failed.")
    if not integrity["all_outputs_match"]:
        raise ValueError("Cannot export: one or more output artifacts failed integrity verification.")
    provenance_path = run_dir / f"{run_id}-provenance.json"
    members: dict[str, Path] = {
        "workflow-definition.json": run_dir / "workflow-definition.json",
        "provenance.json": provenance_path,
    }
    for index, output in enumerate(detail["provenance"].get("outputs", [])):
        if not isinstance(output, dict) or not isinstance(output.get("path"), str):
            raise TypeError("Cannot export: malformed output record.")
        path = Path(output["path"]).resolve()
        if path.parent != run_dir or not path.is_file():
            raise ValueError("Cannot export: output is missing or outside the run directory.")
        if sha256_file(path) != output.get("sha256"):
            raise ValueError("Cannot export: output checksum mismatch.")
        members[f"outputs/{index:03d}-{path.name}"] = path
    manifest = {
        "package_version": "1.0",
        "run_id": run_id,
        "files": [
            {"path": name, "sha256": sha256_file(path), "byte_size": path.stat().st_size}
            for name, path in sorted(members.items())
        ],
        "limitations": [
            "Package integrity is checksum-based, not digitally signed.",
            "The package contains recorded software provenance, not a hermetic environment image.",
            "A successful export does not establish scientific or clinical validity.",
        ],
    }
    destination = destination.expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, path in sorted(members.items()):
            archive.write(path, arcname=name)
        archive.writestr("manifest.json", json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return {"path": str(destination), "sha256": sha256_file(destination), "file_count": len(members) + 1, "manifest": manifest}
