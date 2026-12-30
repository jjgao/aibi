"""What a column whose values tell units apart would say of them under *k*, and that no analysis
says it (SPEC §8.4, D484).

A **world** is who is in the cohort, of ten units whose values everyone may know. Every world is run
through ``summarise`` and ``compare_columns`` whole, and the worlds whose outputs read the same are
put together: a unit that is in the cohort in all of them, or in none, is **told of**. The oracle
reads outputs and worlds alone. With a value of its own for every unit, and the check that withholds
it taken out, units are told of at every *k* from 2 to 5 (``CONTROL``; the pass keeps its counts and
is not at fault); with the check in, the same call is not answered. With values that units share, as
the columns that D484 spares can be, every way that six units can hold one of three values or be out
of the cohort is a world, and none is told of.

Mutants: the assertion of either analysis left out; a value of its own for each unit in the second
test.
"""

import itertools
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from types import MappingProxyType
from typing import Any

import pytest

from aibi.core.analyses import columns, distribution
from aibi.core.engine import build
from aibi.core.engine.variables import Materialised, Value
from aibi.core.schema.semantics import ExclusionReason

UNITS = 10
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


@pytest.mark.parametrize("k", [2, 3])
def test_a_value_that_units_share_tells_of_none(
    k: int, distributed: Callable[..., Any], summarised: Callable[..., Any]
) -> None:
    view = distributed([{"column": "customers.tier"}], k=k)

    def answer(world: World) -> str:
        size = sum(value is not None for value in world)
        given = [([held(world)], None)]
        return written(summarised(view, [size], given, k=k, outside=len(world) - size))

    tiers = (None, "gold", "silver", "bronze")
    assert told_of(list(itertools.product(tiers, repeat=6)), answer) == []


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
