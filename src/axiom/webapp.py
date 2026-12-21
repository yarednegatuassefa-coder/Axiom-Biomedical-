from __future__ import annotations

import base64
import json
import shutil
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from axiom.ai.local_research import ask_local_research_model, get_local_models
from axiom.audit import compare_runs, get_run_detail, verify_run_integrity
from axiom.cli import validate_manifest
from axiom.genomics.alignment import (
    global_align,
    global_align_affine,
    local_align,
    local_align_affine,
)
from axiom.genomics.annotation_parser import inspect_annotation
from axiom.genomics.reference import load_reference, validate_vcf_reference
from axiom.genomics.reference import register_reference as register_reference_engine
from axiom.genomics.sequence_io import DNA_IUPAC, iter_sequences
from axiom.genomics.sequence_qc import profile_sequences
from axiom.genomics.variant_features import map_vcf_variants_to_features
from axiom.genomics.variant_qc import inspect_vcf_cohort_qc
from axiom.genomics.vcf import inspect_vcf
from axiom.literature import (
    export_evidence_csv,
    import_ris,
    list_extractions,
    list_literature_searches,
    list_references,
    literature_summary,
    prisma_flow_counts,
    record_evidence_extraction,
    record_literature_search,
    record_screening_consensus,
    record_screening_decision,
    screening_conflicts,
    screening_work_queue,
)
from axiom.maturity import get_maturity_report
from axiom.meta_analysis import run_inverse_variance_meta_analysis
from axiom.omics.design import validate_count_matrix_design
from axiom.omics.matrix_qc import inspect_count_matrix
from axiom.projects import (
    add_milestone,
    create_project,
    get_project,
    link_project_resource,
    list_projects,
    record_protocol_deviation,
    save_protocol_version,
    update_milestone_status,
    update_project_status,
    verify_project_event_chain,
)
from axiom.registry import (
    build_dataset_card,
    list_datasets,
    list_runs,
    record_dataset_review,
    recover_interrupted_runs,
    register_dataset,
    sha256_file,
    verify_audit_chain,
)
from axiom.reproducibility import (
    export_experiment_package,
    rerun_workflow_from_snapshot,
    verify_workflow_snapshot,
)
from axiom.workflow import PROCESS_INSTANCE_ID, run_workflow, validate_workflow

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
WEB_ROOT = Path(__file__).resolve().parent / "web"
WORKSPACE_ROOT = Path.home() / ".axiom" / "workbench"
REFERENCE_REGISTRY = WORKSPACE_ROOT / "references.json"
DATASET_DIR = WORKSPACE_ROOT / "datasets"
WORKFLOW_FILE_LIMIT = 1024 * 1024
ALLOWED_LOCAL_HOSTS = frozenset({"127.0.0.1:8765", "localhost:8765"})
ALLOWED_LOCAL_ORIGINS = frozenset({"http://127.0.0.1:8765", "http://localhost:8765"})


def is_allowed_local_request(headers: Any) -> bool:
    """Reject DNS-rebinding and cross-origin browser requests to the loopback workbench."""
    host = (headers.get("Host") or "").lower()
    origin = headers.get("Origin")
    fetch_site = (headers.get("Sec-Fetch-Site") or "").lower()
    return (
        host in ALLOWED_LOCAL_HOSTS
        and (not origin or origin in ALLOWED_LOCAL_ORIGINS)
        and fetch_site != "cross-site"
    )


def _decode_upload(item: Any, allowed_suffixes: set[str], target: Path) -> Path:
    if not isinstance(item, dict):
        raise TypeError("Each upload must be an object with name and content_base64.")
    name = item.get("name")
    encoded = item.get("content_base64")
    if not isinstance(name, str) or not isinstance(encoded, str):
        raise TypeError("Upload name and base64 content are required.")
    suffix = Path(name).suffix.lower()
    if suffix not in allowed_suffixes:
        raise ValueError(f"Unsupported file extension {suffix!r}.")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, base64.binascii.Error) as exc:
        raise ValueError("Upload is not valid base64.") from exc
    if not raw or len(raw) > MAX_UPLOAD_BYTES:
        raise ValueError("Each file must be non-empty and no larger than 25 MiB.")
    target.write_bytes(raw)
    return target



