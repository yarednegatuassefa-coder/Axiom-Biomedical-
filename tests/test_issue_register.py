from __future__ import annotations

import json
from pathlib import Path

import pytest

from axiom.issue_register import validate_issue_register


def test_issue_register_summarizes_gaps_without_calling_them_defects() -> None:
    path = Path(__file__).resolve().parents[1] / "quality" / "engineering-issues.json"

    report = validate_issue_register(path)

    assert report["issue_count"] == 6
    assert report["confirmed_defects"] == 0
    assert report["open_issues"] == 5
    assert report["resolved_issues"] == 1
    assert report["by_status"]["resolved"] == 1
    assert report["by_kind"]["benchmark_discrepancy"] == 1
    assert "not automatically a defect" in report["interpretation"]


def test_issue_register_rejects_duplicate_ids_and_invalid_priority(tmp_path) -> None:
    path = tmp_path / "issues.json"
    issue = {
        "id": "AXM-0001",
        "title": "Example",
        "kind": "confirmed_defect",
        "priority": "P1",
        "status": "open",
        "area": "test",
        "description": "Example issue.",
        "evidence": [{"type": "test", "ref": "tests/test_issue_register.py", "note": "Fixture."}],
        "acceptance_criteria": ["Add a regression test."],
    }
    path.write_text(json.dumps({
        "schema_version": "1.0",
        "issues": [issue, issue],
    }), encoding="utf-8")

    with pytest.raises(ValueError, match="Duplicate issue id"):
        validate_issue_register(path)

    issue["id"] = "AXM-0002"
    issue["priority"] = "P9"
    path.write_text(json.dumps({
        "schema_version": "1.0",
        "issues": [issue],
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="unsupported priority"):
        validate_issue_register(path)


def test_issue_register_rejects_missing_evidence_and_criteria(tmp_path) -> None:
    path = tmp_path / "issues.json"
    path.write_text(json.dumps({
        "schema_version": "1.0",
        "issues": [{
            "id": "AXM-0003",
            "title": "Example",
            "kind": "feature_gap",
            "priority": "P2",
            "status": "open",
            "area": "test",
            "description": "Example issue.",
            "evidence": [],
            "acceptance_criteria": [],
        }],
    }), encoding="utf-8")

    with pytest.raises(ValueError, match="evidence"):
        validate_issue_register(path)
