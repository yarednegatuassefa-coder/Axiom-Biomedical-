from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from axiom.genomics.reference import load_reference, sha256_file

_GTF_TOKEN = re.compile(r'\s*([A-Za-z_][A-Za-z0-9_.:-]*)\s+"((?:[^"\\]|\\.)*)"\s*')


def _parse_gff3_attributes(raw: str, line_number: int) -> dict[str, list[str]]:
    if raw == ".":
        return {}
    result: dict[str, list[str]] = {}
    for item in raw.split(";"):
        if not item or "=" not in item:
            raise ValueError(f"GFF3 line {line_number}: malformed attribute {item!r}.")
        key, value = item.split("=", 1)
        key = unquote(key)
        if not key or key in result:
            raise ValueError(f"GFF3 line {line_number}: empty or duplicate attribute key {key!r}.")
        if not value:
            raise ValueError(f"GFF3 line {line_number}: empty value for attribute {key!r}.")
        result[key] = [unquote(part) for part in value.split(",")]
        if any(not part for part in result[key]):
            raise ValueError(f"GFF3 line {line_number}: empty value in attribute {key!r}.")
    return result


def _parse_gtf_attributes(raw: str, line_number: int) -> dict[str, str]:
    result: dict[str, str] = {}
    cursor = 0
    while cursor < len(raw):
        while cursor < len(raw) and raw[cursor].isspace():
            cursor += 1
        if cursor == len(raw):
            break
        match = _GTF_TOKEN.match(raw, cursor)
        if not match:
            raise ValueError(
                f"GTF line {line_number}: malformed attribute syntax near "
                f"{raw[cursor:cursor + 40]!r}."
            )
        key, value = match.groups()
        if key in result:
            raise ValueError(f"GTF line {line_number}: duplicate attribute {key!r}.")
        result[key] = re.sub(r'\\(["\\])', r'\1', value)
        cursor = match.end()
        while cursor < len(raw) and raw[cursor].isspace():
            cursor += 1
        if cursor < len(raw):
            if raw[cursor] != ";":
                raise ValueError(f"GTF line {line_number}: expected ';' after attribute {key!r}.")
            cursor += 1
    if not result:
        raise ValueError(f"GTF line {line_number}: at least one attribute is required.")
    return result


def _has_parent_cycle(graph: dict[str, set[str]]) -> bool:
    state: dict[str, int] = {}
    for root in graph:
        if state.get(root, 0):
            continue
        stack: list[tuple[str, bool]] = [(root, False)]
        while stack:
            node, exiting = stack.pop()
            if exiting:
                state[node] = 2
                continue
            current = state.get(node, 0)
            if current == 1:
                return True
            if current == 2:
                continue
            state[node] = 1
            stack.append((node, True))
            for parent in graph.get(node, ()):
                if state.get(parent, 0) == 1:
                    return True
                if state.get(parent, 0) == 0:
                    stack.append((parent, False))
    return False


