from __future__ import annotations

import base64
import json
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from axiom.genomics.alignment import global_align, local_align
from axiom.genomics.sequence_io import DNA_IUPAC, iter_sequences
from axiom.genomics.sequence_qc import profile_sequences
from axiom.genomics.vcf import inspect_vcf
from axiom.registry import sha256_file

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
WEB_ROOT = Path(__file__).resolve().parent / "web"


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


def run_operation(payload: dict[str, Any]) -> dict[str, Any]:
    operation = payload.get("operation")
    uploads = payload.get("files")
    if not isinstance(uploads, list) or not 1 <= len(uploads) <= 2:
        raise ValueError("Provide one or two input files.")
    with tempfile.TemporaryDirectory(prefix="axiom-run-") as temporary:
        root = Path(temporary)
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
            aligner = global_align if mode == "global" else local_align
            result = aligner(query.sequence, target.sequence, max_cells=1_000_000)
            return {
                "operation": operation,
                "mode": mode,
                "inputs": [
                    {"name": Path(uploads[i]["name"]).name, "record": record.identifier, "sha256": sha256_file(paths[i])}
                    for i, record in enumerate((query, target))
                ],
                "alignment": result.to_dict(),
                "limitations": [
                    "Only the first FASTA record in each file is aligned.",
                    "Reference implementation uses linear gap costs and exact IUPAC symbol matching.",
                    "Alignment is not proof of organism identity, pathogenicity or clinical significance.",
                ],
            }
        raise ValueError("Unknown operation. Choose sequence_qc, inspect_vcf or align.")


class Handler(BaseHTTPRequestHandler):
    server_version = "AxiomLocal/0.1"

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, indent=2, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        route = urlparse(self.path).path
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
                    {"id": "reference", "name": "Reference Registry", "status": "CLI only", "scope": "Assembly registration and reference-bound validation"},
                    {"id": "annotation", "name": "Annotation Inspector", "status": "CLI only", "scope": "GFF3/GTF inspection against registered assemblies"},
                    {"id": "benchmarks", "name": "Benchmark Centre", "status": "CLI/CI reports", "scope": "Synthetic differential benchmarks; not biological validation"},
                    {"id": "research_workspace", "name": "Research Workspace", "status": "CLI only", "scope": "SQLite registry and allowlisted workflow runner"}
                ],
                "safety": "Local-only interface. Uploaded files are processed in temporary directories and deleted after each run. Do not upload identifiable, restricted, confidential or unauthorized data."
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
        if urlparse(self.path).path != "/api/run":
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
            self._json(200, {"ok": True, "result": run_operation(payload)})
        except (ValueError, TypeError, KeyError, OSError) as exc:
            self._json(400, {"ok": False, "error": str(exc)})
        except Exception:  # noqa: BLE001 - prevent internal exception details leaking to the browser
            self._json(500, {"ok": False, "error": "The analysis failed unexpectedly. Check the local terminal for diagnostic details."})

    def log_message(self, format: str, *args: Any) -> None:
        print("[Axiom] " + format % args)


def main() -> None:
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
