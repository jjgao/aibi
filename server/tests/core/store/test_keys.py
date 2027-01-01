"""What the server says that an edit of a table's key lets be shown (SPEC D489), held to what the
tools show of the draft before it and after it, under a smallest count of 2 to 5, as
``test_removals.py`` holds a removal, by its oracle.

**The domain** (``keys``): the releases of ``test_removals``, with row ids allowed or not. Each
table is given each key of ``KEYS`` that it has not, its own in the other order, or none, or one
where it had none: from the
draft without the relationships that lead to other columns of it and, for none, without the
endpoint over it, which is how a person gets there. The default run draws one of each sort of edit
for each list that it can name something in; ``tests/core/domain`` takes all, each under one
count, by turns.

A table that had no key was no unit, so its columns can be answered afterwards where nothing was
said of them before: ``counting`` names the table, and no list its columns (``UNNAMED``).

Not seen here: which categories or bins an answer shows. The oracle asks of a column whether it is
answered, so a category of a table that the new unit leads to, pooled before and by itself after,
is no difference to it; ``test_key_words.py`` holds that by an example.

Mutants: those of ``test_removals``.
"""

import random
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from tests.core.engine.test_naming_links import Links, shapes
from tests.core.store.test_removals import (
    ELSEWHERE,
    ENDS,
    KS,
    UNNAMED,
    Asking,
    Removal,
    asking,
    full,
    lists_of,
    outcomes,
)

from aibi.core.engine import build
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.release import check_release

__all__ = ["asking"]

Key = tuple[str, ...] | None
KEYS: dict[str, tuple[Key, ...]] = {
    "crops": (("a",), ("a", "b"), ("sort",), ("a", "b", "kind"), None),
    "plots": (("a", "b"), ("sort",), None),
    "sites": (("sort",), ("id", "sort"), None),
}
TURNED = "the same key in another order"
SORTS = ("another key", "a wider key", "no key", TURNED, "a key where there was none")
MAY_SHOW: dict[str, tuple[str, ...]] = {
    "another key": ("identifiers.off", "read_out.on", "memberships.off"),
    "a wider key": ("read_out.on", "memberships.off"),
    "no key": ("identifiers.off", "read_out.on", "memberships.off"),
    TURNED: (),
    "a key where there was none": (),
}
"""The lists in which each sort of edit names, by hand, what may be shown after."""


@dataclass(frozen=True)
class Keyed(Removal):
    """A release, and the key that the table ``removed`` is given in it."""

    key: Key = None

    @property
    def edit(self) -> dict[str, Any]:
        pointer = "/fields/primary_key"
        return {"op": "set", "descriptor": self.removed, "pointer": pointer, "value": self.value}

    @property
    def value(self) -> list[str] | None:
        return None if self.key is None else [*self.key]

    @property
    def after(self) -> list[Descriptor]:
        def keyed(one: Descriptor) -> Descriptor:
            fields = {**one.fields.model_dump(exclude_unset=True), "primary_key": self.value}
            return build.descriptor("table", one.id, fields)

        return [keyed(one) if one.id == self.removed else one for one in self.given]


def _leads_elsewhere(one: Descriptor, table: str, key: Key) -> bool:
    """Whether it is a relationship into the table by other columns than the key."""
    if one.kind != "relationship" or one.fields.parent_table != table:
        return False
    return key is None or {*one.fields.parent_columns} != {*key}


def keys(shape: Links) -> Iterator[Keyed]:
    for row_ids in (True, False):
        given = full(shape, marked=False, row_ids=row_ids)
        for table in (one for one in given if one.kind == "table" and one.id in KEYS):
            assert table.kind == "table"
            held = table.fields.primary_key
            turned = () if held is None or len(held) < 2 else (tuple(reversed(held)),)
            for key in (*KEYS[table.id], *turned):
                if key == (None if held is None else tuple(held)):
                    continue
                gone = {one.id for one in given if _leads_elsewhere(one, table.id, key)}
                gone |= {f"cov:{one.removeprefix('rel:')}" for one in gone}
                gone |= {ENDS} if key is None and table.id == "crops" else set[str]()
                before = tuple(one for one in given if one.id not in gone)
                wider = key is not None and held is not None and {*held} < {*key}
                sort = SORTS[2] if key is None else SORTS[4] if held is None else SORTS[wider]
                sort = TURNED if (key,) == turned else sort
                asked = Keyed(before, table.id, sort, key)
                if not check_release(asked.after):
                    yield asked


def domain() -> list[Keyed]:
    return [
        asked
        for shape in shapes()
        if (shape.derived, shape.beds, shape.areas, shape.mark) == (None, None, None, False)
        and shape.key != ("b", "kind")
        and None in (shape.plots, shape.sites)
        for asked in keys(shape)
    ]


def test_an_edit_of_a_key_names_all_that_the_tools_show_after_it_and_refuse_before(
    asking: Asking,
) -> None:
    draw, every = random.Random(489), domain()
    may = {name for names in MAY_SHOW.values() for name in names}
    assert {(one.kind, name) for one in every for name in lists_of(one) & may} == {
        (kind, name) for kind, names in MAY_SHOW.items() for name in names
    }
    pairs: list[Keyed] = []
    for kind in SORTS:
        for name in (*MAY_SHOW[kind], "nothing"):
            pool = [one for one in every if one.kind == kind and name in lists_of(one)]
            if pool:
                pairs.append(draw.choice(pool))
    assert {one.kind for one in pairs} == {*SORTS}
    seen = outcomes(asking, pairs[::2], KS[::2]) + outcomes(asking, pairs[1::2], KS[1::2])
    for kind, names in MAY_SHOW.items():
        assert all(seen[kind, name] for name in names), (kind, seen)
    assert only_of_a_new_unit(seen)


def only_of_a_new_unit(seen: Counter[tuple[str, str]]) -> bool:
    """Whether what the tools say nothing of before and answer after, in no list, is of a table
    that had no key alone, and then of its own columns."""
    return not any(seen[kind, UNNAMED] for kind in SORTS[:4]) and not any(
        seen[kind, ELSEWHERE] for kind in SORTS
    )
