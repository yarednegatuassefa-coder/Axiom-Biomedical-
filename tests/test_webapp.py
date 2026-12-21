from __future__ import annotations

import base64
import gzip
from pathlib import Path

import pytest

from axiom.webapp import MAX_UPLOAD_BYTES, is_allowed_local_request, run_operation


def upload(name: str, content: bytes) -> dict[str, str]:
    return {"name": name, "content_base64": base64.b64encode(content).decode("ascii")}


def test_sequence_qc_uses_real_streaming_engine() -> None:
    result = run_operation({
        "operation": "sequence_qc",
        "files": [upload("sample.fasta", b">seq1\nACGTNN\n>seq2\nGGCC\n")],
    })
    assert result["summary"]["record_count"] == 2
    assert result["summary"]["total_bases"] == 10
    assert result["input"]["sha256"]


def test_sequence_qc_rejects_invalid_nucleotide_symbols() -> None:
    with pytest.raises(ValueError, match="invalid nucleotide"):
        run_operation({
            "operation": "sequence_qc",
            "files": [upload("sample.fasta", b">seq1\nACGTZ\n")],
        })


def test_unknown_operation_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unknown operation"):
        run_operation({"operation": "shell", "files": [upload("x.fa", b">x\nACGT\n")]})


def test_upload_size_limit_is_enforced() -> None:
    oversized = b"A" * (MAX_UPLOAD_BYTES + 1)
    with pytest.raises(ValueError, match="25 MiB"):
        run_operation({
            "operation": "sequence_qc",
            "files": [upload("large.fa", b">x\n" + oversized)],
        })


def test_gzip_sequence_qc_uses_streaming_engine() -> None:
    compressed = gzip.compress(b">seq1\nACGT\n")
    result = run_operation({
        "operation": "sequence_qc",
        "files": [upload("sample.fasta.gz", compressed)],
    })
    assert result["format"] == "fasta"
    assert result["summary"]["record_count"] == 1
    assert result["summary"]["total_bases"] == 4


def test_reference_registration_persists_and_validates_vcf(tmp_path, monkeypatch) -> None:
    from axiom import webapp

    workspace = tmp_path / "workbench"
    monkeypatch.setattr(webapp, "WORKSPACE_ROOT", workspace)
    monkeypatch.setattr(webapp, "REFERENCE_REGISTRY", workspace / "references.json")
    fasta = b">contig1 synthetic fixture\nTTATGCGTACGTNNAA\n"
    metadata = {
        "assembly_accession": "SYNTHETIC-WEB-001",
        "assembly_name": "Synthetic web test reference",
        "organism": "Synthetic test construct",
        "taxon_id": None,
        "source_name": "Axiom test fixture",
        "source_url": "https://example.invalid/synthetic",
        "retrieved_at": "2026-12-19T00:00:00Z",
        "license_or_terms": "Fabricated test data",
    }
    registered = run_operation({
        "operation": "register_reference",
        "files": [upload("reference.fasta", fasta)],
        "metadata": metadata,
    })
    assert registered["status"] == "registered"
    assert registered["contig_count"] == 1
    assert list((workspace / "reference-files").glob("*.fasta"))

    vcf = (
        b"##fileformat=VCFv4.3\n"
        b"##contig=<ID=contig1,length=16>\n"
        b"#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        b"contig1\t3\t.\tA\tG\t.\tPASS\t.\n"
    )
    validated = run_operation({
        "operation": "validate_vcf_reference",
        "files": [upload("check.vcf", vcf)],
        "assembly_accession": "SYNTHETIC-WEB-001",
    })
    assert validated["status"] == "valid"
    assert validated["records_ref_checked"] == 1



