# Genomics Sequence Foundation — v0.3 engineering increment

## Implemented
- Streaming FASTA parser supporting multiline sequences and comment lines.
- Streaming FASTQ parser supporting wrapped sequence and quality strings.
- DNA and RNA IUPAC nucleotide validation, including alignment gap characters.
- FASTQ quality decoding using Phred+33, with printable-character and length checks.
- Per-record QC: sequence length, A/C/G/T/U counts, GC percentage, ambiguity, N and gap counts, mean/median Phred, Q20 and Q30 fractions.
- Collection-level summaries with duplicate identifier detection.
- Needleman–Wunsch global and Smith–Waterman local pairwise alignment reference algorithms.
- Deterministic traceback, coordinate and identity summaries, scoring controls and a dynamic-programming cell budget.
- CLI command `axiom inspect-sequences` that streams records and emits aggregate JSON.
- Synthetic FASTA and FASTQ fixtures and regression tests.

## Metric definitions
- GC percentage = 100 × (G + C) / (A + C + G + T + U). Ambiguous symbols and alignment gaps are excluded from the denominator. For a DNA record, U is zero; for an RNA record, T is zero.
- Ambiguous count includes IUPAC ambiguity symbols, including N; gaps are reported separately.
- Q20/Q30 fractions are the proportions of FASTQ bases with Phred scores at least 20/30.
- FASTQ scores are decoded as Phred+33. The parser does not infer alternate encodings.
- Duplicate identifiers are reported, not silently discarded.
- The collection-level mean length includes every sequence character, including ambiguity symbols and gaps.

## Deliberate limitations
- No gzip/BGZF support in this increment.
- No paired-end read synchronisation.
- No reference genome indexing or alignment.
- No variant calling or clinical interpretation.
- No adapter trimming, quality trimming or read correction.
- FASTA/FASTQ parser validates file syntax and alphabet, not biological identity or specimen provenance.
- The collection summary tracks identifiers to detect duplicates; memory use therefore grows with record count even though sequence strings are not retained.

## Validation status
The tests use fabricated synthetic sequences only. They verify parser behavior and metric arithmetic, not biological validity. Before use in a research publication or operational pipeline, compare outputs against established tools and independently reviewed test datasets.

## Next steps
1. Add gzip-aware streaming and paired-read integrity checks.
2. Add sequence alignment algorithms with independent golden fixtures and benchmark comparisons.
3. Add affine gap scoring and independently validated ambiguity compatibility only if scientifically justified.
4. Add VCF parsing and schema validation.
5. Add tool-version capture, command/input provenance and reproducible benchmark reports.

See [Pairwise Alignment Foundation](pairwise-alignment-foundation.md) for algorithm definitions and constraints.
