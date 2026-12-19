from __future__ import annotations

import pytest

from axiom.literature import (
    import_ris,
    list_assessment_instruments,
    list_references,
    record_risk_of_bias_consensus,
    record_risk_of_bias_judgement,
    risk_of_bias_assessments,
    risk_of_bias_conflicts,
)

RIS = """TY  - JOUR
TI  - A synthetic randomized study
AU  - Example, A
PY  - 2024
JO  - Synthetic Research
ER  -
"""


def _reference(tmp_path):
    import_ris(tmp_path, RIS)
    return list_references(tmp_path)[0]["reference_id"]


def test_builtin_risk_of_bias_instruments_are_available(tmp_path) -> None:
    instruments = {item["instrument_id"]: item for item in list_assessment_instruments(tmp_path)}
    assert {"ROB2", "ROBINS_I"} <= set(instruments)
    assert len(instruments["ROB2"]["domains"]) == 5
    assert len(instruments["ROBINS_I"]["domains"]) == 7
    assert "some_concerns" in instruments["ROB2"]["judgement_scale"]


def test_risk_of_bias_conflict_requires_adjudication_and_records_consensus(tmp_path) -> None:
    reference_id = _reference(tmp_path)
    record_risk_of_bias_judgement(
        tmp_path, reference_id, "ROB2", "D1", "Reviewer A", "low",
        "Random sequence generation described.", "Methods section, paragraph 2."
    )
    record_risk_of_bias_judgement(
        tmp_path, reference_id, "ROB2", "D1", "Reviewer B", "high",
        "Allocation concealment unclear.", "Methods section, paragraph 2."
    )
    conflicts = risk_of_bias_conflicts(tmp_path)
    assert len(conflicts) == 1
    assert conflicts[0]["resolved"] is False
    with pytest.raises(ValueError, match="rationale"):
        record_risk_of_bias_consensus(
            tmp_path, reference_id, "ROB2", "D1", "some_concerns", "", "Adjudicator"
        )
    consensus = record_risk_of_bias_consensus(
        tmp_path, reference_id, "ROB2", "D1", "some_concerns",
        "The report provides partial but incomplete information.", "Adjudicator"
    )
    assert consensus["judgement"] == "some_concerns"
    assessment = risk_of_bias_assessments(tmp_path, reference_id)[0]
    assert assessment["effective_judgement"] == "some_concerns"
    assert assessment["unresolved_conflict"] is False
    assert "overall_judgement" not in assessment


def test_new_risk_of_bias_review_makes_old_consensus_stale(tmp_path) -> None:
    reference_id = _reference(tmp_path)
    record_risk_of_bias_judgement(
        tmp_path, reference_id, "ROB2", "D2", "Reviewer A", "low", "Reason A"
    )
    record_risk_of_bias_judgement(
        tmp_path, reference_id, "ROB2", "D2", "Reviewer B", "high", "Reason B"
    )
    record_risk_of_bias_consensus(
        tmp_path, reference_id, "ROB2", "D2", "some_concerns", "Adjudicated.", "Adjudicator"
    )
    assert risk_of_bias_assessments(tmp_path, reference_id)[0]["effective_judgement"] == "some_concerns"
    record_risk_of_bias_judgement(
        tmp_path, reference_id, "ROB2", "D2", "Reviewer B", "low", "Revised after new information"
    )
    assessment = risk_of_bias_assessments(tmp_path, reference_id)[0]
    assert assessment["effective_judgement"] == "low"
    assert assessment["unresolved_conflict"] is False


def test_risk_of_bias_validates_instrument_domains_and_scales(tmp_path) -> None:
    reference_id = _reference(tmp_path)
    with pytest.raises(ValueError, match="Unknown domain"):
        record_risk_of_bias_judgement(
            tmp_path, reference_id, "ROB2", "D99", "Reviewer A", "low", "Reason"
        )
    with pytest.raises(ValueError, match="scale"):
        record_risk_of_bias_judgement(
            tmp_path, reference_id, "ROB2", "D1", "Reviewer A", "moderate", "Reason"
        )
    with pytest.raises(ValueError, match="Unknown risk-of-bias"):
        record_risk_of_bias_judgement(
            tmp_path, reference_id, "UNKNOWN", "D1", "Reviewer A", "low", "Reason"
        )
