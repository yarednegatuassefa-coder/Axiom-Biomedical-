from __future__ import annotations

import json
from pathlib import Path

from axiom.release_readiness import assess_release_readiness

ROOT = Path(__file__).resolve().parents[1]
JOBS_OK = {
    "test": "success",
    "differential-vcf-benchmark": "success",
    "differential-alignment-benchmark": "success",
    "cross-platform-smoke": "success",
    "reproducible-build": "success",
    "supply-chain": "success",
}


def _write_evidence(root: Path, *, failures: int = 0, lint: list | None = None,
                    vcf_failed: int = 0, alignment_present: bool = True) -> None:
    test_dir = root / "axiom-test-evidence"
    vcf_dir = root / "axiom-vcf-differential-benchmarks"
    alignment_dir = root / "axiom-alignment-differential-benchmark"
    reproducible_dir = root / "axiom-reproducible-build"
    supply_chain_dir = root / "axiom-supply-chain"
    test_dir.mkdir(parents=True)
    vcf_dir.mkdir(parents=True)
    if alignment_present:
        alignment_dir.mkdir(parents=True)
    reproducible_dir.mkdir(parents=True)
    supply_chain_dir.mkdir(parents=True)
    (test_dir / "test-triage.json").write_text(json.dumps({
        "report_available": True, "test_count": 3, "passed": 3 - failures,
        "failures": failures, "errors": 0,
    }), encoding="utf-8")
    (test_dir / "ruff-report.json").write_text(json.dumps(lint or []), encoding="utf-8")
    summary = {"schema_version": "1.0", "summary": {
        "reports": 1, "failed": 0, "failed_acceptance_comparisons": vcf_failed,
        "diagnostic_mismatches": 2,
    }}
    (vcf_dir / "vcf-benchmark-summary.json").write_text(json.dumps(summary), encoding="utf-8")
    if alignment_present:
        (alignment_dir / "alignment-benchmark-summary.json").write_text(
            json.dumps({**summary, "summary": {**summary["summary"], "failed_acceptance_comparisons": 0}}),
            encoding="utf-8",
        )
    (reproducible_dir / "reproducible-build.json").write_text(json.dumps({
        "schema_version": "1.0", "status": "reproducible", "identical": True,
        "first_sha256": "a" * 64, "second_sha256": "a" * 64, "artifact": "axiom.whl",
    }), encoding="utf-8")
    (supply_chain_dir / "dependency-lock-report.json").write_text(json.dumps({
        "schema_version": "1.0", "status": "valid", "package_count": 14,
        "missing_direct_dependencies": [],
    }), encoding="utf-8")
    (supply_chain_dir / "sbom-validation-report.json").write_text(json.dumps({
        "schema_version": "1.0", "status": "valid", "bom_format": "CycloneDX",
        "spec_version": "1.7", "component_count": 14,
    }), encoding="utf-8")


def _issue_register(path: Path, *, defect: bool = False, gap: bool = False) -> None:
    issues = []
    if defect:
        issues.append({
            "id": "AXM-9001", "title": "Confirmed defect", "kind": "confirmed_defect",
            "priority": "P1", "status": "open", "area": "test", "description": "Reproduced.",
            "evidence": [{"type": "test", "ref": "tests", "note": "Reproduced"}],
            "acceptance_criteria": ["Fix and add regression coverage"],
        })
    if gap:
        issues.append({
            "id": "AXM-9002", "title": "Scientific gap", "kind": "scientific_validation_gap",
            "priority": "P1", "status": "open", "area": "science", "description": "Review pending.",
            "evidence": [{"type": "doc", "ref": "docs", "note": "Not validated"}],
            "acceptance_criteria": ["Independent review"],
        })
    path.write_text(json.dumps({
        "schema_version": "1.0", "register_policy": "Separate defects from gaps.", "issues": issues,
    }), encoding="utf-8")


def test_candidate_requires_all_engineering_evidence_and_human_approval(tmp_path: Path) -> None:
    _write_evidence(tmp_path)
    issues = tmp_path / "issues.json"
    _issue_register(issues, gap=True)
    report = assess_release_readiness(tmp_path, issues, JOBS_OK, "123", "abc")

    assert report["decision"] == "candidate_for_human_release_approval"
    assert report["human_approval_required"] is True
    assert report["automatic_release_or_deployment"] is False
    assert report["blockers"] == []


