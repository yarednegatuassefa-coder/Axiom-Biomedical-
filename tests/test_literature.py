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
    record_screening_consensus,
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


def test_search_log_records_database_query_date_and_export_checksum(tmp_path) -> None:
    from axiom.literature import list_literature_searches, record_literature_search

    result = record_literature_search(
        tmp_path, "PubMed", "antimicrobial resistance AND Ethiopia",
        "2026-12-19", 42, "Reviewer A", "pubmed.ris", "a" * 64, "Initial search."
    )
    logs = list_literature_searches(tmp_path)
    assert len(logs) == 1
    assert logs[0]["search_id"] == result["search_id"]
    assert logs[0]["retrieved_count"] == 42
    assert logs[0]["export_sha256"] == "a" * 64


def test_search_log_rejects_invalid_date_count_and_checksum(tmp_path) -> None:
    from axiom.literature import record_literature_search

    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        record_literature_search(tmp_path, "PubMed", "query", "19-12-2026", 1, "Reviewer")
    with pytest.raises(ValueError, match="non-negative integer"):
        record_literature_search(tmp_path, "PubMed", "query", "2026-12-19", -1, "Reviewer")
    with pytest.raises(ValueError, match="64 lowercase"):
        record_literature_search(tmp_path, "PubMed", "query", "2026-12-19", 1, "Reviewer", export_sha256="BAD")


def test_multi_reviewer_conflict_requires_consensus_and_updates_effective_decision(tmp_path) -> None:
    from axiom.literature import record_screening_consensus, screening_conflicts

    import_ris(tmp_path, RIS)
    reference_id = list_references(tmp_path)[0]["reference_id"]
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "include", "Appears eligible", "Reviewer A"
    )
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "exclude", "Outside scope", "Reviewer B"
    )
    assert list_references(tmp_path)[0]["title_abstract_decision"] == "conflict"
    conflicts = screening_conflicts(tmp_path)
    assert len(conflicts) == 1
    assert conflicts[0]["resolved"] is False
    with pytest.raises(ValueError, match="rationale"):
        record_screening_consensus(
            tmp_path, reference_id, "title_abstract", "include", "", "Adjudicator"
        )
    consensus = record_screening_consensus(
        tmp_path, reference_id, "title_abstract", "include",
        "Protocol criteria support inclusion.", "Adjudicator"
    )
    assert consensus["decision"] == "include"
    assert list_references(tmp_path)[0]["title_abstract_decision"] == "include"
    assert screening_conflicts(tmp_path)[0]["resolved"] is True


def test_latest_decision_per_reviewer_supersedes_their_previous_decision(tmp_path) -> None:
    from axiom.literature import screening_conflicts

    import_ris(tmp_path, RIS)
    reference_id = list_references(tmp_path)[0]["reference_id"]
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "exclude", "Initial", "Reviewer A"
    )
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "include", "Corrected", "Reviewer A"
    )
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "include", "Agrees", "Reviewer B"
    )
    assert screening_conflicts(tmp_path) == []
    assert list_references(tmp_path)[0]["title_abstract_decision"] == "include"


def test_prisma_flow_counts_distinguish_duplicates_conflicts_and_included_studies(tmp_path) -> None:
    from axiom.literature import prisma_flow_counts, record_screening_consensus

    import_ris(tmp_path, RIS)
    reference_id = list_references(tmp_path)[0]["reference_id"]
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "include", "Eligible", "Reviewer A"
    )
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "maybe", "Needs adjudication", "Reviewer B"
    )
    record_screening_consensus(
        tmp_path, reference_id, "title_abstract", "include",
        "Adjudicated eligible.", "Adjudicator"
    )
    record_screening_decision(
        tmp_path, reference_id, "full_text", "include", "Meets full-text criteria", "Reviewer A"
    )
    counts = prisma_flow_counts(tmp_path)
    assert counts["records_identified"] == 3
    assert counts["duplicates_removed"] == 1
    assert counts["invalid_records_before_screening"] == 1
    assert counts["records_screened_title_abstract"] == 1
    assert counts["reports_sought_for_retrieval"] == 1
    assert counts["full_text_reports_assessed"] == 1
    assert counts["studies_included"] == 1


