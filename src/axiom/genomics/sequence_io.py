from __future__ import annotations

import gzip
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

DNA_IUPAC = frozenset("ACGTRYSWKMBDHVN-")
RNA_IUPAC = frozenset("ACGURYSWKMBDHVN-")
VALID_FORMATS = frozenset({"fasta", "fastq"})


@dataclass(frozen=True, slots=True)
class SequenceRecord:
    """One parsed nucleotide sequence; quality values are Phred+33 scores."""

    identifier: str
    description: str
    sequence: str
    qualities: tuple[int, ...] | None = None

    @property
    def length(self) -> int:
        return len(self.sequence)


@dataclass(frozen=True, slots=True)
class PairedFastqSummary:
    """Streaming integrity summary for a synchronized pair of FASTQ files."""

    read_pairs: int
    read1_bases: int
    read2_bases: int
    read1_path: str
    read2_path: str

    def to_dict(self) -> dict[str, int | str]:
        return {
            "read_pairs": self.read_pairs,
            "read1_bases": self.read1_bases,
            "read2_bases": self.read2_bases,
            "read1_path": self.read1_path,
            "read2_path": self.read2_path,
        }


def _normalise_sequence(sequence: str, *, alphabet: str, record_id: str) -> str:
    cleaned = "".join(sequence.split()).upper().replace(".", "-")
    invalid = sorted(set(cleaned) - set(alphabet))
    if invalid:
        raise ValueError(
            f"Record {record_id!r} contains invalid nucleotide symbols: {', '.join(invalid)}"
        )
    if not cleaned:
        raise ValueError(f"Record {record_id!r} has an empty sequence.")
    return cleaned


def _header(line: str, marker: str, line_number: int) -> tuple[str, str]:
    if not line.startswith(marker):
        raise ValueError(f"Expected {marker!r} header at line {line_number}.")
    description = line[1:].strip()
    if not description:
        raise ValueError(f"Empty sequence header at line {line_number}.")
    identifier = description.split(maxsplit=1)[0]
    return identifier, description


def iter_fasta(
    handle: TextIO, *, alphabet: str = DNA_IUPAC
) -> Iterator[SequenceRecord]:
    """Stream multiline FASTA records from an already-open text handle."""
    identifier: str | None = None
    description = ""
    chunks: list[str] = []
    line_number = 0

    for raw_line in handle:
        line_number += 1
        line = raw_line.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith(">"):
            if identifier is not None:
                yield SequenceRecord(
                    identifier, description,
                    _normalise_sequence("".join(chunks), alphabet=alphabet, record_id=identifier)
                )
            identifier, description = _header(line, ">", line_number)
            chunks = []
        else:
            if identifier is None:
                raise ValueError(f"Sequence data before first FASTA header at line {line_number}.")
            chunks.append(line)

    if identifier is None:
        raise ValueError("No FASTA records found.")
    yield SequenceRecord(
        identifier, description,
        _normalise_sequence("".join(chunks), alphabet=alphabet, record_id=identifier)
    )


def iter_fastq(
    handle: TextIO, *, alphabet: str = DNA_IUPAC
) -> Iterator[SequenceRecord]:
    """Stream FASTQ records, supporting wrapped sequence and quality lines.

    Quality strings are interpreted as Phred+33. The parser validates printable
    FASTQ quality characters and exact sequence/quality length agreement.
    """
    line_number = 0
    while True:
        raw_header = handle.readline()
        if raw_header == "":
            return
        line_number += 1
        header_line = raw_header.strip()
        if not header_line:
            continue
        identifier, description = _header(header_line, "@", line_number)

        sequence_chunks: list[str] = []
        while True:
            raw = handle.readline()
            if raw == "":
                raise ValueError(f"Truncated FASTQ record {identifier!r}: missing '+' separator.")
            line_number += 1
            line = raw.strip()
            if line.startswith("+"):
                break
            if not line:
                continue
            sequence_chunks.append(line)

        sequence = _normalise_sequence(
            "".join(sequence_chunks), alphabet=alphabet, record_id=identifier
        )
        quality_chars: list[str] = []
        quality_length = 0
        while quality_length < len(sequence):
            raw = handle.readline()
            if raw == "":
                raise ValueError(f"Truncated FASTQ quality string for record {identifier!r}.")
            line_number += 1
            quality = raw.rstrip("\\r\\n")
            quality_chars.append(quality)
            quality_length += len(quality)
        if quality_length != len(sequence):
            raise ValueError(
                f"FASTQ quality length mismatch for {identifier!r}: "
                f"{quality_length} qualities for {len(sequence)} bases."
            )
        encoded = "".join(quality_chars)
        if any(ord(char) < 33 or ord(char) > 126 for char in encoded):
            raise ValueError(f"FASTQ record {identifier!r} contains invalid Phred+33 characters.")
        yield SequenceRecord(
            identifier, description, sequence,
            tuple(ord(char) - 33 for char in encoded)
        )


