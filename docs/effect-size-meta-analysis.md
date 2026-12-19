# Effect-size meta-analysis

Axiom accepts a CSV of study-level effect estimates and standard errors and computes inverse-
variance fixed-effect and DerSimonian-Laird random-effects pooled estimates.

## Input schema

Required columns:

| Column | Meaning |
|---|---|
| `study_id` | Unique study identifier |
| `outcome` | Outcome definition; must be identical across rows |
| `effect_measure` | One of `mean_difference`, `standardized_mean_difference`, `log_odds_ratio`, `log_risk_ratio`, `log_hazard_ratio` |
| `effect` | Study-level estimate on the specified scale |
| `standard_error` | Positive standard error on the same scale |

For ratio measures, supply log-transformed ratios. Axiom reports exponentiated pooled ratios and
confidence intervals as supplementary values. It does not convert raw odds ratios, risk ratios
or hazard ratios to the log scale automatically.

## CLI

```powershell
axiom meta-analyze-effects --file study-effects.csv
```

The browser workbench exposes the same engine through Effect-Size Meta-Analysis.

## Methods

- Fixed-effect inverse-variance weighting.
- DerSimonian-Laird method-of-moments estimate of between-study variance (tau-squared).
- Random-effects inverse-variance weighting using the estimated tau-squared.
- Cochran's Q, degrees of freedom, I-squared and H-squared.
- Normal-approximation 95% confidence intervals and two-sided p-values.

## Limitations

The calculation does not establish that studies are sufficiently comparable to pool. Analysts
must verify effect direction, outcome definitions, populations, follow-up, study independence,
risk of bias and protocol suitability. DerSimonian-Laird and normal approximations can be
unstable with few studies. No publication-bias analysis, subgroup analysis, sensitivity
analysis, meta-regression or certainty grading is performed. Pooled effects are not clinical
recommendations or guarantees of treatment benefit.
