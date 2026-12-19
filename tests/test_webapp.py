from __future__ import annotations

import base64
import gzip

import pytest

from axiom.webapp import MAX_UPLOAD_BYTES, run_operation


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
    import axiom.webapp as webapp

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
