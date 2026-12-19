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


## Audit and reproducibility centre

The local browser exposes three read-only audit actions for registered workflow runs:

- **Inspect:** retrieve the run record and its provenance JSON using the registered run ID.
- **Verify:** recompute SHA-256 for every output artifact and report matching, mismatching, missing or unsafe files.
- **Compare:** compare two runs by workflow ID/version/hash, registered dataset IDs and hashes, status, output filenames and output checksums.

Run identifiers are validated and artifact paths are resolved beneath the expected per-run artifact directory. Browser requests cannot supply filesystem paths. Verification does not modify, repair or overwrite artifacts.

The provenance file's checksum is displayed for external recording, but is not independently anchored in the SQLite registry in this release. A matching output checksum therefore does not prove that the provenance record itself has not been altered. A future registry migration can add an independently stored provenance digest and signed audit checkpoints.

Run comparison is metadata and byte-integrity comparison only. It does not prove that a workflow is scientifically appropriate, that independent investigators reproduced a result, or that biological findings are equivalent. The current allowlisted workflow remains CSV profiling.


## Trust and provenance infrastructure (registry schema v2)

Registry schema v2 stores a SHA-256 digest of each new run's provenance JSON in a separate `workflow_runs.provenance_sha256` column. The audit verifier recomputes the file digest and reports whether it matches the registry anchor. Existing v1 runs are retained and reported as legacy/unanchored; their historical provenance files are not silently assigned a trusted digest during migration.

Every dataset registration and workflow completion/failure now appends a canonicalized event to `audit_chain`. Workflow events include the provenance digest, allowing per-run verification to cross-check the digest in the run row against the value committed in the hash chain. Each event includes a monotonically increasing sequence, previous-event hash and its own SHA-256 hash. Verification checks sequence continuity, previous-hash links and event digests. The v1-to-v2 migration backfills existing `audit_events` in original event order.

The browser endpoint `/api/audit/verify` reports the chain head and validation errors. Individual run verification also reports the chain state and provenance-anchor status.

**Security boundary:** this is a local tamper-evident mechanism, not a cryptographic signature system. An attacker with write access to the entire SQLite database can rewrite events and recompute the chain. Preserve the reported chain-head hash outside the machine (for example, in a separately controlled, dated record) to create an independent checkpoint. No remote notarization or trusted timestamp service is used.

A provenance digest stored in the same local SQLite database detects accidental or isolated file edits, but it is not independent of an attacker who can rewrite both the provenance file and registry database. No clinical or scientific validity is inferred from integrity checks.


## Reproducible execution foundations

New workflow runs preserve the exact validated workflow definition as
`artifacts/<run-id>/workflow-definition.json`. The provenance record stores its SHA-256,
the registered input dataset IDs and checksums, and a runtime fingerprint containing the
Python implementation/version, platform metadata, Axiom package version, and a deterministic
fingerprint of installed Python distributions. No environment-variable values or secrets are
captured.

The dependency fingerprint does not capture operating-system packages, native libraries,
hardware drivers, external executables, or the full machine state. It is an environment
description, not a hermetic lockfile or container image. A workflow snapshot is immutable by
convention and protected by checksum verification; a local administrator can still modify
both files and local registry state.

The reproducibility module verifies the preserved workflow snapshot and can export a
checksum-manifested ZIP experiment package containing the workflow definition, provenance,
and verified outputs. Packages are unsigned. Importing or executing third-party experiment
packages is not supported. Matching checksums establish byte identity only; they do not
establish scientific validity or independent reproduction.


## Snapshot-based reruns and execution comparison

The browser run history now offers an explicit **Rerun** action. A rerun loads the preserved
workflow JSON from the original run directory; it does not use the editor's current contents or
a mutable latest workflow definition. Before execution, Axiom verifies the workflow snapshot,
checks each registered input dataset against the original run's recorded SHA-256, and checks
the current dataset registry digest. Missing or changed inputs cause a fail-closed refusal.

