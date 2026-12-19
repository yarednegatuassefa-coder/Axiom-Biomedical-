from __future__ import annotations

from dataclasses import asdict, dataclass

from axiom.genomics.sequence_io import DNA_IUPAC, RNA_IUPAC

ALIGNMENT_ALPHABET = (DNA_IUPAC | RNA_IUPAC) - {"-"}


@dataclass(frozen=True, slots=True)
class AlignmentResult:
    algorithm: str
    score: int
    aligned_query: str
    aligned_target: str
    query_start: int
    query_end: int
    target_start: int
    target_end: int
    aligned_length: int
    matches: int
    mismatches: int
    gap_columns: int
    identity_fraction: float | None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _validate_sequence(sequence: str, label: str) -> str:
    if not isinstance(sequence, str):
        raise TypeError(f"{label} sequence must be a string.")
    cleaned = "".join(sequence.split()).upper()
    if not cleaned:
        raise ValueError(f"{label} sequence must not be empty.")
    invalid = sorted(set(cleaned) - ALIGNMENT_ALPHABET)
    if invalid:
        raise ValueError(
            f"{label} sequence contains unsupported symbols: {', '.join(invalid)}. "
            "Input sequences must be unaligned nucleotide strings."
        )
    return cleaned


def _validate_scoring(
    match_score: int, mismatch_score: int, gap_penalty: int, max_cells: int
) -> None:
    if any(type(value) is not int for value in (match_score, mismatch_score, gap_penalty, max_cells)):
        raise TypeError("Alignment scores and max_cells must be integers.")
    if match_score <= 0:
        raise ValueError("match_score must be positive.")
    if mismatch_score > 0 or gap_penalty > 0:
        raise ValueError("mismatch_score and gap_penalty must be zero or negative.")
    if max_cells < 1:
        raise ValueError("max_cells must be at least 1.")


def _result(
    algorithm: str,
    score: int,
    aligned_query: str,
    aligned_target: str,
    query_start: int,
    query_end: int,
    target_start: int,
    target_end: int,
) -> AlignmentResult:
    matches = sum(
        left == right and left != "-"
        for left, right in zip(aligned_query, aligned_target, strict=True)
    )
    gap_columns = sum(
        left == "-" or right == "-"
        for left, right in zip(aligned_query, aligned_target, strict=True)
    )
    mismatches = len(aligned_query) - matches - gap_columns
    length = len(aligned_query)
    return AlignmentResult(
        algorithm=algorithm,
        score=score,
        aligned_query=aligned_query,
        aligned_target=aligned_target,
        query_start=query_start,
        query_end=query_end,
        target_start=target_start,
        target_end=target_end,
        aligned_length=length,
        matches=matches,
        mismatches=mismatches,
        gap_columns=gap_columns,
        identity_fraction=(matches / length) if length else None,
    )


def _align(
    query: str,
    target: str,
    *,
    local: bool,
    match_score: int,
    mismatch_score: int,
    gap_penalty: int,
    max_cells: int,
) -> AlignmentResult:
    query = _validate_sequence(query, "Query")
    target = _validate_sequence(target, "Target")
    _validate_scoring(match_score, mismatch_score, gap_penalty, max_cells)

    rows, columns = len(query) + 1, len(target) + 1
    cell_count = rows * columns
    if cell_count > max_cells:
        raise ValueError(
            f"Alignment requires {cell_count:,} dynamic-programming cells; "
            f"configured limit is {max_cells:,}. Use a specialised aligner for larger inputs."
        )

    scores = [[0] * columns for _ in range(rows)]
    traceback = [bytearray(columns) for _ in range(rows)]
    if not local:
        for i in range(1, rows):
            scores[i][0] = i * gap_penalty
            traceback[i][0] = 2
        for j in range(1, columns):
            scores[0][j] = j * gap_penalty
            traceback[0][j] = 3

    best_score = 0
    best_i = best_j = 0
    for i in range(1, rows):
        query_base = query[i - 1]
        for j in range(1, columns):
            substitution = match_score if query_base == target[j - 1] else mismatch_score
            diagonal = scores[i - 1][j - 1] + substitution
            up = scores[i - 1][j] + gap_penalty
            left = scores[i][j - 1] + gap_penalty
            if local:
                candidates = ((0, 0), (diagonal, 1), (up, 2), (left, 3))
                value, direction = max(candidates, key=lambda item: (item[0], -item[1]))
                if value == 0:
                    direction = 0
            else:
                candidates = ((diagonal, 1), (up, 2), (left, 3))
                value, direction = max(candidates, key=lambda item: (item[0], -item[1]))
            scores[i][j] = value
            traceback[i][j] = direction
            if local and value > best_score:
                best_score, best_i, best_j = value, i, j

    if local:
        i, j = best_i, best_j
        end_i, end_j = best_i, best_j
    else:
        i, j = len(query), len(target)
        end_i, end_j = i, j
        best_score = scores[i][j]

    aligned_query: list[str] = []
    aligned_target: list[str] = []
    while (i > 0 or j > 0) if not local else (i > 0 and j > 0 and scores[i][j] > 0):
        direction = traceback[i][j]
        if direction == 1:
            aligned_query.append(query[i - 1])
            aligned_target.append(target[j - 1])
            i -= 1
            j -= 1
        elif direction == 2:
            aligned_query.append(query[i - 1])
            aligned_target.append("-")
            i -= 1
        elif direction == 3:
            aligned_query.append("-")
            aligned_target.append(target[j - 1])
            j -= 1
        else:
            break

    aligned_query.reverse()
    aligned_target.reverse()
    return _result(
        "smith-waterman" if local else "needleman-wunsch",
        best_score,
        "".join(aligned_query),
        "".join(aligned_target),
        i,
        end_i,
        j,
        end_j,
    )


