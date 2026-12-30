"""``resolve.read_out_columns`` (SPEC D485) says again what phases 1 and 2 decide of a column:
whether some form of it runs over some path under a smallest count. Here it is held to them.

``SMALL`` releases, drawn by a seed, of two or three tables and up to three relationships (to
themselves too), with keys or without, marks, scope columns (an identifier or without a datatype
among them), record filters, one-to-one steps, withheld tables, and row ids allowed or not: every
column is asked for by each form of §9.2 that gives values, from every unit and over **every** path
of up to three steps, with a ``where`` on the last step's scope columns and without. And every line
of ups, downs and ups again, up to 17 steps, whose last down step's coverage, or whose first's, has
scope columns or none does: there the depth of clauses and the length of paths are the limits. Two
tests more hold what the draws seldom meet: a scope column that no predicate may read, and a table
that is near by one path and at the length of a path by the one that pools its rows.

The oracle knows the rule in nothing: it reads whether a document of one variable is refused. It
takes no path for another, which is why it is no way to answer an operator.

Mutants: either walk a step longer or shorter; a scoped step passed, or never taken; the clause of
its ``where``, or that of a list's items, not counted; its scope column not asked for; identifiers
kept where row ids are not allowed; an order, a time offset or a list not read.
"""

import itertools
import random
from collections import Counter
from collections.abc import Iterator, Sequence
from typing import Any

import pytest
from tests.core.analyses.conftest import check_document
from tests.core.engine.read_out import ORDER, SYNTAX, line, scope_of

from aibi.core.engine import build
from aibi.core.engine.data import Release
from aibi.core.engine.resolve import read_out_columns
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.refusals import RefusalCode
from aibi.core.schema.release import check_release

SMALL = 100
STEPS = 3
Path = Sequence[dict[str, str]]
VALUES: Sequence[tuple[str, dict[str, Any]]] = (
    ("category", {}),
    ("category", {"permissible_values": ORDER}),
    ("boolean", {}),
    ("integer", {}),
    ("time_offset", {"units": "d"}),
    ("list<category>", {"list_syntax": SYNTAX}),
    ("string", {}),
)


def _release(given: Sequence[Descriptor]) -> Release:
    return Release("d", "sha256:" + "0" * 64, tuple(given), {})


def _refused(release: Release, unit: str, asked: dict[str, Any]) -> set[str]:
    checked = check_document(
        {
            "aibi": "1",
            "dataset": "d",
            "unit": unit,
            "cohorts": {"every": {"all": []}},
            "views": [
                {
                    "analysis": "summary.distribution",
                    "cohorts": ["every"],
                    "params": {"columns": [asked]},
                }
            ],
        },
        release,
        floor=3,
    )
    return {str(one.code) for one in checked.refusals}


def _forms(
    release: Release, column: str, datatype: str | None, path: Path
) -> Iterator[dict[str, Any]]:
    given: dict[str, Any] = {"column": column, **({"via": path} if path else {})}
    bins = {"bins": [0, 1]} if datatype in ("integer", "time_offset") else {}
    yield {**given, **bins}
    yield {**given, "each": "category"}
    yield {**given, "aggregate": "max", **bins}
    if (
        path
        and path[-1]["dir"] == "down"
        and (where := scope_of(release.descriptors, path[-1]["rel"]))
    ):
        yield {**given, "aggregate": "max", "where": where, **bins}


def _served(release: Release, paths: Sequence[tuple[str, str, Path]]) -> set[str]:
    """The columns that some form reads out over some of the ``paths``, each from a unit to a
    table. No other form is asked for of a table that is no unit, nor of a string below one step:
    no path changes what is said of either."""
    read: set[str] = set()
    units = {
        unit
        for unit, _, _ in paths
        if str(RefusalCode.INVALID_UNIT) not in _refused(release, unit, {"column": f"{unit}.k"})
    }
    for unit, table, path in paths:
        if unit not in units:
            continue
        for name in release.columns(table):
            described = release.column(table, name)
            assert described is not None
            if described.fields.datatype == "string" and len(path) > 1:
                continue
            if described.id not in read and any(
                not _refused(release, unit, asked)
                for asked in _forms(release, described.id, described.fields.datatype, path)
            ):
                read.add(described.id)
    return read


