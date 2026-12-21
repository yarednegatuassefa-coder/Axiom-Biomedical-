import gzip
import json
from pathlib import Path

import pytest

from axiom.genomics.reference import (
    build_fasta_index,
    fetch_reference_sequence,
    load_reference,
    register_reference,
    validate_vcf_reference,
)


def metadata_file(tmp_path: Path, accession: str = "SYNTHETIC-TEST-1") -> Path:
    path = tmp_path / "metadata.json"
    path.write_text(json.dumps({
        "assembly_accession": accession,
        "assembly_name": "Fabricated reference fixture",
        "organism": "Synthetic test construct; not a biological organism",
        "taxon_id": None,
        "source_name": "Axiom synthetic software fixture",
        "source_url": "https://example.invalid/axiom-synthetic-reference",
        "retrieved_at": "2026-12-19T00:00:00Z",
        "license_or_terms": "Fabricated test data; no external source",
    }), encoding="utf-8")
    return path


def reference_file(tmp_path: Path) -> Path:
    path = tmp_path / "reference.fa"
    path.write_text(">ctg1 synthetic contig\nACGTAC\nGTACGT\n>ctg2\nNNNN\n", encoding="ascii")
    return path


def test_builds_index_and_fetches_across_wrapped_lines(tmp_path):
    fasta = reference_file(tmp_path)
    index = tmp_path / "reference.fa.fai"
    contigs = build_fasta_index(fasta, index)
    assert [(c.name, c.length) for c in contigs] == [("ctg1", 12), ("ctg2", 4)]
    record = {
        "fasta_path": str(fasta),
        "contigs": [
            {"name": c.name, "length": c.length, "offset": c.offset,
             "line_bases": c.line_bases, "line_width": c.line_width}
            for c in contigs
        ],
    }
    assert fetch_reference_sequence(record, "ctg1", 4, 9) == "ACGTA"
    assert fetch_reference_sequence(record, "ctg2", 0, 4) == "NNNN"
    assert len(index.read_text(encoding="utf-8").splitlines()) == 2


def test_build_index_supports_crlf(tmp_path):
    fasta = tmp_path / "crlf.fa"
    fasta.write_bytes(b">ctg1\r\nACGT\r\nTGCA\r\n")
    index = tmp_path / "crlf.fa.fai"
    contigs = build_fasta_index(fasta, index)
    record = {"fasta_path": str(fasta), "contigs": [
        {"name": c.name, "length": c.length, "offset": c.offset,
         "line_bases": c.line_bases, "line_width": c.line_width}
        for c in contigs
    ]}
    assert fetch_reference_sequence(record, "ctg1", 2, 7) == "GTTGC"


@pytest.mark.parametrize("content, message", [
    (">dup\nACGT\n>dup\nTGCA\n", "Duplicate reference contig"),
    ("ACGT\n>ctg\nACGT\n", "before the first FASTA header"),
    (">empty\n", "has no sequence"),
    (">bad\nACGTZ\n", "Invalid reference symbols"),
    (">ctg\nACGT\nAC\nTGCA\n", "Non-final short sequence line"),
    (">ctg\nACGT\n\nTGCA\n", "Blank sequence line"),
])
def test_rejects_malformed_reference_fasta(tmp_path, content, message):
    fasta = tmp_path / "bad.fa"
    fasta.write_text(content, encoding="ascii")
    with pytest.raises(ValueError, match=message):
        build_fasta_index(fasta, tmp_path / "bad.fa.fai")


def test_registers_reference_and_is_idempotent(tmp_path):
    fasta = reference_file(tmp_path)
    metadata = metadata_file(tmp_path)
    registry = tmp_path / "references.json"
    first = register_reference(fasta, metadata, registry)
    second = register_reference(fasta, metadata, registry)
    assert first["fasta_sha256"] == second["fasta_sha256"]
    loaded = load_reference(registry, "SYNTHETIC-TEST-1")
    assert loaded["total_bases"] == 16
    assert loaded["contig_count"] == 2


def test_rejects_accession_collision_with_different_fasta(tmp_path):
    fasta = reference_file(tmp_path)
    metadata = metadata_file(tmp_path)
    registry = tmp_path / "references.json"
    register_reference(fasta, metadata, registry)
    other = tmp_path / "other.fa"
    other.write_text(">ctg1\nAAAA\n", encoding="ascii")
    with pytest.raises(ValueError, match="different FASTA checksum"):
        register_reference(other, metadata, registry)


def test_detects_reference_mutation_after_registration(tmp_path):
    fasta = reference_file(tmp_path)
    registry = tmp_path / "references.json"
    register_reference(fasta, metadata_file(tmp_path), registry)
    fasta.write_text(">ctg1\nAAAA\n", encoding="ascii")
    with pytest.raises(ValueError, match="checksum changed"):
        load_reference(registry, "SYNTHETIC-TEST-1")


