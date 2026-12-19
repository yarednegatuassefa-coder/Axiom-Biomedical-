from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Any

from axiom.genomics.reference import sha256_file

LOG_RATIO_MEASURES = {"log_odds_ratio", "log_risk_ratio", "log_hazard_ratio"}
SUPPORTED_MEASURES = LOG_RATIO_MEASURES | {"mean_difference", "standardized_mean_difference"}


def _normal_summary(effect: float, standard_error: float) -> dict[str, float]:
    z_value = effect / standard_error
    p_value = math.erfc(abs(z_value) / math.sqrt(2.0))
    margin = 1.959963984540054 * standard_error
    return {
        "standard_error": standard_error,
        "z_value": z_value,
        "p_value_two_sided_normal": p_value,
        "ci_95_lower": effect - margin,
        "ci_95_upper": effect + margin,
    }


def _pooled_result(
    effect: float, standard_error: float, measure: str, model: str,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "model": model,
        "effect": effect,
        **_normal_summary(effect, standard_error),
    }
    if measure in LOG_RATIO_MEASURES:
        def exp_or_none(value: float) -> float | None:
            try:
                return math.exp(value)
            except OverflowError:
                return None

        result["back_transformed_ratio"] = exp_or_none(effect)
        result["back_transformed_ci_95"] = [
            exp_or_none(result["ci_95_lower"]),
            exp_or_none(result["ci_95_upper"]),
        ]
    return result


