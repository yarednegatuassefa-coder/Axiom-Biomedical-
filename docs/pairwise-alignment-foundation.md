# Pairwise Alignment Foundation — v0.4 engineering increment

## Implemented
- Needleman–Wunsch global pairwise alignment.
- Smith–Waterman local pairwise alignment.
- Configurable integer match, mismatch and linear gap scores.
- Deterministic tie-breaking: diagonal, then query-only, then target-only.
- Zero-based, half-open query and target coordinates.
- Match, mismatch, gap-column and alignment-identity summaries.
- Strict nucleotide alphabet checks; inputs must be unaligned strings.
- Dynamic-programming cell budget to prevent accidental large-memory jobs.

## Algorithm boundaries
- This is a transparent reference implementation for short sequences and algorithm testing, not a production-scale aligner.
- The implementation uses a linear gap penalty, not affine gap costs.
- IUPAC ambiguity symbols match only when the literal symbols are equal. It does not model probabilistic or set-based ambiguity compatibility.
- Scores depend on the scoring parameters; defaults are illustrative, not universally optimal.
- The cell budget limits matrix dimensions, but memory use still depends on Python object overhead.
- No reference indexing, seed-and-extend, banded alignment, SIMD, parallel execution or circular-genome handling.

## Validation
Tests use fabricated synthetic sequences and fixed expected outputs. Before research use, independently compare outputs against established alignment implementations and scientifically reviewed fixtures. Do not interpret alignment as proof of organism identity, pathogenicity, resistance or clinical significance.

## CLI
`axiom align-sequences --query query.fasta --target reference.fasta --mode local`

The command uses the first FASTA record in each input file and emits JSON with the alignment, scoring and source-file hashes.


## Affine-gap alignment increment

The engine now also exposes deterministic Gotoh-style affine-gap global and local alignment:

- `global_align_affine` — global alignment with affine gap costs.
- `local_align_affine` — local alignment with affine gap costs.
- Gap length `L` costs `gap_open_penalty + (L - 1) * gap_extend_penalty`.
- Gap-open and gap-extension penalties must be non-positive, with the open penalty no greater than the extension penalty.
- Score rows are rolled to bound score-matrix memory; compact traceback matrices are retained for reconstruction.
- The same coordinate-cell budget applies to affine and linear modes.

The CLI exposes `--gap-model affine`, `--gap-open-penalty` and `--gap-extend-penalty`. The local workbench exposes the same model choice and parameters. Linear remains the default for backwards compatibility.

This is a deterministic reference implementation with synthetic regression tests. Its linear and affine global/local scores are now differentially compared with Biopython 1.85 over all A/C sequences of lengths 1–5: 15,376 score comparisons with zero mismatches. This verifies algorithmic score agreement on exhaustive short synthetic inputs, not biological validity; independently reviewed biological fixtures remain outstanding. Exact IUPAC symbol equality is still used; ambiguity-set compatibility is not inferred. Alignment output does not establish biological identity, pathogenicity or clinical significance.
