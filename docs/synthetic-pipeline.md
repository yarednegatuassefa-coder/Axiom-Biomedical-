# Synthetic demonstration pipeline

This example proves the workbench can create a deterministic dataset, run a small descriptive analysis, and record output hashes and runtime provenance. It is a software test fixture, not biomedical research.

## Run locally

```bash
python -m pip install -e ".[dev]"
axiom validate-manifest examples/synthetic_dataset.manifest.json
axiom run-synthetic-demo --manifest examples/synthetic_dataset.manifest.json --output-dir build/demo --seed 20261219
```

The output directory contains:
- `synthetic_observations.csv`: 120 fabricated records.
- `analysis_report.json`: descriptive group summaries with explicit non-clinical interpretation.
- `provenance.json`: stable run identity, SHA-256 hashes, runtime details, and limitations.

A fixed seed and pipeline version produce identical dataset and report bytes. The provenance file includes a creation timestamp and runtime metadata, so that file itself is not byte-for-byte reproducible across executions.

## Integrity and interpretation

SHA-256 hashes detect changes to generated files; they do not prove source authenticity, lawful access, analytical validity, or scientific truth. The demo reads only the supplied manifest and generates all observations locally. It does not accept a participant dataset.

Do not use these fabricated values to support clinical, epidemiological, diagnostic, therapeutic, or population-level claims.
