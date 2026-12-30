"""What a column whose values tell units apart would say of them under *k*, and that no analysis
says it (SPEC §8.4, D484).

A **world** is who is in the cohort, of ten units whose values everyone may know. Every world is run
through ``summarise`` and ``compare_columns`` whole, and the worlds whose outputs read the same are
put together: a unit that is in the cohort in all of them, or in none, is **told of**. The oracle
reads outputs and worlds alone. With a value of its own for every unit, and the check that withholds
it taken out, units are told of at every *k* from 2 to 5 (``CONTROL``; the pass keeps its counts and
is not at fault); with the check in, the same call is not answered. A column that is still answered
is asked for in every form, with values that whoever asks knows of each unit, held by one unit, two
or three: what an answer then says of a unit is a stated limit, and pinned.

Mutants: the assertion of either analysis left out; a pass that shows one count more.
"""

import itertools
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from types import MappingProxyType
from typing import Any

import pytest

from aibi.core.analyses import columns, distribution
from aibi.core.engine import build
from aibi.core.engine.variables import Materialised, Membership, Memberships, Value
from aibi.core.schema.semantics import ExclusionReason

UNITS = 10
NO_MARKS: frozenset[Any] = frozenset()
BADGES = [f"b{n}" for n in range(UNITS)]
EXTRAS = (
    build.column(
        "customers.badge",
        "category",
        identifier=True,
        permissible_values={"values": [{"value": badge} for badge in BADGES]},
    ),
    build.column("customers.number", "integer", identifier=True),
)
CONTROL: Mapping[str, tuple[dict[str, Any], Sequence[Value]]] = {
    "category": ({"column": "customers.badge"}, BADGES),
    "bins": (
        {"column": "customers.number", "bins": [n - 0.5 for n in range(UNITS + 1)]},
        range(UNITS),
    ),
}
World = tuple[Value | None, ...]
"""Each unit's value, or ``None`` where it is not in the cohort."""


def held(world: World) -> Materialised:
    counts: dict[Value, int] = {}
    for value in world:
        if value is not None:
            counts[value] = counts.get(value, 0) + 1
    none = MappingProxyType(dict.fromkeys(ExclusionReason, 0))
    return Materialised(MappingProxyType(counts), 0, none, frozenset())


def told_of(worlds: Sequence[World], answer: Callable[[World], str]) -> list[tuple[int, World]]:
    """The units that an answer places, but where the cohort is of every unit or of none, which
    its size says."""
    alike: dict[str, list[World]] = defaultdict(list)
    for world in worlds:
        alike[answer(world)].append(world)
    return [
        (unit, group[0])
        for group in alike.values()
        if any(0 < sum(v is not None for v in world) < len(world) for world in group)
        for unit in range(len(group[0]))
        if len({world[unit] is None for world in group}) == 1
    ]


def written(outcome: Any) -> str:
    parts = [*outcome.population, *outcome.analysed, outcome.values, *outcome.caveats]
    return "\n".join(part.model_dump_json() for part in parts)


