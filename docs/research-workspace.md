# Axiom Research Workspace

The browser workspace exposes the existing local SQLite registry and allowlisted workflow engine. It is intended for synthetic and public, non-identifiable datasets only.

## Start

From the repository root on Windows, run:

    .\run-workbench.ps1

Open http://127.0.0.1:8765. The service binds to loopback only; it is not a remotely accessible web application.

## Register a dataset

The browser accepts CSV files up to 25 MiB. Complete the dataset manifest fields and explicitly register the file. A copy is stored under:

- Windows: %USERPROFILE%\.axiom\workbench\datasets
- Other platforms: ~/.axiom/workbench/datasets

The SQLite registry is axiom-registry.sqlite3 in the workspace directory. Each record includes dataset ID, title, classification, source path, SHA-256, byte size, reuse terms and registration timestamp. Duplicate dataset IDs are rejected.

The manifest validator blocks restricted and identifiable classifications and rejects manifests declaring direct or indirect identifiers. This is a software gate, not a legal determination that public data are lawfully reusable. Review source terms and access authority independently before registration.

## Define and execute a workflow

Current browser workflow operation: csv_profile.

Example workflow:

    {
      "workflow_version": "1.0",
      "workflow_id": "CSV-PROFILE-001",
      "title": "Profile a registered CSV dataset",
      "steps": [
        {
          "step_id": "profile_table",
          "operation": "csv_profile",
          "dataset_id": "YOUR_REGISTERED_DATASET_ID",
          "output": "profile.json"
        }
      ]
    }

The validator rejects unknown workflow fields, unknown operations, unsafe identifiers, duplicate step IDs and unsafe output names. The runner verifies the registered dataset's SHA-256 before reading it. It writes JSON artifacts and a provenance record beneath ~/.axiom/workbench/artifacts.

The current runner executes only allowlisted CSV profiling. It does not execute arbitrary Python, shell commands, SQL supplied by a user, or external programs.

## Review history

The browser lists registered datasets and workflow runs, including failed executions. Each run has a run ID, workflow hash, timestamps, step summaries, output hashes where available, runtime metadata and limitations in its provenance JSON. Failed runs retain the failing step, exception type and diagnostic message. SQLite audit events distinguish workflow.completed from workflow.failed.

A failed run is recorded after its failure is caught. If the machine loses power or the process is forcibly terminated before the record is committed, the failure may not be persisted; crash-recovery journaling is not yet implemented.

## Data handling and scientific boundary

- Ordinary analysis uploads are held in temporary directories and removed after processing.
- Dataset registration is a deliberate persistent-storage action.
- Use synthetic or public data only. Never use patient-identifiable, restricted, confidential or unauthorized data.
- Dataset checksums establish file integrity against the registered copy, not source authenticity.
- CSV profiling is descriptive data processing. It does not establish statistical validity, biological significance or clinical utility.
