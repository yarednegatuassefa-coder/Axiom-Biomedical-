# Release-readiness evidence gate

The CI release-readiness job aggregates test, lint, differential-benchmark, cross-platform, reproducible-wheel-build, exact dependency-lock and CycloneDX SBOM evidence plus the engineering-issue register. Its reproducible-build check builds the wheel twice from the same checkout and installed build environment with a fixed `SOURCE_DATE_EPOCH`, then compares SHA-256 hashes. Its output is `build/release-readiness.json` and the downloadable `axiom-release-readiness` artifact.

## Decisions

- `candidate_for_human_release_approval`: required engineering evidence is present and passes, and no unresolved P0/P1 confirmed software defect is recorded. A human must still review and authorize any release.
- `not_ready`: required evidence is missing or a required job did not complete successfully.
- `blocked`: evidence reports a failed check, invalid register or unresolved P0/P1 confirmed software defect.

Only issues explicitly classified as `confirmed_defect` at P0/P1 block this engineering gate while open, in progress or blocked. Scientific-validation gaps, format/coverage gaps and diagnostic-only benchmark discrepancies remain visible in the issue register but are not silently relabelled as software defects. A separate scientific or product release policy may impose stricter requirements.

## Required evidence

- All required GitHub Actions jobs conclude successfully, including the Windows/macOS cross-platform smoke matrix.
- The cross-platform matrix runs the full test suite, Ruff and installed CLI/synthetic-workflow checks on both operating systems.
- Two clean wheel builds from the same checkout and installed build environment produce identical SHA-256 hashes.
- The pinned requirements lock installs without dependency conflicts, validates against direct project dependencies, and produces a structurally valid CycloneDX 1.7 SBOM.
- A non-empty JUnit-derived test report is present, with zero failures and errors.
- Ruff JSON report is present and contains no findings.
- VCF and alignment benchmark summaries are present, have no failed reports and zero failed acceptance comparisons. Diagnostic-only mismatches remain reported but do not become acceptance failures.
- The engineering issue register validates against its code-level rules.

## Limits

This is an engineering CI evidence gate, not scientific or biological validation, clinical validation, regulatory clearance, security certification or production readiness. Its cross-platform evidence is limited to the tested Windows/macOS GitHub-hosted runners, Python 3.12, the current test suite, Ruff and the listed synthetic CLI workflows; it is not exhaustive platform or environment coverage. The reproducibility check covers two builds in one environment only; it does not establish bit-for-bit reproducibility across operating systems or independently resolved dependency environments. The SBOM is a Python dependency inventory derived from the pinned requirements lock; it does not inventory operating-system packages, external bioinformatics executables or prove the declared licenses are correct. The gate never creates tags/releases, publishes packages or deploys software. It never asserts that no defects exist merely because none are recorded. A candidate decision is not release approval.