def register_workspace_dataset(payload: dict[str, Any]) -> dict[str, Any]:
    item = payload.get("file")
    manifest = payload.get("manifest")
    if not isinstance(manifest, dict):
        raise TypeError("Dataset manifest must be a JSON object.")
    errors = validate_manifest(manifest)
    if errors:
        raise ValueError("Dataset manifest rejected: " + "; ".join(errors))
    if manifest.get("data_classification") not in {"synthetic", "public"}:
        raise ValueError("Only synthetic or public datasets can be registered in this workspace.")
    if not isinstance(item, dict):
        raise TypeError("Provide one CSV dataset file.")
    name = item.get("name", "")
    if not isinstance(name, str) or Path(name).suffix.lower() != ".csv":
        raise ValueError("The current workspace workflow supports CSV datasets only.")
    with tempfile.TemporaryDirectory(prefix="axiom-dataset-") as temporary:
        source = _decode_upload(item, {".csv"}, Path(temporary) / "dataset.csv")
        WORKSPACE_ROOT.mkdir(parents=True, exist_ok=True)
        DATASET_DIR.mkdir(parents=True, exist_ok=True)
        digest = sha256_file(source)
        persistent = DATASET_DIR / f"{digest}.csv"
        created = not persistent.exists()
        if created:
            shutil.copyfile(source, persistent)
        try:
            record = register_dataset(WORKSPACE_ROOT, manifest, persistent)
        except Exception:
            if created:
                persistent.unlink(missing_ok=True)
            raise
    return record


def execute_workspace_workflow(payload: dict[str, Any]) -> dict[str, Any]:
    workflow = payload.get("workflow")
    errors = validate_workflow(workflow)
    if errors:
        raise ValueError("Workflow rejected: " + "; ".join(errors))
    encoded = json.dumps(workflow, sort_keys=True, indent=2).encode("utf-8")
    if len(encoded) > WORKFLOW_FILE_LIMIT:
        raise ValueError("Workflow definition exceeds the 1 MiB limit.")
    with tempfile.TemporaryDirectory(prefix="axiom-workflow-") as temporary:
        workflow_path = Path(temporary) / "workflow.json"
        workflow_path.write_bytes(encoded)
        return run_workflow(WORKSPACE_ROOT, workflow, workflow_path)


