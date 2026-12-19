# VCF parsing and structural validation

## Scope

Axiom provides a bounded, streaming VCF 4.x parser for structural inspection. It reads plain text and gzip-compressed files (compression detected from magic bytes) and does not retain all variant records in memory.

## Implemented

- VCF fileformat declaration and required fixed-column header validation.
- Sample-column and FORMAT layout checks; duplicate sample-name detection.
- INFO, FORMAT, FILTER and contig metadata parsing.
- Quoted metadata descriptions containing commas.
- INFO and FORMAT scalar type checks for Integer, Float, Flag, Character and String.
- Fixed, A, R and G cardinality checks where the required context is available.
- 1-based positive POS validation.
- REF and sequence ALT validation against DNA IUPAC symbols.
- Symbolic ALT recognition and spanning-deletion * acceptance.
- QUAL finite/non-negative validation.
- FILTER declaration checks and PASS semantics.
- INFO duplicate-key checks and typed values.
- FORMAT/sample value counts and GT allele-index/ploidy/phasing checks.
- Per-record parsing API and aggregate inspect-vcf CLI.
- SHA-256 input provenance in CLI output.

## Number cardinality

- Fixed integer Number: exact number of comma-separated values.
- A: one value per ALT allele.
- R: one value per allele including REF.
- G: unordered genotype count for the observed sample ploidy, calculated as combinations(ALT count + ploidy, ploidy).
- .: variable cardinality; no count assertion.
- INFO Number=G is not checked because INFO cardinality has no single sample genotype ploidy context in this implementation.

## Deliberate limitations

- This is a structural parser/validator, not a VCF normalizer, variant caller, annotator or biological interpretation engine.
- Breakend ALT syntax is explicitly rejected. Symbolic alleles are retained as strings and counted, not resolved.
- Reference genome identity, contig lengths, REF allele agreement, left alignment and normalization are not verified.
- No gVCF block semantics, ploidy-aware reference confidence interpretation, phase-set analysis, or pedigree validation.
- No BGZF virtual offsets or random access; gzip sequential reading only.
- The implementation supports common VCF 4.x constructs, not every extension or caller-specific convention. Validate compatibility against the exact VCF specification version and source caller before research use.
- Header declarations are required for INFO/FORMAT fields used, except GT which is parsed as the standard genotype field.
- Synthetic fixtures test software behavior, not biological correctness.

## Usage

```bash
axiom inspect-vcf --file examples/synthetic_variants.vcf
axiom inspect-vcf --file cohort.vcf.gz
```

The output includes record/sample/contig counts, SNVs, indels, symbolic variants, filtered records, header inventory and the source SHA-256. This output does not establish data-use permission, sample provenance or scientific validity.
