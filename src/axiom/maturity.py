"""Evidence-based engineering maturity inventory for Axiom.

This registry reports traceable evidence declarations, not a quality score.
Test-file mappings mean tests exist; they do not imply that tests passed.
"""
from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

MATURITY_RECORDS: tuple[dict[str, Any], ...] = (
    {
        "id": "sequence_qc",
        "name": "Sequence QC",
        "implementation": "implemented",
        "test_files": ["test_genomics_sequences.py"],
        "benchmark_evidence": "synthetic_regression",
        "scientific_validation": "not_independently_validated",
        "known_boundary": "No clinical interpretation; biological fixture validation remains open.",
    },
    {
        "id": "alignment",
        "name": "Pairwise alignment",
        "implementation": "implemented",
        "test_files": ["test_genomics_alignment.py"],
        "benchmark_evidence": "biopython_1_85_differential_15376_comparisons",
        "benchmark_artifacts": ["axiom-alignment-differential-benchmark"],
        "scientific_validation": "not_independently_validated",
        "known_boundary": "Short-sequence reference algorithms; not a production-scale mapper.",
    },
    {
        "id": "vcf",
        "name": "VCF structural inspection and cohort QC",
        "implementation": "implemented",
        "test_files": ["test_genomics_vcf.py", "test_variant_qc.py"],
        "benchmark_evidence": "synthetic_regression",
        "scientific_validation": "not_independently_validated",
        "known_boundary": "Caller, ploidy and edge-case coverage remains incomplete.",
    },
    {
        "id": "reference",
        "name": "Reference registry and REF validation",
        "implementation": "implemented",
        "test_files": ["test_genomics_reference.py"],
        "benchmark_evidence": "synthetic_regression",
        "scientific_validation": "not_independently_validated",
        "known_boundary": "Local gzip cache indexing is supported; remote registration, BGZF virtual-offset access and alternate-contig mapping remain open.",
    },
    {
        "id": "variant_normalization",
        "name": "Variant normalization and VCF emission",
        "implementation": "implemented",
        "test_files": ["test_genomics_variant_normalization.py", "test_genomics_vcf_emission.py"],
        "benchmark_evidence": "bcftools_vt_differential_synthetic",
        "benchmark_artifacts": ["axiom-vcf-differential-benchmarks"],
        "scientific_validation": "not_independently_validated",
        "known_boundary": "Independent biological fixtures and broader caller/ploidy cases remain open.",
    },
    {
        "id": "annotation",
        "name": "Annotation parsing and resource registry",
        "implementation": "implemented",
        "test_files": ["test_genomics_annotation_parser.py", "test_genomics_annotation_resources.py"],
        "benchmark_evidence": "synthetic_regression",
        "scientific_validation": "not_independently_validated",
        "known_boundary": "Full GFF3/GTF conformance and transcript integrity are not established.",
    },
    {
        "id": "variant_feature_overlap",
        "name": "Variant-to-feature overlap",
        "implementation": "implemented",
        "test_files": ["test_variant_features.py"],
        "benchmark_evidence": "synthetic_regression",
        "scientific_validation": "not_independently_validated",
        "known_boundary": "Overlap mapping is not consequence prediction.",
    },
    {
        "id": "omics_matrix_qc",
        "name": "Omics count-matrix QC",
        "implementation": "implemented",
        "test_files": ["test_omics_matrix_qc.py"],
        "benchmark_evidence": "synthetic_regression",
        "scientific_validation": "not_independently_validated",
        "known_boundary": "Descriptive QC only; no normalization or differential expression inference.",
    },
    {
        "id": "omics_design",
        "name": "Omics study-design validation",
        "implementation": "implemented",
        "test_files": ["test_omics_design.py"],
        "benchmark_evidence": "synthetic_regression",
        "scientific_validation": "not_independently_validated",
        "known_boundary": "Structural design checks do not establish causal or biological validity.",
    },
    {
        "id": "meta_analysis",
        "name": "Effect-size meta-analysis",
        "implementation": "implemented",
        "test_files": ["test_meta_analysis.py"],
        "benchmark_evidence": "synthetic_regression",
        "scientific_validation": "not_independently_validated",
        "known_boundary": "Human review of estimand comparability and assumptions is required.",
    },
    {
        "id": "literature",
        "name": "Literature and evidence workspace",
        "implementation": "implemented",
        "test_files": ["test_literature.py"],
        "benchmark_evidence": "synthetic_regression",
        "scientific_validation": "not_applicable_software_workflow",
        "known_boundary": "Search execution and study screening require qualified human reviewers.",
    },
    {
        "id": "projects",
        "name": "Project and protocol governance",
        "implementation": "implemented",
        "test_files": ["test_projects.py"],
        "benchmark_evidence": "synthetic_regression",
        "scientific_validation": "not_applicable_software_workflow",
        "known_boundary": "Local governance primitives do not replace institutional approvals.",
    },
    {
        "id": "local_ai",
        "name": "Local scientific AI assistant",
        "implementation": "optional",
        "test_files": ["test_local_research_ai.py"],
        "benchmark_evidence": "synthetic_regression",
        "scientific_validation": "not_independently_validated",
        "known_boundary": "Evidence-grounded drafting aid only; outputs require expert review.",
    },
    {
        "id": "audit",
        "name": "Audit and reproducibility",
        "implementation": "implemented",
        "test_files": ["test_audit.py", "test_reproducibility.py"],
        "benchmark_evidence": "synthetic_regression",
        "scientific_validation": "not_applicable_software_workflow",
        "known_boundary": "Integrity records do not prove source truth or authorized use.",
    },
    {
        "id": "webapp",
        "name": "Local research workbench API",
        "implementation": "implemented",
        "test_files": ["test_webapp.py", "test_workbench.py"],
        "benchmark_evidence": "synthetic_integration",
        "scientific_validation": "not_applicable_software_workflow",
        "known_boundary": "Loopback-only local service; not hardened multi-user infrastructure.",
    },
    {
        "id": "public_portal",
        "name": "Public information portal security configuration",
        "implementation": "implemented",
        "test_files": ["test_portal_security.py"],
        "benchmark_evidence": "synthetic_configuration_regression",
        "scientific_validation": "not_applicable_software_workflow",
        "known_boundary": "Static information site only; deployment, DNS and production headers must be verified at the hosting edge.",
    },
    {
        "id": "release_engineering",
        "name": "Engineering release evidence and reproducible wheel build",
        "implementation": "implemented",
        "test_files": ["test_release_readiness.py"],
        "benchmark_evidence": "ci_release_gate_and_reproducible_build",
        "benchmark_artifacts": ["axiom-release-readiness", "axiom-reproducible-build"],
        "scientific_validation": "not_applicable_software_workflow",
        "known_boundary": "Same-environment wheel reproducibility is not cross-environment reproducibility or a complete dependency lock/SBOM.",
    },
    {
        "id": "supply_chain",
        "name": "Pinned Python dependencies and CycloneDX SBOM",
        "implementation": "implemented",
        "test_files": ["test_dependency_lock.py", "test_supply_chain.py"],
        "benchmark_evidence": "exact_pin_validation_and_cyclonedx_1_7_sbom",
        "benchmark_artifacts": ["axiom-supply-chain"],
        "scientific_validation": "not_applicable_software_workflow",
        "known_boundary": "Python 3.12 environment only; no package hashes, OS packages or external bioinformatics executables in the lock/SBOM.",
    },
)


