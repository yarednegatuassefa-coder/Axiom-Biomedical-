from pathlib import Path

import pytest

from axiom.genomics.differential_alignment import (
    compare_alignment_scores,
    read_single_fasta,
)


def test_read_single_fasta(tmp_path: Path) -> None:
    fasta = tmp_path / "one.fa"
    fasta.write_text(">query description\nacgt\nAC\n", encoding="utf-8")
    record_id, sequence = read_single_fasta(fasta, label="Query")
    assert record_id == "query"
    assert sequence == "ACGTAC"


def test_read_single_fasta_rejects_multiple_records(tmp_path: Path) -> None:
    fasta = tmp_path / "two.fa"
    fasta.write_text(">one\nACGT\n>two\nTGCA\n", encoding="utf-8")
    with pytest.raises(ValueError, match="exactly one"):
        read_single_fasta(fasta, label="Query")


def test_read_single_fasta_enforces_size_limit(tmp_path: Path) -> None:
    fasta = tmp_path / "large.fa"
    fasta.write_text(">one\nACGTACGT\n", encoding="utf-8")
    with pytest.raises(ValueError, match="safety limit"):
        read_single_fasta(fasta, label="Query", max_bases=4)


def test_read_single_fasta_rejects_sequence_before_header(tmp_path: Path) -> None:
    fasta = tmp_path / "invalid.fa"
    fasta.write_text("ACGT\n", encoding="utf-8")
    with pytest.raises(ValueError, match="before its header"):
        read_single_fasta(fasta, label="Query")


def test_compare_rejects_unknown_mode_before_optional_import() -> None:
    with pytest.raises(ValueError, match="mode must be one of"):
        compare_alignment_scores("ACGT", "ACGT", mode="semi-global")


def test_compare_enforces_cell_limit_before_optional_import() -> None:
    with pytest.raises(ValueError, match="cell limit"):
        compare_alignment_scores("A" * 10, "A" * 10, max_cells=100)
