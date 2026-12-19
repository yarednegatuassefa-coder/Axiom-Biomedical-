from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any

from axiom.genomics.reference import sha256_file
from axiom.genomics.vcf import _open_vcf, parse_vcf_header, parse_vcf_record

TRANSITIONS = {("A", "G"), ("G", "A"), ("C", "T"), ("T", "C")}


def _genotype_alleles(value: str, alternate_count: int, sample: str, line_number: int) -> tuple[list[int | None], bool]:
    tokens = re.split(r"[/|]", value)
    if not tokens or any(token == "" for token in tokens):
        raise ValueError(f"Malformed GT for sample {sample!r} at VCF line {line_number}.")
    alleles: list[int | None] = []
    for token in tokens:
        if token == ".":
            alleles.append(None)
            continue
        try:
            allele = int(token)
        except ValueError as exc:
            raise ValueError(f"Invalid GT allele for sample {sample!r} at VCF line {line_number}.") from exc
        if not 0 <= allele <= alternate_count:
            raise ValueError(f"GT allele index out of range for sample {sample!r} at VCF line {line_number}.")
        alleles.append(allele)
    complete = all(allele is not None for allele in alleles)
    return alleles, complete


def inspect_vcf_cohort_qc(path: Path, max_records: int = 1_000_000) -> dict[str, Any]:
    """Calculate descriptive genotype call-rate, allele-frequency and Ti/Tv metrics."""
    resolved = path.expanduser().resolve(strict=True)
    if not 1 <= max_records <= 5_000_000:
        raise ValueError("max_records must be between 1 and 5,000,000.")
    sample_stats: dict[str, dict[str, Any]] = {}
    variants: list[dict[str, Any]] = []
    total_called_genotypes = total_missing_genotypes = total_called_alleles = total_expected_alleles = 0
    transitions = transversions = filtered_records = record_count = 0

    with _open_vcf(resolved) as handle:
        header, rows = parse_vcf_header(iter(handle))
        if not header.samples:
            raise ValueError("Cohort QC requires VCF sample columns.")
        sample_stats = {
            sample: {
                "sample_id": sample,
                "total_variants": 0,
                "called_genotypes": 0,
                "missing_or_partial_genotypes": 0,
                "diploid_calls": 0,
                "heterozygous_diploid_calls": 0,
                "called_alleles": 0,
                "ploidy_counts": Counter(),
            }
            for sample in header.samples
        }
        for line_number, line in rows:
            record = parse_vcf_record(line, line_number, header)
            record_count += 1
            if record_count > max_records:
                raise ValueError(f"VCF record count exceeds configured limit ({max_records}).")
            if record.filters and record.filters != ("PASS",):
                filtered_records += 1
            allele_counts = [0] * (len(record.alternates) + 1)
            genotype_counts: Counter[str] = Counter()
            called_genotypes = missing_genotypes = called_alleles = expected_alleles = 0
            hom_ref = het_diploid = hom_alt = non_diploid = 0

            for sample, data in record.samples.items():
                raw_gt = data.get("GT")
                if raw_gt is None:
                    raise ValueError(f"VCF FORMAT lacks GT at line {line_number}.")
                alleles, complete = _genotype_alleles(
                    raw_gt, len(record.alternates), sample, line_number
                )
                stats = sample_stats[sample]
                stats["total_variants"] += 1
                stats["ploidy_counts"][str(len(alleles))] += 1
                expected_alleles += len(alleles)
                stats["called_alleles"] += sum(allele is not None for allele in alleles)
                for allele in alleles:
                    if allele is not None:
                        allele_counts[allele] += 1
                        called_alleles += 1
                if not complete:
                    missing_genotypes += 1
                    stats["missing_or_partial_genotypes"] += 1
                    continue
                called_genotypes += 1
                stats["called_genotypes"] += 1
                ordered = tuple(sorted(int(allele) for allele in alleles if allele is not None))
                genotype_counts["/".join(str(allele) for allele in ordered)] += 1
                if len(ordered) == 2:
                    stats["diploid_calls"] += 1
                    if ordered[0] == ordered[1] == 0:
                        hom_ref += 1
                    elif ordered[0] == ordered[1]:
                        hom_alt += 1
                    else:
                        het_diploid += 1
                        stats["heterozygous_diploid_calls"] += 1
                else:
                    non_diploid += 1

            total_called_genotypes += called_genotypes
            total_missing_genotypes += missing_genotypes
            total_called_alleles += called_alleles
            total_expected_alleles += expected_alleles
            frequencies = [
                {
                    "allele": record.reference if index == 0 else record.alternates[index - 1],
                    "allele_index": index,
                    "count": count,
                    "frequency": count / called_alleles if called_alleles else None,
                }
                for index, count in enumerate(allele_counts)
            ]
            for alternate in record.alternates:
                if len(record.reference) == 1 and len(alternate) == 1 and alternate not in {"*", "."}:
                    if (record.reference, alternate) in TRANSITIONS:
                        transitions += 1
                    else:
                        transversions += 1
            variants.append({
                "variant_id": record.identifier or f"line:{record.line_number}",
                "chrom": record.chrom,
                "position": record.position,
                "reference": record.reference,
                "alternates": list(record.alternates),
                "quality": record.quality,
                "filters": list(record.filters),
                "sample_count": len(header.samples),
                "called_genotypes": called_genotypes,
                "missing_or_partial_genotypes": missing_genotypes,
                "genotype_call_rate": called_genotypes / len(header.samples),
                "allele_counts": frequencies,
                "diploid_homozygous_reference": hom_ref,
                "diploid_heterozygous": het_diploid,
                "diploid_homozygous_alternate": hom_alt,
                "non_diploid_called_genotypes": non_diploid,
                "genotype_counts": dict(sorted(genotype_counts.items())),
            })

    for stats in sample_stats.values():
        total = stats["total_variants"]
        stats["genotype_call_rate"] = stats["called_genotypes"] / total if total else None
        stats["diploid_heterozygosity_rate"] = (
            stats["heterozygous_diploid_calls"] / stats["diploid_calls"]
            if stats["diploid_calls"] else None
        )
        stats["allele_call_rate"] = (
            stats["called_alleles"] / (sum(int(ploidy) * count for ploidy, count in stats["ploidy_counts"].items()))
            if total else None
        )
        stats["ploidy_counts"] = dict(sorted(stats["ploidy_counts"].items(), key=lambda item: int(item[0])))

    return {
        "status": "complete",
        "source": resolved.name,
        "sha256": sha256_file(resolved),
        "samples": len(header.samples),
        "variants": record_count,
        "filtered_records": filtered_records,
        "called_genotypes": total_called_genotypes,
        "missing_or_partial_genotypes": total_missing_genotypes,
        "overall_genotype_call_rate": (
            total_called_genotypes / (record_count * len(header.samples))
            if record_count else None
        ),
        "called_alleles": total_called_alleles,
        "expected_alleles": total_expected_alleles,
        "overall_allele_call_rate": (
            total_called_alleles / total_expected_alleles if total_expected_alleles else None
        ),
        "transition_alleles": transitions,
        "transversion_alleles": transversions,
        "ti_tv_ratio": transitions / transversions if transversions else None,
        "sample_metrics": list(sample_stats.values()),
        "variant_metrics": variants,
        "limitations": [
            "Descriptive cohort QC only; no sample exclusion thresholds or automated filtering are applied.",
            "Heterozygosity is calculated only for complete diploid genotypes; haploid and other ploidy calls are reported separately.",
            "Allele frequencies are calculated from observed non-missing alleles and are not ancestry-adjusted.",
            "Hardy-Weinberg equilibrium, relatedness, population structure, sex checks and batch effects are not assessed.",
            "No pathogenicity or clinical interpretation is performed.",
        ],
    }