Run comparison now includes Python version and implementation, platform metadata, and the
installed-distribution fingerprint. It reports whether workflow bytes, input identities and
checksums, recorded environment metadata, and output bytes match. The field
`exact_execution_reproduction` is true only when both runs succeeded and all those recorded
dimensions match. This remains a byte-level software execution assessment, not independent
scientific replication or validation. It cannot account for unrecorded hardware behavior,
native libraries, OS services, external executables, nondeterministic hardware, or other
unobserved environmental state.


## Literature Intelligence and Evidence Workspace

The browser Literature & Evidence Workspace imports RIS bibliography exports (maximum 25 MiB)
into a separate local SQLite database, `~/.axiom/workbench/literature.sqlite3`. Each import
batch records the source filename, SHA-256, timestamp, record counts, and per-record outcome.
Original RIS record text is retained with imported references.

Deduplication uses normalized DOI when present. Without a DOI, Axiom uses a heuristic based on
normalized title, publication year, and first author. This heuristic can produce false matches
or miss duplicates; review ambiguous records before screening. Importing references does not
perform a live search of PubMed, Crossref, Europe PMC, or other bibliographic services.

The workspace records append-only title/abstract and full-text screening decisions with
reviewer identity, decision, timestamp, and exclusion rationale. It supports include, exclude,
and maybe decisions. It also records structured human-entered evidence extractions with a
source locator, verbatim excerpt, extractor identity, and draft/verified review status.
Screening and extraction history are retained rather than overwritten.

The CSV evidence matrix exports the current reference metadata, latest screening decisions,
and latest extraction record for each reference. This is a working evidence-management
foundation, not a complete systematic-review platform. It now records database search logs,
supports multi-reviewer conflict detection and adjudicated consensus, and calculates PRISMA-style
flow counts. It does not implement risk-of-bias instruments, automated full-text retrieval,
a formal PRISMA flow diagram, meta-analysis, certainty grading, or external preregistration.

A reviewer marking an extraction as **verified** is recording that reviewer's check; Axiom
does not independently verify the underlying scientific claim. Bibliographic metadata and
source excerpts should be checked against the original publication. No clinical or treatment
recommendations are generated.


## Research projects and protocol governance

A separate local SQLite database, `projects.sqlite3`, stores research projects, immutable protocol
versions, links to registered datasets/workflow runs/literature references, milestones, and
protocol deviations. Projects have explicit draft, active, paused, completed and archived
states. Each protocol version is canonicalized and stored with a SHA-256 digest; saving an
identical protocol is idempotent, while a changed protocol creates a new numbered version.
The project detail view reports whether the stored protocol JSON still matches its digest.

Protocol records require a research question, objectives, inclusion/exclusion criteria, search
databases and queries, search dates, a data-management plan, an analysis plan, and outcomes.
A deviation must point to an existing protocol version and include its rationale and impact
assessment. Recording an approver's name is metadata only; it is not an authorization workflow.

Project events are recorded in a local hash-linked sequence. The browser can verify sequence,
previous-hash links and event digests. This is local tamper-evidence, not a digital signature or
independent timestamp. An administrator who can rewrite the entire database can recompute the
chain. Preserve the chain-head hash outside the machine for an independent checkpoint.

Projects and protocols are metadata-management infrastructure. They do not constitute ethics
approval, institutional sponsorship, preregistration with an external registry, or scientific
peer review. The current system is single-user/local-first; it does not yet implement access
control, multi-user collaboration, role separation, electronic signatures, or external protocol
registry submission.


## Systematic-review search and screening governance

Search logs preserve the bibliographic database/source, exact query, search date, retrieved
record count, operator, optional export filename and optional SHA-256 of the exported search
file. Axiom records search metadata; it does not execute the search or independently verify
the database's reported result count.

Screening decisions are append-only and attributed to reviewer identities. The effective
decision is the latest decision from each reviewer: if reviewers agree, that decision is used;
if they disagree, the reference is marked as a conflict. An adjudicator can record a consensus
decision with rationale. A later reviewer decision makes an older consensus stale and the
conflict reappears until adjudicated again.