def test_vcf_reference_validation_passes_and_rejects_mismatch(tmp_path):
    fasta = reference_file(tmp_path)
    registry = tmp_path / "references.json"
    register_reference(fasta, metadata_file(tmp_path), registry)
    vcf = tmp_path / "valid.vcf"
    vcf.write_text(
        "##fileformat=VCFv4.3\n"
        "##contig=<ID=ctg1,length=12>\n"
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        "ctg1\t5\t.\tACG\tA\t.\tPASS\t.\n",
        encoding="utf-8",
    )
    result = validate_vcf_reference(vcf, registry, "SYNTHETIC-TEST-1")
    assert result["records_ref_checked"] == 1
    vcf.write_text(
        "##fileformat=VCFv4.3\n"
        "##contig=<ID=ctg1,length=12>\n"
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        "ctg1\t5\t.\tTTT\tA\t.\tPASS\t.\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="REF mismatch at ctg1:5"):
        validate_vcf_reference(vcf, registry, "SYNTHETIC-TEST-1")


def test_vcf_reference_validation_rejects_unknown_contig(tmp_path):
    fasta = reference_file(tmp_path)
    registry = tmp_path / "references.json"
    register_reference(fasta, metadata_file(tmp_path), registry)
    vcf = tmp_path / "unknown.vcf"
    vcf.write_text(
        "##fileformat=VCFv4.3\n"
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        "chrUnknown\t1\t.\tA\tG\t.\tPASS\t.\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="absent from reference"):
        validate_vcf_reference(vcf, registry, "SYNTHETIC-TEST-1")


def test_load_reference_rejects_missing_assembly(tmp_path):
    with pytest.raises(ValueError, match="not registered"):
        load_reference(tmp_path / "missing.json", "UNKNOWN")


def test_registry_keeps_separate_indexes_for_multiple_assemblies(tmp_path):
    fasta = reference_file(tmp_path)
    registry = tmp_path / "references.json"
    first = register_reference(fasta, metadata_file(tmp_path, "SYNTHETIC-A"), registry)
    metadata = metadata_file(tmp_path, "SYNTHETIC-B")
    second = register_reference(fasta, metadata, registry)
    assert first["index_path"] != second["index_path"]
    assert Path(first["index_path"]).is_file()
    assert Path(second["index_path"]).is_file()
    assert load_reference(registry, "SYNTHETIC-A")["assembly_accession"] == "SYNTHETIC-A"


def test_detects_reference_index_mutation(tmp_path):
    fasta = reference_file(tmp_path)
    registry = tmp_path / "references.json"
    record = register_reference(fasta, metadata_file(tmp_path), registry)
    Path(record["index_path"]).write_text("corrupt\\n", encoding="utf-8")
    with pytest.raises(ValueError, match="index checksum changed"):
        load_reference(registry, "SYNTHETIC-TEST-1")


def test_accepts_fasta_semicolon_comment_before_header(tmp_path):
    fasta = tmp_path / "comment.fa"
    fasta.write_text("; fixture note\n>ctg1\nACGT\n", encoding="ascii")
    contigs = build_fasta_index(fasta, tmp_path / "comment.fa.fai")
    assert [(item.name, item.length) for item in contigs] == [("ctg1", 4)]



def test_registers_concatenated_gzip_reference_to_verified_local_cache(tmp_path):
    compressed = tmp_path / "reference.fa.gz"
    compressed.write_bytes(
        gzip.compress(b">ctg1 synthetic contig\\nACGT\\n")
        + gzip.compress(b"ACGT\\n>ctg2\\nNNNN\\n")
    )
    registry = tmp_path / "references.json"
    record = register_reference(compressed, metadata_file(tmp_path), registry)

    assert record["source_compression"] == "gzip"
    assert record["source_fasta_path"] == str(compressed.resolve())
    assert record["source_fasta_sha256"]
    assert Path(record["fasta_path"]) != compressed.resolve()
    assert Path(record["fasta_path"]).read_text(encoding="ascii") == (
        ">ctg1 synthetic contig\\nACGT\\nACGT\\n>ctg2\\nNNNN\\n"
    )
    loaded = load_reference(registry, "SYNTHETIC-TEST-1")
    assert fetch_reference_sequence(loaded, "ctg1", 2, 7) == "GTACG"


def test_detects_compressed_source_mutation_after_registration(tmp_path):
    compressed = tmp_path / "reference.fa.gz"
    compressed.write_bytes(gzip.compress(b">ctg1\\nACGT\\n"))
    registry = tmp_path / "references.json"
    register_reference(compressed, metadata_file(tmp_path), registry)
    compressed.write_bytes(gzip.compress(b">ctg1\\nTGCA\\n"))

    with pytest.raises(ValueError, match="source FASTA checksum changed"):
        load_reference(registry, "SYNTHETIC-TEST-1")


def test_rejects_corrupt_gzip_reference(tmp_path):
    compressed = tmp_path / "corrupt.fa.gz"
    compressed.write_bytes(b"\\x1f\\x8bnot-a-valid-gzip-stream")

    with pytest.raises(ValueError, match="Unable to decompress gzip reference FASTA"):
        register_reference(compressed, metadata_file(tmp_path), tmp_path / "references.json")


def test_enforces_decompressed_reference_size_limit(tmp_path):
    compressed = tmp_path / "large.fa.gz"
    compressed.write_bytes(gzip.compress(b">ctg1\\n" + b"A" * 100 + b"\\n"))

    with pytest.raises(ValueError, match="exceeds the 10-byte safety limit"):
        register_reference(
            compressed,
            metadata_file(tmp_path),
            tmp_path / "references.json",
            max_decompressed_bytes=10,
        )
