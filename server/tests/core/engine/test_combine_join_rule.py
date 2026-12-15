"""Which combinators ``combine`` joins on ``rid`` (SPEC D461): one of two operands, while its
compiler has built fewer than ``sql.JOIN_BUDGET`` joins; any other keeps the stacked aggregate.

Every combinator a compiler builds is recorded, in order, with its width and whether it joined
(a spy on ``combine`` and on ``joined``), and held to that rule exactly, through each of the five
entries that build a compiler: the budget's edge (the sixteenth joins, the seventeenth does not), a
statement whose wider combinators come first (they spend none of the budget), and a count that
starts again in every compiler (two compilations give the same text and the same joins). The
statements themselves are held to the evaluator by ``test_combine_join.py``."""

from collections.abc import Callable, Mapping
from typing import Any

import pytest
from tests.core.engine.test_grouped_identity import VARIABLES, _value, release

from aibi.core.engine import sql
from aibi.core.engine.resolve import Resolution
from aibi.core.store.tables import TableSource


def two(at: int) -> dict[str, Any]:
    """A combinator of two operands over the unit table that canonicalisation keeps as it is."""
    return {"any": [_value("sites.site", f"a{at}"), {"not": _value("sites.site", f"b{at}")}]}


def three(at: int) -> dict[str, Any]:
    """One of three operands."""
    return {
        "any": [
            _value("sites.site", f"c{at}"),
            {"not": _value("sites.site", f"d{at}")},
            {"not": _value("sites.site", f"e{at}")},
        ]
    }


COHORTS: dict[str, list[Any]] = {
    "edge": [two(at) for at in range(sql.JOIN_BUDGET)],
    "past": [two(at) for at in range(sql.JOIN_BUDGET + 1)],
    "mixed": [three(at) for at in range(5)] + [two(at) for at in range(sql.JOIN_BUDGET)],
    "plain": [_value("sites.site", "t0")],
}


Event = tuple[int, bool]


@pytest.fixture
def spied(monkeypatch: pytest.MonkeyPatch) -> dict[int, list[Event]]:
    """Each compiler's combinators, by the compiler's ``id``: their widths and whether they
    joined, in the order they were built."""
    events: dict[int, list[Event]] = {}
    combine, joined = sql._Compiler.combine, sql._Compiler.joined  # pyright: ignore[reportPrivateUsage]

    def spy_combine(self: Any, kind: Any, relations: Any, table: str) -> str:
        events.setdefault(id(self), []).append((len(relations), False))
        return combine(self, kind, relations, table)

    def spy_joined(self: Any, kind: Any, relations: Any) -> Any:
        # ``combine`` builds its operands before it is called, so the join it asks for is the
        # one of the combinator recorded last.
        found = events[id(self)]
        width, done = found[-1]
        assert width == len(relations)
        assert not done
        found[-1] = (width, True)
        return joined(self, kind, relations)

    monkeypatch.setattr(sql._Compiler, "combine", spy_combine)  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(sql._Compiler, "joined", spy_joined)  # pyright: ignore[reportPrivateUsage]
    return events


def expected(events: list[Event]) -> list[Event]:
    """The rule, applied to the widths in the order they were built."""
    joins = 0
    found: list[Event] = []
    for width, _ in events:
        join = 2 <= width <= sql.JOINED_OPERANDS and joins < sql.JOIN_BUDGET
        joins += join
        found.append((width, join))
    return found


@pytest.fixture(scope="module")
def cases(
    variables_of: Callable[..., Resolution], blobs: Callable[[Any], dict[str, Any]]
) -> tuple[Resolution, dict[str, TableSource]]:
    written = {
        "aibi": "1",
        "dataset": "d",
        "unit": "sites",
        "cohorts": {name: {"all": clauses} for name, clauses in COHORTS.items()},
    }
    found = variables_of(written, release(), VARIABLES)
    assert found.refusals == [], found.refusals
    return found, blobs(found.cohorts["plain"].release)


def entries(
    resolution: Resolution, sources: Mapping[str, TableSource], name: str
) -> dict[str, Any]:
    """The cohort ``name`` compiled by every entry; each builds one compiler."""
    cohorts = resolution.cohorts
    cohort, plain = cohorts[name], cohorts["plain"]
    some, count = (resolution.variables[f"0/{index}"] for index in (1, 2))
    return {
        "cohort": lambda: (lambda c: [c.counts_sql, c.values_sql])(
            sql.compile_cohort(cohort, sources)
        ),
        "crossing": lambda: list(sql.compile_crossing([plain], [cohort], sources).statements),
        "materialised": lambda: list(
            sql.compile_materialised([cohort], [some, count], sources).statements
        ),
        "inputs": lambda: list(sql.compile_inputs([cohort], [some, count], sources).statements),
        "members": lambda: [sql.compile_members(cohort, sources).statement],
    }


def test_the_constants_are_pinned() -> None:
    assert sql.JOINED_OPERANDS == 2
    assert sql.JOIN_BUDGET == 16


ENTRIES = ["cohort", "crossing", "materialised", "inputs", "members"]


@pytest.mark.parametrize("entry", ENTRIES)
@pytest.mark.parametrize("name", ["edge", "past", "mixed", "plain"])
def test_each_combinator_joins_by_the_rule(
    cases: tuple[Resolution, dict[str, TableSource]],
    spied: dict[int, list[Event]],
    entry: str,
    name: str,
) -> None:
    resolution, sources = cases
    first = entries(resolution, sources, name)[entry]()
    assert len(spied) == 1, "an entry builds one compiler"
    [events] = spied.values()
    assert events == expected(events)
    widths = [width for width, _ in events]
    joins = sum(join for _, join in events)
    if name == "plain":
        assert joins == widths.count(2)
    else:
        # Every statement over these cohorts builds enough two-operand combinators to reach the
        # budget's edge, so the edge itself is tested, not only a count under it.
        assert widths.count(2) >= sql.JOIN_BUDGET
        assert joins == sql.JOIN_BUDGET
    if name == "mixed":
        last = max(at for at, (_, join) in enumerate(events) if join)
        assert any(width == 3 for width, _ in events[:last]), "wide ones came first"
    spied.clear()
    second = entries(resolution, sources, name)[entry]()
    [again] = spied.values()
    assert again == events, "the count starts again in every compiler"
    assert second == first


@pytest.mark.parametrize(
    ("name", "joined"), [("edge", [True] * 16), ("past", [True] * 16 + [False])]
)
def test_the_budgets_edge_in_the_cohort_entry(
    cases: tuple[Resolution, dict[str, TableSource]],
    spied: dict[int, list[Event]],
    name: str,
    joined: list[bool],
) -> None:
    """The cohort entry builds one two-operand combinator for each clause: over sixteen the
    sixteenth joins, over seventeen the seventeenth keeps the aggregate."""
    resolution, sources = cases
    entries(resolution, sources, name)["cohort"]()
    [events] = spied.values()
    assert [join for width, join in events if width == 2] == joined
