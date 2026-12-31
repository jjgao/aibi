"""What an operator set is kept at a re-import or asked for (SPEC D482), over more than the default
run has room for. No mutant named there needs this; it holds the rule over what they do not try.

- ``tests/core/operator/test_keep_hiding.py`` has six changes of the cells of four kinds of column,
  each question given up and kept. Here is the rest of every change of eight kinds: eleven changes
  of all eight, and the six of the other four. A kind's questions are kept under every other change
  and given up under the rest, so each setting has both answers under each change, of half of the
  kinds each, and both answers stand in one request.
- ``tests/core/operator/test_keep_hiding_histories.py`` has each written history under the first
  pair of names, given up and kept, and one by the others. Here is each under the other four pairs,
  two of them given up and two kept; and sixty more random ones; with analyses, without a floor and
  at 3.

About ten minutes, so the ``flagsweep`` marker deselects it from the default run, and CI's
``flagsweep`` job runs it, in a leg of its own (D340)."""

from typing import Any

import pytest
from tests.core.operator import test_keep_hiding as narrow
from tests.core.operator.conftest import *  # noqa: F403 - the server's fixtures
from tests.core.operator.release_histories import NAMES
from tests.core.operator.test_keep_hiding_histories import HISTORIES, check_random, check_written

pytestmark = pytest.mark.flagsweep

HEADERS = (
    *("integer_few", "number_many", "date_few", "boolean_few"),
    *("text_few", "text_many", "text_coded", "list_few"),
)
CHANGES = tuple(narrow.NOW)


@pytest.mark.parametrize("next_", CHANGES)
def test_what_is_set_is_kept_or_asked_for(server: Any, next_: str) -> None:
    done = narrow.HEADERS if next_ in narrow.CHANGES else ()
    kept = {each for at, each in enumerate(HEADERS) if (at + CHANGES.index(next_)) % 2}
    narrow.check(
        server,
        next_,
        [each for each in HEADERS if each not in done],
        (None,),
        keeps=lambda name: name.rpartition("_")[0] in kept,
    )


@pytest.mark.parametrize("name", HISTORIES)
@pytest.mark.parametrize("tables", NAMES[1:])
def test_what_a_plain_import_serves_is_served_or_asked_for(
    server: Any, name: str, tables: tuple[str, str]
) -> None:
    keeps = (NAMES.index(tables) + list(HISTORIES).index(name)) % 2 == 1
    check_written(server, name, tables, keeps=keeps)


@pytest.mark.parametrize("first", range(30, 90, 20))
def test_so_it_is_of_what_nobody_wrote_out(server: Any, first: int) -> None:
    check_random(server, range(first, first + 20), (None, 3))
