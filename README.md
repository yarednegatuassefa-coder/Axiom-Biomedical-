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

## Current technical foundation
Axiom now includes a local-first research workbench with a SQLite metadata registry, dataset checksums, an allowlisted workflow runner, CSV profiling, JSON artifacts, provenance records and audit events. The workflow runner does not execute arbitrary code.

## Quick start

```bash
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -e ".[dev]"
pytest
axiom validate-manifest examples/synthetic_dataset.manifest.json
axiom run-synthetic-demo --manifest examples/synthetic_dataset.manifest.json --output-dir build/demo
axiom init-workspace ./axiom-workspace
axiom register-dataset --workspace ./axiom-workspace --manifest examples/synthetic_dataset.manifest.json --file build/demo/synthetic_observations.csv
axiom list-datasets --workspace ./axiom-workspace
```

The example workflow expects a dataset registered with ID SYNTH-001:

```bash
axiom run-workflow --workspace ./axiom-workspace --workflow examples/workflows/csv-profile.workflow.json
axiom list-runs --workspace ./axiom-workspace
```

See docs/research-workbench.md for implementation boundaries and limitations.

## Repository layout
- docs/: architecture, scientific governance, roadmap, data lifecycle and workbench guide.
- schemas/: versioned research metadata contracts.
- src/axiom/: CLI, manifest validation, registry, workflow engine and synthetic pipeline.
- tests/: deterministic tests using synthetic fixtures only.
- examples/: synthetic manifest and workflow.
- .github/workflows/: CI.

## Limitations
This is an early local workbench, not a hardened production biomedical platform, secure multi-user service, validated model, clinical system or proof of scientific validity. Only synthetic and public dataset classifications are accepted by the registry; public reuse terms must still be independently checked. Never commit patient-level, identifiable, confidential or licensed research data.
