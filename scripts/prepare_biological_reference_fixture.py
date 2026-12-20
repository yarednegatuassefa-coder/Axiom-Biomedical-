from __future__ import annotations

import argparse
import json
from pathlib import Path

from axiom.genomics.validation_fixture import prepare_reference_region


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Prepare a bounded, checksummed biological FASTA region candidate."
    )
    parser.add_argument("--source", type=Path, required=True, help="Local plain or gzip FASTA")
    parser.add_argument("--contig", required=True, help="Exact FASTA record identifier")
    parser.add_argument("--start", type=int, required=True, help="1-based inclusive start")
    parser.add_argument("--end", type=int, required=True, help="1-based inclusive end")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-url", required=True)
    parser.add_argument("--release", required=True)
    parser.add_argument("--license-id", required=True, help="For example CC0-1.0")
    args = parser.parse_args()
    report = prepare_reference_region(
        args.source,
        contig=args.contig,
        start=args.start,
        end=args.end,
        output_dir=args.output_dir,
        source_url=args.source_url,
        release=args.release,
        license_id=args.license_id,
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
