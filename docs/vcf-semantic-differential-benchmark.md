# VCF genotype and annotation semantics benchmark

## Purpose

This second differential harness extends tuple-level normalization checks to selected VCF sample and allele-indexed annotation fields. It compares Axiom's split output with pinned bcftools 1.21 and vt 0.57721 (CLI version string 0.5772). The fixture includes one synthetic triploid sample to exercise ploidy-dependent Number=G projection.

The fabricated fixture exercises INFO AF with Number=A, INFO IR with Number=R, FORMAT GT including phased and unphased diploid calls and haploid calls, FORMAT AD with Number=R, and FORMAT PL with Number=G and diploid, haploid and triploid genotype ordering.

This is a software conformance fixture, not biological truth data.

## Reproduction

Run after creating the pinned environment and indexing the reference as described in vcf-differential-benchmark.md:

    python benchmarks/variant-normalization/run_semantic_differential.py --reference benchmarks/variant-normalization/reference.fasta --metadata benchmarks/variant-normalization/reference.metadata.json --input benchmarks/variant-normalization/semantic-input.vcf --output build/vcf-semantic-differential.json

The script checks exact tool versions, records input/reference checksums, captures normalized semantic records from all three tools, and exits non-zero if any selected-field comparison differs. GitHub Actions retains the JSON report even on failure.

## Interpretation

A passing run means only that the selected fields agree on this fixture and these pinned versions. It does not establish correctness across all VCF specifications, callers, ploidies or biological datasets. Tool agreement is not biological validation. INFO Number=G remains fail-closed in Axiom because INFO has no single sample-ploidy context. Independent review and biologically grounded fixtures remain necessary.

## Observed pinned-tool divergence

The first CI execution found that Axiom and bcftools agreed across the selected fields on the synthetic fixture. VT's output differed for haploid FORMAT/PL: it retained a three-value, diploid-sized likelihood vector where the haploid biallelic projection contains two values. The harness preserves and reports this difference rather than silently normalizing it away.

Accordingly, Axiom-versus-bcftools is the acceptance comparison for this fixture; VT comparisons are diagnostic and remain visible in the report. This is an observed behavior for the pinned VT version and fixture, not a universal claim about VT or every VCF workflow. The mismatch has now been triaged against the current [VCF v4.5 specification](https://samtools.github.io/hts-specs/VCFv4.5.pdf). Number=G contains one value per possible genotype, and genotype ordering is parameterized by sample ploidy. For a haploid sample with REF plus one ALT allele, the possible genotypes are 0 and 1, so two PL values are expected. In this fixture, VT 0.5772 emits three values, retaining diploid cardinality; Axiom and bcftools each emit two. The issue is therefore classified as a VT diagnostic interoperability discrepancy for this fixture, not an Axiom defect. The comparison remains diagnostic-only and does not establish broad VT behaviour, complete VCF conformance or biological validity.
