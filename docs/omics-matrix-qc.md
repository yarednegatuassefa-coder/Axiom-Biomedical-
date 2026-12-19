# Omics count-matrix quality control

Axiom's first omics matrix module inspects a gene/feature-by-sample CSV matrix. The first column
contains unique feature identifiers; every remaining column is one sample, and each data cell
must be a non-negative integer count.

## Run

    axiom inspect-count-matrix --file counts.csv

The browser workbench exposes the same engine under **Omics Count Matrix Quality Control**.
Browser uploads are limited to 25 MiB and processed in a temporary directory.

## Validation

The parser rejects empty matrices, blank or duplicate sample identifiers, blank or duplicate
feature identifiers, ragged rows, missing counts, decimal values and negative values. It does
not silently drop malformed rows or samples.

## Descriptive outputs

- Matrix dimensions, total counts, minimum and maximum count, source byte size and SHA-256.
- Per-sample library size, detected feature count, zero fraction and all-zero flag.
- Top variable features ranked by population variance across the supplied samples.

Ties in variance are resolved by feature identifier for deterministic ordering. Blank lines are
ignored; all other data rows must have exactly the header's column count.

## Scope and limitations

This module assumes the input is a raw non-negative integer count matrix. It cannot establish
that the data are raw counts rather than transformed values that happen to be integers. It does
not perform normalization, batch correction, differential-expression testing, pathway analysis,
cell-type inference, or biological interpretation. A large library size or a low zero fraction
is not, by itself, proof of sample quality. Statistical design, confounding, replicate structure,
and experimental provenance require separate review.

No clinical interpretation or treatment recommendations are provided.
