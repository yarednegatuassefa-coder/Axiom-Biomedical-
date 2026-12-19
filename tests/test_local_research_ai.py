from __future__ import annotations

import json
import sqlite3

import pytest

import axiom.ai.local_research as local_research
from axiom.literature import import_ris, list_references, record_evidence_extraction


RIS = """TY  - JOUR
TI  - Antimicrobial resistance surveillance in Ethiopia
AU  - Abebe, A
PY  - 2024
JO  - Ethiopian Journal of Public Health
DO  - 10.1000/ethiopia
AB  - A fabricated abstract for software testing only.
KW  - antimicrobial resistance
KW  - Ethiopia
ER  -
"""


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def read(self, size=-1):
        return self.payload if size < 0 else self.payload[:size]


def _workspace(tmp_path):
    import_ris(tmp_path, RIS)
    return tmp_path, list_references(tmp_path)[0]["reference_id"]


def test_local_model_discovery_reads_only_local_ollama(monkeypatch) -> None:
    seen = []

    def fake_urlopen(request, timeout):
        seen.append(request.full_url)
        return FakeResponse({"models": [{"name": "qwen3:4b"}, {"model": "llama3.2:3b"}]})

    monkeypatch.setattr(local_research, "urlopen", fake_urlopen)
    assert axiom.ai.local_research.get_local_models() == ["llama3.2:3b", "qwen3:4b"]
    assert seen == ["http://127.0.0.1:11434/api/tags"]


def test_retrieval_uses_imported_references_and_only_verified_extractions(tmp_path) -> None:
    workspace, reference_id = _workspace(tmp_path)
    record_evidence_extraction(
        workspace, reference_id,
        {"key_findings": "Verified fabricated test result."},
        "Results, page 4", "Verified fabricated test excerpt.", "Reviewer", "verified",
    )
    record_evidence_extraction(
        workspace, reference_id,
        {"key_findings": "Unverified draft claim."},
        "Draft notes", "Unverified draft excerpt.", "Extractor", "draft",
    )
    evidence = axiom.ai.local_research.retrieve_literature_evidence(workspace, "Ethiopia antimicrobial resistance")
    assert len(evidence) == 1
    assert len(evidence[0]["verified_extractions"]) == 1
    assert evidence[0]["verified_extractions"][0]["evidence_location"] == "Results, page 4"


def test_local_research_answer_validates_quote_against_retrieved_source(tmp_path, monkeypatch) -> None:
    workspace, reference_id = _workspace(tmp_path)
    monkeypatch.setattr(local_research, "get_local_models", lambda: ["qwen3:4b"])
    generated = {
        "answer": "The imported abstract describes antimicrobial resistance surveillance in Ethiopia.",
        "claims": [{
            "claim": "The abstract describes antimicrobial resistance surveillance in Ethiopia.",
            "citations": [{
                "reference_id": reference_id,
                "quote": "A fabricated abstract for software testing only.",
            }],
        }],
        "limitations": ["Only one fabricated test record was retrieved."],
    }
    seen = []

    def fake_urlopen(request, timeout):
        seen.append(request.full_url)
        payload = json.loads(request.data)
        assert payload["model"] == "qwen3:4b"
        assert payload["stream"] is False
        assert payload["format"] == "json"
        return FakeResponse({"message": {"content": json.dumps(generated)}})

    monkeypatch.setattr(local_research, "urlopen", fake_urlopen)
    result = axiom.ai.local_research.ask_local_research_model(
        workspace, "qwen3:4b", "Summarize the Ethiopia antimicrobial resistance evidence."
    )
    assert result["citation_validation"] == "passed"
    assert result["status"] == "draft_for_human_review"
    assert result["claims"][0]["citation_validation"] == "passed"
    assert seen == ["http://127.0.0.1:11434/api/chat"]
    with sqlite3.connect(workspace / "ai-assistance.sqlite3") as db:
        row = db.execute(
            "SELECT model,citation_validation,status FROM ai_assistance_log"
        ).fetchone()
    assert row == ("qwen3:4b", "passed", "completed")


def test_local_research_flags_fabricated_or_unmatched_quotes(tmp_path, monkeypatch) -> None:
    workspace, reference_id = _workspace(tmp_path)
    monkeypatch.setattr(local_research, "get_local_models", lambda: ["qwen3:4b"])
    generated = {
        "answer": "An unsupported claim.",
        "claims": [{
            "claim": "The paper reports a fabricated numerical result.",
            "citations": [{
                "reference_id": reference_id,
                "quote": "This quotation does not occur in the source record.",
            }],
        }],
        "limitations": [],
    }
    monkeypatch.setattr(
        local_research,
        "urlopen",
        lambda request, timeout: FakeResponse({"message": {"content": json.dumps(generated)}}),
    )
    result = axiom.ai.local_research.ask_local_research_model(
        workspace, "qwen3:4b", "What does the Ethiopia paper report about resistance?"
    )
    assert result["citation_validation"] == "failed"
    assert result["claims"][0]["citations"][0]["citation_validation"] == "quote_not_found_in_source"
    assert result["answer"].startswith("No citation-checked claims")


def test_local_research_refuses_uninstalled_models_and_empty_retrieval(tmp_path, monkeypatch) -> None:
    workspace, _ = _workspace(tmp_path)
    monkeypatch.setattr(local_research, "get_local_models", lambda: ["qwen3:4b"])
    with pytest.raises(ValueError, match="not installed"):
        axiom.ai.local_research.ask_local_research_model(workspace, "missing:model", "A sufficiently long research question.")
    with pytest.raises(ValueError, match="No imported literature matched"):
        axiom.ai.local_research.ask_local_research_model(
            workspace, "qwen3:4b", "What do galaxies reveal about dark matter?"
        )


def test_ai_audit_log_stores_hashes_not_full_prompt_or_answer(tmp_path, monkeypatch) -> None:
    workspace, reference_id = _workspace(tmp_path)
    monkeypatch.setattr(local_research, "get_local_models", lambda: ["qwen3:4b"])
    generated = {"answer": "Insufficient evidence.", "claims": [], "limitations": ["No claims supported."]}
    monkeypatch.setattr(
        local_research,
        "urlopen",
        lambda request, timeout: FakeResponse({"message": {"content": json.dumps(generated)}}),
    )
    axiom.ai.local_research.ask_local_research_model(
        workspace, "qwen3:4b", "Summarize the imported antimicrobial resistance paper."
    )
    with sqlite3.connect(workspace / "ai-assistance.sqlite3") as db:
        columns = {row[1] for row in db.execute("PRAGMA table_info(ai_assistance_log)")}
        values = db.execute("SELECT * FROM ai_assistance_log").fetchone()
    assert "question" not in columns
    assert "answer" not in columns
    assert reference_id in values[4]
