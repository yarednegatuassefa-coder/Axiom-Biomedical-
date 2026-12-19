from __future__ import annotations

import csv
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from axiom.genomics.reference import sha256_file
from axiom.omics.matrix_qc import inspect_count_matrix


def _matrix_rank(values: list[list[float]], tolerance: float = 1e-10) -> int:
    if not values:
        return 0
    matrix = [row[:] for row in values]
    row_count = len(matrix)
    column_count = len(matrix[0])
    rank = 0
    for column in range(column_count):
        if rank >= row_count:
            break
        pivot = max(range(rank, row_count), key=lambda index: abs(matrix[index][column]))
        if abs(matrix[pivot][column]) <= tolerance:
            continue
        matrix[rank], matrix[pivot] = matrix[pivot], matrix[rank]
        pivot_value = matrix[rank][column]
        matrix[rank] = [value / pivot_value for value in matrix[rank]]
        for index in range(row_count):
            if index == rank:
                continue
            factor = matrix[index][column]
            if abs(factor) > tolerance:
                matrix[index] = [
                    value - factor * pivot
                    for value, pivot in zip(matrix[index], matrix[rank], strict=True)
                ]
        rank += 1
    return rank


def validate_count_matrix_design(
    matrix_path: Path,
    metadata_path: Path,
    condition_column: str,
    covariate_columns: Sequence[str] | None = None,
    reference_level: str | None = None,
    target_level: str | None = None,
) -> dict[str, Any]:
    """Validate sample metadata alignment and structural estimability of a categorical design."""
    matrix = inspect_count_matrix(matrix_path, top_variable_features=1)
    matrix_samples = [item["sample_id"] for item in matrix["samples"]]
    metadata_source = metadata_path.expanduser().resolve(strict=True)
    if not metadata_source.is_file() or metadata_source.suffix.lower() != ".csv":
        raise ValueError("Sample metadata must be a regular CSV file.")
    if not isinstance(condition_column, str) or not condition_column.strip():
        raise ValueError("Condition column is required.")
    covariates = list(covariate_columns or [])
    if any(not isinstance(item, str) or not item.strip() for item in covariates):
        raise ValueError("Covariate column names must be non-empty text.")
    if len(covariates) != len(set(covariates)):
        raise ValueError("Covariate columns cannot be duplicated.")
    if condition_column in covariates or "sample_id" in covariates or condition_column == "sample_id":
        raise ValueError("Condition, covariate and sample_id columns must be distinct.")
    if (reference_level is None) != (target_level is None):
        raise ValueError("Specify both reference_level and target_level, or neither.")
    if reference_level is not None and reference_level == target_level:
        raise ValueError("Reference and target levels must be different.")

    with metadata_source.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        columns = reader.fieldnames or []
        if not columns or len(columns) != len(set(columns)):
            raise ValueError("Metadata CSV requires unique column headers.")
        required = {"sample_id", condition_column, *covariates}
        missing_columns = required - set(columns)
        if missing_columns:
            raise ValueError(f"Metadata is missing required column(s): {', '.join(sorted(missing_columns))}.")
        records = list(reader)

    by_sample: dict[str, dict[str, str]] = {}
    for line_number, record in enumerate(records, start=2):
        sample_id = (record.get("sample_id") or "").strip()
        if not sample_id:
            raise ValueError(f"Metadata sample_id is blank at row {line_number}.")
        if sample_id in by_sample:
            raise ValueError(f"Duplicate metadata sample_id {sample_id!r}.")
        by_sample[sample_id] = record

    matrix_set, metadata_set = set(matrix_samples), set(by_sample)
    missing_metadata = sorted(matrix_set - metadata_set)
    extra_metadata = sorted(metadata_set - matrix_set)
    if missing_metadata or extra_metadata:
        raise ValueError(
            "Count matrix and metadata sample IDs must match exactly. "
            f"Missing metadata: {missing_metadata}; extra metadata: {extra_metadata}."
        )

    condition_levels = sorted({
        (by_sample[sample][condition_column] or "").strip()
        for sample in matrix_samples
    })
    if any(not level for level in condition_levels):
        raise ValueError("Condition values cannot be blank.")
    if len(condition_levels) < 2:
        raise ValueError("Condition must contain at least two distinct levels.")
    if reference_level is not None and (
        reference_level not in condition_levels or target_level not in condition_levels
    ):
        raise ValueError("Reference and target levels must both exist in the condition column.")

    factor_levels: dict[str, list[str]] = {condition_column: condition_levels}
    for covariate in covariates:
        values = [(by_sample[sample].get(covariate) or "").strip() for sample in matrix_samples]
        if any(not value for value in values):
            raise ValueError(f"Covariate {covariate!r} contains blank values.")
        factor_levels[covariate] = sorted(set(values))

    group_counts = {
        level: sum(
            (by_sample[sample][condition_column] or "").strip() == level
            for sample in matrix_samples
        )
        for level in condition_levels
    }
    design_columns = ["intercept"]
    for factor, levels in factor_levels.items():
        design_columns.extend(f"{factor}[{level}]" for level in levels[1:])
    design_matrix: list[list[float]] = []
    for sample in matrix_samples:
        row = [1.0]
        for factor, levels in factor_levels.items():
            value = (by_sample[sample][factor] or "").strip()
            row.extend(1.0 if value == level else 0.0 for level in levels[1:])
        design_matrix.append(row)
    rank = _matrix_rank(design_matrix)
    full_rank = rank == len(design_columns)
    warnings = []
    for level, count in group_counts.items():
        if count < 2:
            warnings.append(f"Condition {level!r} has fewer than two biological samples.")
        elif count < 3:
            warnings.append(f"Condition {level!r} has fewer than three biological samples.")
    if not full_rank:
        warnings.append(
            "The proposed categorical design matrix is rank-deficient; one or more factors are confounded."
        )
    if matrix["matrix"]["sample_count"] < 4:
        warnings.append("The dataset has fewer than four samples; assess design adequacy before modelling.")

    return {
        "status": "complete",
        "design_assessment": "structurally_estimable" if full_rank else "rank_deficient",
        "analysis_readiness": "requires_design_review" if warnings or not full_rank else "structurally_validated",
        "count_matrix": {
            "file_name": matrix["matrix"]["file_name"],
            "sha256": matrix["matrix"]["sha256"],
            "feature_count": matrix["matrix"]["feature_count"],
            "sample_count": matrix["matrix"]["sample_count"],
            "sample_ids": matrix_samples,
        },
        "metadata": {
            "file_name": metadata_source.name,
            "sha256": sha256_file(metadata_source),
            "sample_count": len(by_sample),
            "sample_id_column": "sample_id",
        },
        "condition": {
            "column": condition_column,
            "levels": condition_levels,
            "group_counts": group_counts,
        },
        "covariates": [
            {"column": column, "levels": factor_levels[column]}
            for column in covariates
        ],
        "contrast": (
            {"reference": reference_level, "target": target_level}
            if reference_level is not None else None
        ),
        "design_matrix": {
            "columns": design_columns,
            "column_count": len(design_columns),
            "rank": rank,
            "full_rank": full_rank,
        },
        "warnings": warnings,
        "limitations": [
            "Structural design validation only; no normalization, statistical model fitting, p-values, effect sizes or differential-expression results.",
            "Full rank does not guarantee adequate power, valid assumptions, absence of hidden confounding or biological validity.",
            "Categorical one-hot coding is used for all covariates; continuous covariates, interactions, repeated measures and nested designs are not supported.",
            "Group counts do not establish biological independence or sample quality.",
        ],
    }
