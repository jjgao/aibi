"""Every edit (SPEC D485, ``test_read_out.edits``) of every release of ``test_naming_links`` with a
stored key and at most one parent: the columns that the edit names are those that ``run_analysis``
answers on one side alone. Left out are what differs in names alone (the second parent of each
sort, and the key of ``b`` for that of ``a``) and the marked releases, which the marks make.
About three minutes."""

import pytest
from tests.core.engine.test_naming_links import descriptors, shapes
from tests.core.store.test_read_out import KINDS, Asked, asked, both, edits, outcomes

pytestmark = pytest.mark.domain
__all__ = ["asked"]

SHAPES = 46
EDITS = 1048


def test_every_edit_names_the_columns_that_it_lets_be_read_out_or_keeps(asked: Asked) -> None:
    drawn = [
        shape
        for shape in shapes()
        if (shape.derived, shape.beds, shape.areas, shape.mark) == (None, None, None, False)
        and shape.key != ("b", "kind")
        and None in (shape.plots, shape.sites)
    ]
    assert len(drawn) == SHAPES
    pairs = [
        pair
        for before in map(descriptors, drawn)
        for name, after in edits(before)
        for pair in both(name, before, after)
    ]
    assert len(pairs) == 2 * EDITS
    seen = outcomes(asked, pairs)
    print(len(asked.known), seen)
    for name in KINDS:
        assert min(seen[name, "shows"], seen[name, "keeps"]) > 5, (name, seen)
