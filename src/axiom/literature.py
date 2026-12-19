from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

RIS_TAG = re.compile(r"^([A-Z0-9]{2})\s+-\s?(.*)$")
DOI_PREFIX = re.compile(r"^https?://(?:dx\.)?doi\.org/", re.IGNORECASE)
SAFE_REFERENCE_ID = re.compile(r"^[0-9a-f]{32}$")
EXTRACTION_FIELDS = {
    "study_design", "setting", "population", "sample_size", "pathogen",
    "antimicrobial", "outcome", "key_findings", "limitations", "notes",
}


def _now() -> str:
    return datetime.now(UTC).isoformat()



BUILTIN_ASSESSMENT_INSTRUMENTS = [
    {
        "instrument_id": "ROB2",
        "name": "Cochrane Risk of Bias 2",
        "version": "2019",
        "domains": [
            {"domain_id": "D1", "label": "Bias arising from the randomization process"},
            {"domain_id": "D2", "label": "Bias due to deviations from intended interventions"},
            {"domain_id": "D3", "label": "Bias due to missing outcome data"},
            {"domain_id": "D4", "label": "Bias in measurement of the outcome"},
            {"domain_id": "D5", "label": "Bias in selection of the reported result"},
        ],
        "judgement_scale": ["low", "some_concerns", "high", "no_information"],
    },
    {
        "instrument_id": "ROBINS_I",
        "name": "ROBINS-I",
        "version": "2016",
        "domains": [
            {"domain_id": "D1", "label": "Bias due to confounding"},
            {"domain_id": "D2", "label": "Bias in selection of participants into the study"},
            {"domain_id": "D3", "label": "Bias in classification of interventions"},
            {"domain_id": "D4", "label": "Bias due to deviations from intended interventions"},
            {"domain_id": "D5", "label": "Bias due to missing data"},
            {"domain_id": "D6", "label": "Bias in measurement of outcomes"},
            {"domain_id": "D7", "label": "Bias in selection of the reported result"},
        ],
        "judgement_scale": ["low", "moderate", "serious", "critical", "no_information"],
    },
]

