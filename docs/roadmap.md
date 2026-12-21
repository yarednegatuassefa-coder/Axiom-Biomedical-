# Implementation roadmap

## Stage 0 — foundation
- [x] Establish working venture identity and boundaries.
- [x] Define research-infrastructure architecture.
- [x] Define scientific governance and data lifecycle.
- [x] Create a manifest validator and synthetic fixture.
- [ ] Establish repository access controls and owner-approved legal/IP terms.

## Stage 1 — local research workbench
- [x] Dataset manifest schema and structural validation.
- [x] Deterministic synthetic end-to-end pipeline.
- [x] Output checksums and run provenance record.
- [x] Local SQLite metadata registry for datasets and workflow runs.
- [x] Dataset registration with source hashing and duplicate-ID protection.
- [x] Allowlisted workflow definition validation; arbitrary code execution is not supported.
- [x] CSV structural profiling operation with missing-value summaries.
- [x] Input integrity verification before workflow execution.
- [x] JSON output artifacts, provenance records and audit events.
- [x] Browser API exposes local dataset registration, registry listing, allowlisted workflow validation/execution and completed-run history.\n- [x] Draft 2020-12 JSON Schema validation wired into manifest and allowlisted workflow runtime checks.
- [x] Dataset cards with provenance, license and use-scope metadata; append-only source/license review and public-data workflow gate.
- [x] Workflow failures are persisted with failed-step status, failure details, checksummed provenance and registry status.
- [ ] Structured operational logs and robust recovery semantics beyond interrupted-run detection.
- [x] Windows/macOS integration verification: all 283 tests, Ruff and installed CLI/synthetic workflow pass on both operating systems under Python 3.12.
- [x] Two clean wheel builds in isolated environments with pinned build-backend dependencies, fixed SOURCE_DATE_EPOCH and identical SHA-256 hashes enforced in CI.
- [x] Exact-pinned Python 3.12 runtime/development/transitive dependency lock, build-backend pins and CycloneDX 1.7 SBOM; release gate checks the SBOM component inventory against the lock.
- [ ] Add artifact hashes, cross-environment wheel/sdist reproducibility, and OS/external bioinformatics executable inventory.
- [x] Capability-level engineering maturity register with test-file and individual test-function mappings, benchmark-evidence classes and explicit scientific-validation boundaries.
- [x] Automated test-function discovery and per-capability test counts from Python AST.
- [x] CI benchmark summaries with acceptance-versus-diagnostic comparison metrics and retained JSON artifacts.
- [x] Triaged the VT 0.5772 haploid FORMAT/PL diagnostic against VCF v4.5 Number=G ploidy-specific cardinality; retained as a diagnostic-only interoperability difference, not an Axiom defect.
- [x] Evidence-based engineering issue register with issue classification, priority, acceptance criteria and CI validation.
- [x] CI JUnit failure triage mapped to affected Axiom capabilities, with unmapped failures and explicit human-review classification.
- [x] CI release-readiness gate aggregates test, lint, differential benchmarks, Windows/macOS smoke, reproducible-wheel, dependency-lock, SBOM and issue-register evidence; candidate status still requires human release approval.
- [x] Scientific validation evidence register, source-permission declarations, SHA-256 fixture/expected-output integrity checks, independent reviewer attestations and discrepancy adjudication controls; register intentionally empty pending real evidence.
- [x] Curated biological-validation candidate-source inventory with source-specific permission caveats, proposed scope, provenance requirements and acceptance workflow; no candidate promoted to evidence.
- [x] Bounded NCBI EFetch retrieval for explicit accession.version intervals with response validation and checksummed provenance; item-level reuse review remains pending.
- [x] Select an annotated *E. coli* rrsB 16S rRNA interval (NC_000913.3:4166659–4168200) as a bounded candidate input; repeated-locus limitations documented.
- [x] Alignment differential harness binds optional source manifests to exact FASTA bytes by SHA-256; independent expected-output and human-review gates remain separate.

## Stage 2 — Axiom genomics computing foundation
- [x] Streaming multiline FASTA parser.
- [x] Streaming wrapped FASTQ parser with Phred+33 validation.
- [x] DNA/RNA IUPAC alphabet validation.
- [x] Per-record and collection-level sequence QC.
- [x] GC, ambiguity, gap, N and base-quality summaries.
- [x] Duplicate sequence identifier detection.
- [x] Needleman–Wunsch global alignment and Smith–Waterman local alignment reference implementations.
- [x] Deterministic traceback, alignment coordinates, identity/gap summaries and DP cell budget.
- [x] Add deterministic Gotoh-style affine-gap global and local scoring with explicit gap-open/extension convention and bounded traceback.
- [x] Synthetic FASTA/FASTQ fixtures and regression tests.
- [x] Gzip-aware sequential FASTA/FASTQ streaming (including concatenated BGZF blocks; no virtual-offset random access).
- [x] Paired-end FASTQ synchronization and mate-header integrity validation.
- [x] Short-sequence global/local alignment reference algorithms with synthetic regression fixtures.
- [x] Differentially benchmark linear and affine global/local scores against Biopython 1.85 over exhaustive short synthetic sequences (15,376 comparisons; zero mismatches).\n- [ ] Retrieve a rights-reviewed biological reference interval and independent query/read dataset; validate alignment against an independently defined truth resource and qualified reviewer.

