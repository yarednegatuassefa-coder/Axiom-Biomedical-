from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REGISTRY_VERSION = 2
ALLOWED_CLASSIFICATIONS = {"synthetic", "public"}
GENESIS_HASH = "0" * 64


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical_json(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _event_hash(event: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_json(event).encode("utf-8")).hexdigest()


def _append_chain_event(
    db: sqlite3.Connection, occurred_at: str, event_type: str,
    subject_id: str, details_json: str,
) -> dict[str, Any]:
    previous = db.execute(
        "SELECT sequence, event_hash FROM audit_chain ORDER BY sequence DESC LIMIT 1"
    ).fetchone()
    sequence = 1 if previous is None else int(previous["sequence"]) + 1
    previous_hash = GENESIS_HASH if previous is None else str(previous["event_hash"])
    event = {
        "sequence": sequence, "occurred_at": occurred_at, "event_type": event_type,
        "subject_id": subject_id, "details_json": details_json,
        "previous_hash": previous_hash,
    }
    digest = _event_hash(event)
    db.execute(
        """INSERT INTO audit_chain
        (sequence,occurred_at,event_type,subject_id,details_json,previous_hash,event_hash)
        VALUES (:sequence,:occurred_at,:event_type,:subject_id,:details_json,:previous_hash,:event_hash)""",
        {**event, "event_hash": digest},
    )
    return {**event, "event_hash": digest}


def _record_event(
    db: sqlite3.Connection, occurred_at: str, event_type: str,
    subject_id: str, details_json: str,
) -> None:
    db.execute(
        "INSERT INTO audit_events(occurred_at,event_type,subject_id,details_json) VALUES (?,?,?,?)",
        (occurred_at, event_type, subject_id, details_json),
    )
    _append_chain_event(db, occurred_at, event_type, subject_id, details_json)


def connect_registry(workspace: Path) -> sqlite3.Connection:
    workspace = workspace.expanduser().resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(workspace / "axiom-registry.sqlite3")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA journal_mode = WAL")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS registry_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS datasets (
      dataset_id TEXT PRIMARY KEY, title TEXT NOT NULL,
      classification TEXT NOT NULL CHECK(classification IN ('synthetic','public')),
      source_path TEXT NOT NULL, sha256 TEXT NOT NULL, byte_size INTEGER NOT NULL CHECK(byte_size >= 0),
      license_or_terms TEXT NOT NULL, registered_at TEXT NOT NULL, manifest_json TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS workflow_runs (
      run_id TEXT PRIMARY KEY, workflow_id TEXT NOT NULL, workflow_version TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('succeeded','failed')), started_at TEXT NOT NULL,
      completed_at TEXT NOT NULL, workflow_sha256 TEXT NOT NULL, provenance_path TEXT NOT NULL,
      summary_json TEXT NOT NULL, provenance_sha256 TEXT
    );
    CREATE TABLE IF NOT EXISTS audit_events (
      event_id INTEGER PRIMARY KEY AUTOINCREMENT, occurred_at TEXT NOT NULL,
      event_type TEXT NOT NULL, subject_id TEXT NOT NULL, details_json TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS audit_chain (
      sequence INTEGER PRIMARY KEY, occurred_at TEXT NOT NULL, event_type TEXT NOT NULL,
      subject_id TEXT NOT NULL, details_json TEXT NOT NULL,
      previous_hash TEXT NOT NULL, event_hash TEXT NOT NULL UNIQUE
    );
    """)
    columns = {row["name"] for row in db.execute("PRAGMA table_info(workflow_runs)")}
    if "provenance_sha256" not in columns:
        db.execute("ALTER TABLE workflow_runs ADD COLUMN provenance_sha256 TEXT")
    row = db.execute("SELECT value FROM registry_metadata WHERE key='schema_version'").fetchone()
    if row is None:
        db.execute("INSERT INTO registry_metadata(key,value) VALUES('schema_version',?)", (str(REGISTRY_VERSION),))
    elif int(row["value"]) == 1:
        # Preserve existing audit events in their original order when upgrading v1.
        existing_chain = db.execute("SELECT COUNT(*) AS count FROM audit_chain").fetchone()["count"]
        if not existing_chain:
            for event in db.execute(
                "SELECT occurred_at,event_type,subject_id,details_json FROM audit_events ORDER BY event_id"
            ).fetchall():
                _append_chain_event(
                    db, event["occurred_at"], event["event_type"],
                    event["subject_id"], event["details_json"],
                )
        db.execute("UPDATE registry_metadata SET value=? WHERE key='schema_version'", (str(REGISTRY_VERSION),))
    elif int(row["value"]) != REGISTRY_VERSION:
        db.close()
        raise RuntimeError("Unsupported Axiom registry schema version.")
    db.commit()
    return db


def verify_audit_chain(workspace: Path) -> dict[str, Any]:
    db = connect_registry(workspace)
    try:
        rows = db.execute("SELECT * FROM audit_chain ORDER BY sequence").fetchall()
        previous_hash = GENESIS_HASH
        errors: list[dict[str, Any]] = []
        for expected_sequence, row in enumerate(rows, start=1):
            event = {
                "sequence": row["sequence"], "occurred_at": row["occurred_at"],
                "event_type": row["event_type"], "subject_id": row["subject_id"],
                "details_json": row["details_json"], "previous_hash": row["previous_hash"],
            }
            expected_hash = _event_hash(event)
            if row["sequence"] != expected_sequence:
                errors.append({"sequence": row["sequence"], "issue": "sequence_gap_or_reordering"})
            if row["previous_hash"] != previous_hash:
                errors.append({"sequence": row["sequence"], "issue": "previous_hash_mismatch"})
            if row["event_hash"] != expected_hash:
                errors.append({"sequence": row["sequence"], "issue": "event_hash_mismatch"})
            previous_hash = row["event_hash"]
        return {
            "valid": not errors, "event_count": len(rows),
            "head_sequence": rows[-1]["sequence"] if rows else 0,
            "head_hash": previous_hash, "errors": errors,
            "limitation": (
                "The chain detects accidental or partial modification. An actor able to rewrite "
                "the entire local database can recompute it; export and independently preserve "
                "head-hash checkpoints to establish an external trust anchor."
            ),
        }
    finally:
        db.close()


def get_run_audit_anchors(workspace: Path, run_id: str) -> list[dict[str, Any]]:
    db = connect_registry(workspace)
    try:
        rows = db.execute(
            """SELECT sequence,event_type,details_json,event_hash FROM audit_chain
            WHERE subject_id=? AND event_type IN ('workflow.completed','workflow.failed')
            ORDER BY sequence""",
            (run_id,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        db.close()


def register_dataset(workspace: Path, manifest: dict[str, Any], source_file: Path) -> dict[str, Any]:
    source_file = source_file.expanduser().resolve(strict=True)
    if not source_file.is_file():
        raise ValueError("Dataset source must be a regular file.")
    classification = manifest.get("data_classification")
    if classification not in ALLOWED_CLASSIFICATIONS:
        raise ValueError("Workbench currently accepts synthetic or public datasets only.")
    if manifest.get("contains_direct_identifiers") or manifest.get("contains_indirect_identifiers"):
        raise ValueError("Datasets declaring identifiers cannot be registered.")
    terms = manifest.get("license_or_terms")
    if not isinstance(terms, str) or not terms.strip():
        raise ValueError("A license or reuse-terms statement is required.")
    dataset_id = manifest.get("dataset_id")
    if not isinstance(dataset_id, str) or not dataset_id.strip():
        raise ValueError("A non-empty dataset_id is required.")
    record = {
      "dataset_id": dataset_id, "title": manifest["title"], "classification": classification,
      "source_path": str(source_file), "sha256": sha256_file(source_file),
      "byte_size": source_file.stat().st_size, "license_or_terms": terms,
      "registered_at": datetime.now(UTC).isoformat(),
      "manifest_json": json.dumps(manifest, sort_keys=True)
    }
    db = connect_registry(workspace)
    try:
        with db:
            db.execute("""INSERT INTO datasets
              (dataset_id,title,classification,source_path,sha256,byte_size,license_or_terms,registered_at,manifest_json)
              VALUES (:dataset_id,:title,:classification,:source_path,:sha256,:byte_size,:license_or_terms,:registered_at,:manifest_json)""", record)
            _record_event(
                db, record["registered_at"], "dataset.registered", dataset_id,
                json.dumps({"sha256": record["sha256"], "classification": classification}, sort_keys=True),
            )
    finally:
        db.close()
    return {k:v for k,v in record.items() if k != "manifest_json"}


def list_datasets(workspace: Path) -> list[dict[str, Any]]:
    db = connect_registry(workspace)
    try:
        rows = db.execute("SELECT dataset_id,title,classification,source_path,sha256,byte_size,license_or_terms,registered_at FROM datasets ORDER BY registered_at,dataset_id").fetchall()
        return [dict(row) for row in rows]
    finally:
        db.close()


def get_dataset(workspace: Path, dataset_id: str) -> dict[str, Any]:
    db = connect_registry(workspace)
    try:
        row = db.execute("SELECT * FROM datasets WHERE dataset_id=?", (dataset_id,)).fetchone()
        if row is None:
            raise ValueError(f"Dataset not found: {dataset_id}")
        return dict(row)
    finally:
        db.close()


def record_workflow_run(workspace: Path, record: dict[str, Any]) -> None:
    db = connect_registry(workspace)
    try:
        with db:
            db.execute("""INSERT INTO workflow_runs
              (run_id,workflow_id,workflow_version,status,started_at,completed_at,workflow_sha256,provenance_path,summary_json,provenance_sha256)
              VALUES (:run_id,:workflow_id,:workflow_version,:status,:started_at,:completed_at,:workflow_sha256,:provenance_path,:summary_json,:provenance_sha256)""", record)
            event_type = "workflow.completed" if record["status"] == "succeeded" else "workflow.failed"
            event_details = json.dumps({
                "summary": json.loads(record["summary_json"]),
                "provenance_sha256": record["provenance_sha256"],
            }, sort_keys=True)
            _record_event(db, record["completed_at"], event_type, record["run_id"], event_details)
    finally:
        db.close()


def list_runs(workspace: Path) -> list[dict[str, Any]]:
    db = connect_registry(workspace)
    try:
        rows = db.execute("SELECT run_id,workflow_id,workflow_version,status,started_at,completed_at,workflow_sha256,provenance_path,summary_json,provenance_sha256 FROM workflow_runs ORDER BY started_at DESC,run_id").fetchall()
        return [dict(row) for row in rows]
    finally:
        db.close()
