from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from axiom.registry import get_run_audit_anchors, list_runs, sha256_file, verify_audit_chain


def _load_run(workspace: Path, run_id: str) -> tuple[dict[str, Any], dict[str, Any], Path]:
    if not isinstance(run_id, str) or len(run_id) != 24 or any(c not in "0123456789abcdef" for c in run_id):
        raise ValueError("Run ID must be a 24-character lowercase hexadecimal identifier.")
    workspace = workspace.expanduser().resolve()
    matches = [item for item in list_runs(workspace) if item["run_id"] == run_id]
    if not matches:
        raise ValueError(f"Workflow run not found: {run_id}")
    record = matches[0]
    artifacts_root = (workspace / "artifacts").resolve()
    run_dir = (artifacts_root / run_id).resolve()
    if run_dir.parent != artifacts_root or not run_dir.is_dir():
        raise ValueError("Run artifact directory is missing or outside the Axiom artifact store.")
    provenance_path = Path(record["provenance_path"]).expanduser().resolve()
    expected = (run_dir / f"{run_id}-provenance.json").resolve()
    if provenance_path != expected or provenance_path.parent != run_dir:
        raise ValueError("Registered provenance path fails the run-directory safety check.")
    if record["status"] == "interrupted" and not provenance_path.is_file():
        start_manifest: dict[str, Any] = {}
        start_path = run_dir / "run-start.json"
        if start_path.is_file():
            try:
                candidate = json.loads(start_path.read_text(encoding="utf-8"))
                if isinstance(candidate, dict) and candidate.get("run_id") == run_id:
                    start_manifest = candidate
            except (OSError, UnicodeError, json.JSONDecodeError):
                start_manifest = {}
        try:
            failure = json.loads(record.get("summary_json") or "{}")
        except (TypeError, json.JSONDecodeError):
            failure = {"message": "Interrupted-run summary is unreadable."}
        provenance = {
            "run_id": run_id,
            "workflow_id": record["workflow_id"],
            "workflow_version": record["workflow_version"],
            "workflow_sha256": record["workflow_sha256"],
            "started_at": record["started_at"],
            "completed_at": record["completed_at"],
            "status": "interrupted",
            "workflow_snapshot": start_manifest.get("workflow_snapshot", {}),
            "inputs": start_manifest.get("inputs", []),
            "runtime": start_manifest.get("runtime", {}),
            "steps": [],
            "outputs": [],
            "failure": failure,
            "limitations": [
                "The process stopped before a complete provenance record was committed.",
                "No output from this interrupted run is considered complete or scientifically usable.",
            ],
        }
        return record, provenance, run_dir
    if not provenance_path.is_file():
        raise ValueError("Registered provenance file is missing.")
    try:
        provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Run provenance is unreadable or malformed.") from exc
    if not isinstance(provenance, dict) or provenance.get("run_id") != run_id:
        raise ValueError("Provenance identity does not match the registered run.")
    return record, provenance, run_dir


def get_run_detail(workspace: Path, run_id: str) -> dict[str, Any]:
    record, provenance, _ = _load_run(workspace, run_id)
    return {
        "record": {
            key: record[key]
            for key in ("run_id", "workflow_id", "workflow_version", "status", "started_at",
                        "completed_at", "workflow_sha256", "provenance_sha256")
        },
        "provenance": provenance,
    }


def verify_run_integrity(workspace: Path, run_id: str) -> dict[str, Any]:
    record, provenance, run_dir = _load_run(workspace, run_id)
    if record["status"] == "interrupted":
        return {
            "run_id": run_id,
            "run_status": "interrupted",
            "output_count": 0,
            "outputs": [],
            "all_outputs_match": False,
            "provenance_file_sha256": None,
            "provenance_registry_anchor": "not_available_interrupted",
            "provenance_chain_anchor": "not_applicable",
            "audit_chain": verify_audit_chain(workspace),
            "provenance_integrity_note": "The process ended before final provenance was committed. The run-start manifest is retained for inspection and a guarded rerun.",
        }
    results: list[dict[str, Any]] = []
    for index, output in enumerate(provenance.get("outputs", [])):
        if not isinstance(output, dict):
            results.append({"index": index, "status": "invalid_record"})
            continue
        raw_path, expected_hash = output.get("path"), output.get("sha256")
        if not isinstance(raw_path, str) or not isinstance(expected_hash, str):
            results.append({"index": index, "status": "invalid_record"})
            continue
        path = Path(raw_path).expanduser().resolve()
        if path.parent != run_dir or not path.is_file():
            results.append({"index": index, "file": path.name, "status": "missing_or_unsafe"})
            continue
        actual_hash = sha256_file(path)
        results.append({
            "index": index, "file": path.name,
            "status": "match" if actual_hash == expected_hash else "mismatch",
            "expected_sha256": expected_hash, "actual_sha256": actual_hash,
        })
    provenance_file_hash = sha256_file(run_dir / f"{run_id}-provenance.json")
    anchored_hash = record.get("provenance_sha256")
    provenance_status = (
        "unanchored_legacy" if not anchored_hash else
        "match" if anchored_hash == provenance_file_hash else "mismatch"
    )
    chain = verify_audit_chain(workspace)
    anchor_events = get_run_audit_anchors(workspace, run_id)
    chain_anchor_status = "missing"
    if anchor_events:
        try:
            event_details = json.loads(anchor_events[-1]["details_json"])
            chained_digest = event_details.get("provenance_sha256")
            chain_anchor_status = (
                "unanchored_legacy" if not chained_digest else
                "match" if chained_digest == anchored_hash else "mismatch"
            )
        except (TypeError, json.JSONDecodeError):
            chain_anchor_status = "invalid_event_details"
    return {
        "run_id": run_id,
        "run_status": record["status"],
        "output_count": len(results),
        "outputs": results,
        "all_outputs_match": bool(results) and all(item["status"] == "match" for item in results),
        "provenance_file_sha256": provenance_file_hash,
        "provenance_registry_anchor": provenance_status,
        "provenance_chain_anchor": chain_anchor_status,
        "audit_chain": chain,
        "provenance_integrity_note": (
            "The provenance digest is stored separately in the workflow_runs registry row. "
            "This detects provenance-file changes while the registry remains trustworthy. "
            "The local hash chain detects partial edits/reordering but can be recomputed by an "
            "actor able to rewrite the entire database; preserve head-hash checkpoints externally."
        ),
    }


