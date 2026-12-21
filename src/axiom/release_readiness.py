"""Evidence-based engineering release-readiness assessment.

This gate never approves or publishes a release. It assesses a narrow CI
engineering candidate and leaves release authorization to a human reviewer.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from axiom.issue_register import validate_issue_register

REQUIRED_JOBS = (
    "test",
    "differential-vcf-benchmark",
    "differential-alignment-benchmark",
    "cross-platform-smoke",
    "reproducible-build",
    "supply-chain",
)
BLOCKING_STATUSES = {"open", "in_progress", "blocked"}


def _read_json(path: Path, label: str, checks: list[dict[str, Any]]) -> Any:
    if not path.is_file():
        checks.append({"id": label, "status": "missing", "detail": f"Required evidence not found: {path}"})
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        checks.append({"id": label, "status": "invalid", "detail": f"Could not read valid JSON: {exc}"})
        return None


def assess_release_readiness(
    evidence_dir: Path,
    issue_register_path: Path,
    job_results: dict[str, str],
    run_id: str | None = None,
    commit_sha: str | None = None,
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    blockers: list[dict[str, str]] = []

    for job in REQUIRED_JOBS:
        result = job_results.get(job)
        passed = result == "success"
        job_status = (
            "passed" if passed
            else "failed" if result in {"failure", "timed_out", "action_required"}
            else "missing"
        )
        checks.append({
            "id": f"job:{job}",
            "status": job_status,
            "detail": f"GitHub Actions conclusion: {result or 'not supplied'}",
        })

    triage = _read_json(evidence_dir / "axiom-test-evidence" / "test-triage.json", "test-report", checks)
    if triage is not None:
        valid = (
            triage.get("report_available") is True
            and isinstance(triage.get("test_count"), int)
            and triage.get("test_count", 0) > 0
            and triage.get("failures") == 0
            and triage.get("errors") == 0
        )
        checks.append({
            "id": "tests",
            "status": "passed" if valid else "failed",
            "detail": (
                f"{triage.get('passed', 0)} passed; {triage.get('failures', 0)} failures; "
                f"{triage.get('errors', 0)} errors; report_available={triage.get('report_available')}"
            ),
        })

    lint = _read_json(evidence_dir / "axiom-test-evidence" / "ruff-report.json", "lint-report", checks)
    if lint is not None:
        valid = isinstance(lint, list) and len(lint) == 0
        checks.append({
            "id": "lint",
            "status": "passed" if valid else "failed",
            "detail": f"Ruff findings: {len(lint) if isinstance(lint, list) else 'invalid report shape'}",
        })

    reproducible = _read_json(
        evidence_dir / "axiom-reproducible-build" / "reproducible-build.json",
        "reproducible-build-report",
        checks,
    )
    if reproducible is not None:
        valid = (
            reproducible.get("schema_version") == "1.0"
            and reproducible.get("status") == "reproducible"
            and reproducible.get("identical") is True
            and isinstance(reproducible.get("first_sha256"), str)
            and reproducible.get("first_sha256") == reproducible.get("second_sha256")
        )
        checks.append({
            "id": "reproducible-build",
            "status": "passed" if valid else "failed",
            "detail": (
                f"status={reproducible.get('status')}; identical={reproducible.get('identical')}; "
                f"artifact={reproducible.get('artifact')}"
            ),
        })

    supply_chain_dir = evidence_dir / "axiom-supply-chain"
    lock_report = _read_json(
        supply_chain_dir / "dependency-lock-report.json", "dependency-lock-report", checks
    )
    if lock_report is not None:
        valid = (
            lock_report.get("schema_version") == "1.0"
            and lock_report.get("status") == "valid"
            and isinstance(lock_report.get("package_count"), int)
            and lock_report.get("package_count", 0) > 0
            and lock_report.get("missing_direct_dependencies") == []
        )
        checks.append({
            "id": "dependency-lock",
            "status": "passed" if valid else "failed",
            "detail": (
                f"status={lock_report.get('status')}; packages={lock_report.get('package_count')}; "
                f"missing_direct={lock_report.get('missing_direct_dependencies')}"
            ),
        })

    sbom_report = _read_json(
        supply_chain_dir / "sbom-validation-report.json", "sbom-validation-report", checks
    )
    if sbom_report is not None:
        valid = (
            sbom_report.get("schema_version") == "1.0"
            and sbom_report.get("status") == "valid"
            and sbom_report.get("bom_format") == "CycloneDX"
            and sbom_report.get("spec_version") == "1.7"
            and isinstance(sbom_report.get("component_count"), int)
            and sbom_report.get("component_count", 0) > 0
            and lock_report is not None
            and sbom_report.get("component_count") == lock_report.get("package_count")
        )
        checks.append({
            "id": "sbom",
            "status": "passed" if valid else "failed",
            "detail": (
                f"format={sbom_report.get('bom_format')}; spec={sbom_report.get('spec_version')}; "
                f"components={sbom_report.get('component_count')}; locked_packages={lock_report.get('package_count') if lock_report else None}"
            ),
        })

    benchmark_specs = (
        ("vcf-benchmark", evidence_dir / "axiom-vcf-differential-benchmarks" / "vcf-benchmark-summary.json"),
        ("alignment-benchmark", evidence_dir / "axiom-alignment-differential-benchmark" / "alignment-benchmark-summary.json"),
    )
    for label, path in benchmark_specs:
        report = _read_json(path, label, checks)
        if report is None:
            continue
        summary = report.get("summary", {})
        valid = (
            report.get("schema_version") == "1.0"
            and isinstance(summary, dict)
            and isinstance(summary.get("reports"), int)
            and summary.get("reports", 0) > 0
            and summary.get("failed", 1) == 0
            and summary.get("failed_acceptance_comparisons", 1) == 0
        )
        checks.append({
            "id": label,
            "status": "passed" if valid else "failed",
            "detail": (
                f"reports={summary.get('reports')}; failed reports={summary.get('failed')}; "
                f"failed acceptance comparisons={summary.get('failed_acceptance_comparisons')}; "
                f"diagnostic mismatches={summary.get('diagnostic_mismatches', 'not reported')}"
            ),
        })

    try:
        issue_summary = validate_issue_register(issue_register_path)
        register = json.loads(issue_register_path.read_text(encoding="utf-8"))
        checks.append({
            "id": "issue-register",
            "status": "passed",
            "detail": f"Validated {issue_summary['issue_count']} classified issues.",
        })
        for issue in register["issues"]:
            if (
                issue["kind"] == "confirmed_defect"
                and issue["priority"] in {"P0", "P1"}
                and issue["status"] in BLOCKING_STATUSES
            ):
                blockers.append({
                    "id": issue["id"],
                    "priority": issue["priority"],
                    "title": issue["title"],
                    "status": issue["status"],
                })
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        checks.append({"id": "issue-register", "status": "invalid", "detail": str(exc)})

    if blockers:
        checks.append({
            "id": "confirmed-defect-policy",
            "status": "blocked",
            "detail": f"{len(blockers)} unresolved P0/P1 confirmed defect(s) require resolution or formal disposition.",
        })
    else:
        checks.append({
            "id": "confirmed-defect-policy",
            "status": "passed",
            "detail": "No unresolved P0/P1 confirmed defects are recorded. This is not proof that no defects exist.",
        })

    failed_checks = [item for item in checks if item["status"] in {"failed", "invalid", "blocked"}]
    missing_checks = [item for item in checks if item["status"] == "missing"]
    if blockers or any(item["status"] in {"failed", "invalid"} for item in checks):
        decision = "blocked"
    elif missing_checks:
        decision = "not_ready"
    else:
        decision = "candidate_for_human_release_approval"

    return {
        "schema_version": "1.0",
        "decision": decision,
        "release_scope": "engineering_candidate_only",
        "human_approval_required": True,
        "automatic_release_or_deployment": False,
        "run_id": run_id,
        "commit_sha": commit_sha,
        "required_jobs": list(REQUIRED_JOBS),
        "checks": checks,
        "blockers": blockers,
        "failed_check_count": len(failed_checks),
        "missing_check_count": len(missing_checks),
        "interpretation": (
            "A candidate decision means only that the listed engineering CI evidence and "
            "issue policy checks passed. It is not scientific, biological, clinical, "
            "regulatory, security, cross-platform or production validation, and it does "
            "not authorize tagging, publishing, deployment or release."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--issue-register", type=Path, required=True)
    parser.add_argument("--job-results", required=True, help="JSON object of required job conclusions")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--run-id")
    parser.add_argument("--commit-sha")
    args = parser.parse_args()
    try:
        job_results = json.loads(args.job_results)
        if not isinstance(job_results, dict):
            raise TypeError("--job-results must decode to a JSON object")
    except (json.JSONDecodeError, ValueError) as exc:
        parser.error(str(exc))
    report = assess_release_readiness(
        args.evidence_dir, args.issue_register, job_results, args.run_id, args.commit_sha
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["decision"] == "candidate_for_human_release_approval" else 2


if __name__ == "__main__":
    raise SystemExit(main())
