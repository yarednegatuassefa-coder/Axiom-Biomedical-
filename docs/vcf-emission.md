# Semantics-preserving normalized VCF emission

## Scope

The v0.10 emission milestone writes one biallelic record per source ALT allele after reference-aware normalization of sequence alleles. It preserves the source header, source record, source ALT index, source VCF checksum, assembly accession and reference FASTA checksum in a companion provenance JSON file.

## Command

```bash
axiom emit-normalized-vcf \
  --file input.vcf \
  --registry build/references.json \
  --assembly GCF_ACCESSION \
  --output build/normalized.vcf
```

The default provenance path is `build/normalized.vcf.provenance.json`. Both output paths must be new; existing files are never overwritten.

## Allele projection

- Each source ALT becomes one output record.
- GT allele 0 remains reference (0); the selected source ALT becomes 1; other source ALT alleles become missing (.). Phase separators and ploidy are retained.
- INFO and FORMAT Number=A fields select the value for the emitted ALT.
- INFO and FORMAT Number=R fields retain REF and the selected ALT value.
- FORMAT Number=G fields are projected using VCF colexicographic genotype ordering and the sample's GT ploidy. Haploid, diploid and higher ploidies are supported subject to the one-million-state safety limit.
- A Number=G FORMAT value without a usable GT ploidy is rejected.
- INFO Number=G is rejected because INFO has no sample-specific ploidy context.
- Symbolic and spanning-deletion alleles are split but are not normalized. Breakends remain unsupported by the parser.
- Fixed-number and Number=. annotations are retained unchanged. Their meaning may depend on the original multiallelic record; review them before downstream analysis.

## Provenance and safety

The sidecar links each output record to the exact source line and one-based source ALT index. The original input is never modified. The writer refuses to overwrite outputs and removes temporary files after an emission error.

This is a conservative first writer, not a claim of complete VCF specification coverage. Benchmark against pinned bcftools norm and vt versions and independently reviewed fixtures before research use. In particular, verify caller-specific INFO/FORMAT semantics and fixed-cardinality annotations. Software correctness does not establish biological validity, lawful data access, or clinical significance.
