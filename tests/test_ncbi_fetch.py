from __future__ import annotations

import hashlib
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from axiom.genomics.ncbi_fetch import fetch_ncbi_reference_region


def _mock_response(body: bytes) -> MagicMock:
    response = MagicMock()
    response.status = 200
    response.read.return_value = body
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    return response


def test_fetch_ncbi_region_writes_fasta_and_provenance(tmp_path: Path, monkeypatch) -> None:
    body = b">NC_000913.3:10-17 Escherichia coli\nACGTACGT\n"
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda request, timeout: _mock_response(body),
    )
    report = fetch_ncbi_reference_region(
        "NC_000913.3", start=10, end=17, output_dir=tmp_path / "out",
        email="research@example.org",
    )
    fasta = tmp_path / "out" / "reference-region.fasta"
    assert "ACGTACGT" in fasta.read_text(encoding="utf-8")
    assert report["source"]["raw_response_sha256"] == hashlib.sha256(body).hexdigest()
    assert report["derived_file"]["sha256"] == hashlib.sha256(fasta.read_bytes()).hexdigest()


@pytest.mark.parametrize(
    ("accession", "start", "end", "email", "message"),
    [
        ("NC_000913", 1, 10, "a@b.org", "versioned accession"),
        ("NC_000913.3", 0, 10, "a@b.org", "1-based inclusive"),
        ("NC_000913.3", 1, 10001, "a@b.org", "10,000-base limit"),
        ("NC_000913.3", 1, 10, "not-an-email", "valid address"),
    ],
)
def test_fetch_ncbi_region_rejects_invalid_arguments(
    tmp_path: Path, accession: str, start: int, end: int, email: str, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        fetch_ncbi_reference_region(
            accession, start=start, end=end, output_dir=tmp_path / "out", email=email
        )


def test_fetch_ncbi_region_rejects_wrong_response_header(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda request, timeout: _mock_response(b">NC_000913.2:1-4\nACGT\n"),
    )
    with pytest.raises(ValueError, match="does not match"):
        fetch_ncbi_reference_region(
            "NC_000913.3", start=1, end=4, output_dir=tmp_path / "out",
            email="research@example.org",
        )


def test_fetch_ncbi_region_rejects_wrong_sequence_length(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda request, timeout: _mock_response(b">NC_000913.3:1-4\nACG\n"),
    )
    with pytest.raises(ValueError, match="expected exactly 4"):
        fetch_ncbi_reference_region(
            "NC_000913.3", start=1, end=4, output_dir=tmp_path / "out",
            email="research@example.org",
        )


def test_fetch_ncbi_region_does_not_require_personal_email(tmp_path: Path, monkeypatch) -> None:
    body = b">NC_000913.3:1-4\nACGT\n"
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["user_agent"] = request.get_header("User-agent")
        return _mock_response(body)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    report = fetch_ncbi_reference_region(
        "NC_000913.3", start=1, end=4, output_dir=tmp_path / "out"
    )
    assert "email=" not in captured["url"]
    assert captured["user_agent"] == "AxiomBiomedical/0.1"
    assert report["source"]["contact_email_supplied"] is False
