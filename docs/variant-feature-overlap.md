# Variant-to-feature overlap mapping

Axiom can map VCF alleles to validated GFF3/GTF feature intervals using a registered reference
assembly. The operation validates VCF REF alleles against the registered FASTA, validates the
annotation structure and coordinates against the same assembly, then performs interval overlap
queries against gene, transcript, exon, CDS and other annotated feature records.

## Browser workflow

1. Register the reference assembly in the local Reference Registry.
2. Choose that assembly in Variant-to-Feature Overlap Mapping.
3. Upload one VCF and one GFF3 or GTF annotation file.
4. Run the mapping and inspect the structured result.

The browser upload limit applies. Large files should use the CLI:

```powershell
axiom map-variants-to-features --vcf variants.vcf --annotation annotation.gff3 --annotation-format gff3 --reference-registry "$HOME/.axiom/workbench/references.json" --assembly-accession GCA_000000000.0
```

## Coordinate semantics

- VCF positions and GFF3/GTF intervals are interpreted in 1-based coordinates.
- GFF3/GTF feature intervals are closed intervals: start and end are included.
- SNVs and MNVs map to their reference span.
- For a simple VCF deletion, the left anchor base is excluded from the affected interval.
- Insertions are represented as interbase breakpoints after the VCF position and overlap a feature only when the breakpoint lies strictly inside its interval; feature boundaries are excluded.
- Symbolic variants with a valid integer INFO/END value are mapped to that interval. Other symbolic variants and breakends remain unresolved.

## Scope

This is coordinate overlap, not functional consequence prediction. It does not determine whether
a variant is synonymous, missense, splice-altering, regulatory, pathogenic or clinically
significant. It does not calculate HGVS or amino-acid changes, normalize variants, infer
transcript models, or establish annotation biological validity. A feature overlap is not a
functional interpretation.
