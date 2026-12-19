# Omics study design validation

Axiom validates alignment between a raw integer count matrix and a sample metadata CSV, then
constructs an intercept-plus-categorical-one-hot design matrix to assess structural rank.

## Required metadata

The metadata CSV must contain:
- `sample_id`: unique sample identifier matching a count-matrix column exactly.
- A condition column selected by the researcher.
- Optional categorical covariate columns, such as batch or sex.

The validator rejects duplicate/missing sample IDs, unmatched matrix/metadata samples, blank
factor values, invalid contrasts and missing columns. It reports group sizes, factor levels,
design-matrix columns and rank. A rank-deficient design indicates one or more factors are
confounded under the selected categorical coding.

## CLI

```powershell
axiom validate-count-matrix-design --matrix counts.csv --metadata samples.csv --condition-column condition --covariate batch --reference-level control --target-level treated
```

Repeat `--covariate` for additional categorical factors. The browser workbench provides the same
validation.

## Limitations

This is structural validation, not statistical analysis. It does not normalize counts, fit
models, calculate p-values/effect sizes, estimate power, model interactions, continuous
covariates, repeated measures or nested designs. A full-rank matrix does not prove that the
study is adequately powered, that samples are independent, or that unmeasured confounding is
absent. Researchers must select and justify the model before inference.
