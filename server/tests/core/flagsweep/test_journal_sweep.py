"""A table withheld whole under a disclosure setting (SPEC D451), swept through the tools wider
than the core suite does.

``journal.sweep`` over every journal of up to four transactions (three states each), entries
``m`` of 2 and 3 per transaction, at floors 2 to 5: what the tools give of the entries (their
statistics, documents with them as the unit, and documents with the transactions as the unit
that read them) pins no transaction count, total or sum of two beyond what the transactions' own
outputs pin, their two-valued collapses included (D297's Limits), and without the flag it does
(the control, over the journals of up to three transactions); the core suite sweeps three
journals at one floor and a pair at another (``tests/core/catalog/test_withheld_tables.py``).

About eleven minutes: the ``flagsweep`` marker deselects it from the default run, and CI's
``flagsweep`` job runs it (``-m flagsweep``)."""

from typing import Any

import pytest
from tests.core.catalog import journal

pytestmark = pytest.mark.flagsweep

WORLDS = [statuses for size in range(5) for statuses in journal.statuses_of(size)]
FLOORS = [2, 3, 4, 5]
CONTROL = sum(1 for statuses in WORLDS if len(statuses) <= 3)
"""The control sweeps the journals of up to three transactions: enough to find the leak at each
floor (its power), at a fraction of the cost."""


@pytest.mark.parametrize("m", [2, 3])
def test_through_the_tools_no_journal_s_entries_pin_a_transaction_count(world: Any, m: int) -> None:
    flagged = journal.sweep(world, WORLDS, m, True, FLOORS)
    control = journal.sweep(world, WORLDS[:CONTROL], m, False, FLOORS)
    for k in FLOORS:
        assert journal.beyond(flagged[k], k) == set(), k
        assert journal.beyond(control[k], k) != set(), k