def global_align(
    query: str,
    target: str,
    *,
    match_score: int = 2,
    mismatch_score: int = -1,
    gap_penalty: int = -2,
    max_cells: int = 1_000_000,
) -> AlignmentResult:
    """Needleman–Wunsch global alignment with a linear gap penalty.

    Ties are resolved deterministically: diagonal, then query-only, then target-only.
    Exact IUPAC symbol equality is used; ambiguity-set compatibility is not inferred.
    """
    return _align(
        query, target, local=False, match_score=match_score,
        mismatch_score=mismatch_score, gap_penalty=gap_penalty, max_cells=max_cells
    )


def local_align(
    query: str,
    target: str,
    *,
    match_score: int = 2,
    mismatch_score: int = -1,
    gap_penalty: int = -2,
    max_cells: int = 1_000_000,
) -> AlignmentResult:
    """Smith–Waterman local alignment with a linear gap penalty.

    Ties are resolved deterministically: diagonal, then query-only, then target-only.
    Exact IUPAC symbol equality is used; ambiguity-set compatibility is not inferred.
    """
    return _align(
        query, target, local=True, match_score=match_score,
        mismatch_score=mismatch_score, gap_penalty=gap_penalty, max_cells=max_cells
    )


def _validate_affine_scoring(
    match_score: int,
    mismatch_score: int,
    gap_open_penalty: int,
    gap_extend_penalty: int,
    max_cells: int,
) -> None:
    values = (match_score, mismatch_score, gap_open_penalty, gap_extend_penalty, max_cells)
    if any(type(value) is not int for value in values):
        raise TypeError("Alignment scores and max_cells must be integers.")
    if match_score <= 0:
        raise ValueError("match_score must be positive.")
    if mismatch_score > 0:
        raise ValueError("mismatch_score must be zero or negative.")
    if gap_open_penalty > 0 or gap_extend_penalty > 0:
        raise ValueError("Gap-open and gap-extension penalties must be zero or negative.")
    if gap_open_penalty > gap_extend_penalty:
        raise ValueError("gap_open_penalty must be less than or equal to gap_extend_penalty.")
    if max_cells < 1:
        raise ValueError("max_cells must be at least 1.")


