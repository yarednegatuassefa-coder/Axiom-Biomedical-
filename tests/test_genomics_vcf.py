import gzip
from pathlib import Path

import pytest

from axiom.genomics.vcf import inspect_vcf, parse_vcf_header, parse_vcf_record

HEADER = """##fileformat=VCFv4.3
##contig=<ID=chr1,length=100000>
##FILTER=<ID=q10,Description="Quality below threshold">
##INFO=<ID=DP,Number=1,Type=Integer,Description="Read depth">
##INFO=<ID=AF,Number=A,Type=Float,Description="Alternate allele frequency">
##INFO=<ID=DB,Number=0,Type=Flag,Description="Known database variant">
##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">
##FORMAT=<ID=DP,Number=1,Type=Integer,Description="Read depth">
##FORMAT=<ID=AD,Number=R,Type=Integer,Description="Allelic depths">
##FORMAT=<ID=PL,Number=G,Type=Integer,Description="Genotype likelihoods">
#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tSAMPLE_A
"""


def parse_one(record: str):
    header, rows = parse_vcf_header(iter((HEADER + record).splitlines()))
    line_number, line = next(rows)
    return parse_vcf_record(line, line_number, header)


def test_parses_vcf_header_and_typed_fields():
    header, _ = parse_vcf_header(iter(HEADER.splitlines()))
    assert header.version == "VCFv4.3"
    assert header.samples == ("SAMPLE_A",)
    assert header.info["AF"].number == "A"
    assert header.formats["PL"].number == "G"
    assert "chr1" in header.contigs


def test_parses_snv_genotype_and_info():
    record = parse_one("chr1\t10\trs1\tA\tG\t50\tPASS\tDP=30;AF=0.25;DB\tGT:DP:AD:PL\t0/1:30:20,10:0,50,100")
    assert record.position == 10
    assert record.alternates == ("G",)
    assert record.info["DB"] is True
    assert record.samples["SAMPLE_A"]["GT"] == "0/1"


def test_parses_multiallelic_number_a_and_r():
    record = parse_one("chr1\t10\t.\tA\tC,G\t.\tPASS\tDP=10;AF=0.2,0.3\tGT:AD\t1|2:2,3,5")
    assert record.alternates == ("C", "G")
    assert record.samples["SAMPLE_A"]["GT"] == "1|2"


def test_validates_number_g_using_diploid_genotype_count():
    record = parse_one("chr1\t10\t.\tA\tC,G\t.\tPASS\t.\tGT:PL\t0/1:0,10,20,30,40,50")
    assert record.samples["SAMPLE_A"]["PL"].count(",") == 5


@pytest.mark.parametrize("record, message", [
    ("chr1\t0\t.\tA\tG\t.\tPASS\t.\tGT\t0/1", "positive 1-based"),
    ("chr1\t1\t.\tA\tG\t.\tPASS\tUNKNOWN=0.2\tGT\t0/1", "no metadata definition"),
    ("chr1\t1\t.\tA\tG\t.\tPASS\tDP=abc\tGT\t0/1", "Invalid Integer"),
    ("chr1\t1\t.\tA\tG\t.\tPASS\tDP=2;AF=0.1,0.2\tGT\t0/1", "expects 1 value"),
    ("chr1\t1\t.\tA\tG\t.\tPASS\t.\tGT\t0/2", "outside 0..1"),
    ("chr1\t1\t.\tA\tG\t.\tPASS\t.\tGT\t0/1/2", "outside 0..1"),
    ("chr1\t1\t.\tA\tG\t.\tPASS\t.\tGT\t0|1/1", "mixes phased"),
    ("chr1\t1\t.\tA\tG\t.\tPASS\t.\tGT:DP\t0/1", "value count mismatch"),
    ("chr1\t1\t.\tA\tG\t-1\tPASS\t.\tGT\t0/1", "QUAL must be"),
    ("chr1\t1\t.\tA\tG\t.\tlowqual\t.\tGT\t0/1", "Undeclared FILTER"),
    ("chr2\t1\t.\tA\tG\t.\tPASS\t.\tGT\t0/1", "not declared in VCF contig"),
])
def test_rejects_invalid_vcf_records(record, message):
    with pytest.raises(ValueError, match=message):
        parse_one(record)


def test_rejects_missing_fileformat_and_malformed_header():
    with pytest.raises(ValueError, match="missing VCF fileformat"):
        parse_vcf_header(iter(["#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO"]))
    with pytest.raises(ValueError, match="columns must begin"):
        parse_vcf_header(iter(["##fileformat=VCFv4.3", "#CHROM\tPOS"]))


def test_inspects_gzip_vcf_and_returns_variant_summary(tmp_path: Path):
    path = tmp_path / "synthetic.vcf.gz"
    content = HEADER + (
        "chr1\t10\trs1\tA\tG\t50\tPASS\tDP=30;AF=0.25;DB\tGT:DP:AD:PL\t0/1:30:20,10:0,50,100\n"
        "chr1\t20\t.\tAT\tA\t20\tq10\tDP=8;AF=0.5\tGT:DP:AD:PL\t1/1:8:0,8:0,20,40\n"
        "chr1\t30\t.\tN\t<DEL>\t.\tPASS\t.\tGT\t0/1\n"
    )
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.write(content)
    header, summary = inspect_vcf(path)
    assert header.samples == ("SAMPLE_A",)
    assert summary.records == 3
    assert summary.snvs == 1
    assert summary.indels == 1
    assert summary.symbolic_variants == 1
    assert summary.filtered_records == 1


def test_rejects_breakend_alt_alleles():
    with pytest.raises(ValueError, match="breakend ALT"):
        parse_one("chr1\t1\t.\tA\tA]chr2:10]\t.\tPASS\t.\tGT\t0/1")


def test_rejects_duplicate_info_keys():
    with pytest.raises(ValueError, match="Duplicate INFO"):
        parse_one("chr1\t1\t.\tA\tG\t.\tPASS\tDP=1;DP=2\tGT\t0/1")


def test_header_metadata_description_can_contain_commas():
    header = HEADER.replace('Description="Read depth"', 'Description="Read depth, estimated from reads"')
    parsed, _ = parse_vcf_header(iter(header.splitlines()))
    assert parsed.info["DP"].description == "Read depth, estimated from reads"
