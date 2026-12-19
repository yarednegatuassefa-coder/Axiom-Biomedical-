from __future__ import annotations

import json

import pytest

from axiom.genomics.reference import register_reference
from axiom.genomics.variant_features import map_vcf_variants_to_features


def _reference_registry(tmp_path):
    fasta = tmp_path / "reference.fa"
    fasta.write_text(">chr1\n" + "A" * 100 + "\n", encoding="utf-8")
    metadata = tmp_path / "reference.json"
    metadata.write_text(json.dumps({
        "assembly_accession": "SYNTHETIC-ASM-001",
        "assembly_name": "Synthetic assembly",
        "organism": "Synthetic construct",
        "taxon_id": None,
        "source_name": "Axiom synthetic test fixture",
        "source_url": "https://example.org/synthetic-reference",
        "retrieved_at": "2026-12-19T00:00:00+00:00",
        "license_or_terms": "Synthetic test data",
    }), encoding="utf-8")
    registry = tmp_path / "references.json"
    register_reference(fasta, metadata, registry)
    return registry


def _gff3(path):
    path.write_text(
        "##gff-version 3\n"
        "chr1\ttest\tgene\t10\t30\t.\t+\t.\tID=gene1;Name=Gene1\n"
        "chr1\ttest\tmRNA\t10\t30\t.\t+\t.\tID=tx1;Parent=gene1\n"
        "chr1\ttest\texon\t10\t20\t.\t+\t.\tID=exon1;Parent=tx1\n"
        "chr1\ttest\tCDS\t12\t18\t.\t+\t0\tID=cds1;Parent=tx1\n"
        "chr1\ttest\tgene\t40\t50\t.\t-\t.\tID=gene2;Name=Gene2\n",
        encoding="utf-8",
    )


def _vcf(path):
    path.write_text(
        "##fileformat=VCFv4.3\n"
        "##contig=<ID=chr1,length=100>\n"
        "##INFO=<ID=END,Number=1,Type=Integer,Description=\"End position\">\n"
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        "chr1\t15\tsnv1\tA\tT\t.\tPASS\t.\n"
        "chr1\t20\tins1\tA\tATG\t.\tPASS\t.\n"
        "chr1\t12\tdel1\tAAA\tA\t.\tPASS\t.\n"
        "chr1\t45\tsnv2\tA\tC\t.\tPASS\t.\n"
        "chr1\t60\tsv1\tA\t<DEL>\t.\tPASS\tEND=70\n",
        encoding="utf-8",
    )


def test_variant_feature_mapping_handles_snv_indel_and_symbolic_interval(tmp_path) -> None:
    registry = _reference_registry(tmp_path)
    annotation = tmp_path / "annotation.gff3"
    vcf = tmp_path / "variants.vcf"
    _gff3(annotation)
    _vcf(vcf)
    result = map_vcf_variants_to_features(
        vcf, annotation, "gff3", registry, "SYNTHETIC-ASM-001"
    )
    variants = {item["variant_id"]: item for item in result["variants"]}
    assert result["status"] == "complete"
    assert result["reference_validation"]["status"] == "valid"
    assert variants["snv1"]["variant_class"] == "snv"
    assert {item["feature_type"] for item in variants["snv1"]["overlapping_features"]} == {
        "gene", "mRNA", "exon", "CDS"
    }
    assert variants["ins1"]["variant_class"] == "insertion_breakpoint"
    assert variants["ins1"]["overlapping_features"]
    assert all(item["feature_type"] != "exon" for item in variants["ins1"]["overlapping_features"])
    assert variants["del1"]["variant_class"] == "deletion"
    assert variants["del1"]["affected_reference_interval"] == {
        "start": 13, "end": 14, "coordinate_system": "1-based closed"
    }
    assert {item["feature_type"] for item in variants["snv2"]["overlapping_features"]} == {"gene"}
    assert variants["sv1"]["variant_class"] == "symbolic_interval"
    assert variants["sv1"]["overlapping_features"] == []
    assert result["summary"]["variant_alleles"] == 5
    assert result["summary"]["alleles_overlapping_features"] == 4


def test_variant_feature_mapping_rejects_reference_mismatch(tmp_path) -> None:
    registry = _reference_registry(tmp_path)
    annotation = tmp_path / "annotation.gff3"
    vcf = tmp_path / "bad.vcf"
    _gff3(annotation)
    vcf.write_text(
        "##fileformat=VCFv4.3\n"
        "##contig=<ID=chr1,length=100>\n"
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        "chr1\t15\tbad\tC\tT\t.\tPASS\t.\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="REF mismatch"):
        map_vcf_variants_to_features(
            vcf, annotation, "gff3", registry, "SYNTHETIC-ASM-001"
        )


def test_variant_feature_mapping_rejects_invalid_annotation_and_record_limit(tmp_path) -> None:
    registry = _reference_registry(tmp_path)
    annotation = tmp_path / "annotation.gff3"
    vcf = tmp_path / "variants.vcf"
    _gff3(annotation)
    _vcf(vcf)
    with pytest.raises(ValueError, match="annotation format"):
        map_vcf_variants_to_features(vcf, annotation, "bed", registry, "SYNTHETIC-ASM-001")
    with pytest.raises(ValueError, match="max_records"):
        map_vcf_variants_to_features(
            vcf, annotation, "gff3", registry, "SYNTHETIC-ASM-001", max_records=0
        )
    with pytest.raises(ValueError, match="record count exceeds"):
        map_vcf_variants_to_features(
            vcf, annotation, "gff3", registry, "SYNTHETIC-ASM-001", max_records=2
        )


def test_variant_feature_mapping_supports_gtf_feature_coordinates(tmp_path) -> None:
    registry = _reference_registry(tmp_path)
    annotation = tmp_path / "annotation.gtf"
    vcf = tmp_path / "variants.vcf"
    annotation.write_text(
        'chr1\ttest\tgene\t10\t30\t.\t+\t.\tgene_id "g1"; gene_name "Gene1";\n'
        'chr1\ttest\texon\t10\t20\t.\t+\t.\tgene_id "g1"; transcript_id "t1"; exon_id "e1";\n',
        encoding="utf-8",
    )
    vcf.write_text(
        "##fileformat=VCFv4.3\n"
        "##contig=<ID=chr1,length=100>\n"
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        "chr1\t15\tgtf_snv\tA\tT\t.\tPASS\t.\n",
        encoding="utf-8",
    )
    result = map_vcf_variants_to_features(
        vcf, annotation, "gtf", registry, "SYNTHETIC-ASM-001"
    )
    assert {item["feature_type"] for item in result["variants"][0]["overlapping_features"]} == {
        "gene", "exon"
    }
