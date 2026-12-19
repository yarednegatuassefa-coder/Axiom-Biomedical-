from __future__ import annotations

import csv
import io

import pytest

from axiom.literature import (
    export_evidence_csv,
    import_ris,
    list_extractions,
    list_references,
    literature_summary,
    parse_ris,
    record_evidence_extraction,
    record_screening_adjudication,
    record_screening_decision,
    screening_work_queue,
)

RIS = """TY  - JOUR
TI  - Antimicrobial resistance surveillance in Ethiopia
AU  - Abebe, A
AU  - Bekele, B
PY  - 2024
JO  - Ethiopian Journal of Public Health
DO  - https://doi.org/10.1000/ABC
AB  - A fabricated abstract for software testing only.
KW  - antimicrobial resistance
KW  - Ethiopia
ER  -
TY  - JOUR
TI  - Antimicrobial resistance surveillance in Ethiopia: duplicate export
AU  - Different Author
PY  - 2024
DO  - 10.1000/abc
ER  -
TY  - JOUR
AU  - No Title Author
PY  - 2020
ER  -
"""


def test_parse_ris_extracts_core_metadata_and_preserves_source_record() -> None:
    records = parse_ris(RIS)
    assert len(records) == 3
    assert records[0]["title"] == "Antimicrobial resistance surveillance in Ethiopia"
    assert records[0]["authors"] == ["Abebe, A", "Bekele, B"]
    assert records[0]["year"] == "2024"
    assert records[0]["doi"] == "10.1000/ABC"
    assert "TY  - JOUR" in records[0]["raw_record"]


def test_import_ris_tracks_inserted_duplicate_and_invalid_records(tmp_path) -> None:
    result = import_ris(tmp_path, RIS, "pubmed-export.ris")
    assert result["record_count"] == 3
    assert result["inserted"] == 1
    assert result["duplicates"] == 1
    assert result["invalid"] == 1
    references = list_references(tmp_path)
    assert len(references) == 1
    assert references[0]["doi"] == "10.1000/abc"
    assert references[0]["authors"] == ["Abebe, A", "Bekele, B"]
    assert len(result["source_sha256"]) == 64


def test_title_year_first_author_heuristic_deduplicates_no_doi_records(tmp_path) -> None:
    first = """TY  - JOUR
TI  - Community antibiotic use and resistance
AU  - Tesfaye, T
PY  - 2023
ER  -
"""
    second = """TY  - JOUR
TI  - Community antibiotic use and resistance
AU  - Tesfaye, T
PY  - 2023
JO  - A different journal string
ER  -
"""
    assert import_ris(tmp_path, first)["inserted"] == 1
    result = import_ris(tmp_path, second)
    assert result["duplicates"] == 1
    assert len(list_references(tmp_path)) == 1


def test_screening_decisions_are_append_only_and_exclusion_needs_reason(tmp_path) -> None:
    result = import_ris(tmp_path, RIS)
    reference_id = list_references(tmp_path)[0]["reference_id"]
    with pytest.raises(ValueError, match="exclusion reason"):
        record_screening_decision(
            tmp_path, reference_id, "title_abstract", "exclude", "", "Reviewer A"
        )
    first = record_screening_decision(
        tmp_path, reference_id, "title_abstract", "maybe", "Needs full text", "Reviewer A"
    )
    second = record_screening_decision(
        tmp_path, reference_id, "title_abstract", "include", "Eligible by protocol", "Reviewer A"
    )
    assert second["decision_id"] > first["decision_id"]
    assert list_references(tmp_path)[0]["title_abstract_decision"] == "include"
    assert literature_summary(tmp_path)["title_abstract_screened"] == 1
    assert result["inserted"] == 1


def test_evidence_extraction_requires_traceable_source_and_verification(tmp_path) -> None:
    import_ris(tmp_path, RIS)
    reference_id = list_references(tmp_path)[0]["reference_id"]
    fields = {
        "study_design": "cross-sectional",
        "setting": "fabricated test setting",
        "population": "synthetic example",
        "sample_size": "100",
        "pathogen": "Example organism",
        "antimicrobial": "Example agent",
        "outcome": "Example outcome",
        "key_findings": "Fabricated finding for test.",
        "limitations": "Synthetic fixture only.",
        "notes": "",
    }
    with pytest.raises(ValueError, match="source locator"):
        record_evidence_extraction(
            tmp_path, reference_id, fields, "", "An example excerpt.", "Extractor A", "verified"
        )
    result = record_evidence_extraction(
        tmp_path, reference_id, fields, "Results, page 4, Table 2",
        "A fabricated excerpt for testing.", "Extractor A", "verified"
    )
    assert result["verification_status"] == "verified"
    assert list_extractions(tmp_path)[0]["evidence_location"] == "Results, page 4, Table 2"
    assert literature_summary(tmp_path)["references_with_verified_extraction"] == 1


