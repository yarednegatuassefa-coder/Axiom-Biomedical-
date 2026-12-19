from __future__ import annotations

import gzip
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

DNA = frozenset("ACGTRYSWKMBDHVN")
VCF_VERSION = re.compile(r"^VCFv4\.(\d+)$")
SYMBOLIC_ALT = re.compile(r"^<([A-Za-z][A-Za-z0-9_.:-]*)>$")
BREAKEND = re.compile(r"[\[\]]")


@dataclass(frozen=True, slots=True)
class FieldDefinition:
    identifier: str
    number: str
    field_type: str
    description: str


@dataclass(frozen=True, slots=True)
class VCFHeader:
    version: str
    info: dict[str, FieldDefinition]
    formats: dict[str, FieldDefinition]
    filters: frozenset[str]
    contigs: frozenset[str]
    samples: tuple[str, ...]
    columns: tuple[str, ...]
    metadata_lines: int


@dataclass(frozen=True, slots=True)
class VCFRecord:
    chrom: str
    position: int
    identifier: str | None
    reference: str
    alternates: tuple[str, ...]
    quality: float | None
    filters: tuple[str, ...]
    info: dict[str, tuple[str, ...] | bool]
    format_keys: tuple[str, ...]
    samples: dict[str, dict[str, str]]
    line_number: int


@dataclass(frozen=True, slots=True)
class VCFSummary:
    source: str
    version: str
    records: int
    samples: int
    contigs: int
    snvs: int
    indels: int
    symbolic_variants: int
    filtered_records: int
    sha256: str | None = None

    def to_dict(self) -> dict[str, int | str | None]:
        return {
            "source": self.source, "version": self.version,
            "records": self.records, "samples": self.samples,
            "contigs": self.contigs, "snvs": self.snvs,
            "indels": self.indels, "symbolic_variants": self.symbolic_variants,
            "filtered_records": self.filtered_records, "sha256": self.sha256,
        }


def _split_meta_attributes(value: str) -> dict[str, str]:
    if not value.startswith("<") or not value.endswith(">"):
        raise ValueError(f"Malformed structured VCF metadata: {value!r}")
    body = value[1:-1]
    parts: list[str] = []
    current: list[str] = []
    quoted = False
    escaped = False
    for char in body:
        if escaped:
            current.append(char)
            escaped = False
        elif char == "\\" and quoted:
            current.append(char)
            escaped = True
        elif char == '"':
            current.append(char)
            quoted = not quoted
        elif char == "," and not quoted:
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
    if quoted:
        raise ValueError("Unterminated quoted VCF metadata attribute.")
    parts.append("".join(current))
    attributes: dict[str, str] = {}
    for part in parts:
        if "=" not in part:
            raise ValueError(f"Malformed VCF metadata attribute: {part!r}")
        key, item = part.split("=", 1)
        if not key or key in attributes:
            raise ValueError(f"Empty or duplicate VCF metadata attribute: {key!r}")
        if len(item) >= 2 and item[0] == item[-1] == '"':
            item = item[1:-1].replace("\\\"", '"').replace("\\\\", "\\")
        attributes[key] = item
    return attributes


def _parse_definition(value: str, kind: str) -> FieldDefinition:
    attrs = _split_meta_attributes(value)
    required = {"ID", "Number", "Type", "Description"}
    missing = required - attrs.keys()
    if missing:
        raise ValueError(f"VCF {kind} definition missing: {', '.join(sorted(missing))}.")
    if attrs["Type"] not in {"Integer", "Float", "Flag", "Character", "String"}:
        raise ValueError(f"Unsupported VCF {kind} type {attrs['Type']!r}.")
    if attrs["Number"] not in {"A", "R", "G", "."}:
        try:
            if int(attrs["Number"]) < 0:
                raise ValueError
        except ValueError as exc:
            raise ValueError(f"Invalid VCF Number={attrs['Number']!r}.") from exc
    if attrs["Type"] == "Flag" and (kind != "INFO" or attrs["Number"] != "0"):
        raise ValueError("VCF Flag fields are permitted only in INFO with Number=0.")
    return FieldDefinition(attrs["ID"], attrs["Number"], attrs["Type"], attrs["Description"])


