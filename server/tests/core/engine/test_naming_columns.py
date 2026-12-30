"""Which columns' values tell units apart (``resolve.naming_columns``, SPEC §8.4, D484), held to the
gate itself.

**The oracle** reads no predicate of the rule and no list of kinds of identifier. For a table's
column *c* and a set *F* of its other columns that nobody marked as identifiers, it gives the gate
``ROWS`` rows (more than the greatest *k* the tests of §8.4 use) that agree in *F* and differ in all
else that they can, and then ``ROWS`` that agree in *c* too. Where the gate takes the first and
refuses the second, a cohort that says something of *F* alone leaves rows that *c* tells apart, so
*c* **must** be bound. With *F* empty that is a column unique by itself.

What the oracle shares with the rule: what is an identifier outright (marked, or on either side of a
relationship), read here from the shape and not from the descriptors; and, for what may be bound,
that a unique set is bound whole and that a derivation ties its columns both ways (D484 states
both as losses). So the rule is held from both sides: every column that must be bound is, and every
column that is bound is an identifier outright, or in a set the oracle finds such a column in, or
tied to one by a derivation. ``LOSS`` names where the rule is stricter.

**The domain**: a table ``crops`` with a foreign key ``tree``, a category, an integer, a boolean and
derived columns: every key of up to three of its columns or of a derived one; no parent table, or
one that is open, bounded by a record filter, keyed by a derived column, keyed by a foreign key of
its own, or open beside a second, bounded parent over the same column; one-to-one or not; a record
filter on nothing, the category or the foreign key; a mark on nothing, the category or the integer;
no derivation, or a value map of the category, of the foreign key, of one value of it, of such a
map, onto one value or of another map, a formula of one column or of two, or a ``date_diff``;
and a relationship into it or not. ``DOMAIN`` is its size; the default run draws ``DRAWN`` of it,
and ``-m domain`` runs it whole (``tests/core/domain``).
``test_naming_links`` has the foreign keys of several columns and those that share one.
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
from aibi.core.engine.data import Cell, Release, present
from aibi.core.engine.resolve import identifying, naming_columns
from aibi.core.schema.descriptors import ColumnDescriptor, Descriptor, derived_inputs
from aibi.core.schema.release import check_release
from aibi.core.store import derive, gate
from aibi.core.store.tables import TypedTable

ROWS = 6
DRAWN = 900
VALUES = [f"v{n}" for n in range(ROWS)]
OWN = ("tree", "kind", "day", "flag")
KEYS: tuple[tuple[str, ...] | None, ...] = (
    None,
    *(key for size in (1, 2, 3) for key in itertools.combinations(OWN, size)),
    ("d",),
    ("tree", "d"),
    ("kind", "d"),
    ("day", "d"),
    ("tree", "kind", "d"),
)
PARENTS = ("open", "bounded", "derived", "linked", "two")
LOSS = frozenset({"derived", "linked"})
"""Parents that can hold any number of rows and that the rule does not prove so: keyed by a derived
column, or by a foreign key of their own. A key that holds a column derived from an identifier
outright is another loss: a value map's values may be few."""
LINKS: tuple[tuple[str, bool, str | None] | None, ...] = (
    None,
    *itertools.product(PARENTS, (False, True), (None, "kind", "tree")),
)
MARKS = (None, "kind", "day")
DERIVED = (None, "kind", "tree", "twice", "sum", "span", "chain", "same", "few", "deep")
DOMAIN = len(KEYS) * len(LINKS) * len(MARKS) * len(DERIVED) * 2

_MAP = {value: f"m{value}" for value in VALUES}
_MAPPED = {f"m{value}": f"c{value}" for value in VALUES}


@dataclass(frozen=True)
class Shape:
    key: tuple[str, ...] | None
    link: tuple[str, bool, str | None] | None
    """The parent's kind, whether the relationship is one-to-one, and what its filter names."""
    mark: str | None
    derived: str | None
    incoming: bool

    @property
    def into(self) -> tuple[str, ...]:
        """The parent columns of the relationship into ``crops``: its key, or two where none."""
        return () if not self.incoming else self.key or ("kind", "day")

    @property
    def unique(self) -> list[tuple[str, ...]]:
        found = [self.key or (), self.into]
        if self.link is not None and self.link[1]:
            found.append(("tree",))
        return [one for one in found if one]

    @property
    def outright(self) -> set[str]:
        linked = {"tree"} if self.link is not None else set[str]()
        return linked | {*self.into} | ({self.mark} if self.mark else set[str]())


