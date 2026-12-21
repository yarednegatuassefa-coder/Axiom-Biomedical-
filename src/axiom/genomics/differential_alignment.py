from __future__ import annotations

import hashlib
import importlib.metadata
import json
from pathlib import Path
from typing import Any

from axiom.genomics.alignment import (
    global_align,
    global_align_affine,
    local_align,
    local_align_affine,
)
from axiom.genomics.sequence_io import DNA_IUPAC


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_single_fasta(path: Path, *, label: str, max_bases: int = 10_000) -> tuple[str, str]:
    """Read one uncompressed, single-record FASTA sequence with a strict size bound."""
    path = path.expanduser().resolve(strict=True)
    if not path.is_file():
        raise ValueError(f"{label} FASTA must be a regular file.")
    identifier: str | None = None
    chunks: list[str] = []
    length = 0
    with path.open("rt", encoding="utf-8") as stream:
        for line_number, raw in enumerate(stream, start=1):
            line = raw.strip()
            if not line or line.startswith(";"):
                continue
            if line.startswith(">"):
                if identifier is not None:
                    raise ValueError(f"{label} FASTA must contain exactly one record.")
                identifier = line[1:].strip().split(maxsplit=1)[0] if line[1:].strip() else ""
                if not identifier:
                    raise ValueError(f"{label} FASTA has an empty identifier at line {line_number}.")
                continue
            if identifier is None:
                raise ValueError(f"{label} FASTA sequence appears before its header.")
            sequence_line = "".join(line.split()).upper()
            invalid = sorted(set(sequence_line) - (DNA_IUPAC - {"-"}))
            if invalid:
                raise ValueError(f"{label} FASTA contains unsupported symbols: {', '.join(invalid)}")
            length += len(sequence_line)
            if length > max_bases:
                raise ValueError(
                    f"{label} FASTA exceeds the {max_bases:,}-base safety limit."
                )
            chunks.append(sequence_line)
    sequence = "".join(chunks)
    if identifier is None or not sequence:
        raise ValueError(f"{label} FASTA must contain one non-empty sequence record.")
    return identifier, sequence


def _configure_biopython(mode: str, scoring: dict[str, int]) -> Any:
    try:
        from Bio.Align import PairwiseAligner
    except ImportError as exc:
        raise RuntimeError(
            "Biopython is required only for this optional validation harness; "
            "install the pinned validation dependency with: pip install biopython==1.85"
        ) from exc

    aligner = PairwiseAligner()
    aligner.mode = "global" if mode.startswith("global") else "local"
    aligner.match_score = scoring["match_score"]
    aligner.mismatch_score = scoring["mismatch_score"]
    if mode.endswith("linear"):
        penalty = scoring["gap_penalty"]
        for side in ("target", "query"):
            for end in ("left", "internal", "right"):
                setattr(aligner, f"{side}_{end}_open_gap_score", penalty)
                setattr(aligner, f"{side}_{end}_extend_gap_score", penalty)
    else:
        for side in ("target", "query"):
            for end in ("left", "internal", "right"):
                setattr(
                    aligner,
                    f"{side}_{end}_open_gap_score",
                    scoring["gap_open_penalty"],
                )
                setattr(
                    aligner,
                    f"{side}_{end}_extend_gap_score",
                    scoring["gap_extend_penalty"],
                )
    return aligner


