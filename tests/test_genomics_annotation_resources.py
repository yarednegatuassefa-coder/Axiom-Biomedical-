import json
from pathlib import Path

import pytest

from axiom.genomics.annotation_resources import (
    load_annotation_resources,
    register_annotation_resource,
)
from axiom.genomics.reference import register_reference


def _reference(tmp_path: Path) -> Path:
    fasta = tmp_path / "reference.fa"
    fasta.write_text(">chr1\nACGTACGT\n", encoding="ascii")
    metadata = tmp_path / "reference.json"
    metadata.write_text(json.dumps({
        "assembly_accession": "SYNTHETIC-ANN-1",
        "assembly_name": "Synthetic annotation fixture",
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


def _metadata(tmp_path: Path, resource_id: str = "synthetic-gene-models") -> Path:
    path = tmp_path / "annotation.json"
    path.write_text(json.dumps({
        "resource_id": resource_id,
        "resource_name": "Synthetic gene models",
        "resource_version": "0.1",
        "assembly_accession": "SYNTHETIC-ANN-1",
        "resource_format": "gff3",
        "source_name": "Axiom synthetic test",
        "source_url": "https://example.invalid/annotation",
        "retrieved_at": "2026-12-19T00:00:00Z",
        "license_or_terms": "Fabricated test data",
    }), encoding="utf-8")
    return path


def test_registers_and_lists_annotation_resource_with_reference_binding(tmp_path):
    reference_registry = _reference(tmp_path)
    resource = tmp_path / "genes.gff3"
    resource.write_text("##gff-version 3\nchr1\tAxiom\tgene\t1\t4\t.\t+\t.\tID=gene1\n", encoding="utf-8")
    registry = tmp_path / "annotations.json"
    record = register_annotation_resource(
        resource, _metadata(tmp_path), registry, reference_registry
    )
    assert record["assembly_accession"] == "SYNTHETIC-ANN-1"
    assert record["reference_fasta_sha256"]
    assert load_annotation_resources(registry, reference_registry)[0]["resource_id"] == "synthetic-gene-models"


def test_resource_id_cannot_be_rebound_to_different_content(tmp_path):
    reference_registry = _reference(tmp_path)
    resource = tmp_path / "genes.gff3"
    resource.write_text("##gff-version 3\n", encoding="utf-8")
    registry = tmp_path / "annotations.json"
    register_annotation_resource(resource, _metadata(tmp_path), registry, reference_registry)
    resource.write_text("##gff-version 3\n# changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="different metadata, content or assembly"):
        register_annotation_resource(resource, _metadata(tmp_path), registry, reference_registry)


def test_detects_annotation_resource_mutation(tmp_path):
    reference_registry = _reference(tmp_path)
    resource = tmp_path / "genes.gff3"
    resource.write_text("##gff-version 3\n", encoding="utf-8")
    registry = tmp_path / "annotations.json"
    register_annotation_resource(resource, _metadata(tmp_path), registry, reference_registry)
    resource.write_text("mutated\n", encoding="utf-8")
    with pytest.raises(ValueError, match="checksum changed"):
        load_annotation_resources(registry, reference_registry)


def test_rejects_annotation_resource_for_unregistered_assembly(tmp_path):
    resource = tmp_path / "genes.gff3"
    resource.write_text("##gff-version 3\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not registered"):
        register_annotation_resource(
            resource, _metadata(tmp_path), tmp_path / "annotations.json",
            tmp_path / "missing-reference-registry.json",
        )
