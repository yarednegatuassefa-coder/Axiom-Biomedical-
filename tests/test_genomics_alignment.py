import pytest

from axiom.genomics.alignment import global_align, local_align


def test_global_alignment_of_identical_sequences():
    result = global_align("ACGT", "ACGT")
    assert result.score == 8
    assert result.aligned_query == "ACGT"
    assert result.aligned_target == "ACGT"
    assert result.matches == 4
    assert result.mismatches == 0
    assert result.gap_columns == 0
    assert result.query_start == result.target_start == 0
    assert result.query_end == result.target_end == 4


def test_global_alignment_inserts_gap_and_preserves_inputs():
    query, target = "ACGT", "AGT"
    result = global_align(query, target)
    assert result.score == 4
    assert result.gap_columns == 1
    assert result.aligned_query.replace("-", "") == query
    assert result.aligned_target.replace("-", "") == target


def test_local_alignment_finds_embedded_exact_region_and_coordinates():
    result = local_align("GGACGTCC", "TTACGTTT")
    assert result.score == 8
    assert result.aligned_query == "ACGT"
    assert result.aligned_target == "ACGT"
    assert (result.query_start, result.query_end) == (2, 6)
    assert (result.target_start, result.target_end) == (2, 6)
    assert result.identity_fraction == 1.0


def test_local_alignment_can_return_no_positive_alignment():
    result = local_align("AAAA", "CCCC")
    assert result.score == 0
    assert result.aligned_query == ""
    assert result.aligned_target == ""
    assert result.identity_fraction is None


def test_alignment_rejects_empty_and_invalid_input():
    with pytest.raises(ValueError, match="must not be empty"):
        global_align("", "AC")
    with pytest.raises(ValueError, match="unsupported symbols"):
        local_align("ACGTZ", "ACGT")


def test_alignment_rejects_pre_gapped_input():
    with pytest.raises(ValueError, match="unaligned nucleotide strings"):
        global_align("AC-GT", "ACGT")


def test_alignment_enforces_cell_budget():
    with pytest.raises(ValueError, match="dynamic-programming cells"):
        global_align("A" * 20, "A" * 20, max_cells=100)


def test_alignment_scoring_contract():
    with pytest.raises(ValueError, match="match_score must be positive"):
        global_align("A", "A", match_score=0)
    with pytest.raises(ValueError, match="zero or negative"):
        global_align("A", "A", gap_penalty=1)


def test_alignment_result_has_stable_json_friendly_structure():
    result = local_align("ACGT", "ACGT").to_dict()
    assert result["algorithm"] == "smith-waterman"
    assert result["aligned_length"] == 4
    assert result["identity_fraction"] == 1.0


def test_affine_global_alignment_of_identical_sequences() -> None:
    from axiom.genomics.alignment import global_align_affine

    result = global_align_affine("ACGT", "ACGT")
    assert result.algorithm == "needleman-wunsch-affine"
    assert result.score == 8
    assert result.aligned_query == result.aligned_target == "ACGT"
    assert result.matches == 4
    assert result.gap_columns == 0


def test_affine_global_alignment_uses_open_plus_extension_cost() -> None:
    from axiom.genomics.alignment import global_align_affine

    result = global_align_affine(
        "ACCCGT", "AGT",
        match_score=2, mismatch_score=-10,
        gap_open_penalty=-3, gap_extend_penalty=-1,
    )
    assert result.score == 1
    assert result.aligned_query.replace("-", "") == "ACCCGT"
    assert result.aligned_target.replace("-", "") == "AGT"
    assert result.gap_columns == 3


def test_affine_local_alignment_reports_embedded_region_coordinates() -> None:
    from axiom.genomics.alignment import local_align_affine

    result = local_align_affine("GGACGTCC", "TTACGTTT")
    assert result.algorithm == "smith-waterman-affine"
    assert result.score == 8
    assert result.aligned_query == result.aligned_target == "ACGT"
    assert (result.query_start, result.query_end) == (2, 6)
    assert (result.target_start, result.target_end) == (2, 6)


def test_affine_alignment_rejects_invalid_gap_penalty_order() -> None:
    from axiom.genomics.alignment import global_align_affine

    with pytest.raises(ValueError, match="less than or equal"):
        global_align_affine("AC", "AC", gap_open_penalty=-1, gap_extend_penalty=-2)


def test_affine_alignment_enforces_cell_budget() -> None:
    from axiom.genomics.alignment import global_align_affine

    with pytest.raises(ValueError, match="dynamic-programming cells"):
        global_align_affine("A" * 20, "A" * 20, max_cells=100)
