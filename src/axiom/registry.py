from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REGISTRY_VERSION = 3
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
    CREATE TABLE IF NOT EXISTS dataset_reviews (
      review_id INTEGER PRIMARY KEY AUTOINCREMENT,
      dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id),
      source_verified INTEGER NOT NULL CHECK(source_verified IN (0,1)),
      license_verified INTEGER NOT NULL CHECK(license_verified IN (0,1)),
      use_scope_verified INTEGER NOT NULL CHECK(use_scope_verified IN (0,1)),
      source_evidence_reference TEXT NOT NULL,
      license_evidence_reference TEXT NOT NULL,
      reviewer TEXT NOT NULL,
      rationale TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('approved','blocked')),
      reviewed_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_dataset_reviews_latest
      ON dataset_reviews(dataset_id, review_id);
    CREATE TABLE IF NOT EXISTS workflow_runs (
      run_id TEXT PRIMARY KEY, workflow_id TEXT NOT NULL, workflow_version TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('running','interrupted','succeeded','failed')), started_at TEXT NOT NULL,
      completed_at TEXT, workflow_sha256 TEXT NOT NULL, provenance_path TEXT NOT NULL,
      summary_json TEXT NOT NULL, provenance_sha256 TEXT, server_instance_id TEXT NOT NULL DEFAULT 'legacy'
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
    schema_version = 0 if row is None else int(row["value"])
    if schema_version == 1:
        # Preserve v1 audit events in their original order before changing the run table.
        existing_chain = db.execute("SELECT COUNT(*) AS count FROM audit_chain").fetchone()["count"]
        if not existing_chain:
            for event in db.execute(
                "SELECT occurred_at,event_type,subject_id,details_json FROM audit_events ORDER BY event_id"
            ).fetchall():
                _append_chain_event(
                    db, event["occurred_at"], event["event_type"],
                    event["subject_id"], event["details_json"],
                )
    if schema_version in {1, 2}:
        db.execute("ALTER TABLE workflow_runs RENAME TO workflow_runs_legacy")
        db.execute(
            """CREATE TABLE workflow_runs (
              run_id TEXT PRIMARY KEY, workflow_id TEXT NOT NULL, workflow_version TEXT NOT NULL,
              status TEXT NOT NULL CHECK(status IN ('running','interrupted','succeeded','failed')),
              started_at TEXT NOT NULL, completed_at TEXT, workflow_sha256 TEXT NOT NULL,
              provenance_path TEXT NOT NULL, summary_json TEXT NOT NULL,
              provenance_sha256 TEXT, server_instance_id TEXT NOT NULL DEFAULT 'legacy'
            )"""
        )
        db.execute(
            """INSERT INTO workflow_runs
            (run_id,workflow_id,workflow_version,status,started_at,completed_at,workflow_sha256,
             provenance_path,summary_json,provenance_sha256,server_instance_id)
            SELECT run_id,workflow_id,workflow_version,status,started_at,completed_at,workflow_sha256,
                   provenance_path,summary_json,provenance_sha256,'legacy'
            FROM workflow_runs_legacy"""
        )
        db.execute("DROP TABLE workflow_runs_legacy")
    if schema_version == 0:
        db.execute("INSERT INTO registry_metadata(key,value) VALUES('schema_version',?)", (str(REGISTRY_VERSION),))
    elif schema_version in {1, 2}:
        db.execute("UPDATE registry_metadata SET value=? WHERE key='schema_version'", (str(REGISTRY_VERSION),))
    elif schema_version != REGISTRY_VERSION:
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
            WHERE subject_id=? AND event_type IN ('workflow.completed','workflow.failed','workflow.recovered_completed','workflow.recovered_failed')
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
        rows = db.execute(
            """SELECT d.dataset_id,d.title,d.classification,d.source_path,d.sha256,
            d.byte_size,d.license_or_terms,d.registered_at,
            COALESCE(
                (SELECT status FROM dataset_reviews r WHERE r.dataset_id=d.dataset_id
                 ORDER BY review_id DESC LIMIT 1),
                CASE WHEN d.classification='synthetic' THEN 'not_required' ELSE 'pending' END
            ) AS source_review_status
            FROM datasets d ORDER BY d.registered_at,d.dataset_id"""
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        db.close()


def get_dataset(workspace: Path, dataset_id: str) -> dict[str, Any]:
    db = connect_registry(workspace)
    try:
        row = db.execute("SELECT * FROM datasets WHERE dataset_id=?", (dataset_id,)).fetchone()
        if row is None:
            raise ValueError(f"Dataset not found: {dataset_id}")
        dataset = dict(row)
        review = db.execute(
            """SELECT review_id,source_verified,license_verified,use_scope_verified,
            source_evidence_reference,license_evidence_reference,reviewer,rationale,status,reviewed_at
            FROM dataset_reviews WHERE dataset_id=? ORDER BY review_id DESC LIMIT 1""",
            (dataset_id,),
        ).fetchone()
        dataset["source_review"] = dict(review) if review else None
        dataset["source_review_status"] = (
            review["status"] if review
            else ("not_required" if dataset["classification"] == "synthetic" else "pending")
        )
        return dataset
    finally:
        db.close()


def record_dataset_review(
    workspace: Path,
    dataset_id: str,
    *,
    source_verified: bool,
    license_verified: bool,
    use_scope_verified: bool,
    source_evidence_reference: str,
    license_evidence_reference: str,
    reviewer: str,
    rationale: str,
) -> dict[str, Any]:
    flags = (source_verified, license_verified, use_scope_verified)
    if any(type(flag) is not bool for flag in flags):
        raise TypeError("Review verification fields must be booleans.")
    for label, value in (
        ("source evidence reference", source_evidence_reference),
        ("license evidence reference", license_evidence_reference),
        ("reviewer", reviewer),
        ("rationale", rationale),
    ):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"A non-empty {label} is required.")
    status = (
        "approved"
        if all(flags) and source_evidence_reference.strip() and license_evidence_reference.strip()
        else "blocked"
    )
    reviewed_at = datetime.now(UTC).isoformat()
    db = connect_registry(workspace)
    try:
        with db:
            if not db.execute(
                "SELECT 1 FROM datasets WHERE dataset_id=?", (dataset_id,)
            ).fetchone():
                raise ValueError(f"Dataset not found: {dataset_id}")
            cursor = db.execute(
                """INSERT INTO dataset_reviews
                (dataset_id,source_verified,license_verified,use_scope_verified,
                 source_evidence_reference,license_evidence_reference,reviewer,rationale,status,reviewed_at)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    dataset_id, int(source_verified), int(license_verified), int(use_scope_verified),
                    source_evidence_reference.strip(), license_evidence_reference.strip(),
                    reviewer.strip(), rationale.strip(), status, reviewed_at,
                ),
            )
            review_id = cursor.lastrowid
            _record_event(
                db, reviewed_at, "dataset.source_license_reviewed", dataset_id,
                json.dumps({
                    "review_id": review_id,
                    "status": status,
                    "source_verified": source_verified,
                    "license_verified": license_verified,
                    "use_scope_verified": use_scope_verified,
                    "reviewer": reviewer.strip(),
                }, sort_keys=True),
            )
    finally:
        db.close()
    return {
        "review_id": review_id,
        "dataset_id": dataset_id,
        "status": status,
        "reviewer": reviewer.strip(),
        "rationale": rationale.strip(),
        "reviewed_at": reviewed_at,
    }


def build_dataset_card(workspace: Path, dataset_id: str) -> str:
    dataset = get_dataset(workspace, dataset_id)
    manifest = json.loads(dataset["manifest_json"])

    def clean(value: Any) -> str:
        if value is None or value == "":
            return "Not supplied"
        if isinstance(value, list):
            return "; ".join(clean(item) for item in value)
        return str(value).replace("\r", " ").replace("\n", " ").strip()

    review = dataset.get("source_review") or {}
    return "\n".join([
        f"# Dataset card: {clean(dataset['title'])}",
        "",
        f"- Dataset ID: {clean(dataset['dataset_id'])}",
        f"- Classification: {clean(dataset['classification'])}",
        f"- Description: {clean(manifest.get('description'))}",
        f"- Data origin: {clean(manifest.get('data_origin'))}",
        f"- Source reference: {clean(manifest.get('source_reference'))}",
        f"- License identifier: {clean(manifest.get('license_identifier'))}",
        f"- License / reuse terms: {clean(dataset['license_or_terms'])}",
        f"- Access basis: {clean(manifest.get('access_basis'))}",
        f"- Authority reference: {clean(manifest.get('consent_or_authority_reference'))}",
        f"- Permitted uses: {clean(manifest.get('permitted_uses'))}",
        f"- Prohibited uses: {clean(manifest.get('prohibited_uses'))}",
        f"- Contains direct identifiers: {clean(manifest.get('contains_direct_identifiers'))}",
        f"- Contains indirect identifiers: {clean(manifest.get('contains_indirect_identifiers'))}",
        f"- SHA-256: {clean(dataset['sha256'])}",
        f"- Size (bytes): {clean(dataset['byte_size'])}",
        f"- Registered: {clean(dataset['registered_at'])}",
        f"- Source/license review: {clean(dataset['source_review_status'])}",
        f"- Latest reviewer: {clean(review.get('reviewer'))}",
        f"- Review rationale: {clean(review.get('rationale'))}",
        "",
        "## Governance note",
        ("This card is a structured record of supplied metadata and human review assertions. "
         "It does not independently establish source authenticity, license interpretation, "
         "consent validity, legal authority, or scientific quality."),
        "",
    ])


def record_workflow_run_start(workspace: Path, record: dict[str, Any]) -> None:
    db = connect_registry(workspace)
    try:
        with db:
            db.execute(
                """INSERT INTO workflow_runs
                (run_id,workflow_id,workflow_version,status,started_at,completed_at,workflow_sha256,
                 provenance_path,summary_json,provenance_sha256,server_instance_id)
                VALUES (:run_id,:workflow_id,:workflow_version,'running',:started_at,NULL,
                        :workflow_sha256,:provenance_path,'{}',NULL,:server_instance_id)""",
                record,
            )
            _record_event(
                db, record["started_at"], "workflow.started", record["run_id"],
                json.dumps({
                    "workflow_id": record["workflow_id"],
                    "workflow_version": record["workflow_version"],
                    "workflow_sha256": record["workflow_sha256"],
                    "server_instance_id": record["server_instance_id"],
                }, sort_keys=True),
            )
    finally:
        db.close()


def record_workflow_run(workspace: Path, record: dict[str, Any]) -> None:
    db = connect_registry(workspace)
    try:
        with db:
            updated = db.execute(
                """UPDATE workflow_runs SET status=:status,completed_at=:completed_at,
                summary_json=:summary_json,provenance_sha256=:provenance_sha256
                WHERE run_id=:run_id AND status='running'""",
                record,
            )
            if updated.rowcount == 0:
                db.execute(
                    """INSERT INTO workflow_runs
                    (run_id,workflow_id,workflow_version,status,started_at,completed_at,
                     workflow_sha256,provenance_path,summary_json,provenance_sha256)
                    VALUES (:run_id,:workflow_id,:workflow_version,:status,:started_at,
                    :completed_at,:workflow_sha256,:provenance_path,:summary_json,:provenance_sha256)""",
                    record,
                )
            event_type = "workflow.completed" if record["status"] == "succeeded" else "workflow.failed"
            event_details = json.dumps({
                "summary": json.loads(record["summary_json"]),
                "provenance_sha256": record["provenance_sha256"],
            }, sort_keys=True)
            _record_event(db, record["completed_at"], event_type, record["run_id"], event_details)
    finally:
        db.close()


def recover_interrupted_runs(workspace: Path, current_instance_id: str) -> list[dict[str, str]]:
    db = connect_registry(workspace)
    recovered: list[dict[str, str]] = []
    try:
        with db:
            rows = db.execute(
                "SELECT * FROM workflow_runs WHERE status='running' AND server_instance_id<>? ORDER BY started_at",
                (current_instance_id,),
            ).fetchall()
            for row in rows:
                run_id = row["run_id"]
                provenance_path = Path(row["provenance_path"]).expanduser().resolve()
                run_dir = (workspace.expanduser().resolve() / "artifacts" / run_id).resolve()
                expected = (run_dir / f"{run_id}-provenance.json").resolve()
                completed_provenance: dict[str, Any] | None = None
                if provenance_path == expected and provenance_path.parent == run_dir and provenance_path.is_file():
                    try:
                        candidate = json.loads(provenance_path.read_text(encoding="utf-8"))
                        if (
                            isinstance(candidate, dict)
                            and candidate.get("run_id") == run_id
                            and candidate.get("workflow_id") == row["workflow_id"]
                            and candidate.get("workflow_version") == row["workflow_version"]
                            and candidate.get("workflow_sha256") == row["workflow_sha256"]
                            and candidate.get("status") in {"succeeded", "failed"}
                        ):
                            outputs_valid = True
                            if candidate["status"] == "succeeded":
                                outputs = candidate.get("outputs", [])
                                if not isinstance(outputs, list):
                                    outputs_valid = False
                                for output in (outputs if isinstance(outputs, list) else []):
                                    if not isinstance(output, dict):
                                        outputs_valid = False
                                        break
                                    raw_output_path = output.get("path")
                                    expected_output = output.get("sha256")
                                    if not isinstance(raw_output_path, str):
                                        outputs_valid = False
                                        break
                                    output_path = Path(raw_output_path).expanduser().resolve()
                                    if (
                                        output_path.parent != run_dir
                                        or not output_path.is_file()
                                        or not isinstance(expected_output, str)
                                        or sha256_file(output_path) != expected_output
                                    ):
                                        outputs_valid = False
                                        break
                                snapshot = candidate.get("workflow_snapshot", {})
                                if not isinstance(snapshot, dict):
                                    outputs_valid = False
                                    snapshot = {}
                                snapshot_path = (run_dir / str(snapshot.get("path", ""))).resolve()
                                if (
                                    snapshot_path.parent != run_dir
                                    or not snapshot_path.is_file()
                                    or sha256_file(snapshot_path) != snapshot.get("sha256")
                                ):
                                    outputs_valid = False
                            if outputs_valid:
                                completed_provenance = candidate
                    except (OSError, UnicodeError, json.JSONDecodeError):
                        completed_provenance = None
                recovered_at = datetime.now(UTC).isoformat()
                if completed_provenance is not None:
                    status = completed_provenance["status"]
                    digest = sha256_file(provenance_path)
                    summary = json.dumps({
                        "status": status,
                        "recovered_after_process_restart": True,
                        "step_count": len(completed_provenance.get("steps", [])),
                    }, sort_keys=True)
                    db.execute(
                        """UPDATE workflow_runs SET status=?,completed_at=?,summary_json=?,provenance_sha256=?
                        WHERE run_id=?""",
                        (status, completed_provenance.get("completed_at", recovered_at), summary, digest, run_id),
                    )
                    event_type = "workflow.recovered_completed" if status == "succeeded" else "workflow.recovered_failed"
                    details = json.dumps({"provenance_sha256": digest, "summary": json.loads(summary)}, sort_keys=True)
                else:
                    status = "interrupted"
                    summary = json.dumps({
                        "status": status,
                        "failure_type": "ProcessInterrupted",
                        "message": "The process ended before a complete provenance record was committed.",
                        "run_start_manifest": str(run_dir / "run-start.json"),
                    }, sort_keys=True)
                    db.execute(
                        """UPDATE workflow_runs SET status=?,completed_at=?,summary_json=?
                        WHERE run_id=?""",
                        (status, recovered_at, summary, run_id),
                    )
                    event_type = "workflow.interrupted"
                    details = summary
                _record_event(db, recovered_at, event_type, run_id, details)
                recovered.append({"run_id": run_id, "status": status})
    finally:
        db.close()
    return recovered


def list_runs(workspace: Path) -> list[dict[str, Any]]:
    db = connect_registry(workspace)
    try:
        rows = db.execute("SELECT run_id,workflow_id,workflow_version,status,started_at,completed_at,workflow_sha256,provenance_path,summary_json,provenance_sha256,server_instance_id FROM workflow_runs ORDER BY started_at DESC,run_id").fetchall()
        return [dict(row) for row in rows]
    finally:
        db.close()
