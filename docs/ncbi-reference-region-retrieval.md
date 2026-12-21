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

## Selected demonstration candidate: *E. coli* rrsB 16S rRNA

NCBI Gene annotates the MG1655 `rrsB` 16S ribosomal RNA locus (Gene ID `948466`, locus tag `b3968`) on RefSeq `NC_000913.3`, coordinates `4166659..4168200` (1-based inclusive, plus strand; 1,542 bases). The locus was selected because it is an explicitly annotated, bounded biological sequence with a versioned reference coordinate. See the [NCBI Gene record](https://www.ncbi.nlm.nih.gov/gene/948466).

Example retrieval:

```bash
python scripts/fetch_ncbi_reference_region.py \
  --accession-version NC_000913.3 \
  --start 4166659 \
  --end 4168200 \
  --output-dir build/ecoli-rrsB-candidate
```

**Interpretation boundary:** MG1655 has multiple homologous 16S rRNA loci. This region is suitable for a bounded sequence-input and alignment-characterization exercise, but not by itself a unique-locus read-mapping truth set. A reference sequence aligned to itself is only a smoke test. Comparisons to independently sourced 16S records can test score agreement under declared scoring parameters, not establish biological homology correctness or read-placement accuracy. Independent reads, a suitable truth resource and qualified scientific review are still required for a true alignment-validation claim.

## Outputs

- `reference-region.fasta`: exactly the requested interval.
- `manifest.json`: accession.version, request URL, retrieval timestamp, interval, raw EFetch response hash, derived FASTA hash, and reuse limitations.

The command makes one network request. NCBI recommends no more than three E-utilities requests per second and encourages tool/email identification. The tool identifies itself as `AxiomBiomedical`; supplying `--email` is optional but recommended. Do not use this single-request tool for bulk retrieval.

## Rights and scientific boundaries

NCBI states that it places no database-level restrictions on use or distribution of molecular data, but warns that original submitters or countries of origin may assert intellectual-property rights and NCBI cannot grant unrestricted permission. Public accessibility is therefore not treated as a blanket redistribution grant. Check the exact accession record and source provenance before sharing or committing sequence bytes.

The retrieved interval is a biological reference input, not an alignment truth set. Aligning a sequence against a region from the same accession can create an exact-match control, but it is not an independent read-alignment accuracy benchmark. A true alignment benchmark needs independently sourced reads, a declared reference, a defined truth resource, scope and metrics, and expert review.

Never retrieve patient-level, controlled-access, identifiable or confidential sequence data through this tool.
