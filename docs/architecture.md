# Technical architecture

## Design objective
Create a research workbench that supports multiple biomedical programmes without becoming a premature enterprise platform. The initial system is reproducible, inspectable, local-first, modular, and safe by default.

## Logical layers
1. **Research governance** — project registration, approvals, intended use, access basis, review records.
2. **Data intake** — source registration, immutable source references, checksums, metadata capture, schema and quality checks.
3. **Data stewardship** — classification, lineage, transformations, de-identification status, retention and access controls.
4. **Workflow execution** — versioned pipeline definitions, pinned dependencies, deterministic parameters, execution logs.
5. **Scientific computation** — domain-specific Python/R/Rust packages; bioinformatics and statistical methods remain separate modules.
6. **Evaluation** — test datasets, statistical diagnostics, sensitivity analyses, baselines, uncertainty and reproducibility checks.
7. **Evidence registry** — dataset versions, code commit, environment, parameters, outputs, reviewer decisions and limitations.
8. **Interfaces** — CLI first; API and web interface only after a real pilot establishes user needs.

## Initial deployment shape
**Stage 0–1:** local Python package + Git + synthetic fixtures + CI. No database, cloud storage, patient data, or public API.

**Stage 2:** a controlled pilot may introduce PostgreSQL metadata, object storage, workflow orchestration and role-based access after threat modelling and governance review.

**Stage 3:** multi-institution collaboration, distributed computation and scalable compute only when partner agreements, data rights and workload justify them.

## Core records
ResearchProject, DatasetManifest, DataAsset, Transformation, PipelineRun, AnalysisArtifact, ModelArtifact, EvaluationReport, ReviewDecision, AccessGrant.

Each record should have a stable identifier, version, timestamp, actor, provenance links, and explicit status.

## Separation of concerns
- Data storage is not the metadata registry.
- Pipeline execution is not scientific validation.
- Model performance is not clinical utility.
- A software test pass is not scientific peer review.
- AI-generated hypotheses are not evidence until independently tested.

## Candidate stack
Python for the initial workbench; R for statistical workflows where it is the better tool; Rust for performance-sensitive components when justified. PostgreSQL and object storage are later-stage choices, not day-one dependencies. Prefer standards and portable formats over vendor lock-in.
