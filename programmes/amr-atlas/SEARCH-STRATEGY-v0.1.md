# Axiom AMR Atlas — draft search strategy v0.1

**Protocol:** AX-AMR-001-PROT  
**Status:** Draft for scientific/information-specialist review. Not executed as a formal systematic search.  
**Prepared:** 2026-12-19  
**Scope:** Human-health bacterial antimicrobial resistance evidence in Ethiopia.

## 1. Search concepts

1. Geography: Ethiopia and Ethiopian.
2. Resistance: antimicrobial/antibiotic resistance, drug resistance, susceptibility testing.
3. Organisms: bacteria and bacterial pathogens, with organism-specific terms added if sensitivity testing requires it.

The search should be deliberately sensitive. Eligibility is determined during screening, not by trying to encode every organism and clinical setting in the search.

## 2. PubMed/MEDLINE draft

```text
(
  Ethiopia[Mesh] OR Ethiopia[tiab] OR Ethiopian[tiab]
)
AND
(
  "Drug Resistance, Bacterial"[Mesh]
  OR "Drug Resistance, Microbial"[Mesh]
  OR "Drug Susceptibility Tests"[Mesh]
  OR antimicrobial resist*[tiab]
  OR antibiotic resist*[tiab]
  OR drug resist*[tiab]
  OR antimicrobial susceptib*[tiab]
  OR antibiotic susceptib*[tiab]
  OR susceptibility test*[tiab]
)
```

This is a draft query. Confirm current MeSH headings, syntax and retrieval performance in PubMed before execution. Test against a small set of known eligible Ethiopian AMR studies. Do not silently add date, language, species or study-design filters.

## 3. Europe PMC draft

```text
(
  TITLE_ABS:Ethiopia OR TITLE_ABS:Ethiopian
)
AND
(
  TITLE_ABS:"antimicrobial resistance"
  OR TITLE_ABS:"antibiotic resistance"
  OR TITLE_ABS:"drug resistance"
  OR TITLE_ABS:"antimicrobial susceptibility"
  OR TITLE_ABS:"antibiotic susceptibility"
  OR TITLE_ABS:"susceptibility testing"
)
```

Confirm syntax and field behaviour in the live Europe PMC interface/API before execution. Save the exact submitted query and export metadata.

## 4. Crossref and institutional sources

Crossref is a supplementary discovery and metadata source, not a replacement for database searching or full-text screening. Search title/abstract metadata using combinations of Ethiopia/Ethiopian and antimicrobial resistance/susceptibility terms.

Search WHO, EPHI, Ministry of Health and relevant Ethiopian university repositories separately. Record each source, exact query, search date, result count, export method and access limitations. Institutional reports must be screened with the same eligibility rules and source traceability requirements.

## 5. Citation searching

For each included primary study and eligible review:
- inspect references for additional eligible Ethiopian studies;
- use forward citation searching where available;
- record the seed record, platform, date, and newly identified record IDs;
- deduplicate newly identified records against the main set.

## 6. Search validation and execution gates

Before formal execution:
1. Scientific lead approves scope and eligibility.
2. Information specialist or experienced reviewer checks database syntax.
3. Known relevant studies are used as a sensitivity test.
4. Protocol is finalized and timestamped/registered where appropriate.
5. Search date and version are frozen.
6. All exports are preserved with source IDs and checksums where legally permitted.

Do not claim comprehensiveness from the draft strings alone. Search coverage, sensitivity and limitations must be reported.

## 7. Search log

Use `templates/search-log.csv`. One row per database/platform/query execution. Preserve the exact query, filters, date/time, result count, export filename, checksum, operator and notes. If a search is rerun, add a new row rather than overwriting the old one.
