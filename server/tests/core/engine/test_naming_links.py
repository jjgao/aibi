"""Which columns name units, where foreign keys are composite, share columns and are bound in part
(SPEC §8.4, D484).

``crops`` has two columns ``a`` and ``b`` that up to four relationships hold: ``plots`` and
``beds`` by both, ``sites`` by ``a`` and ``areas`` by ``b``. A parent of both is open, or a record
filter of its own relationship to ``roots`` holds one of its columns to one value, or that
relationship alone holds ``a``, or it has no key and a further table refers to it by ``a`` too. The
relationship to ``plots`` may be one-to-one and its coverage may filter ``a`` or ``b``; ``a`` may
be marked; and ``d`` may be a map that knows one ``a``, a map of such a map, a sum of ``a`` and
``b`` or the days between them. ``shapes`` is every such release (``DOMAIN``), which ``-m domain``
judges whole and the default run by a draw.

**The oracle** is the gate. ``Asked.takes`` looks for ``ROWS`` crops that agree in some columns, as
``a`` and ``b`` each stay or differ from row to row, with the parents' rows they need, and gives
each to ``gate.check``. A column of which it takes many rows in a group of rows, and in that group
no two of one value, tells rows apart and must be bound. The other way round, a bound column is an
identifier outright, or in a key that the oracle finds such a column in, or tied to one by a
derivation, but for the losses that D484 states (``LOSSES``), which are counted.

Three more classes are judged by the same gate, each with the same shape left open beside it
(``FURTHER``): a parent that a table further up binds, a record filter of two columns, and a
relationship whose sides name their columns the other way round.

Mutants: a foreign key that varies whenever its parent's table is open; one that shares a column
never varying (``test_a_foreign_key_that_shares_a_column_can_vary``); a parent's column that need
not be in each of its unique sets; a derivation followed for one step. In ``FURTHER``: a parent's
own foreign key left unread; one column of a record filter read; a parent's column looked up by
the child's name. In the count of reads: a parent read again for each relationship, for each
column, or for each pair of them.
"""

import itertools
import random
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from functools import cache
from typing import Any

import pytest

from aibi.core.engine import build
from aibi.core.engine.data import Release, present
from aibi.core.engine.resolve import naming_columns
from aibi.core.schema.descriptors import ColumnDescriptor, Descriptor
from aibi.core.schema.release import check_release
from aibi.core.store import derive, gate
from aibi.core.store.tables import TypedTable

ROWS = 3
BOTH = ("a", "b")
KEYS: Mapping[str | None, tuple[tuple[str, ...], ...]] = {
    None: (("a", "kind"), ("b", "kind"), ("a", "b", "kind")),
    "few": (("a", "kind", "d"), ("a", "b", "kind", "d"), ("a", "b", "kind")),
    "chain": (("a", "kind", "d"), ("a", "b", "kind", "d")),
    "sum": (("b", "kind", "d"), ("a", "b", "kind")),
    "span": (("a", "kind", "d"), ("a", "b", "kind")),
}
PLOTS = (None, "open", "bound a", "bound b", "linked", "keyless")
BEDS = (None, "open", "bound a", "bound b")
ALONE = (None, "open", "bound")
LOSSES = ("linked", "keyless")
"""The parents whose ``a`` any number of rows can differ in, and the descriptors don't prove it of
that column alone."""


@dataclass(frozen=True)
class Links:
    derived: str | None
    key: tuple[str, ...]
    plots: str | None
    beds: str | None
    sites: str | None
    areas: str | None
    one: bool = False
    limit: str | None = None
    """The column that the coverage of the relationship to ``plots`` filters."""
    mark: bool = False

    @property
    def outright(self) -> set[str]:
        found = {"a"} if self.mark or self.sites else set[str]()
        found |= {"b"} if self.areas else set[str]()
        return found | ({*BOTH} if self.plots or self.beds else set[str]())

    @property
    def filtered(self) -> bool:
        """Whether a record filter is in it, which only categories take."""
        states = {self.plots, self.beds, self.sites, self.areas}
        return self.limit is not None or not states.isdisjoint({"bound", "bound a", "bound b"})

    @property
    def inputs(self) -> dict[str, tuple[str, ...]]:
        return {
            None: {},
            "few": {"d": ("a",)},
            "chain": {"e": ("a",), "d": ("e",)},
            "sum": {"d": BOTH},
            "span": {"d": BOTH},
        }[self.derived]


