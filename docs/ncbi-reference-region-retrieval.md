# Bounded NCBI reference-region retrieval

The optional retrieval command requests one exact, versioned nucleotide accession interval through NCBI EFetch. It caps the request at 10,000 bases by default, verifies the accession/interval FASTA header and exact sequence length, then writes a local FASTA and provenance manifest.

## Example

```bash
python scripts/fetch_ncbi_reference_region.py \
  --accession-version NC_000913.3 \
  --start 4151000 \
  --end 4151399 \
  --output-dir build/ncbi-ecoli-candidate \
  --email YOUR-CONTACT-EMAIL
```

The coordinates above are an example interval within the versioned *E. coli* K-12 MG1655 RefSeq chromosome record; they are not a scientifically selected validation locus. Select and document a locus based on its annotation and research question before interpreting it. The exact accession record is [NC_000913.3](https://www.ncbi.nlm.nih.gov/nuccore/NC_000913.3).

## Outputs

- `reference-region.fasta`: exactly the requested interval.
- `manifest.json`: accession.version, request URL, retrieval timestamp, interval, raw EFetch response hash, derived FASTA hash, and reuse limitations.

The command makes one network request. NCBI recommends no more than three E-utilities requests per second and encourages tool/email identification. The tool identifies itself as `AxiomBiomedical`; supplying `--email` is optional but recommended. Do not use this single-request tool for bulk retrieval.

## Rights and scientific boundaries

NCBI states that it places no database-level restrictions on use or distribution of molecular data, but warns that original submitters or countries of origin may assert intellectual-property rights and NCBI cannot grant unrestricted permission. Public accessibility is therefore not treated as a blanket redistribution grant. Check the exact accession record and source provenance before sharing or committing sequence bytes.

The retrieved interval is a biological reference input, not an alignment truth set. Aligning a sequence against a region from the same accession can create an exact-match control, but it is not an independent read-alignment accuracy benchmark. A true alignment benchmark needs independently sourced reads, a declared reference, a defined truth resource, scope and metrics, and expert review.

Never retrieve patient-level, controlled-access, identifiable or confidential sequence data through this tool.
