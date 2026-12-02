"""A table withheld whole under a disclosure setting (SPEC D451, D449), swept wider than the
core suite does.

``withheld_brute`` (``tests/core/catalog/test_grouped_sources.py``) under each of ``CASES`` (the
floor above the setting, the setting above the floor, a draft under its published setting),
every count of ``withheld_counts`` (below *k*, at and around ``2k`` and ``3k``, and past them) in
each role of a grouped coverage: no count of the flagged table changes a statement; the core
suite runs the floor alone at four counts. The sweep of the journals through the tools is the
``flagsweep`` job's (``tests/core/flagsweep``).

The ``domain`` marker deselects them from the default run: CI's ``domain`` job runs them."""

from typing import Any

import pytest
from tests.core.catalog.test_grouped_sources import CASES, Case, withheld_brute

pytestmark = pytest.mark.domain


@pytest.mark.parametrize("case", CASES, ids=[case.name for case in CASES])
@pytest.mark.parametrize("role", ["assign", "plans", "sites"])
def test_no_count_of_a_withheld_table_changes_a_statement_in_any_case(
    world: Any, monkeypatch: pytest.MonkeyPatch, case: Case, role: str
) -> None:
    withheld_brute(world, monkeypatch, case, role)
