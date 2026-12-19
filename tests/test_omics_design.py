from __future__ import annotations

import pytest

from axiom.omics.design import validate_count_matrix_design


def _matrix(path):
    path.write_text(
        "gene_id,S1,S2,S3,S4\n"
        "g1,10,12,20,22\n"
        "g2,5,6,9,11\n",
        encoding="utf-8",
    )


def _metadata(path, rows):
    path.write_text(
        "sample_id,condition,batch\n" + "".join(
            f"{sample},{condition},{batch}\n" for sample, condition, batch in rows
        ),
        encoding="utf-8",
    )


def test_count_matrix_design_validates_sample_alignment_and_full_rank(tmp_path) -> None:
    matrix = tmp_path / "counts.csv"
    metadata = tmp_path / "metadata.csv"
    _matrix(matrix)
    _metadata(metadata, [
        ("S1", "control", "A"),
        ("S2", "control", "B"),
        ("S3", "treated", "A"),
        ("S4", "treated", "B"),
    ])
    result = validate_count_matrix_design(
        matrix, metadata, "condition", ["batch"], "control", "treated"
    )
    assert result["status"] == "complete"
    assert result["design_assessment"] == "structurally_estimable"
    assert result["design_matrix"]["full_rank"] is True
    assert result["design_matrix"]["rank"] == 3
    assert result["condition"]["group_counts"] == {"control": 2, "treated": 2}
    assert result["contrast"] == {"reference": "control", "target": "treated"}
    assert any("fewer than three" in warning for warning in result["warnings"])


def test_count_matrix_design_detects_perfect_condition_batch_confounding(tmp_path) -> None:
    matrix = tmp_path / "counts.csv"
    metadata = tmp_path / "metadata.csv"
    _matrix(matrix)
    _metadata(metadata, [
        ("S1", "control", "A"),
        ("S2", "control", "A"),
        ("S3", "treated", "B"),
        ("S4", "treated", "B"),
    ])
    result = validate_count_matrix_design(matrix, metadata, "condition", ["batch"])
    assert result["design_assessment"] == "rank_deficient"
    assert result["design_matrix"]["rank"] < result["design_matrix"]["column_count"]
    assert any("confounded" in warning for warning in result["warnings"])


def test_count_matrix_design_rejects_sample_mismatch_duplicate_and_blank_values(tmp_path) -> None:
    matrix = tmp_path / "counts.csv"
    metadata = tmp_path / "metadata.csv"
    _matrix(matrix)
    _metadata(metadata, [
        ("S1", "control", "A"),
        ("S2", "control", "A"),
        ("S3", "treated", "B"),
        ("S5", "treated", "B"),
    ])
    with pytest.raises(ValueError, match="must match exactly"):
        validate_count_matrix_design(matrix, metadata, "condition")
    _metadata(metadata, [
        ("S1", "control", "A"),
        ("S2", "control", "A"),
        ("S3", "treated", "B"),
        ("S3", "treated", "B"),
    ])
    with pytest.raises(ValueError, match="Duplicate metadata sample_id"):
        validate_count_matrix_design(matrix, metadata, "condition")
    _metadata(metadata, [
        ("S1", "control", "A"),
        ("S2", "", "A"),
        ("S3", "treated", "B"),
        ("S4", "treated", "B"),
    ])
    with pytest.raises(ValueError, match="Condition values cannot be blank"):
        validate_count_matrix_design(matrix, metadata, "condition")


def test_count_matrix_design_rejects_invalid_contrast_and_covariates(tmp_path) -> None:
    matrix = tmp_path / "counts.csv"
    metadata = tmp_path / "metadata.csv"
    _matrix(matrix)
    _metadata(metadata, [
        ("S1", "control", "A"),
        ("S2", "control", "B"),
        ("S3", "treated", "A"),
        ("S4", "treated", "B"),
    ])
    with pytest.raises(ValueError, match="both exist"):
        validate_count_matrix_design(
            matrix, metadata, "condition", reference_level="control", target_level="missing"
        )
    with pytest.raises(ValueError, match="different"):
        validate_count_matrix_design(
            matrix, metadata, "condition", reference_level="control", target_level="control"
        )
    with pytest.raises(ValueError, match="cannot be duplicated"):
        validate_count_matrix_design(matrix, metadata, "condition", ["batch", "batch"])
