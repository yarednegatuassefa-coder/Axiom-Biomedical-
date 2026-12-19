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

from axiom.genomics.reference import register_reference
from axiom.genomics.vcf_emission import emit_normalized_vcf


def run(command: list[str]) -> str:
    completed = subprocess.run(command, check=True, capture_output=True, text=True)
    return completed.stdout + completed.stderr


def version(command: list[str], pattern: str) -> str:
    output = run(command)
    match = re.search(pattern, output)
    if not match:
        raise RuntimeError(f"Could not parse version from {command!r}: {output[:500]}")
    return match.group(1)


def variant_keys(path: Path) -> Counter[tuple[str, int, str, str]]:
    keys: Counter[tuple[str, int, str, str]] = Counter()
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line or line.startswith("#"):
                continue
            fields = line.rstrip("\r\n").split("\t")
            for alternate in fields[4].split(","):
                keys[(fields[0], int(fields[1]), fields[3], alternate)] += 1
    return keys


def printable(counter: Counter[tuple[str, int, str, str]]) -> list[dict[str, object]]:
    return [
        {"chrom": key[0], "position": key[1], "ref": key[2], "alt": key[3], "count": count}
        for key, count in sorted(counter.items())
    ]


def compare(name: str, expected: Counter, observed: Counter) -> dict[str, object]:
    missing = expected - observed
    extra = observed - expected
    return {
        "tool": name,
        "match": not missing and not extra,
        "missing_from_tool": printable(missing),
        "extra_in_tool": printable(extra),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expected-bcftools", default="1.21")
    parser.add_argument("--expected-vt", default="0.57721")
    args = parser.parse_args()

    for executable in ("bcftools", "vt"):
        if shutil.which(executable) is None:
            raise RuntimeError(f"Required benchmark executable not found: {executable}")

    bcftools_version = version(["bcftools", "--version"], r"bcftools (\S+)")
    vt_version = version(["vt", "--version"], r"vt v?(\d+\.\d+(?:\.\d+)?)")
    if bcftools_version != args.expected_bcftools:
        raise RuntimeError(
            f"bcftools version mismatch: expected {args.expected_bcftools}, got {bcftools_version}"
        )
    if vt_version != args.expected_vt:
        raise RuntimeError(f"vt version mismatch: expected {args.expected_vt}, got {vt_version}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="axiom-vcf-benchmark-") as temp_dir:
        work = Path(temp_dir)
        registry = work / "reference-registry.json"
        register_reference(args.reference, args.metadata, registry)

        axiom_vcf = work / "axiom.vcf"
        emit_normalized_vcf(
            args.input, registry, "SYNTHETIC-VCF-BENCH-001", axiom_vcf
        )

        bcftools_vcf = work / "bcftools.vcf"
        run([
            "bcftools", "norm", "--no-version", "-f", str(args.reference),
            "-m", "-any", "--multi-overlaps", ".", "-Ov",
            "-o", str(bcftools_vcf), str(args.input),
        ])

        vt_decomposed = work / "vt.decomposed.vcf"
        vt_vcf = work / "vt.normalized.vcf"
        run(["vt", "decompose", "-s", str(args.input), "-o", str(vt_decomposed)])
        run([
            "vt", "normalize", str(vt_decomposed),
            "-r", str(args.reference), "-o", str(vt_vcf),
        ])

        axiom_keys = variant_keys(axiom_vcf)
        bcftools_keys = variant_keys(bcftools_vcf)
        vt_keys = variant_keys(vt_vcf)
        results = {
            "schema_version": "1.0",
            "benchmark": "Axiom normalized VCF differential comparison",
            "fixture_classification": "fabricated synthetic repeat; not biological validation",
            "tool_versions": {
                "axiom": "0.10.0",
                "bcftools": bcftools_version,
                "vt": vt_version,
            },
            "reference": {
                "file": args.reference.name,
                "sha256": hashlib.sha256(args.reference.read_bytes()).hexdigest(),
            },
            "input": {
                "file": args.input.name,
                "sha256": hashlib.sha256(args.input.read_bytes()).hexdigest(),
            },
            "normalized_variant_sets": {
                "axiom": printable(axiom_keys),
                "bcftools": printable(bcftools_keys),
                "vt": printable(vt_keys),
            },
            "comparisons": [
                compare("bcftools", axiom_keys, bcftools_keys),
                compare("vt", axiom_keys, vt_keys),
                compare("bcftools_vs_vt", bcftools_keys, vt_keys),
            ],
            "scope": [
                "Comparison is limited to normalized CHROM/POS/REF/ALT tuples.",
                "Genotype and INFO/FORMAT semantics are not compared by this harness.",
                "Symbolic alleles, breakends, MNV atomization and structural",
                "variants are out of scope.",
                "Agreement on fabricated fixtures is not biological validation.",
            ],
        }
        args.output.write_text(
            json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        print(json.dumps(results, indent=2, sort_keys=True))
        return 0 if all(item["match"] for item in results["comparisons"]) else 2


if __name__ == "__main__":
    raise SystemExit(main())
