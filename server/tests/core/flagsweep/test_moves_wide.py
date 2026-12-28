"""What is set on a table that a re-import would give to another one (SPEC D476), over the domain of
``tests/core/store/test_moves.py`` at its full width: sources of up to three files for every pair of
names, three tables of one name with and without a letter from a to z, and 2,000 random histories.
The default run has sources of up to two files and 500 histories, which each mutant named there
fails; this holds the rule where more files stand beside each other.

About a minute and a half, so the ``flagsweep`` marker deselects it from the default run, and CI's
``flagsweep`` job runs it."""

import pytest
from tests.core.store.test_moves import (
    NAMES,
    THREE,
    check_histories,
    check_names,
    check_three,
)

pytestmark = pytest.mark.flagsweep


@pytest.mark.parametrize("equal", [False, True], ids=["rows of their own", "the same rows"])
@pytest.mark.parametrize("names", NAMES)
def test_nothing_that_is_set_goes_to_another_unless_somebody_is_asked(
    names: str, equal: bool
) -> None:
    check_names(names, equal=equal, longest=3)


@pytest.mark.parametrize("versions", THREE)
@pytest.mark.parametrize("name", ["visits", "\u60a3"])
def test_nor_of_three_tables_of_one_name(name: str, versions: str) -> None:
    check_three(name, versions, longest=3)


@pytest.mark.parametrize("seeds", [range(0, 1_000), range(1_000, 2_000)], ids=str)
def test_over_random_histories(seeds: range) -> None:
    check_histories(seeds)
