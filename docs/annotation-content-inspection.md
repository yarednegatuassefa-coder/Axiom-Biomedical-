# GFF3/GTF annotation inspection

## Purpose

Axiom's annotation inspector validates GFF3 and GTF feature files against a registered reference assembly. It is a structural and coordinate-integrity layer, not a biological annotation validator.

## Command

    axiom inspect-annotation --file genes.gff3 --format gff3 --reference-registry build/references.json --assembly GCF_ACCESSION

Use --format gtf for GTF. The reference registry and assembly accession are required so that contig names and feature coordinates are checked against the exact registered FASTA.

## Checks

- Nine tab-delimited columns and basic feature-column syntax.
- 1-based closed coordinates bounded by the registered contig lengths.
- Numeric finite scores, valid strand symbols and CDS phase values.
- GFF3 version directive, percent-decoded sequence IDs/attributes, unique feature IDs, resolved Parent references and acyclic Parent graph.
- GTF quoted attributes, duplicate-key rejection, and counts of gene_id and transcript_id values.
- Sequence-region directives and embedded FASTA marker detection.
- Source file and reference FASTA SHA-256 provenance.

## Boundaries

This does not validate ontology terms, transcript completeness, splice structure, translation, coding sequence consistency, annotation biological accuracy, source licensing or variant consequences. GFF3 and GTF have different conventions; this initial parser intentionally supports a conservative subset and rejects malformed records rather than silently repairing them. No pathogenicity, clinical or treatment interpretation is performed.
