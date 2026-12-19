# Axiom Research Workbench — v0.2 engineering increment

## Delivered capabilities
- Local SQLite metadata registry for datasets and workflow runs.
- Audit-event records for dataset registration and workflow completion.
- Dataset registration with source-file SHA-256, byte size, classification, license/terms and manifest snapshot.
- Immutable dataset identifiers: duplicate registration fails rather than silently replacing a record.
- Workflow definition validation with strict field allowlists and safe output names.
- First built-in operation: CSV structural profiling (row/column counts, headers and missing-value counts).
- Input integrity verification before analysis.
- JSON artifacts and provenance records with workflow and dataset hashes.
- Local CLI commands for workspace initialization, dataset registration, listing and workflow execution.

## Deliberate execution boundary
The first workflow engine does not execute shell commands, Python snippets, notebooks, plugins, network calls or arbitrary user code. It dispatches only explicitly implemented operations.

## Data boundary
Only synthetic and public classifications are accepted. Restricted, identifiable and de-identified datasets are not accepted. Public classification is an assertion in metadata, not an independent legal determination; verify license, terms and source conditions.

The registry stores metadata and absolute source paths, not copies of dataset contents. This version is not a hardened multi-user or production environment.

## Reproducibility and integrity
Each registered source is hashed at intake and re-hashed before workflow execution. A mismatch stops the workflow. Workflow definitions and outputs are hashed into a provenance record. The local audit table is not tamper-proof against an administrator with filesystem access.

## Current limitations
- Single-machine SQLite registry.
- One built-in CSV profiling operation.
- No workflow DAG dependencies, parallel execution, plugin loading or remote workers.
- No formal JSON Schema validator dependency yet.
- No authentication, multi-user authorization, encryption-at-rest management, backup automation or regulated-data handling.
- Successful execution establishes software completion only, not scientific validity.

## Next engineering gates
1. Add formal schema validation and dependency locking.
2. Add dataset-card and source/license review workflow.
3. Add typed table and column contracts with explicit units and missingness semantics.
4. Add workflow failure records and structured execution logs.
5. Add domain plugins only after independent scientific review and test fixtures exist.