def _every_path(release: Release) -> list[tuple[str, str, Path]]:
    found: list[tuple[str, str, Path]] = []
    pending: list[tuple[str, str, Path]] = [(unit, unit, ()) for unit in release.table_ids]
    while pending:
        unit, at, path = pending.pop(0)
        found.append((unit, at, path))
        for link in release.joining(at) if len(path) < STEPS else ():
            fields = link.fields
            if fields.child_table == at:
                pending.append((unit, fields.parent_table, [*path, {"rel": link.id, "dir": "up"}]))
            if fields.parent_table == at:
                pending.append((unit, fields.child_table, [*path, {"rel": link.id, "dir": "down"}]))
    return found


def _drawn(draw: random.Random) -> list[Descriptor]:
    """A release of a few tables, valid or not."""
    names = [f"t{n}" for n in range(draw.choice((2, 2, 3)))]
    made: list[Descriptor] = [
        build.dataset(disclosure={"min_cell_count": 3, "allow_row_ids": draw.random() < 0.7})
    ]
    links = [
        (draw.choice(names), draw.choice(names), f"p{n}") for n in range(draw.choice((1, 2, 2, 3)))
    ]
    scopes: dict[str, str | None] = {}
    for table in names:
        columns: dict[str, tuple[str | None, dict[str, Any]]] = {"k": ("string", {})}
        columns |= {at: ("string", {}) for child, _, at in links if child == table}
        scopes[table] = draw.choice(("category", "category", "string", None))
        columns["s"] = (scopes[table], {})
        for n, (datatype, more) in enumerate(draw.sample(VALUES, 2)):
            columns[f"v{n}"] = (datatype, dict(more))
        for _, more in columns.values():
            if draw.random() < 0.12:
                more["identifier"] = True
        inside = [name for name, (datatype, _) in columns.items() if datatype != "list<category>"]
        keys = (None, None, ["k"], ["k"], draw.sample(inside, 2))
        withheld: dict[str, Any] = {"withhold_under_k": True} if draw.random() < 0.15 else {}
        made.append(build.table(table, draw.choice(keys), **withheld))
        made += [
            build.column(f"{table}.{at}", kind, **more) for at, (kind, more) in columns.items()
        ]
    for child, parent, at in links:
        link = f"rel:{child}.r_{at}"
        made.append(
            build.relationship(
                child, [at], parent, ["k"], role=f"r_{at}", one_to_one=draw.random() < 0.15
            )
        )
        covered = draw.choice(("none", "all", "filtered", "scoped", "scoped"))
        if covered == "scoped":
            asked = f"asked_{at}"
            made += [
                build.table(asked, ["p", "s"], role="coverage"),
                build.column(f"{asked}.p", "string"),
                build.column(f"{asked}.s", scopes[child]),
                build.coverage(
                    link,
                    {"table": asked, "parent_columns": {"p": "k"}, "scope_columns": {"s": "s"}},
                ),
            ]
        elif covered != "none":
            filters = {"s": ["v0"]} if covered == "filtered" else None
            made.append(build.coverage(link, "all", record_filter=filters))
    return made


def test_a_column_is_read_out_where_some_form_of_it_runs_over_some_path() -> None:
    draw = random.Random(485)
    seen: Counter[str] = Counter()
    while seen["releases"] < SMALL:
        given = _drawn(draw)
        if check_release(given):
            continue
        release = _release(given)
        served = _served(release, _every_path(release))
        assert read_out_columns(release) == served, [one.model_dump() for one in given]
        seen["releases"] += 1
        seen["read"] += bool(served)
        seen["not all"] += len(served) < sum(
            len(release.columns(table)) for table in release.table_ids
        )
    print(seen)
    assert min(seen.values()) > SMALL / 2, seen


