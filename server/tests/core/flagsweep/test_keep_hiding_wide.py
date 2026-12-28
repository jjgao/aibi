"""What an operator set is kept at a re-import or asked for (SPEC D482), over every change of the
cells that ``tests/core/operator/test_keep_hiding.py`` has, under eight kinds of column. The default
run has six changes of four, which each mutant named there fails.

Minutes long, so the ``flagsweep`` marker deselects it from the default run, and CI's ``flagsweep``
job runs it."""

from typing import Any

import pytest
from tests.core.operator.conftest import *  # noqa: F403 - the server's fixtures
from tests.core.operator.test_keep_hiding import NOW, check

pytestmark = pytest.mark.flagsweep

HEADERS = (
    *("integer_few", "number_many", "date_few", "boolean_few"),
    *("text_few", "text_many", "text_coded", "list_few"),
)


@pytest.mark.parametrize("next_", NOW)
def test_what_is_set_is_kept_or_asked_for(server: Any, next_: str) -> None:
    check(server, next_, HEADERS, (None,))