def _align_affine(
    query: str,
    target: str,
    *,
    local: bool,
    match_score: int,
    mismatch_score: int,
    gap_open_penalty: int,
    gap_extend_penalty: int,
    max_cells: int,
) -> AlignmentResult:
    query = _validate_sequence(query, "Query")
    target = _validate_sequence(target, "Target")
    _validate_affine_scoring(
        match_score, mismatch_score, gap_open_penalty, gap_extend_penalty, max_cells
    )

    rows, columns = len(query) + 1, len(target) + 1
    cell_count = rows * columns
    if cell_count > max_cells:
        raise ValueError(
            f"Alignment requires {cell_count:,} dynamic-programming cells; "
            f"configured limit is {max_cells:,}. Use a specialised aligner for larger inputs."
        )

    negative_infinity = -(10**18)
    trace_match = [bytearray(columns) for _ in range(rows)]
    trace_query_gap = [bytearray(columns) for _ in range(rows)]
    trace_target_gap = [bytearray(columns) for _ in range(rows)]

    previous_match = [0 if local else negative_infinity for _ in range(columns)]
    previous_query_gap = [0 if local else negative_infinity for _ in range(columns)]
    previous_target_gap = [0 if local else negative_infinity for _ in range(columns)]

    if not local:
        previous_match[0] = 0
        for j in range(1, columns):
            previous_target_gap[j] = gap_open_penalty + (j - 1) * gap_extend_penalty
            trace_target_gap[0][j] = 0 if j == 1 else 2

    best_score = 0
    best_i = best_j = 0
    best_state = 0

    for i in range(1, rows):
        current_match = [0 if local else negative_infinity for _ in range(columns)]
        current_query_gap = [0 if local else negative_infinity for _ in range(columns)]
        current_target_gap = [0 if local else negative_infinity for _ in range(columns)]

        if not local:
            current_query_gap[0] = (
                gap_open_penalty + (i - 1) * gap_extend_penalty
            )
            trace_query_gap[i][0] = 0 if i == 1 else 1

        query_base = query[i - 1]
        for j in range(1, columns):
            substitution = match_score if query_base == target[j - 1] else mismatch_score

            diagonal_candidates = (
                previous_match[j - 1],
                previous_query_gap[j - 1],
                previous_target_gap[j - 1],
            )
            diagonal_state = max(range(3), key=lambda state: (diagonal_candidates[state], -state))
            diagonal_score = diagonal_candidates[diagonal_state] + substitution
            if local and diagonal_score <= 0:
                current_match[j] = 0
                trace_match[i][j] = 3
            else:
                current_match[j] = diagonal_score
                trace_match[i][j] = diagonal_state

            query_gap_candidates = (
                previous_match[j] + gap_open_penalty,
                previous_query_gap[j] + gap_extend_penalty,
            )
            query_gap_state = max(
                range(2), key=lambda state: (query_gap_candidates[state], -state)
            )
            query_gap_score = query_gap_candidates[query_gap_state]
            if local and query_gap_score <= 0:
                current_query_gap[j] = 0
                trace_query_gap[i][j] = 3
            else:
                current_query_gap[j] = query_gap_score
                trace_query_gap[i][j] = query_gap_state

            target_gap_candidates = (
                current_match[j - 1] + gap_open_penalty,
                current_target_gap[j - 1] + gap_extend_penalty,
            )
            target_gap_state = max(
                range(2), key=lambda state: (target_gap_candidates[state], -state)
            )
            target_gap_score = target_gap_candidates[target_gap_state]
            if local and target_gap_score <= 0:
                current_target_gap[j] = 0
                trace_target_gap[i][j] = 3
            else:
                current_target_gap[j] = target_gap_score
                trace_target_gap[i][j] = 0 if target_gap_state == 0 else 2

            if local:
                cell_candidates = (
                    current_match[j],
                    current_query_gap[j],
                    current_target_gap[j],
                )
                cell_state = max(range(3), key=lambda state: (cell_candidates[state], -state))
                if cell_candidates[cell_state] > best_score:
                    best_score = cell_candidates[cell_state]
                    best_i, best_j, best_state = i, j, cell_state

        previous_match = current_match
        previous_query_gap = current_query_gap
        previous_target_gap = current_target_gap

    if local:
        i, j, state = best_i, best_j, best_state
        end_i, end_j = best_i, best_j
    else:
        i, j = len(query), len(target)
        end_i, end_j = i, j
        final_candidates = (previous_match[j], previous_query_gap[j], previous_target_gap[j])
        state = max(range(3), key=lambda candidate: (final_candidates[candidate], -candidate))
        best_score = final_candidates[state]

    aligned_query: list[str] = []
    aligned_target: list[str] = []
    while i > 0 or j > 0:
        if state == 0:
            direction = trace_match[i][j]
            if direction == 3 or i == 0 or j == 0:
                break
            aligned_query.append(query[i - 1])
            aligned_target.append(target[j - 1])
            i -= 1
            j -= 1
            state = direction
        elif state == 1:
            direction = trace_query_gap[i][j]
            if direction == 3 or i == 0:
                break
            aligned_query.append(query[i - 1])
            aligned_target.append("-")
            i -= 1
            state = direction
        else:
            direction = trace_target_gap[i][j]
            if direction == 3 or j == 0:
                break
            aligned_query.append("-")
            aligned_target.append(target[j - 1])
            j -= 1
            state = direction

    aligned_query.reverse()
    aligned_target.reverse()
    return _result(
        "smith-waterman-affine" if local else "needleman-wunsch-affine",
        best_score,
        "".join(aligned_query),
        "".join(aligned_target),
        i,
        end_i,
        j,
        end_j,
    )


def global_align_affine(
    query: str,
    target: str,
    *,
    match_score: int = 2,
    mismatch_score: int = -1,
    gap_open_penalty: int = -5,
    gap_extend_penalty: int = -1,
    max_cells: int = 1_000_000,
) -> AlignmentResult:
    """Needleman–Wunsch/Gotoh global alignment with affine gap costs.

    A gap of length L costs gap_open_penalty + (L - 1) * gap_extend_penalty.
    Ties are resolved deterministically: match-state diagonal, then query gap,
    then target gap. Exact IUPAC symbol equality is used.
    """
    return _align_affine(
        query,
        target,
        local=False,
        match_score=match_score,
        mismatch_score=mismatch_score,
        gap_open_penalty=gap_open_penalty,
        gap_extend_penalty=gap_extend_penalty,
        max_cells=max_cells,
    )


def local_align_affine(
    query: str,
    target: str,
    *,
    match_score: int = 2,
    mismatch_score: int = -1,
    gap_open_penalty: int = -5,
    gap_extend_penalty: int = -1,
    max_cells: int = 1_000_000,
) -> AlignmentResult:
    """Smith–Waterman local alignment with affine gap costs.

    A gap of length L costs gap_open_penalty + (L - 1) * gap_extend_penalty.
    Exact IUPAC symbol equality is used; ambiguity-set compatibility is not inferred.
    """
    return _align_affine(
        query,
        target,
        local=True,
        match_score=match_score,
        mismatch_score=mismatch_score,
        gap_open_penalty=gap_open_penalty,
        gap_extend_penalty=gap_extend_penalty,
        max_cells=max_cells,
    )