def shapes() -> list[Links]:
    found: list[Links] = []
    for derived, keys in KEYS.items():
        for key, plots, beds, sites, areas in itertools.product(keys, PLOTS, BEDS, ALONE, ALONE):
            given = (derived, key, plots, beds, sites, areas)
            found += [Links(*given), Links(*given, mark=True)]
            if plots is not None:
                found += [Links(*given, one=True), Links(*given, limit="a")]
                found.append(Links(*given, limit="b"))
    return [shape for shape in found if not (shape.derived in ("sum", "span") and shape.filtered)]


DOMAIN = len(shapes())
DRAWN = 400


# --- The release ----------------------------------------------------------------------------------


def _values(shape: Links) -> tuple[str, Sequence[Any]]:
    """The datatype of ``a`` and ``b``, and their values, the first of which every list has."""
    if shape.derived == "sum":
        return "integer", range(ROWS)
    if shape.derived == "span":
        return "date", [date(2024, 1, 1) + timedelta(days=n) for n in range(ROWS)]
    return "category", [f"v{n}" for n in range(ROWS)]


@cache
def _column(id: str, datatype: str, marked: bool = False) -> Descriptor:
    more: dict[str, Any] = {"identifier": True} if marked else {}
    return build.column(id, datatype, **more)


@cache
def _table(id: str, key: tuple[str, ...] | None) -> Descriptor:
    return build.table(id, key)


@cache
def _link(
    child: str, columns: tuple[str, ...], parent: str, into: tuple[str, ...], one: bool = False
) -> Descriptor:
    role = f"to_{parent}"
    return build.relationship(child, list(columns), parent, list(into), role=role, one_to_one=one)


@cache
def _coverage(relationship: str, column: str | None, value: str) -> Descriptor:
    limits = None if column is None else {column: [value]}
    return build.coverage(relationship, "all", record_filter=limits)


@cache
def _derived(id: str, derived: str, input: str) -> Descriptor:
    if derived in ("few", "chain"):
        known = {"op": "value_map", "input": input, "map": {"v0": "v0"}}
        return build.column(id, "category", derived=known)
    if derived == "sum":
        added = {"op": "arith", "operator": "+", "args": ["a", "b"]}
        return build.column(id, "number", derived=added)
    span = {"op": "date_diff", "from": "a", "to": "b", "units": "d"}
    return build.column(id, "time_offset", units="d", derived=span)


def descriptors(shape: Links) -> list[Descriptor]:
    datatype, values = _values(shape)
    first = str(values[0])
    found = [
        build.dataset(),
        _table("crops", shape.key),
        _column("crops.a", datatype, shape.mark),
        _column("crops.b", datatype),
        _column("crops.kind", "category"),
        *(
            _derived(f"crops.{name}", shape.derived or "", read[0])
            for name, read in shape.inputs.items()
        ),
    ]
    rooted = False
    for parent, state in (("plots", shape.plots), ("beds", shape.beds)):
        if state is None:
            continue
        found += [
            _table(parent, None if state == "keyless" else BOTH),
            *(_column(f"{parent}.{name}", datatype) for name in BOTH),
            _link("crops", BOTH, parent, BOTH, shape.one and parent == "plots"),
        ]
        if state == "keyless":
            found += [
                _table("tags", ("tag",)),
                _column("tags.tag", "string"),
                _column("tags.a", datatype),
                _link("tags", ("a",), parent, ("a",)),
            ]
        elif state != "open":
            held = "b" if state == "bound b" else "a"
            limit = None if state == "linked" else held
            rooted = True
            found += [
                _link(parent, (held,), "roots", ("root",)),
                _coverage(f"rel:{parent}.to_roots", limit, first),
            ]
    if shape.plots is not None:
        found.append(_coverage("rel:crops.to_plots", shape.limit, first))
    for parent, own, state in (("sites", "a", shape.sites), ("areas", "b", shape.areas)):
        if state is None:
            continue
        found += [
            _table(parent, ("id",)),
            _column(f"{parent}.id", datatype),
            _link("crops", (own,), parent, ("id",)),
        ]
        if state == "bound":
            rooted = True
            found += [
                _link(parent, ("id",), "roots", ("root",)),
                _coverage(f"rel:{parent}.to_roots", "id", first),
            ]
    if rooted:
        found += [_table("roots", ("root",)), _column("roots.root", datatype)]
    return found