def test_extraction_rejects_unrecognized_fields_and_non_text_values(tmp_path) -> None:
    import_ris(tmp_path, RIS)
    reference_id = list_references(tmp_path)[0]["reference_id"]
    with pytest.raises(ValueError, match="unsupported fields"):
        record_evidence_extraction(
            tmp_path, reference_id, {"clinical_recommendation": "x"},
            "Page 1", "Source excerpt", "Extractor"
        )
    with pytest.raises(TypeError, match="must be text"):
        record_evidence_extraction(
            tmp_path, reference_id, {"sample_size": 100},
            "Page 1", "Source excerpt", "Extractor"
        )


def test_evidence_csv_exports_reference_screening_and_extraction(tmp_path) -> None:
    import_ris(tmp_path, RIS)
    reference_id = list_references(tmp_path)[0]["reference_id"]
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "include", "Eligible", "Reviewer A"
    )
    record_evidence_extraction(
        tmp_path, reference_id, {"key_findings": "Fabricated test finding"},
        "Abstract, paragraph 1", "Fabricated excerpt.", "Extractor A", "draft"
    )
    rows = list(csv.DictReader(io.StringIO(export_evidence_csv(tmp_path))))
    assert len(rows) == 1
    assert rows[0]["title_abstract_decision"] == "include"
    assert rows[0]["key_findings"] == "Fabricated test finding"
    assert rows[0]["evidence_location"] == "Abstract, paragraph 1"


def test_empty_and_oversized_ris_imports_are_rejected(tmp_path) -> None:
    with pytest.raises(ValueError, match="non-empty"):
        import_ris(tmp_path, " ")
    with pytest.raises(ValueError, match="25 MiB"):
        import_ris(tmp_path, "x" * (25 * 1024 * 1024 + 1))


def test_dual_reviewer_queue_requires_two_distinct_reviewers(tmp_path) -> None:
    result = import_ris(tmp_path, RIS)
    reference_id = list_references(tmp_path)[0]["reference_id"]
    queue = screening_work_queue(tmp_path)
    assert queue[0]["status"] == "pending"
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "include", "", "Reviewer A"
    )
    assert screening_work_queue(tmp_path)[0]["status"] == "awaiting_second_review"
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "include", "", "Reviewer A"
    )
    assert screening_work_queue(tmp_path)[0]["status"] == "awaiting_second_review"
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "include", "", "Reviewer B"
    )
    assert screening_work_queue(tmp_path)[0]["status"] == "consensus_include"
    assert result["inserted"] == 1


def test_conflicting_screening_requires_independent_adjudicator(tmp_path) -> None:
    import_ris(tmp_path, RIS)
    reference_id = list_references(tmp_path)[0]["reference_id"]
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "include", "", "Reviewer A"
    )
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "exclude", "Wrong population", "Reviewer B"
    )
    assert screening_work_queue(tmp_path)[0]["status"] == "conflict"
    with pytest.raises(ValueError, match="independent"):
        record_screening_adjudication(
            tmp_path, reference_id, "title_abstract", "include",
            "Eligible setting", "Reviewer A"
        )
    adjudication = record_screening_adjudication(
        tmp_path, reference_id, "title_abstract", "include",
        "Eligible setting and population", "Senior adjudicator"
    )
    assert adjudication["resolution"] == "include"
    queue = screening_work_queue(tmp_path)
    assert queue[0]["status"] == "adjudicated"
    assert queue[0]["adjudication"]["adjudicator"] == "Senior adjudicator"


def test_adjudication_requires_actual_disagreement(tmp_path) -> None:
    import_ris(tmp_path, RIS)
    reference_id = list_references(tmp_path)[0]["reference_id"]
    record_screening_decision(
        tmp_path, reference_id, "full_text", "include", "", "Reviewer A"
    )
    record_screening_decision(
        tmp_path, reference_id, "full_text", "include", "", "Reviewer B"
    )
    with pytest.raises(ValueError, match="only available"):
        record_screening_adjudication(
            tmp_path, reference_id, "full_text", "exclude",
            "Reconsidered", "Senior adjudicator"
        )


def test_screening_queue_validates_stage_and_limit(tmp_path) -> None:
    with pytest.raises(ValueError, match="stage"):
        screening_work_queue(tmp_path, stage="abstract")
    with pytest.raises(ValueError, match="limit"):
        screening_work_queue(tmp_path, limit=0)


def test_new_review_decision_reopens_adjudicated_record(tmp_path) -> None:
    import_ris(tmp_path, RIS)
    reference_id = list_references(tmp_path)[0]["reference_id"]
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "include", "", "Reviewer A"
    )
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "exclude", "Wrong region", "Reviewer B"
    )
    record_screening_adjudication(
        tmp_path, reference_id, "title_abstract", "include",
        "Eligible region confirmed", "Senior adjudicator"
    )
    assert screening_work_queue(tmp_path)[0]["status"] == "adjudicated"
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "exclude", "New evidence", "Reviewer B"
    )
    assert screening_work_queue(tmp_path)[0]["status"] == "conflict"
    assert screening_work_queue(tmp_path)[0]["adjudication"] is None
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "exclude", "Confirmed exclusion", "Reviewer A"
    )
    assert screening_work_queue(tmp_path)[0]["status"] == "consensus_exclude"
