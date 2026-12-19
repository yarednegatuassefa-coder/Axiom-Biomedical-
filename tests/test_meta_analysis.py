from __future__ import annotations

import math

import pytest

from axiom.literature.meta_analysis import run_inverse_variance_meta_analysis


def _write(path, rows, header="study_id,outcome,effect_measure,effect,standard_error"):
    path.write_text(header + "\n" + "\n".join(rows) + "\n", encoding="utf-8")


def test_inverse_variance_meta_analysis_computes_fixed_and_dl_random_effects(tmp_path) -> None:
    source = tmp_path / "effects.csv"
    _write(source, [
        "Study A,all_cause_mortality,log_risk_ratio,0.2,0.1",
        "Study B,all_cause_mortality,log_risk_ratio,0.8,0.1",
    ])
    result = run_inverse_variance_meta_analysis(source)
    assert result["study_count"] == 2
    assert result["fixed_effect"]["effect"] == pytest.approx(0.5)
    assert result["random_effects"]["effect"] == pytest.approx(0.5)
    assert result["random_effects"]["tau_squared"] == pytest.approx(0.08)
    assert result["random_effects"]["i_squared_percent"] == pytest.approx(8 / 9 * 100)
    assert result["fixed_effect"]["back_transformed_ratio"] == pytest.approx(math.exp(0.5))
    assert result["random_effects"]["standard_error"] > result["fixed_effect"]["standard_error"]
    assert sum(item["fixed_effect_weight_percent"] for item in result["study_weights"]) == pytest.approx(100)


def test_inverse_variance_meta_analysis_handles_homogeneous_estimates(tmp_path) -> None:
    source = tmp_path / "homogeneous.csv"
    _write(source, [
        "Study A,mean_change,mean_difference,0.2,0.1",
        "Study B,mean_change,mean_difference,0.2,0.2",
        "Study C,mean_change,mean_difference,0.2,0.15",
    ])
    result = run_inverse_variance_meta_analysis(source)
    assert result["random_effects"]["tau_squared"] == 0.0
    assert result["random_effects"]["i_squared_percent"] == 0.0
    assert result["fixed_effect"]["effect"] == pytest.approx(0.2)
    assert result["random_effects"]["effect"] == pytest.approx(0.2)


def test_inverse_variance_meta_analysis_rejects_noncomparable_or_invalid_rows(tmp_path) -> None:
    source = tmp_path / "effects.csv"
    _write(source, [
        "Study A,outcome_a,mean_difference,0.2,0.1",
        "Study B,outcome_b,mean_difference,0.4,0.2",
    ])
    with pytest.raises(ValueError, match="same outcome"):
        run_inverse_variance_meta_analysis(source)
    _write(source, [
        "Study A,outcome,mean_difference,0.2,0.1",
        "Study B,outcome,log_odds_ratio,0.4,0.2",
    ])
    with pytest.raises(ValueError, match="same effect_measure"):
        run_inverse_variance_meta_analysis(source)
    _write(source, [
        "Study A,outcome,mean_difference,0.2,0.0",
        "Study B,outcome,mean_difference,0.4,0.2",
    ])
    with pytest.raises(ValueError, match="finite and positive"):
        run_inverse_variance_meta_analysis(source)


def test_inverse_variance_meta_analysis_requires_two_unique_studies(tmp_path) -> None:
    source = tmp_path / "effects.csv"
    _write(source, ["Study A,outcome,mean_difference,0.2,0.1"])
    with pytest.raises(ValueError, match="At least two"):
        run_inverse_variance_meta_analysis(source)
    _write(source, [
        "Study A,outcome,mean_difference,0.2,0.1",
        "Study A,outcome,mean_difference,0.4,0.2",
    ])
    with pytest.raises(ValueError, match="Duplicate study_id"):
        run_inverse_variance_meta_analysis(source)
