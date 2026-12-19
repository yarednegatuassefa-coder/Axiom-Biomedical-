# Axiom AMR Atlas — protocol v0.1

**Protocol ID:** AX-AMR-001-PROT  
**Status:** Draft for scientific-lead review; not registered or approved.  
**Review date:** 2026-12-19  
**Programme:** Ethiopia human-health AMR evidence map.

## 1. Background and rationale

Ethiopia launched its Fourth National Action Plan for AMR Prevention and Containment (NAP 4.0, 2026–2030) in December 2025. The plan is One Health-oriented and includes surveillance and research, laboratory capacity, antimicrobial stewardship, infection prevention and control, awareness, and governance/coordination. WHO reported 26 human-health AMR sentinel sites and stewardship programmes in 328 health facilities as achievements under the preceding plan, while identifying continuing diagnostic and workforce constraints.

Axiom's initial contribution is deliberately narrower: a reproducible map of published and openly accessible human-health AMR evidence. It will complement national surveillance and policy activity, not duplicate it or claim access to non-public surveillance data. See `docs/reference-sources.md`.

## 2. Objective

Map published and openly accessible evidence on antimicrobial resistance among bacterial isolates from human-health settings in Ethiopia, describing the distribution, methods, reporting quality and gaps in the evidence base.

## 3. Eligibility criteria (draft)

### Include
- Studies conducted in Ethiopia.
- Human clinical or public-health settings.
- Bacterial isolates with antimicrobial susceptibility or resistance results.
- Observational studies, surveillance reports, laboratory-based studies and eligible systematic reviews (reviews may be used for citation discovery but not double-counted as primary studies).
- Peer-reviewed publications and eligible institutional reports with sufficient methods and source traceability.
- English-language records initially; language expansion requires reviewer capacity and an explicit amendment.

### Exclude
- Animal, food, plant and environmental samples in this first phase.
- Studies outside Ethiopia unless they contain a separable Ethiopian dataset.
- Studies reporting antimicrobial use only without resistance data.
- Opinion pieces, editorials and records without extractable methods/results.
- Case reports unless the scientific lead explicitly justifies a separate descriptive stratum.
- Records with unclear provenance or reuse conditions when the intended use is not permitted.

## 4. Information sources

Proposed sources:
- PubMed/MEDLINE
- Europe PMC
- Crossref (discovery and metadata, not a substitute for full-text eligibility review)
- WHO publications and GLASS public outputs where accessible
- Ethiopian institutional repositories and EPHI publications
- Citation chaining from included studies and relevant reviews

The exact draft database strings, search log fields and execution gates are in `SEARCH-STRATEGY-v0.1.md`. Searches are not yet executed as a formal review. The final protocol must record platform, exact query, date searched, filters, export format, record count and access limitations. Do not assume access to non-public GLASS or national sentinel-site datasets.

## 5. Screening

- Import all records with source database, search date and source identifier.
- Deduplicate using DOI, PMID, title normalization and manual adjudication.
- Pilot screening and refine decision rules before full screening.
- Two independent reviewers screen title/abstract and full text where feasible.
- Record one primary exclusion reason at full text.
- Preserve a PRISMA-style flow count and audit trail.
- Resolve disagreements by discussion or a third reviewer.

## 6. Data extraction fields

At minimum:
- Bibliographic identifier, title, authors, year, DOI/PMID and source.
- Study design, study period, region, facility type and setting.
- Population/sample frame and sampling approach.
- Specimen type, organism identification method and organism.
- Number of patients, specimens and isolates; preserve distinct denominators.
- AST method, interpretive standard and version (e.g. CLSI/EUCAST if reported).
- Antibiotic, tested denominator, susceptible/intermediate/resistant counts or reported percentages.
- Whether results are isolate-level or patient-level.
- Funding, conflicts of interest and limitations.
- Reviewer, extraction date, source page/table and uncertainty notes.

Do not calculate missing denominators or infer values from graphs without a pre-specified method and source verification.

## 7. Outcomes

Primary mapping outcomes:
- Number of eligible studies by publication year and study period.
- Geographic and facility distribution.
- Organism and specimen coverage.
- AST methods and breakpoint standards reported.
- Completeness of denominators and susceptibility reporting.

Secondary outcomes:
- Reported resistance proportions by organism-antibiotic pair, only with exact denominators and contextual metadata.
- Evidence gaps and methodological limitations.

## 8. Synthesis

Begin with descriptive evidence mapping and narrative synthesis. Do not pool a single national resistance estimate. Consider meta-analysis only for sufficiently comparable organism-antibiotic, specimen, population, setting, time and AST definitions. Pre-specify transformations, random-effects model, heterogeneity measures, subgroup/sensitivity analyses and small-study/publication-bias assessment with the scientific lead before quantitative synthesis.

## 9. Quality appraisal

The scientific lead will select appropriate appraisal tools based on included study designs and reporting. Do not apply a single generic quality score across fundamentally different designs. Report domain-level limitations and avoid treating a quality score as a correction for bias.

## 10. Ethics, data and publication

Obtain an institutional determination on whether ethics review is required for literature/public-record synthesis. Confirm copyright, database terms, licences and permitted redistribution. Store bibliographic metadata and extracted aggregate study results only as permitted. Do not collect patient-level data. Publish protocol deviations, conflicts, funding, limitations and reproducibility details.

## 11. Amendments and sign-off

Every protocol amendment must include date, rationale, affected methods and whether it occurred before or after screening/data extraction. Formal execution requires approval by the named scientific lead and documented independent review.
