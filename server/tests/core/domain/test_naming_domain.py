"""Every shape of ``test_naming_columns``' domain (SPEC D484), which the default run samples: the
columns whose values name units, by the rule and by the gate. About a minute."""

import pytest
from tests.core.engine.test_naming_columns import DOMAIN, outcomes, shapes

pytestmark = pytest.mark.domain


def test_a_column_is_bound_where_the_gate_says_so_over_the_whole_domain() -> None:
    drawn = shapes()
    assert len(drawn) == DOMAIN
    seen = outcomes(drawn)
    print(DOMAIN, seen)
    assert min(seen[name] for name in ("must", "answered", "spared in a key")) > 1000, seen