- [x] Reference FASTA indexing for regular-line uncompressed assemblies, including LF/CRLF support.
- [x] Assembly metadata registry with source, license, retrieval timestamp and FASTA SHA-256.
- [x] Per-assembly FAI-compatible index with integrity checksum and indexed sequence fetch.
- [x] VCF REF-allele validation against registered assemblies.
- [x] Assembly-bound annotation resource registry with source/license metadata, immutable IDs and checksum verification.
- [x] Streaming gzip/concatenated-BGZF-member reference ingestion into a checksummed local decompressed cache with `.fai` indexing and source/cache provenance.
- [ ] Remote URL reference registration, BGZF virtual-offset random access and alternate contig mapping.
- [x] Conservative GFF3/GTF structural and coordinate inspection bound to a registered reference assembly.
- [x] GFF3 discontinuous features represented by repeated IDs, with segment consistency, Parent-set checks and segment counts.
- [x] GFF3 feature intervals validated against declared `##sequence-region` bounds.
- [ ] Broader GFF3/GTF conformance, ontology validation, transcript integrity and production-scale memory benchmarking.
- [x] Bounded VCF 4.x parsing and structural validation for headers, INFO/FORMAT, FILTER, sample fields and genotype allele indexes.
- [x] Synthetic VCF fixtures, regression tests and inspect-vcf CLI.
- [x] Reference-aware VCF REF-allele validation against registered FASTA assemblies.
- [x] Reference-aware minimal sequence-allele representation and repeat left-alignment reports; preserve original VCF records and provenance.
- [x] Conservative normalized VCF emission with GT and INFO/FORMAT A/R/G projection, provenance sidecar and fail-closed handling for unsupported cardinalities.
- [x] Synthetic triploid FORMAT/PL Number=G projection regression test using VCF v4.5 genotype ordering; external triploid caller-oracle coverage remains open because pinned bcftools 1.21 rejects the fixture's ten-value PL field.
- [x] Add pinned bcftools 1.21 / vt 0.57721 differential benchmark harness and synthetic CI fixture (tuple-level comparison only).
- [x] Synthetic differential comparison of GT, INFO Number=A/R and FORMAT AD/PL semantics against bcftools 1.21; VT differences retained as diagnostic output.
- [ ] Validate against independently reviewed biological fixtures and broaden caller/ploidy/edge-case coverage.
- [ ] Variant annotation resource registry and consequence interpretation.
- [ ] Independent scientific review of algorithm definitions and outputs.

## Stage 3 — Axiom AMR Atlas: evidence-mapping pilot
- [x] Select provisional programme: human-health AMR evidence mapping in Ethiopia.
- [x] Define a cautious research question and initial protocol draft.
- [x] Align programme context with Ethiopia's Fourth National Action Plan (2026–2030).
- [x] Draft PubMed/MEDLINE and Europe PMC search strategies.
- [x] Create search, screening and study-level extraction templates.
- [x] Prepare scientific collaboration brief and scientific-lead role specification.
- [x] Conduct desk research and document a preliminary Ethiopia AMR scientific-candidate shortlist.
- [ ] Recruit qualified AMR/microbiology scientific lead and independent reviewer.
- [ ] Finalize protocol and search syntax with scientific/information specialists.
- [ ] Confirm institutional ethics/review determination and source reuse conditions.
- [ ] Freeze and timestamp approved protocol before formal searches.
- [ ] Run reproducible literature searches and deduplicate records.
- [ ] Screen studies in duplicate; record exclusions and reasons.
- [ ] Extract study methods, organisms, specimens, locations, years and reported susceptibility results.
- [ ] Assess study quality and reporting limitations using suitable tools.
- [ ] Publish an evidence map and reproducibility package; meta-analysis only if comparability supports it.

## Stage 4 — governed institutional collaboration
- [ ] Identify institutions and research groups for consultation; no partnership is implied.
- [ ] Data-use agreements, ethics review and institutional approvals where required.
- [ ] Role-based access, audit logs, controlled storage and backups before any non-public dataset.
- [ ] Authorship, IP, publication and commercialisation agreements.

## Stage 5 — advanced computational research
Only after validated scientific requirements and qualified collaborators: curated isolate datasets, genomic analyses, resistance-genotype/phenotype comparisons and prospective surveillance support. Clinical use remains out of scope absent separate clinical and regulatory authorization.

## Stage 6 — productisation
Only after repeatable research demand is demonstrated: multi-project collaboration, APIs, user interface, model registry, managed compute and commercial service packaging.

Do not advance a stage because the software exists. Advance only when scientific, legal, security, staffing and funding prerequisites are satisfied.
