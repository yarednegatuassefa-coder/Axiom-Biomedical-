from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from axiom.genomics.reference import load_reference, sha256_file

REQUIRED_FIELDS = {
    "resource_id",
    "resource_name",
    "resource_version",
    "assembly_accession",
    "resource_format",
    "source_name",
    "source_url",
    "retrieved_at",
    "license_or_terms",
}
SUPPORTED_FORMATS = {"gff3", "gtf", "bed", "tsv", "vcf", "other"}


def _load_metadata(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read annotation resource metadata: {exc}") from exc
    if not isinstance(payload, dict):
        raise TypeError("Annotation resource metadata must be a JSON object.")
    missing = REQUIRED_FIELDS - payload.keys()
    if missing:
        raise ValueError("Annotation resource metadata missing: " + ", ".join(sorted(missing)))
    for field in REQUIRED_FIELDS:
        if not isinstance(payload[field], str) or not payload[field].strip():
            raise ValueError(f"Annotation resource {field} must be a non-empty string.")
    if payload["resource_format"].lower() not in SUPPORTED_FORMATS:
        raise ValueError(f"resource_format must be one of: {', '.join(sorted(SUPPORTED_FORMATS))}.")
    try:
        timestamp = datetime.fromisoformat(payload["retrieved_at"])
    except ValueError as exc:
        raise ValueError("retrieved_at must be an ISO-8601 timestamp with timezone.") from exc
    if timestamp.tzinfo is None:
        raise ValueError("retrieved_at must include a timezone.")
    if not payload["source_url"].startswith(("https://", "http://")):
        raise ValueError("source_url must be an HTTP(S) URL.")
    return payload


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def register_annotation_resource(
    resource_path: Path,
    metadata_path: Path,
    registry_path: Path,
    reference_registry_path: Path,
) -> dict[str, Any]:
    resource = resource_path.expanduser().resolve(strict=True)
    if not resource.is_file():
        raise ValueError("Annotation resource must be a regular file.")
    metadata = _load_metadata(metadata_path)
    reference = load_reference(reference_registry_path, metadata["assembly_accession"])
    digest = sha256_file(resource)
    registry = registry_path.expanduser().resolve()
    record = {
        "schema_version": "1.0",
        **metadata,
        "resource_format": metadata["resource_format"].lower(),
        "resource_path": str(resource),
        "resource_sha256": digest,
        "resource_size_bytes": resource.stat().st_size,
        "reference_fasta_sha256": reference["fasta_sha256"],
    }

    entries: dict[str, Any] = {}
    if registry.exists():
        try:
            payload = json.loads(registry.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Cannot read annotation resource registry: {exc}") from exc
        if not isinstance(payload, dict) or payload.get("schema_version") != "1.0" or not isinstance(payload.get("resources"), dict):
            raise ValueError("Annotation resource registry has an unsupported or malformed schema.")
        entries = payload["resources"]

    resource_id = metadata["resource_id"]
    prior = entries.get(resource_id)
    if prior and prior != record:
        raise ValueError(
            f"Resource ID {resource_id!r} is already registered with different metadata, content or assembly."
        )
    entries[resource_id] = record
    _atomic_write(
        registry,
        (json.dumps({"schema_version": "1.0", "resources": entries}, indent=2, sort_keys=True) + "\n").encode("utf-8"),
    )
    return record


def load_annotation_resources(\n    registry_path: Path, reference_registry_path: Path\n) -> list[dict[str, Any]]:
    try:
        payload = json.loads(registry_path.expanduser().resolve(strict=True).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read annotation resource registry: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("schema_version") != "1.0" or not isinstance(payload.get("resources"), dict):
        raise ValueError("Annotation resource registry has an unsupported or malformed schema.")
    records = []
    for resource_id, record in sorted(payload["resources"].items()):
        path = Path(record["resource_path"])
        if not path.is_file():
            raise ValueError(f"Annotation resource {resource_id!r} is missing from disk.")
        if sha256_file(path) != record["resource_sha256"]:
            raise ValueError(f"Annotation resource {resource_id!r} checksum changed.")
        reference = load_reference(reference_registry_path, record["assembly_accession"])
        if reference["fasta_sha256"] != record["reference_fasta_sha256"]:
            raise ValueError(
                f"Annotation resource {resource_id!r} is bound to a different reference FASTA checksum."
            )
        records.append(record)
    return records
