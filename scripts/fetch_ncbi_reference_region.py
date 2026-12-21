from __future__ import annotations

import argparse
import json
from pathlib import Path

from axiom.genomics.ncbi_fetch import fetch_ncbi_reference_region


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fetch one bounded, versioned NCBI nucleotide region and provenance."
    )
    parser.add_argument("--accession-version", required=True, help="For example NC_000913.3")
    parser.add_argument("--start", type=int, required=True, help="1-based inclusive start")
    parser.add_argument("--end", type=int, required=True, help="1-based inclusive end")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--email", help="Optional contact email included in EFetch request (recommended by NCBI)")
    parser.add_argument("--max-bases", type=int, default=10_000)
    args = parser.parse_args()
    report = fetch_ncbi_reference_region(
        args.accession_version,
        start=args.start,
        end=args.end,
        output_dir=args.output_dir,
        email=args.email,
        max_bases=args.max_bases,
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
