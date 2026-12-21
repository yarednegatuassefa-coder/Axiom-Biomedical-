# Engineering maturity register

## Purpose

The local workbench exposes `GET /api/maturity` and renders the response in the Engineering Maturity Register. The register is an evidence index, not a percentage-complete score or a certification.

## Evidence dimensions

Each capability record has four independent dimensions:

- **Implementation:** the repository's declared implementation state. This is a maintained engineering assertion, not an automated code-quality judgment.
- **Test mapping:** whether the named test files exist in the source checkout. A mapped file does not prove that a test ran or passed.
- **Benchmark evidence:** the class of software evidence currently associated with the capability (for example, synthetic regression or differential comparison).
- **Scientific validation:** whether independent scientific validation has been recorded. The current register intentionally does not claim independent validation for computational capabilities.

Each record also carries a boundary statement describing what the capability does not establish. The public information portal has its own capability record and regression checks for its Vercel header configuration and external script boundary. Dependency-lock validation and CycloneDX SBOM generation are tracked as a separate release-engineering capability.

## Runtime behaviour

The API checks the existence of mapped test files relative to the installed source checkout. It also parses each mapped test module with Python's AST and exposes individual `test_*` function names, source line numbers, per-file counts and per-capability totals. This is test discovery and traceability, not runtime coverage measurement; dynamic parametrization and tests generated at runtime are not counted as separate cases. It deliberately reports runtime test results as `not_available_at_runtime`; CI results remain in GitHub Actions and its retained artifacts. It does not scrape GitHub or infer CI status from the existence of a test file.

The summary counts:
- registered capabilities;
- capabilities whose mapped test files are present;
- missing test mappings;
- capabilities explicitly marked independently validated.

## Evidence hierarchy

1. Source implementation and documented intended scope.
2. Focused unit and integration tests.
3. Reproducible synthetic fixtures and regression tests.
4. Differential benchmarks against pinned independent software.
5. Independently reviewed biological/reference fixtures.
6. Independent scientific review and external replication.
7. Prospective institutional validation, where relevant and authorized.

Evidence at one level does not automatically establish the next. Passing software tests is not proof of biological validity. Differential agreement on synthetic data is not clinical validation.

## Updating the register

When a capability changes:
1. Update its record in `src/axiom/maturity.py`.
2. Add or update focused tests and benchmark evidence.
3. Keep the boundary statement accurate.
4. Do not mark scientific validation complete without documented independent review and a traceable evidence record.
5. Confirm CI results in GitHub Actions before describing the change as passing.

## Current limitations

- Implementation states are maintained declarations, not inferred from static analysis.
- Test mappings are file-level and do not yet identify individual test functions or measured coverage.
- Runtime test outcomes are not connected to the local dashboard.
- Benchmark evidence labels do not contain benchmark result metrics. Differential benchmark jobs now upload normalized JSON summaries with acceptance-comparison counts, diagnostic-only mismatches, mismatch-record counts, tool versions and fixture scope. Artifact names are recorded against the relevant capabilities; the dashboard does not claim to have fetched or verified the contents of those artifacts.
- No capability is currently marked independently scientifically validated.
- Windows and macOS CI now exercise the complete current test suite and synthetic CLI workflow on Python 3.12; this is limited cross-platform evidence, not exhaustive platform compatibility.
- No clinical intended use is claimed or enabled by this register.
