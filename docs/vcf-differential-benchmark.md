# Differential VCF normalization benchmark

## Purpose

This harness compares Axiom's normalized variant representations with two established tools on a fabricated, version-controlled repeat-region fixture:

- **bcftools 1.21**: `bcftools norm -f reference.fasta -m -any --multi-overlaps .`
- **vt package 0.57721 (CLI reports 0.5772)**: `vt decompose -s` followed by `vt normalize -r reference.fasta`

The fixture includes a multiallelic insertion/SNV record, a repeat-associated deletion and an ordinary SNV. It is synthetic software-test data, not a biological reference or independently curated biological truth set.

## Reproduction

The pinned environment is in `benchmarks/variant-normalization/environment.yml`.

```bash
micromamba create -f benchmarks/variant-normalization/environment.yml
micromamba activate axiom-vcf-benchmark
python -m pip install .
samtools faidx benchmarks/variant-normalization/reference.fasta

python benchmarks/variant-normalization/run_differential.py \
  --reference benchmarks/variant-normalization/reference.fasta \
  --metadata benchmarks/variant-normalization/reference.metadata.json \
  --input benchmarks/variant-normalization/input.vcf \
  --output build/vcf-normalization-differential.json
```

The runner verifies exact tool versions before execution. It exits non-zero if normalized variant tuple multisets differ.

GitHub Actions runs this as a separate job and uploads the JSON report as the `axiom-vcf-differential-benchmark` artifact.

## Comparison method

For each output, the harness compares the multiset of `CHROM, POS, REF, ALT`. It ignores output ordering and non-variant metadata. It does not compare GT, INFO, FORMAT, QUAL, FILTER, IDs, phase, likelihood values, or provenance. A match therefore means only that the compared normalized variant tuples agree on this fixture.

The bcftools command uses `--multi-overlaps .` so non-selected alleles are represented as missing after splitting, matching Axiom's declared projection policy. VT decomposes multiallelic records first and then normalizes the decomposed records.

## Interpretation and limitations

- Passing demonstrates agreement on this particular synthetic fixture and pinned tool versions only.
- It does not establish correctness for all VCF 4.x constructs, ploidies, caller-specific annotations, symbolic alleles, breakends, MNV decomposition or structural variants.
- It does not compare genotype or annotation semantics. Dedicated tests and independent review are required for those.
- Tool agreement is not proof that either implementation is biologically correct.
- The benchmark does not replace validation on independently reviewed, biologically grounded fixtures and real-world edge cases under an approved research protocol.

## Sources for command semantics

- bcftools documentation: https://samtools.github.io/bcftools/bcftools.html#norm
- vt project and release history: https://github.com/atks/vt
- vt normalization documentation: https://genome.sph.umich.edu/wiki/Vt
- Tan, Abecasis & Kang (2015), *Unified representation of genetic variants*: https://pmc.ncbi.nlm.nih.gov/articles/PMC4481842/
