from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from axiom.demo_pipeline import run_synthetic_demo
from axiom.genomics.alignment import (
    global_align,
    global_align_affine,
    local_align,
    local_align_affine,
)
from axiom.genomics.annotation_parser import inspect_annotation
from axiom.genomics.annotation_resources import (
    load_annotation_resources,
    register_annotation_resource,
)
from axiom.genomics.reference import register_reference, validate_vcf_reference
from axiom.genomics.sequence_io import DNA_IUPAC, RNA_IUPAC, iter_sequences, validate_paired_fastq
from axiom.genomics.sequence_qc import profile_sequences
from axiom.genomics.variant_features import map_vcf_variants_to_features
from axiom.genomics.variant_normalization import normalize_vcf_alleles
from axiom.genomics.variant_qc import inspect_vcf_cohort_qc
from axiom.genomics.vcf import inspect_vcf
from axiom.genomics.vcf_emission import emit_normalized_vcf
from axiom.meta_analysis import run_inverse_variance_meta_analysis
from axiom.omics.design import validate_count_matrix_design
from axiom.omics.matrix_qc import inspect_count_matrix
from axiom.registry import connect_registry, list_datasets, list_runs, register_dataset, sha256_file
from axiom.schema_validation import validate_json_schema
from axiom.workflow import run_workflow


def validate_manifest(payload: Any) -> list[str]:
    """Apply the packaged JSON Schema and Axiom's conservative access-policy guardrails."""
    errors = validate_json_schema(payload, "dataset-manifest.schema.json")
    if not isinstance(payload, dict):
        return errors
    if payload.get("data_classification") == "synthetic" and (
        payload.get("contains_direct_identifiers") is True
        or payload.get("contains_indirect_identifiers") is True
    ):
        errors.append("Synthetic data manifest must not declare identifiers.")
    if payload.get("data_classification") in {"restricted", "identifiable"}:
        errors.append(
            "Restricted or identifiable data are blocked by this starter validator; "
            "a separately approved secure data environment and governance review are required."
        )
    if payload.get("access_basis") in {"unknown", "none", ""}:
        errors.append("A documented access basis is required.")
    return sorted(set(errors))


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"Cannot read {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {path} at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc


def _add_workspace_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--workspace", type=Path, required=True)


