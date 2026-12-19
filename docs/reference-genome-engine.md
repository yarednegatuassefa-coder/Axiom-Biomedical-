# Reference genome registry and integrity engine

## Purpose

Axiom's reference layer binds a FASTA sequence collection to explicit assembly identity, provenance, licensing metadata and an indexed sequence representation. This is a prerequisite for reference-aware variant validation. It is not a reference assembly provider and does not establish that an assembly is authentic or appropriate for a study.

## Registration

Required metadata:
- assembly_accession: stable assembly accession or explicitly labelled internal synthetic identifier.
- assembly_name and organism.
- taxon_id: positive taxonomy identifier; null is allowed only for synthetic constructs.
- source_name, source_url, retrieved_at (ISO-8601 with timezone).
- license_or_terms: record the exact source terms or license; do not assume public download means unrestricted reuse.

Registration computes a SHA-256 checksum of the FASTA, validates contig identifiers and nucleotide symbols, builds a FASTA index, and writes an atomic JSON registry update. A given assembly accession cannot be rebound to a different FASTA checksum. Re-registering identical content is idempotent.

## FASTA indexing

The first implementation supports uncompressed FASTA with regular line widths and a final short line. It emits a five-column FAI-compatible index and fetches sequence intervals using zero-based, half-open coordinates. LF and CRLF input are supported. Duplicate contig IDs, invalid IUPAC symbols, blank sequence lines, inconsistent wrapping and empty contigs are rejected.

Compressed FASTA, irregular wrapping, remote references, alternate contig aliases, and index formats other than FAI are not supported yet.

## VCF REF validation

The command axiom validate-vcf-reference parses a VCF and verifies every record's REF sequence against the registered assembly at VCF's 1-based POS coordinate. This check uses the registered FASTA checksum and indexed contig metadata. It fails closed on unknown contigs, out-of-range coordinates and REF mismatches.

Symbolic ALT records are still checked for REF agreement. This step does not left-align, normalize, decompose multiallelic records, interpret structural variants or annotate functional consequences.

## Commands

```bash
axiom register-reference --fasta examples/synthetic_reference.fasta --metadata examples/synthetic_reference.metadata.json --registry build/references.json
axiom validate-vcf-reference --file examples/synthetic_reference_check.vcf --registry build/references.json --assembly SYNTHETIC-AXIOM-001
```

The repository's synthetic reference is fabricated solely for software tests. It is not an organism, a real assembly, or biological evidence. Do not use the synthetic metadata as a model for claiming provenance of real reference data.

## Governance and limitations

- Verify assembly accession, version, source, checksum and licensing terms against the authoritative provider before use.
- Preserve the exact source file; changing FASTA content invalidates the registered checksum.
- A successful REF check only establishes agreement between a VCF REF field and the registered FASTA bytes.
- It does not validate the variant caller, sample identity, biological interpretation, consent, ethics approval, or data-use rights.
- No clinical interpretation or treatment recommendation is produced.