def shapes() -> list[Shape]:
    return [
        Shape(*parts) for parts in itertools.product(KEYS, LINKS, MARKS, DERIVED, (False, True))
    ]


def _derivations(shape: Shape) -> dict[str, tuple[str, Any]]:
    """Each derived column's datatype and derivation, in the order they are computed."""
    if shape.derived in ("kind", "tree"):
        return {"d": ("category", {"op": "value_map", "input": shape.derived, "map": _MAP})}
    if shape.derived == "few":
        # Of any other tree it is UNKNOWN, which the gate refuses where it checks the column.
        return {"d": ("category", {"op": "value_map", "input": "tree", "map": {"v0": "one"}})}
    if shape.derived == "deep":
        return {
            "e": ("category", {"op": "value_map", "input": "tree", "map": {"v0": "one"}}),
            "d": ("category", {"op": "value_map", "input": "e", "map": {"one": "two"}}),
        }
    if shape.derived == "same":
        every = dict.fromkeys(VALUES, "one")
        return {"d": ("category", {"op": "value_map", "input": "kind", "map": every})}
    if shape.derived == "chain":
        return {
            "e": ("category", {"op": "value_map", "input": "kind", "map": _MAP}),
            "d": ("category", {"op": "value_map", "input": "e", "map": _MAPPED}),
        }
    if shape.derived == "twice":
        return {"d": ("number", {"op": "arith", "operator": "*", "args": ["day", 2]})}
    if shape.derived == "sum":
        return {"d": ("number", {"op": "arith", "operator": "+", "args": ["day", "no"]})}
    if shape.derived == "span":
        between = {"op": "date_diff", "from": "start", "to": "end", "units": "d"}
        return {"d": ("number", between)}
    return {}


@cache
def _column(id: str, datatype: str, marked: bool, derived: str) -> Descriptor:
    more: dict[str, Any] = {"identifier": True} if marked else {}
    if derived:
        more["derived"] = dict(_derivations(Shape(None, None, None, derived, False)))[
            id.split(".")[1]
        ][1]
    return build.column(id, datatype, **more)


@cache
def _table(id: str, key: tuple[str, ...] | None) -> Descriptor:
    return build.table(id, key)


@cache
def _relationship(
    child: str, columns: tuple[str, ...], parent: str, into: tuple[str, ...], one: bool
) -> Descriptor:
    role = f"to_{parent}"
    return build.relationship(child, list(columns), parent, list(into), role=role, one_to_one=one)


@cache
def _coverage(relationship: str, filtered: tuple[tuple[str, tuple[str, ...]], ...]) -> Descriptor:
    return build.coverage(relationship, "all", record_filter=dict(filtered) or None)


def _datatypes(shape: Shape) -> dict[str, str]:
    found = {"tree": "category", "kind": "category", "day": "integer", "flag": "boolean"}
    if shape.derived == "sum":
        found["no"] = "integer"
    if shape.derived == "span":
        found.update(start="date", end="date")
    return found


