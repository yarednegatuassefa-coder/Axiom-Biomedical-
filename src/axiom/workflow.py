from __future__ import annotations

import csv
import hashlib
import importlib.metadata
import json
import platform
import re
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from axiom.registry import get_dataset, record_workflow_run, record_workflow_run_start, sha256_file

WORKFLOW_KEYS = {"workflow_version","workflow_id","title","steps"}
STEP_KEYS = {"step_id","operation","dataset_id","output"}
SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,119}$")
PROCESS_INSTANCE_ID = uuid.uuid4().hex


def _axiom_version() -> str:
    try:
        return importlib.metadata.version("axiom-biomedical")
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def _dependency_fingerprint() -> dict[str, Any]:
    distributions = sorted(
        (
            {"name": distribution.metadata.get("Name", "").lower(),
             "version": distribution.version}
            for distribution in importlib.metadata.distributions()
            if distribution.metadata.get("Name")
        ),
        key=lambda item: (item["name"], item["version"]),
    )
    canonical = json.dumps(distributions, sort_keys=True, separators=(",", ":"))
    return {
        "sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        "distribution_count": len(distributions),
        "distributions": distributions,
        "scope": "Installed Python distributions only; OS libraries, hardware drivers and external tools are not captured.",
    }

def validate_workflow(payload: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(payload, dict):
        return ["Workflow root must be a JSON object."]
    unknown, missing = sorted(set(payload)-WORKFLOW_KEYS), sorted(WORKFLOW_KEYS-set(payload))
    if unknown: errors.append("Unknown workflow fields: " + ", ".join(unknown))
    if missing: errors.append("Missing workflow fields: " + ", ".join(missing))
    if payload.get("workflow_version") != "1.0": errors.append("workflow_version must be '1.0'.")
    for field in ("workflow_id","title"):
        if not isinstance(payload.get(field),str) or not payload[field].strip():
            errors.append(f"{field} must be a non-empty string.")
    steps = payload.get("steps")
    if not isinstance(steps,list) or not steps:
        errors.append("steps must be a non-empty array.")
        return errors
    seen: set[str] = set()
    seen_outputs: set[str] = set()
    for index, step in enumerate(steps):
        prefix=f"steps[{index}]"
        if not isinstance(step,dict):
            errors.append(f"{prefix} must be an object."); continue
        unknown_step, missing_step = sorted(set(step)-STEP_KEYS), sorted(STEP_KEYS-set(step))
        if unknown_step: errors.append(f"{prefix} has unknown fields: " + ", ".join(unknown_step))
        if missing_step: errors.append(f"{prefix} is missing fields: " + ", ".join(missing_step))
        sid=step.get("step_id")
        if not isinstance(sid,str) or not SAFE_NAME.fullmatch(sid): errors.append(f"{prefix}.step_id must be a safe identifier.")
        elif sid in seen: errors.append(f"Duplicate step_id: {sid}")
        else: seen.add(sid)
        if step.get("operation") != "csv_profile": errors.append(f"{prefix}.operation must be 'csv_profile'.")
        for field in ("dataset_id","output"):
            value=step.get(field)
            if not isinstance(value,str) or not SAFE_NAME.fullmatch(value):
                errors.append(f"{prefix}.{field} must be a safe filename or identifier.")
        output=step.get("output")
        if isinstance(output,str):
            if not output.endswith(".json"): errors.append(f"{prefix}.output must end in .json.")
            if output in seen_outputs: errors.append(f"Duplicate workflow output: {output}")
            seen_outputs.add(output)
    return errors

def _csv_profile(path: Path) -> dict[str, Any]:
    with path.open("r",encoding="utf-8-sig",newline="") as stream:
        reader=csv.DictReader(stream)
        if not reader.fieldnames: raise ValueError(f"CSV has no header: {path.name}")
        columns=list(reader.fieldnames)
        if len(columns)!=len(set(columns)): raise ValueError(f"CSV contains duplicate column names: {path.name}")
        count=0
        missing={column:0 for column in columns}
        for row in reader:
            count+=1
            for column in columns:
                if row.get(column) is None or not row[column].strip(): missing[column]+=1
    return {"operation":"csv_profile","file_name":path.name,"row_count":count,
            "column_count":len(columns),"columns":columns,"missing_values_by_column":missing}

def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)


