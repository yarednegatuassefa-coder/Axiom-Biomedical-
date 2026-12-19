from __future__ import annotations

import itertools
import json
from dataclasses import asdict, dataclass

from Bio import __version__ as biopython_version
from Bio.Align import PairwiseAligner

from axiom.genomics.alignment import (
    global_align,
    global_align_affine,
    local_align,
    local_align_affine,
)


@dataclass(frozen=True)
class ScoringCase:
    name: str
    match: int
    mismatch: int
    gap_open: int
    gap_extend: int


SCORING_CASES = (
    ScoringCase("linear", 2, -1, -2, -2),
    ScoringCase("affine", 2, -1, -5, -1),
)


def _sequences() -> list[str]:
    return [
        "".join(bases)
        for length in range(1, 6)
        for bases in itertools.product("AC", repeat=length)
    ]


def run_benchmark() -> dict[str, object]:
    sequences = _sequences()
    comparisons = 0
    mismatches: list[dict[str, object]] = []

    for scoring in SCORING_CASES:
        for mode in ("global", "local"):
            aligner = PairwiseAligner()
            aligner.mode = mode
            aligner.match_score = scoring.match
            aligner.mismatch_score = scoring.mismatch
            aligner.open_gap_score = scoring.gap_open
            aligner.extend_gap_score = scoring.gap_extend

            if scoring.name == "linear":
                axiom_aligner = global_align if mode == "global" else local_align
                axiom_kwargs = {
                    "match_score": scoring.match,
                    "mismatch_score": scoring.mismatch,
                    "gap_penalty": scoring.gap_open,
                }
            else:
                axiom_aligner = (
                    global_align_affine if mode == "global" else local_align_affine
                )
                axiom_kwargs = {
                    "match_score": scoring.match,
                    "mismatch_score": scoring.mismatch,
                    "gap_open_penalty": scoring.gap_open,
                    "gap_extend_penalty": scoring.gap_extend,
                }

            for query in sequences:
                for target in sequences:
                    expected = float(aligner.score(target, query))
                    observed = axiom_aligner(query, target, **axiom_kwargs).score
                    comparisons += 1
                    if abs(expected - observed) > 1e-9:
                        mismatches.append({
                            "model": scoring.name,
                            "mode": mode,
                            "query": query,
                            "target": target,
                            "axiom_score": observed,
                            "biopython_score": expected,
                        })
                        if len(mismatches) >= 20:
                            break
                if len(mismatches) >= 20:
                    break
            if len(mismatches) >= 20:
                break
        if len(mismatches) >= 20:
            break

    report = {
        "benchmark": "axiom-pairwise-alignment-differential",
        "biopython_version": biopython_version,
        "sequence_alphabet": "AC",
        "maximum_sequence_length": 5,
        "sequence_count": len(sequences),
        "comparisons": comparisons,
        "scoring_cases": [asdict(case) for case in SCORING_CASES],
        "gap_cost_convention": "open + (length - 1) * extend",
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
        "status": "passed" if not mismatches else "failed",
        "scope": [
            "Exhaustive short synthetic sequences only.",
            "Scores are compared; tied traceback paths may differ.",
            "This is algorithmic differential testing, not biological validation.",
        ],
    }
    if mismatches:
        raise AssertionError(json.dumps(report, indent=2, sort_keys=True))
    return report


if __name__ == "__main__":
    print(json.dumps(run_benchmark(), indent=2, sort_keys=True))
