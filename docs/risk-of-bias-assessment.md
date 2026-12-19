# Risk-of-bias assessment workspace

Axiom supports reviewer-attributed, domain-level judgements using built-in domain templates for
Cochrane RoB 2 (2019) and ROBINS-I (2016).

## Workflow

1. Import and deduplicate the study references.
2. Copy a reference ID from the literature evidence list.
3. Select the instrument and domain.
4. Record an independent reviewer judgement, rationale and optional supporting source text/location.
5. Review disagreements between reviewers.
6. Record adjudicated consensus with a rationale and adjudicator identity.

A new reviewer judgement after adjudication makes the previous consensus stale; the disagreement
must be adjudicated again.

## Important methodological boundary

Axiom stores domain-level judgements and their provenance. It does **not** automatically calculate
an overall RoB 2 or ROBINS-I judgement. These instruments use signalling questions, domain-specific
decision algorithms and dependencies between domains; a simple average or majority vote would be
methodologically invalid. Reviewers must apply the current official instrument guidance, document
their rationale and determine the overall judgement under the instrument's rules.

The built-in templates capture domain names and judgement scales only. They do not reproduce all
signalling questions, guidance notes, algorithms or external assessment-tool functionality.
Researchers should consult the official manuals and cite the exact instrument version used.