def _parents(shape: Shape) -> tuple[list[Descriptor], dict[str, tuple[tuple[str, ...], Any]]]:
    """The other tables' descriptors, and their columns and rows, as many as the gate takes."""
    if shape.link is None:
        return [], {}
    kind, one_to_one, filtered = shape.link
    limits = () if filtered is None else ((filtered, ("v0",)),)
    ident = "code" if kind == "derived" else "tree_id"
    found = [
        _table("trees", (ident,)),
        _column("trees.tree_id", "category", False, ""),
        _relationship("crops", ("tree",), "trees", (ident,), one_to_one),
        _coverage("rel:crops.to_trees", limits),
    ]
    values = VALUES[:1] if kind == "bounded" else VALUES
    rows: dict[str, tuple[tuple[str, ...], Any]] = {"trees": (("tree_id",), [(v,) for v in values])}
    if kind == "derived":
        mapped = {"op": "value_map", "input": "tree_id", "map": {v: v for v in VALUES}}
        found.append(build.column("trees.code", "category", derived=mapped))
        rows["trees"] = (("tree_id", "code"), [(v, v) for v in VALUES])
    if kind in ("bounded", "linked"):
        found += [
            _table("roots", ("root",)),
            _column("roots.root", "category", False, ""),
            _relationship("trees", ("tree_id",), "roots", ("root",), False),
            _coverage("rel:trees.to_roots", (("tree_id", ("v0",)),) if kind == "bounded" else ()),
        ]
        rows["roots"] = (("root",), [(v,) for v in VALUES])
    if kind == "two":
        found += [
            _table("plots", ("plot",)),
            _column("plots.plot", "category", False, ""),
            _relationship("crops", ("tree",), "plots", ("plot",), False),
            _table("roots", ("root",)),
            _column("roots.root", "category", False, ""),
            _relationship("plots", ("plot",), "roots", ("root",), False),
            _coverage("rel:plots.to_roots", (("plot", ("v0",)),)),
        ]
        rows["plots"] = (("plot",), [("v0",)])
        rows["roots"] = (("root",), [(v,) for v in VALUES])
    return found, rows


def descriptors(shape: Shape) -> list[Descriptor]:
    found = [
        build.dataset(),
        _table("crops", shape.key),
        *(_column(f"crops.{c}", t, c == shape.mark, "") for c, t in _datatypes(shape).items()),
        *(
            _column(f"crops.{c}", t, False, shape.derived or "")
            for c, (t, _) in _derivations(shape).items()
        ),
        *_parents(shape)[0],
    ]
    if shape.into:
        datatypes = {**_datatypes(shape), **{c: t for c, (t, _) in _derivations(shape).items()}}
        found += [
            _table("notes", ("note",)),
            _column("notes.note", "string", False, ""),
            *(_column(f"notes.its_{c}", datatypes[c], False, "") for c in shape.into),
            _relationship(
                "notes", tuple(f"its_{c}" for c in shape.into), "crops", shape.into, False
            ),
        ]
    return found


# --- The gate, asked ------------------------------------------------------------------------------


def _typed(id: str, columns: Sequence[str], rows: Sequence[Sequence[Any]]) -> TypedTable:
    cells = {c: tuple(present(row[i]) for row in rows) for i, c in enumerate(columns)}
    return TypedTable(id, tuple(columns), cells, len(rows), {})


def _day(index: int) -> date:
    return date(2024, 1, 1) + timedelta(days=index)


