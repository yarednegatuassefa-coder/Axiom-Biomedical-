from pathlib import Path

import pytest

from axiom.genomics.reference import register_reference
from axiom.genomics.variant_normalization import normalize_allele, normalize_vcf_alleles


def _reference(tmp_path: Path):
    fasta = tmp_path / "repeat.fa"
    fasta.write_text(">chr1\nCAAAAAAGTCCGTACGT\n", encoding="ascii")
    metadata = tmp_path / "metadata.json"
    metadata.write_text(
        '{"assembly_accession":"SYNTHETIC-NORM-1","assembly_name":"Synthetic repeat",'
        '"organism":"Synthetic construct","taxon_id":null,"source_name":"Axiom test",'
        '"source_url":"https://example.invalid/synthetic","retrieved_at":"2026-12-19T00:00:00Z",'
        '"license_or_terms":"Synthetic fixture"}',
        encoding="utf-8",
    )
    registry = tmp_path / "registry.json"
    register_reference(fasta, metadata, registry)
    from axiom.genomics.reference import load_reference
    return load_reference(registry, "SYNTHETIC-NORM-1"), registry


def test_normalizes_homopolymer_deletion_to_leftmost_representation(tmp_path):
    reference, _ = _reference(tmp_path)
    result = normalize_allele(reference, "chr1", 5, "AA", "A")
    assert (result["position"], result["reference"], result["alternate"]) == (1, "CA", "C")
    assert result["left_shift_bases"] == 4


def test_normalizes_insertion_and_preserves_reference_match(tmp_path):
    reference, _ = _reference(tmp_path)
    result = normalize_allele(reference, "chr1", 5, "A", "AA")
    assert (result["position"], result["reference"], result["alternate"]) == (1, "C", "CA")
    assert result["changed"] is True


def test_minimizes_non_repeat_mnp_without_left_shift(tmp_path):
    reference, _ = _reference(tmp_path)
    result = normalize_allele(reference, "chr1", 9, "TCC", "TGC")
    assert result["position"] == 10
    assert result["reference"] == "C"
    assert result["alternate"] == "G"


def test_rejects_ref_mismatch_before_normalization(tmp_path):
    reference, _ = _reference(tmp_path)
    with pytest.raises(ValueError, match="REF mismatch"):
        normalize_allele(reference, "chr1", 5, "C", "T")


def test_normalizes_each_multiallelic_alt_without_mutating_source_record(tmp_path):
    _, registry = _reference(tmp_path)
    vcf = tmp_path / "multi.vcf"
    original = (
        "##fileformat=VCFv4.3\n"
        "##contig=<ID=chr1,length=17>\n"
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        "chr1\t5\t.\tA\tAA,AT\t.\tPASS\t.\n"
    )
    vcf.write_text(original, encoding="utf-8")
    result = normalize_vcf_alleles(vcf, registry, "SYNTHETIC-NORM-1")
    assert result["sequence_alleles_normalized"] == 2
    assert result["variants"][0]["allele_index"] == 1
    assert result["variants"][1]["allele_index"] == 2
    assert all(item["original_record"] in original for item in result["variants"])
    assert vcf.read_text(encoding="utf-8") == original


def test_preserves_symbolic_alt_in_skipped_output(tmp_path):
    _, registry = _reference(tmp_path)
    vcf = tmp_path / "symbolic.vcf"
    vcf.write_text(
        "##fileformat=VCFv4.3\n"
        "##contig=<ID=chr1,length=17>\n"
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        "chr1\t5\t.\tA\t<DEL>\t.\tPASS\t.\n",
        encoding="utf-8",
    )
    result = normalize_vcf_alleles(vcf, registry, "SYNTHETIC-NORM-1")
    assert result["sequence_alleles_normalized"] == 0
    assert result["symbolic_alleles_preserved"] == 1
    assert result["skipped"][0]["original_record"].endswith("<DEL>\t.\tPASS\t.")
