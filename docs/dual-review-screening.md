# Dual-review literature screening and adjudication

Axiom's local literature workspace supports independent title/abstract and full-text screening.
Each decision is appended with the reviewer identity, stage, decision, reason and timestamp.
The work queue uses the latest decision by each distinct reviewer for a reference at the selected
stage.

## Queue states

- `pending`: no reviewer decision exists.
- `awaiting_second_review`: only one distinct reviewer has submitted a decision.
- `consensus_include`, `consensus_exclude`, or `consensus_maybe`: at least two distinct
  reviewers agree on their latest decision.
- `conflict`: the latest decisions from two or more reviewers disagree.
- `adjudicated`: an independent adjudicator has recorded a resolution for the conflict.

A reviewer submitting a second decision does not count as a second reviewer. The queue keeps the
latest decision from each reviewer, while the underlying decision history remains append-only.

## Adjudication

Adjudication is accepted only when at least two distinct reviewers have current, conflicting
decisions. The adjudicator must not be one of those reviewers. A non-empty rationale is required.
Adjudications are appended to a separate table; prior reviewer decisions are retained.

The adjudication record is an operational audit trail, not an electronic signature, proof of
reviewer identity, blinded screening system, or access-control boundary. The current workbench
is single-user/local-first; reviewer names are self-entered metadata. It does not enforce
independent access or prevent one person from entering multiple names. A formal systematic
review still requires a protocol, qualified reviewers, full-text access, documented eligibility
criteria and human verification.

## Scope

This module tracks screening state and disagreement resolution. It does not automatically
classify studies, determine eligibility, assess risk of bias, grade certainty, or produce a
PRISMA-compliant flow diagram. A consensus decision is not a scientific quality judgment.
