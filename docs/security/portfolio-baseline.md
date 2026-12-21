# Security baseline — Axiom Biomedical

This repository adopts the portfolio [Security & Resilience Standard](https://github.com/yarednegatuassefa-coder/home/blob/main/standards/portfolio-security-resilience.md), in addition to the stricter scientific integrity, data-safety and execution restrictions in `AGENTS.md` and the existing `SECURITY.md`.

## Protected assets and boundaries
Research source data, provenance manifests, synthetic/public classifications, workflow definitions, run artifacts, intellectual property and credentials are protected. Axiom remains independent from Palma and other ventures.

## Mandatory controls
- Do not store patient-identifiable, confidential, restricted, unlicensed or partner-provided data in this repository.
- Synthetic outputs are not biomedical evidence. Software tests establish software behavior, not scientific validity.
- Keep workflow execution allowlisted; do not introduce shell, eval, arbitrary Python, notebook or plugin execution without a dedicated reviewed security design.
- Validate schemas strictly and fail closed on unknown fields, unsupported classifications, missing inputs and integrity mismatches.
- Hash inputs and outputs; preserve provenance and immutable run artifacts.
- Pin/review dependencies and maintain a dependency inventory/SBOM plan.
- AI-generated hypotheses and analyses require human scientific review; AI cannot approve scientific or clinical conclusions.
- Keep local-first operation and isolate external services until a documented threat model, lawful basis and approval exist.

## Release and recovery
Run Ruff, pytest and negative/security-sensitive tests. Review workflow allowlists, path handling, schema validation, provenance and artifact integrity. No real participant data, remote execution or external data transfer without legal, ethical and security review.

## Status
Adoption is in progress. This does not claim scientific validation, ethics approval or production readiness; record verified controls and residual risks separately.