# --- The gate, asked ------------------------------------------------------------------------------


def _typed(id: str, columns: Sequence[str], rows: Sequence[Sequence[Any]]) -> TypedTable:
    cells = {c: tuple(present(row[i]) for row in rows) for i, c in enumerate(columns)}
    return TypedTable(id, tuple(columns), cells, len(rows), {})


WAYS = tuple(itertools.product(("stays", "differs"), ("stays", "differs", "opposed")))
"""How ``a`` and ``b`` go from row to row; ``opposed`` keeps their sum where both do."""


class Asked:
    def __init__(self, shape: Links) -> None:
        self.shape = shape
        self.descriptors = descriptors(shape)
        self.fields = {
            c.id.split(".")[1]: c.fields
            for c in self.descriptors
            if isinstance(c, ColumnDescriptor) and c.id.startswith("crops.")
        }
        self.found: dict[frozenset[str], bool] = {}

    def takes(self, agreeing: frozenset[str]) -> bool:
        """Whether some ``ROWS`` crops that agree in these columns pass."""
        if agreeing not in self.found:
            self.found[agreeing] = any(self._passes(agreeing, *way) for way in WAYS)
        return self.found[agreeing]

    def _passes(self, agreeing: frozenset[str], a: str, b: str) -> bool:
        ways = {"a": a, "b": b}
        if any(ways.get(name, "stays") != "stays" for name in agreeing):
            return False
        values = _values(self.shape)[1]

        def of(way: str, n: int) -> Any:
            return values[{"stays": 0, "differs": n, "opposed": ROWS - 1 - n}[way]]

        pairs = [(of(a, n), of(b, n)) for n in range(ROWS)]
        kinds = ["k0" if "kind" in agreeing else f"k{n}" for n in range(ROWS)]
        crops = [(*pair, kind) for pair, kind in zip(pairs, kinds, strict=True)]
        cells = dict(_typed("crops", (*BOTH, "kind"), crops).cells)
        for name in self.shape.inputs:
            cells[name] = tuple(derive.compute(self.fields[name], cells, self.fields))
            if name in agreeing and len({*cells[name]}) > 1:
                return False
        given = {"crops": TypedTable("crops", tuple(cells), cells, ROWS, {})}
        every = [(value,) for value in values]
        given["roots"] = _typed("roots", ("root",), every)
        given["tags"] = _typed("tags", ("tag", "a"), [])
        for parent in ("plots", "beds"):
            given[parent] = _typed(parent, BOTH, list(dict.fromkeys(pairs)))
        for parent, column in (("sites", 0), ("areas", 1)):
            rows = [(value,) for value in dict.fromkeys(pair[column] for pair in pairs)]
            given[parent] = _typed(parent, ("id",), rows)
        told = {d.id for d in self.descriptors}
        named = {id: table for id, table in given.items() if id in told}
        return gate.check(self.descriptors, named, mode="import").refusals == ()


def _tied(columns: set[str], inputs: Mapping[str, Sequence[str]]) -> set[str]:
    """With whatever a derivation ties them to, either way."""
    found = set(columns)
    for _ in range(3):
        for column, read in inputs.items():
            if found & {column, *read}:
                found.update({column, *read})
    return found


