from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from statistics import mean, median
from collections.abc import Iterable

from axiom.genomics.sequence_io import SequenceRecord

UNAMBIGUOUS_DNA = frozenset("ACGT")
AMBIGUOUS_DNA = frozenset("RYSWKMBDHVN")


@dataclass(frozen=True, slots=True)
class SequenceQC:
    identifier: str
    length: int
    gc_count: int
    gc_percent: float | None
    ambiguous_count: int
    n_count: int
    gap_count: int
    a_count: int
    c_count: int
    g_count: int
    t_count: int
    u_count: int
    mean_phred: float | None
    median_phred: float | None
    q20_fraction: float | None
    q30_fraction: float | None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def profile_sequence(record: SequenceRecord) -> SequenceQC:
    sequence = record.sequence.upper()
    counts = Counter(sequence)
    gc_count = counts["G"] + counts["C"]
    unambiguous_count = sum(counts[base] for base in "ACGTU")
    qualities = record.qualities
    if qualities is None:
        mean_phred = median_phred = q20_fraction = q30_fraction = None
    else:
        if len(qualities) != len(sequence):
            raise ValueError(f"Quality length mismatch for record {record.identifier!r}.")
        mean_phred = float(mean(qualities))
        median_phred = float(median(qualities))
        q20_fraction = sum(score >= 20 for score in qualities) / len(qualities)
        q30_fraction = sum(score >= 30 for score in qualities) / len(qualities)
    return SequenceQC(
        identifier=record.identifier,
        length=len(sequence),
        gc_count=gc_count,
        gc_percent=(100.0 * gc_count / unambiguous_count) if unambiguous_count else None,
        ambiguous_count=sum(counts[base] for base in AMBIGUOUS_DNA),
        n_count=counts["N"],
        gap_count=counts["-"],
        a_count=counts["A"],
        c_count=counts["C"],
        g_count=counts["G"],
        t_count=counts["T"],
        u_count=counts["U"],
        mean_phred=mean_phred,
        median_phred=median_phred,
        q20_fraction=q20_fraction,
        q30_fraction=q30_fraction,
    )


def profile_sequences(records: Iterable[SequenceRecord]) -> dict[str, object]:
    """Summarise sequence records without retaining full sequence strings."""
    count = 0
    total_bases = 0
    total_gc = 0
    total_unambiguous = 0
    total_ambiguous = 0
    total_gaps = 0
    minimum_length: int | None = None
    maximum_length = 0
    ids: set[str] = set()
    duplicate_ids: set[str] = set()
    for record in records:
        if record.identifier in ids:
            duplicate_ids.add(record.identifier)
        ids.add(record.identifier)
        qc = profile_sequence(record)
        count += 1
        total_bases += qc.length
        total_gc += qc.gc_count
        total_unambiguous += qc.a_count + qc.c_count + qc.g_count + qc.t_count + qc.u_count
        total_ambiguous += qc.ambiguous_count
        total_gaps += qc.gap_count
        minimum_length = qc.length if minimum_length is None else min(minimum_length, qc.length)
        maximum_length = max(maximum_length, qc.length)
    if not count:
        raise ValueError("Cannot profile an empty sequence collection.")
    return {
        "record_count": count,
        "total_bases": total_bases,
        "mean_length": total_bases / count,
        "minimum_length": minimum_length,
        "maximum_length": maximum_length,
        "gc_percent": (100.0 * total_gc / total_unambiguous) if total_unambiguous else None,
        "ambiguous_bases": total_ambiguous,
        "gap_bases": total_gaps,
        "duplicate_identifiers": sorted(duplicate_ids),
    }
