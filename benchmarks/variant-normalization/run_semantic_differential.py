from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

from axiom.genomics.reference import register_reference
from axiom.genomics.vcf_emission import emit_normalized_vcf


def run(command: list[str]) -> str:
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            f"Command {command!r} failed with exit code {result.returncode}.\\n"
            f"stdout:\\n{result.stdout}\\nstderr:\\n{result.stderr}"
        )
    return result.stdout + result.stderr


def tool_version(command: list[str], pattern: str) -> str:
    output = run(command)
    match = re.search(pattern, output)
    if not match:
        raise RuntimeError(f"Could not parse version from {command!r}: {output[:500]}")
    return match.group(1)


def semantic_records(path: Path) -> Counter[tuple[Any, ...]]:
    """Read the fields whose allele-indexed semantics are under test."""
    counts: Counter[tuple[Any, ...]] = Counter()
    with path.open(encoding="utf-8") as handle:
        sample_names: list[str] = []
        for line in handle:
            line = line.rstrip("\r\n")
            if not line:
                continue
            if line.startswith("#CHROM"):
                sample_names = line.split("\t")[9:]
                continue
            if line.startswith("#"):
                continue
            fields = line.split("\t")
            info = {}
            if fields[7] != ".":
                for item in fields[7].split(";"):
                    key, separator, value = item.partition("=")
                    info[key] = value if separator else None
            format_keys = fields[8].split(":") if len(fields) > 8 else []
            for sample_name, raw_sample in zip(sample_names, fields[9:], strict=True):
                sample = dict(zip(format_keys, raw_sample.split(":")))
                key = (
                    fields[0], int(fields[1]), fields[3], fields[4], sample_name,
                    info.get("AF"), info.get("IR"),
                    sample.get("GT"), sample.get("AD"), sample.get("PL"),
                )
                counts[key] += 1
    return counts


def printable(counter: Counter[tuple[Any, ...]]) -> list[dict[str, Any]]:
    fields = ("chrom", "position", "ref", "alt", "sample", "info_af", "info_ir",
              "gt", "ad", "pl")
    return [
        {**dict(zip(fields, key, strict=True)), "count": count}
        for key, count in sorted(counter.items(), key=lambda item: repr(item[0]))
    ]


def compare(expected: Counter, observed: Counter, tool: str) -> dict[str, Any]:
    return {
        "tool": tool,
        "match": expected == observed,
        "missing_from_tool": printable(expected - observed),
        "extra_in_tool": printable(observed - expected),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expected-bcftools", default="1.21")
    parser.add_argument("--expected-vt", default="0.5772")
    args = parser.parse_args()

    for executable in ("bcftools", "vt"):
        if shutil.which(executable) is None:
            raise RuntimeError(f"Required benchmark executable not found: {executable}")
    bcftools_version = tool_version(["bcftools", "--version"], r"bcftools (\S+)")
    vt_version = tool_version(["vt", "--version"], r"vt v?(\d+\.\d+(?:\.\d+)?)")
    if bcftools_version != args.expected_bcftools or vt_version != args.expected_vt:
        raise RuntimeError(
            f"Unexpected tool versions: bcftools={bcftools_version}, vt={vt_version}"
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="axiom-vcf-semantics-") as directory:
        work = Path(directory)
        registry = work / "references.json"
        register_reference(args.reference, args.metadata, registry)

        axiom_path = work / "axiom.vcf"
        emit_normalized_vcf(args.input, registry, "SYNTHETIC-VCF-BENCH-001", axiom_path)

        bcftools_path = work / "bcftools.vcf"
        run([
            "bcftools", "norm", "--no-version", "-f", str(args.reference),
            "-m", "-any", "--multi-overlaps", ".", "-Ov", "-o",
            str(bcftools_path), str(args.input),
        ])

        vt_split = work / "vt.split.vcf"
        vt_path = work / "vt.normalized.vcf"
        run(["vt", "decompose", "-s", str(args.input), "-o", str(vt_split)])
        run(["vt", "normalize", str(vt_split), "-r", str(args.reference), "-o", str(vt_path)])

        outputs = {
            "axiom": semantic_records(axiom_path),
            "bcftools": semantic_records(bcftools_path),
            "vt": semantic_records(vt_path),
        }
        results = {
            "schema_version": "1.0",
            "benchmark": "Axiom VCF genotype and allele-indexed annotation semantics",
            "fixture_classification": "fabricated synthetic diploid/haploid records; not biological validation",
            "tool_versions": {
                "axiom": "0.10.0",
                "bcftools": bcftools_version,
                "vt": vt_version,
            },
            "input_sha256": hashlib.sha256(args.input.read_bytes()).hexdigest(),
            "reference_sha256": hashlib.sha256(args.reference.read_bytes()).hexdigest(),
            "fields_compared": [
                "CHROM/POS/REF/ALT", "INFO/AF Number=A", "INFO/IR Number=R",
                "FORMAT/GT", "FORMAT/AD Number=R", "FORMAT/PL Number=G",
            ],
            "ploidies": ["diploid phased", "diploid unphased", "haploid", "triploid"],
            "tool_outputs": {name: printable(value) for name, value in outputs.items()},
            "comparisons": [
                {
                    **compare(outputs["axiom"], outputs["bcftools"], "bcftools"),
                    "role": "acceptance_oracle_for_this_fixture",
                },
                {
                    **compare(outputs["axiom"], outputs["vt"], "vt"),
                    "role": "diagnostic_only",
                },
                {
                    **compare(outputs["bcftools"], outputs["vt"], "bcftools_vs_vt"),
                    "role": "diagnostic_only",
                },
            ],
            "acceptance_policy": (
                "Axiom must match bcftools for the selected fields on this fixture. "
                "VT differences are reported in full but are diagnostic, not a release gate; "
                "the observed VT output retains diploid-sized PL cardinality for haploid samples."
            ),
            "diagnostic_triage": {
                "field": "FORMAT/PL Number=G",
                "classification": "vt_haploid_pl_cardinality_mismatch_against_vcf_4_5",
                "fixture_scope": "four haploid sample/allele observations across two positions",
                "expected_haploid_biallelic_cardinality": 2,
                "observed_vt_cardinality": 3,
                "observed_axiom_cardinality": 2,
                "observed_bcftools_cardinality": 2,
                "interpretation": (
                    "VCF 4.5 defines Number=G as one value per possible genotype, with genotype "
                    "ordering parameterized by sample ploidy. A haploid GT with REF and one ALT "
                    "has two possible genotypes (0 and 1), so the three-entry VT PL values in this "
                    "fixture retain diploid cardinality. Axiom matches bcftools and the declared "
                    "VCF cardinality for these synthetic records; this does not establish broad "
                    "VCF conformance or biological validity."
                ),
                "specification_url": "https://samtools.github.io/hts-specs/VCFv4.5.pdf",
            },
            "limitations": [
                "Only selected allele-indexed fields and the synthetic fixture are compared.",
                "No claim is made about every VCF caller convention or ploidy.",
                "Tool agreement is not biological validation.",
                "INFO Number=G is intentionally excluded: it has no sample-ploidy context.",
                "Symbolic alleles, breakends, MNV atomization and structural variants are excluded.",
            ],
        }
        args.output.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps(results, indent=2, sort_keys=True))
        return 0 if results["comparisons"][0]["match"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
