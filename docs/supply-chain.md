# Python dependency lock and SBOM

## Supported locked environment

`requirements-dev.lock` pins the runtime, development and transitive Python packages used by the Python 3.12 development/CI environment. The package build backend is separately pinned in `pyproject.toml`:

- `setuptools==80.9.0`
- `wheel==0.45.1`

Install the locked environment:

```bash
python -m pip install -r requirements-dev.lock
python -m pip install --no-deps --no-build-isolation -e .
python -m pip check
python scripts/validate_dependency_lock.py
```

The lock validator checks exact `==` pins, duplicate normalized names and coverage of every direct dependency declared in `pyproject.toml`. It does not verify package hashes or resolve platform-specific binary provenance.

## SBOM

CI installs the pinned CycloneDX generator `cyclonedx-bom==9.0.2` and creates a reproducible CycloneDX 1.7 JSON SBOM from the locked requirements:

```bash
cyclonedx-py requirements requirements-dev.lock \
  --pyproject pyproject.toml \
  --spec-version 1.7 \
  --output-reproducible \
  --output-file build/axiom.cdx.json
python scripts/validate_sbom.py --file build/axiom.cdx.json
```

The SBOM and validation report are retained as the `axiom-supply-chain` GitHub Actions artifact. The validator checks the CycloneDX format/version and that components have names and versions. It does not prove license correctness, source authenticity, absence of vulnerabilities or complete inventory of OS packages and external bioinformatics executables.

## Updating dependencies

1. Review the intended version changes and compatibility requirements.
2. Update all direct and transitive exact pins in `requirements-dev.lock`.
3. Update the pinned build backend separately in `pyproject.toml` only when required.
4. Run the lock validator, `pip check`, Ruff, tests and the full CI workflow.
5. Regenerate and review the CycloneDX SBOM artifact.
6. Record any unsupported platform or package constraints in the issue register.

Do not silently replace the lock with an unpinned `pip freeze` from an arbitrary developer machine. This lock currently targets Python 3.12 and is not a universal cross-platform binary lock.
