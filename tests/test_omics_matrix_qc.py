from __future__ import annotations

import base64
from pathlib import Path

import pytest

from axiom.omics.matrix_qc import inspect_count_matrix
from axiom.webapp import run_operation


def test_count_matrix_qc_reports_library_sizes_detection_and_variability(tmp_path: Path) -> None:
    source = tmp_path / "counts.csv"
    source.write_text(
        "gene_id,sample_A,sample_B,sample_C\n"
        "gene_1,10,0,2\n"
        "gene_2,0,0,0\n"
        "gene_3,5,10,15\n",
        encoding="utf-8",
    )
    result = inspect_count_matrix(source)
    assert result["status"] == "valid"
    assert result["matrix"]["feature_count"] == 3
    assert result["matrix"]["sample_count"] == 3
    assert result["matrix"]["total_counts"] == 42
    assert [item["library_size"] for item in result["samples"]] == [15, 10, 17]
    assert [item["detected_features"] for item in result["samples"]] == [2, 1, 2]
    assert result["samples"][0]["zero_fraction"] == pytest.approx(1 / 3)
    assert result["top_variable_features"][0]["feature_id"] == "gene_1"
    assert len(result["matrix"]["sha256"]) == 64


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ("gene_id,s1,s1\ng1,1,2\n", "duplicate sample"),
        ("gene_id,s1\ng1,1\ng1,2\n", "Duplicate feature"),
        ("gene_id,s1\ng1,-1\n", "negative"),
        ("gene_id,s1\ng1,1.5\n", "not an integer"),
        ("gene_id,s1\ng1,\n", "Missing count"),
        ("gene_id,s1,s2\ng1,1\n", "expected 3"),
        ("gene_id,s1\n,1\n", "Feature identifier is blank"),
    ],
)
def test_invalid_count_matrices_fail_closed(tmp_path: Path, body: str, message: str) -> None:
    source = tmp_path / "invalid.csv"
    source.write_text(body, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        inspect_count_matrix(source)


def test_count_matrix_rejects_empty_file_and_empty_feature_table(tmp_path: Path) -> None:
    source = tmp_path / "empty.csv"
    source.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        inspect_count_matrix(source)
    source.write_text("gene_id,s1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no feature rows"):
        inspect_count_matrix(source)


def test_count_matrix_reports_all_zero_sample_without_silently_removing_it(tmp_path: Path) -> None:
    source = tmp_path / "zero.csv"
    source.write_text("gene_id,s1,s2\ng1,2,0\ng2,3,0\n", encoding="utf-8")
    result = inspect_count_matrix(source)
    assert result["samples"][1]["all_zero"] is True
    assert result["samples"][1]["library_size"] == 0
    assert len(result["samples"]) == 2


def test_count_matrix_top_variable_feature_limit_is_bounded(tmp_path: Path) -> None:
    source = tmp_path / "counts.csv"
    source.write_text("gene_id,s1,s2\ng1,1,10\ng2,2,20\n", encoding="utf-8")
    with pytest.raises(ValueError, match="between 1 and 100"):
        inspect_count_matrix(source, top_variable_features=101)


def test_browser_operation_uses_real_count_matrix_engine() -> None:
    payload = b"gene_id,s1,s2\ng1,3,0\ng2,0,2\n"
    result = run_operation({
        "operation": "inspect_count_matrix",
        "files": [{
            "name": "counts.csv",
            "content_base64": base64.b64encode(payload).decode("ascii"),
        }],
    })
    assert result["operation"] == "inspect_count_matrix"
    assert result["matrix"]["feature_count"] == 2
    assert result["samples"][0]["library_size"] == 3
    assert result["input"]["name"] == "counts.csv"
