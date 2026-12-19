# ADR 0001: Local-first research foundation

- **Status:** Accepted for initial scaffold
- **Date:** 2026-12-19

## Context
Axiom has not yet selected its first scientific programme, secured datasets, or established institutional partnerships. Building a cloud platform or multi-tenant data system now would add cost and risk without validated demand.

## Decision
Start with a local Python package, synthetic-only examples, version-controlled specifications, deterministic tests and CI. Keep the architecture modular so later programmes can add domain-specific packages.

## Consequences
Low operating cost, easy reproducibility, no patient-data exposure in the starter repository, and minimal vendor lock-in. There is no multi-user collaboration or scalable compute yet, and the starter validator is not a complete data-governance control.