def outcomes(drawn: Sequence[Links]) -> Counter[str]:
    """Each shape's columns by what the rule and the oracle say of them, asserted to agree."""
    seen: Counter[str] = Counter()
    for shape in drawn:
        asked = Asked(shape)
        assert check_release(asked.descriptors) == [], shape
        rule = naming_columns(build.release(asked.descriptors, {}, check=False), "crops")
        assert shape.outright <= rule, shape
        if not asked.takes(frozenset()):
            seen["table bounded"] += 1
            continue
        columns = [*BOTH, "kind", *shape.inputs]
        named = _tied(shape.outright, shape.inputs)
        others = [c for c in columns if c not in named]
        groups = [
            frozenset(group)
            for size in range(len(others) + 1)
            for group in itertools.combinations(others, size)
        ]
        held = [group for group in groups if asked.takes(group)]
        must = {c for c in columns if any(not asked.takes(group | {c}) for group in held)}
        assert must <= rule, (shape, must - rule)
        apart = {*shape.key} if (must - named) & {*shape.key} else set[str]()
        lost = rule - _tied(named | must | apart, shape.inputs)
        shared = sum(1 for one in (shape.plots, shape.beds, shape.sites, shape.areas) if one) > 1
        if shape.plots in LOSSES:
            seen["lost to an unproved parent"] += len(lost)
        elif {*shape.key} & {*shape.inputs}:
            seen["lost to a derived column"] += len(lost)
        else:
            assert not lost, (shape, lost)
        if "kind" in must:
            seen["bound"] += 1
        if "kind" not in rule and shape.outright & {*shape.key}:
            seen["spared, the columns shared" if shared else "spared"] += 1
    return seen


def test_a_key_beside_foreign_keys_is_bound_where_the_gate_says_that_it_tells_rows_apart() -> None:
    known = Links(None, ("a", "kind"), None, "bound a", "open", None)
    seen = outcomes([known, *random.Random(84).sample(shapes(), DRAWN)])
    print(DOMAIN, seen)
    assert min(seen[name] for name in ("bound", "spared, the columns shared")) > 30, seen


@pytest.mark.parametrize(
    ("beds", "key", "spared"),
    [
        ("open", ("a", "kind"), True),
        ("open", ("a", "b", "kind"), True),
        ("bound b", ("a", "kind"), True),
        ("bound b", ("b", "kind"), False),
        ("bound a", ("a", "kind"), False),
        ("bound a", ("a", "b", "kind"), True),
    ],
)
def test_a_foreign_key_that_shares_a_column_can_vary(
    beds: str, key: tuple[str, ...], spared: bool
) -> None:
    """``a`` is held by the relationships to ``beds`` and to ``sites``, which is open: a key's
    category is answered where the gate takes any number of rows of one, whoever shares."""
    shape = Links(None, key, None, beds, "open", None)
    release = build.release(descriptors(shape), {}, check=False)
    assert ("kind" not in naming_columns(release, "crops")) is spared
    assert Asked(shape).takes(frozenset({"kind"})) is spared


# --- Further shapes, asked of the same gate -------------------------------------------------------


@dataclass(frozen=True)
class Further:
    """Relationships in the order that their parents' rows are made, each a child table, its
    columns, a parent, its columns and the columns that its coverage filters to ``v0``."""

    tables: Mapping[str, tuple[str, ...]]
    """Each parent table's columns, which are its key."""
    links: tuple[tuple[str, tuple[str, ...], str, tuple[str, ...], tuple[str, ...]], ...]
    spared: Mapping[str, bool]
    """Whether ``kind`` is spared, for the key of ``kind`` and each of ``a`` and ``b``."""
    lost: bool = False
    """Whether the gate takes many of a kind and the rule doesn't spare it (D484's losses)."""


UP = (("crops", ("a",), "plots", ("id",), ()), ("plots", ("id",), "farms", ("id",), ()))
ALIKE = {"plots": ("id",), "farms": ("id",), "roots": ("id",)}
TURNED = ("crops", BOTH, "plots", ("b", "a"), ())
FURTHER = {
    "free two links up": Further(ALIKE, UP, {"a": False}, lost=True),
    "bound two links up": Further(
        ALIKE, (*UP, ("farms", ("id",), "roots", ("id",), ("id",))), {"a": False}
    ),
    "a filter of neither": Further(
        {"plots": BOTH}, (("crops", BOTH, "plots", BOTH, ()),), {"a": True, "b": True}
    ),
    "a filter of both": Further(
        {"plots": BOTH}, (("crops", BOTH, "plots", BOTH, BOTH),), {"a": False, "b": False}
    ),
    "a filter of both, turned": Further(
        {"plots": BOTH}, (("crops", BOTH, "plots", BOTH, ("b", "a")),), {"a": False, "b": False}
    ),
    "crossed names": Further({"plots": BOTH}, (TURNED,), {"a": True, "b": True}),
    "crossed names, the parent's b bound": Further(
        {"plots": BOTH, "roots": ("id",)},
        (TURNED, ("plots", ("b",), "roots", ("id",), ("b",))),
        {"a": False, "b": True},
    ),
    "crossed names, the parent's a bound": Further(
        {"plots": BOTH, "roots": ("id",)},
        (TURNED, ("plots", ("a",), "roots", ("id",), ("a",))),
        {"a": True, "b": False},
    ),
}


