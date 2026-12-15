"""Which combinators ``combine`` joins on ``rid`` (SPEC D461): one of two operands, while its
compiler has built fewer than ``sql.JOIN_BUDGET`` joins; any other keeps the stacked aggregate.

Every combinator a compiler builds is recorded, in order, with its width and whether it joined
(a spy on ``combine`` and on ``joined``), and held to that rule exactly, through each of the five
entries that build a compiler: the budget's edge (the sixteenth joins, the seventeenth does not), a
statement whose wider combinators come first (they spend none of the budget), and a count that
starts again in every compiler (two compilations give the same text and the same joins). The
statements themselves are held to the evaluator by ``test_combine_join.py``."""

import ast
import inspect
from collections.abc import Callable, Mapping
from typing import Any

import pytest
from tests.core.engine.test_grouped_identity import VARIABLES, _value, release

from aibi.core.engine import build, sql
from aibi.core.engine.data import Release
from aibi.core.engine.resolve import Resolution
from aibi.core.store.tables import TableSource


def chained() -> Release:
    """Sites have visits and visits have readings: a question two steps down keeps its lift
    (resolution drops it on a question one step down), so a cohort can hold one."""
    column, table = build.column, build.table
    descriptors = [
        build.dataset(disclosure={"allow_row_ids": True}),
        table("sites", ["site"]),
        column("sites.site", "string"),
        table("visits", ["visit"], role="event"),
        column("visits.visit", "string"),
        column("visits.site", "string"),
        column("visits.s", "category"),
        column("visits.flag", "category"),
        build.relationship("visits", ["site"], "sites", role="place"),
        table("readings", ["reading"], role="event"),
        column("readings.reading", "string"),
        column("readings.visit", "string"),
        column("readings.r", "category"),
        build.relationship("readings", ["visit"], "visits", role="taken"),
    ]
    rows: dict[str, list[dict[str, object]]] = {
        "sites": [{"site": f"t{n}"} for n in range(3)],
        "visits": [
            {"visit": "v0", "site": "t0", "s": "a", "flag": "x"},
            {"visit": "v1", "site": "t1", "s": "b", "flag": "y"},
        ],
        "readings": [{"reading": "r0", "visit": "v0", "r": "a"}],
    }
    return build.release(descriptors, rows)


def lifted() -> dict[str, Any]:
    """A combinator of two operands over the unit table, one of them a question with a lift, so a
    cohort that holds it builds the combinator again for its other lift rule (``flipped``)."""
    question = {"kind": "exists", "table": "readings", "where": [_value("readings.r", "a")]}
    return {"any": [{**question, "lift": "strict"}, {"not": _value("sites.site", "l0")}]}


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
"""Cohorts of the statements of one part each (a document holds six cohorts at most)."""

ACROSS: dict[str, list[Any]] = {
    "edge": COHORTS["edge"],
    "plain": COHORTS["plain"],
    "later": [two(at) for at in range(100, 100 + sql.JOIN_BUDGET)],
    "lifted": [lifted()] + [two(at) for at in range(200, 200 + sql.JOIN_BUDGET - 1)],
    "pair": [two(300), two(301)],
}
"""Cohorts of the statements whose parts share one compiler's budget."""

PAIRED: dict[str, Any] = {
    "column": "visits.flag",
    "aggregate": "count",
    "where": [_value("visits.s", "a", "b"), {"not": _value("visits.flag", "y")}],
}
"""A variable whose ``where`` is a combinator of two operands: the inputs build it before their
cohorts, a materialisation after them."""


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

    def watch(self: Any, name: str, value: Any) -> None:
        # The count is set once, to 0, when the compiler is made, and only ever grows by one: a
        # reset in what these statements compile fails here; ``test_only_two_lines_touch_the_count``
        # holds the methods they never reach.
        if name == "joins":
            if "joins" in vars(self):
                assert value == vars(self)["joins"] + 1, "the join count is only ever raised by one"
            else:
                assert value == 0
        setattr_(self, name, value)

    setattr_ = sql._Compiler.__setattr__  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(sql._Compiler, "__setattr__", watch)  # pyright: ignore[reportPrivateUsage]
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


def _resolved(
    variables_of: Callable[..., Resolution],
    blobs: Callable[[Any], dict[str, Any]],
    cohorts: Mapping[str, list[Any]],
    made: Release,
    variables: list[dict[str, Any]],
) -> tuple[Resolution, dict[str, TableSource]]:
    written = {
        "aibi": "1",
        "dataset": "d",
        "unit": "sites",
        "cohorts": {name: {"all": clauses} for name, clauses in cohorts.items()},
    }
    found = variables_of(written, made, variables)
    assert found.refusals == [], found.refusals
    return found, blobs(found.cohorts["plain"].release)