def parse_vcf_header(lines: Iterator[str]) -> tuple[VCFHeader, Iterator[tuple[int, str]]]:
    version: str | None = None
    info: dict[str, FieldDefinition] = {}
    formats: dict[str, FieldDefinition] = {}
    filters: set[str] = set()
    contigs: set[str] = set()
    metadata_lines = 0
    column_line: str | None = None
    remaining: list[tuple[int, str]] = []
    line_number = 0
    for raw in lines:
        line_number += 1
        line = raw.rstrip("\r\n")
        if line.startswith("##"):
            metadata_lines += 1
            if line.startswith("##fileformat="):
                if version is not None:
                    raise ValueError("Duplicate VCF fileformat declaration.")
                version = line.split("=", 1)[1]
            elif line.startswith("##INFO=<"):
                definition = _parse_definition(line[len("##INFO="):], "INFO")
                if definition.identifier in info:
                    raise ValueError(f"Duplicate VCF INFO definition {definition.identifier!r}.")
                info[definition.identifier] = definition
            elif line.startswith("##FORMAT=<"):
                definition = _parse_definition(line[len("##FORMAT="):], "FORMAT")
                if definition.identifier in formats:
                    raise ValueError(f"Duplicate VCF FORMAT definition {definition.identifier!r}.")
                formats[definition.identifier] = definition
            elif line.startswith("##FILTER=<"):
                attrs = _split_meta_attributes(line[len("##FILTER="):])
                identifier = attrs.get("ID")
                if not identifier or identifier in filters:
                    raise ValueError("Missing or duplicate VCF FILTER ID.")
                filters.add(identifier)
            elif line.startswith("##contig=<"):
                attrs = _split_meta_attributes(line[len("##contig="):])
                identifier = attrs.get("ID")
                if not identifier or identifier in contigs:
                    raise ValueError("Missing or duplicate VCF contig ID.")
                contigs.add(identifier)
            continue
        if line.startswith("#CHROM\t"):
            column_line = line
            break
        raise ValueError(f"Expected VCF metadata or #CHROM header at line {line_number}.")
    if version is None or not VCF_VERSION.fullmatch(version):
        raise ValueError(f"Unsupported or missing VCF fileformat version: {version!r}.")
    if column_line is None:
        raise ValueError("VCF #CHROM header line is missing.")
    columns = tuple(column_line.split("\t"))
    fixed = ("#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO")
    if columns[:8] != fixed:
        raise ValueError("VCF columns must begin with the eight required fixed columns.")
    if len(columns) == 9:
        raise ValueError("VCF header cannot contain FORMAT without at least one sample column.")
    if len(columns) > 9 and columns[8] != "FORMAT":
        raise ValueError("VCF ninth column must be FORMAT when sample columns are present.")
    samples = columns[9:] if len(columns) > 9 else ()
    if len(samples) != len(set(samples)) or any(not sample for sample in samples):
        raise ValueError("VCF sample names must be non-empty and unique.")
    header = VCFHeader(version, info, formats, frozenset(filters), frozenset(contigs),
                       samples, columns, metadata_lines)
    def records() -> Iterator[tuple[int, str]]:
        for number, raw in enumerate(lines, start=line_number + 1):
            line = raw.rstrip("\r\n")
            if not line or line.startswith("#"):
                raise ValueError(f"Blank lines or additional headers are not permitted in VCF body (line {number}).")
            yield number, line
    return header, records()


def _validate_scalar(value: str, definition: FieldDefinition, label: str) -> None:
    if value == ".":
        return
    try:
        if definition.field_type == "Integer":
            if not re.fullmatch(r"[+-]?\d+", value):
                raise ValueError
            int(value)
        elif definition.field_type == "Float":
            number = float(value)
            if not math.isfinite(number):
                raise ValueError
        elif definition.field_type == "Character":
            if len(value) != 1:
                raise ValueError
        elif definition.field_type in {"String", "Flag"}:
            if definition.field_type == "Flag":
                raise ValueError
    except ValueError as exc:
        raise ValueError(f"Invalid {definition.field_type} value {value!r} for {label}.") from exc


