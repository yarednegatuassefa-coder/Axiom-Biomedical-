# Scientific validation evidence register

## Purpose

The register at `quality/scientific-validation-register.json` is the controlled index for candidate reference fixtures and their review history. It is deliberately initialized empty. No biological fixture, independent reviewer, or validation result is claimed by creating this infrastructure.

## Fixture lifecycle

1. **planned** — candidate source and intended biological scope identified; no fixture file is accepted yet.
2. **prepared** — permitted fixture and expected-output files are stored, hashed and linked to source/version/terms.
3. **under_review** — a qualified reviewer has been asked to assess the fixture and expected outputs.
4. **accepted** — source reuse permission is approved; fixture and expected-output hashes match; an independent reviewer attests to qualifications, affiliation, independence, conflict statement and accepted decision; all discrepancies are resolved or explicitly accepted as expected differences.
5. **rejected** — fixture or expected-output evidence is unsuitable; retain the rationale and do not use it as an accepted validation case.

## Evidence record

Each entry records capability, biological scope, source reference and version, retrieval timestamp, data classification, license/permission decision, fixture and expected-output paths and SHA-256 hashes, method used to derive expected output, limitations, reviewer attestation and discrepancy decisions.

A checksum proves byte identity relative to the recorded digest; it does not prove source authenticity, license compliance, scientific correctness or reviewer identity. Reviewer attestations are recorded claims and require external verification by the project owner.

## Data boundary

Do not commit patient-level, identifiable, de-identified participant, restricted, confidential or otherwise unauthorized research data. This repository gate allows only synthetic or explicitly public fixture files to be stored in-repository. Restricted datasets require a separately approved controlled environment and are not supported by this register's accepted-fixture workflow. Confirm public reuse rights before copying source data; publicly accessible does not automatically mean reusable.

## Discrepancy adjudication

Never silently overwrite expected outputs to make a test pass. Record each difference, the compared methods/versions, evidence reference, status and rationale. Distinguish an implementation defect, source-data issue, specification ambiguity, expected algorithmic difference and unresolved question. An unresolved discrepancy prevents fixture acceptance.

## What acceptance means

Accepted means that the declared fixture, expected output, provenance and independent-review attestation satisfy this register's mechanical policy. It is not independent proof by Axiom, not clinical validation, not a regulatory determination and not evidence that an algorithm is fit for patient care. The reviewer, source terms, scientific protocol and findings still require human scrutiny.

## Commands

```bash
python scripts/validate_scientific_validation.py quality/scientific-validation-register.json --repo-root .
pytest
```

The validator verifies schema, unique identifiers, safe repository-relative paths, file existence, SHA-256 integrity and accepted-state prerequisites. An empty register is valid but reports zero accepted fixtures.