class Asked:
    """What the gate takes of one shape's release."""

    def __init__(self, shape: Shape) -> None:
        self.shape = shape
        self.descriptors = descriptors(shape)
        self.derivations = _derivations(shape)
        self.inputs = {
            c.id.split(".")[1]: [name for _, name in derived_inputs(c.fields.derived)]
            for c in self.descriptors
            if isinstance(c, ColumnDescriptor)
            and c.id.startswith("crops.")
            and c.fields.derived is not None
        }
        self.fields = {
            c.id.split(".")[1]: c.fields
            for c in self.descriptors
            if isinstance(c, ColumnDescriptor) and c.id.startswith("crops.")
        }
        self.parents = {
            name: _typed(name, columns, rows)
            for name, (columns, rows) in _parents(shape)[1].items()
        }
        if shape.into:
            self.parents["notes"] = _typed("notes", ["note", *(f"its_{c}" for c in shape.into)], [])
        self.found: dict[frozenset[str], bool] = {}

    def takes(self, agreeing: frozenset[str]) -> bool:
        """Whether ``ROWS`` crops that agree in these columns pass."""
        fixed = self._settled(agreeing)
        if fixed not in self.found:
            self.found[fixed] = self._passes(fixed)
        return self.found[fixed]

    def _settled(self, agreeing: frozenset[str]) -> frozenset[str]:
        """With what they fix: the one input of a map that is one to one, both ways, and the
        second input of a sum or a span by the first."""
        fixed = set(agreeing)
        for _ in range(3):
            for column, read in self.inputs.items():
                parts = [column, *read]
                if self.shape.derived != "same" and sum(p in fixed for p in parts) >= len(read):
                    fixed.update(parts)
        return frozenset(fixed)

    def _passes(self, fixed: frozenset[str]) -> bool:
        limited = self.shape.link[2] if self.shape.link is not None else None
        trees = self.parents["trees"].rows if "trees" in self.parents else ROWS
        if "plots" in self.parents:
            trees = 1
        checked = {c for unique in self.shape.unique for c in unique}
        few = self.shape.derived in ("few", "deep") and "d" in checked
        rows: list[dict[str, Any]] = []
        for index in range(ROWS):
            row: dict[str, Any] = {
                "tree": VALUES[0 if few or "tree" in fixed or limited == "tree" else index % trees],
                "kind": VALUES[0 if "kind" in fixed or limited == "kind" else index],
                "day": 0 if "day" in fixed else index,
                "flag": "flag" not in fixed and index % 2 == 0,
            }
            if self.shape.derived == "sum":
                # A sum that is fixed while neither part is: one goes down as the other goes up.
                row["no"] = 0 if "no" in fixed else -index if "d" in fixed else index
            if self.shape.derived == "span":
                later = (
                    0
                    if "end" in fixed
                    else index
                    if {"d", "start"} - fixed == {"start"}
                    else 2 * index
                )
                row["start"] = _day(0 if "start" in fixed else index)
                row["end"] = _day(later)
            rows.append(row)
        stored = _datatypes(self.shape)
        cells: dict[str, tuple[Cell, ...]] = {
            c: tuple(present(row[c]) for row in rows) for c in stored
        }
        for column in self.derivations:
            [found] = [d for d in self.descriptors if d.id == f"crops.{column}"]
            assert isinstance(found, ColumnDescriptor)
            assert found.fields.derived is not None
            cells[column] = tuple(derive.compute(found.fields, cells, self.fields))
        table = TypedTable("crops", tuple(cells), cells, ROWS, {})
        given: Mapping[str, gate.Cells] = {**self.parents, "crops": table}
        return gate.check(self.descriptors, given, mode="import").refusals == ()


def tells_apart(asked: Asked) -> set[str]:
    """The columns of ``crops`` that the gate says tell rows apart within some group that names
    no identifier outright (module docstring)."""
    columns = [*_datatypes(asked.shape), *asked.derivations]
    named = _tied(asked.shape.outright, asked.inputs)
    others = [c for c in columns if c not in named]
    groups = [
        frozenset(group)
        for size in range(len(others) + 1)
        for group in itertools.combinations(others, size)
    ]
    held = [group for group in groups if asked.takes(group)]
    return {c for c in columns if any(not asked.takes(group | {c}) for group in held)}


def _tied(columns: set[str], inputs: Mapping[str, Sequence[str]]) -> set[str]:
    """With whatever a derivation ties them to, either way."""
    found = set(columns)
    for _ in range(4):
        for column, read in inputs.items():
            if found & {column, *read}:
                found.update({column, *read})
    return found


def outcomes(drawn: Sequence[Shape]) -> Counter[str]:
    """Each shape's columns by what the rule and the oracle say of them, asserted to agree."""
    seen: Counter[str] = Counter()
    for shape in drawn:
        found = descriptors_or_none(shape)
        if found is None:
            seen["no release"] += 1
            continue
        release: Release = build.release(found, {}, check=False)
        rule = naming_columns(release, "crops")
        asked = Asked(shape)
        must = tells_apart(asked)
        assert must <= rule, (shape, must - rule)
        assert shape.outright <= rule, (shape, shape.outright - rule)
        if not asked.takes(frozenset()):
            seen["table bounded"] += 1
            continue
        outright = _tied(shape.outright, asked.inputs)
        found_in = [unique for unique in shape.unique if (must - outright) & {*unique}]
        may = _tied(outright | must | {c for unique in found_in for c in unique}, asked.inputs)
        columns = {*_datatypes(shape), *asked.derivations}
        if shape.link is not None and shape.link[0] in LOSS:
            seen["lost to an unproved parent"] += len(rule - may)
        elif any({*unique} & outright & {*asked.derivations} for unique in shape.unique):
            seen["lost to a derived identifier"] += len(rule - may)
        else:
            assert rule <= may, (shape, rule - may)
        seen["must"] += len(must)
        seen["answered"] += len(columns - rule)
        for column in columns:
            described = release.column("crops", column)
            assert described is not None
            if identifying(release, described) and column not in rule:
                seen["spared in a key"] += 1
            if column in must and not identifying(release, described):
                seen["unmarked and unique"] += 1
    return seen


