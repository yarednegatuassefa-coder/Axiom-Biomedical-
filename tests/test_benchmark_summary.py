from __future__ import annotations

import json

import pytest

from axiom.benchmark_summary import summarize_report, summarize_reports


def test_summarize_alignment_report_counts_comparisons_and_mismatches(tmp_path) -> None:
    path = tmp_path / "alignment.json"
    path.write_text(json.dumps({
        "benchmark": "alignment",
        "status": "passed",
        "comparisons": 15376,
        "mismatch_count": 0,
        "biopython_version": "1.85",
        "sequence_alphabet": "AC",
        "scope": ["short synthetic sequences"],
    }), encoding="utf-8")

    result = summarize_report(path)

    assert result["benchmark"] == "alignment"
    assert result["tool_versions"]["biopython"] == "1.85"
    assert result["fixture_classification"] == "exhaustive_short_synthetic_sequences"
    assert result["status"] == "passed"
    assert result["comparison_count"] == 15376
    assert result["passed_acceptance_comparisons"] == 15376
    assert result["mismatch_records"] == 0
    assert result["tool_versions"]["biopython"] == "1.85"


def test_summarize_vcf_report_counts_field_differences(tmp_path) -> None:
    path = tmp_path / "vcf.json"
    path.write_text(json.dumps({
        "benchmark": "vcf",
        "comparisons": [
            {
                "tool": "bcftools",
                "match": True,
                "missing_from_tool": [],
                "extra_in_tool": [],
            },
            {
                "tool": "vt",
                "match": False,
                "missing_from_tool": [{"position": 10}],
                "extra_in_tool": [{"position": 11}, {"position": 12}],
            },
        ],
        "limitations": ["synthetic fixture"],
    }), encoding="utf-8")

    result = summarize_report(path)

    assert result["status"] == "failed"
    assert result["comparison_count"] == 2
    assert result["passed_acceptance_comparisons"] == 1
    assert result["failed_acceptance_comparisons"] == 1
    assert result["mismatch_records"] == 3


def test_summary_aggregates_reports_without_claiming_scientific_validation(tmp_path) -> None:
    passed = tmp_path / "passed.json"
    failed = tmp_path / "failed.json"
    passed.write_text(json.dumps({
        "benchmark": "passed",
        "comparisons": [{"match": True}],
    }), encoding="utf-8")
    failed.write_text(json.dumps({
        "benchmark": "failed",
        "comparisons": [{"match": False, "missing_from_tool": [], "extra_in_tool": []}],
    }), encoding="utf-8")

    summary = summarize_reports([passed, failed])

    assert summary["summary"]["reports"] == 2
    assert summary["summary"]["passed"] == 1
    assert summary["summary"]["failed"] == 1
    assert summary["summary"]["comparisons"] == 2
    assert "not biological or clinical validation" in summary["interpretation"]


def test_diagnostic_only_differences_do_not_fail_acceptance(tmp_path) -> None:
    path = tmp_path / "semantic.json"
    path.write_text(json.dumps({
        "benchmark": "semantic",
        "comparisons": [
            {"tool": "bcftools", "match": True, "role": "acceptance_oracle_for_this_fixture"},
            {
                "tool": "vt",
                "match": False,
                "role": "diagnostic_only",
                "missing_from_tool": [{"position": 20}],
                "extra_in_tool": [],
            },
        ],
        "acceptance_policy": "Only bcftools comparison is the release gate.",
    }), encoding="utf-8")

    result = summarize_report(path)

    assert result["status"] == "passed"
    assert result["passed_acceptance_comparisons"] == 1
    assert result["failed_acceptance_comparisons"] == 0
    assert result["diagnostic_mismatches"] == 1
    assert result["mismatch_records"] == 1


def test_summary_requires_reports_and_comparison_list(tmp_path) -> None:
    with pytest.raises(ValueError):
        summarize_reports([])

    path = tmp_path / "invalid.json"
    path.write_text(json.dumps({"comparisons": {}}), encoding="utf-8")
    with pytest.raises(TypeError):
        summarize_report(path)