@contextmanager
def _open_text(path: Path) -> Iterator[TextIO]:
    """Open plain or gzip-compressed text, detecting compression by file magic.

    Python's gzip reader supports sequential concatenated gzip members, including
    BGZF block streams. This is not BGZF virtual-offset/random-access support.
    """
    with path.open("rb") as probe:
        compressed = probe.read(2) == b"\\x1f\\x8b"
    opener = gzip.open if compressed else open
    with opener(path, "rt", encoding="utf-8", newline=None) as handle:
        yield handle


def _validated_path(path: Path) -> Path:
    resolved = path.expanduser().resolve(strict=True)
    if not resolved.is_file():
        raise ValueError(f"Sequence source is not a regular file: {resolved}")
    return resolved


def iter_sequences(
    path: Path, file_format: str, *, alphabet: str = DNA_IUPAC
) -> Iterator[SequenceRecord]:
    """Stream plain or gzip-compressed FASTA/FASTQ; compression is magic-detected."""
    if file_format not in VALID_FORMATS:
        raise ValueError(f"Unsupported sequence format {file_format!r}; use fasta or fastq.")
    resolved = _validated_path(path)
    parser = iter_fasta if file_format == "fasta" else iter_fastq
    with _open_text(resolved) as handle:
        yield from parser(handle, alphabet=alphabet)


def _paired_identifier(record: SequenceRecord, expected_mate: int) -> str:
    """Return the read name without a /1 or /2 suffix; validate mate annotations."""
    fields = record.description.split()
    token = fields[0]
    suffix_mate: int | None = None
    if token.endswith("/1") or token.endswith("/2"):
        suffix_mate = int(token[-1])
        token = token[:-2]

    illumina_mate: int | None = None
    if len(fields) > 1 and len(fields[1]) >= 2 and fields[1][0] in "12" and fields[1][1] == ":":
        illumina_mate = int(fields[1][0])

    for observed in (suffix_mate, illumina_mate):
        if observed is not None and observed != expected_mate:
            raise ValueError(
                f"Read {record.identifier!r} is annotated as mate {observed}, "
                f"but appears in read{expected_mate}."
            )
    if suffix_mate is not None and illumina_mate is not None and suffix_mate != illumina_mate:
        raise ValueError(f"Conflicting mate annotations in FASTQ header {record.description!r}.")
    return token


def validate_paired_fastq(
    read1_path: Path, read2_path: Path
) -> PairedFastqSummary:
    """Validate paired FASTQ files in lockstep without retaining reads in memory.

    Read names must match after removing conventional /1 and /2 suffixes.
    Illumina second-token mate annotations (1:... / 2:...) are checked when present.
    """
    read1 = _validated_path(read1_path)
    read2 = _validated_path(read2_path)
    pairs = bases1 = bases2 = 0
    records1 = iter_sequences(read1, "fastq")
    records2 = iter_sequences(read2, "fastq")

    sentinel = object()
    while True:
        record1 = next(records1, sentinel)
        record2 = next(records2, sentinel)
        if record1 is sentinel and record2 is sentinel:
            break
        if record1 is sentinel or record2 is sentinel:
            raise ValueError(
                f"Paired FASTQ record-count mismatch after {pairs} complete pairs."
            )
        assert isinstance(record1, SequenceRecord)
        assert isinstance(record2, SequenceRecord)
        name1 = _paired_identifier(record1, 1)
        name2 = _paired_identifier(record2, 2)
        if name1 != name2:
            raise ValueError(
                f"Paired FASTQ identifier mismatch at pair {pairs + 1}: "
                f"read1={record1.identifier!r}, read2={record2.identifier!r}."
            )
        pairs += 1
        bases1 += record1.length
        bases2 += record2.length

    if pairs == 0:
        raise ValueError("Paired FASTQ inputs contain no read pairs.")
    return PairedFastqSummary(pairs, bases1, bases2, str(read1), str(read2))
