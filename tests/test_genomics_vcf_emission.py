import json
from pathlib import Path

import pytest

from axiom.genomics.reference import register_reference
from axiom.genomics.vcf import inspect_vcf
from axiom.genomics.vcf_emission import emit_normalized_vcf


def _reference(tmp_path: Path) -> Path:
    fasta = tmp_path / "repeat.fa"
    fasta.write_text(">chr1\nCAAAAAAGTCCGTACGT\n", encoding="ascii")
    metadata = tmp_path / "metadata.json"
    metadata.write_text(
        '{"assembly_accession":"SYNTHETIC-EMIT-1","assembly_name":"Synthetic emission",'
        '"organism":"Synthetic construct","taxon_id":null,"source_name":"Axiom test",'
        '"source_url":"https://example.invalid/synthetic","retrieved_at":"2026-12-19T00:00:00Z",'
        '"license_or_terms":"Synthetic fixture"}',
        encoding="utf-8",
    )
    registry = tmp_path / "registry.json"
    register_reference(fasta, metadata, registry)
    return registry


def _header() -> str:
    return (
        "##fileformat=VCFv4.3\n"
        "##contig=<ID=chr1,length=17>\n"
        '##INFO=<ID=AF,Number=A,Type=Float,Description="Allele frequency">\n'
        '##INFO=<ID=DP,Number=1,Type=Integer,Description="Depth">\n'
        '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">\n'
        '##FORMAT=<ID=AD,Number=R,Type=Integer,Description="Allelic depths">\n'
        '##FORMAT=<ID=PL,Number=G,Type=Integer,Description="Genotype likelihoods">\n'
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tSAMPLE\n"
    )


def test_emits_biallelic_records_and_projects_a_r_g_and_gt(tmp_path):
    registry = _reference(tmp_path)
    source = tmp_path / "input.vcf"
    source.write_text(
        _header()
        + "chr1\t5\trs1\tA\tAA,AT\t50\tPASS\tAF=0.2,0.3;DP=20"
        "\tGT:AD:PL\t1|2:10,4,6:0,10,20,30,40,50\n",
        encoding="utf-8",
    )
    output = tmp_path / "normalized.vcf"
    result = emit_normalized_vcf(source, registry, "SYNTHETIC-EMIT-1", output)
    lines = output.read_text(encoding="utf-8").splitlines()
    records = [line.split("\t") for line in lines if not line.startswith("#")]
    assert result["records_seen"] == 1
    assert result["records_emitted"] == 2
    assert records[0][1:5] == ["1", "rs1", "C", "CA"]
    assert records[0][7] == "AF=0.2;DP=20"
    assert records[0][9] == "1|.:10,4:0,10,20"
    assert records[1][7] == "AF=0.3;DP=20"
    assert records[1][9] == ".|1:10,6:0,30,50"
    _, summary = inspect_vcf(output)
    assert summary.records == 2
    provenance = json.loads(Path(result["provenance_json"]).read_text(encoding="utf-8"))
    assert provenance["records"][0]["source_alt_index_1_based"] == 1
    assert provenance["records"][1]["source_alt_index_1_based"] == 2
    assert provenance["records"][0]["source_record"].endswith("1|2:10,4,6:0,10,20,30,40,50")


def test_emission_refuses_to_overwrite_outputs(tmp_path):
    registry = _reference(tmp_path)
    source = tmp_path / "input.vcf"
    source.write_text(_header() + "chr1\t5\t.\tA\tC\t.\tPASS\t.\tGT\t0/1\n", encoding="utf-8")
    output = tmp_path / "normalized.vcf"
    output.write_text("keep", encoding="utf-8")
    with pytest.raises(FileExistsError, match="overwrite"):
        emit_normalized_vcf(source, registry, "SYNTHETIC-EMIT-1", output)
    assert output.read_text(encoding="utf-8") == "keep"


def test_rejects_info_number_g_without_ploidy_context(tmp_path):
    registry = _reference(tmp_path)
    source = tmp_path / "input.vcf"
    header = _header().replace(
        '##INFO=<ID=AF,Number=A,Type=Float,Description="Allele frequency">\n',
        '##INFO=<ID=GL,Number=G,Type=Float,Description="Likelihoods">\n',
    )
    source.write_text(
        header + "chr1\t5\t.\tA\tC,G\t.\tPASS\tGL=0,1,2,3,4,5\tGT\t0/1\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="INFO/GL declares Number=G"):
        emit_normalized_vcf(source, registry, "SYNTHETIC-EMIT-1", tmp_path / "out.vcf")


def test_rejects_number_g_when_sample_ploidy_is_unavailable(tmp_path):
    registry = _reference(tmp_path)
    source = tmp_path / "input.vcf"
    source.write_text(
        _header() + "chr1\t5\t.\tA\tC,G\t.\tPASS\t.\tPL\t0,1,2,3,4,5\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="without a sample GT ploidy"):
        emit_normalized_vcf(source, registry, "SYNTHETIC-EMIT-1", tmp_path / "out.vcf")



def test_projects_triploid_number_g_values_using_sample_ploidy(tmp_path):
    registry = _reference(tmp_path)
    source = tmp_path / "triploid.vcf"
    source.write_text(
        _header()
        + "chr1\\t5\\trsTriploid\\tA\\tC,G\\t50\\tPASS\\tAF=0.2,0.3"
        "\\tGT:AD:PL\\t0/1/2:50,12,18:0,10,20,30,40,50,60,70,80,90\\n",
        encoding="utf-8",
    )
    output = tmp_path / "triploid-normalized.vcf"

    result = emit_normalized_vcf(source, registry, "SYNTHETIC-EMIT-1", output)

    records = [
        line.split("\\t")
        for line in output.read_text(encoding="utf-8").splitlines()
        if not line.startswith("#")
    ]
    assert result["records_emitted"] == 2
    assert records[0][4] == "C"
    assert records[0][9] == "0/1/.:50,12:0,10,20,30"
    assert records[1][4] == "G"
    assert records[1][9] == "0/./1:50,18:0,40,70,90"
