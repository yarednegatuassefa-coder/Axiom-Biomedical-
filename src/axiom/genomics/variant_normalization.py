from __future__ import annotations

from pathlib import Path
from typing import Any

from axiom.genomics.reference import (
    fetch_reference_sequence,
    load_reference,
    sha256_file,
)
from axiom.genomics.vcf import _open_vcf, parse_vcf_header, parse_vcf_record

SEQUENCE_ALLELES = frozenset("ACGTRYSWKMBDHVN")


def _trim_common_suffix(position: int, reference: str, alternate: str) -> tuple[int, str, str]:
    while len(reference) > 1 and len(alternate) > 1 and reference[-1] == alternate[-1]:
        reference = reference[:-1]
        alternate = alternate[:-1]
    return position, reference, alternate


def _trim_common_prefix(position: int, reference: str, alternate: str) -> tuple[int, str, str]:
    while len(reference) > 1 and len(alternate) > 1 and reference[0] == alternate[0]:
        reference = reference[1:]
        alternate = alternate[1:]
        position += 1
    return position, reference, alternate


def normalize_allele(
    reference_record: dict[str, Any],
    contig: str,
    position: int,
    reference: str,
    alternate: str,
) -> dict[str, Any]:
    """Return a minimal, left-aligned biallelic allele in VCF 1-based coordinates.

    The caller must preserve the original source record. This function does not
    rewrite genotypes, INFO/FORMAT cardinalities, or emit a normalized VCF.
    """
    if type(position) is not int or position < 1:
        raise ValueError("VCF position must be a positive 1-based integer.")
    ref = reference.upper()
    alt = alternate.upper()
    if not ref or not alt or set(ref) - SEQUENCE_ALLELES or set(alt) - SEQUENCE_ALLELES:
        raise ValueError("Normalization requires non-empty sequence REF and ALT alleles.")
    observed = fetch_reference_sequence(reference_record, contig, position - 1, position - 1 + len(ref))
    if observed != ref:
        raise ValueError(
            f"REF mismatch at {contig}:{position}: VCF={ref}, reference={observed or '<out-of-range>'}."
        )

    original = (position, ref, alt)
    position, ref, alt = _trim_common_suffix(position, ref, alt)
    position, ref, alt = _trim_common_prefix(position, ref, alt)

    shifts = 0
    if len(ref) != len(alt):
        while position > 1 and ref[-1] == alt[-1]:
            previous = fetch_reference_sequence(
                reference_record, contig, position - 2, position - 1
            )
            ref = previous + ref[:-1]
            alt = previous + alt[:-1]
            position -= 1
            shifts += 1

    position, ref, alt = _trim_common_suffix(position, ref, alt)
    position, ref, alt = _trim_common_prefix(position, ref, alt)
    if not ref or not alt:
        raise RuntimeError("Normalization produced an empty VCF allele; internal invariant failed.")

    return {
        "position": position,
        "reference": ref,
        "alternate": alt,
        "changed": (position, ref, alt) != original,
        "left_shift_bases": shifts,
        "algorithm": "axiom-minimal-left-align-v1",
        "coordinate_system": "VCF 1-based position",
    }


def normalize_vcf_alleles(
    vcf_path: Path, registry_path: Path, assembly_accession: str
) -> dict[str, Any]:
    reference = load_reference(registry_path, assembly_accession)
    contigs = {item["name"] for item in reference["contigs"]}
    variants: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    records_seen = 0

    with _open_vcf(vcf_path.expanduser().resolve(strict=True)) as handle:
        header, rows = parse_vcf_header(iter(handle))
        for line_number, line in rows:
            record = parse_vcf_record(line, line_number, header)
            records_seen += 1
            if record.chrom not in contigs:
                raise ValueError(
                    f"VCF contig {record.chrom!r} is absent from reference {assembly_accession!r}."
                )
            for allele_index, alternate in enumerate(record.alternates, start=1):
                source = {
                    "line_number": record.line_number,
                    "chrom": record.chrom,
                    "position": record.position,
                    "reference": record.reference,
                    "alternate": alternate,
                    "allele_index": allele_index,
                    "original_record": line,
                }
                if alternate == "*" or alternate.startswith("<"):
                    skipped.append({**source, "reason": "symbolic_or_spanning_deletion_allele"})
                    continue
                result = normalize_allele(
                    reference, record.chrom, record.position, record.reference, alternate
                )
                variants.append({**source, "normalized": result})

    return {
        "status": "completed",
        "assembly_accession": assembly_accession,
        "assembly_name": reference["assembly_name"],
        "fasta_sha256": reference["fasta_sha256"],
        "vcf_file": vcf_path.name,
        "vcf_sha256": sha256_file(vcf_path),
        "vcf_version": header.version,
        "records_seen": records_seen,
        "sequence_alleles_normalized": len(variants),
        "symbolic_alleles_preserved": len(skipped),
        "variants": variants,
        "skipped": skipped,
        "limitations": [
            "This produces per-allele normalization reports, not a rewritten VCF.",
            "Original VCF records are preserved verbatim in each report entry.",
            "Genotypes and INFO/FORMAT cardinalities are not remapped or decomposed.",
            "Breakend ALT syntax is not supported by the current VCF parser.",
            "Ambiguous IUPAC symbols are compared by exact symbol identity, not set compatibility.",
            "Normalization does not establish biological validity or clinical significance.",
        ],
    }