def main() -> int:
    parser = argparse.ArgumentParser(prog="axiom", description="Axiom local research-workbench utilities")
    sub = parser.add_subparsers(dest="command", required=True)

    validate = sub.add_parser("validate-manifest", help="Check a dataset manifest")
    validate.add_argument("path", type=Path)

    demo = sub.add_parser("run-synthetic-demo", help="Run the deterministic fabricated demonstration pipeline")
    demo.add_argument("--manifest", type=Path, required=True)
    demo.add_argument("--output-dir", type=Path, required=True)
    demo.add_argument("--seed", type=int, default=20261219)

    init = sub.add_parser("init-workspace", help="Initialize a local research workspace")
    init.add_argument("path", type=Path)

    register = sub.add_parser("register-dataset", help="Register a permitted dataset source and checksum")
    _add_workspace_argument(register)
    register.add_argument("--manifest", type=Path, required=True)
    register.add_argument("--file", type=Path, required=True)

    datasets = sub.add_parser("list-datasets", help="List registered datasets")
    _add_workspace_argument(datasets)

    workflow = sub.add_parser("run-workflow", help="Execute an allowlisted workflow")
    _add_workspace_argument(workflow)
    workflow.add_argument("--workflow", type=Path, required=True)

    runs = sub.add_parser("list-runs", help="List workflow execution records")
    _add_workspace_argument(runs)

    meta_analysis = sub.add_parser("meta-analyze-effects", help="Pool comparable study-level effect estimates with fixed and DerSimonian-Laird random effects")
    meta_analysis.add_argument("--file", type=Path, required=True)

    sequence_qc = sub.add_parser("inspect-sequences", help="Validate FASTA/FASTQ and calculate descriptive sequence QC")
    sequence_qc.add_argument("--file", type=Path, required=True)
    sequence_qc.add_argument("--format", choices=("fasta", "fastq"), required=True)
    sequence_qc.add_argument("--alphabet", choices=("dna", "rna"), default="dna")

    count_matrix = sub.add_parser("inspect-count-matrix", help="Validate a non-negative integer gene-by-sample count matrix and calculate descriptive QC")
    count_matrix.add_argument("--file", type=Path, required=True)

    design = sub.add_parser("validate-count-matrix-design", help="Validate sample metadata alignment and categorical design estimability")
    design.add_argument("--matrix", type=Path, required=True)
    design.add_argument("--metadata", type=Path, required=True)
    design.add_argument("--condition-column", required=True)
    design.add_argument("--covariate", action="append", default=[])
    design.add_argument("--reference-level")
    design.add_argument("--target-level")

    variant_map = sub.add_parser("map-variants-to-features", help="Map reference-validated VCF alleles to GFF3/GTF feature intervals")
    variant_map.add_argument("--vcf", type=Path, required=True)
    variant_map.add_argument("--annotation", type=Path, required=True)
    variant_map.add_argument("--annotation-format", choices=("gff3", "gtf"), required=True)
    variant_map.add_argument("--reference-registry", type=Path, required=True)
    variant_map.add_argument("--assembly-accession", required=True)

    variant_qc = sub.add_parser("inspect-variant-qc", help="Calculate descriptive cohort genotype QC metrics from VCF sample genotypes")
    variant_qc.add_argument("--file", type=Path, required=True)

    vcf = sub.add_parser("inspect-vcf", help="Validate a VCF file and summarize variant records")
    vcf.add_argument("--file", type=Path, required=True)

    register_ref = sub.add_parser("register-reference", help="Index and register a reference genome assembly")
    register_ref.add_argument("--fasta", type=Path, required=True)
    register_ref.add_argument("--metadata", type=Path, required=True)
    register_ref.add_argument("--registry", type=Path, required=True)

    validate_ref = sub.add_parser("validate-vcf-reference", help="Check VCF REF alleles against a registered reference assembly")
    validate_ref.add_argument("--file", type=Path, required=True)
    validate_ref.add_argument("--registry", type=Path, required=True)
    validate_ref.add_argument("--assembly", required=True)

    normalize = sub.add_parser("normalize-vcf", help="Generate reference-aware per-allele normalization report")
    normalize.add_argument("--file", type=Path, required=True)
    normalize.add_argument("--registry", type=Path, required=True)
    normalize.add_argument("--assembly", required=True)

    emit_vcf = sub.add_parser("emit-normalized-vcf", help="Split and emit reference-normalized biallelic VCF records")
    emit_vcf.add_argument("--file", type=Path, required=True)
    emit_vcf.add_argument("--registry", type=Path, required=True)
    emit_vcf.add_argument("--assembly", required=True)
    emit_vcf.add_argument("--output", type=Path, required=True)
    emit_vcf.add_argument("--provenance", type=Path)

    register_annotation = sub.add_parser("register-annotation-resource", help="Register a versioned annotation file and bind it to a reference assembly")
    register_annotation.add_argument("--file", type=Path, required=True)
    register_annotation.add_argument("--metadata", type=Path, required=True)
    register_annotation.add_argument("--registry", type=Path, required=True)
    register_annotation.add_argument("--reference-registry", type=Path, required=True)

    list_annotation = sub.add_parser("list-annotation-resources", help="Verify and list registered annotation resources")
    list_annotation.add_argument("--registry", type=Path, required=True)
    list_annotation.add_argument("--reference-registry", type=Path, required=True)

    inspect_annotation_parser = sub.add_parser(
        "inspect-annotation", help="Validate GFF3/GTF structure and coordinates against a registered assembly"
    )
    inspect_annotation_parser.add_argument("--file", type=Path, required=True)
    inspect_annotation_parser.add_argument("--format", choices=("gff3", "gtf"), required=True)
    inspect_annotation_parser.add_argument("--reference-registry", type=Path, required=True)
    inspect_annotation_parser.add_argument("--assembly", required=True)

    paired = sub.add_parser("inspect-paired-fastq", help="Check paired FASTQ synchronization, identifiers and mate annotations")
    paired.add_argument("--read1", type=Path, required=True)
    paired.add_argument("--read2", type=Path, required=True)

    align = sub.add_parser("align-sequences", help="Align the first FASTA records from two sequence files")
    align.add_argument("--query", type=Path, required=True)
    align.add_argument("--target", type=Path, required=True)
    align.add_argument("--mode", choices=("global", "local"), default="local")
    align.add_argument("--match-score", type=int, default=2)
    align.add_argument("--mismatch-score", type=int, default=-1)
    align.add_argument("--gap-model", choices=("linear", "affine"), default="linear")
    align.add_argument("--gap-penalty", type=int, default=-2)
    align.add_argument("--gap-open-penalty", type=int, default=-5)
    align.add_argument("--gap-extend-penalty", type=int, default=-1)
    align.add_argument("--max-cells", type=int, default=1_000_000)

    args = parser.parse_args()
    try:
        if args.command == "validate-manifest":
            errors = validate_manifest(_read_json(args.path))
            if errors:
                print("Manifest rejected:")
                for error in errors:
                    print(f"- {error}")
                return 1
            print(f"Manifest structurally valid: {args.path}")
            print("Structural validity does not establish lawful access or scientific validity.")
            return 0

        if args.command == "run-synthetic-demo":
            manifest = _read_json(args.manifest)
            errors = validate_manifest(manifest)
            if errors:
                raise ValueError("Manifest rejected: " + "; ".join(errors))
            if manifest.get("data_classification") != "synthetic":
                raise ValueError("The demonstration pipeline accepts synthetic manifests only.")
            result = run_synthetic_demo(manifest, args.output_dir, args.seed)
            print(f"Synthetic demonstration completed: {result['run_id']}")
            print(f"Artifacts: {args.output_dir.resolve()}")
            print("Reminder: fabricated outputs are not biomedical evidence.")
            return 0

        if args.command == "init-workspace":
            db = connect_registry(args.path)
            db.close()
            print(f"Axiom workspace initialized: {args.path.expanduser().resolve()}")
            return 0

        if args.command == "register-dataset":
            manifest = _read_json(args.manifest)
            errors = validate_manifest(manifest)
            if errors:
                raise ValueError("Manifest rejected: " + "; ".join(errors))
            record = register_dataset(args.workspace, manifest, args.file)
            print(json.dumps(record, indent=2, sort_keys=True))
            return 0

        if args.command == "list-datasets":
            print(json.dumps(list_datasets(args.workspace), indent=2, sort_keys=True))
            return 0

        if args.command == "run-workflow":
            payload = _read_json(args.workflow)
            result = run_workflow(args.workspace, payload, args.workflow)
            print(f"Workflow completed: {result['run_id']}")
            print(f"Provenance: {args.workspace.resolve() / 'artifacts' / (result['run_id'] + '-provenance.json')}")
            return 0

        if args.command == "list-runs":
            print(json.dumps(list_runs(args.workspace), indent=2, sort_keys=True))
            return 0

        if args.command == "align-sequences":
            query_path = args.query.expanduser().resolve(strict=True)
            target_path = args.target.expanduser().resolve(strict=True)
            query_record = next(iter_sequences(query_path, "fasta"))
            target_record = next(iter_sequences(target_path, "fasta"))
            if args.gap_model == "affine":
                aligner = global_align_affine if args.mode == "global" else local_align_affine
                alignment = aligner(
                    query_record.sequence,
                    target_record.sequence,
                    match_score=args.match_score,
                    mismatch_score=args.mismatch_score,
                    gap_open_penalty=args.gap_open_penalty,
                    gap_extend_penalty=args.gap_extend_penalty,
                    max_cells=args.max_cells,
                )
                scoring = {
                    "model": "affine",
                    "match": args.match_score,
                    "mismatch": args.mismatch_score,
                    "gap_open": args.gap_open_penalty,
                    "gap_extend": args.gap_extend_penalty,
                    "gap_cost_convention": "open + (length - 1) * extend",
                }
            else:
                aligner = global_align if args.mode == "global" else local_align
                alignment = aligner(
                    query_record.sequence,
                    target_record.sequence,
                    match_score=args.match_score,
                    mismatch_score=args.mismatch_score,
                    gap_penalty=args.gap_penalty,
                    max_cells=args.max_cells,
                )
                scoring = {
                    "model": "linear",
                    "match": args.match_score,
                    "mismatch": args.mismatch_score,
                    "gap": args.gap_penalty,
                }
            result = {
                "query_file": query_path.name,
                "query_sha256": sha256_file(query_path),
                "query_record": query_record.identifier,
                "target_file": target_path.name,
                "target_sha256": sha256_file(target_path),
                "target_record": target_record.identifier,
                "scoring": scoring,
                "alignment": alignment.to_dict(),
                "limitations": [
                    "Pairwise alignment is not proof of organism identity or clinical significance.",
                    "Exact IUPAC symbol equality is used; ambiguity-set compatibility is not inferred.",
                    "Only the first FASTA record in each input is aligned.",
                ],
            }
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0

        if args.command == "register-reference":
            record = register_reference(args.fasta, args.metadata, args.registry)
            print(json.dumps({
                "status": "registered",
                "assembly_accession": record["assembly_accession"],
                "assembly_name": record["assembly_name"],
                "fasta_sha256": record["fasta_sha256"],
                "index_path": record["index_path"],
                "contig_count": record["contig_count"],
                "total_bases": record["total_bases"],
                "taxon_id": record["taxon_id"],
                "license_or_terms": record["license_or_terms"],
                "limitations": [
                    "Only uncompressed FASTA with regular sequence line widths is indexed.",
                    "Registration records provenance metadata; it does not certify assembly authenticity or license compliance.",
                    "Synthetic example metadata is not a real biological reference assembly.",
                ],
            }, indent=2, sort_keys=True))
            return 0

        if args.command == "validate-vcf-reference":
            result = validate_vcf_reference(args.file, args.registry, args.assembly)
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0

        if args.command == "normalize-vcf":
            result = normalize_vcf_alleles(args.file, args.registry, args.assembly)
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0

        if args.command == "emit-normalized-vcf":
            result = emit_normalized_vcf(
                args.file, args.registry, args.assembly, args.output, args.provenance
            )
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0

        if args.command == "register-annotation-resource":
            result = register_annotation_resource(
                args.file, args.metadata, args.registry, args.reference_registry
            )
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0

        if args.command == "list-annotation-resources":
            print(json.dumps(load_annotation_resources(args.registry, args.reference_registry), indent=2, sort_keys=True))
            return 0

        if args.command == "inspect-annotation":
            result = inspect_annotation(
                args.file, args.format, args.reference_registry, args.assembly
            )
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0

        if args.command == "map-variants-to-features":
            result = map_vcf_variants_to_features(
                args.vcf, args.annotation, args.annotation_format,
                args.reference_registry, args.assembly_accession,
            )
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0

        if args.command == "inspect-count-matrix":
            print(json.dumps(inspect_count_matrix(args.file), indent=2, sort_keys=True))
            return 0

        if args.command == "validate-count-matrix-design":
            result = validate_count_matrix_design(
                args.matrix, args.metadata, args.condition_column, args.covariate,
                args.reference_level, args.target_level,
            )
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0

        if args.command == "meta-analyze-effects":
            print(json.dumps(run_inverse_variance_meta_analysis(args.file), indent=2, sort_keys=True))
            return 0

        if args.command == "inspect-variant-qc":
            print(json.dumps(inspect_vcf_cohort_qc(args.file), indent=2, sort_keys=True))
            return 0

        if args.command == "inspect-vcf":
            vcf_path = args.file.expanduser().resolve(strict=True)
            header, summary = inspect_vcf(vcf_path)
            result = {
                "summary": {
                    **summary.to_dict(),
                    "sha256": sha256_file(vcf_path),
                },
                "header": {
                    "metadata_lines": header.metadata_lines,
                    "contigs": sorted(header.contigs),
                    "samples": list(header.samples),
                    "info_definitions": len(header.info),
                    "format_definitions": len(header.formats),
                    "filter_definitions": sorted(header.filters),
                },
                "limitations": [
                    "This is structural VCF validation, not variant calling or biological interpretation.",
                    "Breakend ALT alleles and BGZF virtual-offset random access are not supported.",
                    "Symbolic alleles are counted but not resolved against a reference genome.",
                    "Reference genome identity, normalization, left-alignment and annotation are not checked.",
                    "VCF validity does not establish lawful access, specimen provenance or scientific validity.",
                ],
            }
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0

        if args.command == "inspect-paired-fastq":
            summary = validate_paired_fastq(args.read1, args.read2)
            print(json.dumps({
                "status": "valid",
                "summary": summary.to_dict(),
                "limitations": [
                    "Pair synchronization and header consistency do not establish read quality or biological validity.",
                    "Only sequential paired FASTQ validation is provided; no trimming, repair or reordering is attempted.",
                ],
            }, indent=2, sort_keys=True))
            return 0

        if args.command == "inspect-sequences":
            alphabet = DNA_IUPAC if args.alphabet == "dna" else RNA_IUPAC
            summary = profile_sequences(iter_sequences(args.file, args.format, alphabet=alphabet))
            result = {
                "source_file": args.file.name,
                "format": args.format,
                "alphabet": args.alphabet,
                "summary": summary,
                "limitations": [
                    "Descriptive sequence QC is not biological validation.",
                    "FASTQ quality scores are interpreted as Phred+33.",
                    "Plain and gzip-compressed inputs are supported; BGZF random access is not.",
                ]
            }
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0

    except (OSError, TypeError, ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