def run_inverse_variance_meta_analysis(path: Path) -> dict[str, Any]:
    """Compute fixed-effect and DerSimonian-Laird random-effects inverse-variance meta-analysis."""
    source = path.expanduser().resolve(strict=True)
    if not source.is_file() or source.suffix.lower() != ".csv":
        raise ValueError("Meta-analysis input must be a regular CSV file.")
    required = {"study_id", "outcome", "effect_measure", "effect", "standard_error"}
    with source.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        columns = reader.fieldnames or []
        if not columns or len(columns) != len(set(columns)):
            raise ValueError("Meta-analysis CSV requires unique column headers.")
        missing = required - set(columns)
        if missing:
            raise ValueError(f"Meta-analysis CSV is missing required column(s): {', '.join(sorted(missing))}.")
        rows = list(reader)

    if len(rows) < 2:
        raise ValueError("At least two independent study estimates are required.")
    studies: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    outcomes: set[str] = set()
    measures: set[str] = set()
    for line_number, row in enumerate(rows, start=2):
        study_id = (row.get("study_id") or "").strip()
        outcome = (row.get("outcome") or "").strip()
        measure = (row.get("effect_measure") or "").strip()
        if not study_id or not outcome or not measure:
            raise ValueError(f"study_id, outcome and effect_measure are required at row {line_number}.")
        if study_id in seen_ids:
            raise ValueError(f"Duplicate study_id {study_id!r}.")
        seen_ids.add(study_id)
        if measure not in SUPPORTED_MEASURES:
            raise ValueError(f"Unsupported effect_measure {measure!r}; use one of {sorted(SUPPORTED_MEASURES)}.")
        try:
            effect = float(row["effect"])
            standard_error = float(row["standard_error"])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Effect and standard_error must be numeric at row {line_number}.") from exc
        if not math.isfinite(effect) or not math.isfinite(standard_error) or standard_error <= 0:
            raise ValueError(f"Effect must be finite and standard_error must be finite and positive at row {line_number}.")
        studies.append({
            "study_id": study_id,
            "outcome": outcome,
            "effect_measure": measure,
            "effect": effect,
            "standard_error": standard_error,
        })
        outcomes.add(outcome)
        measures.add(measure)

    if len(outcomes) != 1:
        raise ValueError("All studies must estimate the same outcome; do not pool different outcomes.")
    if len(measures) != 1:
        raise ValueError("All studies must use the same effect_measure and scale.")

    weights = [1.0 / (study["standard_error"] ** 2) for study in studies]
    if any(not math.isfinite(weight) or weight <= 0 for weight in weights):
        raise ValueError("Standard errors are outside the numerically stable inverse-variance range.")
    total_weight = sum(weights)
    fixed_effect = sum(
        weight * study["effect"] for weight, study in zip(weights, studies, strict=True)
    ) / total_weight
    fixed_standard_error = math.sqrt(1.0 / total_weight)
    q_statistic = sum(
        weight * (study["effect"] - fixed_effect) ** 2
        for weight, study in zip(weights, studies, strict=True)
    )
    degrees_of_freedom = len(studies) - 1
    c_value = total_weight - sum(weight**2 for weight in weights) / total_weight
    tau_squared = max(0.0, (q_statistic - degrees_of_freedom) / c_value) if c_value > 0 else 0.0
    random_weights = [
        1.0 / (study["standard_error"] ** 2 + tau_squared)
        for study in studies
    ]
    if any(not math.isfinite(weight) or weight <= 0 for weight in random_weights):
        raise ValueError("Random-effects weights are outside the numerically stable range.")
    random_total_weight = sum(random_weights)
    random_effect = sum(
        weight * study["effect"]
        for weight, study in zip(random_weights, studies, strict=True)
    ) / random_total_weight
    random_standard_error = math.sqrt(1.0 / random_total_weight)
    i_squared = (
        max(0.0, (q_statistic - degrees_of_freedom) / q_statistic) * 100.0
        if q_statistic > 0 else 0.0
    )
    h_squared = q_statistic / degrees_of_freedom if degrees_of_freedom else 0.0
    measure = next(iter(measures))
    warnings = [
        "DerSimonian-Laird is a conventional method-of-moments tau-squared estimator; results can be unstable with few studies or substantial heterogeneity.",
        "Normal-approximation confidence intervals and p-values do not account for small-sample uncertainty.",
        "The analysis assumes independent study estimates and comparable outcomes, populations, designs and effect directions; these assumptions require human review.",
        "No risk-of-bias assessment, publication-bias analysis, subgroup analysis, sensitivity analysis or certainty grading is performed.",
    ]
    if len(studies) < 5:
        warnings.append("Fewer than five studies were included; heterogeneity estimates are particularly uncertain.")
    return {
        "status": "complete",
        "source": source.name,
        "sha256": sha256_file(source),
        "outcome": next(iter(outcomes)),
        "effect_measure": measure,
        "study_count": len(studies),
        "fixed_effect": _pooled_result(
            fixed_effect, fixed_standard_error, measure, "inverse_variance_fixed_effect"
        ),
        "random_effects": {
            **_pooled_result(
                random_effect, random_standard_error, measure, "DerSimonian-Laird"
            ),
            "tau_squared": tau_squared,
            "tau": math.sqrt(tau_squared),
            "heterogeneity_q": q_statistic,
            "heterogeneity_degrees_of_freedom": degrees_of_freedom,
            "i_squared_percent": i_squared,
            "h_squared": h_squared,
        },
        "study_weights": [
            {
                "study_id": study["study_id"],
                "effect": study["effect"],
                "standard_error": study["standard_error"],
                "fixed_effect_weight_percent": weight / total_weight * 100.0,
                "random_effect_weight_percent": random_weight / random_total_weight * 100.0,
            }
            for study, weight, random_weight in zip(
                studies, weights, random_weights, strict=True
            )
        ],
        "warnings": warnings,
        "limitations": [
            "This computation does not establish that the included studies are sufficiently comparable to pool.",
            "The analyst must verify effect direction, coding, outcome definition, follow-up time, population and independence.",
            "The DerSimonian-Laird estimator and normal-approximation inference may be inappropriate for some evidence sets; select methods in a registered protocol.",
            "Pooled estimates are not clinical recommendations or treatment-effect guarantees.",
        ],
    }