def run_workflow(workspace: Path, workflow: dict[str, Any], workflow_file: Path) -> dict[str, Any]:
    errors = validate_workflow(workflow)
    if errors:
        raise ValueError("Workflow rejected: " + "; ".join(errors))
    workspace = workspace.expanduser().resolve()
    artifacts = workspace / "artifacts"
    artifacts.mkdir(parents=True, exist_ok=True)
    workflow_file = workflow_file.expanduser().resolve(strict=True)
    started = datetime.now(UTC).isoformat()
    workflow_hash = sha256_file(workflow_file)
    identity = {
        "workflow_id": workflow["workflow_id"],
        "workflow_version": workflow["workflow_version"],
        "workflow_sha256": workflow_hash,
        "started_at": started,
    }
    run_id = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:24]
    run_dir = artifacts / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    workflow_snapshot = run_dir / "workflow-definition.json"
    workflow_bytes = workflow_file.read_bytes()
    if json.loads(workflow_bytes) != workflow:
        raise ValueError("Workflow file content does not match the validated workflow object.")
    workflow_snapshot.write_bytes(workflow_bytes)
    workflow_snapshot_sha256 = sha256_file(workflow_snapshot)
    expected_inputs: dict[str, dict[str, str]] = {}
    for step in workflow["steps"]:
        try:
            dataset = get_dataset(workspace, step["dataset_id"])
        except ValueError:
            expected_inputs[step["dataset_id"]] = {
                "dataset_id": step["dataset_id"],
                "sha256": "",
                "classification": "unregistered",
            }
        else:
            expected_inputs[dataset["dataset_id"]] = {
                "dataset_id": dataset["dataset_id"],
                "sha256": dataset["sha256"],
                "classification": dataset["classification"],
            }
    runtime_snapshot = {
        "python": sys.version.split()[0],
        "implementation": platform.python_implementation(),
        "platform_system": platform.system(),
        "platform_release": platform.release(),
        "machine": platform.machine(),
        "axiom_package_version": _axiom_version(),
        "dependency_fingerprint": _dependency_fingerprint(),
    }
    start_manifest = {
        "run_id": run_id,
        "workflow_snapshot": {
            "path": workflow_snapshot.name,
            "sha256": workflow_snapshot_sha256,
        },
        "inputs": [expected_inputs[key] for key in sorted(expected_inputs)],
        "runtime": runtime_snapshot,
        "server_instance_id": PROCESS_INSTANCE_ID,
    }
    _write_json_atomic(run_dir / "run-start.json", start_manifest)
    provenance_path = run_dir / f"{run_id}-provenance.json"
    record_workflow_run_start(workspace, {
        "run_id": run_id,
        "workflow_id": workflow["workflow_id"],
        "workflow_version": workflow["workflow_version"],
        "started_at": started,
        "workflow_sha256": workflow_hash,
        "provenance_path": str(provenance_path),
        "server_instance_id": PROCESS_INSTANCE_ID,
    })
    step_results: list[dict[str, Any]] = []
    outputs: list[dict[str, str]] = []
    input_snapshots: dict[str, dict[str, str]] = {}
    failure: dict[str, str] | None = None

    try:
        for step in workflow["steps"]:
            dataset = get_dataset(workspace, step["dataset_id"])
            if dataset["classification"] not in {"synthetic", "public"}:
                raise ValueError("Workflow input classification is not permitted.")
            source = Path(dataset["source_path"])
            if not source.is_file():
                raise ValueError(f"Registered dataset source is missing: {dataset['dataset_id']}")
            current_hash = sha256_file(source)
            input_snapshots[dataset["dataset_id"]] = {
                "dataset_id": dataset["dataset_id"],
                "sha256": current_hash,
                "classification": dataset["classification"],
            }
            if current_hash != dataset["sha256"]:
                raise ValueError(
                    f"Dataset integrity check failed for {dataset['dataset_id']}; "
                    "registered source has changed."
                )
            if source.suffix.lower() != ".csv":
                raise ValueError("csv_profile accepts CSV files only.")
            result = _csv_profile(source)
            result.update({
                "dataset_id": dataset["dataset_id"],
                "dataset_sha256": dataset["sha256"],
            })
            output_path = run_dir / step["output"]
            _write_json_atomic(output_path, result)
            outputs.append({"path": str(output_path), "sha256": sha256_file(output_path)})
            step_results.append({"step_id": step["step_id"], "status": "succeeded", **result})
    except Exception as exc:  # noqa: BLE001 - persist a safe, inspectable failed-run record
        failure = {"type": type(exc).__name__, "message": str(exc)}
        step_results.append({
            "step_id": workflow["steps"][len(step_results)]["step_id"],
            "status": "failed",
            "error_type": failure["type"],
            "error": failure["message"],
        })

    completed = datetime.now(UTC).isoformat()
    status = "failed" if failure else "succeeded"
    provenance = {
        "provenance_version": "1.0",
        "run_id": run_id,
        **identity,
        "status": status,
        "completed_at": completed,
        "steps": step_results,
        "outputs": outputs,
        "workflow_snapshot": {
            "path": workflow_snapshot.name,
            "sha256": workflow_snapshot_sha256,
        },
        "inputs": [input_snapshots[key] for key in sorted(input_snapshots)],
        "runtime": runtime_snapshot,
        "limitations": [
            "CSV profiling is descriptive software functionality, not scientific validation.",
            "Dataset registration does not independently establish lawful access or reuse rights.",
            "Successful execution does not establish clinical validity or utility.",
        ],
    }
    if failure:
        provenance["failure"] = failure
    _write_json_atomic(provenance_path, provenance)
    record_workflow_run(workspace, {
        "run_id": run_id,
        "workflow_id": workflow["workflow_id"],
        "workflow_version": workflow["workflow_version"],
        "status": status,
        "started_at": started,
        "completed_at": completed,
        "workflow_sha256": workflow_hash,
        "provenance_path": str(provenance_path),
        "provenance_sha256": sha256_file(provenance_path),
        "server_instance_id": PROCESS_INSTANCE_ID,
        "summary_json": json.dumps({
            "step_count": len(step_results),
            "succeeded_steps": sum(step["status"] == "succeeded" for step in step_results),
            "failed_steps": sum(step["status"] == "failed" for step in step_results),
            "outputs": outputs,
            "failure": failure,
        }, sort_keys=True),
    })
    if failure:
        raise ValueError(
            f"Workflow {run_id} failed: {failure['message']} "
            f"Provenance recorded at {provenance_path}"
        )
    return provenance
