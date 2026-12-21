# Reference indexing and compressed FASTA cache

Axiom reference registration accepts uncompressed FASTA and gzip-compressed FASTA, including concatenated gzip members such as BGZF block streams.

For gzip inputs, registration:

1. Computes and records the source compressed file SHA-256.
2. Streams decompression into a content-addressed local cache beside the reference registry; it does not load the genome into memory.
3. Enforces a default maximum decompressed size of 20,000,000,000 bytes (20 GB); callers may lower or raise the limit explicitly.
4. Builds the existing `.fai`-compatible index against the uncompressed cache.
5. Records both source and cache paths, checksums and compression type.
6. Verifies the original source, cached FASTA and index checksums whenever the reference is loaded.

The cache is rebuilt from the source on registration rather than trusted solely because a cache filename exists. If the source file changes after registration, `load_reference` rejects it.

## Scope limits

- Random access is performed against the uncompressed local cache. Axiom does not currently use BGZF virtual offsets or `.gzi` random access into the compressed source.
- This is local compressed-file support, not general remote URL reference registration.
- Remote biological inputs should be acquired through a bounded, provenance-recording source workflow such as `scripts/fetch_ncbi_reference_region.py`, then reviewed before use.
- Decompression limits reduce accidental disk-exhaustion risk but do not replace filesystem quotas, source permission review or security controls for untrusted files.
