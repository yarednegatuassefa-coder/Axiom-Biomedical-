from __future__ import annotations

import json

from axiom.test_evidence import summarize_junit, write_report


def test_junit_failures_are_mapped_to_capabilities_without_confirming_defects(tmp_path):
    junit = tmp_path / "junit.xml"
    junit.write_text(
        """<testsuites tests="3" failures="1" errors="0" skipped="1">
        <testsuite name="pytest" tests="3" failures="1" errors="0" skipped="1">
          <testcase classname="tests.test_genomics_sequences" name="test_bad" file="tests/test_genomics_sequences.py">
            <failure message="unexpected sequence result">traceback detail</failure>
          </testcase>
          <testcase classname="tests.test_other" name="test_ok" file="tests/test_other.py"/>
          <testcase classname="tests.test_other" name="test_skip" file="tests/test_other.py"><skipped/></testcase>
        </testsuite></testsuites>""",
        encoding="utf-8",
    )

    report = summarize_junit(junit)

    assert report["test_count"] == 3
    assert report["passed"] == 1
    assert report["failures"] == 1
    assert report["skipped"] == 1
    assert report["failed_tests"][0]["classification"] == "regression_signal_requires_triage"
    assert report["capabilities_with_failures"][0]["id"] == "sequence_qc"
    assert report["unmapped_failures"] == []
    assert "not automatically create" in report["triage_policy"]


def test_junit_unmapped_failure_is_reported(tmp_path):
    junit = tmp_path / "junit.xml"
    junit.write_text(
        '<testsuite tests="1" failures="1"><testcase file="tests/test_new_area.py" '
        'name="test_failure"><failure message="broken"/></testcase></testsuite>',
        encoding="utf-8",
    )

    report = summarize_junit(junit)

    assert report["unmapped_failures"] == [
        {"test": "test_failure", "file": "test_new_area.py"}
    ]
    assert report["capabilities_with_failures"] == []


def test_missing_junit_report_is_explicit_and_writable(tmp_path):
    output = tmp_path / "build" / "triage.json"

    report = write_report(tmp_path / "missing.xml", output)

    assert report["report_available"] is False
    assert json.loads(output.read_text(encoding="utf-8"))["report_available"] is False
