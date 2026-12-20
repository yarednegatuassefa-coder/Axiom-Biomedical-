# Preparing a bounded biological reference fixture

This tool prepares a **candidate input**, not an accepted scientific-validation fixture.

## Why bounded extraction

The complete HG002 v1.2 assembly is large. The preparation tool accepts a locally downloaded plain or gzip FASTA, selects one exact contig and 1-based inclusive interval, and writes a small FASTA plus a SHA-256 provenance manifest. It hashes the original source file in full without copying it into the repository.

The T2T HG002 repository declares its assembly data CC0 and asks users to acknowledge/cite the T2T Consortium. Its v1.2 assembly is not error-free: the source README describes remaining rDNA gaps and ongoing correction. Select a documented interval outside known gap regions, and retain the assembly version and source metadata.

## Example

After downloading the exact v1.2 FASTA from the source repository, run:

```bash
python scripts/prepare_biological_reference_fixture.py \
  --source /path/to/hg002v1.2.fasta.gz \
  --contig <exact-fasta-record-id> \
  --start <1-based-start> \
  --end <1-based-end> \
  --output-dir build/hg002-candidate \
  --source-url https://s3-us-west-2.amazonaws.com/human-pangenomics/T2T/HG002/assemblies/hg002v1.2.fasta.gz \
  --release hg002v1.2 \
  --license-id CC0-1.0
```

The exact contig identifier and interval must be selected from the downloaded release's own FASTA and accompanying documentation; do not guess them. Review assembly issue tracks before selecting the interval.

## Outputs

- `reference-region.fasta`: bounded biological sequence.
- `manifest.json`: original source SHA-256, derived FASTA SHA-256, source URL, release, declared license, interval and explicit limitations.

The source checksum is calculated over the original compressed or uncompressed file bytes. The derived checksum is calculated over the exact emitted FASTA bytes.

## What this does not establish

- It does not prove the assembly sequence is error-free.
- It does not create a read-to-reference alignment truth set.
- It does not independently validate Axiom's algorithms.
- It does not establish clinical validity or regulatory suitability.
- It does not establish the user's rights to redistribute the downloaded bytes beyond the source's declared terms.

A later comparison should use a separately version-pinned independent implementation, predeclared scoring semantics, explicit expected-output provenance and a qualified human reviewer. Only then may a fixture be added to the scientific-validation register.