def further(shape: Further, key: tuple[str, ...]) -> list[Descriptor]:
    found = [build.dataset(), _table("crops", key)]
    found += [_column(f"crops.{name}", "category") for name in (*BOTH, "kind")]
    used = {parent for _, _, parent, _, _ in shape.links}
    for id, columns in shape.tables.items():
        if id in used:
            found.append(_table(id, columns))
            found += [_column(f"{id}.{name}", "category") for name in columns]
    for child, own, parent, into, limits in shape.links:
        found.append(_link(child, own, parent, into))
        held = {name: ["v0"] for name in limits} or None
        found.append(build.coverage(f"rel:{child}.to_{parent}", "all", record_filter=held))
    return found


def takes_many_of_a_kind(shape: Further, key: tuple[str, ...], differs: str) -> bool:
    """Whether the gate takes ``ROWS`` crops of one kind that differ in one column, with the rows
    of every parent that they need."""
    cells = {name: [f"v{n if name == differs else 0}" for n in range(ROWS)] for name in BOTH}
    given = {"crops": {**cells, "kind": ["k0"] * ROWS}}
    for child, own, parent, into, _ in shape.links:
        rows = dict.fromkeys(zip(*(given[child][name] for name in own), strict=True))
        given[parent] = {name: [row[i] for row in rows] for i, name in enumerate(into)}
    tables = {
        id: _typed(id, tuple(held), list(zip(*held.values(), strict=True)))
        for id, held in given.items()
    }
    return gate.check(further(shape, key), tables, mode="import").refusals == ()


@pytest.mark.parametrize("name", FURTHER)
def test_what_binds_a_parent_further_up_in_two_columns_or_under_another_name(name: str) -> None:
    shape = FURTHER[name]
    for column, spared in shape.spared.items():
        key = (column, "kind")
        found = further(shape, key)
        assert check_release(found) == []
        rule = naming_columns(build.release(found, {}, check=False), "crops")
        assert ("kind" not in rule) is spared, key
        assert takes_many_of_a_kind(shape, key, column) is (spared or shape.lost), key


# --- The work -------------------------------------------------------------------------------------


def _reads(monkeypatch: pytest.MonkeyPatch, links: int, columns: int) -> Counter[str]:
    """How often one call asks for each table's relationships, where ``links`` relationships of
    ``columns`` columns each lead from ``crops`` to one parent and as many to another."""
    into = tuple(f"p{n}" for n in range(columns))
    own = [
        (parent, link, tuple(f"{parent}{link}c{n}" for n in range(columns)))
        for parent in ("plots", "beds")
        for link in range(links)
    ]
    found = [build.dataset(), _table("crops", ("kind", *own[0][2]))]
    found += [
        _column(f"crops.{name}", "category") for name in ("kind", *(c for o in own for c in o[2]))
    ]
    for parent in ("plots", "beds"):
        found.append(_table(parent, into))
        found += [_column(f"{parent}.{name}", "category") for name in into]
    found += [
        build.relationship("crops", list(names), parent, list(into), role=f"{parent}_{link}")
        for parent, link, names in own
    ]
    release = build.release(found, {}, check=False)
    asked: Counter[str] = Counter()
    real = Release.joining

    def counted(self: Release, table: str) -> Any:
        asked[table] += 1
        return real(self, table)

    with monkeypatch.context() as patched:
        patched.setattr(Release, "joining", counted)
        assert "kind" not in naming_columns(release, "crops")
    return asked


def test_a_parent_is_read_once_however_many_relationships_and_columns_lead_to_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    once = _reads(monkeypatch, 1, 1)
    assert once["plots"] == once["beds"] > 0
    assert _reads(monkeypatch, 6, 1) == once
    assert _reads(monkeypatch, 1, 6) == once
    assert _reads(monkeypatch, 5, 4) == once
