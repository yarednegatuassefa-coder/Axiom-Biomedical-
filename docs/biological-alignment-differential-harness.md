# Biological alignment differential harness

The optional harness compares **optimal alignment scores** from Axiom with
Biopython 1.85's independent `Bio.Align.PairwiseAligner`. It accepts one query
FASTA record and one target FASTA record, writes checksummed input provenance,
and emits a JSON report.

This is a method-comparison tool, not a biological truth set. Agreement does
not establish that either algorithm is biologically correct, that the selected
reference interval is authoritative, or that the software is clinically
suitable.

## Pinned optional environment

Install Axiom and the pinned comparator in a dedicated validation environment:

```bash
python -m pip install -e .
python -m pip install biopython==1.85
```

Biopython is not a runtime dependency of Axiom. The harness imports it only
when a comparison is requested.

## Example

```bash
python scripts/compare_biological_alignment.py \
  --query build/hg002-candidate/query.fasta \
  --target build/hg002-candidate/reference-region.fasta \
  --mode global-linear \
  --match-score 2 --mismatch-score -1 --gap-penalty -2 \
  --max-bases 10000 --max-cells 1000000 \
  --target-manifest build/hg002-candidate/manifest.json \\
  --output build/hg002-candidate/alignment-comparison.json
```

Supported modes are `global-linear`, `local-linear`, `global-affine`, and
`local-affine`. For affine gaps, a gap of length L is scored as
`gap_open_penalty + (L - 1) * gap_extend_penalty`. Axiom and Biopython are
configured with the same substitution and gap scores. All target/query
left/internal/right end-gap scores are set identically for the selected mode.

## Interpretation

- `match`: optimal scores agree within 1e-9 for this input and parameter set.
- `score_mismatch`: the optimal scores differ; investigate parameter
  semantics, implementation, edge cases, and traceback behavior before
  classifying a defect.
- Exit code 0 means score match; 1 means score mismatch; 2 means input or
  execution error.

The harness compares scores only. It does not compare alignment paths,
coordinate conventions, tie-breaking, reverse-complement behavior, ambiguity
compatibility, or biological truth. A mismatch is a diagnostic signal, not
automatically a confirmed defect.

## Input and safety boundaries

- Each FASTA must contain exactly one non-empty record.
- Inputs are uncompressed FASTA and default to at most 10,000 bases each.
- Dynamic programming is bounded to at most 1,000,000 cells by default.
- SHA-256 checksums and record identifiers are written to the report.
- The caller must establish source identity, release, licensing, and permitted
  reuse separately. The report does not infer or certify those permissions.
- Do not place patient-level, identifiable, restricted, confidential, or
  unauthorized data in this repository or its CI.
- Use only public or synthetic inputs with documented permission.

A prepared HG002 reference-region fixture is only a candidate sequence input.
A query sequence must also have a documented provenance and reuse basis. No
biological fixture is accepted into the scientific-validation register by
running this harness. Independent scientific review and explicit evidence
acceptance remain separate governance steps.
