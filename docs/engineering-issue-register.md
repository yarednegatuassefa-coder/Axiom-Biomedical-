# Engineering issue register

Axiom tracks confirmed software defects separately from known engineering gaps and benchmark discrepancies. The register is `quality/engineering-issues.json`; its structure is described by `schemas/engineering-issue-register.schema.json` and checked in CI by `scripts/validate_issue_register.py`.

## Issue kinds

- `confirmed_defect`: a reproducible incorrect or unsafe software behaviour.
- `benchmark_discrepancy`: a difference between tools or expected outputs that requires interpretation; it is not automatically an Axiom defect.
- `scientific_validation_gap`: independent biological or scientific evidence is missing.
- `coverage_gap`: tests or fixtures do not yet cover a declared behaviour.
- `format_conformance_gap`: conformance to a file or data specification is incomplete.
- `feature_gap`: a capability is not implemented.
- `platform_validation_gap`: a platform or release property has not been verified.

## Priority

- **P0:** release-blocking safety, integrity or data-loss issue.
- **P1:** high-impact correctness, scientific-validity or security gap.
- **P2:** material capability or coverage gap.
- **P3:** lower-impact improvement.

## Status

`open`, `in_progress`, `blocked`, `resolved`, or `accepted_risk`.

## Required evidence

Every issue requires a stable ID, description, source evidence and testable acceptance criteria. A benchmark discrepancy must identify whether the comparison is an acceptance gate or diagnostic-only. Closing a confirmed defect requires a regression test or an explicit explanation of why a test is not feasible.

## Current register interpretation

The register currently contains five open engineering gaps and one resolved diagnostic benchmark discrepancy. The VT haploid PL difference was triaged against VCF v4.5 Number=G ploidy-specific cardinality; it is not recorded as an Axiom defect. It contains **zero confirmed software defects**. This does not mean Axiom is defect-free; it means no confirmed software defect has been entered in this initial register. New findings must be triaged and classified rather than automatically labelled defects.
