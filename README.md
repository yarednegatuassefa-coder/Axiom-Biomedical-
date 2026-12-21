# Axiom Biomedical

**Working venture identity:** Axiom Biomedical Systems  
**Short name:** Axiom Biomedical  
**Status:** Independent venture concept and technical foundation in development. Not a registered legal entity.

Axiom builds trustworthy biomedical research infrastructure: reproducible data workflows, computational biology, statistical analysis, scientific machine learning, provenance, and evidence-led collaboration.

**Public project portal:** https://axiom-biomedical-portal.vercel.app/ (static information site; not the local research workbench and does not accept research data).

## Operating principles
1. Scientific validity is distinct from software correctness.
2. Every dataset and result must have traceable provenance.
3. Exploratory outputs are not validated scientific findings.
4. Use synthetic, de-identified, or explicitly authorized data only.
5. No clinical decision-support or medical-device claims without qualified regulatory assessment and authorization.
6. AI may assist analysis; it cannot certify scientific validity or replace independent review.

## Current technical foundation
Axiom includes a local-first research workbench with a SQLite metadata registry, dataset checksums, an allowlisted workflow runner, CSV profiling, JSON artifacts, provenance records and audit events. The genomics foundation includes streaming plain/gzip FASTA, FASTQ and VCF parsing; IUPAC sequence validation; Phred+33 quality decoding; descriptive sequence QC; paired-end FASTQ integrity checks; deterministic Needleman–Wunsch global and Smith–Waterman local alignment with linear or affine gap costs; structural VCF validation; reference FASTA indexing; assembly provenance registration; indexed VCF REF-allele checks, reference-aware per-allele minimal representation/left-alignment reports, and an assembly-bound annotation resource registry.

## Quick start

The exact-pinned development lock targets **Python 3.12**.

```bash
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements-dev.lock
python -m pip install --no-deps --no-build-isolation -e .
python -m pip check
pytest
```

## Engineering assurance

The current verified CI run covers **291 tests** on Linux, Windows and macOS (Python 3.12), Ruff, synthetic VCF/alignment differential benchmarks, two-build wheel reproducibility, the exact-pinned Python dependency lock and a CycloneDX 1.7 SBOM. The release-readiness gate returned `candidate_for_human_release_approval`; this is an engineering evidence decision only, not a scientific or production release approval.

