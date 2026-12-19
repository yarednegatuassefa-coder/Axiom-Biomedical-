# Genomics Sequence Foundation — v0.3 engineering increment

## Implemented
- Streaming FASTA parser supporting multiline sequences and comment lines.
- Streaming FASTQ parser supporting wrapped sequence and quality strings.
- DNA IUPAC ambiguity-code validation.
- RNA alphabet support as an explicit parser option.
- FASTQ quality decoding using Phred+33, with printable-character and length checks.
- Per-record sequence quality metrics: length, nucleotide counts, GC percentage, ambiguous bases, N count and FASTQ quality summaries.
- Collection-level summaries with duplicate identifier detection.
- Synthetic FASTA and FASTQ fixtures and regression tests.

## Metric definitions
- GC percentage = 100 × (G + C) / (A + C + G + T). Ambiguous bases are excluded from the denominator.
- Ambiguous count includes IUPAC ambiguity symbols, including N.
- Q20/Q30 fractions are the proportions of FASTQ bases with Phred scores at least 20/30.
- FASTQ scores are decoded as Phred+33. The parser does not infer alternate encodings.
- Duplicate identifiers are reported, not silently discarded.

## Deliberate limitations
- No gzip/BGZF support in this increment.
- No paired-end read synchronisation.
- No reference genome indexing or alignment.
- No variant calling or clinical interpretation.
- No adapter trimming, quality trimming or read correction.
- FASTA/FASTQ parser validates file syntax and alphabet, not biological identity or specimen provenance.

## Validation status
The tests use fabricated synthetic sequences only. They verify parser behavior and metric arithmetic, not biological validity. Before use in a research publication or operational pipeline, compare outputs against established tools and independently reviewed test datasets.

## Next steps
1. Add gzip-aware streaming and paired-read integrity checks.
2. Add sequence alignment algorithms with independent golden fixtures and benchmark comparisons.
3. Add VCF parsing and schema validation.
4. Add tool-version capture, command/input provenance and reproducible benchmark reports.
