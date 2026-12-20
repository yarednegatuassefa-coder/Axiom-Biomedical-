# Automated test-failure triage

Axiom's CI test job produces a JUnit report and a machine-readable capability triage report at `build/test-triage.json`.

## What it does

1. Reads pytest JUnit XML, including failures and errors.
2. Maps failed test files to the capability test-file mappings declared in `src/axiom/maturity.py`.
3. Reports affected capabilities, failed test names, failure messages and a bounded traceback excerpt.
4. Separately lists failures that cannot be mapped to a declared capability.
5. Publishes the report in the `axiom-test-evidence` CI artifact and the GitHub Actions step summary.

## Classification boundary

A failed test is a **regression signal requiring triage**, not automatically a confirmed defect. A failure may be caused by a code regression, a flaky test, an environment problem, a broken fixture or a test expectation that needs review. A human must reproduce and classify it before a confirmed-defect issue is opened.

The report is generated even when pytest fails or does not produce a JUnit file. Missing evidence is represented explicitly; it is never silently reported as zero failures.

## Run locally

```powershell
python -m pip install -e ".[dev]"
pytest --junitxml=build/pytest-report.xml
python scripts/summarize_test_evidence.py --junit build/pytest-report.xml --output build/test-triage.json
```

The command writes JSON to the requested output path and prints a compact summary. The script does not mutate the engineering issue register, assign owners, or close issues automatically.
