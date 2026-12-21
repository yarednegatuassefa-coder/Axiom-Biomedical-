# Reproducible wheel build check

Axiom pins its Python wheel build backend in `pyproject.toml`:

- `setuptools==80.9.0`
- `wheel==0.45.1`

The CI job `reproducible-build` builds the wheel twice from the same checked-out source tree, using two fresh PEP 517 isolated build environments. It sets `SOURCE_DATE_EPOCH=1704067200`, disables pip's wheel cache and compares the resulting wheel SHA-256 hashes.

Run locally:

```bash
python scripts/verify_reproducible_wheel.py
```

The report records both hashes, the artifact name, pip version, fixed timestamp and pinned build-backend requirements. CI retains the report as the `axiom-reproducible-build` artifact. A mismatch or failed build must fail the job; the shell pipeline uses `pipefail` so `tee` cannot mask a failed verifier.

## Interpretation boundary

A passing result establishes that two clean builds from the same checkout and same pinned build backend produced byte-identical wheels in that CI environment. It does **not** establish bit-for-bit reproducibility across operating systems, Python versions, machines or independently resolved runtime dependencies.

The complete runtime/development dependency lock and a CycloneDX/SPDX software bill of materials remain outstanding. The pinned build backend is not a substitute for those deliverables.
