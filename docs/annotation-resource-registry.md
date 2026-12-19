# Annotation resource registry

## Purpose

Axiom records annotation resources as versioned, assembly-bound research dependencies. The registry stores resource identity, version, format, source, retrieval timestamp, license/terms, local file path, file size and SHA-256 checksum. It also records the exact registered reference FASTA checksum to which the resource is bound.

## Commands

```bash
axiom register-annotation-resource \
  --file annotation.gff3 \
  --metadata annotation.metadata.json \
  --registry build/annotations.json \
  --reference-registry build/references.json

axiom list-annotation-resources --registry build/annotations.json --reference-registry build/references.json
```

Registration requires the declared assembly accession to exist in the reference registry. A resource ID is immutable: it cannot be reused for different content, assembly or metadata. Listing verifies that the local resource file still matches its recorded checksum.

## Supported declared formats

GFF3, GTF, BED, TSV, VCF and `other` are accepted as metadata labels. The registry does not parse, validate, normalize, index, or interpret the resource content. Format declaration is not a content-validation result.

## Governance

- Confirm source authenticity, version and exact license or reuse terms before registering a real resource.
- Public availability does not automatically grant unrestricted reuse or redistribution.
- Bind resources to the exact assembly accession and FASTA checksum; coordinate compatibility must be assessed before annotation.
- Do not register patient-level or restricted data in this local starter registry.
- No gene consequence, pathogenicity, clinical interpretation or treatment advice is produced.
