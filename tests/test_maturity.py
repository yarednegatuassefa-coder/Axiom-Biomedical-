from __future__ import annotations

from axiom.maturity import get_maturity_report


def test_maturity_report_maps_capabilities_to_existing_test_files() -> None:
    report = get_maturity_report()

    assert report["schema_version"] == "1.0"
    assert report["method"] == "evidence_register_not_percentage_score"
    assert report["summary"]["capabilities"] == len(report["records"])
    assert report["summary"]["with_test_mapping"] > 0
    assert report["summary"]["missing_test_mappings"] == 0
    assert all(record["test_mapping"] == "mapped" for record in report["records"])


def test_maturity_report_never_claims_runtime_test_passes_or_scientific_validation() -> None:
    report = get_maturity_report()

    assert report["summary"]["independently_validated"] == 0
    assert all(record["test_result"] == "not_available_at_runtime" for record in report["records"])
    assert all(record["test_pass_claimed"] is False for record in report["records"])
    assert "not independent biological validation" in report["interpretation"]


def test_maturity_report_exposes_limits_and_evidence_per_capability() -> None:
    report = get_maturity_report()

    for record in report["records"]:
        assert record["id"]
        assert record["name"]
        assert record["implementation"] in {"implemented", "partial", "optional"}
        assert record["test_files"]
        assert record["benchmark_evidence"]
        assert isinstance(record["benchmark_artifacts"], list)
        assert record["scientific_validation"]
        assert record["known_boundary"]

def test_maturity_report_maps_individual_test_functions() -> None:
    report = get_maturity_report()

    assert report["summary"]["mapped_test_functions"] > 0
    assert report["summary"]["capabilities_with_test_functions"] == len(report["records"])
    for record in report["records"]:
        assert record["test_function_count"] > 0
        assert record["test_function_mapping"] == "mapped"
        assert len(record["test_evidence"]) == len(record["test_files"])
        assert all(item["parse_error"] is None for item in record["test_evidence"])
        assert all(item["functions"] for item in record["test_evidence"])
        assert all(
            function["name"].startswith("test_") and function["line"] > 0
            for item in record["test_evidence"]
            for function in item["functions"]
        )


def test_maturity_function_count_matches_exposed_test_names() -> None:
    report = get_maturity_report()

    for record in report["records"]:
        exposed_count = sum(
            len(item["functions"]) for item in record["test_evidence"]
        )
        assert record["test_function_count"] == exposed_count
