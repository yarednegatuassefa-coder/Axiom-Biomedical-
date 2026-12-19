from __future__ import annotations

import itertools
import json
import math
import os
import tempfile
from pathlib import Path
from typing import Any

from axiom.genomics.reference import fetch_reference_sequence, load_reference, sha256_file
from axiom.genomics.variant_normalization import normalize_allele
from axiom.genomics.vcf import (
    SYMBOLIC_ALT,
    _open_vcf,
    parse_vcf_header,
    parse_vcf_record,
)


def _genotype_order(allele_count: int, ploidy: int) -> list[tuple[int, ...]]:
    if ploidy < 1:
        raise ValueError("Number=G remapping requires a positive genotype ploidy.")
    count = math.comb(allele_count + ploidy - 1, ploidy)
    if count > 1_000_000:
        raise ValueError("Number=G remapping exceeds the one-million-genotype safety limit.")
    return sorted(
        itertools.combinations_with_replacement(range(allele_count), ploidy),
        key=lambda genotype: tuple(reversed(genotype)),
    )


def _remap_cardinality(
    raw: str, number: str, alt_index: int, alt_count: int, ploidy: int | None = None
) -> str:
    if raw == "." or number not in {"A", "R", "G"}:
        return raw
    values = raw.split(",")
    if number == "A":
        return values[alt_index - 1]
    if number == "R":
        return ",".join((values[0], values[alt_index]))
    if ploidy is None:
        raise ValueError("Cannot safely remap FORMAT Number=G without a sample GT ploidy.")
    original_order = _genotype_order(alt_count + 1, ploidy)
    biallelic_order = _genotype_order(2, ploidy)
    if len(values) != len(original_order):
        raise ValueError(
            f"Number=G cardinality mismatch during emission: expected {len(original_order)}, "
            f"observed {len(values)}."
        )
    index_by_genotype = {genotype: index for index, genotype in enumerate(original_order)}
    projected: list[str] = []
    for genotype in biallelic_order:
        original_genotype = tuple(sorted(alt_index if allele == 1 else 0 for allele in genotype))
        projected.append(values[index_by_genotype[original_genotype]])
    return ",".join(projected)


def _remap_gt(value: str, alt_index: int, alt_count: int) -> str:
    if value == ".":
        return value
    separator = "|" if "|" in value else "/"
    remapped: list[str] = []
    for allele in value.split(separator):
        if allele == ".":
            remapped.append(".")
            continue
        index = int(allele)
        if index == 0:
            remapped.append("0")
        elif index == alt_index:
            remapped.append("1")
        elif index <= alt_count:
            remapped.append(".")
        else:
            raise ValueError(f"GT allele index {index} is outside 0..{alt_count}.")
    return separator.join(remapped)


def _split_info(raw: str, header: Any, alt_index: int, alt_count: int) -> str:
    if raw == ".":
        return raw
    output: list[str] = []
    for item in raw.split(";"):
        key, separator, value = item.partition("=")
        definition = header.info[key]
        if definition.number == "G" and value != ".":
            raise ValueError(
                f"INFO/{key} declares Number=G; ploidy is not defined for INFO and cannot be "
                "safely projected."
            )
        if definition.number in {"A", "R"} and separator:
            value = _remap_cardinality(value, definition.number, alt_index, alt_count)
            output.append(f"{key}={value}")
        else:
            output.append(item)
    return ";".join(output)


def _split_sample(
    raw: str, format_keys: tuple[str, ...], header: Any, alt_index: int, alt_count: int,
    sample_name: str,
) -> str:
    values = raw.split(":")
    if len(values) != len(format_keys):
        raise ValueError(f"Sample {sample_name!r} FORMAT value count mismatch during emission.")
    data = dict(zip(format_keys, values, strict=True))
    ploidy: int | None = None
    if "GT" in data:
        gt = data["GT"]
        ploidy = len(gt.replace("|", "/").split("/")) if gt != "." else 1
        data["GT"] = _remap_gt(gt, alt_index, alt_count)
    for key in format_keys:
        if key == "GT" or data[key] == ".":
            continue
        definition = header.formats[key]
        if definition.number == "G":
            data[key] = _remap_cardinality(
                data[key], "G", alt_index, alt_count, ploidy
            )
        elif definition.number in {"A", "R"}:
            data[key] = _remap_cardinality(
                data[key], definition.number, alt_index, alt_count
            )
    return ":".join(data[key] for key in format_keys)


