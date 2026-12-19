from io import StringIO

import pytest

from axiom.genomics.sequence_io import iter_fasta, iter_fastq
from axiom.genomics.sequence_qc import profile_sequence, profile_sequences


def test_fasta_multiline_records_and_comments():
    records = list(iter_fasta(StringIO("; generated fixture\n>seq-1 description\nACGT\nNN\n>seq-2\nGGCC\n")))
    assert [(record.identifier, record.sequence) for record in records] == [
        ("seq-1", "ACGTNN"), ("seq-2", "GGCC")
    ]


def test_fasta_rejects_sequence_before_header():
    with pytest.raises(ValueError, match="before first FASTA header"):
        list(iter_fasta(StringIO("ACGT\n>later\nTT\n")))


def test_fasta_rejects_invalid_symbols():
    with pytest.raises(ValueError, match="invalid nucleotide symbols"):
        list(iter_fasta(StringIO(">bad\nACGTZ\n")))


def test_fasta_accepts_alignment_gap_symbols():
    record = list(iter_fasta(StringIO(">aligned\\nACGT.-\\n")))[0]
    assert record.sequence == "ACGT--"


def test_fasta_rejects_empty_record():
    with pytest.raises(ValueError, match="empty sequence"):
        list(iter_fasta(StringIO(">empty\n>next\nAC\n")))


def test_fastq_parses_wrapped_sequence_and_quality():
    records = list(iter_fastq(StringIO("@read-1 sample\nACG\nTN\n+\nIII\nII\n")))
    assert len(records) == 1
    assert records[0].sequence == "ACGTN"
    assert records[0].qualities == (40, 40, 40, 40, 40)


def test_fastq_rejects_quality_length_mismatch():
    with pytest.raises(ValueError, match="Truncated FASTQ quality"):
        list(iter_fastq(StringIO("@read\nACGT\n+\nII\n")))


def test_fastq_rejects_missing_plus_separator():
    with pytest.raises(ValueError, match="missing '\+' separator"):
        list(iter_fastq(StringIO("@read\nACGT\n")))


def test_fastq_rejects_invalid_quality_characters():
    with pytest.raises(ValueError, match="invalid Phred\+33"):
        list(iter_fastq(StringIO("@read\nAC\n+\nI\x01\n")))


def test_sequence_qc_excludes_ambiguous_bases_from_gc_denominator():
    record = list(iter_fasta(StringIO(">sample\nACGTRYN\n")))[0]
    qc = profile_sequence(record)
    assert qc.length == 7
    assert qc.gc_count == 2
    assert qc.gc_percent == pytest.approx(50.0)
    assert qc.ambiguous_count == 3
    assert qc.n_count == 1
    assert qc.gap_count == 0


def test_fastq_quality_statistics():
    record = list(iter_fastq(StringIO("@read\nACGT\n+\n!5?I\n")))[0]
    qc = profile_sequence(record)
    assert qc.mean_phred == pytest.approx(22.5)
    assert qc.median_phred == pytest.approx(25.0)
    assert qc.q20_fraction == pytest.approx(0.75)
    assert qc.q30_fraction == pytest.approx(0.5)


def test_collection_profile_tracks_duplicate_identifiers():
    records = list(iter_fasta(StringIO(">same\nACGT\n>same\nGGCC\n")))
    summary = profile_sequences(records)
    assert summary["record_count"] == 2
    assert summary["total_bases"] == 8
    assert summary["duplicate_identifiers"] == ["same"]


def test_collection_profile_rejects_empty_collection():
    with pytest.raises(ValueError, match="empty sequence collection"):
        profile_sequences([])


def test_rna_qc_counts_uracil_in_canonical_denominator():
    from axiom.genomics.sequence_io import RNA_IUPAC

    record = list(iter_fasta(StringIO(">rna\\nACGU\\n"), alphabet=RNA_IUPAC))[0]
    qc = profile_sequence(record)
    assert qc.gc_percent == pytest.approx(50.0)
    assert qc.u_count == 1
    assert qc.t_count == 0


def test_collection_profile_counts_alignment_gaps():
    records = list(iter_fasta(StringIO(">aligned\\nAC-G\\n")))
    summary = profile_sequences(records)
    assert summary["gap_bases"] == 1
    assert summary["gc_percent"] == pytest.approx(66.6666667)
