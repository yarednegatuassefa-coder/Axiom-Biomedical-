"""Normalize benchmark JSON reports into compact, machine-readable evidence."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def summarize_report(path: Path) -> dict[str, Any]:
    report = json.loads(path.read_text(encoding="utf-8"))
    raw_comparisons = report.get("comparisons", [])
    mismatch_count = int(report.get("mismatch_count", 0))
    if isinstance(raw_comparisons, list):
        acceptance = [
            item for item in raw_comparisons
            if item.get("role") != "diagnostic_only"
        ]
        diagnostic = [
            item for item in raw_comparisons
            if item.get("role") == "diagnostic_only"
        ]
        failed = [item for item in acceptance if not item.get("match", False)]
        diagnostic_mismatches = [
            item for item in diagnostic if not item.get("match", False)
        ]
        comparison_count = len(raw_comparisons)
        acceptance_count = len(acceptance)
        passed_acceptance = acceptance_count - len(failed)
        failed_acceptance = len(failed)
        mismatch_records = sum(
            len(item.get("missing_from_tool", [])) + len(item.get("extra_in_tool", []))
            for item in raw_comparisons
        ) + mismatch_count
    elif isinstance(raw_comparisons, int) and not isinstance(raw_comparisons, bool):
        comparison_count = raw_comparisons
        acceptance_count = raw_comparisons
        failed_acceptance = mismatch_count
        passed_acceptance = max(0, acceptance_count - failed_acceptance)
        diagnostic = []
        diagnostic_mismatches = []
        mismatch_records = mismatch_count
    else:
        raise TypeError(f"comparisons must be a list or integer in {path}")
    status = report.get("status")
    if status not in {"passed", "failed"}:
        status = "passed" if acceptance_count and not failed_acceptance else "failed"
    tool_versions = report.get("tool_versions", {})
    if not tool_versions and report.get("biopython_version"):
        tool_versions = {"biopython": report["biopython_version"]}
    fixture_classification = report.get("fixture_classification")
    if not fixture_classification and report.get("sequence_alphabet"):
        fixture_classification = "exhaustive_short_synthetic_sequences"
    return {
        "benchmark": report.get("benchmark", path.stem),
        "report_file": path.name,
        "status": status,
        "comparison_count": comparison_count,
        "acceptance_comparisons": acceptance_count,
        "passed_acceptance_comparisons": passed_acceptance,
        "failed_acceptance_comparisons": failed_acceptance,
        "diagnostic_comparisons": len(diagnostic),
        "diagnostic_mismatches": len(diagnostic_mismatches),
        "mismatch_records": mismatch_records,
        "tool_versions": tool_versions,
        "fixture_classification": fixture_classification or "synthetic_or_not_declared",
        "scope": report.get("scope", report.get("limitations", [])),
    }


def summarize_reports(paths: list[Path]) -> dict[str, Any]:
    if not paths:
        raise ValueError("At least one benchmark report is required")
    reports = [summarize_report(path) for path in paths]
    return {
        "schema_version": "1.0",
        "method": "normalized_benchmark_evidence_not_scientific_validation",
        "summary": {
            "reports": len(reports),
            "passed": sum(item["status"] == "passed" for item in reports),
            "failed": sum(item["status"] == "failed" for item in reports),
            "comparisons": sum(item["comparison_count"] for item in reports),
            "failed_acceptance_comparisons": sum(
                item["failed_acceptance_comparisons"] for item in reports
            ),
            "diagnostic_mismatches": sum(
                item["diagnostic_mismatches"] for item in reports
            ),
            "mismatch_records": sum(item["mismatch_records"] for item in reports),
        },
        "reports": reports,
        "interpretation": (
            "Benchmark agreement is limited to the named fixtures, fields, tool versions "
            "and comparison policies. It is software evidence, not biological or clinical "
            "validation."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("reports", nargs="+", type=Path)
    args = parser.parse_args()
    summary = summarize_reports(args.reports)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if summary["summary"]["failed"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
