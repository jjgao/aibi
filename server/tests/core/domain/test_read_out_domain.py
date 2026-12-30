"""Every edit (SPEC D485, ``test_read_out.edits``) of every release of ``test_naming_links`` with a
stored key and at most one parent: the columns that the edit names are those that ``run_analysis``
refuses on one side alone for what their values tell, and no edit uncovers a column without a name,
or a setting, among what may show more. Marks, keys and relationships are edited where neither side
allows row ids too. Left out are what differs in names alone (the second parent of each sort, and
the key of ``b`` for that of ``a``) and the marked releases, which the marks make. About three and a
half minutes."""

import pytest
from tests.core.engine.test_naming_links import descriptors, shapes
from tests.core.store.test_read_out import (
    KINDS,
    TOLD_OTHERWISE,
    Asked,
    asked,
    both,
    edited,
    outcomes,
)

pytestmark = pytest.mark.domain
__all__ = ["asked"]

SHAPES = 46
EDITS = 1744


def test_every_edit_names_the_columns_withheld_on_one_side_alone_and_uncovers_none_in_silence(
    asked: Asked,
) -> None:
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
        for shape in drawn
        for name, before, after in edited(descriptors(shape))
        for pair in both(name, before, after)
    ]
    assert len(pairs) == 2 * EDITS
    seen = outcomes(asked, pairs)
    print(len(asked.known), seen)
    for name in KINDS:
        named = seen[name, "shows"], seen[name, "keeps"]
        if name in TOLD_OTHERWISE:
            assert max(named) == 0 < seen[name, "otherwise"], (name, seen)
        else:
            assert min(named) > 5, (name, seen)
