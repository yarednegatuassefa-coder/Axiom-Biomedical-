from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

import pytest

from axiom.genomics.validation_fixture import prepare_reference_region


def test_prepare_reference_region_writes_exact_interval_and_checksums(tmp_path: Path) -> None:
    source = tmp_path / "source.fa"
    source.write_text(">chr1 description\nACGTAC\nGTACGT\n>chr2\nTTTT\n", encoding="utf-8")
    output = tmp_path / "out"
    report = prepare_reference_region(
        source,
        contig="chr1",
        start=3,
        end=10,
        output_dir=output,
        source_url="https://example.org/reference.fa",
        release="fixture-release-1",
        license_id="CC0-1.0",
    )
    fasta = output / "reference-region.fasta"
    manifest = output / "manifest.json"
    assert ">chr1:3-10" in fasta.read_text(encoding="utf-8")
    assert "GTACGTAC" in fasta.read_text(encoding="utf-8")
    loaded = json.loads(manifest.read_text(encoding="utf-8"))
    assert loaded["interval"]["length"] == 8
    assert loaded["source"]["sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert loaded["derived_file"]["sha256"] == hashlib.sha256(fasta.read_bytes()).hexdigest()
    assert report["fixture_status"] == "prepared_candidate_not_scientifically_validated"


def test_prepare_reference_region_reads_gzip_fasta(tmp_path: Path) -> None:
    source = tmp_path / "source.fa.gz"
    with gzip.open(source, "wt", encoding="utf-8") as stream:
        stream.write(">hap1\nAACCGGTT\n")
    prepare_reference_region(
        source, contig="hap1", start=2, end=6, output_dir=tmp_path / "out",
        source_url="https://example.org/source.fa.gz", release="v1", license_id="CC0-1.0",
    )
    assert "ACCGG" in (tmp_path / "out" / "reference-region.fasta").read_text()


@pytest.mark.parametrize(
    ("contig", "start", "end", "message"),
    [
        ("missing", 1, 2, "was not found"),
        ("chr1", 0, 2, "1-based inclusive"),
        ("chr1", 4, 2, "1-based inclusive"),
        ("chr1", 1, 99, "expected 99"),
    ],
)
def test_prepare_reference_region_rejects_invalid_requests(
    tmp_path: Path, contig: str, start: int, end: int, message: str
) -> None:
    source = tmp_path / "source.fa"
    source.write_text(">chr1\nACGT\n", encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        prepare_reference_region(
            source, contig=contig, start=start, end=end, output_dir=tmp_path / "out",
            source_url="https://example.org/source.fa", release="v1", license_id="CC0-1.0",
        )


def test_prepare_reference_region_rejects_duplicate_target_contig(tmp_path: Path) -> None:
    source = tmp_path / "source.fa"
    source.write_text(">chr1\nACGT\n>chr1 duplicate\nTGCA\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate target contig"):
        prepare_reference_region(
            source, contig="chr1", start=1, end=4, output_dir=tmp_path / "out",
            source_url="https://example.org/source.fa", release="v1", license_id="CC0-1.0",
        )


def test_prepare_reference_region_rejects_invalid_target_symbols(tmp_path: Path) -> None:
    source = tmp_path / "source.fa"
    source.write_text(">chr1\nACZT\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unsupported symbols"):
        prepare_reference_region(
            source, contig="chr1", start=1, end=4, output_dir=tmp_path / "out",
            source_url="https://example.org/source.fa", release="v1", license_id="CC0-1.0",
        )
