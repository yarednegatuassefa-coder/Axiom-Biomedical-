from __future__ import annotations

import pytest

from axiom.genomics.variant_qc import inspect_vcf_cohort_qc


def _vcf(path):
    path.write_text(
        "##fileformat=VCFv4.3\n"
        "##contig=<ID=chr1,length=100>\n"
        "##FILTER=<ID=q10,Description=\"Low quality\">\n"
        "##FORMAT=<ID=GT,Number=1,Type=String,Description=\"Genotype\">\n"
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS1\tS2\tS3\n"
        "chr1\t10\trs1\tA\tG\t60\tPASS\t.\tGT\t0/0\t0/1\t1/1\n"
        "chr1\t20\trs2\tC\tT\t50\tPASS\t.\tGT\t0/1\t./.\t0/0\n"
        "chr1\t30\trs3\tG\tA,C\t40\tq10\t.\tGT\t1/2\t0/2\t./1\n"
        "chr1\t40\trs4\tAT\tA\t30\tPASS\t.\tGT\t0/1\t0/0\t0/0\n",
        encoding="utf-8",
    )


def test_vcf_cohort_qc_calculates_call_rates_allele_frequencies_and_titv(tmp_path) -> None:
    vcf = tmp_path / "cohort.vcf"
    _vcf(vcf)
    result = inspect_vcf_cohort_qc(vcf)
    assert result["status"] == "complete"
    assert result["samples"] == 3
    assert result["variants"] == 4
    assert result["filtered_records"] == 1
    assert result["called_genotypes"] == 10
    assert result["missing_or_partial_genotypes"] == 2
    assert result["overall_genotype_call_rate"] == pytest.approx(10 / 12)
    assert result["called_alleles"] == 21
    assert result["expected_alleles"] == 24
    assert result["overall_allele_call_rate"] == pytest.approx(21 / 24)
    assert result["transition_alleles"] == 3
    assert result["transversion_alleles"] == 1
    assert result["ti_tv_ratio"] == pytest.approx(3.0)
    variant = result["variant_metrics"][0]
    assert variant["allele_counts"][0]["count"] == 3
    assert variant["allele_counts"][1]["count"] == 3
    assert variant["allele_counts"][1]["frequency"] == pytest.approx(0.5)
    samples = {item["sample_id"]: item for item in result["sample_metrics"]}
    assert samples["S1"]["genotype_call_rate"] == 1.0
    assert samples["S2"]["genotype_call_rate"] == pytest.approx(3 / 4)
    assert samples["S3"]["genotype_call_rate"] == pytest.approx(3 / 4)
    assert samples["S1"]["diploid_heterozygosity_rate"] == pytest.approx(3 / 4)
    assert samples["S2"]["diploid_heterozygosity_rate"] == pytest.approx(2 / 3)
    assert samples["S3"]["diploid_heterozygosity_rate"] == 0.0


def test_vcf_cohort_qc_requires_sample_columns_and_gt(tmp_path) -> None:
    no_samples = tmp_path / "no-samples.vcf"
    no_samples.write_text(
        "##fileformat=VCFv4.3\n"
        "##contig=<ID=chr1,length=10>\n"
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="sample columns"):
        inspect_vcf_cohort_qc(no_samples)
    no_gt = tmp_path / "no-gt.vcf"
    no_gt.write_text(
        "##fileformat=VCFv4.3\n"
        "##contig=<ID=chr1,length=10>\n"
        "##FORMAT=<ID=DP,Number=1,Type=Integer,Description=\"Depth\">\n"
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS1\n"
        "chr1\t1\tv1\tA\tG\t.\tPASS\t.\tDP\t12\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="lacks GT"):
        inspect_vcf_cohort_qc(no_gt)


def test_vcf_cohort_qc_enforces_record_limit(tmp_path) -> None:
    vcf = tmp_path / "cohort.vcf"
    _vcf(vcf)
    with pytest.raises(ValueError, match="record count exceeds"):
        inspect_vcf_cohort_qc(vcf, max_records=2)
    with pytest.raises(ValueError, match="max_records"):
        inspect_vcf_cohort_qc(vcf, max_records=0)