- [Verified CI and release-readiness evidence](https://github.com/yarednegatuassefa-coder/Axiom-Biomedical-/actions/runs/50746323814)
- [Engineering maturity register](docs/engineering-maturity-register.md)
- [Dependency lock and SBOM process](docs/supply-chain.md)
- [Reproducible build method and limits](docs/reproducible-build.md)

## Genomics CLI

```bash
axiom inspect-sequences --file examples/synthetic_sequences.fasta --format fasta
axiom inspect-sequences --file examples/synthetic_reads.fastq --format fastq
axiom inspect-paired-fastq --read1 examples/read1.fastq.gz --read2 examples/read2.fastq.gz
axiom align-sequences --query examples/synthetic_sequences.fasta --target examples/synthetic_reference.fasta --mode local
axiom inspect-vcf --file examples/synthetic_variants.vcf
axiom register-reference --fasta examples/synthetic_reference.fasta --metadata examples/synthetic_reference.metadata.json --registry build/references.json
axiom validate-vcf-reference --file examples/synthetic_reference_check.vcf --registry build/references.json --assembly SYNTHETIC-AXIOM-001
axiom normalize-vcf --file examples/synthetic_reference_check.vcf --registry build/references.json --assembly SYNTHETIC-AXIOM-001
axiom register-annotation-resource --file examples/synthetic_annotation.gff3 --metadata examples/synthetic_annotation.metadata.json --registry build/annotations.json --reference-registry build/references.json
axiom list-annotation-resources --registry build/annotations.json --reference-registry build/references.json
```

Reference indexing currently requires uncompressed FASTA with regular sequence line widths. It supports LF and CRLF and emits an FAI-compatible index. Registered assemblies are bound to FASTA SHA-256 checksums. VCF REF validation checks each record against the selected assembly; the v0.8 normalizer produces per-allele JSON reports but does not rewrite VCF genotype or INFO/FORMAT fields, annotate or interpret variants. The synthetic assembly is fabricated and must never be treated as a biological reference.

## Repository layout
- docs/: architecture, scientific governance, roadmap and technical guides.
- schemas/: versioned research metadata and sequence-QC contracts.
- src/axiom/: CLI, registry, workflow engine, synthetic pipeline and genomics primitives.
- tests/: deterministic tests using fabricated synthetic fixtures only.
- examples/: synthetic manifests, workflows, FASTA, FASTQ and VCF files.
- .github/workflows/: CI.

## Limitations
This is an early local workbench, not a hardened production biomedical platform, secure multi-user service, validated model, clinical system or proof of scientific validity. The included pairwise aligners are reference implementations for short sequences and testing. VCF validation is structural unless explicitly run against a registered reference assembly. Normalization is currently a per-allele JSON report, not a rewritten VCF; the annotation registry records provenance and checksums but does not parse or interpret annotation data. No clinical interpretation or treatment recommendations are provided. Public reuse terms must be independently checked. Never commit patient-level, identifiable, confidential or licensed research data.

## Browser research workbench (local)

Install the project in an activated virtual environment, then launch:

```powershell
python -m pip install -e ".[dev]"
axiom-workbench
```

Open **http://127.0.0.1:8765** in your browser. The service binds only to loopback; it is not a public website and is not exposed to the local network. Press Ctrl+C in the terminal to stop it.

The first browser release exposes three real engine workflows: FASTA/FASTQ sequence QC, structural VCF inspection, and first-record pairwise FASTA alignment. Reference registration, reference-aware VCF normalization, GFF3/GTF inspection, dataset registry and allowlisted workflow execution remain available through the CLI and are not falsely presented as browser-enabled.

Uploads are limited to 25 MiB per file, processed in temporary directories and removed after each run. The server accepts only fixed analysis operations and does not execute user-supplied shell commands. Do not upload identifiable, restricted, confidential or unauthorized data. The local interface is an early research tool, not a hardened multi-user service.

On Windows, you can also run `run-workbench.ps1` from PowerShell in the repository folder. It installs the local package and starts the loopback-only server. If PowerShell blocks the script under your local execution policy, run the documented commands manually in the same folder rather than weakening the machine-wide policy.

### Reference and annotation browser workflows

The local workbench can register an uncompressed FASTA reference up to the browser upload limit (25 MiB), record its assembly metadata and checksum, and retain a persistent local copy under `~/.axiom/workbench/reference-files` (Windows: the equivalent folder under your user profile). The registry is stored in `~/.axiom/workbench/references.json`.

Once registered, the browser can validate VCF REF alleles against the selected assembly and inspect GFF3/GTF structure and coordinates. Reference registration is an explicit persistent-storage action; ordinary analysis uploads remain temporary. For large assemblies, use the CLI registration command rather than the browser upload.


## Omics count-matrix QC

Axiom includes a first-pass RNA-seq-style count-matrix inspector for CSV matrices with unique
feature IDs and non-negative integer sample counts:

    axiom inspect-count-matrix --file counts.csv

The browser workbench exposes the same engine. It validates matrix shape and count semantics,
then reports sample library sizes, detected-feature counts, zero fractions, all-zero samples,
and top variable features. It does not normalize, batch-correct, run differential-expression
statistics, infer biological mechanisms, or establish sample quality. See
[docs/omics-matrix-qc.md](docs/omics-matrix-qc.md).


## Optional local scientific AI assistant

Axiom can use an Ollama instance running on the same computer to draft evidence-grounded
literature syntheses. It retrieves imported abstracts and reviewer-marked verified extractions,
then checks whether model-provided quotations occur in the cited local source record. It does
not call a hosted model API. Ollama and model weights must be installed separately. The output
is a human-review draft, not scientific validation or clinical advice. See
[docs/local-scientific-ai.md](docs/local-scientific-ai.md).


## Variant-to-feature overlap mapping

Axiom can map reference-validated VCF alleles to GFF3/GTF feature intervals (genes, transcripts,
exons, CDS and other features). This reports coordinate overlap only; it does not predict
functional consequences or clinical significance. See
[docs/variant-feature-overlap.md](docs/variant-feature-overlap.md).


## VCF cohort quality control

Axiom calculates descriptive genotype call rates, observed allele frequencies, diploid
heterozygosity, ploidy counts and transition/transversion metrics from sample-level VCF data.
It does not automatically filter data or make clinical interpretations. See
[docs/vcf-cohort-qc.md](docs/vcf-cohort-qc.md).


Dataset manifests and workflow definitions are checked against packaged Draft 2020-12 JSON Schemas at runtime. The validator checks date and timezone-aware date-time formats, rejects unknown fields, and retains separate Axiom policy checks for data classification and safe workflow execution.


## Omics study design validation

Axiom validates sample metadata alignment and checks the structural rank of a categorical
count-matrix design before modelling. It does not fit statistical models or calculate
inferential results. See [docs/omics-study-design.md](docs/omics-study-design.md).


## Effect-size meta-analysis

Axiom computes inverse-variance fixed-effect and DerSimonian-Laird random-effects pooled
estimates from comparable study-level effects and standard errors. This is not a substitute
for protocol-driven evidence appraisal. See
[docs/effect-size-meta-analysis.md](docs/effect-size-meta-analysis.md).

## Scientific validation evidence

A controlled evidence register tracks candidate reference fixtures, source/version and reuse permissions, SHA-256 checksums, expected outputs, independent reviewer attestations and discrepancy adjudication. It is intentionally empty until genuine evidence is reviewed. Validate it with:

```bash
python scripts/validate_scientific_validation.py quality/scientific-validation-register.json --repo-root .
```

The validator verifies declared provenance and file integrity; it does not prove biological correctness, reviewer identity, clinical validity or regulatory suitability. See [docs/scientific-validation-evidence.md](docs/scientific-validation-evidence.md).
