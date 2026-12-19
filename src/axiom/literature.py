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
        CREATE TABLE IF NOT EXISTS screening_adjudications (
            adjudication_id INTEGER PRIMARY KEY AUTOINCREMENT,
            reference_id TEXT NOT NULL REFERENCES literature_references(reference_id),
            stage TEXT NOT NULL CHECK(stage IN ('title_abstract','full_text')),
            resolution TEXT NOT NULL CHECK(resolution IN ('include','exclude','maybe')),
            reason TEXT NOT NULL,
            adjudicator TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_adjudications_reference
            ON screening_adjudications(reference_id, stage, adjudication_id);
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
        CREATE INDEX IF NOT EXISTS idx_literature_references_doi ON literature_references(doi);
        CREATE INDEX IF NOT EXISTS idx_screening_reference ON screening_decisions(reference_id, stage, decision_id);
        CREATE INDEX IF NOT EXISTS idx_extractions_reference ON evidence_extractions(reference_id, extraction_id);
        """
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


def list_references(workspace: Path, limit: int = 500) -> list[dict[str, Any]]:
    if not 1 <= limit <= 2000:
        raise ValueError("Reference list limit must be between 1 and 2000.")
    db = _connect(workspace)
    try:
        rows = db.execute(
            """SELECT r.*,
            (SELECT decision FROM screening_decisions s WHERE s.reference_id=r.reference_id
             AND s.stage='title_abstract' ORDER BY decision_id DESC LIMIT 1) AS title_abstract_decision,
            (SELECT decision FROM screening_decisions s WHERE s.reference_id=r.reference_id
             AND s.stage='full_text' ORDER BY decision_id DESC LIMIT 1) AS full_text_decision
            FROM literature_references r ORDER BY r.imported_at DESC, r.title LIMIT ?""",
            (limit,),
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["authors"] = json.loads(item.pop("authors_json"))
            item["keywords"] = json.loads(item.pop("keywords_json"))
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


def screening_work_queue(
    workspace: Path, stage: str = "title_abstract", limit: int = 500,
) -> list[dict[str, Any]]:
    """Return reviewer-level decisions and consensus state for one screening stage."""
    if stage not in {"title_abstract", "full_text"}:
        raise ValueError("Screening stage must be title_abstract or full_text.")
    if not 1 <= limit <= 2000:
        raise ValueError("Screening queue limit must be between 1 and 2000.")
    db = _connect(workspace)
    try:
        references = db.execute(
            """SELECT reference_id,title,authors_json,publication_year,journal,doi,abstract,keywords_json
            FROM literature_references ORDER BY imported_at,title LIMIT ?""",
            (limit,),
        ).fetchall()
        decisions = db.execute(
            """SELECT s.reference_id,s.decision,s.reason,s.reviewer,s.created_at
            FROM screening_decisions s
            JOIN (
                SELECT reference_id,reviewer,MAX(decision_id) AS latest_id
                FROM screening_decisions WHERE stage=? GROUP BY reference_id,reviewer
            ) latest ON latest.latest_id=s.decision_id
            ORDER BY s.reference_id,s.reviewer""",
            (stage,),
        ).fetchall()
        adjudications = db.execute(
            """SELECT a.reference_id,a.resolution,a.reason,a.adjudicator,a.created_at
            FROM screening_adjudications a
            JOIN (
                SELECT reference_id,MAX(adjudication_id) AS latest_id
                FROM screening_adjudications WHERE stage=? GROUP BY reference_id
            ) latest ON latest.latest_id=a.adjudication_id""",
            (stage,),
        ).fetchall()
        by_reference: dict[str, list[dict[str, Any]]] = {}
        for decision in decisions:
            by_reference.setdefault(decision["reference_id"], []).append(dict(decision))
        adjudicated = {item["reference_id"]: dict(item) for item in adjudications}
        result = []
        for row in references:
            reference_id = row["reference_id"]
            reviewer_decisions = by_reference.get(reference_id, [])
            unique_decisions = {item["decision"] for item in reviewer_decisions}
            adjudication = adjudicated.get(reference_id)
            latest_decision_at = max(
                (item["created_at"] for item in reviewer_decisions), default=""
            )
            if adjudication and latest_decision_at > adjudication["created_at"]:
                adjudication = None
            if adjudication:
                status = "adjudicated"
            elif len(reviewer_decisions) < 2:
                status = "awaiting_second_review" if reviewer_decisions else "pending"
            elif len(unique_decisions) == 1:
                status = "consensus_" + next(iter(unique_decisions))
            else:
                status = "conflict"
            result.append({
                "reference_id": reference_id,
                "title": row["title"],
                "authors": json.loads(row["authors_json"]),
                "publication_year": row["publication_year"],
                "journal": row["journal"],
                "doi": row["doi"],
                "abstract": row["abstract"],
                "keywords": json.loads(row["keywords_json"]),
                "stage": stage,
                "reviewer_decisions": reviewer_decisions,
                "adjudication": adjudication,
                "status": status,
            })
        return result
    finally:
        db.close()


def record_screening_adjudication(
    workspace: Path, reference_id: str, stage: str, resolution: str,
    reason: str, adjudicator: str,
) -> dict[str, Any]:
    if not isinstance(reference_id, str) or not SAFE_REFERENCE_ID.fullmatch(reference_id):
        raise ValueError("Reference ID must be a 32-character lowercase hexadecimal identifier.")
    if stage not in {"title_abstract", "full_text"}:
        raise ValueError("Screening stage must be title_abstract or full_text.")
    if resolution not in {"include", "exclude", "maybe"}:
        raise ValueError("Adjudication resolution must be include, exclude or maybe.")
    if not isinstance(reason, str) or not reason.strip():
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
            latest = db.execute(
                """SELECT reviewer,decision FROM screening_decisions
                WHERE reference_id=? AND stage=?
                AND decision_id IN (
                    SELECT MAX(decision_id) FROM screening_decisions
                    WHERE reference_id=? AND stage=? GROUP BY reviewer
                ) ORDER BY reviewer""",
                (reference_id, stage, reference_id, stage),
            ).fetchall()
            if len(latest) < 2:
                raise ValueError("Adjudication requires two independent reviewer decisions.")
            if len({item["decision"] for item in latest}) < 2:
                raise ValueError("Adjudication is only available when reviewers disagree.")
            reviewers = {item["reviewer"] for item in latest}
            if adjudicator.strip() in reviewers:
                raise ValueError("Adjudicator must be independent of the two screening reviewers.")
            cursor = db.execute(
                """INSERT INTO screening_adjudications
                (reference_id,stage,resolution,reason,adjudicator,created_at)
                VALUES(?,?,?,?,?,?)""",
                (reference_id, stage, resolution, reason.strip(), adjudicator.strip(), created_at),
            )
            adjudication_id = cursor.lastrowid
    finally:
        db.close()
    return {
        "adjudication_id": adjudication_id,
        "reference_id": reference_id,
        "stage": stage,
        "resolution": resolution,
        "reason": reason.strip(),
        "adjudicator": adjudicator.strip(),
        "created_at": created_at,
    }
