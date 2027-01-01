"""Every removal of a whole descriptor (SPEC D487, ``test_removals.removals``) of every release of
``test_naming_links`` with a stored key and at most one parent, under a smallest count of
2 to 5 by turns: each list of what the server says that it lets be shown has what the tools refuse
of the draft before it and show after it, and nothing else. About 6 minutes."""

from collections import Counter

import pytest
from tests.core.store.test_removals import (
    KINDS,
    KS,
    MAY_SHOW,
    Asking,
    asking,
    domain,
    none_unnamed,
    outcomes,
)

pytestmark = pytest.mark.domain
__all__ = ["asking"]

REMOVALS = 480


def test_every_removal_names_all_that_the_tools_show_after_it_and_refuse_before(
    asking: Asking,
) -> None:
    pairs = domain()
    assert len(pairs) == REMOVALS
    seen: Counter[tuple[str, str]] = Counter()
    for turn, k in enumerate(KS):
        seen += outcomes(asking, pairs[turn :: len(KS)], [k])
    print(seen)
    assert none_unnamed(seen), seen
    for kind in KINDS:
        named = {name for (of, name), n in seen.items() if of == kind and n}
        may = {"identifiers.off", "read_out.on", "memberships.off"}
        assert named & may == set(MAY_SHOW[kind]), (kind, seen)
