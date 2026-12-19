from __future__ import annotations

import bisect
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from axiom.genomics.annotation_parser import (
    _parse_gff3_attributes,
    _parse_gtf_attributes,
    inspect_annotation,
)
from axiom.genomics.reference import sha256_file, validate_vcf_reference
from axiom.genomics.vcf import _open_vcf, parse_vcf_header, parse_vcf_record


def _load_features(path: Path, annotation_format: str) -> dict[str, list[dict[str, Any]]]:
    by_contig: dict[str, list[dict[str, Any]]] = {}
    with path.expanduser().resolve(strict=True).open(encoding="utf-8-sig") as handle:
        for line_number, raw in enumerate(handle, start=1):
            line = raw.rstrip("\r\n")
            if not line or line.startswith("#"):
                if line == "##FASTA":
                    break
                continue
            fields = line.split("\t")
            if len(fields) != 9:
                raise ValueError(f"Annotation line {line_number} is not a 9-column feature record.")
            seqid, source, feature_type, start_raw, end_raw, score, strand, phase, raw_attributes = fields
            attributes: dict[str, Any]
            if annotation_format == "gff3":
                seqid = unquote(seqid)
                parsed = _parse_gff3_attributes(raw_attributes, line_number)
                feature_id = (parsed.get("ID") or [f"line:{line_number}"])[0]
                parent_ids = parsed.get("Parent", [])
                gene_id = (parsed.get("gene_id") or [None])[0]
                transcript_id = (parsed.get("transcript_id") or [None])[0]
            else:
                parsed_gtf = _parse_gtf_attributes(raw_attributes, line_number)
                gene_id = parsed_gtf.get("gene_id")
                transcript_id = parsed_gtf.get("transcript_id")
                feature_id = (
                    parsed_gtf.get("exon_id")
                    or parsed_gtf.get("transcript_id")
                    or parsed_gtf.get("gene_id")
                    or f"line:{line_number}"
                ) + f":{feature_type}:{line_number}"
                parent_ids = [value for value in (gene_id, transcript_id) if value]
            try:
                start, end = int(start_raw), int(end_raw)
            except ValueError as exc:
                raise ValueError(f"Annotation line {line_number} has invalid coordinates.") from exc
            feature = {
                "feature_id": feature_id,
                "feature_type": feature_type,
                "contig": seqid,
                "start": start,
                "end": end,
                "strand": strand,
                "source": source,
                "phase": phase,
                "gene_id": gene_id,
                "transcript_id": transcript_id,
                "parent_ids": parent_ids,
                "line_number": line_number,
            }
            by_contig.setdefault(seqid, []).append(feature)
    for features in by_contig.values():
        features.sort(key=lambda item: (item["start"], item["end"], item["feature_type"], item["feature_id"]))
    return by_contig


class _IntervalIndex:
    def __init__(self, features: list[dict[str, Any]]) -> None:
        self.features = features
        self.starts = [item["start"] for item in features]
        self.prefix_max_end: list[int] = []
        maximum = 0
        for item in features:
            maximum = max(maximum, item["end"])
            self.prefix_max_end.append(maximum)

    def query(self, start: int, end: int) -> list[dict[str, Any]]:
        index = bisect.bisect_right(self.starts, end) - 1
        matches = []
        while index >= 0 and self.prefix_max_end[index] >= start:
            feature = self.features[index]
            if feature["end"] >= start:
                matches.append(feature)
            index -= 1
        return matches


def _variant_interval(position: int, reference: str, alternate: str, info: dict[str, Any]) -> tuple[str, int | None, int | None]:
    if alternate == "*" or alternate.startswith("<") or "[" in alternate or "]" in alternate:
        end_values = info.get("END")
        if alternate.startswith("<") and isinstance(end_values, tuple) and end_values:
            try:
                end = int(end_values[0])
            except ValueError:
                return "symbolic_unresolved", None, None
            if end >= position:
                return "symbolic_interval", position, end
        return "symbolic_or_breakend", None, None
    if len(reference) == len(alternate):
        return ("snv" if len(reference) == 1 else "mnv"), position, position + len(reference) - 1
    if len(reference) > len(alternate):
        start = position + 1
        end = position + len(reference) - 1
        if end < start:
            return "complex_variant", position, position + len(reference) - 1
        return "deletion", start, end
    if len(alternate) > len(reference):
        return "insertion_breakpoint", position, position
    return "complex_variant", position, position + len(reference) - 1


