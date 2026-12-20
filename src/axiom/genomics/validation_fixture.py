from __future__ import annotations

import gzip
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO

from axiom.genomics.sequence_io import DNA_IUPAC


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _open_fasta(path: Path) -> TextIO:
    with path.open("rb") as probe:
        compressed = probe.read(2) == b"\x1f\x8b"
    if compressed:
        return gzip.open(path, "rt", encoding="utf-8", newline=None)
    return path.open("rt", encoding="utf-8", newline=None)


def prepare_reference_region(
    source: Path,
    *,
    contig: str,
    start: int,
    end: int,
    output_dir: Path,
    source_url: str,
    release: str,
    license_id: str,
) -> dict[str, object]:
    """Extract a 1-based inclusive FASTA interval and write a provenance manifest.

    This prepares a candidate biological input only. It does not generate a
    reference alignment truth set, validate biological correctness, or grant
    permission beyond the source's documented terms.
    """
    source = source.expanduser().resolve(strict=True)
    if not source.is_file():
        raise ValueError("Source must be a regular file.")
    if not contig or any(char.isspace() for char in contig):
        raise ValueError("contig must be a non-empty FASTA identifier without whitespace.")
    if type(start) is not int or type(end) is not int or start < 1 or end < start:
        raise ValueError("Coordinates must be 1-based inclusive integers with end >= start.")
    if not source_url.startswith(("https://", "http://")):
        raise ValueError("source_url must be an HTTP(S) URL.")
    if not release.strip() or not license_id.strip():
        raise ValueError("release and license_id are required.")

    wanted_length = end - start + 1
    selected: list[str] = []
    offset = 0
    found = False
    active_target = False
    seen_target = False
    header_id: str | None = None
    output_dir = output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    with _open_fasta(source) as stream:
        for raw_line in stream:
            line = raw_line.strip()
            if not line or line.startswith(";"):
                continue
            if line.startswith(">"):
                identifier = line[1:].strip().split(maxsplit=1)[0] if line[1:].strip() else ""
                if identifier == contig:
                    if seen_target:
                        raise ValueError(f"FASTA contains duplicate target contig {contig!r}.")
                    seen_target = True
                    found = True
                    active_target = True
                    header_id = identifier
                    offset = 0
                else:
                    active_target = False
                continue
            if not active_target or offset >= end:
                continue
            sequence = "".join(line.split()).upper()
            invalid = sorted(set(sequence) - (DNA_IUPAC - {"-"}))
            if invalid:
                raise ValueError(f"Target contig contains unsupported symbols: {', '.join(invalid)}")
            line_start = offset + 1
            line_end = offset + len(sequence)
            overlap_start = max(start, line_start)
            overlap_end = min(end, line_end)
            if overlap_start <= overlap_end:
                selected.append(sequence[overlap_start - line_start : overlap_end - line_start + 1])
            offset += len(sequence)
    if not found or header_id is None:
        raise ValueError(f"Target contig {contig!r} was not found.")
    sequence = "".join(selected)
    if len(sequence) != wanted_length:
        raise ValueError(
            f"Requested interval {contig}:{start}-{end} has {len(sequence)} bases available; "
            f"expected {wanted_length}."
        )

    fasta_path = output_dir / "reference-region.fasta"
    manifest_path = output_dir / "manifest.json"
    fasta_path.write_text(
        f">{contig}:{start}-{end} source_release={release}\n"
        + "\n".join(sequence[index : index + 80] for index in range(0, len(sequence), 80))
        + "\n",
        encoding="utf-8",
    )
    manifest: dict[str, object] = {
        "schema_version": "1.0",
        "fixture_status": "prepared_candidate_not_scientifically_validated",
        "source": {
            "path_name": source.name,
            "url": source_url,
            "release": release,
            "license_declared": license_id,
            "sha256": _sha256(source),
            "retrieved_or_prepared_at_utc": datetime.now(UTC).isoformat(),
        },
        "interval": {
            "coordinate_system": "1-based-inclusive",
            "contig": contig,
            "start": start,
            "end": end,
            "length": len(sequence),
        },
        "derived_file": {
            "path": fasta_path.name,
            "sha256": _sha256(fasta_path),
            "format": "FASTA",
        },
        "limitations": [
            "This is a biological reference-sequence input fixture, not a read-alignment truth set.",
            "No biological accuracy, clinical validity, or regulatory suitability is established.",
            "A qualified independent scientific reviewer must assess the source, interval, method, and results.",
            "Verify exact source release and reuse terms before redistributing the source or derived sequence.",
        ],
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest
