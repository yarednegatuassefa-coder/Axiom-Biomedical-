from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from axiom.audit import get_run_detail
from axiom.registry import get_dataset

PROJECT_ID = re.compile(r"^[A-Z0-9][A-Z0-9._-]{2,39}$")
PROTOCOL_KEYS = {
    "protocol_schema_version", "research_question", "objectives", "eligibility_criteria",
    "search_strategy", "data_management_plan", "analysis_plan", "outcomes",
}
PROJECT_STATUSES = {"draft", "active", "paused", "completed", "archived"}
MILESTONE_STATUSES = {"open", "in_progress", "blocked", "completed"}
RESOURCE_TYPES = {"dataset", "workflow_run", "literature_reference"}
GENESIS_HASH = "0" * 64


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _canonical(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _hash_event(event: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical(event).encode("utf-8")).hexdigest()


def _connect(workspace: Path) -> sqlite3.Connection:
    root = workspace.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / "projects.sqlite3")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA journal_mode = WAL")
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS projects (
            project_id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            research_question TEXT NOT NULL,
            description TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('draft','active','paused','completed','archived')),
            owner TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS protocol_versions (
            project_id TEXT NOT NULL REFERENCES projects(project_id),
            version_no INTEGER NOT NULL,
            protocol_schema_version TEXT NOT NULL,
            protocol_json TEXT NOT NULL,
            protocol_sha256 TEXT NOT NULL,
            created_at TEXT NOT NULL,
            created_by TEXT NOT NULL,
            change_reason TEXT NOT NULL,
            PRIMARY KEY(project_id, version_no)
        );
        CREATE TABLE IF NOT EXISTS project_resources (
            project_id TEXT NOT NULL REFERENCES projects(project_id),
            resource_type TEXT NOT NULL CHECK(resource_type IN ('dataset','workflow_run','literature_reference')),
            resource_id TEXT NOT NULL,
            note TEXT NOT NULL,
            linked_at TEXT NOT NULL,
            PRIMARY KEY(project_id, resource_type, resource_id)
        );
        CREATE TABLE IF NOT EXISTS project_milestones (
            milestone_id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id TEXT NOT NULL REFERENCES projects(project_id),
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            due_date TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('open','in_progress','blocked','completed')),
            owner TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS project_deviations (
            deviation_id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id TEXT NOT NULL REFERENCES projects(project_id),
            protocol_version INTEGER NOT NULL,
            description TEXT NOT NULL,
            rationale TEXT NOT NULL,
            impact_assessment TEXT NOT NULL,
            recorded_by TEXT NOT NULL,
            approved_by TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(project_id, protocol_version)
                REFERENCES protocol_versions(project_id, version_no)
        );
        CREATE TABLE IF NOT EXISTS project_events (
            sequence INTEGER PRIMARY KEY,
            occurred_at TEXT NOT NULL,
            event_type TEXT NOT NULL,
            project_id TEXT NOT NULL,
            details_json TEXT NOT NULL,
            previous_hash TEXT NOT NULL,
            event_hash TEXT NOT NULL UNIQUE
        );
        """
    )
    db.commit()
    return db


def _append_event(
    db: sqlite3.Connection, occurred_at: str, event_type: str,
    project_id: str, details: dict[str, Any],
) -> dict[str, Any]:
    previous = db.execute(
        "SELECT sequence,event_hash FROM project_events ORDER BY sequence DESC LIMIT 1"
    ).fetchone()
    sequence = 1 if previous is None else int(previous["sequence"]) + 1
    event = {
        "sequence": sequence,
        "occurred_at": occurred_at,
        "event_type": event_type,
        "project_id": project_id,
        "details_json": _canonical(details),
        "previous_hash": GENESIS_HASH if previous is None else previous["event_hash"],
    }
    digest = _hash_event(event)
    db.execute(
        """INSERT INTO project_events
        (sequence,occurred_at,event_type,project_id,details_json,previous_hash,event_hash)
        VALUES (:sequence,:occurred_at,:event_type,:project_id,:details_json,:previous_hash,:event_hash)""",
        {**event, "event_hash": digest},
    )
    return {**event, "event_hash": digest}


def create_project(
    workspace: Path, project_id: str, title: str, research_question: str,
    description: str, owner: str,
) -> dict[str, Any]:
    if not isinstance(project_id, str) or not PROJECT_ID.fullmatch(project_id):
        raise ValueError("Project ID must be 3–40 uppercase letters, digits, dots, underscores or hyphens.")
    for field, value in (
        ("title", title), ("research question", research_question),
        ("description", description), ("owner", owner),
    ):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Project {field} is required.")
    created_at = _now()
    db = _connect(workspace)
    try:
        with db:
            db.execute(
                """INSERT INTO projects
                (project_id,title,research_question,description,status,owner,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?)""",
                (project_id, title.strip(), research_question.strip(), description.strip(),
                 "draft", owner.strip(), created_at, created_at),
            )
            _append_event(db, created_at, "project.created", project_id, {"title": title.strip()})
    finally:
        db.close()
    return get_project(workspace, project_id)


def _validate_protocol(protocol: Any) -> list[str]:
    if not isinstance(protocol, dict):
        return ["Protocol must be a JSON object."]
    errors: list[str] = []
    unknown = sorted(set(protocol) - PROTOCOL_KEYS)
    missing = sorted(PROTOCOL_KEYS - set(protocol))
    if unknown:
        errors.append("Unknown protocol fields: " + ", ".join(unknown))
    if missing:
        errors.append("Missing protocol fields: " + ", ".join(missing))
    if protocol.get("protocol_schema_version") != "1.0":
        errors.append("protocol_schema_version must be '1.0'.")
    for field in ("research_question", "data_management_plan", "analysis_plan"):
        if not isinstance(protocol.get(field), str) or not protocol[field].strip():
            errors.append(f"{field} must be non-empty text.")
    for field in ("objectives", "outcomes"):
        value = protocol.get(field)
        if not isinstance(value, list) or not value or not all(isinstance(item, str) and item.strip() for item in value):
            errors.append(f"{field} must be a non-empty array of non-empty strings.")
    criteria = protocol.get("eligibility_criteria")
    if not isinstance(criteria, dict) or set(criteria) != {"include", "exclude"}:
        errors.append("eligibility_criteria must contain exactly include and exclude arrays.")
    elif any(
        not isinstance(criteria[field], list)
        or not all(isinstance(item, str) and item.strip() for item in criteria[field])
        for field in ("include", "exclude")
    ):
        errors.append("Eligibility include/exclude criteria must be arrays of non-empty strings.")
    search = protocol.get("search_strategy")
    if not isinstance(search, dict) or set(search) != {"databases", "queries", "search_dates"}:
        errors.append("search_strategy must contain exactly databases, queries and search_dates arrays.")
    elif any(
        not isinstance(search[field], list)
        or not all(isinstance(item, str) and item.strip() for item in search[field])
        for field in ("databases", "queries", "search_dates")
    ):
        errors.append("Search strategy fields must be arrays of non-empty strings.")
    return errors


def save_protocol_version(
    workspace: Path, project_id: str, protocol: dict[str, Any],
    created_by: str, change_reason: str,
) -> dict[str, Any]:
    errors = _validate_protocol(protocol)
    if errors:
        raise ValueError("Protocol rejected: " + "; ".join(errors))
    if not isinstance(created_by, str) or not created_by.strip():
        raise ValueError("Protocol author identity is required.")
    if not isinstance(change_reason, str) or not change_reason.strip():
        raise ValueError("Protocol version change reason is required.")
    canonical = _canonical(protocol)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    created_at = _now()
    db = _connect(workspace)
    try:
        with db:
            if not db.execute("SELECT 1 FROM projects WHERE project_id=?", (project_id,)).fetchone():
                raise ValueError("Project not found.")
            latest = db.execute(
                "SELECT version_no,protocol_sha256 FROM protocol_versions WHERE project_id=? ORDER BY version_no DESC LIMIT 1",
                (project_id,),
            ).fetchone()
            if latest and latest["protocol_sha256"] == digest:
                return {
                    "project_id": project_id, "version_no": latest["version_no"],
                    "protocol_sha256": digest, "unchanged": True,
                }
            version = 1 if latest is None else int(latest["version_no"]) + 1
            db.execute(
                """INSERT INTO protocol_versions
                (project_id,version_no,protocol_schema_version,protocol_json,protocol_sha256,created_at,created_by,change_reason)
                VALUES(?,?,?,?,?,?,?,?)""",
                (project_id, version, protocol["protocol_schema_version"], canonical, digest,
                 created_at, created_by.strip(), change_reason.strip()),
            )
            _append_event(
                db, created_at, "protocol.version_created", project_id,
                {"version_no": version, "protocol_sha256": digest, "change_reason": change_reason.strip()},
            )
    finally:
        db.close()
    return {
        "project_id": project_id, "version_no": version,
        "protocol_sha256": digest, "unchanged": False,
    }


def _resource_exists(workspace: Path, resource_type: str, resource_id: str) -> None:
    if resource_type == "dataset":
        get_dataset(workspace, resource_id)
    elif resource_type == "workflow_run":
        get_run_detail(workspace, resource_id)
    elif resource_type == "literature_reference":
        db_path = workspace.expanduser().resolve() / "literature.sqlite3"
        if not db_path.is_file():
            raise ValueError("Literature reference not found.")
        with sqlite3.connect(db_path) as db:
            exists = db.execute(
                "SELECT 1 FROM literature_references WHERE reference_id=?", (resource_id,)
            ).fetchone()
        if not exists:
            raise ValueError("Literature reference not found.")
    else:
        raise ValueError("Unsupported project resource type.")


def link_project_resource(
    workspace: Path, project_id: str, resource_type: str,
    resource_id: str, note: str = "",
) -> dict[str, Any]:
    if resource_type not in RESOURCE_TYPES:
        raise ValueError("Resource type must be dataset, workflow_run or literature_reference.")
    if not isinstance(resource_id, str) or not resource_id.strip():
        raise ValueError("Resource ID is required.")
    if not isinstance(note, str):
        raise TypeError("Resource note must be text.")
    _resource_exists(workspace, resource_type, resource_id)
    linked_at = _now()
    db = _connect(workspace)
    try:
        with db:
            if not db.execute("SELECT 1 FROM projects WHERE project_id=?", (project_id,)).fetchone():
                raise ValueError("Project not found.")
            db.execute(
                """INSERT INTO project_resources
                (project_id,resource_type,resource_id,note,linked_at) VALUES(?,?,?,?,?)""",
                (project_id, resource_type, resource_id, note.strip(), linked_at),
            )
            _append_event(
                db, linked_at, "project.resource_linked", project_id,
                {"resource_type": resource_type, "resource_id": resource_id},
            )
    finally:
        db.close()
    return {"project_id": project_id, "resource_type": resource_type, "resource_id": resource_id, "linked_at": linked_at}


def add_milestone(
    workspace: Path, project_id: str, title: str, description: str,
    due_date: str, owner: str,
) -> dict[str, Any]:
    for field, value in (("title", title), ("description", description), ("owner", owner)):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Milestone {field} is required.")
    if not isinstance(due_date, str):
        raise TypeError("Milestone due_date must be text.")
    if due_date:
        try:
            datetime.strptime(due_date, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError("Milestone due_date must use YYYY-MM-DD.") from exc
    created_at = _now()
    db = _connect(workspace)
    try:
        with db:
            if not db.execute("SELECT 1 FROM projects WHERE project_id=?", (project_id,)).fetchone():
                raise ValueError("Project not found.")
            cursor = db.execute(
                """INSERT INTO project_milestones
                (project_id,title,description,due_date,status,owner,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?)""",
                (project_id, title.strip(), description.strip(), due_date, "open", owner.strip(), created_at, created_at),
            )
            milestone_id = cursor.lastrowid
            _append_event(db, created_at, "project.milestone_created", project_id, {"milestone_id": milestone_id, "title": title.strip()})
    finally:
        db.close()
    return {"milestone_id": milestone_id, "project_id": project_id, "status": "open", "created_at": created_at}


def update_milestone_status(workspace: Path, milestone_id: int, status: str) -> dict[str, Any]:
    if status not in MILESTONE_STATUSES:
        raise ValueError("Milestone status must be open, in_progress, blocked or completed.")
    updated_at = _now()
    db = _connect(workspace)
    try:
        with db:
            row = db.execute(
                "SELECT project_id FROM project_milestones WHERE milestone_id=?", (milestone_id,)
            ).fetchone()
            if row is None:
                raise ValueError("Milestone not found.")
            db.execute(
                "UPDATE project_milestones SET status=?,updated_at=? WHERE milestone_id=?",
                (status, updated_at, milestone_id),
            )
            _append_event(db, updated_at, "project.milestone_status_changed", row["project_id"], {"milestone_id": milestone_id, "status": status})
    finally:
        db.close()
    return {"milestone_id": milestone_id, "status": status, "updated_at": updated_at}


def record_protocol_deviation(
    workspace: Path, project_id: str, protocol_version: int, description: str,
    rationale: str, impact_assessment: str, recorded_by: str, approved_by: str = "",
) -> dict[str, Any]:
    for field, value in (
        ("description", description), ("rationale", rationale),
        ("impact assessment", impact_assessment), ("recorded_by", recorded_by),
    ):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Deviation {field} is required.")
    if not isinstance(approved_by, str):
        raise TypeError("approved_by must be text.")
    created_at = _now()
    db = _connect(workspace)
    try:
        with db:
            if not db.execute("SELECT 1 FROM projects WHERE project_id=?", (project_id,)).fetchone():
                raise ValueError("Project not found.")
            if not db.execute(
                "SELECT 1 FROM protocol_versions WHERE project_id=? AND version_no=?",
                (project_id, protocol_version),
            ).fetchone():
                raise ValueError("Referenced protocol version does not exist.")
            cursor = db.execute(
                """INSERT INTO project_deviations
                (project_id,protocol_version,description,rationale,impact_assessment,recorded_by,approved_by,created_at)
                VALUES(?,?,?,?,?,?,?,?)""",
                (project_id, protocol_version, description.strip(), rationale.strip(),
                 impact_assessment.strip(), recorded_by.strip(), approved_by.strip(), created_at),
            )
            deviation_id = cursor.lastrowid
            _append_event(db, created_at, "protocol.deviation_recorded", project_id, {"deviation_id": deviation_id, "protocol_version": protocol_version})
    finally:
        db.close()
    return {"deviation_id": deviation_id, "project_id": project_id, "protocol_version": protocol_version, "created_at": created_at}


def update_project_status(workspace: Path, project_id: str, status: str) -> dict[str, Any]:
    if status not in PROJECT_STATUSES:
        raise ValueError("Unsupported project status.")
    updated_at = _now()
    db = _connect(workspace)
    try:
        with db:
            if not db.execute("SELECT 1 FROM projects WHERE project_id=?", (project_id,)).fetchone():
                raise ValueError("Project not found.")
            db.execute("UPDATE projects SET status=?,updated_at=? WHERE project_id=?", (status, updated_at, project_id))
            _append_event(db, updated_at, "project.status_changed", project_id, {"status": status})
    finally:
        db.close()
    return {"project_id": project_id, "status": status, "updated_at": updated_at}


def list_projects(workspace: Path) -> list[dict[str, Any]]:
    db = _connect(workspace)
    try:
        rows = db.execute(
            """SELECT p.*,
            (SELECT MAX(version_no) FROM protocol_versions v WHERE v.project_id=p.project_id) AS latest_protocol_version,
            (SELECT COUNT(*) FROM project_resources r WHERE r.project_id=p.project_id) AS linked_resource_count,
            (SELECT COUNT(*) FROM project_milestones m WHERE m.project_id=p.project_id) AS milestone_count,
            (SELECT COUNT(*) FROM project_deviations d WHERE d.project_id=p.project_id) AS deviation_count
            FROM projects p ORDER BY p.updated_at DESC,p.project_id"""
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        db.close()


def get_project(workspace: Path, project_id: str) -> dict[str, Any]:
    db = _connect(workspace)
    try:
        project = db.execute("SELECT * FROM projects WHERE project_id=?", (project_id,)).fetchone()
        if project is None:
            raise ValueError("Project not found.")
        protocols = db.execute(
            "SELECT * FROM protocol_versions WHERE project_id=? ORDER BY version_no",
            (project_id,),
        ).fetchall()
        resources = db.execute(
            "SELECT * FROM project_resources WHERE project_id=? ORDER BY linked_at",
            (project_id,),
        ).fetchall()
        milestones = db.execute(
            "SELECT * FROM project_milestones WHERE project_id=? ORDER BY due_date,milestone_id",
            (project_id,),
        ).fetchall()
        deviations = db.execute(
            "SELECT * FROM project_deviations WHERE project_id=? ORDER BY deviation_id",
            (project_id,),
        ).fetchall()
        events = db.execute(
            "SELECT * FROM project_events WHERE project_id=? ORDER BY sequence",
            (project_id,),
        ).fetchall()
        return {
            "project": dict(project),
            "protocol_versions": [
                {
                    **dict(row),
                    "protocol": json.loads(row["protocol_json"]),
                    "integrity_status": (
                        "match" if hashlib.sha256(row["protocol_json"].encode("utf-8")).hexdigest()
                        == row["protocol_sha256"] else "mismatch"
                    ),
                }
                for row in protocols
            ],
            "resources": [dict(row) for row in resources],
            "milestones": [dict(row) for row in milestones],
            "deviations": [dict(row) for row in deviations],
            "events": [dict(row) for row in events],
        }
    finally:
        db.close()


def verify_project_event_chain(workspace: Path) -> dict[str, Any]:
    db = _connect(workspace)
    try:
        rows = db.execute("SELECT * FROM project_events ORDER BY sequence").fetchall()
        previous = GENESIS_HASH
        errors: list[dict[str, Any]] = []
        for expected, row in enumerate(rows, start=1):
            event = {
                "sequence": row["sequence"], "occurred_at": row["occurred_at"],
                "event_type": row["event_type"], "project_id": row["project_id"],
                "details_json": row["details_json"], "previous_hash": row["previous_hash"],
            }
            if row["sequence"] != expected:
                errors.append({"sequence": row["sequence"], "issue": "sequence_gap"})
            if row["previous_hash"] != previous:
                errors.append({"sequence": row["sequence"], "issue": "previous_hash_mismatch"})
            digest = _hash_event(event)
            if row["event_hash"] != digest:
                errors.append({"sequence": row["sequence"], "issue": "event_hash_mismatch"})
            previous = row["event_hash"]
        return {"valid": not errors, "event_count": len(rows), "head_hash": previous, "errors": errors}
    finally:
        db.close()
