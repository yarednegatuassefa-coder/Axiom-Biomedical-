"""Summarize JUnit results and map failed tests to Axiom capabilities.

A failed test is a regression signal requiring triage, not an automatically
confirmed software defect.
"""
from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any

from axiom.maturity import MATURITY_RECORDS


def summarize_junit(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {
            "schema_version": "1.0",
            "report_available": False,
            "test_count": 0,
            "passed": 0,
            "failures": 0,
            "errors": 0,
            "skipped": 0,
            "failed_tests": [],
            "unmapped_failures": [],
            "capabilities_with_failures": [],
            "triage_policy": "A failed test is a regression signal, not a confirmed defect.",
        }

    root = ET.parse(path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    totals = {
        key: sum(int(suite.attrib.get(key, 0)) for suite in suites)
        for key in ("tests", "failures", "errors", "skipped")
    }
    totals["passed"] = (
        totals["tests"] - totals["failures"] - totals["errors"] - totals["skipped"]
    )

    file_to_capabilities: dict[str, list[dict[str, str]]] = {}
    for capability in MATURITY_RECORDS:
        for filename in capability["test_files"]:
            file_to_capabilities.setdefault(filename, []).append({
                "id": capability["id"],
                "name": capability["name"],
            })

    failed_tests: list[dict[str, Any]] = []
    unmapped: list[dict[str, str]] = []
    affected: dict[str, dict[str, Any]] = {}
    for case in root.iter("testcase"):
        problem = case.find("failure")
        outcome = "failure"
        if problem is None:
            problem = case.find("error")
            outcome = "error"
        if problem is None:
            continue
        filename = Path(case.attrib.get("file", "")).name
        if not filename:
            classname = case.attrib.get("classname", "")
            filename = classname.rsplit(".", 1)[-1] + ".py" if classname else ""
        capabilities = file_to_capabilities.get(filename, [])
        entry = {
            "test": case.attrib.get("name", "unknown"),
            "file": filename or None,
            "classname": case.attrib.get("classname"),
            "outcome": outcome,
            "message": problem.attrib.get("message", ""),
            "details": (problem.text or "")[-4000:],
            "capabilities": capabilities,
            "classification": "regression_signal_requires_triage",
        }
        failed_tests.append(entry)
        if not capabilities:
            unmapped.append({"test": entry["test"], "file": filename})
        for capability in capabilities:
            target = affected.setdefault(capability["id"], {
                **capability,
                "failed_test_count": 0,
                "tests": [],
            })
            target["failed_test_count"] += 1
            target["tests"].append(entry["test"])

    return {
        "schema_version": "1.0",
        "report_available": True,
        "test_count": totals["tests"],
        "passed": totals["passed"],
        "failures": totals["failures"],
        "errors": totals["errors"],
        "skipped": totals["skipped"],
        "failed_tests": failed_tests,
        "unmapped_failures": unmapped,
        "capabilities_with_failures": sorted(
            affected.values(), key=lambda item: item["id"]
        ),
        "triage_policy": (
            "Failed tests are regression signals. They do not automatically create "
            "confirmed-defect issues; inspect the failure, reproduce it and classify it."
        ),
    }


def write_report(junit_path: Path, output_path: Path) -> dict[str, Any]:
    report = summarize_junit(junit_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--junit", type=Path, default=Path("build/pytest-report.xml"))
    parser.add_argument("--output", type=Path, default=Path("build/test-triage.json"))
    args = parser.parse_args()
    report = write_report(args.junit, args.output)
    print(json.dumps({
        key: report[key]
        for key in ("report_available", "test_count", "passed", "failures", "errors",
                    "skipped", "unmapped_failures", "capabilities_with_failures")
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
