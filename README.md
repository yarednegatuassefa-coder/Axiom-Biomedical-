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
Axiom includes a local-first research workbench with a SQLite metadata registry, dataset checksums, an allowlisted workflow runner, CSV profiling, JSON artifacts, provenance records and audit events. The genomics foundation adds streaming FASTA/FASTQ parsing, IUPAC validation, Phred+33 quality decoding, sequence QC, and deterministic Needleman–Wunsch global and Smith–Waterman local alignment. The workflow runner does not execute arbitrary code.

## Quick start

```bash
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -e ".[dev]"
pytest
```

### Research workbench

```bash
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

### Sequence quality control

```bash
axiom inspect-sequences --file examples/synthetic_sequences.fasta --format fasta
axiom inspect-sequences --file examples/synthetic_reads.fastq --format fastq
axiom align-sequences --query examples/synthetic_sequences.fasta --target examples/synthetic_reference.fasta --mode local
```

Use `--alphabet rna` for RNA sequences. FASTQ quality scores are interpreted as Phred+33. The command streams input records and returns aggregate QC; the Python API also exposes per-record metrics.

## Repository layout
- docs/: architecture, scientific governance, roadmap, data lifecycle and technical guides.
- schemas/: versioned research metadata and sequence-QC contracts.
- src/axiom/: CLI, registry, workflow engine, synthetic pipeline and genomics primitives.
- tests/: deterministic tests using fabricated synthetic fixtures only.
- examples/: synthetic manifests, workflows, FASTA and FASTQ files.
- .github/workflows/: CI.

## Limitations
This is an early local workbench, not a hardened production biomedical platform, secure multi-user service, validated model, clinical system or proof of scientific validity. The sequence foundation does not yet provide production-scale alignment, read trimming, variant calling, compressed-file support or biological interpretation. The included pairwise aligners are reference implementations for short sequences and testing. Only synthetic and public dataset classifications are accepted by the registry; public reuse terms must still be independently checked. Never commit patient-level, identifiable, confidential or licensed research data.
