from io import StringIO
import gzip

import pytest

from axiom.genomics.sequence_io import iter_fasta, iter_fastq, iter_sequences, validate_paired_fastq
from axiom.genomics.sequence_qc import profile_sequence, profile_sequences


def test_fasta_multiline_records_and_comments():
    records = list(iter_fasta(StringIO("; generated fixture\n>seq-1 description\nACGT\nNN\n>seq-2\nGGCC\n")))
    assert [(record.identifier, record.sequence) for record in records] == [("seq-1", "ACGTNN"), ("seq-2", "GGCC")]


def test_fasta_rejects_sequence_before_header():
    with pytest.raises(ValueError, match="before first FASTA header"):
        list(iter_fasta(StringIO("ACGT\n>later\nTT\n")))


def test_fasta_rejects_invalid_symbols():
    with pytest.raises(ValueError, match="invalid nucleotide symbols"):
        list(iter_fasta(StringIO(">bad\nACGTZ\n")))


def test_fasta_accepts_alignment_gap_symbols():
    assert next(iter_fasta(StringIO(">aligned\nACGT.-\n"))).sequence == "ACGT--"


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
    with pytest.raises(ValueError, match=r"missing '\+' separator"):
        list(iter_fastq(StringIO("@read\nACGT\n")))


def test_fastq_rejects_invalid_quality_characters():
    with pytest.raises(ValueError, match=r"invalid Phred\+33"):
        list(iter_fastq(StringIO("@read\nAC\n+\nI\x01\n")))


def test_sequence_qc_excludes_ambiguous_bases_from_gc_denominator():
    qc = profile_sequence(next(iter_fasta(StringIO(">sample\nACGTRYN\n"))))
    assert qc.length == 7 and qc.gc_count == 2
    assert qc.gc_percent == pytest.approx(50.0)
    assert qc.ambiguous_count == 3 and qc.n_count == 1 and qc.gap_count == 0


def test_fastq_quality_statistics():
    qc = profile_sequence(next(iter_fastq(StringIO("@read\nACGT\n+\n!5?I\n"))))
    assert qc.mean_phred == pytest.approx(22.5)
    assert qc.median_phred == pytest.approx(25.0)
    assert qc.q20_fraction == pytest.approx(0.75)
    assert qc.q30_fraction == pytest.approx(0.5)


def test_collection_profile_tracks_duplicate_identifiers():
    summary = profile_sequences(iter_fasta(StringIO(">same\nACGT\n>same\nGGCC\n")))
    assert summary["record_count"] == 2
    assert summary["total_bases"] == 8
    assert summary["duplicate_identifiers"] == ["same"]


def test_collection_profile_rejects_empty_collection():
    with pytest.raises(ValueError, match="empty sequence collection"):
        profile_sequences([])


def test_rna_qc_counts_uracil_in_canonical_denominator():
    from axiom.genomics.sequence_io import RNA_IUPAC
    qc = profile_sequence(next(iter_fasta(StringIO(">rna\nACGU\n"), alphabet=RNA_IUPAC)))
    assert qc.gc_percent == pytest.approx(50.0)
    assert qc.u_count == 1 and qc.t_count == 0


def test_collection_profile_counts_alignment_gaps():
    summary = profile_sequences(iter_fasta(StringIO(">aligned\nAC-G\n")))
    assert summary["gap_bases"] == 1
    assert summary["gc_percent"] == pytest.approx(66.6666667)


def test_gzip_fastq_is_detected_by_magic_not_extension(tmp_path):
    path = tmp_path / "reads.data"
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.write("@read1\nACGT\n+\nIIII\n")
    records = list(iter_sequences(path, "fastq"))
    assert [(record.identifier, record.sequence) for record in records] == [("read1", "ACGT")]


def test_plain_fastq_with_gz_suffix_is_not_misread_as_compressed(tmp_path):
    path = tmp_path / "reads.fastq.gz"
    path.write_text("@read1\nACGT\n+\nIIII\n", encoding="utf-8")
    assert next(iter_sequences(path, "fastq")).sequence == "ACGT"


def test_paired_fastq_validates_slash_mate_suffixes(tmp_path):
    read1, read2 = tmp_path / "r1.fastq", tmp_path / "r2.fastq"
    read1.write_text("@clusterA/1\nACGT\n+\nIIII\n", encoding="utf-8")
    read2.write_text("@clusterA/2\nTGCA\n+\nIIII\n", encoding="utf-8")
    summary = validate_paired_fastq(read1, read2)
    assert summary.read_pairs == 1
    assert summary.read1_bases == summary.read2_bases == 4


def test_paired_fastq_validates_illumina_mate_fields(tmp_path):
    read1, read2 = tmp_path / "r1.fastq", tmp_path / "r2.fastq"
    read1.write_text("@clusterA 1:N:0:ATCG\nACGT\n+\nIIII\n", encoding="utf-8")
    read2.write_text("@clusterA 2:N:0:ATCG\nTGCA\n+\nIIII\n", encoding="utf-8")
    assert validate_paired_fastq(read1, read2).read_pairs == 1


def test_paired_fastq_rejects_mismatched_identifiers(tmp_path):
    read1, read2 = tmp_path / "r1.fastq", tmp_path / "r2.fastq"
    read1.write_text("@clusterA/1\nACGT\n+\nIIII\n", encoding="utf-8")
    read2.write_text("@clusterB/2\nTGCA\n+\nIIII\n", encoding="utf-8")
    with pytest.raises(ValueError, match="identifier mismatch"):
        validate_paired_fastq(read1, read2)


def test_paired_fastq_rejects_wrong_mate_annotation(tmp_path):
    read1, read2 = tmp_path / "r1.fastq", tmp_path / "r2.fastq"
    read1.write_text("@clusterA/2\nACGT\n+\nIIII\n", encoding="utf-8")
    read2.write_text("@clusterA/2\nTGCA\n+\nIIII\n", encoding="utf-8")
    with pytest.raises(ValueError, match="annotated as mate 2"):
        validate_paired_fastq(read1, read2)


def test_paired_fastq_rejects_unequal_record_counts(tmp_path):
    read1, read2 = tmp_path / "r1.fastq", tmp_path / "r2.fastq"
    read1.write_text("@clusterA/1\nACGT\n+\nIIII\n@clusterB/1\nACGT\n+\nIIII\n", encoding="utf-8")
    read2.write_text("@clusterA/2\nTGCA\n+\nIIII\n", encoding="utf-8")
    with pytest.raises(ValueError, match="record-count mismatch"):
        validate_paired_fastq(read1, read2)


def test_paired_fastq_rejects_empty_inputs(tmp_path):
    read1, read2 = tmp_path / "r1.fastq", tmp_path / "r2.fastq"
    read1.write_text("", encoding="utf-8")
    read2.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="no read pairs"):
        validate_paired_fastq(read1, read2)