The PRISMA-style count endpoint derives identified records, duplicates, invalid imports,
title/abstract screening, exclusions, unresolved conflicts, full-text assessment and included
studies from the local import and screening records. These are operational counts, not a
certified PRISMA 2020 diagram. Researchers must reconcile search-specific totals, reports,
studies, multiple publications per study, and exclusions against the review protocol before
publication. The current data model does not yet track full-text retrieval failures separately
or distinguish multiple reports from the same underlying study.


## Systematic-review screening and adjudication

The literature workspace records title/abstract and full-text screening decisions from named
reviewers. The latest decision per reviewer determines the current state. Reviewer identities
are compared case-insensitively so capitalization variants do not count as separate people.
Conflicting decisions remain unresolved until a consensus/adjudication record is created.

Consensus requires at least two distinct reviewers with conflicting current decisions. The
adjudicator identity must be different from every screening reviewer on that record. A new
screening decision invalidates an older consensus until the conflict is resolved again. The
system retains the original reviewer decisions and the adjudication history.

Reviewer names are self-entered metadata. This local single-user workbench does not authenticate
reviewers, enforce blinded or independent access, or prevent one person from entering another
person's name. The third-party check is a workflow guard, not proof of identity. Formal review
governance still requires independently controlled reviewer accounts and institutional
oversight. PRISMA counts are derived workflow accounting, not external certification.

## Interrupted workflow recovery

Registry schema v3 records a workflow as `running` before its first analysis step and stores a
local `run-start.json` manifest containing the workflow snapshot hash, expected registered input
hashes, and runtime fingerprint. A completed provenance file and its output hashes are committed
after execution.

When the local workbench starts, it checks for runs left in `running` by a different process
instance. If a complete provenance file exists and its run identity, workflow snapshot and
output checksums validate, Axiom finalizes the registry record as succeeded/failed and records a
recovery event. If not, it marks the run `interrupted`, retains the start manifest, and exposes
the original workflow/input snapshot for inspection and a guarded rerun. Reruns still refuse
changed inputs or modified workflow snapshots. Interrupted runs cannot be exported as completed
experiment packages or compared as completed executions.

This recovery model assumes one active local workbench process per workspace. It does not
terminate or retry interrupted computations automatically, and it cannot recover a run whose
start record was never committed. An interrupted run's partial outputs are not treated as
completed results. The local audit chain records start, completion, recovery and interruption
events but is not an external trust anchor.


## Dual-review screening queue

The literature workspace exposes a local queue for both title/abstract and full-text screening.
Each row derives its state from the latest decision by each distinct reviewer:

- `pending`: no screening decision.
- `awaiting_second_review`: one distinct reviewer has submitted a decision.
- `consensus_include`, `consensus_exclude`, or `consensus_maybe`: at least two distinct reviewers agree.
- `conflict`: current reviewer decisions disagree.
- `adjudicated`: an independent third party has recorded a resolution for the conflict.

The queue is derived from the existing append-only reviewer decision and consensus records; it does
not create a second adjudication ledger. A later reviewer decision makes an older adjudication stale
and returns the record to its current consensus or conflict state. Reviewer names remain
self-entered metadata and do not establish identity or independent access. The queue is an
operational aid, not an automated eligibility decision, scientific quality assessment, or PRISMA
certification.


## Dataset cards and source/license review

Each registered dataset can be rendered as a local Markdown dataset card containing the manifest's
description, classification, data origin, source reference, license identifier and reuse terms,
access basis, permitted/prohibited uses, SHA-256, byte size and latest review status.

Public datasets begin in `pending` review state. A reviewer must record three explicit checks:
source/provenance verified, license/reuse terms verified, and proposed use within the permitted
scope. Source and license evidence references, reviewer identity and rationale are required.
Every review is append-only and emits an audit-chain event. A failed or incomplete review is
recorded as `blocked`; a later complete review can supersede it.

The workflow runner refuses to execute public datasets unless the latest source/license review is
`approved`. Synthetic datasets generated locally are marked `not_required` by default. This
distinction does not certify that a dataset labelled synthetic is actually synthetic.

Reviewer names and evidence references are self-entered metadata. Axiom does not authenticate the
reviewer, independently fetch or validate evidence, interpret license law, verify consent, or
determine whether a proposed use is lawful. Approval is an internal governance record, not legal
advice or external authorization.
