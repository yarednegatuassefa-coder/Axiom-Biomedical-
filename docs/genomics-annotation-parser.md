# GFF3 and GTF annotation inspection

Axiom's annotation inspector validates selected structural properties and reference compatibility. It is not a complete GFF3/GTF parser or an annotation biological validator.

## Current behaviour

- Requires nine tab-delimited feature columns.
- Validates registered contig names and 1-based closed coordinates, including feature bounds against declared GFF3 `##sequence-region` intervals.
- Validates numeric finite scores, strand values and CDS phase values.
- Parses GFF3 percent-encoded attributes and comma-separated multi-value attributes.
- Checks GFF3 Parent references and rejects Parent cycles.
- Supports discontinuous GFF3 features represented by multiple rows sharing an ID. Repeated rows must agree on sequence ID, feature type, strand and Parent set; duplicate segment coordinates are rejected. CDS phase may differ between segments.
- Parses selected GTF quoted attributes and counts gene/transcript identifiers.
- Stops feature parsing at an optional GFF3 `##FASTA` section and records its presence.

## Boundaries

The inspector does not establish complete GFF3/GTF conformance, Sequence Ontology validity, full transcript hierarchy correctness, annotation biological accuracy, transcript completeness or source licensing. It does not infer consequences, pathogenicity, clinical significance or treatment.

Axiom's repeated-ID handling follows the GFF3 rule that multiple lines with the same ID can collectively represent one discontinuous feature. See the [Sequence Ontology GFF3 specification](https://github.com/The-Sequence-Ontology/Specifications/blob/master/gff3.md) and [NCBI's GFF3 attribute documentation](https://www.ncbi.nlm.nih.gov/datasets/docs/v2/reference-docs/file-formats/annotation-files/about-ncbi-gff3/).

The engineering issue AXM-0004 remains open until broader specification-derived fixtures, independent fixture review and unsupported-construct documentation are complete.