@pytest.fixture(scope="module")
def cases(
    variables_of: Callable[..., Resolution], blobs: Callable[[Any], dict[str, Any]]
) -> tuple[Resolution, dict[str, TableSource]]:
    return _resolved(variables_of, blobs, COHORTS, release(), VARIABLES)


@pytest.fixture(scope="module")
def shared(
    variables_of: Callable[..., Resolution], blobs: Callable[[Any], dict[str, Any]]
) -> tuple[Resolution, dict[str, TableSource]]:
    return _resolved(variables_of, blobs, ACROSS, chained(), [*VARIABLES, PAIRED])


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


def across(resolution: Resolution, sources: Mapping[str, TableSource], case: str) -> Any:
    """Statements whose compiler spends its budget in one part and builds two-operand combinators
    after it in another: a second cohort, a cohort's other lift rule, a variable after its cohorts
    (a materialisation) or before them (the inputs); and, apart, a predicate that is also the
    crossing's cohort, which builds its top combinator again."""
    c = resolution.cohorts
    some, count, paired = (resolution.variables[f"0/{index}"] for index in (1, 2, 3))
    if case == "crossing":
        return sql.compile_crossing([c["edge"]], [c["later"]], sources).statements
    if case == "lift":
        compiled = sql.compile_cohort(c["lifted"], sources)
        return [compiled.counts_sql, compiled.values_sql]
    if case == "lifted predicate":
        return sql.compile_crossing([c["plain"]], [c["lifted"]], sources).statements
    if case == "materialised":
        return sql.compile_materialised(
            [c["edge"], c["later"]], [some, count, paired], sources
        ).statements
    if case == "variable":
        return sql.compile_materialised([c["edge"]], [paired], sources).statements
    if case == "inputs":
        return sql.compile_inputs(
            [c["edge"], c["later"]], [some, count, paired], sources
        ).statements
    if case == "variable first":
        return sql.compile_inputs([c["edge"]], [paired], sources).statements
    assert case == "itself"
    return sql.compile_crossing([c["pair"]], [c["pair"]], sources).statements


@pytest.mark.parametrize(
    "case",
    [
        "crossing",
        "lift",
        "lifted predicate",
        "materialised",
        "inputs",
        "variable",
        "variable first",
        "itself",
    ],
)
def test_the_count_runs_across_the_parts_of_a_statement(
    shared: tuple[Resolution, dict[str, TableSource]], spied: dict[int, list[Event]], case: str
) -> None:
    """The budget is the compiler's, not a cohort's: a count that started again at a new cohort,
    at a lift's other rule or at a predicate would join past the sixteenth, which ``expected``
    refuses. A cohort that is also a predicate builds its top combinator twice, and each spends."""
    resolution, sources = shared
    across(resolution, sources, case)
    [events] = spied.values()
    assert events == expected(events)
    joined = [at for at, (_, join) in enumerate(events) if join]
    if case == "itself":
        assert [width for width, _ in events].count(2) == 4
        assert len(joined) == 4
        return
    assert len(joined) == sql.JOIN_BUDGET
    later = [width for width, _ in events[joined[-1] + 1 :]]
    assert 2 in later, "two-operand combinators are built after the budget is spent"


def test_only_two_lines_touch_the_count() -> None:
    """The count is written in exactly two places, ``self.joins = 0`` in ``_Compiler.__init__``
    and ``self.joins += 1`` in ``combine``, and read only beside the second: a reset or a raise in
    a method these statements never reach (a rows variable, a membership, a record filter) cannot
    hide, and no ``setattr`` or ``vars(...).update`` names it, as a string or a keyword."""
    tree = ast.parse(inspect.getsource(sql))
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}

    def method(node: ast.AST) -> str:
        found: list[str] = []
        while node in parents:
            node = parents[node]
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                found.append(node.name)
        return ".".join(reversed(found))

    writes: list[tuple[str, str]] = []
    reads: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "joins":
            assert isinstance(node.value, ast.Name), f"sql.py:{node.lineno}"
            assert node.value.id == "self", f"sql.py:{node.lineno}"
            parent = parents[node]
            if isinstance(node.ctx, ast.Load):
                reads.append(method(node))
            elif isinstance(parent, ast.Assign):
                assert parent.targets == [node], f"sql.py:{node.lineno}"
                writes.append((method(node), ast.unparse(parent)))
            else:
                assert isinstance(parent, ast.AugAssign), f"sql.py:{node.lineno}"
                writes.append((method(node), ast.unparse(parent)))
        if isinstance(node, ast.Constant):
            assert node.value != "joins", f"sql.py:{node.lineno}"
        if isinstance(node, ast.keyword):
            assert node.arg != "joins", f"sql.py:{node.lineno}"
    assert sorted(writes) == [
        ("_Compiler.__init__", "self.joins = 0"),
        ("_Compiler.combine", "self.joins += 1"),
    ]
    assert reads == ["_Compiler.combine"]
