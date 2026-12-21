"""Validation and summary for Axiom's engineering issue register."""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

ISSUE_KINDS = {
    "confirmed_defect",
    "benchmark_discrepancy",
    "scientific_validation_gap",
    "coverage_gap",
    "format_conformance_gap",
    "feature_gap",
    "platform_validation_gap",
}
PRIORITIES = {"P0", "P1", "P2", "P3"}
STATUSES = {"open", "in_progress", "blocked", "resolved", "accepted_risk"}
REQUIRED_FIELDS = {
    "id",
    "title",
    "kind",
    "priority",
    "status",
    "area",
    "description",
    "evidence",
    "acceptance_criteria",
}


def validate_issue_register(path: Path) -> dict[str, Any]:
    register = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(register, dict):
        raise TypeError("Issue register root must be an object")
    if register.get("schema_version") != "1.0":
        raise ValueError("Unsupported issue register schema_version")
    issues = register.get("issues")
    if not isinstance(issues, list):
        raise TypeError("issues must be a list")

    identifiers: set[str] = set()
    for index, issue in enumerate(issues):
        if not isinstance(issue, dict):
            raise TypeError(f"issues[{index}] must be an object")
        missing = REQUIRED_FIELDS - issue.keys()
        if missing:
            raise ValueError(
                f"issues[{index}] missing required fields: {sorted(missing)}"
            )
        identifier = issue["id"]
        if not isinstance(identifier, str) or not re.fullmatch(
            r"AXM-[0-9]{4}", identifier
        ):
            raise ValueError(f"issues[{index}].id must match AXM-0000")
        if identifier in identifiers:
            raise ValueError(f"Duplicate issue id: {identifier}")
        identifiers.add(identifier)
        if issue["kind"] not in ISSUE_KINDS:
            raise ValueError(f"{identifier} has unsupported issue kind")
        if issue["priority"] not in PRIORITIES:
            raise ValueError(f"{identifier} has unsupported priority")
        if issue["status"] not in STATUSES:
            raise ValueError(f"{identifier} has unsupported status")
        for field in ("title", "area", "description"):
            if not isinstance(issue[field], str) or not issue[field].strip():
                raise ValueError(f"{identifier}.{field} must be non-empty text")
        if not isinstance(issue["evidence"], list) or not issue["evidence"]:
            raise ValueError(f"{identifier}.evidence must be a non-empty list")
        for evidence in issue["evidence"]:
            if not isinstance(evidence, dict) or not all(
                isinstance(evidence.get(field), str) and evidence[field].strip()
                for field in ("type", "ref", "note")
            ):
                raise ValueError(f"{identifier} has malformed evidence")
        if not isinstance(issue["acceptance_criteria"], list) or not issue[
            "acceptance_criteria"
        ]:
            raise ValueError(
                f"{identifier}.acceptance_criteria must be a non-empty list"
            )
        if not all(
            isinstance(item, str) and item.strip()
            for item in issue["acceptance_criteria"]
        ):
            raise ValueError(f"{identifier} has malformed acceptance criteria")

    by_status = Counter(issue["status"] for issue in issues)
    by_priority = Counter(issue["priority"] for issue in issues)
    by_kind = Counter(issue["kind"] for issue in issues)
    return {
        "schema_version": register["schema_version"],
        "issue_count": len(issues),
        "confirmed_defects": by_kind["confirmed_defect"],
        "open_issues": by_status["open"],
        "resolved_issues": by_status["resolved"],
        "by_status": dict(sorted(by_status.items())),
        "by_priority": dict(sorted(by_priority.items())),
        "by_kind": dict(sorted(by_kind.items())),
        "interpretation": (
            "Known gaps and benchmark discrepancies are tracked separately from "
            "confirmed software defects. An open issue is not automatically a defect."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("register", type=Path)
    args = parser.parse_args()
    report = validate_issue_register(args.register)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
