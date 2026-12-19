# Axiom Biomedical

**Working venture identity:** Axiom Biomedical Systems  
**Short name:** Axiom Biomedical  
**Status:** Independent venture concept and technical foundation in development. Not a registered legal entity.

Axiom builds trustworthy biomedical research infrastructure: reproducible data workflows, computational biology, statistical analysis, scientific machine learning, provenance, and evidence-led collaboration.

## Operating principles
1. Scientific validity is distinct from software correctness.
2. Every dataset and result must have traceable provenance.
3. Exploratory outputs are not validated scientific findings.
4. Use synthetic, de-identified, or explicitly authorized data only.
5. No clinical decision-support or medical-device claims without qualified regulatory assessment and authorization.
6. AI may assist analysis; it cannot certify scientific validity or replace independent review.

## Initial technical strategy
Start with a reproducible, local-first Python research workbench and synthetic data. Add databases, orchestration, cloud compute, multi-omics connectors, and user interfaces only when a validated pilot requires them.

## Quick start

```bash
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -e ".[dev]"
pytest
axiom validate-manifest examples/synthetic_dataset.manifest.json
axiom run-synthetic-demo --manifest examples/synthetic_dataset.manifest.json --output-dir build/demo
```

See [the synthetic pipeline guide](docs/synthetic-pipeline.md) for outputs and limitations.

## Repository layout
- `docs/`: architecture, scientific governance, roadmap, data lifecycle and execution guide.
- `schemas/`: versioned research metadata contracts.
- `src/axiom/`: CLI, manifest validation and synthetic pipeline.
- `tests/`: deterministic tests using synthetic fixtures only.
- `examples/`: synthetic dataset manifest.
- `.github/workflows/`: CI.

## Limitations
This scaffold is not a biomedical analysis platform, clinical system, validated model, secure production data service, or proof of scientific validity. The manifest validator checks structure and basic policy fields only. It does not verify consent, legal authority, de-identification, data quality, or scientific correctness.

Never commit patient-level, identifiable, confidential, or licensed research data.