def descriptors_or_none(shape: Shape) -> list[Descriptor] | None:
    if shape.key is not None and "d" in shape.key and shape.derived is None:
        return None
    found = descriptors(shape)
    return None if check_release(found) else found


def test_a_column_is_bound_where_the_gate_says_that_it_tells_rows_apart() -> None:
    drawn = random.Random(84).sample(shapes(), DRAWN)
    known = [
        Shape(("tree", "kind", "d"), ("open", False, None), None, derived, False)
        for derived in ("few", "deep")
    ]
    seen = outcomes([*known, *drawn])
    print(DOMAIN, seen)
    assert min(seen[name] for name in ("must", "answered", "spared in a key")) > 50, seen
    assert seen["unmarked and unique"] > 20, seen
    assert seen["lost to an unproved parent"] > 5, seen


@pytest.mark.parametrize("key", [("side", "kind"), ("side", "plot", "kind")])
def test_a_key_that_holds_a_part_of_a_foreign_key_is_not_spared(key: tuple[str, ...]) -> None:
    """The parent's rows are any number by ``plot`` alone, so a key of ``side``, a boolean, and
    ``kind`` leaves two rows of a kind, and one that holds the whole foreign key any number."""
    told = "plot" not in key
    found = [
        build.dataset(),
        _table("plots", ("side", "plot")),
        build.column("plots.side", "boolean"),
        build.column("plots.plot", "string"),
        _table("crops", key),
        build.column("crops.side", "boolean"),
        build.column("crops.plot", "string"),
        build.column("crops.kind", "category"),
        _relationship("crops", ("side", "plot"), "plots", ("side", "plot"), False),
        _coverage("rel:crops.to_plots", ()),
    ]
    assert check_release(found) == []
    release = build.release(found, {}, check=False)
    linked = {"side", "plot"}
    assert naming_columns(release, "crops") == (linked | {"kind"} if told else linked)
    plots = [(n % 2 == 0, str(n)) for n in range(ROWS)]
    given = {
        "plots": _typed("plots", ("side", "plot"), plots),
        "crops": _typed("crops", ("side", "plot", "kind"), [(*plot, "k") for plot in plots]),
    }
    assert (gate.check(found, given, mode="import").refusals == ()) is not told


def test_a_foreign_key_that_a_map_gives_is_not_one_that_varies() -> None:
    """In a key of ``tree`` and ``kind`` with ``tree`` a map of one mark, all of one kind are one
    row."""
    mapped = {"op": "value_map", "input": "mark", "map": {"a": "v0"}}
    found = [
        build.dataset(),
        _table("trees", ("tree_id",)),
        build.column("trees.tree_id", "category"),
        _table("crops", ("tree", "kind")),
        build.column("crops.mark", "category"),
        build.column("crops.tree", "category", derived=mapped),
        build.column("crops.kind", "category"),
        _relationship("crops", ("tree",), "trees", ("tree_id",), False),
        _coverage("rel:crops.to_trees", ()),
    ]
    assert check_release(found) == []
    release = build.release(found, {}, check=False)
    assert naming_columns(release, "crops") == {"mark", "tree", "kind"}
    trees = _typed("trees", ("tree_id",), [(v,) for v in VALUES])
    for size in (1, 2):
        crops = _typed("crops", ("mark", "tree", "kind"), [("a", "v0", "k")] * size)
        taken = gate.check(found, {"trees": trees, "crops": crops}, mode="import").refusals == ()
        assert taken is (size == 1)
