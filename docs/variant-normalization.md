# Variant normalization foundation

## Scope

Axiom v0.8 introduces a reference-aware, deterministic normalization report for sequence-resolved VCF alleles. It validates each input REF against the selected registered assembly, trims redundant shared allele sequence, and left-aligns simple insertions/deletions in repetitive sequence.

The algorithm operates on each ALT allele independently. A multiallelic source record therefore yields one report entry per sequence ALT. The original source line, allele index, source VCF checksum, reference accession and FASTA checksum are retained.

## Command

```bash
axiom normalize-vcf --file variants.vcf --registry build/references.json --assembly GCF_ACCESSION
```

The command writes a JSON report to standard output. It does not modify the input VCF.

## Important representation boundary

This milestone deliberately does not emit a normalized VCF. A correct VCF rewrite must also remap sample GT allele indexes and preserve or correctly transform INFO/FORMAT fields whose Number cardinality is A, R or G. In particular, genotype likelihood arrays (Number=G) cannot be copied unchanged after multiallelic decomposition. Axiom preserves the original record instead of producing a superficially normalized but semantically corrupted VCF.

Sequence ALT alleles are normalized independently. Symbolic alleles and spanning-deletion `*` are retained in a skipped list with their original record and reason. Breakend ALT syntax remains unsupported by the current VCF parser.

## Algorithm and coordinates

- Input VCF positions are 1-based.
- Reference fetches use the internal zero-based, half-open API.
- Shared suffix and prefix bases are trimmed while retaining at least one anchor base per allele.
- For length-changing alleles, repeat-equivalent representations are shifted left while the terminal bases permit rotation against the preceding reference base.
- The final representation retains non-empty REF and ALT alleles.
- Ties and iteration order are deterministic.

## Limitations

- This is a focused implementation for sequence alleles, not a replacement for bcftools norm or vt.
- Complex structural variants, breakends, symbolic alleles and spanning-deletion alleles are not normalized.
- Genotypes and INFO/FORMAT values are preserved only as part of the original source record; they are not transformed into split biallelic records.
- Ambiguous IUPAC symbols are compared by exact symbol identity.
- No transcript annotation, consequence prediction, pathogenicity classification or clinical interpretation is performed.
- Software tests do not establish biological validity. Benchmark against established tools and independently reviewed reference fixtures before research use.

## Validation plan

Before broader use, compare normalized sequence alleles with pinned versions of bcftools norm and vt using independently reviewed datasets covering homopolymers, tandem repeats, insertions, deletions, complex substitutions, multiallelic sites and contig boundaries. Record tool versions, assembly checksums, input checksums and expected outputs.
