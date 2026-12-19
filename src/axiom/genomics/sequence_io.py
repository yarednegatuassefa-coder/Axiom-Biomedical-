from __future__ import annotations

from collections.abc import Iterator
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
            quality = raw.rstrip("\r\n")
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


def iter_sequences(
    path: Path, file_format: str, *, alphabet: str = DNA_IUPAC
) -> Iterator[SequenceRecord]:
    """Open a sequence file and stream FASTA or FASTQ records."""
    if file_format not in VALID_FORMATS:
        raise ValueError(f"Unsupported sequence format {file_format!r}; use fasta or fastq.")
    path = path.expanduser().resolve(strict=True)
    if not path.is_file():
        raise ValueError(f"Sequence source is not a regular file: {path}")
    with path.open("r", encoding="utf-8", newline=None) as handle:
        parser = iter_fasta if file_format == "fasta" else iter_fastq
        yield from parser(handle, alphabet=alphabet)
