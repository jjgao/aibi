"""``assumed_caveat``, the builder of ``ASSUMED_VALUES`` (SPEC §8.3, D450), directly: the columns
it names, once each by id, and the totals it gives only where it is given them."""

from collections.abc import Sequence

import pytest

from aibi.core.engine.assumed import Read, Totals, assumed_caveat
from aibi.core.schema.caveats import CaveatCode
from aibi.core.schema.output import DataSegment, TextSegment

A, B = "sha256:" + "a" * 64, "sha256:" + "b" * 64


def said(reads: Sequence[Read], totals: Totals | None, *, pooled: bool = False) -> str:
    caveat = assumed_caveat(reads, ["/population"], totals, pooled=pooled)
    assert caveat is not None
    assert caveat.code == CaveatCode.ASSUMED_VALUES
    assert caveat.affects == ["/population"]
    return "".join(
        part.text if isinstance(part, TextSegment) else part.data
        for part in caveat.message
        if isinstance(part, TextSegment | DataSegment)
    )


def test_no_read_is_no_caveat() -> None:
    assert assumed_caveat([], ["/population"], {(A, "t.c"): 3}) is None


@pytest.mark.parametrize(
    ("total", "words"), [(0, "0 cells"), (1, "1 cell"), (2, "2 cells"), (17, "17 cells")]
)
def test_a_total_is_said_in_the_singular_for_one(total: int, words: str) -> None:
    found = said([(A, "t.c")], {(A, "t.c"): total})
    assert found.endswith(f"t.c ({words} assumed)")


def test_no_total_is_given_where_the_totals_do_not_hold_it() -> None:
    assert said([(A, "t.c")], None).endswith("t.c")
    assert said([(A, "t.c")], {}).endswith("t.c")
    assert said([(A, "t.c")], {(B, "t.c"): 4}).endswith("t.c")


def test_a_column_of_one_id_in_two_releases_is_named_once_with_the_sum() -> None:
    reads = [(A, "t.c"), (B, "t.c")]
    found = said(reads, {(A, "t.c"): 4, (B, "t.c"): 1})
    assert found.count("t.c") == 1
    assert found.endswith("t.c (5 cells assumed)")
    assert said(reads, {(A, "t.c"): 0, (B, "t.c"): 1}).endswith("t.c (1 cell assumed)")
    assert said(reads, {(A, "t.c"): 0, (B, "t.c"): 0}).endswith("t.c (0 cells assumed)")


def test_the_sum_is_of_the_totals_held_only() -> None:
    reads = [(A, "t.c"), (B, "t.c")]
    assert said(reads, {(B, "t.c"): 3}).endswith("t.c (3 cells assumed)")
    assert said(reads, None).endswith("t.c")


def test_columns_are_named_in_id_order_each_with_its_own_total() -> None:
    reads = [(B, "t.z"), (A, "t.a"), (B, "t.a"), (A, "t.a")]
    found = said(reads, {(A, "t.a"): 2, (B, "t.a"): 1, (B, "t.z"): 1})
    assert found.endswith("t.a (3 cells assumed), t.z (1 cell assumed)")
    assert found.count("t.a") == 1


def test_a_pooled_output_says_its_counts_include_them() -> None:
    assert said([(A, "t.c")], None, pooled=True).endswith("t.c; the counts here include them")
