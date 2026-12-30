"""Every shape of the domains of ``test_naming_columns`` and ``test_naming_links`` (SPEC D484),
which the default run samples: the columns whose values name units, by the rule and by the gate.
About two minutes."""

import pytest
from tests.core.engine import test_naming_links as links
from tests.core.engine.test_naming_columns import DOMAIN, outcomes, shapes

pytestmark = pytest.mark.domain


def test_a_column_is_bound_where_the_gate_says_so_over_the_whole_domain() -> None:
    drawn = shapes()
    assert len(drawn) == DOMAIN
    seen = outcomes(drawn)
    print(DOMAIN, seen)
    assert min(seen[name] for name in ("must", "answered", "spared in a key")) > 1000, seen


def test_so_it_is_beside_foreign_keys_that_share_columns() -> None:
    drawn = links.shapes()
    assert len(drawn) == links.DOMAIN
    seen = links.outcomes(drawn)
    print(links.DOMAIN, seen)
    assert min(seen[name] for name in ("bound", "spared, the columns shared")) > 1000, seen
