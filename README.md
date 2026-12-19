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
Axiom includes a local-first research workbench with a SQLite metadata registry, dataset checksums, an allowlisted workflow runner, CSV profiling, JSON artifacts, provenance records and audit events. The genomics foundation includes streaming plain/gzip FASTA and FASTQ parsing, IUPAC validation, Phred+33 quality decoding, descriptive sequence QC, paired-end FASTQ integrity checks, and deterministic Needleman–Wunsch global and Smith–Waterman local alignment. The workflow runner does not execute arbitrary code.

## Quick start

```bash
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -e ".[dev]"
pytest
```

## Sequence quality control

```bash
axiom inspect-sequences --file examples/synthetic_sequences.fasta --format fasta
axiom inspect-sequences --file examples/synthetic_reads.fastq --format fastq
axiom inspect-paired-fastq --read1 examples/read1.fastq.gz --read2 examples/read2.fastq.gz
axiom align-sequences --query examples/synthetic_sequences.fasta --target examples/synthetic_reference.fasta --mode local
```

Sequence input may be plain text or gzip-compressed; compression is detected from file content, not its suffix. Sequential gzip reading also handles concatenated BGZF blocks, but BGZF random access is not implemented. FASTQ quality scores are interpreted as Phred+33. Paired-read validation requires matching order and identifiers and does not repair or reorder input files.

## Repository layout
- docs/: architecture, scientific governance, roadmap, data lifecycle and technical guides.
- schemas/: versioned research metadata and sequence-QC contracts.
- src/axiom/: CLI, registry, workflow engine, synthetic pipeline and genomics primitives.
- tests/: deterministic tests using fabricated synthetic fixtures only.
- examples/: synthetic manifests, workflows, FASTA and FASTQ files.
- .github/workflows/: CI.

## Limitations
This is an early local workbench, not a hardened production biomedical platform, secure multi-user service, validated model, clinical system or proof of scientific validity. The included pairwise aligners are reference implementations for short sequences and testing. No variant calling or biological interpretation is provided. Only synthetic and public dataset classifications are accepted by the registry; public reuse terms must still be independently checked. Never commit patient-level, identifiable, confidential or licensed research data.