def compare_alignment_scores(
    query: str,
    target: str,
    *,
    mode: str = "global-linear",
    match_score: int = 2,
    mismatch_score: int = -1,
    gap_penalty: int = -2,
    gap_open_penalty: int = -5,
    gap_extend_penalty: int = -1,
    max_cells: int = 1_000_000,
) -> dict[str, object]:
    """Compare optimal alignment scores; this does not compare paths or establish truth."""
    valid_modes = {"global-linear", "local-linear", "global-affine", "local-affine"}
    if mode not in valid_modes:
        raise ValueError(f"mode must be one of: {', '.join(sorted(valid_modes))}")
    scoring: dict[str, int] = {
        "match_score": match_score,
        "mismatch_score": mismatch_score,
        "gap_penalty": gap_penalty,
        "gap_open_penalty": gap_open_penalty,
        "gap_extend_penalty": gap_extend_penalty,
    }
    if any(type(value) is not int for value in scoring.values()):
        raise TypeError("All scoring parameters must be integers.")
    if type(max_cells) is not int or max_cells < 1:
        raise ValueError("max_cells must be a positive integer.")
    if (len(query) + 1) * (len(target) + 1) > max_cells:
        raise ValueError("Input exceeds the configured dynamic-programming cell limit.")

    local = mode.startswith("local")
    affine = mode.endswith("affine")
    if affine:
        axiom_result = (
            local_align_affine if local else global_align_affine
        )(
            query,
            target,
            match_score=match_score,
            mismatch_score=mismatch_score,
            gap_open_penalty=gap_open_penalty,
            gap_extend_penalty=gap_extend_penalty,
            max_cells=max_cells,
        )
    else:
        axiom_result = (local_align if local else global_align)(
            query,
            target,
            match_score=match_score,
            mismatch_score=mismatch_score,
            gap_penalty=gap_penalty,
            max_cells=max_cells,
        )

    aligner = _configure_biopython(mode, scoring)
    biopython_score = float(aligner.score(query, target))
    axiom_score = float(axiom_result.score)
    difference = axiom_score - biopython_score
    return {
        "mode": mode,
        "scoring": scoring,
        "max_cells": max_cells,
        "axiom": {"algorithm": axiom_result.algorithm, "score": axiom_score},
        "biopython": {
            "version": importlib.metadata.version("biopython"),
            "algorithm": "Bio.Align.PairwiseAligner",
            "score": biopython_score,
        },
        "comparison": {
            "metric": "optimal_alignment_score_only",
            "difference": difference,
            "tolerance": 1e-9,
            "status": "match" if abs(difference) <= 1e-9 else "score_mismatch",
        },
        "limitations": [
            "Score agreement is not biological validation or proof of algorithmic correctness.",
            "Only optimal scores are compared; traceback paths and tie-breaking are not compared.",
            "Biopython is an independent implementation, not an experimental biological truth set.",
            "Exact IUPAC symbol equality is used; ambiguity compatibility is not inferred.",
            "Reverse-complement search, banded alignment, and sequences above the cell limit are not covered.",
        ],
    }


def load_fixture_manifest(manifest_path: Path, fasta_path: Path) -> dict[str, object]:
    """Verify a fixture manifest is bound to the exact FASTA bytes being compared."""
    manifest_path = manifest_path.expanduser().resolve(strict=True)
    fasta_path = fasta_path.expanduser().resolve(strict=True)
    if not manifest_path.is_file() or not fasta_path.is_file():
        raise ValueError("Manifest and FASTA inputs must be regular files.")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid fixture manifest JSON: {exc}") from exc
    if not isinstance(manifest, dict):
        raise ValueError("Fixture manifest root must be a JSON object.")
    derived = manifest.get("derived_file")
    if not isinstance(derived, dict):
        raise ValueError("Fixture manifest must contain derived_file metadata.")
    if derived.get("path") != fasta_path.name:
        raise ValueError("Manifest derived_file.path does not match the FASTA filename.")
    expected_hash = derived.get("sha256")
    actual_hash = sha256_file(fasta_path)
    if not isinstance(expected_hash, str) or expected_hash != actual_hash:
        raise ValueError("Fixture manifest SHA-256 does not match the FASTA bytes.")
    source = manifest.get("source")
    interval = manifest.get("interval")
    if not isinstance(source, dict) or not isinstance(interval, dict):
        raise ValueError("Fixture manifest must include source and interval objects.")
    return {
        "manifest_path_name": manifest_path.name,
        "fixture_status": manifest.get("fixture_status"),
        "source": source,
        "interval": interval,
        "derived_file": derived,
        "manifest_sha256": sha256_file(manifest_path),
    }


def run_fasta_comparison(
    query_path: Path,
    target_path: Path,
    *,
    mode: str = "global-linear",
    max_bases: int = 10_000,
    max_cells: int = 1_000_000,
    query_manifest_path: Path | None = None,
    target_manifest_path: Path | None = None,
    **scoring: int,
) -> dict[str, object]:
    query_id, query = read_single_fasta(query_path, label="Query", max_bases=max_bases)
    target_id, target = read_single_fasta(target_path, label="Target", max_bases=max_bases)
    result = compare_alignment_scores(
        query, target, mode=mode, max_cells=max_cells, **scoring
    )
    result["inputs"] = {
        "query": {
            "record_id": query_id,
            "path_name": query_path.name,
            "length": len(query),
            "sha256": sha256_file(query_path),
        },
        "target": {
            "record_id": target_id,
            "path_name": target_path.name,
            "length": len(target),
            "sha256": sha256_file(target_path),
        },
    }
    result["provenance"] = {}
    if query_manifest_path is not None:
        result["provenance"]["query"] = load_fixture_manifest(query_manifest_path, query_path)
    if target_manifest_path is not None:
        result["provenance"]["target"] = load_fixture_manifest(target_manifest_path, target_path)
    result["report_status"] = result["comparison"]["status"]
    return result


def write_report(report: dict[str, object], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