def map_vcf_variants_to_features(
    vcf_path: Path,
    annotation_path: Path,
    annotation_format: str,
    reference_registry_path: Path,
    assembly_accession: str,
    max_records: int = 100_000,
) -> dict[str, Any]:
    """Map VCF variant intervals to GFF3/GTF features; does not predict consequences."""
    if annotation_format not in {"gff3", "gtf"}:
        raise ValueError("Annotation format must be gff3 or gtf.")
    if not 1 <= max_records <= 1_000_000:
        raise ValueError("max_records must be between 1 and 1,000,000.")
    vcf = vcf_path.expanduser().resolve(strict=True)
    annotation = annotation_path.expanduser().resolve(strict=True)
    reference_validation = validate_vcf_reference(vcf, reference_registry_path, assembly_accession)
    annotation_validation = inspect_annotation(
        annotation, annotation_format, reference_registry_path, assembly_accession
    )
    features_by_contig = _load_features(annotation, annotation_format)
    indexes = {contig: _IntervalIndex(features) for contig, features in features_by_contig.items()}

    variants: list[dict[str, Any]] = []
    record_count = 0
    mapped_count = 0
    overlap_count = 0
    with _open_vcf(vcf) as handle:
        header, rows = parse_vcf_header(iter(handle))
        for line_number, line in rows:
            record = parse_vcf_record(line, line_number, header)
            record_count += 1
            if record_count > max_records:
                raise ValueError(f"VCF record count exceeds configured limit ({max_records}).")
            index = indexes.get(record.chrom)
            for alternate in record.alternates:
                variant_class, start, end = _variant_interval(
                    record.position, record.reference, alternate, record.info
                )
                overlaps: list[dict[str, Any]] = []
                if index is not None and start is not None and end is not None:
                    candidates = index.query(start, end)
                    if variant_class == "insertion_breakpoint":
                        candidates = [
                            feature for feature in candidates
                            if feature["start"] <= record.position < feature["end"]
                        ]
                    overlaps = [
                        {
                            key: feature[key]
                            for key in (
                                "feature_id", "feature_type", "start", "end",
                                "strand", "gene_id", "transcript_id", "parent_ids",
                            )
                        }
                        for feature in candidates
                    ]
                    overlaps.sort(key=lambda item: (item["start"], item["end"], item["feature_type"], item["feature_id"]))
                if overlaps:
                    mapped_count += 1
                    overlap_count += len(overlaps)
                variants.append({
                    "variant_id": record.identifier or f"line:{record.line_number}",
                    "chrom": record.chrom,
                    "position": record.position,
                    "reference": record.reference,
                    "alternate": alternate,
                    "variant_class": variant_class,
                    "affected_reference_interval": (
                        {"start": start, "end": end, "coordinate_system": "1-based closed"}
                        if start is not None and end is not None and variant_class != "insertion_breakpoint"
                        else None
                    ),
                    "insertion_breakpoint_after_position": (
                        record.position if variant_class == "insertion_breakpoint" else None
                    ),
                    "overlapping_features": overlaps,
                })
    return {
        "status": "complete",
        "assembly_accession": assembly_accession,
        "annotation_format": annotation_format,
        "vcf": {
            "file_name": vcf.name,
            "sha256": sha256_file(vcf),
            "records": record_count,
            "samples": len(header.samples),
        },
        "annotation": {
            "file_name": annotation.name,
            "sha256": sha256_file(annotation),
            "features": annotation_validation["features"],
            "feature_type_counts": annotation_validation["feature_type_counts"],
        },
        "reference_validation": reference_validation,
        "variants": variants,
        "summary": {
            "variant_alleles": len(variants),
            "alleles_overlapping_features": mapped_count,
            "total_variant_feature_overlaps": overlap_count,
            "alleles_without_feature_overlap": len(variants) - mapped_count,
        },
        "limitations": [
            "Reports coordinate overlap only; it does not classify coding, splice, regulatory or other functional consequences.",
            "Does not calculate HGVS, amino-acid changes, transcript effects, pathogenicity or clinical significance.",
            "Insertion overlaps are reported only when the interbase breakpoint lies inside a feature, excluding feature boundaries.",
            "Symbolic variants without a valid INFO/END interval and breakends are not mapped.",
            "VCF REF alleles are checked against the registered reference, but variants are not normalized in this operation.",
            "Annotation structure and coordinates are validated; annotation biological correctness and licensing are not independently established.",
        ],
    }