def inspect_annotation(
    annotation_path: Path,
    annotation_format: str,
    reference_registry_path: Path,
    assembly_accession: str,
) -> dict[str, Any]:
    """Validate GFF3/GTF structure and coordinates against one registered assembly."""
    path = annotation_path.expanduser().resolve(strict=True)
    if annotation_format not in {"gff3", "gtf"}:
        raise ValueError("Annotation format must be 'gff3' or 'gtf'.")
    reference = load_reference(reference_registry_path, assembly_accession)
    contigs = {item["name"]: item["length"] for item in reference["contigs"]}
    feature_counts: Counter[str] = Counter()
    strand_counts: Counter[str] = Counter()
    seqids: set[str] = set()
    feature_ids: set[str] = set()
    feature_signatures: dict[str, tuple[str, str, str, tuple[str, ...]]] = {}
    feature_segments: dict[str, set[tuple[int, int]]] = {}
    parent_graph: dict[str, set[str]] = {}
    referenced_parents: set[str] = set()
    gene_ids: set[str] = set()
    transcript_ids: set[str] = set()
    sequence_regions: dict[str, tuple[int, int]] = {}
    feature_bounds: dict[str, tuple[int, int]] = {}
    features = 0
    cds_features = 0
    gff_version_seen = False
    embedded_fasta = False

    with path.open(encoding="utf-8-sig") as handle:
        for line_number, raw in enumerate(handle, start=1):
            line = raw.rstrip("\r\n")
            if not line:
                continue
            if line == "##FASTA":
                embedded_fasta = True
                break
            if line.startswith("#"):
                if annotation_format == "gff3":
                    if line == "##gff-version 3":
                        if gff_version_seen:
                            raise ValueError(f"GFF3 line {line_number}: duplicate gff-version directive.")
                        gff_version_seen = True
                    elif line.startswith("##sequence-region "):
                        parts = line.split()
                        if len(parts) != 4:
                            raise ValueError(
                                f"GFF3 line {line_number}: malformed sequence-region directive."
                            )
                        seqid, start_raw, end_raw = parts[1:]
                        seqid = unquote(seqid)
                        try:
                            start, end = int(start_raw), int(end_raw)
                        except ValueError as exc:
                            raise ValueError(
                                f"GFF3 line {line_number}: invalid sequence-region coordinates."
                            ) from exc
                        if start < 1 or end < start:
                            raise ValueError(f"GFF3 line {line_number}: invalid sequence-region interval.")
                        if seqid not in contigs:
                            raise ValueError(
                                f"GFF3 line {line_number}: sequence-region seqid {seqid!r} "
                                "is absent from assembly."
                            )
                        if end > contigs[seqid]:
                            raise ValueError(
                                f"GFF3 line {line_number}: sequence-region exceeds reference contig length."
                            )
                        if seqid in sequence_regions:
                            raise ValueError(
                                f"GFF3 line {line_number}: duplicate sequence-region for {seqid!r}."
                            )
                        sequence_regions[seqid] = (start, end)
                continue

            fields = line.split("\t")
            if len(fields) != 9:
                raise ValueError(
                    f"{annotation_format.upper()} line {line_number}: "
                    "expected 9 tab-delimited columns."
                )
            seqid, source, feature_type, start_raw, end_raw, score_raw, strand, phase, raw_attributes = fields
            if annotation_format == "gff3":
                seqid = unquote(seqid)
            if not seqid or seqid not in contigs:
                raise ValueError(
                    f"{annotation_format.upper()} line {line_number}: "
                    f"seqid {seqid!r} is absent from registered assembly."
                )
            if not source or not feature_type:
                raise ValueError(
                    f"{annotation_format.upper()} line {line_number}: source and type must be non-empty."
                )
            try:
                start, end = int(start_raw), int(end_raw)
            except ValueError as exc:
                raise ValueError(
                    f"{annotation_format.upper()} line {line_number}: start/end must be integers."
                ) from exc
            if start < 1 or end < start or end > contigs[seqid]:
                raise ValueError(
                    f"{annotation_format.upper()} line {line_number}: "
                    "coordinates outside 1-based closed reference bounds."
                )
            if score_raw != ".":
                try:
                    score = float(score_raw)
                except ValueError as exc:
                    raise ValueError(
                        f"{annotation_format.upper()} line {line_number}: score must be numeric or '.'."
                    ) from exc
                if not math.isfinite(score):
                    raise ValueError(
                        f"{annotation_format.upper()} line {line_number}: score must be finite."
                    )
            if strand not in {"+", "-", ".", "?"}:
                raise ValueError(
                    f"{annotation_format.upper()} line {line_number}: invalid strand {strand!r}."
                )
            if feature_type == "CDS":
                if phase not in {"0", "1", "2"}:
                    raise ValueError(
                        f"{annotation_format.upper()} line {line_number}: CDS phase must be 0, 1 or 2."
                    )
                cds_features += 1
            elif phase != ".":
                raise ValueError(
                    f"{annotation_format.upper()} line {line_number}: non-CDS phase must be '.'."
                )
            if annotation_format == "gff3":
                attributes = _parse_gff3_attributes(raw_attributes, line_number)
                identifiers = attributes.get("ID", [])
                parents = attributes.get("Parent", [])
                if len(identifiers) > 1:
                    raise ValueError(f"GFF3 line {line_number}: ID must contain exactly one value.")
                if identifiers:
                    identifier = identifiers[0]
                    signature = (seqid, feature_type, strand, tuple(sorted(parents)))
                    segment = (start, end)
                    if identifier in feature_ids:
                        if feature_signatures[identifier] != signature:
                            raise ValueError(
                                f"GFF3 line {line_number}: discontinuous feature ID {identifier!r} "
                                "has inconsistent seqid, type, strand or Parent relationships."
                            )
                        if segment in feature_segments[identifier]:
                            raise ValueError(
                                f"GFF3 line {line_number}: duplicate segment coordinates for "
                                f"feature ID {identifier!r}."
                            )
                        feature_segments[identifier].add(segment)
                    else:
                        feature_ids.add(identifier)
                        feature_signatures[identifier] = signature
                        feature_segments[identifier] = {segment}
                        parent_graph[identifier] = set(parents)
                referenced_parents.update(parents)
            else:
                attributes = _parse_gtf_attributes(raw_attributes, line_number)
                if "gene_id" in attributes:
                    gene_ids.add(attributes["gene_id"])
                if "transcript_id" in attributes:
                    transcript_ids.add(attributes["transcript_id"])
            current_bounds = feature_bounds.get(seqid)
            feature_bounds[seqid] = (
                min(start, current_bounds[0]) if current_bounds else start,
                max(end, current_bounds[1]) if current_bounds else end,
            )
            features += 1
            feature_counts[feature_type] += 1
            strand_counts[strand] += 1
            seqids.add(seqid)

    if annotation_format == "gff3" and not gff_version_seen:
        raise ValueError("GFF3 file is missing the required '##gff-version 3' directive.")
    if annotation_format == "gff3":
        for seqid, (region_start, region_end) in sequence_regions.items():
            bounds = feature_bounds.get(seqid)
            if bounds and (bounds[0] < region_start or bounds[1] > region_end):
                raise ValueError(
                    f"GFF3 features on {seqid!r} extend outside the declared sequence-region."
                )
        missing_parents = sorted(referenced_parents - feature_ids)
        if missing_parents:
            preview = ", ".join(missing_parents[:10])
            raise ValueError(f"GFF3 contains unresolved Parent IDs: {preview}.")
        if _has_parent_cycle(parent_graph):
            raise ValueError("GFF3 Parent relationships contain a cycle.")

    return {
        "status": "valid",
        "format": annotation_format,
        "source_file": path.name,
        "source_sha256": sha256_file(path),
        "assembly_accession": assembly_accession,
        "reference_fasta_sha256": reference["fasta_sha256"],
        "features": features,
        "feature_type_counts": dict(sorted(feature_counts.items())),
        "cds_features": cds_features,
        "strand_counts": dict(sorted(strand_counts.items())),
        "seqids": sorted(seqids),
        "gff3_feature_ids": len(feature_ids) if annotation_format == "gff3" else None,
        "gff3_discontinuous_features": (
            sum(len(segments) > 1 for segments in feature_segments.values())
            if annotation_format == "gff3" else None
        ),
        "gtf_gene_ids": len(gene_ids) if annotation_format == "gtf" else None,
        "gtf_transcript_ids": len(transcript_ids) if annotation_format == "gtf" else None,
        "sequence_region_directives": len(sequence_regions),
        "embedded_fasta_present": embedded_fasta,
        "coordinate_convention": "1-based closed",
        "limitations": [
            "This validates structural syntax, basic coordinates and reference contig compatibility only.",
            "It does not establish annotation biological accuracy, transcript completeness or source licensing.",
            "GFF3 discontinuous features may repeat an ID when seqid, type, strand and Parent relationships remain consistent; Parent resolution and cycles are checked, but ontology semantics are not validated.",
            "GTF gene/transcript identifiers are counted but their biological hierarchy is not inferred.",
            "No variant consequence, pathogenicity, clinical or treatment interpretation is performed.",
        ],
    }
