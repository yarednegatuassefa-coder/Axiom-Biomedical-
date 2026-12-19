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
    compressed = gzip.compress(b">seq1\\nACGT\\n")
    result = run_operation({
        "operation": "sequence_qc",
        "files": [upload("sample.fasta.gz", compressed)],
    })
    assert result["format"] == "fasta"
    assert result["summary"]["record_count"] == 1
    assert result["summary"]["total_bases"] == 4