def get_maturity_report() -> dict[str, Any]:
    """Return declared engineering evidence and transparent limitations."""
    tests_root = Path(__file__).resolve().parents[2] / "tests"
    checkout_available = tests_root.is_dir()
    records = []
    for item in MATURITY_RECORDS:
        missing = (
            [name for name in item["test_files"] if not (tests_root / name).is_file()]
            if checkout_available
            else []
        )
        mapping = (
            "not_in_source_checkout"
            if not checkout_available
            else "missing" if missing else "mapped"
        )
        test_evidence = []
        if checkout_available:
            for filename in item["test_files"]:
                path = tests_root / filename
                if not path.is_file():
                    continue
                try:
                    tree = ast.parse(path.read_text(encoding="utf-8"), filename=filename)
                except (OSError, UnicodeError, SyntaxError) as exc:
                    test_evidence.append({
                        "file": filename,
                        "functions": [],
                        "parse_error": type(exc).__name__,
                    })
                    continue
                functions = []
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                        functions.append({
                            "name": node.name,
                            "line": node.lineno,
                            "class": next(
                                (
                                    parent.name for parent in ast.walk(tree)
                                    if isinstance(parent, ast.ClassDef)
                                    and node in parent.body
                                ),
                                None,
                            ),
                        })
                test_evidence.append({
                    "file": filename,
                    "functions": sorted(functions, key=lambda entry: entry["line"]),
                    "parse_error": None,
                })
        function_count = sum(len(entry["functions"]) for entry in test_evidence)
        records.append({
            **item,
            "benchmark_artifacts": item.get("benchmark_artifacts", []),
            "test_mapping": mapping,
            "missing_test_files": missing,
            "test_evidence": test_evidence,
            "test_function_count": function_count,
            "test_function_mapping": (
                "mapped" if function_count else
                "no_test_functions_found" if checkout_available and not missing else
                "not_available"
            ),
            "test_result": "not_available_at_runtime",
            "test_pass_claimed": False,
        })
    return {
        "schema_version": "1.0",
        "method": "evidence_register_not_percentage_score",
        "summary": {
            "capabilities": len(records),
            "test_checkout_available": checkout_available,
            "with_test_mapping": sum(r["test_mapping"] == "mapped" for r in records),
            "missing_test_mappings": sum(r["test_mapping"] == "missing" for r in records),
            "mapped_test_functions": sum(r["test_function_count"] for r in records),
            "capabilities_with_test_functions": sum(r["test_function_count"] > 0 for r in records),
            "independently_validated": sum(
                r["scientific_validation"] == "independently_validated" for r in records
            ),
        },
        "records": records,
        "interpretation": (
            "A mapped test file is not evidence that tests passed. Runtime test results "
            "are not available from this endpoint. Synthetic regression and differential "
            "benchmarks are software evidence, not independent biological validation."
        ),
    }
