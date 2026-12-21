# Biological validation source inventory (candidate register)

**Status: discovery only. No biological fixture has been accepted.**

This inventory identifies candidate sources for a first biological validation programme. It is not a permission grant, dataset download, validation result, or scientific endorsement. The controlled evidence register remains `quality/scientific-validation-register.json` and must remain empty until a specific fixture passes the evidence and review requirements.

## Priority candidate: T2T HG002 assembly v1.2 (CC0)

The [T2T HG002 source repository](https://github.com/marbl/HG002) identifies the v1.2 assembly as an August 2026 release and explicitly states that all assembly data are released to the public domain under CC0. It provides the [versioned compressed FASTA](https://s3-us-west-2.amazonaws.com/human-pangenomics/T2T/HG002/assemblies/hg002v1.2.fasta.gz). This is the clearest reuse candidate for a small, reproducible biological sequence fixture. Preserve the original URL, source revision, retrieval timestamp, source checksum and exact derived-region coordinates/checksum. Attribution and citation are still appropriate.

**Proposed scope:** FASTA parsing, reference indexing and biological sequence alignment case design. A reference assembly is not a gold-standard read-alignment answer. Any accuracy claim still needs an independent pinned aligner, explicit region and metric, and human scientific review.

## Priority candidate: GIAB HG002 v5.0q

NIST's Genome in a Bottle programme currently lists the HG002 v5.0q small-variant and structural-variant benchmark and links the corresponding reference assemblies and benchmark resources. NIST's FAQ recommends HG002 as a starting point because it has extensive trio data and says GIAB data may be used in publications without embargo, with dataset and benchmark citations. See the [GIAB programme page](https://www.nist.gov/programs-projects/genome-bottle) and [GIAB FAQ](https://www.nist.gov/programs-projects/faqs-genome-bottle).

**Proposed scope:** reference-aware VCF validation and variant representation/normalization. The benchmark VCF must be paired with its exact declared reference assembly, confidence/benchmark regions, release README and recommended comparison method. Axiom's output should be compared against independently pinned tools and documented semantics. A benchmark truth set is not a universal statement about every genomic region or variant class.

**Permission boundary:** NIST's no-publication-embargo statement is useful evidence of intended research use, but it is not treated here as blanket permission to mirror every associated file into this public Git repository. Review the exact release README, file provenance, access conditions and redistribution terms before storing any dataset bytes.

## Alignment and sequence-QC candidate

GIAB links public sequencing data, including FASTQ/BAM resources. A selected HG002 run may provide biological reads for parsing and workflow characterization. It does **not** automatically provide a gold-standard pairwise alignment. Alignment accuracy requires a separate, clearly scoped truth definition, independent method, reference assembly, region selection and expert review.

## Specific microbial reference candidate: *E. coli* K-12 MG1655 RefSeq NC_000913.3
### Bounded annotated locus: rrsB 16S rRNA

NCBI Gene identifies `rrsB` (Gene ID `948466`, locus tag `b3968`) at `NC_000913.3:4166659..4168200`, plus strand, 1,542 bases. This gives Axiom a specific, annotated sequence input without downloading the full chromosome. The candidate register records this interval and its provenance requirements.

The locus is not unique in the genome: *E. coli* MG1655 has multiple homologous 16S rRNA genes. Treat this as a bounded sequence parsing and alignment-characterization input only. It cannot validate unique read placement, and reference-self alignment is only a smoke test. Independent query sequences can assess score agreement, but not serve as truth without an independently established expected alignment and qualified review. See [NCBI Gene: rrsB](https://www.ncbi.nlm.nih.gov/gene/948466).


NCBI identifies `NC_000913.3` as the versioned complete chromosome record for *Escherichia coli* str. K-12 substr. MG1655. A bounded EFetch utility has been added so a small accession-versioned interval can be retrieved without downloading the multi-megabase chromosome. The command records request parameters, retrieval timestamp and checksums.

This is a candidate for sequence parsing and alignment workflow characterization, not a gold-standard read alignment. NCBI's data-use policy explicitly warns that submitters or countries of origin may assert intellectual-property rights and that NCBI cannot grant unrestricted permission. Item-level rights review remains pending. See the [NCBI record](https://www.ncbi.nlm.nih.gov/nuccore/NC_000913.3) and [NCBI molecular data policy](https://www.ncbi.nlm.nih.gov/home/about/policies/).

## NCBI GenBank candidate records

GenBank can provide accession-versioned biological sequences for sequence parsing and alignment case design. However, NCBI explicitly warns that submitters or countries of origin may assert rights in submitted molecular data and that NCBI cannot grant unrestricted permission. Therefore, review each accession's record and provenance; do not infer permission from public accessibility alone. See [NCBI molecular data usage policy](https://www.ncbi.nlm.nih.gov/home/about/policies/) and [GenBank data usage](https://www.ncbi.nlm.nih.gov/genbank/about/).

## Acceptance workflow

1. Select one candidate and exact version/accession; record its biological scope and intended capability.
2. Review the dataset README, citation requirements, consent/use statement and file-level reuse/redistribution terms.
3. Record the exact retrieval timestamp, source URLs, reference assembly, software versions and SHA-256 checksums.
4. Derive expected outputs using an independent, version-pinned method. Do not use Axiom's own output as its oracle.
5. Define the evaluation regions, variant classes, metrics, exclusions and discrepancy categories before running the comparison.
6. Have a qualified, independent domain reviewer assess the source, method, expected outputs and discrepancies. Verify the reviewer's identity, qualifications, affiliation and conflicts outside the software.
7. Only then add the permitted fixture and expected output to the scientific validation register with status `under_review`; set `accepted` only after the register's acceptance conditions are met.

## Non-negotiable exclusions

Do not download or commit controlled-access, private, embargoed, withdrawn, identifiable, participant-derived or confidential data. Do not store data when repository redistribution rights are uncertain. Controlled-access material requires a separate approved environment and governance process; it is not supported by this repository's fixture register.

## Current evidence status

- Candidate sources identified: 5.\n- Source repository declares CC0 for the T2T HG002 v1.2 assembly; exact downloaded object and derived fixture still need checksum/provenance capture.
- Exact dataset files selected and permission-cleared: 0.
- Biological fixtures prepared: 0.
- Independent human reviews completed: 0.
- Accepted biological fixtures: 0.

The machine-readable candidate inventory is [`quality/biological-validation-candidates.json`](../quality/biological-validation-candidates.json). Candidate status is deliberately separate from accepted validation evidence.
