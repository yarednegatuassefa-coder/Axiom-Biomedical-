# VCF cohort genotype quality control

Axiom calculates descriptive genotype-level and sample-level QC metrics from VCF files with
sample columns and a GT FORMAT field.

## Metrics

- Per-sample and per-variant complete genotype call rates.
- Missing and partially missing genotype counts.
- Called allele counts and observed allele frequencies.
- Diploid homozygous-reference, heterozygous and homozygous-alternate counts.
- Per-sample diploid heterozygosity rate.
- Ploidy distribution and non-diploid genotype counts.
- Transition/transversion counts and ratio for single-nucleotide alternate alleles.
- Filtered-record counts and source SHA-256.

The parser preserves phased/unphased allele values for validation; genotype counts are reported
without treating phase as biological evidence. Allele frequencies use observed non-missing
alleles. Heterozygosity is calculated only from complete diploid calls.

## CLI

```powershell
axiom inspect-variant-qc --file cohort.vcf
```

The browser workbench exposes the same engine through VCF Cohort Quality Control. Gzip-compressed
VCF is supported.

## Limitations

This is descriptive QC, not an automated filtering pipeline. It does not calculate
Hardy-Weinberg equilibrium, relatedness, ancestry/population structure, sex concordance, batch
effects, ploidy inference, or clinical significance. It does not set sample/variant exclusion
thresholds or modify the input VCF. Researchers must select thresholds appropriate to the study
design, organism, ploidy and assay.
