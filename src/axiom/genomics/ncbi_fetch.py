from __future__ import annotations

import hashlib
import json
import re
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from axiom.genomics.sequence_io import DNA_IUPAC


def fetch_ncbi_reference_region(
    accession_version: str,
    *,
    start: int,
    end: int,
    output_dir: Path,
    email: str | None = None,
    max_bases: int = 10_000,
    timeout_seconds: int = 30,
) -> dict[str, object]:
    """Fetch one bounded RefSeq/GenBank interval through NCBI EFetch.

    This stores a candidate sequence and provenance locally. It does not
    determine reuse rights for submitter-derived sequence or establish truth.
    """
    if not re.fullmatch(r"[A-Z]{1,4}_?[A-Z0-9]*\.\d+", accession_version):
        raise ValueError("Use an explicit versioned accession, e.g. NC_000913.3.")
    if type(start) is not int or type(end) is not int or start < 1 or end < start:
        raise ValueError("Coordinates must be 1-based inclusive integers with end >= start.")
    length = end - start + 1
    if length > max_bases:
        raise ValueError(f"Requested interval exceeds the {max_bases:,}-base limit.")
    if email is not None and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise ValueError("Email must be a valid address when supplied.")
    if type(timeout_seconds) is not int or timeout_seconds < 1 or timeout_seconds > 120:
        raise ValueError("timeout_seconds must be an integer from 1 to 120.")

    parameters = {
        "db": "nuccore",
        "id": accession_version,
        "seq_start": start,
        "seq_stop": end,
        "rettype": "fasta",
        "retmode": "text",
        "tool": "AxiomBiomedical",
    }
    if email is not None:
        parameters["email"] = email
    params = urllib.parse.urlencode(parameters)
    url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?{params}"
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"AxiomBiomedical/0.1 ({email})" if email else "AxiomBiomedical/0.1",
            "Accept": "text/plain",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
        if response.status != 200:
            raise RuntimeError(f"NCBI EFetch returned HTTP {response.status}.")
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("NCBI response exceeded the 2 MB safety limit.")
    try:
        fasta_text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("NCBI response was not UTF-8 FASTA text.") from exc

    lines = [line.strip() for line in fasta_text.splitlines() if line.strip()]
    if not lines or not lines[0].startswith(">"):
        raise ValueError("NCBI response is not FASTA; verify accession and coordinates.")
    expected_prefix = f">{accession_version}:{start}-{end}"
    if not lines[0].startswith(expected_prefix):
        raise ValueError(
            "NCBI FASTA header does not match requested accession and interval: "
            f"{lines[0]!r}"
        )
    sequence = "".join(line for line in lines[1:] if not line.startswith(">")).upper()
    if not sequence or len(sequence) != length:
        raise ValueError(
            f"NCBI returned {len(sequence)} bases; expected exactly {length}."
        )
    invalid = sorted(set(sequence) - (DNA_IUPAC - {"-"}))
    if invalid:
        raise ValueError(f"NCBI response contains unsupported symbols: {', '.join(invalid)}")

    output_dir = output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    fasta_path = output_dir / "reference-region.fasta"
    manifest_path = output_dir / "manifest.json"
    normalized_fasta = lines[0] + "\n" + "\n".join(
        sequence[index:index + 80] for index in range(0, len(sequence), 80)
    ) + "\n"
    fasta_path.write_text(normalized_fasta, encoding="utf-8")
    fasta_hash = hashlib.sha256(fasta_path.read_bytes()).hexdigest()
    raw_hash = hashlib.sha256(raw).hexdigest()
    manifest: dict[str, object] = {
        "schema_version": "1.0",
        "fixture_status": "prepared_candidate_not_scientifically_validated",
        "source": {
            "provider": "NCBI E-utilities EFetch",
            "accession_version": accession_version,
            "url": url,
            "release": accession_version,
            "license_declared": "NCBI places no database-level restrictions; submitter rights may apply; item-level review pending",
            "raw_response_sha256": raw_hash,
            "retrieved_at_utc": datetime.now(UTC).isoformat(),
            "contact_email_supplied": email is not None,
        },
        "interval": {
            "coordinate_system": "1-based-inclusive",
            "contig": accession_version,
            "start": start,
            "end": end,
            "length": len(sequence),
            "strand": "plus",
        },
        "derived_file": {
            "path": fasta_path.name,
            "sha256": fasta_hash,
            "format": "FASTA",
        },
        "limitations": [
            "Candidate biological sequence only; not an alignment truth set.",
            "NCBI states submitters or countries of origin may assert intellectual-property rights.",
            "No blanket redistribution permission is inferred from public accessibility.",
            "No biological, clinical, or regulatory validation is established.",
        ],
    }
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest
