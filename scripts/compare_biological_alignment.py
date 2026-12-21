from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from axiom.genomics.differential_alignment import run_fasta_comparison, write_report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compare Axiom and pinned Biopython optimal alignment scores."
    )
    parser.add_argument("--query", type=Path, required=True, help="Single-record query FASTA.")
    parser.add_argument("--target", type=Path, required=True, help="Single-record target FASTA.")
    parser.add_argument(
        "--mode",
        choices=("global-linear", "local-linear", "global-affine", "local-affine"),
        default="global-linear",
    )
    parser.add_argument("--max-bases", type=int, default=10_000)
    parser.add_argument("--query-manifest", type=Path, help="Optional provenance manifest bound to query FASTA.")
    parser.add_argument("--target-manifest", type=Path, help="Optional provenance manifest bound to target FASTA.")
    parser.add_argument("--max-cells", type=int, default=1_000_000)
    parser.add_argument("--match-score", type=int, default=2)
    parser.add_argument("--mismatch-score", type=int, default=-1)
    parser.add_argument("--gap-penalty", type=int, default=-2)
    parser.add_argument("--gap-open-penalty", type=int, default=-5)
    parser.add_argument("--gap-extend-penalty", type=int, default=-1)
    parser.add_argument("--output", type=Path, required=True, help="JSON report destination.")
    args = parser.parse_args()

    try:
        report = run_fasta_comparison(
            args.query,
            args.target,
            mode=args.mode,
            max_bases=args.max_bases,
            max_cells=args.max_cells,
            query_manifest_path=args.query_manifest,
            target_manifest_path=args.target_manifest,
            match_score=args.match_score,
            mismatch_score=args.mismatch_score,
            gap_penalty=args.gap_penalty,
            gap_open_penalty=args.gap_open_penalty,
            gap_extend_penalty=args.gap_extend_penalty,
        )
        write_report(report, args.output)
    except (OSError, ValueError, TypeError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["report_status"] == "match" else 1


if __name__ == "__main__":
    raise SystemExit(main())