def test_workspace_registers_dataset_and_runs_allowlisted_csv_profile(tmp_path, monkeypatch) -> None:
    from axiom import webapp

    workspace = tmp_path / "workbench"
    monkeypatch.setattr(webapp, "WORKSPACE_ROOT", workspace)
    monkeypatch.setattr(webapp, "DATASET_DIR", workspace / "datasets")
    manifest = {
        "manifest_version": "1.0",
        "dataset_id": "SYNTHETIC-CSV-001",
        "title": "Synthetic test measurements",
        "description": "Fabricated rows for workspace integration tests.",
        "data_classification": "synthetic",
        "data_origin": "Axiom fabricated fixture",
        "access_basis": "Created locally for software testing",
        "consent_or_authority_reference": "Not applicable; synthetic data",
        "contains_direct_identifiers": False,
        "contains_indirect_identifiers": False,
        "permitted_uses": ["software testing"],
        "prohibited_uses": ["clinical interpretation"],
        "license_or_terms": "Fabricated test data; no external reuse restrictions",
        "created_at": "2026-12-19T00:00:00Z",
        "created_by": "Axiom test suite",
    }
    dataset = webapp.register_workspace_dataset({
        "manifest": manifest,
        "file": upload("measurements.csv", b"sample,value\nS1,10\nS2,\nS3,14\n"),
    })
    assert dataset["dataset_id"] == "SYNTHETIC-CSV-001"
    assert dataset["sha256"]
    assert len(webapp.list_datasets(workspace)) == 1

    workflow = {
        "workflow_version": "1.0",
        "workflow_id": "SYNTHETIC-CSV-PROFILE",
        "title": "Profile synthetic measurement table",
        "steps": [{
            "step_id": "profile_measurements",
            "operation": "csv_profile",
            "dataset_id": "SYNTHETIC-CSV-001",
            "output": "profile.json",
        }],
    }
    result = webapp.execute_workspace_workflow({"workflow": workflow})
    assert result["status"] == "succeeded"
    assert result["steps"][0]["row_count"] == 3
    assert result["steps"][0]["missing_values_by_column"]["value"] == 1
    assert Path(result["outputs"][0]["path"]).is_file()
    runs = webapp.list_runs(workspace)
    assert len(runs) == 1
    assert runs[0]["run_id"] == result["run_id"]


def test_workspace_rejects_restricted_dataset_before_persistence(tmp_path, monkeypatch) -> None:
    from axiom import webapp

    workspace = tmp_path / "workbench"
    monkeypatch.setattr(webapp, "WORKSPACE_ROOT", workspace)
    monkeypatch.setattr(webapp, "DATASET_DIR", workspace / "datasets")
    manifest = {
        "manifest_version": "1.0",
        "dataset_id": "RESTRICTED-001",
        "title": "Restricted data",
        "description": "Must be rejected.",
        "data_classification": "restricted",
        "data_origin": "Unknown",
        "access_basis": "Approval pending",
        "consent_or_authority_reference": "Pending",
        "contains_direct_identifiers": False,
        "contains_indirect_identifiers": False,
        "permitted_uses": ["research"],
        "prohibited_uses": [],
        "license_or_terms": "Restricted",
        "created_at": "2026-12-19T00:00:00Z",
        "created_by": "Test",
    }
    with pytest.raises(ValueError, match="Dataset manifest rejected"):
        webapp.register_workspace_dataset({
            "manifest": manifest,
            "file": upload("restricted.csv", b"value\n1\n"),
        })
    assert not (workspace / "datasets").exists()



