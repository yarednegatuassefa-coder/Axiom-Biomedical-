from __future__ import annotations

import csv
import hashlib
import json
import platform
import random
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PIPELINE_ID = "axiom.synthetic-demonstration"
PIPELINE_VERSION = "1.0.0"
ROW_COUNT = 120


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_synthetic_demo(
    manifest: dict[str, Any], output_dir: Path, seed: int = 20261219
) -> dict[str, Any]:
    """Generate fabricated measurements and a provenance record; never reads participant data."""
    if manifest.get("data_classification") != "synthetic":
        raise ValueError("Only synthetic datasets are accepted.")
    if manifest.get("contains_direct_identifiers") or manifest.get("contains_indirect_identifiers"):
        raise ValueError("Synthetic manifest cannot declare identifiers.")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("Seed must be an integer.")

    output_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    dataset_path = output_dir / "synthetic_observations.csv"
    report_path = output_dir / "analysis_report.json"
    provenance_path = output_dir / "provenance.json"

    rows: list[dict[str, Any]] = []
    for index in range(ROW_COUNT):
        group = "A" if index % 2 == 0 else "B"
        baseline = 50.0 + rng.gauss(0, 8)
        shift = 0.0 if group == "A" else 4.0
        follow_up = baseline + shift + rng.gauss(0, 5)
        rows.append({
            "synthetic_record_id": f"SYN-{index + 1:04d}",
            "synthetic_group": group,
            "baseline_measure": round(baseline, 4),
            "follow_up_measure": round(follow_up, 4),
        })

    with dataset_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    group_a = [row["follow_up_measure"] for row in rows if row["synthetic_group"] == "A"]
    group_b = [row["follow_up_measure"] for row in rows if row["synthetic_group"] == "B"]
    report = {
        "report_type": "synthetic_software_demonstration",
        "dataset_id": manifest["dataset_id"],
        "record_count": len(rows),
        "summary": {
            "follow_up_mean_group_A": round(statistics.mean(group_a), 4),
            "follow_up_mean_group_B": round(statistics.mean(group_b), 4),
            "follow_up_sample_sd_group_A": round(statistics.stdev(group_a), 4),
            "follow_up_sample_sd_group_B": round(statistics.stdev(group_b), 4),
            "mean_difference_B_minus_A": round(statistics.mean(group_b) - statistics.mean(group_a), 4),
        },
        "interpretation": (
            "Fabricated values generated for software testing only. "
            "No inference about patients, diseases, treatment effects, or real populations is valid."
        ),
    }
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    identity = {
        "pipeline_id": PIPELINE_ID,
        "pipeline_version": PIPELINE_VERSION,
        "dataset_id": manifest["dataset_id"],
        "seed": seed,
        "row_count": ROW_COUNT,
        "dataset_sha256": _sha256(dataset_path),
        "report_sha256": _sha256(report_path),
    }
    run_id = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:20]
    provenance = {
        **identity,
        "run_id": run_id,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "runtime": {
            "python": sys.version.split()[0],
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
        },
        "inputs": {
            "manifest_dataset_id": manifest["dataset_id"],
            "manifest_classification": manifest["data_classification"],
        },
        "outputs": {
            dataset_path.name: _sha256(dataset_path),
            report_path.name: _sha256(report_path),
        },
        "limitations": [
            "Synthetic software demonstration; not biomedical evidence.",
            "No participant-level or external data were read.",
            "Hashes establish file integrity, not scientific validity.",
            "Runtime metadata may vary across machines; generated data and report are deterministic for a fixed seed.",
        ],
    }
    provenance_path.write_text(
        json.dumps(provenance, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return {"run_id": run_id, "provenance": provenance}
