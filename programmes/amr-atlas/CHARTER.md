# Axiom AMR Atlas — programme charter

**Programme ID:** AX-AMR-001  
**Programme status:** Protocol development  
**Scientific domain:** Antimicrobial resistance (AMR)  
**Geographic scope:** Ethiopia  
**Initial sector:** Human health  
**Owner:** Axiom Biomedical Systems (working venture identity; not a registered legal entity)

## 1. Purpose

Build a transparent, reproducible evidence map of published and openly accessible evidence on antimicrobial resistance in bacterial isolates from human-health settings in Ethiopia. The programme will describe what has been studied, how it was measured, where published evidence is concentrated, and which findings are too heterogeneous or weakly reported for synthesis.

The programme is intended to demonstrate Axiom's ability to conduct reproducible biomedical evidence work. It is not a national surveillance authority and does not replace the work of Ethiopia's public-health institutions.

## 2. National context and strategic fit

Ethiopia launched its Fourth National Action Plan for AMR Prevention and Containment (NAP 4.0, 2026–2030) in December 2025. The plan uses a One Health approach and prioritizes surveillance and research, laboratory capacity, antimicrobial stewardship, infection prevention and control, awareness, and governance/coordination. WHO reported 26 human-health AMR sentinel sites and stewardship programmes in 328 health facilities as achievements under the preceding plan, while also identifying diagnostic-capacity and workforce constraints.

Axiom should complement this national architecture by producing a traceable evidence map and reusable research methods. It must not describe itself as filling a national surveillance function, claim access to national surveillance data, or duplicate a government-owned reporting platform. The programme will map published evidence and compare its documented coverage with public national priorities; it will not evaluate government performance without an approved evaluation design and appropriate expertise.

Reference sources and access dates are recorded in `docs/reference-sources.md`.

## 3. Research question

What does published and openly accessible evidence show about antimicrobial resistance in bacterial isolates from human-health settings in Ethiopia, and how do study setting, organism, specimen, period, laboratory methods and reporting quality vary?

## 4. Initial deliverables

1. A time-stamped, reproducible search strategy and search log.
2. Deduplicated bibliographic record set with stable identifiers.
3. Screening decisions and exclusion reasons.
4. Structured study-level extraction dataset.
5. Source-level evidence map by year, geography, setting, organism, specimen and AST method.
6. Methodological quality/reporting appraisal.
7. A narrative synthesis and, only where justified, organism/antibiotic-specific quantitative synthesis.
8. Reproducibility package: protocol version, code commit, environment, source manifest, extraction dictionary and analysis provenance.

## 5. Explicit non-goals

- Estimating one national AMR prevalence by pooling incomparable studies.
- Providing antibiotic prescribing or patient-care recommendations.
- Diagnosing infection or predicting individual patient outcomes.
- Processing patient-identifiable or restricted clinical data.
- Claiming genomic mechanisms unless directly supported by appropriate sequence and phenotype evidence.
- Claiming to represent all human, animal, food, plant or environmental AMR in Ethiopia.
- Replacing, rating or auditing the national AMR surveillance system.

## 6. Evidence sources

Potential sources include PubMed/MEDLINE, Europe PMC, Crossref, institutional repositories, WHO/GLASS public outputs and EPHI publications. Eligible public genomic records may be considered in a separately documented extension. The final search set, coverage and access conditions must be recorded. Search results and public records must be checked against their terms of use and source provenance.

No direct access to WHO GLASS submissions, EPHI sentinel-site, hospital or laboratory surveillance datasets is assumed. Any such access requires separate written authorization and governance review.

## 7. Methods and quality controls

- Protocol and eligibility criteria finalized before screening.
- Two independent reviewers for title/abstract and full-text screening where feasible; disagreements resolved by a documented process.
- Pilot extraction on a small subset before full extraction.
- Preserve source identifiers, exact denominators, organism nomenclature, specimen type, AST method, interpretive standard/version and study period.
- Distinguish isolate-level, patient-level and study-level denominators.
- Do not infer missing values. Record them as not reported or unclear.
- Assess study quality and reporting limitations using tools selected by the scientific lead.
- Quantitative pooling only when population, organism, specimen, methods, breakpoints, period and outcome definitions are sufficiently comparable; report heterogeneity and sensitivity analyses.
- Independent scientific review before public release.

## 8. Governance and ethics

The first phase is designed around published literature and eligible public records. Axiom must still obtain an institutional determination on whether ethics review or other approvals are required. Public availability does not automatically mean unrestricted reuse.

No identifiable, confidential, restricted or unpublished patient data may enter this project. De-identified data are not automatically unrestricted. No cross-border transfer or external sharing without documented rights and approvals.

## 9. Roles required

- Scientific lead: qualified clinical microbiologist, infectious-disease researcher or AMR epidemiologist.
- Evidence synthesis lead: systematic/scoping review methods.
- Data/engineering lead: reproducible extraction, validation and provenance tooling.
- Independent reviewer: methods and scientific integrity review.
- Institutional/ethics advisor: determines applicable approvals and data-use constraints.

Axiom must not imply these roles are filled until individuals have formally agreed.

## 10. Success criteria

- Search and screening are reproducible.
- Every included study has a traceable source and extraction record.
- Every extracted quantitative result has its denominator, organism, specimen, setting, period and AST interpretation context.
- Missingness and methodological heterogeneity are visible.
- No unsupported national prevalence or clinical claim is made.
- Independent review is documented.
- Outputs can be rebuilt from versioned inputs and code.
- The final report distinguishes published evidence from national surveillance outputs and policy targets.

## 11. Risks

| Risk | Mitigation |
|---|---|
| Publication bias and uneven geographic coverage | Explicitly map evidence gaps; avoid national representativeness claims. |
| Inconsistent AST standards/breakpoints | Extract standard and version; stratify or avoid pooling when incomparable. |
| Duplicate isolates/studies | Record source and cohort overlap; investigate duplicate populations. |
| Poor denominators or selective reporting | Preserve denominators; mark unclear; sensitivity analysis. |
| Unlicensed data reuse | Record source terms and permitted use before reuse. |
| Duplication of national surveillance | Limit Axiom's first phase to published/public evidence mapping; consult relevant institutions before any operational surveillance work. |
| Lack of qualified lead | Do not begin formal screening or publish scientific conclusions until appointed. |

## 12. Immediate next actions

1. Recruit scientific lead and independent reviewer.
2. Finalize the protocol and search strategy with their input.
3. Confirm review/ethics determination.
4. Freeze and timestamp the search strategy.
5. Run searches and screening only after protocol sign-off.