def compare_runs(workspace: Path, left_id: str, right_id: str) -> dict[str, Any]:
    left_record, left, _ = _load_run(workspace, left_id)
    right_record, right, _ = _load_run(workspace, right_id)
    if left_record["status"] == "interrupted" or right_record["status"] == "interrupted":
        raise ValueError("Interrupted runs cannot be compared as completed executions.")

    def output_map(provenance: dict[str, Any]) -> dict[str, str]:
        mapped: dict[str, str] = {}
        for item in provenance.get("outputs", []):
            if isinstance(item, dict) and isinstance(item.get("path"), str):
                mapped[Path(item["path"]).name] = str(item.get("sha256", ""))
        return mapped

    left_outputs, right_outputs = output_map(left), output_map(right)
    output_names = sorted(set(left_outputs) | set(right_outputs))
    outputs = []
    for name in output_names:
        a, b = left_outputs.get(name), right_outputs.get(name)
        outputs.append({
            "file": name, "left_sha256": a, "right_sha256": b,
            "status": "same" if a is not None and a == b else (
                "added_in_right" if a is None else "removed_in_right" if b is None else "different"
            ),
        })

    left_inputs = sorted({
        (step.get("dataset_id"), step.get("dataset_sha256"))
        for step in left.get("steps", []) if isinstance(step, dict) and step.get("dataset_id")
    })
    right_inputs = sorted({
        (step.get("dataset_id"), step.get("dataset_sha256"))
        for step in right.get("steps", []) if isinstance(step, dict) and step.get("dataset_id")
    })
    left_runtime, right_runtime = left.get("runtime", {}), right.get("runtime", {})
    left_environment = {
        "python": left_runtime.get("python"),
        "implementation": left_runtime.get("implementation"),
        "platform_system": left_runtime.get("platform_system"),
        "platform_release": left_runtime.get("platform_release"),
        "machine": left_runtime.get("machine"),
        "dependency_fingerprint": left_runtime.get("dependency_fingerprint", {}).get("sha256"),
    }
    right_environment = {
        "python": right_runtime.get("python"),
        "implementation": right_runtime.get("implementation"),
        "platform_system": right_runtime.get("platform_system"),
        "platform_release": right_runtime.get("platform_release"),
        "machine": right_runtime.get("machine"),
        "dependency_fingerprint": right_runtime.get("dependency_fingerprint", {}).get("sha256"),
    }
    same_outputs = bool(outputs) and all(item["status"] == "same" for item in outputs)
    fields = {
        "workflow_id": (left.get("workflow_id"), right.get("workflow_id")),
        "workflow_version": (left.get("workflow_version"), right.get("workflow_version")),
        "workflow_sha256": (left.get("workflow_sha256"), right.get("workflow_sha256")),
        "status": (left.get("status"), right.get("status")),
        "inputs": (left_inputs, right_inputs),
        "environment": (left_environment, right_environment),
    }
    comparisons = {
        key: {"left": a, "right": b, "same": a == b}
        for key, (a, b) in fields.items()
    }
    reproducibility = {
        "workflow_identical": comparisons["workflow_sha256"]["same"],
        "inputs_identical": comparisons["inputs"]["same"],
        "environment_identical": comparisons["environment"]["same"],
        "output_bytes_identical": same_outputs,
        "exact_execution_reproduction": (
            comparisons["workflow_sha256"]["same"]
            and comparisons["inputs"]["same"]
            and comparisons["environment"]["same"]
            and same_outputs
            and left.get("status") == "succeeded"
            and right.get("status") == "succeeded"
        ),
        "scope": "Exact byte-level execution comparison only; it is not scientific validation.",
    }
    return {
        "left_run_id": left_id, "right_run_id": right_id,
        "fields": comparisons,
        "outputs": outputs,
        "same_output_checksums": same_outputs,
        "reproducibility_assessment": reproducibility,
        "interpretation": (
            "This is a deterministic metadata and checksum comparison. Matching inputs, "
            "workflow hashes and output checksums do not establish scientific validity, "
            "independent reproduction, or biological equivalence."
        ),
    }
