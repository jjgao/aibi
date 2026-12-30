"""What an operator set is kept at a re-import or asked for (SPEC D482), over every change of the
cells that ``tests/core/operator/test_keep_hiding.py`` has, under eight kinds of column. The default
run has six changes of four, which each mutant named there fails. And the histories of
``tests/core/operator/test_keep_hiding_histories.py`` by every pair of names, and more random ones,
each with analyses too, without a floor and at 3.

What is asked for is given up, or kept.

Minutes long, so the ``flagsweep`` marker deselects it from the default run, and CI's ``flagsweep``
job runs it."""

from typing import Any

import pytest
from tests.core.operator.conftest import *  # noqa: F403 - the server's fixtures
from tests.core.operator.release_histories import NAMES
from tests.core.operator.test_keep_hiding import NOW, check
from tests.core.operator.test_keep_hiding_histories import HISTORIES, check_random, check_written

pytestmark = pytest.mark.flagsweep

HEADERS = (
    *("integer_few", "number_many", "date_few", "boolean_few"),
    *("text_few", "text_many", "text_coded", "list_few"),
)


@pytest.mark.parametrize("keeps", [False, True])
@pytest.mark.parametrize("next_", NOW)
def test_what_is_set_is_kept_or_asked_for(server: Any, next_: str, keeps: bool) -> None:
    check(server, next_, HEADERS, (None,), keeps=keeps)


@pytest.mark.parametrize("keeps", [False, True])
@pytest.mark.parametrize("name", HISTORIES)
@pytest.mark.parametrize("tables", NAMES)
def test_what_a_plain_import_serves_is_served_or_asked_for(
    server: Any, name: str, tables: tuple[str, str], keeps: bool
) -> None:
    check_written(server, name, tables, keeps=keeps)


@pytest.mark.parametrize("first", range(30, 90, 20))
def test_so_it_is_of_what_nobody_wrote_out(server: Any, first: int) -> None:
    check_random(server, range(first, first + 20), (None, 3))