def _connect(workspace: Path) -> sqlite3.Connection:
    root = workspace.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / "literature.sqlite3")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA journal_mode = WAL")
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS literature_references (
            reference_id TEXT PRIMARY KEY,
            dedup_key TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            authors_json TEXT NOT NULL,
            publication_year TEXT NOT NULL,
            journal TEXT NOT NULL,
            doi TEXT,
            abstract TEXT NOT NULL,
            url TEXT NOT NULL,
            keywords_json TEXT NOT NULL,
            record_type TEXT NOT NULL,
            raw_record TEXT NOT NULL,
            imported_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS import_batches (
            batch_id TEXT PRIMARY KEY,
            source_name TEXT NOT NULL,
            source_sha256 TEXT NOT NULL,
            imported_at TEXT NOT NULL,
            record_count INTEGER NOT NULL,
            inserted_count INTEGER NOT NULL,
            duplicate_count INTEGER NOT NULL,
            invalid_count INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS import_batch_items (
            batch_id TEXT NOT NULL REFERENCES import_batches(batch_id),
            source_index INTEGER NOT NULL,
            reference_id TEXT REFERENCES literature_references(reference_id),
            outcome TEXT NOT NULL CHECK(outcome IN ('inserted','duplicate','invalid')),
            detail TEXT NOT NULL,
            PRIMARY KEY(batch_id, source_index)
        );
        CREATE TABLE IF NOT EXISTS screening_decisions (
            decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
            reference_id TEXT NOT NULL REFERENCES literature_references(reference_id),
            stage TEXT NOT NULL CHECK(stage IN ('title_abstract','full_text')),
            decision TEXT NOT NULL CHECK(decision IN ('include','exclude','maybe')),
            reason TEXT NOT NULL,
            reviewer TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS evidence_extractions (
            extraction_id INTEGER PRIMARY KEY AUTOINCREMENT,
            reference_id TEXT NOT NULL REFERENCES literature_references(reference_id),
            study_design TEXT NOT NULL,
            setting TEXT NOT NULL,
            population TEXT NOT NULL,
            sample_size TEXT NOT NULL,
            pathogen TEXT NOT NULL,
            antimicrobial TEXT NOT NULL,
            outcome TEXT NOT NULL,
            key_findings TEXT NOT NULL,
            limitations TEXT NOT NULL,
            notes TEXT NOT NULL,
            evidence_location TEXT NOT NULL,
            verbatim_excerpt TEXT NOT NULL,
            extractor TEXT NOT NULL,
            verification_status TEXT NOT NULL CHECK(verification_status IN ('draft','verified')),
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS literature_searches (
            search_id TEXT PRIMARY KEY,
            database_name TEXT NOT NULL,
            query_text TEXT NOT NULL,
            search_date TEXT NOT NULL,
            retrieved_count INTEGER NOT NULL,
            searched_by TEXT NOT NULL,
            export_file_name TEXT NOT NULL,
            export_sha256 TEXT NOT NULL,
            notes TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS screening_consensus (
            consensus_id INTEGER PRIMARY KEY AUTOINCREMENT,
            reference_id TEXT NOT NULL REFERENCES literature_references(reference_id),
            stage TEXT NOT NULL CHECK(stage IN ('title_abstract','full_text')),
            decision TEXT NOT NULL CHECK(decision IN ('include','exclude','maybe')),
            reason TEXT NOT NULL,
            adjudicator TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS assessment_instruments (
            instrument_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            version TEXT NOT NULL,
            domains_json TEXT NOT NULL,
            judgement_scale_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS risk_of_bias_judgements (
            judgement_id INTEGER PRIMARY KEY AUTOINCREMENT,
            reference_id TEXT NOT NULL REFERENCES literature_references(reference_id),
            instrument_id TEXT NOT NULL REFERENCES assessment_instruments(instrument_id),
            domain_id TEXT NOT NULL,
            reviewer TEXT NOT NULL,
            judgement TEXT NOT NULL,
            rationale TEXT NOT NULL,
            support_text TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS risk_of_bias_consensus (
            consensus_id INTEGER PRIMARY KEY AUTOINCREMENT,
            reference_id TEXT NOT NULL REFERENCES literature_references(reference_id),
            instrument_id TEXT NOT NULL REFERENCES assessment_instruments(instrument_id),
            domain_id TEXT NOT NULL,
            judgement TEXT NOT NULL,
            rationale TEXT NOT NULL,
            adjudicator TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_literature_references_doi ON literature_references(doi);
        CREATE INDEX IF NOT EXISTS idx_screening_reference ON screening_decisions(reference_id, stage, decision_id);
        CREATE INDEX IF NOT EXISTS idx_extractions_reference ON evidence_extractions(reference_id, extraction_id);
        """
    )

    for instrument in BUILTIN_ASSESSMENT_INSTRUMENTS:
        db.execute(
            """INSERT OR IGNORE INTO assessment_instruments
            (instrument_id,name,version,domains_json,judgement_scale_json)
            VALUES(?,?,?,?,?)""",
            (
                instrument["instrument_id"], instrument["name"], instrument["version"],
                json.dumps(instrument["domains"], sort_keys=True),
                json.dumps(instrument["judgement_scale"], sort_keys=True),
            ),
        )
    db.commit()
    return db


def _values(record: dict[str, list[str]], tag: str) -> list[str]:
    return [value.strip() for value in record.get(tag, []) if value.strip()]


def parse_ris(text: str) -> list[dict[str, Any]]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("RIS content must be a non-empty text document.")
    records: list[dict[str, Any]] = []
    current: dict[str, list[str]] | None = None
    raw_lines: list[str] = []
    last_tag: str | None = None

    def finish() -> None:
        nonlocal current, raw_lines
        if current is None:
            return
        titles = _values(current, "TI") or _values(current, "T1")
        authors = _values(current, "AU") or _values(current, "A1")
        year_values = _values(current, "PY") or _values(current, "Y1")
        year_match = re.search(r"(?:19|20)\d{2}", " ".join(year_values))
        dois = _values(current, "DO") or _values(current, "M3")
        doi = DOI_PREFIX.sub("", dois[0]).strip().rstrip(" .;,") if dois else ""
        records.append({
            "title": " ".join(titles).strip(),
            "authors": authors,
            "year": year_match.group(0) if year_match else "",
            "journal": " ".join(_values(current, "JO") or _values(current, "JF") or _values(current, "T2")),
            "doi": doi,
            "abstract": " ".join(_values(current, "AB") or _values(current, "N2")),
            "url": " ".join(_values(current, "UR")),
            "keywords": _values(current, "KW"),
            "record_type": " ".join(_values(current, "TY")) or "GEN",
            "raw_record": "\n".join(raw_lines),
        })
        current = None
        raw_lines = []

    for raw_line in text.lstrip("\ufeff").splitlines():
        line = raw_line.rstrip()
        match = RIS_TAG.match(line)
        if match:
            tag, value = match.groups()
            if tag == "TY":
                if current is not None:
                    finish()
                current = {}
                raw_lines = []
            if current is None:
                continue
            current.setdefault(tag, []).append(value.strip())
            raw_lines.append(line)
            last_tag = tag
        elif current is not None and line.strip():
            continuation = line.strip()
            if last_tag and current.get(last_tag):
                current[last_tag][-1] += " " + continuation
            raw_lines.append(line)
        elif current is not None:
            raw_lines.append(line)
        if match and match.group(1) == "ER":
            finish()
            last_tag = None
    if current is not None:
        finish()
    return records


def _normalize_doi(value: str) -> str:
    return DOI_PREFIX.sub("", value.strip()).lower().rstrip(" .;,") if value else ""


def _dedup_key(record: dict[str, Any]) -> str:
    doi = _normalize_doi(record["doi"])
    if doi:
        return "doi:" + doi
    title = re.sub(r"[^a-z0-9]+", " ", record["title"].lower()).strip()
    first_author = re.sub(r"[^a-z0-9]+", " ", (record["authors"] or [""])[0].lower()).strip()
    return f"title:{title}|year:{record['year']}|author:{first_author}"


def import_ris(workspace: Path, text: str, source_name: str = "literature.ris") -> dict[str, Any]:
    encoded = text.encode("utf-8")
    if len(encoded) > 25 * 1024 * 1024:
        raise ValueError("RIS import exceeds the 25 MiB limit.")
    records = parse_ris(text)
    imported_at = _now()
    source_hash = hashlib.sha256(encoded).hexdigest()
    batch_id = hashlib.sha256(f"{source_hash}|{imported_at}".encode()).hexdigest()[:24]
    inserted = duplicates = invalid = 0
    db = _connect(workspace)
    try:
        with db:
            db.execute(
                """INSERT INTO import_batches
                (batch_id,source_name,source_sha256,imported_at,record_count,inserted_count,duplicate_count,invalid_count)
                VALUES(?,?,?,?,?,?,?,?)""",
                (batch_id, Path(source_name).name, source_hash, imported_at, len(records), 0, 0, 0),
            )
            for index, record in enumerate(records, start=1):
                title = record["title"].strip()
                if not title:
                    invalid += 1
                    db.execute(
                        "INSERT INTO import_batch_items VALUES(?,?,?,?,?)",
                        (batch_id, index, None, "invalid", "Missing title."),
                    )
                    continue
                key = _dedup_key(record)
                existing = db.execute(
                    "SELECT reference_id FROM literature_references WHERE dedup_key=?", (key,)
                ).fetchone()
                if existing:
                    duplicates += 1
                    db.execute(
                        "INSERT INTO import_batch_items VALUES(?,?,?,?,?)",
                        (batch_id, index, existing["reference_id"], "duplicate", "Matched existing DOI or title/year/first-author key."),
                    )
                    continue
                reference_id = hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]
                db.execute(
                    """INSERT INTO literature_references
                    (reference_id,dedup_key,title,authors_json,publication_year,journal,doi,abstract,url,
                     keywords_json,record_type,raw_record,imported_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        reference_id, key, title, json.dumps(record["authors"], ensure_ascii=False),
                        record["year"], record["journal"], _normalize_doi(record["doi"]) or None,
                        record["abstract"], record["url"], json.dumps(record["keywords"], ensure_ascii=False),
                        record["record_type"], record["raw_record"], imported_at,
                    ),
                )
                inserted += 1
                db.execute(
                    "INSERT INTO import_batch_items VALUES(?,?,?,?,?)",
                    (batch_id, index, reference_id, "inserted", "New reference registered."),
                )
            db.execute(
                """UPDATE import_batches SET inserted_count=?,duplicate_count=?,invalid_count=?
                WHERE batch_id=?""",
                (inserted, duplicates, invalid, batch_id),
            )
    finally:
        db.close()
    return {
        "batch_id": batch_id, "source_name": Path(source_name).name,
        "source_sha256": source_hash, "record_count": len(records),
        "inserted": inserted, "duplicates": duplicates, "invalid": invalid,
    }


def _effective_screening_decision(
    db: sqlite3.Connection, reference_id: str, stage: str,
) -> str | None:
    consensus = db.execute(
        """SELECT decision,created_at FROM screening_consensus
        WHERE reference_id=? AND stage=? ORDER BY consensus_id DESC LIMIT 1""",
        (reference_id, stage),
    ).fetchone()
    latest_decision = db.execute(
        "SELECT MAX(created_at) FROM screening_decisions WHERE reference_id=? AND stage=?",
        (reference_id, stage),
    ).fetchone()[0]
    if consensus and (latest_decision is None or consensus["created_at"] >= latest_decision):
        return consensus["decision"]
    rows = db.execute(
        """SELECT reviewer,decision FROM screening_decisions
        WHERE reference_id=? AND stage=? ORDER BY decision_id DESC""",
        (reference_id, stage),
    ).fetchall()
    latest_by_reviewer: dict[str, str] = {}
    for row in rows:
        latest_by_reviewer.setdefault(row["reviewer"].strip().casefold(), row["decision"])
    decisions = set(latest_by_reviewer.values())
    if not decisions:
        return None
    return next(iter(decisions)) if len(decisions) == 1 else "conflict"


def list_references(workspace: Path, limit: int = 500) -> list[dict[str, Any]]:
    if not 1 <= limit <= 2000:
        raise ValueError("Reference list limit must be between 1 and 2000.")
    db = _connect(workspace)
    try:
        rows = db.execute(
            """SELECT r.* FROM literature_references r
            ORDER BY r.imported_at DESC, r.title LIMIT ?""",
            (limit,),
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["authors"] = json.loads(item.pop("authors_json"))
            item["keywords"] = json.loads(item.pop("keywords_json"))
            item["title_abstract_decision"] = _effective_screening_decision(
                db, item["reference_id"], "title_abstract"
            )
            item["full_text_decision"] = _effective_screening_decision(
                db, item["reference_id"], "full_text"
            )
            item.pop("raw_record", None)
            item.pop("dedup_key", None)
            result.append(item)
        return result
    finally:
        db.close()


def record_screening_decision(
    workspace: Path, reference_id: str, stage: str, decision: str,
    reason: str, reviewer: str,
) -> dict[str, Any]:
    if not isinstance(reference_id, str) or not SAFE_REFERENCE_ID.fullmatch(reference_id):
        raise ValueError("Reference ID must be a 32-character lowercase hexadecimal identifier.")
    if stage not in {"title_abstract", "full_text"}:
        raise ValueError("Screening stage must be title_abstract or full_text.")
    if decision not in {"include", "exclude", "maybe"}:
        raise ValueError("Screening decision must be include, exclude or maybe.")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("Reviewer identity is required for screening traceability.")
    if decision == "exclude" and (not isinstance(reason, str) or not reason.strip()):
        raise ValueError("An exclusion reason is required.")
    reason = reason.strip() if isinstance(reason, str) else ""
    created_at = _now()
    db = _connect(workspace)
    try:
        with db:
            if not db.execute("SELECT 1 FROM literature_references WHERE reference_id=?", (reference_id,)).fetchone():
                raise ValueError("Reference not found.")
            cursor = db.execute(
                """INSERT INTO screening_decisions
                (reference_id,stage,decision,reason,reviewer,created_at) VALUES(?,?,?,?,?,?)""",
                (reference_id, stage, decision, reason, reviewer.strip(), created_at),
            )
            decision_id = cursor.lastrowid
    finally:
        db.close()
    return {
        "decision_id": decision_id, "reference_id": reference_id, "stage": stage,
        "decision": decision, "reason": reason, "reviewer": reviewer.strip(),
        "created_at": created_at,
    }


def record_literature_search(
    workspace: Path, database_name: str, query_text: str, search_date: str,
    retrieved_count: int, searched_by: str, export_file_name: str = "",
    export_sha256: str = "", notes: str = "",
) -> dict[str, Any]:
    for field, value in (("database", database_name), ("query", query_text), ("searched_by", searched_by)):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Search {field} is required.")
    try:
        datetime.strptime(search_date, "%Y-%m-%d")
    except (TypeError, ValueError) as exc:
        raise ValueError("Search date must use YYYY-MM-DD.") from exc
    if isinstance(retrieved_count, bool) or not isinstance(retrieved_count, int) or retrieved_count < 0:
        raise ValueError("Retrieved record count must be a non-negative integer.")
    if not isinstance(export_file_name, str) or not isinstance(export_sha256, str):
        raise TypeError("Search export metadata must be text.")
    if export_sha256 and not re.fullmatch(r"[0-9a-f]{64}", export_sha256):
        raise ValueError("Search export SHA-256 must contain 64 lowercase hexadecimal characters.")
    if not isinstance(notes, str):
        raise TypeError("Search notes must be text.")
    created_at = _now()
    search_id = hashlib.sha256(
        f"{database_name}|{query_text}|{search_date}|{created_at}".encode()
    ).hexdigest()[:24]
    db = _connect(workspace)
    try:
        with db:
            db.execute(
                """INSERT INTO literature_searches
                (search_id,database_name,query_text,search_date,retrieved_count,searched_by,
                 export_file_name,export_sha256,notes,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    search_id, database_name.strip(), query_text.strip(), search_date,
                    retrieved_count, searched_by.strip(), Path(export_file_name).name,
                    export_sha256, notes.strip(), created_at,
                ),
            )
    finally:
        db.close()
    return {
        "search_id": search_id, "database_name": database_name.strip(),
        "search_date": search_date, "retrieved_count": retrieved_count,
        "export_sha256": export_sha256, "created_at": created_at,
    }


def list_literature_searches(workspace: Path) -> list[dict[str, Any]]:
    db = _connect(workspace)
    try:
        return [
            dict(row) for row in db.execute(
                "SELECT * FROM literature_searches ORDER BY search_date DESC,created_at DESC"
            ).fetchall()
        ]
    finally:
        db.close()


def screening_conflicts(workspace: Path) -> list[dict[str, Any]]:
    db = _connect(workspace)
    try:
        rows = db.execute(
            """SELECT reference_id,stage,reviewer,decision,reason,decision_id,created_at
            FROM screening_decisions ORDER BY decision_id DESC"""
        ).fetchall()
        latest: dict[tuple[str, str, str], dict[str, Any]] = {}
        for row in rows:
            key = (row["reference_id"], row["stage"], row["reviewer"].strip().casefold())
            latest.setdefault(key, dict(row))
        grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for (reference_id, stage, _), decision in latest.items():
            grouped.setdefault((reference_id, stage), []).append(decision)
        conflicts = []
        for (reference_id, stage), decisions in grouped.items():
            if len({item["decision"] for item in decisions}) < 2:
                continue
            consensus = db.execute(
                """SELECT decision,reason,adjudicator,created_at FROM screening_consensus
                WHERE reference_id=? AND stage=? ORDER BY consensus_id DESC LIMIT 1""",
                (reference_id, stage),
            ).fetchone()
            latest_decision = max(item["created_at"] for item in decisions)
            reference = db.execute(
                "SELECT title,doi FROM literature_references WHERE reference_id=?",
                (reference_id,),
            ).fetchone()
            conflicts.append({
                "reference_id": reference_id,
                "title": reference["title"] if reference else "",
                "doi": reference["doi"] if reference else None,
                "stage": stage,
                "reviewer_decisions": [
                    {
                        "reviewer": item["reviewer"], "decision": item["decision"],
                        "reason": item["reason"], "decision_id": item["decision_id"],
                    }
                    for item in sorted(decisions, key=lambda item: item["reviewer"].lower())
                ],
                "consensus": dict(consensus) if consensus else None,
                "resolved": bool(consensus and consensus["created_at"] >= latest_decision),
            })
        return sorted(conflicts, key=lambda item: (item["stage"], item["title"].lower()))
    finally:
        db.close()



def screening_work_queue(workspace: Path, limit: int = 500) -> list[dict[str, Any]]:
    """Build a stage-by-stage queue from current reviewer decisions and adjudications."""
    if not 1 <= limit <= 2000:
        raise ValueError("Screening queue limit must be between 1 and 2000.")
    db = _connect(workspace)
    try:
        references = db.execute(
            """SELECT reference_id,title,doi,publication_year
            FROM literature_references ORDER BY imported_at,title LIMIT ?""",
            (limit,),
        ).fetchall()
        rows = db.execute(
            """SELECT reference_id,stage,reviewer,decision,reason,decision_id,created_at
            FROM screening_decisions ORDER BY decision_id DESC"""
        ).fetchall()
        latest: dict[tuple[str, str, str], dict[str, Any]] = {}
        for row in rows:
            key = (row["reference_id"], row["stage"], row["reviewer"].strip().casefold())
            latest.setdefault(key, dict(row))
        by_reference_stage: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for (reference_id, stage, _), decision in latest.items():
            by_reference_stage.setdefault((reference_id, stage), []).append(decision)
        result = []
        for reference in references:
            for stage in ("title_abstract", "full_text"):
                decisions = by_reference_stage.get((reference["reference_id"], stage), [])
                distinct = {item["decision"] for item in decisions}
                consensus = db.execute(
                    """SELECT decision,reason,adjudicator,created_at FROM screening_consensus
                    WHERE reference_id=? AND stage=? ORDER BY consensus_id DESC LIMIT 1""",
                    (reference["reference_id"], stage),
                ).fetchone()
                latest_decision = max((item["created_at"] for item in decisions), default="")
                resolved = bool(
                    consensus and len(distinct) > 1
                    and consensus["created_at"] >= latest_decision
                )
                if resolved:
                    status = "adjudicated"
                elif not decisions:
                    status = "pending"
                elif len(decisions) == 1:
                    status = "awaiting_second_review"
                elif len(distinct) == 1:
                    status = "consensus_" + next(iter(distinct))
                else:
                    status = "conflict"
                result.append({
                    "reference_id": reference["reference_id"],
                    "title": reference["title"],
                    "doi": reference["doi"],
                    "publication_year": reference["publication_year"],
                    "stage": stage,
                    "reviewer_decisions": [
                        {
                            "reviewer": item["reviewer"],
                            "decision": item["decision"],
                            "reason": item["reason"],
                            "decision_id": item["decision_id"],
                        }
                        for item in sorted(decisions, key=lambda item: item["reviewer"].casefold())
                    ],
                    "consensus": dict(consensus) if consensus else None,
                    "status": status,
                })
        return result
    finally:
        db.close()


def record_screening_consensus(
    workspace: Path, reference_id: str, stage: str, decision: str,
    reason: str, adjudicator: str,
) -> dict[str, Any]:
    if not isinstance(reference_id, str) or not SAFE_REFERENCE_ID.fullmatch(reference_id):
        raise ValueError("Reference ID must be a 32-character lowercase hexadecimal identifier.")
    if stage not in {"title_abstract", "full_text"}:
        raise ValueError("Screening stage must be title_abstract or full_text.")
    if decision not in {"include", "exclude", "maybe"}:
        raise ValueError("Consensus decision must be include, exclude or maybe.")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("Consensus rationale is required.")
    if not isinstance(adjudicator, str) or not adjudicator.strip():
        raise ValueError("Adjudicator identity is required.")
    created_at = _now()
    db = _connect(workspace)
    try:
        with db:
            if not db.execute(
                "SELECT 1 FROM literature_references WHERE reference_id=?", (reference_id,)
            ).fetchone():
                raise ValueError("Reference not found.")
            latest: dict[str, str] = {}
            rows = db.execute(
                """SELECT reviewer,decision FROM screening_decisions
                WHERE reference_id=? AND stage=? ORDER BY decision_id DESC""",
                (reference_id, stage),
            ).fetchall()
            for row in rows:
                latest.setdefault(row["reviewer"].strip().casefold(), row["decision"])
            if len(latest) < 2:
                raise ValueError("At least two distinct reviewers are required before adjudication.")
            if len(set(latest.values())) < 2:
                raise ValueError("Consensus is only required when current reviewer decisions conflict.")
            if adjudicator.strip().casefold() in latest:
                raise ValueError("Adjudicator must be independent of the screening reviewers.")
            cursor = db.execute(
                """INSERT INTO screening_consensus
                (reference_id,stage,decision,reason,adjudicator,created_at)
                VALUES(?,?,?,?,?,?)""",
                (reference_id, stage, decision, reason.strip(), adjudicator.strip(), created_at),
            )
            consensus_id = cursor.lastrowid
    finally:
        db.close()
    return {
        "consensus_id": consensus_id, "reference_id": reference_id, "stage": stage,
        "decision": decision, "reason": reason.strip(), "adjudicator": adjudicator.strip(),
        "created_at": created_at,
    }


def prisma_flow_counts(workspace: Path) -> dict[str, int]:
    db = _connect(workspace)
    try:
        identified = db.execute("SELECT COUNT(*) FROM import_batch_items").fetchone()[0]
        duplicates = db.execute(
            "SELECT COUNT(*) FROM import_batch_items WHERE outcome='duplicate'"
        ).fetchone()[0]
        invalid = db.execute(
            "SELECT COUNT(*) FROM import_batch_items WHERE outcome='invalid'"
        ).fetchone()[0]
        reference_ids = [
            row["reference_id"] for row in db.execute(
                "SELECT reference_id FROM literature_references"
            ).fetchall()
        ]
        title_decisions = {
            reference_id: _effective_screening_decision(db, reference_id, "title_abstract")
            for reference_id in reference_ids
        }
        full_decisions = {
            reference_id: _effective_screening_decision(db, reference_id, "full_text")
            for reference_id in reference_ids
        }
        title_screened = sum(value in {"include", "exclude", "maybe"} for value in title_decisions.values())
        title_excluded = sum(value == "exclude" for value in title_decisions.values())
        title_conflicts = sum(value == "conflict" for value in title_decisions.values())
        reports_sought = sum(value in {"include", "maybe"} for value in title_decisions.values())
        full_assessed = sum(value in {"include", "exclude", "maybe"} for value in full_decisions.values())
        full_excluded = sum(value == "exclude" for value in full_decisions.values())
        full_conflicts = sum(value == "conflict" for value in full_decisions.values())
        included = sum(value == "include" for value in full_decisions.values())
        return {
            "records_identified": identified,
            "duplicates_removed": duplicates,
            "invalid_records_before_screening": invalid,
            "unique_references_registered": len(reference_ids),
            "records_awaiting_title_abstract_screening": max(0, len(reference_ids) - title_screened - title_conflicts),
            "records_screened_title_abstract": title_screened,
            "records_excluded_title_abstract": title_excluded,
            "title_abstract_conflicts_unresolved": title_conflicts,
            "reports_sought_for_retrieval": reports_sought,
            "full_text_reports_not_yet_assessed": max(0, reports_sought - full_assessed - full_conflicts),
            "full_text_reports_assessed": full_assessed,
            "full_text_reports_excluded": full_excluded,
            "full_text_conflicts_unresolved": full_conflicts,
            "studies_included": included,
        }
    finally:
        db.close()


def list_assessment_instruments(workspace: Path) -> list[dict[str, Any]]:
    db = _connect(workspace)
    try:
        return [
            {
                **dict(row),
                "domains": json.loads(row["domains_json"]),
                "judgement_scale": json.loads(row["judgement_scale_json"]),
            }
            for row in db.execute(
                "SELECT * FROM assessment_instruments ORDER BY instrument_id"
            ).fetchall()
        ]
    finally:
        db.close()


def _assessment_instrument(db: sqlite3.Connection, instrument_id: str) -> dict[str, Any]:
    row = db.execute(
        "SELECT * FROM assessment_instruments WHERE instrument_id=?", (instrument_id,)
    ).fetchone()
    if row is None:
        raise ValueError("Unknown risk-of-bias assessment instrument.")
    return {
        **dict(row),
        "domains": json.loads(row["domains_json"]),
        "judgement_scale": json.loads(row["judgement_scale_json"]),
    }


def _latest_risk_of_bias_judgements(
    db: sqlite3.Connection, reference_id: str, instrument_id: str, domain_id: str,
) -> dict[str, dict[str, Any]]:
    rows = db.execute(
        """SELECT reviewer,judgement,rationale,support_text,created_at,judgement_id
        FROM risk_of_bias_judgements
        WHERE reference_id=? AND instrument_id=? AND domain_id=?
        ORDER BY judgement_id DESC""",
        (reference_id, instrument_id, domain_id),
    ).fetchall()
    latest: dict[str, dict[str, Any]] = {}
    for row in rows:
        latest.setdefault(row["reviewer"], dict(row))
    return latest


def _effective_risk_of_bias_judgement(
    db: sqlite3.Connection, reference_id: str, instrument_id: str, domain_id: str,
) -> tuple[str | None, bool, dict[str, Any] | None, dict[str, dict[str, Any]]]:
    latest = _latest_risk_of_bias_judgements(db, reference_id, instrument_id, domain_id)
    consensus_row = db.execute(
        """SELECT judgement,rationale,adjudicator,created_at FROM risk_of_bias_consensus
        WHERE reference_id=? AND instrument_id=? AND domain_id=?
        ORDER BY consensus_id DESC LIMIT 1""",
        (reference_id, instrument_id, domain_id),
    ).fetchone()
    latest_time = max((item["created_at"] for item in latest.values()), default=None)
    consensus = dict(consensus_row) if consensus_row else None
    if consensus and (latest_time is None or consensus["created_at"] >= latest_time):
        return consensus["judgement"], False, consensus, latest
    values = {item["judgement"] for item in latest.values()}
    if not values:
        return None, False, consensus, latest
    if len(values) > 1:
        return "conflict", True, consensus, latest
    return next(iter(values)), False, consensus, latest


def record_risk_of_bias_judgement(
    workspace: Path, reference_id: str, instrument_id: str, domain_id: str,
    reviewer: str, judgement: str, rationale: str, support_text: str = "",
) -> dict[str, Any]:
    if not isinstance(reference_id, str) or not SAFE_REFERENCE_ID.fullmatch(reference_id):
        raise ValueError("Reference ID must be a 32-character lowercase hexadecimal identifier.")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("Reviewer identity is required.")
    if not isinstance(rationale, str) or not rationale.strip():
        raise ValueError("Risk-of-bias rationale is required.")
    if not isinstance(support_text, str):
        raise TypeError("Supporting text must be text.")
    created_at = _now()
    db = _connect(workspace)
    try:
        with db:
            if not db.execute(
                "SELECT 1 FROM literature_references WHERE reference_id=?", (reference_id,)
            ).fetchone():
                raise ValueError("Reference not found.")
            instrument = _assessment_instrument(db, instrument_id)
            domain_ids = {item["domain_id"] for item in instrument["domains"]}
            if domain_id not in domain_ids:
                raise ValueError("Unknown domain for the selected assessment instrument.")
            if judgement not in instrument["judgement_scale"]:
                raise ValueError("Judgement is not part of the selected instrument's scale.")
            cursor = db.execute(
                """INSERT INTO risk_of_bias_judgements
                (reference_id,instrument_id,domain_id,reviewer,judgement,rationale,support_text,created_at)
                VALUES(?,?,?,?,?,?,?,?)""",
                (
                    reference_id, instrument_id, domain_id, reviewer.strip(), judgement,
                    rationale.strip(), support_text.strip(), created_at,
                ),
            )
            judgement_id = cursor.lastrowid
    finally:
        db.close()
    return {
        "judgement_id": judgement_id, "reference_id": reference_id,
        "instrument_id": instrument_id, "domain_id": domain_id,
        "reviewer": reviewer.strip(), "judgement": judgement, "created_at": created_at,
    }


def risk_of_bias_conflicts(workspace: Path) -> list[dict[str, Any]]:
    db = _connect(workspace)
    try:
        keys = db.execute(
            """SELECT DISTINCT reference_id,instrument_id,domain_id
            FROM risk_of_bias_judgements ORDER BY reference_id,instrument_id,domain_id"""
        ).fetchall()
        conflicts = []
        for key in keys:
            effective, unresolved, consensus, latest = _effective_risk_of_bias_judgement(
                db, key["reference_id"], key["instrument_id"], key["domain_id"]
            )
            if len({item["judgement"] for item in latest.values()}) < 2:
                continue
            reference = db.execute(
                "SELECT title FROM literature_references WHERE reference_id=?",
                (key["reference_id"],),
            ).fetchone()
            instrument = _assessment_instrument(db, key["instrument_id"])
            domain = next(
                item for item in instrument["domains"] if item["domain_id"] == key["domain_id"]
            )
            conflicts.append({
                "reference_id": key["reference_id"],
                "title": reference["title"] if reference else "",
                "instrument_id": key["instrument_id"],
                "instrument_name": instrument["name"],
                "domain_id": key["domain_id"],
                "domain_label": domain["label"],
                "reviewer_judgements": [
                    {
                        "reviewer": item["reviewer"],
                        "judgement": item["judgement"],
                        "rationale": item["rationale"],
                        "support_text": item["support_text"],
                    }
                    for item in sorted(latest.values(), key=lambda item: item["reviewer"].lower())
                ],
                "consensus": consensus,
                "effective_judgement": effective,
                "resolved": not unresolved,
            })
        return conflicts
    finally:
        db.close()


def record_risk_of_bias_consensus(
    workspace: Path, reference_id: str, instrument_id: str, domain_id: str,
    judgement: str, rationale: str, adjudicator: str,
) -> dict[str, Any]:
    if not isinstance(reference_id, str) or not SAFE_REFERENCE_ID.fullmatch(reference_id):
        raise ValueError("Reference ID must be a 32-character lowercase hexadecimal identifier.")
    if not isinstance(rationale, str) or not rationale.strip():
        raise ValueError("Adjudication rationale is required.")
    if not isinstance(adjudicator, str) or not adjudicator.strip():
        raise ValueError("Adjudicator identity is required.")
    created_at = _now()
    db = _connect(workspace)
    try:
        with db:
            if not db.execute(
                "SELECT 1 FROM literature_references WHERE reference_id=?", (reference_id,)
            ).fetchone():
                raise ValueError("Reference not found.")
            instrument = _assessment_instrument(db, instrument_id)
            if domain_id not in {item["domain_id"] for item in instrument["domains"]}:
                raise ValueError("Unknown domain for the selected assessment instrument.")
            if judgement not in instrument["judgement_scale"]:
                raise ValueError("Judgement is not part of the selected instrument's scale.")
            latest = _latest_risk_of_bias_judgements(db, reference_id, instrument_id, domain_id)
            if len({item["judgement"] for item in latest.values()}) < 2:
                raise ValueError("Consensus is only required when current reviewer judgements conflict.")
            cursor = db.execute(
                """INSERT INTO risk_of_bias_consensus
                (reference_id,instrument_id,domain_id,judgement,rationale,adjudicator,created_at)
                VALUES(?,?,?,?,?,?,?)""",
                (
                    reference_id, instrument_id, domain_id, judgement,
                    rationale.strip(), adjudicator.strip(), created_at,
                ),
            )
            consensus_id = cursor.lastrowid
    finally:
        db.close()
    return {
        "consensus_id": consensus_id, "reference_id": reference_id,
        "instrument_id": instrument_id, "domain_id": domain_id,
        "judgement": judgement, "adjudicator": adjudicator.strip(), "created_at": created_at,
    }


def risk_of_bias_assessments(
    workspace: Path, reference_id: str | None = None,
) -> list[dict[str, Any]]:
    db = _connect(workspace)
    try:
        params: tuple[Any, ...] = ()
        where = ""
        if reference_id is not None:
            where = "WHERE j.reference_id=?"
            params = (reference_id,)
        keys = db.execute(
            f"""SELECT DISTINCT j.reference_id,j.instrument_id,j.domain_id,r.title
            FROM risk_of_bias_judgements j
            LEFT JOIN literature_references r ON r.reference_id=j.reference_id
            {where}
            ORDER BY r.title,j.instrument_id,j.domain_id""",
            params,
        ).fetchall()
        assessments = []
        for key in keys:
            effective, unresolved, consensus, latest = _effective_risk_of_bias_judgement(
                db, key["reference_id"], key["instrument_id"], key["domain_id"]
            )
            instrument = _assessment_instrument(db, key["instrument_id"])
            domain = next(
                item for item in instrument["domains"] if item["domain_id"] == key["domain_id"]
            )
            assessments.append({
                "reference_id": key["reference_id"],
                "title": key["title"] or "",
                "instrument_id": key["instrument_id"],
                "instrument_name": instrument["name"],
                "instrument_version": instrument["version"],
                "domain_id": key["domain_id"],
                "domain_label": domain["label"],
                "reviewer_judgements": [
                    {
                        "reviewer": item["reviewer"], "judgement": item["judgement"],
                        "rationale": item["rationale"], "support_text": item["support_text"],
                        "created_at": item["created_at"],
                    }
                    for item in sorted(latest.values(), key=lambda item: item["reviewer"].lower())
                ],
                "consensus": consensus,
                "effective_judgement": effective,
                "unresolved_conflict": unresolved,
            })
        return assessments
    finally:
        db.close()


def record_evidence_extraction(
    workspace: Path, reference_id: str, fields: dict[str, Any],
    evidence_location: str, verbatim_excerpt: str, extractor: str,
    verification_status: str = "draft",
) -> dict[str, Any]:
    if not isinstance(reference_id, str) or not SAFE_REFERENCE_ID.fullmatch(reference_id):
        raise ValueError("Reference ID must be a 32-character lowercase hexadecimal identifier.")
    if not isinstance(fields, dict) or set(fields) - EXTRACTION_FIELDS:
        raise ValueError("Extraction contains unsupported fields.")
    if not isinstance(evidence_location, str) or not evidence_location.strip():
        raise ValueError("A source locator (page, table, figure or section) is required.")
    if not isinstance(verbatim_excerpt, str) or not verbatim_excerpt.strip() or len(verbatim_excerpt) > 5000:
        raise ValueError("A verbatim source excerpt of 1–5000 characters is required.")
    if not isinstance(extractor, str) or not extractor.strip():
        raise ValueError("Extractor identity is required.")
    if verification_status not in {"draft", "verified"}:
        raise ValueError("Verification status must be draft or verified.")
    if verification_status == "verified" and not evidence_location.strip():
        raise ValueError("Verified extraction requires a source locator.")
    values: dict[str, str] = {}
    for key in EXTRACTION_FIELDS:
        value = fields.get(key, "")
        if not isinstance(value, str):
            raise TypeError(f"Extraction field {key} must be text.")
        if len(value) > 10000:
            raise ValueError(f"Extraction field {key} exceeds 10,000 characters.")
        values[key] = value.strip()
    created_at = _now()
    db = _connect(workspace)
    try:
        with db:
            if not db.execute("SELECT 1 FROM literature_references WHERE reference_id=?", (reference_id,)).fetchone():
                raise ValueError("Reference not found.")
            cursor = db.execute(
                """INSERT INTO evidence_extractions
                (reference_id,study_design,setting,population,sample_size,pathogen,antimicrobial,
                 outcome,key_findings,limitations,notes,evidence_location,verbatim_excerpt,
                 extractor,verification_status,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    reference_id, values["study_design"], values["setting"], values["population"],
                    values["sample_size"], values["pathogen"], values["antimicrobial"],
                    values["outcome"], values["key_findings"], values["limitations"], values["notes"],
                    evidence_location.strip(), verbatim_excerpt.strip(), extractor.strip(),
                    verification_status, created_at,
                ),
            )
            extraction_id = cursor.lastrowid
    finally:
        db.close()
    return {
        "extraction_id": extraction_id, "reference_id": reference_id,
        "verification_status": verification_status, "evidence_location": evidence_location.strip(),
        "created_at": created_at,
    }


def list_extractions(workspace: Path, limit: int = 500) -> list[dict[str, Any]]:
    db = _connect(workspace)
    try:
        rows = db.execute(
            """SELECT e.*,r.title,r.doi FROM evidence_extractions e
            JOIN literature_references r USING(reference_id) ORDER BY e.extraction_id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        db.close()


def export_evidence_csv(workspace: Path) -> str:
    literature_references = list_references(workspace, limit=2000)
    db = _connect(workspace)
    try:
        latest: dict[str, dict[str, Any]] = {}
        for row in db.execute(
            """SELECT * FROM evidence_extractions ORDER BY extraction_id"""
        ).fetchall():
            latest[row["reference_id"]] = dict(row)
    finally:
        db.close()
    fields = [
        "reference_id", "title", "authors", "publication_year", "journal", "doi", "abstract",
        "title_abstract_decision", "full_text_decision", *sorted(EXTRACTION_FIELDS),
        "evidence_location", "verbatim_excerpt", "extractor", "verification_status",
    ]
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for reference in literature_references:
        row = dict(reference)
        row["authors"] = "; ".join(row.get("authors", []))
        row.update(latest.get(reference["reference_id"], {}))
        writer.writerow(row)
    return stream.getvalue()


def literature_summary(workspace: Path) -> dict[str, int]:
    db = _connect(workspace)
    try:
        literature_references = db.execute("SELECT COUNT(*) FROM literature_references").fetchone()[0]
        title_screened = db.execute(
            "SELECT COUNT(DISTINCT reference_id) FROM screening_decisions WHERE stage='title_abstract'"
        ).fetchone()[0]
        full_text_screened = db.execute(
            "SELECT COUNT(DISTINCT reference_id) FROM screening_decisions WHERE stage='full_text'"
        ).fetchone()[0]
        extracted = db.execute("SELECT COUNT(DISTINCT reference_id) FROM evidence_extractions").fetchone()[0]
        verified = db.execute(
            "SELECT COUNT(DISTINCT reference_id) FROM evidence_extractions WHERE verification_status='verified'"
        ).fetchone()[0]
        batches = db.execute("SELECT COUNT(*) FROM import_batches").fetchone()[0]
        return {
            "references": literature_references, "title_abstract_screened": title_screened,
            "full_text_screened": full_text_screened, "references_with_extraction": extracted,
            "references_with_verified_extraction": verified, "import_batches": batches,
        }
    finally:
        db.close()
