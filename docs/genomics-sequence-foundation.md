# Genomics Sequence Foundation — v0.5 engineering increment

## Implemented
- Streaming multiline FASTA and wrapped FASTQ parsing.
- Plain and gzip-compressed input detection by gzip magic bytes, independent of filename suffix.
- Sequential reading of concatenated gzip members; this is compatible with sequential BGZF block streams, but does not provide BGZF virtual offsets or random access.
- DNA and RNA IUPAC nucleotide validation, including alignment gap characters.
- FASTQ quality decoding using Phred+33, with printable-character and length checks.
- Per-record and collection-level descriptive sequence QC.
- Paired-end FASTQ validation in lockstep, with read-count equality, normalized read-name matching, conventional /1 and /2 suffix checks, and Illumina second-token mate checks.
- CLI commands inspect-sequences and inspect-paired-fastq.
- Needleman–Wunsch global and Smith–Waterman local pairwise alignment reference algorithms.

## Metric definitions
- GC percentage = 100 × (G + C) / (A + C + G + T + U). Ambiguous symbols and alignment gaps are excluded from the denominator. For DNA, U is zero; for RNA, T is zero.
- Ambiguous count includes IUPAC ambiguity symbols, including N; gaps are reported separately.
- Q20/Q30 fractions are proportions of FASTQ bases with Phred scores at least 20/30.
- FASTQ scores are decoded as Phred+33. The parser does not infer alternate encodings.
- Duplicate identifiers are reported, not silently discarded.
- Paired FASTQ validation does not reorder, repair, trim, or discard reads. It fails at the first synchronization or mate-annotation discrepancy.

## Deliberate limitations
- BGZF random-access indexing and virtual-offset support are not implemented.
- Pair validation requires corresponding reads to appear in the same order in both files.
- No interleaved FASTQ support, read repair, adapter trimming, quality trimming, or paired-end biological interpretation.
- No reference genome indexing, production-scale alignment, variant calling, or clinical interpretation.
- FASTA/FASTQ syntax and alphabet checks do not establish biological identity, specimen provenance, or lawful data access.
- Collection QC tracks identifiers for duplicate detection, so memory use grows with record count even though sequence strings are not retained.

## Validation status
Regression tests use fabricated synthetic sequences only. They verify parser behavior, gzip handling, pair synchronization and metric arithmetic, not biological validity. Before research publication or operational use, compare outputs against established tools and independently reviewed datasets.

## Next steps
1. Implement a bounded VCF 4.x parser and structural validator, including metadata-aware INFO/FORMAT typing and genotype allele-index checks.
2. Add reference genome metadata and provenance.
3. Benchmark against established bioinformatics tools and independent golden fixtures.
4. Add variant annotation only after validation and reference provenance are in place.