def test_new_reviewer_decision_invalidates_older_consensus(tmp_path) -> None:
    from axiom.literature import record_screening_consensus, screening_conflicts

    import_ris(tmp_path, RIS)
    reference_id = list_references(tmp_path)[0]["reference_id"]
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "include", "Eligible", "Reviewer A"
    )
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "exclude", "Outside scope", "Reviewer B"
    )
    record_screening_consensus(
        tmp_path, reference_id, "title_abstract", "include", "Adjudicated", "Adjudicator"
    )
    assert list_references(tmp_path)[0]["title_abstract_decision"] == "include"
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "exclude", "New evidence reviewed", "Reviewer B"
    )
    assert list_references(tmp_path)[0]["title_abstract_decision"] == "conflict"
    assert screening_conflicts(tmp_path)[0]["resolved"] is False


def test_consensus_requires_independent_third_person(tmp_path) -> None:
    from axiom.literature import record_screening_consensus

    import_ris(tmp_path, RIS)
    reference_id = list_references(tmp_path)[0]["reference_id"]
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "include", "Eligible", "Reviewer A"
    )
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "exclude", "Outside scope", "Reviewer B"
    )
    with pytest.raises(ValueError, match="independent"):
        record_screening_consensus(
            tmp_path, reference_id, "title_abstract", "include",
            "I disagree with reviewer B.", " reviewer a "
        )


def test_reviewer_identity_is_case_insensitive_for_consensus(tmp_path) -> None:
    from axiom.literature import record_screening_consensus, screening_conflicts

    import_ris(tmp_path, RIS)
    reference_id = list_references(tmp_path)[0]["reference_id"]
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "include", "First", "Reviewer A"
    )
    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "exclude", "Alias of first reviewer", "reviewer a"
    )
    assert screening_conflicts(tmp_path) == []
    assert list_references(tmp_path)[0]["title_abstract_decision"] == "exclude"
    with pytest.raises(ValueError, match="two distinct reviewers"):
        record_screening_consensus(
            tmp_path, reference_id, "title_abstract", "include",
            "No independent second reviewer.", "Senior adjudicator"
        )


def test_screening_queue_tracks_pending_second_review_consensus_and_conflict(tmp_path) -> None:
    import_ris(tmp_path, RIS)
    reference_id = list_references(tmp_path)[0]["reference_id"]
    queue = screening_work_queue(tmp_path)
    assert len(queue) == 2
    title_abstract = next(item for item in queue if item["stage"] == "title_abstract")
    assert title_abstract["status"] == "pending"

    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "include", "", "Reviewer A"
    )
    title_abstract = next(
        item for item in screening_work_queue(tmp_path)
        if item["stage"] == "title_abstract"
    )
    assert title_abstract["status"] == "awaiting_second_review"

    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "include", "", "Reviewer B"
    )
    title_abstract = next(
        item for item in screening_work_queue(tmp_path)
        if item["stage"] == "title_abstract"
    )
    assert title_abstract["status"] == "consensus_include"

    record_screening_decision(
        tmp_path, reference_id, "title_abstract", "exclude", "New concern", "Reviewer B"
    )
    title_abstract = next(
        item for item in screening_work_queue(tmp_path)
        if item["stage"] == "title_abstract"
    )
    assert title_abstract["status"] == "conflict"


def test_screening_queue_marks_third_party_adjudication(tmp_path) -> None:
    import_ris(tmp_path, RIS)
    reference_id = list_references(tmp_path)[0]["reference_id"]
    record_screening_decision(
        tmp_path, reference_id, "full_text", "include", "", "Reviewer A"
    )
    record_screening_decision(
        tmp_path, reference_id, "full_text", "exclude", "Wrong population", "Reviewer B"
    )
    record_screening_consensus(
        tmp_path, reference_id, "full_text", "include",
        "Population meets the protocol criteria", "Senior adjudicator"
    )
    item = next(
        item for item in screening_work_queue(tmp_path)
        if item["stage"] == "full_text"
    )
    assert item["status"] == "adjudicated"
    assert item["consensus"]["adjudicator"] == "Senior adjudicator"


def test_screening_queue_validates_limit(tmp_path) -> None:
    with pytest.raises(ValueError, match="limit"):
        screening_work_queue(tmp_path, limit=0)