@pytest.mark.parametrize("scoped", [None, "first", "last"])
def test_the_limits_of_a_line_of_steps_are_those_of_phase_1(scoped: str | None) -> None:
    ends: Counter[str] = Counter()
    ways = itertools.product((0, 1, 7, 8, 9), (0, 1, 2, 6, 7, 8, 9), (0, 1, 8))
    lines = {(up, down, after) for up, down, after in ways if 0 < up + down + after <= 17}
    lines |= {(16, 0, 0), (17, 0, 0), (15, 1, 0), (16, 1, 0), (14, 1, 1), (9, 7, 0), (10, 7, 0)}
    for up, down, after in sorted(lines):
        if scoped is not None and not down:
            continue
        at = {"first": up, "last": up + down - 1}.get(scoped or "")
        given, path = line([*["up"] * up, *["down"] * down, *["up"] * after], at)
        assert not check_release(given), check_release(given)
        release, end = _release(given), f"t{len(path)}"
        served = _served(release, [("t0", end, path)]) if len(path) <= 16 else set[str]()
        said = {one for one in read_out_columns(release) if one.startswith(f"{end}.")}
        assert said == served, (up, down, after)
        ends.update(one.split(".")[1] for one in served)
        ends["none"] += not served
    print(ends)
    assert {"n", "l", "o", "none"} <= ends.keys(), ends


ENDS: dict[str, list[Descriptor]] = {
    "marked": [build.column("t1.s", "category", identifier=True)],
    "in a key": [build.table("t1", ["p", "s"], withhold_under_k=True)],
    "a foreign key": [
        build.table("plots", ["s"], withhold_under_k=True),
        build.column("plots.s", "category"),
        build.relationship("t1", ["s"], "plots", role="plot"),
    ],
}


@pytest.mark.parametrize("way", ENDS)
@pytest.mark.parametrize("row_ids", [True, False])
def test_a_scope_column_that_no_predicate_may_read_keeps_the_rows_from_an_aggregate(
    way: str, row_ids: bool
) -> None:
    given, _ = line(["down"], 0)
    dataset = build.dataset(disclosure={"min_cell_count": 3, "allow_row_ids": row_ids})
    new = {found.id: found for found in [dataset, *ENDS[way]]}
    release = _release(list({**{found.id: found for found in given}, **new}.values()))
    assert not check_release(release.descriptors)
    served = {one for one in _served(release, _every_path(release)) if one.startswith("t1.")}
    assert ("t1.n" in served) == row_ids
    assert {one for one in read_out_columns(release) if one.startswith("t1.")} == served


@pytest.mark.parametrize("ups", [15, 16])
def test_a_scoped_step_is_the_last_of_sixteen_at_most(ups: int) -> None:
    """The last table is reached in two steps too, over which its rows are not pooled."""
    given, path = line([*["up"] * ups, "down"], ups)
    end = f"t{ups + 1}"
    more: list[Descriptor] = [
        build.table("near"),
        build.column("near.k", "string"),
        build.column("near.p", "string"),
        build.column(f"{end}.q", "string"),
        build.relationship("near", ["p"], "t0", ["k"], role="near"),
        build.relationship(end, ["q"], "near", ["k"], role="near"),
        build.table("asked_near", ["p", "s"], role="coverage"),
        build.column("asked_near.p", "string"),
        build.column("asked_near.s", "string"),
        build.coverage(
            "rel:near.near",
            {"table": "asked_near", "parent_columns": {"p": "k"}, "scope_columns": {"s": "k"}},
        ),
    ]
    release = _release([*given, *more])
    assert not check_release(release.descriptors), check_release(release.descriptors)
    near = [{"rel": "rel:near.near", "dir": "down"}, {"rel": f"rel:{end}.near", "dir": "down"}]
    paths: list[tuple[str, str, Path]] = [("t0", end, near)]
    paths += [("t0", end, path)] if len(path) <= 16 else []
    served = _served(release, paths)
    assert (f"{end}.n" in served, f"{end}.l" in served) == (ups == 15, True)
    assert {one for one in read_out_columns(release) if one.startswith(f"{end}.")} == served