def _validate_cardinality(values: list[str], definition: FieldDefinition, alt_count: int,
                          label: str, ploidy: int | None = None) -> None:
    number = definition.number
    expected: int | None = None
    if number.isdigit():
        expected = int(number)
    elif number == "A":
        expected = alt_count
    elif number == "R":
        expected = alt_count + 1
    elif number == "G" and ploidy is not None:
        # Number of unordered genotypes with replacement: combinations(n_alleles + ploidy - 1, ploidy).
        import math
        expected = math.comb(alt_count + ploidy, ploidy)
    if expected is not None and len(values) != expected:
        raise ValueError(f"{label} expects {expected} value(s), observed {len(values)}.")


def _parse_info(raw: str, header: VCFHeader, alt_count: int) -> dict[str, tuple[str, ...] | bool]:
    if raw == ".":
        return {}
    result: dict[str, tuple[str, ...] | bool] = {}
    for item in raw.split(";"):
        if not item:
            raise ValueError("Empty INFO item.")
        key, separator, value = item.partition("=")
        definition = header.info.get(key)
        if definition is None:
            raise ValueError(f"INFO field {key!r} has no metadata definition.")
        if key in result:
            raise ValueError(f"Duplicate INFO field {key!r}.")
        if definition.field_type == "Flag":
            if separator:
                raise ValueError(f"INFO Flag {key!r} must not have a value.")
            result[key] = True
            continue
        if not separator:
            raise ValueError(f"INFO field {key!r} requires a value.")
        values = value.split(",")
        _validate_cardinality(values, definition, alt_count, f"INFO/{key}")
        for scalar in values:
            _validate_scalar(scalar, definition, f"INFO/{key}")
        result[key] = tuple(values)
    return result


def _parse_gt(value: str, alt_count: int, label: str) -> int:
    if value == ".":
        return 0
    separators = re.findall(r"[/|]", value)
    if len(set(separators)) > 1:
        raise ValueError(f"Genotype {label} mixes phased and unphased separators.")
    alleles = re.split(r"[/|]", value)
    if not alleles or any(not allele for allele in alleles):
        raise ValueError(f"Malformed genotype {value!r} in {label}.")
    for allele in alleles:
        if allele == ".":
            continue
        if not re.fullmatch(r"\d+", allele) or int(allele) > alt_count:
            raise ValueError(f"Genotype allele index {allele!r} is outside 0..{alt_count} in {label}.")
    return len(alleles)