def run_operation(payload: dict[str, Any]) -> dict[str, Any]:
    operation = payload.get("operation")
    uploads = payload.get("files")
    if not isinstance(uploads, list) or not 1 <= len(uploads) <= 2:
        raise ValueError("Provide one or two input files.")
    with tempfile.TemporaryDirectory(prefix="axiom-run-") as temporary:
        root = Path(temporary)
        if operation == "register_reference":
            if len(uploads) != 1:
                raise ValueError("Reference registration accepts exactly one uncompressed FASTA file.")
            metadata = payload.get("metadata")
            if not isinstance(metadata, dict):
                raise TypeError("Reference metadata must be a JSON object.")
            item = uploads[0]
            name = item.get("name", "") if isinstance(item, dict) else ""
            suffix = Path(name).suffix.lower()
            source = _decode_upload(item, {".fasta", ".fa", ".fna"}, root / ("reference" + suffix))
            WORKSPACE_ROOT.mkdir(parents=True, exist_ok=True)
            reference_dir = WORKSPACE_ROOT / "reference-files"
            reference_dir.mkdir(parents=True, exist_ok=True)
            digest = sha256_file(source)
            persistent = reference_dir / f"{digest}{suffix}"
            created = not persistent.exists()
            if created:
                shutil.copyfile(source, persistent)
            metadata_path = root / "reference-metadata.json"
            metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
            try:
                record = register_reference_engine(persistent, metadata_path, REFERENCE_REGISTRY)
            except Exception:
                if created:
                    persistent.unlink(missing_ok=True)
                raise
            return {
                "operation": operation,
                "status": "registered",
                "assembly_accession": record["assembly_accession"],
                "assembly_name": record["assembly_name"],
                "fasta_sha256": record["fasta_sha256"],
                "contig_count": record["contig_count"],
                "total_bases": record["total_bases"],
                "license_or_terms": record["license_or_terms"],
                "storage": "A persistent local copy was saved under the Axiom workbench workspace.",
                "registry_path": str(REFERENCE_REGISTRY),
                "limitations": [
                    "Reference indexing accepts uncompressed FASTA with regular sequence line widths.",
                    "This browser workflow is limited to 25 MiB uploads; use the CLI for larger reference assemblies.",
                    "Registration records provenance metadata; it does not certify assembly authenticity or license compliance."
                ],
            }
        if operation == "validate_vcf_reference":
            if len(uploads) != 1:
                raise ValueError("Reference validation accepts exactly one VCF file.")
            assembly = payload.get("assembly_accession")
            if not isinstance(assembly, str) or not assembly.strip():
                raise ValueError("Choose a registered reference assembly.")
            item = uploads[0]
            name = item.get("name", "") if isinstance(item, dict) else ""
            source = _decode_upload(item, {".vcf", ".gz"}, root / Path(name).name)
            result = validate_vcf_reference(source, REFERENCE_REGISTRY, assembly)
            return {"operation": operation, **result, "input_sha256": sha256_file(source)}
        if operation == "map_variants_to_features":
            if len(uploads) != 2:
                raise ValueError("Variant-feature mapping requires one VCF and one GFF3/GTF file.")
            assembly = payload.get("assembly_accession")
            annotation_format = payload.get("annotation_format")
            if not isinstance(assembly, str) or not assembly.strip():
                raise ValueError("Choose a registered reference assembly.")
            if annotation_format not in {"gff3", "gtf"}:
                raise ValueError("Annotation format must be gff3 or gtf.")
            vcf_item, annotation_item = uploads
            vcf_name = vcf_item.get("name", "") if isinstance(vcf_item, dict) else ""
            vcf_source = _decode_upload(vcf_item, {".vcf", ".gz"}, root / Path(vcf_name).name)
            annotation_suffix = ".gff3" if annotation_format == "gff3" else ".gtf"
            annotation_source = _decode_upload(
                annotation_item, {annotation_suffix}, root / ("annotation" + annotation_suffix)
            )
            result = map_vcf_variants_to_features(
                vcf_source, annotation_source, annotation_format, REFERENCE_REGISTRY, assembly
            )
            return {"operation": operation, **result}
        if operation == "inspect_annotation":
            if len(uploads) != 1:
                raise ValueError("Annotation inspection accepts exactly one GFF3 or GTF file.")
            assembly = payload.get("assembly_accession")
            annotation_format = payload.get("format")
            if not isinstance(assembly, str) or not assembly.strip():
                raise ValueError("Choose a registered reference assembly.")
            if annotation_format not in {"gff3", "gtf"}:
                raise ValueError("Annotation format must be gff3 or gtf.")
            item = uploads[0]
            name = item.get("name", "") if isinstance(item, dict) else ""
            source = _decode_upload(item, {".gff3", ".gff", ".gtf"}, root / Path(name).name)
            result = inspect_annotation(source, annotation_format, REFERENCE_REGISTRY, assembly)
            return {"operation": operation, **result, "input_sha256": sha256_file(source)}
        if operation == "sequence_qc":
            if len(uploads) != 1:
                raise ValueError("Sequence QC accepts exactly one FASTA or FASTQ file.")
            item = uploads[0]
            name = item.get("name", "") if isinstance(item, dict) else ""
            lowered_name = name.lower()
            compressed = lowered_name.endswith(".gz")
            sequence_name = name[:-3] if compressed else name
            suffix = Path(sequence_name).suffix.lower()
            fmt = "fastq" if suffix in {".fastq", ".fq"} else "fasta"
            allowed = {".fasta", ".fa", ".fna", ".fastq", ".fq"}
            if compressed:
                allowed.add(".gz")
            source = _decode_upload(item, allowed, root / ("input" + suffix + (".gz" if compressed else "")))
            records = iter_sequences(source, fmt, alphabet=DNA_IUPAC)
            summary = profile_sequences(records)
            return {
                "operation": operation,
                "input": {"name": Path(name).name, "sha256": sha256_file(source), "bytes": source.stat().st_size},
                "format": fmt,
                "summary": summary,
                "interpretation": "Descriptive sequence QC only. This does not establish organism identity, sample quality, biological validity or clinical significance.",
            }
        if operation == "meta_analyze_effects":
            if len(uploads) != 1:
                raise ValueError("Effect-size meta-analysis requires exactly one CSV file.")
            item = uploads[0]
            name = item.get("name", "") if isinstance(item, dict) else ""
            source = _decode_upload(item, {".csv"}, root / Path(name).name)
            return {"operation": operation, **run_inverse_variance_meta_analysis(source)}
        if operation == "validate_count_matrix_design":
            if len(uploads) != 2:
                raise ValueError("Study design validation requires one count matrix and one metadata CSV.")
            matrix_item, metadata_item = uploads
            matrix_name = matrix_item.get("name", "") if isinstance(matrix_item, dict) else ""
            metadata_name = metadata_item.get("name", "") if isinstance(metadata_item, dict) else ""
            matrix_source = _decode_upload(matrix_item, {".csv"}, root / Path(matrix_name).name)
            metadata_source = _decode_upload(metadata_item, {".csv"}, root / Path(metadata_name).name)
            covariates = payload.get("covariate_columns", [])
            if not isinstance(covariates, list):
                raise ValueError("covariate_columns must be a list of column names.")
            result = validate_count_matrix_design(
                matrix_source, metadata_source, payload.get("condition_column"),
                covariates, payload.get("reference_level"), payload.get("target_level"),
            )
            return {"operation": operation, **result}
        if operation == "inspect_count_matrix":
            if len(uploads) != 1:
                raise ValueError("Count-matrix QC accepts exactly one CSV file.")
            item = uploads[0]
            name = item.get("name", "") if isinstance(item, dict) else ""
            source = _decode_upload(item, {".csv"}, root / "count-matrix.csv")
            result = inspect_count_matrix(source)
            result["input"] = {
                "name": Path(name).name,
                "sha256": result["matrix"]["sha256"],
                "bytes": result["matrix"]["byte_size"],
            }
            return {"operation": operation, **result}
        if operation == "inspect_variant_qc":
            if len(uploads) != 1:
                raise ValueError("Cohort QC requires exactly one VCF file.")
            item = uploads[0]
            name = item.get("name", "") if isinstance(item, dict) else ""
            source = _decode_upload(item, {".vcf", ".gz"}, root / Path(name).name)
            return {"operation": operation, **inspect_vcf_cohort_qc(source)}
        if operation == "inspect_vcf":
            if len(uploads) != 1:
                raise ValueError("VCF inspection accepts exactly one VCF file.")
            item = uploads[0]
            name = item.get("name", "") if isinstance(item, dict) else ""
            source = _decode_upload(item, {".vcf", ".gz"}, root / Path(name).name)
            header, summary = inspect_vcf(source)
            return {
                "operation": operation,
                "input": {"name": Path(name).name, "sha256": sha256_file(source), "bytes": source.stat().st_size},
                "summary": summary.to_dict(),
                "header": {
                    "metadata_lines": header.metadata_lines,
                    "contigs": sorted(header.contigs),
                    "samples": list(header.samples),
                    "info_definitions": len(header.info),
                    "format_definitions": len(header.formats),
                    "filter_definitions": sorted(header.filters),
                },
                "limitations": [
                    "Structural VCF inspection only; this is not variant calling or biological interpretation.",
                    "Reference identity, REF allele compatibility, normalization and annotation are not checked here.",
                    "Breakend ALT alleles and BGZF virtual-offset random access are not supported.",
                ],
            }
        if operation == "align":
            if len(uploads) != 2:
                raise ValueError("Pairwise alignment requires exactly two FASTA files.")
            paths = []
            for index, item in enumerate(uploads):
                name = item.get("name", "") if isinstance(item, dict) else ""
                paths.append(_decode_upload(item, {".fasta", ".fa", ".fna"}, root / f"input-{index}.fa"))
            query = next(iter_sequences(paths[0], "fasta"))
            target = next(iter_sequences(paths[1], "fasta"))
            mode = payload.get("mode", "local")
            if mode not in {"global", "local"}:
                raise ValueError("Alignment mode must be global or local.")
            gap_model = payload.get("gap_model", "linear")
            if gap_model not in {"linear", "affine"}:
                raise ValueError("Gap model must be linear or affine.")
            if gap_model == "affine":
                aligner = global_align_affine if mode == "global" else local_align_affine
                scoring = {
                    "model": "affine",
                    "match": payload.get("match_score", 2),
                    "mismatch": payload.get("mismatch_score", -1),
                    "gap_open": payload.get("gap_open_penalty", -5),
                    "gap_extend": payload.get("gap_extend_penalty", -1),
                    "gap_cost_convention": "open + (length - 1) * extend",
                }
                result = aligner(
                    query.sequence,
                    target.sequence,
                    match_score=scoring["match"],
                    mismatch_score=scoring["mismatch"],
                    gap_open_penalty=scoring["gap_open"],
                    gap_extend_penalty=scoring["gap_extend"],
                    max_cells=1_000_000,
                )
            else:
                aligner = global_align if mode == "global" else local_align
                scoring = {
                    "model": "linear",
                    "match": payload.get("match_score", 2),
                    "mismatch": payload.get("mismatch_score", -1),
                    "gap": payload.get("gap_penalty", -2),
                }
                result = aligner(
                    query.sequence,
                    target.sequence,
                    match_score=scoring["match"],
                    mismatch_score=scoring["mismatch"],
                    gap_penalty=scoring["gap"],
                    max_cells=1_000_000,
                )
            return {
                "operation": operation,
                "mode": mode,
                "gap_model": gap_model,
                "scoring": scoring,
                "inputs": [
                    {"name": Path(uploads[i]["name"]).name, "record": record.identifier, "sha256": sha256_file(paths[i])}
                    for i, record in enumerate((query, target))
                ],
                "alignment": result.to_dict(),
                "limitations": [
                    "Only the first FASTA record in each file is aligned.",
                    "The selected linear or affine gap model is a deterministic reference implementation; exact IUPAC symbol equality is used.",
                    "Alignment is not proof of organism identity, pathogenicity or clinical significance.",
                ],
            }
        raise ValueError("Unknown operation. Choose sequence_qc, inspect_vcf or align.")