def emit_normalized_vcf(
    vcf_path: Path,
    registry_path: Path,
    assembly_accession: str,
    output_path: Path,
    provenance_path: Path | None = None,
) -> dict[str, Any]:
    """Write split, reference-normalized biallelic records with explicit provenance.

    Unsupported cardinalities are rejected rather than copied into a potentially
    misleading record. Existing output paths are never overwritten.
    """
    source = vcf_path.expanduser().resolve(strict=True)
    output = output_path.expanduser().resolve()
    provenance = (
        provenance_path.expanduser().resolve()
        if provenance_path is not None
        else output.with_suffix(output.suffix + ".provenance.json")
    )
    if output in {source, provenance} or provenance == source:
        raise ValueError("Input, VCF output and provenance paths must be distinct.")
    if output.exists() or provenance.exists():
        raise FileExistsError("Refusing to overwrite an existing VCF or provenance output.")
    reference = load_reference(registry_path, assembly_accession)
    contigs = {item["name"] for item in reference["contigs"]}
    source_sha256 = sha256_file(source)
    emitted = 0
    records_seen = 0
    provenance_records: list[dict[str, Any]] = []
    output.parent.mkdir(parents=True, exist_ok=True)
    provenance.parent.mkdir(parents=True, exist_ok=True)
    vcf_temp: str | None = None
    provenance_temp: str | None = None
    try:
        with _open_vcf(source) as input_handle:
            header_lines: list[str] = []
            for raw in input_handle:
                header_lines.append(raw.rstrip("\r\n"))
                if header_lines[-1].startswith("#CHROM\t"):
                    break
            header, _ = parse_vcf_header(iter(header_lines))
            with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", newline="\n", dir=output.parent, delete=False
            ) as output_handle:
                vcf_temp = output_handle.name
                output_handle.write("\n".join(header_lines) + "\n")
                for line_number, raw in enumerate(input_handle, start=len(header_lines) + 1):
                    line = raw.rstrip("\r\n")
                    if not line or line.startswith("#"):
                        raise ValueError(
                            f"Blank lines or additional headers are not permitted in VCF body "
                            f"(line {line_number})."
                        )
                    record = parse_vcf_record(line, line_number, header)
                    records_seen += 1
                    if record.chrom not in contigs:
                        raise ValueError(
                            f"VCF contig {record.chrom!r} is absent from reference "
                            f"{assembly_accession!r}."
                        )
                    observed_ref = fetch_reference_sequence(
                        reference, record.chrom, record.position - 1,
                        record.position - 1 + len(record.reference),
                    )
                    if observed_ref != record.reference:
                        raise ValueError(
                            f"REF mismatch at {record.chrom}:{record.position}: "
                            f"VCF={record.reference}, reference={observed_ref or '<out-of-range>'}."
                        )
                    if not record.alternates:
                        output_handle.write(line + "\n")
                        continue
                    for alt_index, alternate in enumerate(record.alternates, start=1):
                        if alternate == "*" or SYMBOLIC_ALT.fullmatch(alternate):
                            normalized = {
                                "position": record.position,
                                "reference": record.reference,
                                "alternate": alternate,
                                "changed": False,
                                "status": "not_normalized_symbolic_or_spanning_deletion",
                            }
                        else:
                            normalized = normalize_allele(
                                reference, record.chrom, record.position,
                                record.reference, alternate,
                            )
                        fields = line.split("\t")
                        fields[1] = str(normalized["position"])
                        fields[3] = normalized["reference"]
                        fields[4] = normalized["alternate"]
                        fields[7] = _split_info(fields[7], header, alt_index, len(record.alternates))
                        if header.samples:
                            format_keys = tuple(fields[8].split(":"))
                            fields[9:] = [
                                _split_sample(
                                    sample, format_keys, header, alt_index,
                                    len(record.alternates), sample_name,
                                )
                                for sample_name, sample in zip(
                                    header.samples, fields[9:], strict=True
                                )
                            ]
                        output_handle.write("\t".join(fields) + "\n")
                        emitted += 1
                        provenance_records.append({
                            "output_record_index": emitted,
                            "source_vcf_sha256": source_sha256,
                            "source_line_number": line_number,
                            "source_record": line,
                            "source_alt_index_1_based": alt_index,
                            "assembly_accession": assembly_accession,
                            "reference_fasta_sha256": reference["fasta_sha256"],
                            "normalized": normalized,
                        })
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", newline="\n", dir=provenance.parent, delete=False
        ) as provenance_handle:
            provenance_temp = provenance_handle.name
            json.dump({
                "schema_version": "1.0",
                "algorithm": "axiom-minimal-left-align-v1",
                "source_vcf": source.name,
                "source_vcf_sha256": source_sha256,
                "assembly_accession": assembly_accession,
                "reference_fasta_sha256": reference["fasta_sha256"],
                "records_seen": records_seen,
                "records_emitted": emitted,
                "records": provenance_records,
                "limitations": [
                    "Each source ALT is emitted as a separate biallelic record.",
                    "GT alleles belonging to other ALT alleles become missing, not reference.",
                    "Number=A, Number=R and FORMAT Number=G fields are projected to the selected allele.",
                    "INFO Number=G is rejected because INFO has no sample ploidy context.",
                    ("Fixed-number and Number=. annotations are retained unchanged; their biological "
                    "meaning must be reviewed before downstream use."),
                    "Symbolic and spanning-deletion alleles are split but not normalized.",
                    "Breakends remain unsupported by the VCF parser.",
                    "This output is not a substitute for benchmarking against bcftools norm or vt.",
                ],
            }, provenance_handle, indent=2, sort_keys=True)
            provenance_handle.write("\n")
        if output.exists() or provenance.exists():
            raise FileExistsError("An output path appeared during emission; refusing to overwrite it.")
        os.replace(vcf_temp, output)
        vcf_temp = None
        os.replace(provenance_temp, provenance)
        provenance_temp = None
    finally:
        for temporary in (vcf_temp, provenance_temp):
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)
    return {
        "status": "completed",
        "output_vcf": str(output),
        "provenance_json": str(provenance),
        "source_vcf_sha256": source_sha256,
        "reference_fasta_sha256": reference["fasta_sha256"],
        "records_seen": records_seen,
        "records_emitted": emitted,
        "assembly_accession": assembly_accession,
        "limitations": [
            "Software output has not yet been benchmarked against bcftools norm or vt.",
            "Fixed-number and Number=. annotations are retained unchanged and require semantic review.",
            "Emission does not establish biological validity or clinical significance.",
        ],
    }
