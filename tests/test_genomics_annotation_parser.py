import json
from pathlib import Path

import pytest

from axiom.genomics.annotation_parser import inspect_annotation
from axiom.genomics.reference import register_reference


def _reference(tmp_path: Path) -> Path:
    fasta = tmp_path / "reference.fa"
    fasta.write_text(">chr1\nACGTACGTACGT\n", encoding="ascii")
    metadata = tmp_path / "reference.json"
    metadata.write_text(json.dumps({
        "assembly_accession": "SYNTHETIC-PARSER-1",
        "assembly_name": "Synthetic annotation parser fixture",
        "organism": "Synthetic construct",
        "taxon_id": None,
        "source_name": "Axiom test fixture",
        "source_url": "https://example.invalid/reference",
        "retrieved_at": "2026-12-19T00:00:00Z",
        "license_or_terms": "Synthetic fixture",
    }), encoding="utf-8")
    registry = tmp_path / "references.json"
    register_reference(fasta, metadata, registry)
    return registry


def test_inspects_gff3_and_checks_parent_graph_and_coordinates(tmp_path):
    registry = _reference(tmp_path)
    path = tmp_path / "genes.gff3"
    path.write_text(
        "##gff-version 3\n"
        "##sequence-region chr1 1 12\n"
        "chr1\tAxiom\tgene\t1\t12\t.\t+\t.\tID=gene%3A1\n"
        "chr1\tAxiom\tmRNA\t2\t10\t.\t+\t.\tID=tx1;Parent=gene%3A1\n"
        "chr1\tAxiom\tCDS\t3\t8\t.\t+\t0\tID=cds1;Parent=tx1\n",
        encoding="utf-8",
    )
    result = inspect_annotation(path, "gff3", registry, "SYNTHETIC-PARSER-1")
    assert result["features"] == 3
    assert result["cds_features"] == 1
    assert result["gff3_feature_ids"] == 3
    assert result["sequence_region_directives"] == 1


def test_rejects_gff3_missing_parent(tmp_path):
    registry = _reference(tmp_path)
    path = tmp_path / "bad.gff3"
    path.write_text(
        "##gff-version 3\nchr1\tA\tmRNA\t1\t4\t.\t+\t.\tID=tx1;Parent=missing\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unresolved Parent"):
        inspect_annotation(path, "gff3", registry, "SYNTHETIC-PARSER-1")


def test_rejects_gff3_parent_cycle(tmp_path):
    registry = _reference(tmp_path)
    path = tmp_path / "cycle.gff3"
    path.write_text(
        "##gff-version 3\n"
        "chr1\tA\tgene\t1\t8\t.\t+\t.\tID=a;Parent=b\n"
        "chr1\tA\tmRNA\t2\t6\t.\t+\t.\tID=b;Parent=a\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="cycle"):
        inspect_annotation(path, "gff3", registry, "SYNTHETIC-PARSER-1")


def test_inspects_gtf_attributes_and_counts_gene_transcript_ids(tmp_path):
    registry = _reference(tmp_path)
    path = tmp_path / "genes.gtf"
    path.write_text(
        'chr1\tAxiom\tgene\t1\t12\t.\t+\t.\tgene_id "g1"; gene_name "A gene";\n'
        'chr1\tAxiom\texon\t2\t8\t.\t+\t.\tgene_id "g1"; transcript_id "t1";\n'
        'chr1\tAxiom\tCDS\t3\t6\t.\t+\t1\tgene_id "g1"; transcript_id "t1";\n',
        encoding="utf-8",
    )
    result = inspect_annotation(path, "gtf", registry, "SYNTHETIC-PARSER-1")
    assert result["features"] == 3
    assert result["gtf_gene_ids"] == 1
    assert result["gtf_transcript_ids"] == 1


@pytest.mark.parametrize(
    "record",
    [
        "chrMissing\tA\tgene\t1\t4\t.\t+\t.\tID=g1",
        "chr1\tA\tgene\t0\t4\t.\t+\t.\tID=g1",
        "chr1\tA\tCDS\t1\t4\t.\t+\t.\tID=c1",
        "chr1\tA\tgene\t1\t4\t.\t+\t0\tID=g1",
    ],
)
def test_rejects_invalid_coordinates_or_phase(tmp_path, record):
    registry = _reference(tmp_path)
    path = tmp_path / "bad.gff3"
    path.write_text("##gff-version 3\n" + record + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        inspect_annotation(path, "gff3", registry, "SYNTHETIC-PARSER-1")



def test_accepts_gff3_discontinuous_feature_with_repeated_id(tmp_path):
    registry = _reference(tmp_path)
    path = tmp_path / "discontinuous.gff3"
    path.write_text(
        "##gff-version 3\n"
        "chr1\tA\tgene\t1\t12\t.\t+\t.\tID=g1\n"
        "chr1\tA\tmRNA\t1\t12\t.\t+\t.\tID=tx1;Parent=g1\n"
        "chr1\tA\tCDS\t2\t4\t.\t+\t0\tID=cds1;Parent=tx1\n"
        "chr1\tA\tCDS\t8\t10\t.\t+\t1\tID=cds1;Parent=tx1\n",
        encoding="utf-8",
    )

    result = inspect_annotation(path, "gff3", registry, "SYNTHETIC-PARSER-1")

    assert result["features"] == 4
    assert result["gff3_feature_ids"] == 3
    assert result["gff3_discontinuous_features"] == 1
    assert result["cds_features"] == 2


def test_rejects_gff3_repeated_id_with_inconsistent_parent(tmp_path):
    registry = _reference(tmp_path)
    path = tmp_path / "inconsistent.gff3"
    path.write_text(
        "##gff-version 3\n"
        "chr1\tA\tgene\t1\t12\t.\t+\t.\tID=g1\n"
        "chr1\tA\tgene\t1\t12\t.\t+\t.\tID=g2\n"
        "chr1\tA\tmRNA\t1\t12\t.\t+\t.\tID=tx1;Parent=g1\n"
        "chr1\tA\tCDS\t2\t4\t.\t+\t0\tID=cds1;Parent=tx1\n"
        "chr1\tA\tCDS\t8\t10\t.\t+\t1\tID=cds1;Parent=g2\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="inconsistent seqid, type, strand or Parent"):
        inspect_annotation(path, "gff3", registry, "SYNTHETIC-PARSER-1")



def test_rejects_gff3_feature_outside_declared_sequence_region(tmp_path):
    registry = _reference(tmp_path)
    path = tmp_path / "outside-region.gff3"
    path.write_text(
        "##gff-version 3\n"
        "##sequence-region chr1 2 10\n"
        "chr1\tA\tgene\t1\t8\t.\t+\t.\tID=g1\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="outside the declared sequence-region"):
        inspect_annotation(path, "gff3", registry, "SYNTHETIC-PARSER-1")