def test_failed_workflow_is_persisted_with_provenance_and_audit_event(tmp_path, monkeypatch) -> None:
    import json
    import sqlite3

    from axiom import webapp

    workspace = tmp_path / "workbench"
    monkeypatch.setattr(webapp, "WORKSPACE_ROOT", workspace)
    monkeypatch.setattr(webapp, "DATASET_DIR", workspace / "datasets")
    manifest = {
        "manifest_version": "1.0",
        "dataset_id": "SYNTHETIC-FAIL-001",
        "title": "Synthetic integrity test",
        "description": "Fabricated fixture for failure-path testing.",
        "data_classification": "synthetic",
        "data_origin": "Axiom fabricated fixture",
        "access_basis": "Created locally for software testing",
        "consent_or_authority_reference": "Not applicable; synthetic data",
        "contains_direct_identifiers": False,
        "contains_indirect_identifiers": False,
        "permitted_uses": ["software testing"],
        "prohibited_uses": ["clinical interpretation"],
        "license_or_terms": "Fabricated test data",
        "created_at": "2026-12-19T00:00:00Z",
        "created_by": "Axiom test suite",
    }
    registered = webapp.register_workspace_dataset({
        "manifest": manifest,
        "file": upload("measurements.csv", b"sample,value\nS1,10\n"),
    })
    source = Path(registered["source_path"])
    source.write_bytes(b"sample,value\nS1,999\n")
    workflow = {
        "workflow_version": "1.0",
        "workflow_id": "SYNTHETIC-INTEGRITY-CHECK",
        "title": "Detect modified dataset",
        "steps": [{
            "step_id": "verify_dataset",
            "operation": "csv_profile",
            "dataset_id": "SYNTHETIC-FAIL-001",
            "output": "profile.json",
        }],
    }

    with pytest.raises(ValueError, match="Dataset integrity check failed"):
        webapp.execute_workspace_workflow({"workflow": workflow})

    runs = webapp.list_runs(workspace)
    assert len(runs) == 1
    assert runs[0]["status"] == "failed"
    provenance_path = Path(runs[0]["provenance_path"])
    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    assert provenance["status"] == "failed"
    assert provenance["failure"]["type"] == "ValueError"
    assert "integrity check failed" in provenance["failure"]["message"]

    with sqlite3.connect(workspace / "axiom-registry.sqlite3") as connection:
        events = connection.execute(
            "SELECT event_type FROM audit_events WHERE subject_id=? ORDER BY event_id",
            (runs[0]["run_id"],),
        ).fetchall()
    assert events == [("workflow.started",), ("workflow.failed",)]


def test_affine_alignment_is_available_through_local_workbench() -> None:
    result = run_operation({
        "operation": "align",
        "mode": "global",
        "gap_model": "affine",
        "gap_open_penalty": -3,
        "gap_extend_penalty": -1,
        "files": [
            upload("query.fasta", b">query\nACGT\n"),
            upload("target.fasta", b">target\nAGT\n"),
        ],
    })
    assert result["gap_model"] == "affine"
    assert result["scoring"]["gap_cost_convention"] == "open + (length - 1) * extend"
    assert result["alignment"]["algorithm"] == "needleman-wunsch-affine"
    assert result["alignment"]["score"] == 3


def test_alignment_api_rejects_unknown_gap_model() -> None:
    with pytest.raises(ValueError, match="Gap model"):
        run_operation({
            "operation": "align",
            "mode": "local",
            "gap_model": "unknown",
            "files": [
                upload("query.fasta", b">query\nACGT\n"),
                upload("target.fasta", b">target\nACGT\n"),
            ],
        })


def test_local_workbench_accepts_same_origin_loopback_requests() -> None:
    assert is_allowed_local_request({
        "Host": "127.0.0.1:8765",
        "Origin": "http://127.0.0.1:8765",
        "Sec-Fetch-Site": "same-origin",
    })
    assert is_allowed_local_request({"Host": "localhost:8765"})


def test_local_workbench_rejects_untrusted_host_headers() -> None:
    assert not is_allowed_local_request({
        "Host": "attacker.example",
        "Origin": "http://attacker.example",
        "Sec-Fetch-Site": "same-origin",
    })


def test_local_workbench_rejects_cross_origin_requests() -> None:
    assert not is_allowed_local_request({
        "Host": "127.0.0.1:8765",
        "Origin": "https://attacker.example",
        "Sec-Fetch-Site": "cross-site",
    })


def test_local_workbench_rejects_cross_site_fetch_metadata() -> None:
    assert not is_allowed_local_request({
        "Host": "localhost:8765",
        "Sec-Fetch-Site": "cross-site",
    })
