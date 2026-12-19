from __future__ import annotations

import json
import sqlite3

import pytest

from axiom.literature import import_ris, list_references
from axiom.projects import (
    add_milestone,
    create_project,
    get_project,
    link_project_resource,
    list_projects,
    record_protocol_deviation,
    save_protocol_version,
    update_milestone_status,
    update_project_status,
    verify_project_event_chain,
)

PROTOCOL = {
    "protocol_schema_version": "1.0",
    "research_question": "What published evidence describes antimicrobial resistance in the target setting?",
    "objectives": ["Map study locations", "Describe reported resistance patterns"],
    "eligibility_criteria": {
        "include": ["Human-health studies", "Ethiopia setting"],
        "exclude": ["Animal-only studies", "Editorials"],
    },
    "search_strategy": {
        "databases": ["PubMed", "Europe PMC"],
        "queries": ["antimicrobial resistance AND Ethiopia"],
        "search_dates": ["2026-12-19"],
    },
    "data_management_plan": "Store public bibliographic metadata and source-anchored extracts locally.",
    "analysis_plan": "Descriptive evidence mapping; no pooled clinical effect estimates.",
    "outcomes": ["Study count", "Geographic coverage", "Organism and antimicrobial categories"],
}


def _project(tmp_path):
    return create_project(
        tmp_path, "AMR-ETH-001", "Ethiopia AMR evidence map",
        "What published evidence describes AMR in Ethiopia?",
        "A public literature evidence map.", "Research lead",
    )


def test_project_creation_and_status_updates_are_audited(tmp_path) -> None:
    project = _project(tmp_path)
    assert project["project"]["status"] == "draft"
    updated = update_project_status(tmp_path, "AMR-ETH-001", "active")
    assert updated["status"] == "active"
    assert list_projects(tmp_path)[0]["status"] == "active"
    chain = verify_project_event_chain(tmp_path)
    assert chain["valid"] is True
    assert chain["event_count"] == 2


def test_protocol_versions_are_immutable_and_identical_saves_are_idempotent(tmp_path) -> None:
    _project(tmp_path)
    first = save_protocol_version(tmp_path, "AMR-ETH-001", PROTOCOL, "Research lead", "Initial protocol")
    same = save_protocol_version(tmp_path, "AMR-ETH-001", PROTOCOL, "Research lead", "No change")
    amended_protocol = json.loads(json.dumps(PROTOCOL))
    amended_protocol["analysis_plan"] = "Descriptive evidence mapping with stratification by region."
    second = save_protocol_version(
        tmp_path, "AMR-ETH-001", amended_protocol, "Research lead", "Clarified stratification plan"
    )
    detail = get_project(tmp_path, "AMR-ETH-001")
    assert first["version_no"] == 1
    assert same["unchanged"] is True
    assert second["version_no"] == 2
    assert len(detail["protocol_versions"]) == 2
    assert detail["protocol_versions"][0]["protocol"]["analysis_plan"] == PROTOCOL["analysis_plan"]
    assert detail["protocol_versions"][1]["protocol"]["analysis_plan"] == amended_protocol["analysis_plan"]


def test_protocol_schema_rejects_unknown_or_missing_fields(tmp_path) -> None:
    _project(tmp_path)
    invalid = dict(PROTOCOL)
    invalid["unsupported"] = "not allowed"
    with pytest.raises(ValueError, match="Unknown protocol fields"):
        save_protocol_version(tmp_path, "AMR-ETH-001", invalid, "Research lead", "Test")
    invalid = dict(PROTOCOL)
    invalid.pop("analysis_plan")
    with pytest.raises(ValueError, match="Missing protocol fields"):
        save_protocol_version(tmp_path, "AMR-ETH-001", invalid, "Research lead", "Test")


def test_project_can_link_existing_literature_reference(tmp_path) -> None:
    _project(tmp_path)
    ris = "TY  - JOUR\nTI  - Example AMR paper\nAU  - Example, A\nPY  - 2025\nER  -\n"
    import_ris(tmp_path, ris)
    reference_id = list_references(tmp_path)[0]["reference_id"]
    linked = link_project_resource(
        tmp_path, "AMR-ETH-001", "literature_reference", reference_id, "Included in evidence map."
    )
    assert linked["resource_id"] == reference_id
    assert get_project(tmp_path, "AMR-ETH-001")["resources"][0]["resource_type"] == "literature_reference"


def test_project_rejects_unregistered_resources(tmp_path) -> None:
    _project(tmp_path)
    with pytest.raises(ValueError, match="Literature reference not found"):
        link_project_resource(tmp_path, "AMR-ETH-001", "literature_reference", "0" * 32)


def test_milestones_and_protocol_deviations_are_traceable(tmp_path) -> None:
    _project(tmp_path)
    save_protocol_version(tmp_path, "AMR-ETH-001", PROTOCOL, "Research lead", "Initial protocol")
    milestone = add_milestone(
        tmp_path, "AMR-ETH-001", "Complete database searches",
        "Run and archive the predefined search strategy.", "2027-01-15", "Reviewer A"
    )
    updated = update_milestone_status(tmp_path, milestone["milestone_id"], "completed")
    deviation = record_protocol_deviation(
        tmp_path, "AMR-ETH-001", 1, "Added a supplementary database.",
        "The original database coverage was incomplete.",
        "Additional records will be screened and documented separately.",
        "Research lead", "Principal reviewer",
    )
    project = get_project(tmp_path, "AMR-ETH-001")
    assert updated["status"] == "completed"
    assert deviation["protocol_version"] == 1
    assert project["milestones"][0]["status"] == "completed"
    assert project["deviations"][0]["approved_by"] == "Principal reviewer"
    assert verify_project_event_chain(tmp_path)["valid"] is True


def test_deviation_requires_existing_protocol_version(tmp_path) -> None:
    _project(tmp_path)
    with pytest.raises(ValueError, match="protocol version does not exist"):
        record_protocol_deviation(
            tmp_path, "AMR-ETH-001", 99, "Change", "Reason", "Impact", "Research lead"
        )


def test_project_event_chain_detects_tampering(tmp_path) -> None:
    _project(tmp_path)
    db = sqlite3.connect(tmp_path / "projects.sqlite3")
    db.execute("UPDATE project_events SET details_json='{}' WHERE sequence=1")
    db.commit()
    db.close()
    result = verify_project_event_chain(tmp_path)
    assert result["valid"] is False
    assert any(item["issue"] == "event_hash_mismatch" for item in result["errors"])


def test_protocol_content_tampering_is_reported(tmp_path) -> None:
    _project(tmp_path)
    save_protocol_version(tmp_path, "AMR-ETH-001", PROTOCOL, "Research lead", "Initial protocol")
    with sqlite3.connect(tmp_path / "projects.sqlite3") as db:
        db.execute(
            "UPDATE protocol_versions SET protocol_json=? WHERE project_id=? AND version_no=1",
            ('{"tampered":true}', "AMR-ETH-001"),
        )
    detail = get_project(tmp_path, "AMR-ETH-001")
    assert detail["protocol_versions"][0]["integrity_status"] == "mismatch"


def test_milestone_due_date_requires_iso_format(tmp_path) -> None:
    _project(tmp_path)
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        add_milestone(
            tmp_path, "AMR-ETH-001", "Milestone", "Description",
            "15/01/2027", "Research lead"
        )