@pytest.mark.parametrize("k", [2, 3, 4, 5])
@pytest.mark.parametrize("form", CONTROL)
def test_a_value_of_its_own_tells_of_units_unless_it_is_withheld(
    form: str,
    k: int,
    distributed: Callable[..., Any],
    summarised: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    column, values = CONTROL[form]
    view = distributed([column], extras=EXTRAS)

    def answer(world: World) -> str:
        size = sum(value is not None for value in world)
        given = [([held(world)], None)]
        return written(summarised(view, [size], given, k=k, outside=UNITS - size))

    worlds = [
        tuple(value if chosen else None for value, chosen in zip(values, mask, strict=True))
        for mask in itertools.product((False, True), repeat=UNITS)
    ]
    with pytest.raises(ValueError, match="D484"):
        answer(worlds[-1])
    monkeypatch.setattr(distribution, "withheld_under_k", lambda variable: None)
    assert len(told_of(worlds, answer)) > 100


SORTS = [f"s{n}" for n in range(6)]
LISTED = {"values": [{"value": sort} for sort in SORTS]}
ANSWERED = (
    build.column("customers.sort", "category", permissible_values=LISTED),
    build.column("customers.sorts", "list<category>", permissible_values=LISTED),
    build.column("customers.number", "integer"),
    build.column("orders.sort", "category", permissible_values={**LISTED, "ordered": True}),
    build.column("orders.number", "integer"),
)
EDGES = [n - 0.5 for n in range(len(SORTS) + 1)]
FORMS: Mapping[str, dict[str, Any]] = {
    "category": {"column": "customers.sort"},
    "bins": {"column": "customers.number", "bins": EDGES},
    "list": {"column": "customers.sorts", "each": "category"},
    "each": {"column": "orders.sort", "each": "category"},
    "max": {"column": "orders.sort", "aggregate": "max"},
    "min": {"column": "orders.sort", "aggregate": "min"},
    "max of numbers": {"column": "orders.number", "aggregate": "max", "bins": EDGES},
    "mean": {"column": "orders.number", "aggregate": "mean", "bins": EDGES},
}
"""Every form that reads values out of a column that is still answered. Each unit has one value."""
KNOWN: Mapping[int, tuple[int, ...]] = {
    1: (0, 1, 2, 3, 4, 5),
    2: (0, 0, 1, 1, 2, 2),
    3: (0, 0, 0, 1, 1, 1),
}
"""The value of each of six units, by the units that hold each value."""
PLACED = {
    "one value a unit": {1: (50, 20, 0, 0), 2: (38, 8, 0, 0), 3: (8, 2, 0, 0)},
    "memberships": {1: (50, 20, 0, 0), 2: (42, 12, 0, 0), 3: (8, 2, 0, 0)},
}
"""Of the 64 cohorts, those of which the answer places some unit, at *k* 2 to 5, by the units that
hold each value."""


def answered(form: str, held_by: Sequence[int]) -> Materialised:
    """The members' values, by their numbers, in the form."""
    none = MappingProxyType(dict.fromkeys(ExclusionReason, 0))
    if form in ("list", "each"):
        rows = tuple(
            Membership(sort, held_by.count(n), len(held_by) - held_by.count(n), 0, none, NO_MARKS)
            for n, sort in enumerate(SORTS)
        )
        both = Memberships(rows, len(held_by))
        return Materialised(MappingProxyType({}), 0, none, NO_MARKS, None, both)
    numbers = "bins" in FORMS[form]
    counts = Counter[Value](n if numbers else SORTS[n] for n in held_by)
    return Materialised(MappingProxyType(counts), 0, none, NO_MARKS)


@pytest.mark.parametrize("form", FORMS)
def test_a_known_value_that_many_units_hold_places_no_unit_but_with_all_of_them(
    form: str, distributed: Callable[..., Any], summarised: Callable[..., Any]
) -> None:
    """Who asks knows every unit's value, as they know the category in a key of parent and
    category. Any subset of the units can be the cohort here, which a condition on what several
    units share does not leave so (``catalog/test_key_names.py`` pins such a case, at any *k*).
    Where three units hold each value, an answer under *k* of 3 or more places a unit only
    where the cohort is every unit of one value and no other. Where a value is one unit's, or two
    units', as it can be in a cohort that leaves few parents, more is told: D484 answers it all the
    same, and §8.4's Limits say so. ``PLACED`` pins how much, in every form."""
    found: dict[int, tuple[int, ...]] = {}
    for units, known in KNOWN.items():
        placed: list[int] = []
        for k in (2, 3, 4, 5):
            view = distributed([FORMS[form]], extras=ANSWERED, k=k)
            alike: dict[str, list[tuple[bool, ...]]] = defaultdict(list)
            for world in itertools.product((False, True), repeat=len(known)):
                members = [value for value, chosen in zip(known, world, strict=True) if chosen]
                size = len(members)
                given = [([answered(form, members)], None)]
                said = summarised(view, [size], given, k=k, outside=len(known) - size)
                alike[written(said)].append(world)
            told = [
                world
                for group in alike.values()
                for world in group
                if 0 < sum(world) < len(world)
                and any(len({*each}) == 1 for each in zip(*group, strict=True))
            ]
            placed.append(len(told))
            if units == 3 and k > 2:
                assert {*told} <= {(True,) * 3 + (False,) * 3, (False,) * 3 + (True,) * 3}
        found[units] = tuple(placed)
    print(form, found)
    assert found == PLACED["memberships" if form in ("list", "each") else "one value a unit"]


def test_a_comparison_withholds_it_too(
    columned: Callable[..., Any], contrasted: Callable[..., Any]
) -> None:
    view = columned([{"column": "customers.badge"}], extras=EXTRAS)
    world = tuple(BADGES)
    given = [([held(world)], None)] * len(view.cohorts)
    sizes = [UNITS] * len(view.cohorts)
    assert contrasted(view, sizes, given, k=None).values.positions
    with pytest.raises(ValueError, match="D484"):
        contrasted(view, sizes, given, k=2)
    assert columns.withheld_under_k is distribution.withheld_under_k
