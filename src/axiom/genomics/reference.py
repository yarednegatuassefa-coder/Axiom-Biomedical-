from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

DNA = frozenset("ACGTRYSWKMBDHVN")
REQUIRED_METADATA = {
    "assembly_accession", "assembly_name", "organism", "taxon_id",
    "source_name", "source_url", "retrieved_at", "license_or_terms",
}


@dataclass(frozen=True, slots=True)
class ContigIndex:
    name: str
    length: int
    offset: int
    line_bases: int
    line_width: int

    def to_fai_line(self) -> str:
        return f"{self.name}\t{self.length}\t{self.offset}\t{self.line_bases}\t{self.line_width}"


@dataclass(frozen=True, slots=True)
class ReferenceIndex:
    fasta_path: Path
    fasta_sha256: str
    assembly_accession: str
    assembly_name: str
    organism: str
    taxon_id: int
    source_name: str
    source_url: str
    retrieved_at: str
    license_or_terms: str
    contigs: tuple[ContigIndex, ...]
    total_bases: int
    index_path: Path

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "1.0",
            "assembly_accession": self.assembly_accession,
            "assembly_name": self.assembly_name,
            "organism": self.organism,
            "taxon_id": self.taxon_id,
            "source_name": self.source_name,
            "source_url": self.source_url,
            "retrieved_at": self.retrieved_at,
            "license_or_terms": self.license_or_terms,
            "fasta_path": str(self.fasta_path),
            "fasta_sha256": self.fasta_sha256,
            "index_path": str(self.index_path),
            "contig_count": len(self.contigs),
            "total_bases": self.total_bases,
            "contigs": [
                {"name": c.name, "length": c.length, "offset": c.offset,
                 "line_bases": c.line_bases, "line_width": c.line_width}
                for c in self.contigs
            ],
        }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _metadata(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read reference metadata JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise TypeError("Reference metadata must be a JSON object.")
    missing = REQUIRED_METADATA - payload.keys()
    if missing:
        raise ValueError("Reference metadata missing: " + ", ".join(sorted(missing)))
    for key in REQUIRED_METADATA - {"taxon_id"}:
        if not isinstance(payload[key], str) or not payload[key].strip():
            raise ValueError(f"Reference metadata {key} must be a non-empty string.")
    taxon_id = payload["taxon_id"]
    if taxon_id is not None and (
        not isinstance(taxon_id, int) or isinstance(taxon_id, bool) or taxon_id <= 0
    ):
        raise ValueError("taxon_id must be a positive integer or null for a synthetic construct.")
    try:
        timestamp = datetime.fromisoformat(payload["retrieved_at"])
    except ValueError as exc:
        raise ValueError("retrieved_at must be an ISO-8601 timestamp with timezone.") from exc
    if timestamp.tzinfo is None:
        raise ValueError("retrieved_at must include a timezone.")
    if not re.match(r"^https?://", payload["source_url"]):
        raise ValueError("source_url must be an HTTP(S) URL.")
    return payload


def build_fasta_index(path: Path, index_path: Path) -> tuple[ContigIndex, ...]:
    """Build a .fai-compatible index for uncompressed, regular-line FASTA."""
    fasta = path.expanduser().resolve(strict=True)
    if not fasta.is_file():
        raise ValueError(f"Reference FASTA is not a regular file: {fasta}")
    with fasta.open("rb") as handle:
        if handle.read(2) == b"\x1f\x8b":
            raise ValueError("Reference indexing currently requires uncompressed FASTA.")
    contigs: list[ContigIndex] = []
    seen: set[str] = set()
    current_name: str | None = None
    current_length = 0
    sequence_offset = 0
    line_bases: int | None = None
    line_width: int | None = None
    previous_was_short = False

    def finish() -> None:
        if current_name is None:
            return
        if current_length <= 0 or line_bases is None or line_width is None:
            raise ValueError(f"Reference contig {current_name!r} has no sequence.")
        contigs.append(ContigIndex(current_name, current_length, sequence_offset, line_bases, line_width))

    with fasta.open("rb") as handle:
        while True:
            raw = handle.readline()
            if not raw:
                break
            stripped = raw.rstrip(b"\r\n")
            if stripped.startswith(b">"):
                finish()
                try:
                    description = stripped[1:].decode("utf-8").strip()
                except UnicodeDecodeError as exc:
                    raise ValueError("FASTA header is not valid UTF-8.") from exc
                if not description:
                    raise ValueError("Empty FASTA reference header.")
                current_name = description.split(maxsplit=1)[0]
                if current_name in seen:
                    raise ValueError(f"Duplicate reference contig identifier {current_name!r}.")
                seen.add(current_name)
                current_length = 0
                sequence_offset = handle.tell()
                line_bases = None
                line_width = None
                previous_was_short = False
                continue
            if current_name is None:
                if stripped.startswith(b";"):
                    continue
                if stripped:
                    raise ValueError("Reference sequence data appears before the first FASTA header.")
                continue
            if not stripped:
                raise ValueError(f"Blank sequence line in reference contig {current_name!r}.")
            try:
                sequence = stripped.decode("ascii").upper()
            except UnicodeDecodeError as exc:
                raise ValueError(f"Non-ASCII sequence in reference contig {current_name!r}.") from exc
            invalid = set(sequence) - DNA
            if invalid:
                raise ValueError(f"Invalid reference symbols in {current_name!r}: {''.join(sorted(invalid))}.")
            width = len(raw)
            if line_bases is None:
                line_bases, line_width = len(sequence), width
            else:
                if previous_was_short:
                    raise ValueError(f"Non-final short sequence line in reference contig {current_name!r}.")
                if len(sequence) > line_bases:
                    raise ValueError(f"Inconsistent FASTA line width in reference contig {current_name!r}.")
                if len(sequence) < line_bases:
                    previous_was_short = True
                if len(sequence) == line_bases and width != line_width:
                    raise ValueError(f"Inconsistent newline width in reference contig {current_name!r}.")
                if len(sequence) < line_bases and width not in {len(sequence), len(sequence) + 1, len(sequence) + 2}:
                    raise ValueError(f"Invalid final-line width in reference contig {current_name!r}.")
            current_length += len(sequence)
        finish()
    if not contigs:
        raise ValueError("No reference FASTA contigs found.")
    index_file = index_path.expanduser().resolve()
    index_file.parent.mkdir(parents=True, exist_ok=True)
    content = "".join(contig.to_fai_line() + "\n" for contig in contigs)
    _atomic_write(index_file, content.encode("utf-8"))
    return tuple(contigs)


def _decompress_gzip_to_cache(
    source: Path, destination: Path, max_decompressed_bytes: int
) -> tuple[str, int]:
    if type(max_decompressed_bytes) is not int or max_decompressed_bytes < 1:
        raise ValueError("max_decompressed_bytes must be a positive integer.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=destination.name + ".", dir=destination.parent)
    digest = hashlib.sha256()
    total = 0
    try:
        with os.fdopen(descriptor, "wb") as output, gzip.open(source, "rb") as compressed:
            while chunk := compressed.read(1024 * 1024):
                total += len(chunk)
                if total > max_decompressed_bytes:
                    raise ValueError(
                        f"Decompressed reference exceeds the {max_decompressed_bytes:,}-byte safety limit."
                    )
                digest.update(chunk)
                output.write(chunk)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, destination)
    except (OSError, EOFError) as exc:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise ValueError(f"Unable to decompress gzip reference FASTA {source.name!r}: {exc}") from exc
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise
    return digest.hexdigest(), total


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


def register_reference(
    fasta_path: Path,
    metadata_path: Path,
    registry_path: Path,
    *,
    max_decompressed_bytes: int = 20_000_000_000,
) -> dict[str, Any]:
    source_fasta = fasta_path.expanduser().resolve(strict=True)
    metadata = _metadata(metadata_path)
    source_digest = sha256_file(source_fasta)
    with source_fasta.open("rb") as source_handle:
        is_gzip = source_handle.read(2) == b"\x1f\x8b"
    registry = registry_path.expanduser().resolve()
    accession_key = hashlib.sha256(metadata["assembly_accession"].encode("utf-8")).hexdigest()[:10]
    if is_gzip:
        fasta = registry.parent / (
            f"{registry.name}.{accession_key}.{source_digest[:12]}.decompressed.fa"
        )
        if not fasta.exists():
            _decompress_gzip_to_cache(source_fasta, fasta, max_decompressed_bytes)
        fasta_digest = sha256_file(fasta)
    else:
        fasta = source_fasta
        fasta_digest = source_digest
    index_path = registry.parent / f"{registry.name}.{accession_key}.{fasta_digest[:12]}.fai"
    try:
        contigs = build_fasta_index(fasta, index_path)
    except Exception:
        if is_gzip:
            try:
                fasta.unlink()
            except FileNotFoundError:
                pass
        raise
    record = {
        "schema_version": "1.0",
        **metadata,
        "fasta_path": str(fasta),
        "fasta_sha256": fasta_digest,
        "source_fasta_path": str(source_fasta),
        "source_fasta_sha256": source_digest,
        "source_compression": "gzip" if is_gzip else "none",
        "index_path": str(index_path),
        "index_sha256": sha256_file(index_path),
        "contig_count": len(contigs),
        "total_bases": sum(c.length for c in contigs),
        "contigs": [
            {"name": c.name, "length": c.length, "offset": c.offset,
             "line_bases": c.line_bases, "line_width": c.line_width}
            for c in contigs
        ],
    }
    entries: dict[str, Any] = {}
    if registry.exists():
        try:
            existing = json.loads(registry.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Cannot read reference registry: {exc}") from exc
        if existing.get("schema_version") != "1.0" or not isinstance(existing.get("references"), dict):
            raise ValueError("Reference registry has an unsupported or malformed schema.")
        entries = existing["references"]
    accession = metadata["assembly_accession"]
    prior = entries.get(accession)
    if prior and prior.get("fasta_sha256") != record["fasta_sha256"]:
        raise ValueError(f"Assembly accession {accession!r} is already registered with a different FASTA checksum.")
    entries[accession] = record
    payload = {"schema_version": "1.0", "references": entries}
    _atomic_write(registry, (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    return record


def load_reference(registry_path: Path, assembly_accession: str) -> dict[str, Any]:
    try:
        payload = json.loads(registry_path.expanduser().resolve(strict=True).read_text(encoding="utf-8"))
        record = payload["references"][assembly_accession]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise ValueError(f"Reference assembly {assembly_accession!r} is not registered.") from exc
    fasta = Path(record["fasta_path"])
    source_fasta = Path(record.get("source_fasta_path", record["fasta_path"]))
    index = Path(record["index_path"])
    if not source_fasta.is_file() or not fasta.is_file() or not index.is_file():
        raise ValueError("Registered source FASTA, indexed FASTA or index file is missing.")
    expected_source_digest = record.get("source_fasta_sha256", record["fasta_sha256"])
    if sha256_file(source_fasta) != expected_source_digest:
        raise ValueError("Registered source FASTA checksum changed; rebuild the reference index.")
    if sha256_file(fasta) != record["fasta_sha256"]:
        raise ValueError("Registered reference FASTA checksum changed; rebuild the reference index.")
    if sha256_file(index) != record.get("index_sha256"):
        raise ValueError("Registered reference index checksum changed; rebuild the reference index.")
    return record


def fetch_reference_sequence(record: dict[str, Any], contig_name: str, start: int, end: int) -> str:
    """Fetch zero-based, half-open coordinates from an indexed reference contig."""
    contigs = {item["name"]: item for item in record["contigs"]}
    contig = contigs.get(contig_name)
    if contig is None:
        raise ValueError(f"Contig {contig_name!r} is absent from registered reference.")
    if start < 0 or end < start or end > contig["length"]:
        raise ValueError("Reference fetch coordinates are outside the contig.")
    if start == end:
        return ""
    line_bases = contig["line_bases"]
    line_width = contig["line_width"]
    offset = contig["offset"]
    remaining = end - start
    cursor = start
    chunks: list[bytes] = []
    with Path(record["fasta_path"]).open("rb") as handle:
        while remaining:
            line_offset = cursor // line_bases
            column = cursor % line_bases
            take = min(remaining, line_bases - column)
            handle.seek(offset + line_offset * line_width + column)
            chunks.append(handle.read(take))
            cursor += take
            remaining -= take
    try:
        return b"".join(chunks).decode("ascii").upper()
    except UnicodeDecodeError as exc:
        raise ValueError("Indexed reference contains non-ASCII sequence data.") from exc


def validate_vcf_reference(vcf_path: Path, registry_path: Path, assembly_accession: str) -> dict[str, Any]:
    from axiom.genomics.vcf import _open_vcf, parse_vcf_header, parse_vcf_record

    reference = load_reference(registry_path, assembly_accession)
    index_by_name = {item["name"]: item for item in reference["contigs"]}
    checked = 0
    skipped_symbolic = 0
    with _open_vcf(vcf_path.expanduser().resolve(strict=True)) as handle:
        header, rows = parse_vcf_header(iter(handle))
        for line_number, line in rows:
            variant = parse_vcf_record(line, line_number, header)
            if variant.chrom not in index_by_name:
                raise ValueError(f"VCF contig {variant.chrom!r} is absent from reference {assembly_accession!r}.")
            for alt in variant.alternates:
                if alt.startswith("<") or alt == "*":
                    skipped_symbolic += 1
            observed = fetch_reference_sequence(reference, variant.chrom, variant.position - 1,
                                                variant.position - 1 + len(variant.reference))
            if observed != variant.reference:
                raise ValueError(
                    f"REF mismatch at {variant.chrom}:{variant.position}: VCF={variant.reference}, reference={observed or '<out-of-range>'}."
                )
            checked += 1
    return {
        "status": "valid",
        "assembly_accession": assembly_accession,
        "assembly_name": reference["assembly_name"],
        "fasta_sha256": reference["fasta_sha256"],
        "vcf_file": vcf_path.name,
        "records_ref_checked": checked,
        "symbolic_alt_records_included": skipped_symbolic,
        "limitations": [
            "REF matching checks sequence identity only; it does not normalize or left-align variants.",
            "This does not verify biological sample provenance, assembly suitability or data-use permission.",
            "Breakend ALT alleles remain unsupported by the VCF parser.",
        ],
    }
