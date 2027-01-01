"""Every edit of a table's key (SPEC D489, ``test_keys.keys``) of the releases whose removals
``test_removals_domain.py`` takes, under a smallest count of 2 to 5 by turns: each list of what the
server says that it lets be shown has what the tools refuse of the draft before it and show after
it, and nothing else. About 10 minutes."""

from collections import Counter

import pytest
from tests.core.store.test_keys import (
    KS,
    MAY_SHOW,
    asking,
    domain,
    only_of_a_new_unit,
    outcomes,
)
from tests.core.store.test_removals import Asking

pytestmark = pytest.mark.domain
__all__ = ["asking"]

EDITS = 598


def test_every_edit_of_a_key_names_all_that_the_tools_show_after_it_and_refuse_before(
    asking: Asking,
) -> None:
    pairs = domain()
    assert len(pairs) == EDITS
    seen: Counter[tuple[str, str]] = Counter()
    for turn, k in enumerate(KS):
        seen += outcomes(asking, pairs[turn :: len(KS)], [k])
    print(seen)
    assert only_of_a_new_unit(seen), seen
    for kind, names in MAY_SHOW.items():
        named = {name for (of, name), n in seen.items() if of == kind and n}
        assert named & {"identifiers.off", "read_out.on", "memberships.off"} == {*names}, seen