def parse_vcf_record(line: str, line_number: int, header: VCFHeader) -> VCFRecord:
    fields = line.split("\t")
    if len(fields) != len(header.columns):
        raise ValueError(f"VCF line {line_number} has {len(fields)} columns; expected {len(header.columns)}.")
    chrom, raw_pos, raw_id, ref, raw_alt, raw_qual, raw_filter, raw_info = fields[:8]
    if not chrom or any(char.isspace() for char in chrom):
        raise ValueError(f"Invalid CHROM at VCF line {line_number}.")
    if header.contigs and chrom not in header.contigs:
        raise ValueError(f"CHROM {chrom!r} is not declared in VCF contig metadata.")
    if not re.fullmatch(r"[1-9]\d*", raw_pos):
        raise ValueError(f"POS must be a positive 1-based integer at VCF line {line_number}.")
    position = int(raw_pos)
    if not ref or ref == "." or any(base not in DNA for base in ref.upper()):
        raise ValueError(f"Invalid REF allele at VCF line {line_number}.")
    alternates = () if raw_alt == "." else tuple(raw_alt.split(","))
    if any(not alt or alt == "." for alt in alternates) or len(alternates) != len(set(alternates)):
        raise ValueError(f"Invalid or duplicate ALT allele at VCF line {line_number}.")
    symbolic = 0
    for alt in alternates:
        if alt == "*":
            continue
        if BREAKEND.search(alt):
            raise ValueError("VCF breakend ALT alleles are not supported in this parser.")
        if SYMBOLIC_ALT.fullmatch(alt):
            symbolic += 1
        elif any(base not in DNA for base in alt.upper()):
            raise ValueError(f"Invalid ALT allele {alt!r} at VCF line {line_number}.")
    if raw_qual == ".":
        quality = None
    else:
        try:
            quality = float(raw_qual)
            if not math.isfinite(quality) or quality < 0:
                raise ValueError
        except ValueError as exc:
            raise ValueError(f"QUAL must be a finite non-negative number or '.' at line {line_number}.") from exc
    if raw_filter == ".":
        filters: tuple[str, ...] = ()
    elif raw_filter == "PASS":
        filters = ("PASS",)
    else:
        filters = tuple(raw_filter.split(";"))
        if any(not item or item == "PASS" for item in filters) or len(filters) != len(set(filters)):
            raise ValueError(f"Malformed FILTER value at VCF line {line_number}.")
        unknown = set(filters) - header.filters
        if unknown:
            raise ValueError(f"Undeclared FILTER value(s): {', '.join(sorted(unknown))}.")
    info = _parse_info(raw_info, header, len(alternates))
    format_keys: tuple[str, ...] = ()
    samples: dict[str, dict[str, str]] = {}
    if header.samples:
        raw_format = fields[8]
        format_keys = tuple(raw_format.split(":"))
        if not raw_format or len(format_keys) != len(set(format_keys)) or any(not key for key in format_keys):
            raise ValueError(f"Malformed FORMAT keys at VCF line {line_number}.")
        for key in format_keys:
            if key != "GT" and key not in header.formats:
                raise ValueError(f"FORMAT field {key!r} has no metadata definition.")
        for sample_name, raw_sample in zip(header.samples, fields[9:], strict=True):
            values = raw_sample.split(":")
            if len(values) != len(format_keys):
                raise ValueError(f"Sample {sample_name!r} FORMAT value count mismatch at line {line_number}.")
            sample_data = dict(zip(format_keys, values, strict=True))
            ploidy = _parse_gt(sample_data["GT"], len(alternates), f"{sample_name}/GT") if "GT" in sample_data else None
            for key, value in sample_data.items():
                if key == "GT" or value == ".":
                    continue
                definition = header.formats[key]
                parts = value.split(",")
                _validate_cardinality(parts, definition, len(alternates),
                                      f"FORMAT/{key} for sample {sample_name}", ploidy)
                for scalar in parts:
                    _validate_scalar(scalar, definition, f"FORMAT/{key} for sample {sample_name}")
            samples[sample_name] = sample_data
    return VCFRecord(chrom, position, None if raw_id == "." else raw_id, ref.upper(),
                     alternates, quality, filters, info, format_keys, samples, line_number)


def _open_vcf(path: Path) -> TextIO:
    with path.open("rb") as handle:
        compressed = handle.read(2) == b"\x1f\x8b"
    opener = gzip.open if compressed else open
    return opener(path, "rt", encoding="utf-8", newline=None)


def inspect_vcf(path: Path) -> tuple[VCFHeader, VCFSummary]:
    resolved = path.expanduser().resolve(strict=True)
    if not resolved.is_file():
        raise ValueError(f"VCF source is not a regular file: {resolved}")
    with _open_vcf(resolved) as handle:
        header, rows = parse_vcf_header(iter(handle))
        records = snvs = indels = symbolic = filtered = 0
        for line_number, line in rows:
            record = parse_vcf_record(line, line_number, header)
            records += 1
            if record.filters and record.filters != ("PASS",):
                filtered += 1
            for alt in record.alternates:
                if SYMBOLIC_ALT.fullmatch(alt):
                    symbolic += 1
                elif alt == "*":
                    continue
                elif len(record.reference) == len(alt):
                    if len(record.reference) == 1:
                        snvs += 1
                else:
                    indels += 1
        summary = VCFSummary(resolved.name, header.version, records, len(header.samples),
                             len(header.contigs), snvs, indels, symbolic, filtered)
    return header, summary