def test_open_p1_confirmed_defect_blocks_but_gap_does_not(tmp_path: Path) -> None:
    _write_evidence(tmp_path)
    issues = tmp_path / "issues.json"
    _issue_register(issues, defect=True, gap=True)
    report = assess_release_readiness(tmp_path, issues, JOBS_OK)

    assert report["decision"] == "blocked"
    assert [item["id"] for item in report["blockers"]] == ["AXM-9001"]


def test_failed_test_and_failed_benchmark_block(tmp_path: Path) -> None:
    _write_evidence(tmp_path, failures=1, vcf_failed=1)
    issues = tmp_path / "issues.json"
    _issue_register(issues)
    report = assess_release_readiness(tmp_path, issues, JOBS_OK)

    assert report["decision"] == "blocked"
    assert any(item["id"] == "tests" and item["status"] == "failed" for item in report["checks"])
    assert any(item["id"] == "vcf-benchmark" and item["status"] == "failed" for item in report["checks"])


def test_missing_artifact_or_job_fails_closed_as_not_ready(tmp_path: Path) -> None:
    _write_evidence(tmp_path, alignment_present=False)
    issues = tmp_path / "issues.json"
    _issue_register(issues)
    job_results = {**JOBS_OK, "differential-alignment-benchmark": "skipped"}
    report = assess_release_readiness(tmp_path, issues, job_results)

    assert report["decision"] == "not_ready"
    assert report["missing_check_count"] >= 1
    assert any(item["id"] == "alignment-benchmark" and item["status"] == "missing" for item in report["checks"])


def test_ruff_findings_block_candidate(tmp_path: Path) -> None:
    _write_evidence(tmp_path, lint=[{"code": "F401", "message": "unused import"}])
    issues = tmp_path / "issues.json"
    _issue_register(issues)
    report = assess_release_readiness(tmp_path, issues, JOBS_OK)

    assert report["decision"] == "blocked"
    assert any(item["id"] == "lint" and item["status"] == "failed" for item in report["checks"])



def test_failed_cross_platform_job_blocks_candidate(tmp_path: Path) -> None:
    _write_evidence(tmp_path)
    issues = tmp_path / "issues.json"
    _issue_register(issues)
    jobs = {**JOBS_OK, "cross-platform-smoke": "failure"}
    report = assess_release_readiness(tmp_path, issues, jobs)

    assert report["decision"] == "blocked"
    assert any(
        item["id"] == "job:cross-platform-smoke" and item["status"] == "failed"
        for item in report["checks"]
    )



def test_reproducible_build_mismatch_blocks_candidate(tmp_path: Path) -> None:
    _write_evidence(tmp_path)
    report_path = tmp_path / "axiom-reproducible-build" / "reproducible-build.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report.update({
        "status": "mismatch",
        "identical": False,
        "second_sha256": "b" * 64,
    })
    report_path.write_text(json.dumps(report), encoding="utf-8")
    issues = tmp_path / "issues.json"
    _issue_register(issues)
    assessment = assess_release_readiness(tmp_path, issues, JOBS_OK)

    assert assessment["decision"] == "blocked"
    assert any(
        item["id"] == "reproducible-build" and item["status"] == "failed"
        for item in assessment["checks"]
    )



def test_invalid_supply_chain_evidence_blocks_candidate(tmp_path: Path) -> None:
    _write_evidence(tmp_path)
    sbom_path = tmp_path / "axiom-supply-chain" / "sbom-validation-report.json"
    sbom_path.write_text(json.dumps({
        "schema_version": "1.0", "status": "invalid", "bom_format": "Other",
        "spec_version": "1.6", "component_count": 0,
    }), encoding="utf-8")
    issues = tmp_path / "issues.json"
    _issue_register(issues)
    assessment = assess_release_readiness(tmp_path, issues, JOBS_OK)

    assert assessment["decision"] == "blocked"
    assert any(
        item["id"] == "sbom" and item["status"] == "failed"
        for item in assessment["checks"]
    )



def test_sbom_component_count_must_match_dependency_lock(tmp_path: Path) -> None:
    _write_evidence(tmp_path)
    sbom_path = tmp_path / "axiom-supply-chain" / "sbom-validation-report.json"
    report = json.loads(sbom_path.read_text(encoding="utf-8"))
    report["component_count"] = 13
    sbom_path.write_text(json.dumps(report), encoding="utf-8")
    issues = tmp_path / "issues.json"
    _issue_register(issues)
    assessment = assess_release_readiness(tmp_path, issues, JOBS_OK)

    assert assessment["decision"] == "blocked"
    assert any(
        item["id"] == "sbom" and item["status"] == "failed"
        for item in assessment["checks"]
    )
