from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Any

from axiom.registry import sha256_file


def inspect_count_matrix(path: Path, top_variable_features: int = 20) -> dict[str, Any]:
    """Validate a gene-by-sample non-negative integer count matrix and calculate descriptive QC."""
    if not 1 <= top_variable_features <= 100:
        raise ValueError("top_variable_features must be between 1 and 100.")
    source = path.expanduser().resolve(strict=True)
    if not source.is_file() or source.suffix.lower() != ".csv":
        raise ValueError("Count matrix must be a regular CSV file.")
    with source.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        try:
            header = next(reader)
        except StopIteration as exc:
            raise ValueError("Count matrix is empty.") from exc
        if len(header) < 2:
            raise ValueError("Count matrix requires a feature ID column and at least one sample column.")
        if any(not item.strip() for item in header):
            raise ValueError("Count matrix headers cannot be blank.")
        feature_column = header[0].strip()
        samples = [item.strip() for item in header[1:]]
        if len(samples) != len(set(samples)):
            raise ValueError("Count matrix contains duplicate sample identifiers.")
        library_sizes = [0] * len(samples)
        detected_by_sample = [0] * len(samples)
        seen_features: set[str] = set()
        variable_features: list[dict[str, Any]] = []
        feature_count = 0
        total_counts = 0
        min_count: int | None = None
        max_count: int | None = None

        for line_number, row in enumerate(reader, start=2):
            if not row or all(not value.strip() for value in row):
                continue
            if len(row) != len(header):
                raise ValueError(
                    f"Row {line_number} has {len(row)} columns; expected {len(header)}."
                )
            feature_id = row[0].strip()
            if not feature_id:
                raise ValueError(f"Feature identifier is blank at row {line_number}.")
            if feature_id in seen_features:
                raise ValueError(f"Duplicate feature identifier {feature_id!r} at row {line_number}.")
            seen_features.add(feature_id)
            values: list[int] = []
            for column_index, raw in enumerate(row[1:], start=2):
                value = raw.strip()
                if not value:
                    raise ValueError(f"Missing count at row {line_number}, column {column_index}.")
                try:
                    count = int(value)
                except ValueError as exc:
                    raise ValueError(
                        f"Count at row {line_number}, column {column_index} is not an integer."
                    ) from exc
                if count < 0:
                    raise ValueError(
                        f"Count at row {line_number}, column {column_index} is negative."
                    )
                values.append(count)
            feature_count += 1
            feature_sum = sum(values)
            feature_sum_squares = sum(value * value for value in values)
            feature_mean = feature_sum / len(values)
            feature_variance = max(0.0, feature_sum_squares / len(values) - feature_mean**2)
            variable_features.append({
                "feature_id": feature_id,
                "mean_count": feature_mean,
                "variance": feature_variance,
                "detected_samples": sum(value > 0 for value in values),
            })
            for index, count in enumerate(values):
                library_sizes[index] += count
                if count > 0:
                    detected_by_sample[index] += 1
                total_counts += count
                min_count = count if min_count is None else min(min_count, count)
                max_count = count if max_count is None else max(max_count, count)

        if feature_count == 0:
            raise ValueError("Count matrix contains no feature rows.")
        sample_metrics = []
        for index, sample in enumerate(samples):
            detected = detected_by_sample[index]
            sample_metrics.append({
                "sample_id": sample,
                "library_size": library_sizes[index],
                "detected_features": detected,
                "zero_fraction": (feature_count - detected) / feature_count,
                "all_zero": library_sizes[index] == 0,
            })
        variable_features.sort(key=lambda item: (-item["variance"], item["feature_id"]))
        return {
            "status": "valid",
            "matrix": {
                "file_name": source.name,
                "sha256": sha256_file(source),
                "byte_size": source.stat().st_size,
                "feature_column": feature_column,
                "feature_count": feature_count,
                "sample_count": len(samples),
                "total_counts": total_counts,
                "minimum_count": min_count,
                "maximum_count": max_count,
                "count_semantics": "Non-negative integer counts only; TPM/FPKM/normalized decimal matrices are rejected.",
            },
            "samples": sample_metrics,
            "top_variable_features": variable_features[:top_variable_features],
            "limitations": [
                "Descriptive matrix validation and QC only; no normalization, differential testing or biological interpretation.",
                "Count values are assumed to be raw non-negative integer counts; the file format alone cannot prove this assumption.",
                "Library size and feature-detection metrics do not establish sample quality, batch comparability or biological validity.",
            ],
        }
