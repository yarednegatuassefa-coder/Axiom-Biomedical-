# Axiom AMR Atlas — protocol v0.1

**Protocol ID:** AX-AMR-001-PROT  
**Status:** Draft for scientific-lead review; not registered or approved.  
**Review date:** 2026-12-19  
**Programme:** Ethiopia human-health AMR evidence map.

## 1. Background and rationale

Antimicrobial resistance is a public-health and health-system challenge. Ethiopia has developed national AMR surveillance and One Health policy activity, but available reports identify continuing needs around surveillance capacity, data use, laboratory information systems and coordination. Axiom's first contribution will be a reproducible map of published evidence, not a parallel national surveillance system.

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
- NCBI Pathogen Detection only for eligible public isolate records with documented metadata and terms

The final protocol must record platform, exact query, date searched, filters, export format, record count and any access limitations. Do not assume access to non-public GLASS or national sentinel-site datasets.

## 5. Search concepts

Combine Ethiopia geography terms with antimicrobial resistance/susceptibility terms and bacterial organism concepts. The final search strings must be adapted to each database syntax and reviewed by an information specialist or qualified reviewer.

Example PubMed concept draft:

```text
(Ethiopia[Title/Abstract] OR Ethiopia[Affiliation])
AND
("Drug Resistance, Bacterial"[Mesh] OR antimicrobial resistance[Title/Abstract]
 OR antibiotic resistance[Title/Abstract] OR antimicrobial susceptibility[Title/Abstract]
 OR antibiotic susceptibility[Title/Abstract])
```

This is a starting query, not a validated exhaustive search. Search sensitivity must be tested against known relevant studies.

## 6. Screening

- Import all records with source database, search date and source identifier.
- Deduplicate using DOI, PMID, title normalization and manual adjudication.
- Pilot screening and refine decision rules before full screening.
- Two independent reviewers screen title/abstract and full text where feasible.
- Record one primary exclusion reason at full text.
- Preserve a PRISMA-style flow count and audit trail.
- Resolve disagreements by discussion or a third reviewer.

## 7. Data extraction fields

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

## 8. Outcomes

Primary mapping outcomes:
- Number of eligible studies by publication year and study period.
- Geographic and facility distribution.
- Organism and specimen coverage.
- AST methods and breakpoint standards reported.
- Completeness of denominators and susceptibility reporting.

Secondary outcomes:
- Reported resistance proportions by organism-antibiotic pair, only with exact denominators and contextual metadata.
- Evidence gaps and methodological limitations.

## 9. Synthesis

Begin with descriptive evidence mapping and narrative synthesis. Do not pool a single national resistance estimate. Consider meta-analysis only for sufficiently comparable organism-antibiotic, specimen, population, setting, time and AST definitions. Pre-specify transformations, random-effects model, heterogeneity measures, subgroup/sensitivity analyses and small-study/publication-bias assessment with the scientific lead before quantitative synthesis.

## 10. Quality appraisal

The scientific lead will select appropriate appraisal tools based on included study designs and reporting. Do not apply a single generic quality score across fundamentally different designs. Report domain-level limitations and avoid treating a quality score as a correction for bias.

## 11. Ethics, data and publication

Obtain an institutional determination on whether ethics review is required for literature/public-record synthesis. Confirm copyright, database terms, licences and permitted redistribution. Store bibliographic metadata and extracted aggregate study results only as permitted. Do not collect patient-level data. Publish protocol deviations, conflicts, funding, limitations and reproducibility details.

## 12. Amendments and sign-off

Every protocol amendment must include date, rationale, affected methods and whether it occurred before or after screening/data extraction. Formal execution requires approval by the named scientific lead and documented independent review.