class Handler(BaseHTTPRequestHandler):
    server_version = "AxiomLocal"

    def version_string(self) -> str:
        return "AxiomLocal"

    def end_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def _guard_local_request(self) -> bool:
        if is_allowed_local_request(self.headers):
            return True
        self._json(403, {"error": "Only same-origin local workbench requests are accepted."})
        return False

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, indent=2, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if not self._guard_local_request():
            return
        route = urlparse(self.path).path
        parts = route.strip("/").split("/")
        if len(parts) == 4 and parts[:2] == ["api", "runs"] and parts[3] == "export":
            try:
                with tempfile.TemporaryDirectory(prefix="axiom-export-") as temporary:
                    package = Path(temporary) / "experiment.zip"
                    export_experiment_package(WORKSPACE_ROOT, parts[2], package)
                    body = package.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Content-Disposition", f'attachment; filename="axiom-experiment-{parts[2]}.zip"')
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            except (ValueError, OSError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if len(parts) == 4 and parts[:2] == ["api", "runs"] and parts[3] == "snapshot":
            try:
                self._json(200, {"snapshot": verify_workflow_snapshot(WORKSPACE_ROOT, parts[2])})
            except (ValueError, OSError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if len(parts) == 3 and parts[:2] == ["api", "runs"]:
            try:
                self._json(200, {"run": get_run_detail(WORKSPACE_ROOT, parts[2])})
            except (ValueError, OSError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if len(parts) == 4 and parts[:2] == ["api", "runs"] and parts[3] == "verify":
            try:
                self._json(200, {"verification": verify_run_integrity(WORKSPACE_ROOT, parts[2])})
            except (ValueError, OSError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if route == "/api/audit/verify":
            try:
                self._json(200, {"audit_chain": verify_audit_chain(WORKSPACE_ROOT)})
            except (ValueError, OSError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if route == "/api/ai/models":
            try:
                self._json(200, {"models": get_local_models(), "provider": "Ollama local-only"})
            except (OSError, ValueError, RuntimeError) as exc:
                self._json(503, {"error": str(exc), "models": []})
            return
        if route == "/api/projects":
            try:
                self._json(200, {"projects": list_projects(WORKSPACE_ROOT)})
            except (OSError, ValueError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if route == "/api/projects/audit/verify":
            try:
                self._json(200, {"audit_chain": verify_project_event_chain(WORKSPACE_ROOT)})
            except (OSError, ValueError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if len(parts) == 3 and parts[:2] == ["api", "projects"]:
            try:
                self._json(200, {"project": get_project(WORKSPACE_ROOT, parts[2])})
            except (OSError, ValueError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if route == "/api/literature/searches":
            try:
                self._json(200, {"searches": list_literature_searches(WORKSPACE_ROOT)})
            except (OSError, ValueError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if route == "/api/literature/conflicts":
            try:
                self._json(200, {"conflicts": screening_conflicts(WORKSPACE_ROOT)})
            except (OSError, ValueError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if route == "/api/literature/prisma":
            try:
                self._json(200, {"flow": prisma_flow_counts(WORKSPACE_ROOT)})
            except (OSError, ValueError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if route == "/api/literature/screening-queue":
            try:
                queue = screening_work_queue(WORKSPACE_ROOT)
                self._json(200, {
                    "queue": queue,
                    "counts": {
                        status: sum(1 for item in queue if item["status"] == status)
                        for status in sorted({item["status"] for item in queue})
                    },
                })
            except (OSError, ValueError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if route == "/api/literature/references":
            try:
                self._json(200, {
                    "references": list_references(WORKSPACE_ROOT),
                    "summary": literature_summary(WORKSPACE_ROOT),
                })
            except (OSError, ValueError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if route == "/api/literature/extractions":
            try:
                self._json(200, {"extractions": list_extractions(WORKSPACE_ROOT)})
            except (OSError, ValueError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if route == "/api/literature/export.csv":
            try:
                body = export_evidence_csv(WORKSPACE_ROOT).encode("utf-8-sig")
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Content-Disposition", 'attachment; filename="axiom-evidence-matrix.csv"')
                    self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            except (OSError, ValueError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if route == "/api/datasets/card":
            try:
                dataset_id = parse_qs(urlparse(self.path).query).get("dataset_id", [""])[0]
                self._json(200, {
                    "dataset_id": dataset_id,
                    "card_markdown": build_dataset_card(WORKSPACE_ROOT, dataset_id),
                })
            except (OSError, ValueError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if route == "/api/datasets":
            try:
                self._json(200, {"datasets": list_datasets(WORKSPACE_ROOT)})
            except (OSError, ValueError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if route == "/api/runs":
            try:
                self._json(200, {"runs": list_runs(WORKSPACE_ROOT)})
            except (OSError, ValueError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if route == "/api/references":
            if not REFERENCE_REGISTRY.is_file():
                self._json(200, {"references": []})
                return
            try:
                payload = json.loads(REFERENCE_REGISTRY.read_text(encoding="utf-8"))
                references = []
                for accession in sorted(payload.get("references", {})):
                    verified = load_reference(REFERENCE_REGISTRY, accession)
                    references.append({
                        "assembly_accession": accession,
                        "assembly_name": verified["assembly_name"],
                        "organism": verified["organism"],
                        "taxon_id": verified["taxon_id"],
                        "contig_count": verified["contig_count"],
                        "total_bases": verified["total_bases"],
                        "fasta_sha256": verified["fasta_sha256"],
                    })
                self._json(200, {"references": references})
            except (OSError, ValueError, TypeError, KeyError) as exc:
                self._json(400, {"error": str(exc)})
            return
        if route == "/api/maturity":
            self._json(200, get_maturity_report())
            return
        if route == "/api/status":
            self._json(200, {
                "name": "Axiom Research Workbench",
                "version": "0.1.0",
                "runtime": "local",
                "bind": "127.0.0.1",
                "modules": [
                    {"id": "sequence_qc", "name": "Sequence QC", "status": "Operational", "scope": "FASTA/FASTQ structural validation and descriptive metrics"},
                    {"id": "inspect_vcf", "name": "Variant File Inspector", "status": "Operational", "scope": "VCF structural validation and header summary"},
                    {"id": "align", "name": "Pairwise Alignment", "status": "Operational", "scope": "First-record global/local reference alignment"},
                    {"id": "reference", "name": "Reference Registry", "status": "Operational", "scope": "Register small FASTA assemblies, verify checksums and validate VCF REF alleles"},
                    {"id": "annotation", "name": "Annotation Inspector", "status": "Operational", "scope": "GFF3/GTF structural and coordinate inspection against registered assemblies"},
                    {"id": "benchmarks", "name": "Benchmark Centre", "status": "CLI/CI reports", "scope": "Synthetic differential benchmarks; not biological validation"},
                    {"id": "research_workspace", "name": "Research Workspace", "status": "Operational", "scope": "Register synthetic/public CSV datasets, inspect registry and execute allowlisted CSV profiling workflows"},
                    {"id": "effect_size_meta_analysis", "name": "Effect-Size Meta-Analysis", "status": "Operational", "scope": "Inverse-variance fixed-effect and DerSimonian-Laird random-effects pooling for comparable study estimates; human review of assumptions required"},
                    {"id": "literature", "name": "Literature & Evidence Workspace", "status": "Operational", "scope": "RIS ingestion, search logs, reviewer conflict adjudication, PRISMA-style flow counts, source-anchored extraction and CSV export"},
                    {"id": "omics_matrix_qc", "name": "Omics Count Matrix QC", "status": "Operational", "scope": "Validate non-negative integer gene-by-sample count matrices and calculate descriptive library-size, detection and variability metrics"},
                    {"id": "omics_design_validation", "name": "Omics Study Design Validation", "status": "Operational", "scope": "Match count matrix and metadata samples, validate categorical contrasts and detect rank-deficient/confounded designs; no inference"},
                    {"id": "variant_feature_overlap", "name": "Variant-to-Feature Overlap", "status": "Operational", "scope": "Reference-validated VCF allele coordinate overlap with GFF3/GTF gene, transcript, exon and CDS features; no consequence prediction"},
                    {"id": "variant_cohort_qc", "name": "Variant Cohort QC", "status": "Operational", "scope": "Descriptive genotype call rates, allele frequencies, sample heterozygosity and transition/transversion metrics; no automated filtering"},
                    {"id": "project_governance", "name": "Project & Protocol Governance", "status": "Operational", "scope": "Project registry, immutable protocol versions, resource links, milestones, deviations and hash-linked local event history"},
                    {"id": "local_scientific_ai", "name": "Local Scientific AI Assistant", "status": "Optional", "scope": "Ollama localhost-only evidence retrieval, structured synthesis drafts and quote-string citation checks"}
                ],
                "safety": "Local-only interface. Analysis uploads are processed in temporary directories and deleted after each run. Explicitly registered reference FASTA and synthetic/public CSV dataset files are retained locally with checksums. Do not upload identifiable, restricted, confidential or unauthorized data."
            })
            return
        if route == "/" or route == "/index.html":
            page = WEB_ROOT / "index.html"
            if not page.is_file():
                self.send_error(500, "Workbench interface asset is missing.")
                return
            body = page.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'; object-src 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)

    def do_POST(self) -> None:
        if not self._guard_local_request():
            return
        route = urlparse(self.path).path
        if route not in {"/api/run", "/api/datasets", "/api/datasets/review", "/api/workflows/validate", "/api/workflows/run", "/api/runs/compare", "/api/runs/rerun", "/api/literature/import-ris", "/api/literature/screen", "/api/literature/extract", "/api/literature/search-log", "/api/literature/consensus", "/api/projects/create", "/api/projects/protocol", "/api/projects/link", "/api/projects/milestone", "/api/projects/milestone/status", "/api/projects/deviation", "/api/projects/status", "/api/ai/ask"}:
            self.send_error(404)
            return
        length = self.headers.get("Content-Length")
        if not length or not length.isdigit() or int(length) > (2 * (((MAX_UPLOAD_BYTES + 2) // 3) * 4) + 1024 * 1024):
            self._json(413, {"error": "Request too large. Maximum is 25 MiB per file."})
            return
        if self.headers.get("Content-Type", "").split(";", 1)[0] != "application/json":
            self._json(415, {"error": "Use application/json."})
            return
        try:
            payload = json.loads(self.rfile.read(int(length)))
            if not isinstance(payload, dict):
                raise TypeError("Request body must be a JSON object.")
            if route == "/api/ai/ask":
                result = ask_local_research_model(
                    WORKSPACE_ROOT, payload.get("model"), payload.get("question"),
                    payload.get("limit", 5),
                )
            elif route == "/api/projects/create":
                result = create_project(
                    WORKSPACE_ROOT, payload.get("project_id"), payload.get("title"),
                    payload.get("research_question"), payload.get("description"), payload.get("owner"),
                )
            elif route == "/api/projects/protocol":
                result = save_protocol_version(
                    WORKSPACE_ROOT, payload.get("project_id"), payload.get("protocol"),
                    payload.get("created_by"), payload.get("change_reason"),
                )
            elif route == "/api/projects/link":
                result = link_project_resource(
                    WORKSPACE_ROOT, payload.get("project_id"), payload.get("resource_type"),
                    payload.get("resource_id"), payload.get("note", ""),
                )
            elif route == "/api/projects/milestone":
                result = add_milestone(
                    WORKSPACE_ROOT, payload.get("project_id"), payload.get("title"),
                    payload.get("description"), payload.get("due_date", ""), payload.get("owner"),
                )
            elif route == "/api/projects/milestone/status":
                result = update_milestone_status(
                    WORKSPACE_ROOT, payload.get("milestone_id"), payload.get("status"),
                )
            elif route == "/api/projects/deviation":
                result = record_protocol_deviation(
                    WORKSPACE_ROOT, payload.get("project_id"), payload.get("protocol_version"),
                    payload.get("description"), payload.get("rationale"),
                    payload.get("impact_assessment"), payload.get("recorded_by"),
                    payload.get("approved_by", ""),
                )
            elif route == "/api/projects/status":
                result = update_project_status(
                    WORKSPACE_ROOT, payload.get("project_id"), payload.get("status"),
                )
            elif route == "/api/literature/import-ris":
                ris_text = payload.get("ris_text")
                if not isinstance(ris_text, str):
                    raise TypeError("RIS content must be text.")
                result = import_ris(WORKSPACE_ROOT, ris_text, payload.get("source_name", "literature.ris"))
            elif route == "/api/literature/search-log":
                result = record_literature_search(
                    WORKSPACE_ROOT, payload.get("database_name"), payload.get("query_text"),
                    payload.get("search_date"), payload.get("retrieved_count"),
                    payload.get("searched_by"), payload.get("export_file_name", ""),
                    payload.get("export_sha256", ""), payload.get("notes", ""),
                )
            elif route == "/api/literature/consensus":
                result = record_screening_consensus(
                    WORKSPACE_ROOT, payload.get("reference_id"), payload.get("stage"),
                    payload.get("decision"), payload.get("reason"), payload.get("adjudicator"),
                )
            elif route == "/api/literature/screen":
                result = record_screening_decision(
                    WORKSPACE_ROOT, payload.get("reference_id"), payload.get("stage"),
                    payload.get("decision"), payload.get("reason", ""), payload.get("reviewer"),
                )
            elif route == "/api/literature/extract":
                result = record_evidence_extraction(
                    WORKSPACE_ROOT, payload.get("reference_id"), payload.get("fields"),
                    payload.get("evidence_location"), payload.get("verbatim_excerpt"),
                    payload.get("extractor"), payload.get("verification_status", "draft"),
                )
            elif route == "/api/runs/compare":
                result = compare_runs(WORKSPACE_ROOT, payload.get("left_run_id"), payload.get("right_run_id"))
            elif route == "/api/runs/rerun":
                result = rerun_workflow_from_snapshot(WORKSPACE_ROOT, payload.get("run_id"))
            elif route == "/api/datasets/review":
                result = record_dataset_review(
                    WORKSPACE_ROOT,
                    payload.get("dataset_id"),
                    source_verified=payload.get("source_verified"),
                    license_verified=payload.get("license_verified"),
                    use_scope_verified=payload.get("use_scope_verified"),
                    source_evidence_reference=payload.get("source_evidence_reference"),
                    license_evidence_reference=payload.get("license_evidence_reference"),
                    reviewer=payload.get("reviewer"),
                    rationale=payload.get("rationale"),
                )
            elif route == "/api/datasets":
                result = register_workspace_dataset(payload)
            elif route == "/api/workflows/validate":
                errors = validate_workflow(payload.get("workflow"))
                result = {"valid": not errors, "errors": errors}
                if errors:
                    self._json(400, {"ok": False, "result": result})
                    return
            elif route == "/api/workflows/run":
                result = execute_workspace_workflow(payload)
            else:
                result = run_operation(payload)
            self._json(200, {"ok": True, "result": result})
        except (ValueError, TypeError, KeyError, OSError, RuntimeError) as exc:
            self._json(400, {"ok": False, "error": str(exc)})
        except Exception:  # noqa: BLE001 - prevent internal exception details leaking to the browser
            self._json(500, {"ok": False, "error": "The analysis failed unexpectedly. Check the local terminal for diagnostic details."})

    def log_message(self, format: str, *args: Any) -> None:
        print("[Axiom] " + format % args)


def main() -> None:
    recovered = recover_interrupted_runs(WORKSPACE_ROOT, PROCESS_INSTANCE_ID)
    if recovered:
        print(f"Recovered {len(recovered)} prior workflow run(s): {recovered}")
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    print("Axiom Research Workbench: http://127.0.0.1:8765")
    print("Local-only server. Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Axiom Research Workbench.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
