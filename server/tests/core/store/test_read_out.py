"""The columns that an edit lets be read again, or keeps from it, for what their values tell (SPEC
D485), and that no edit uncovers a column without a word.

``disclosure`` is held to ``run_analysis``, which ``engine/read_out.py`` asks for each column of a
published release under a smallest count of 2, 3 or 5. **What is named:** ``on`` has each column
that is refused before the edit for what its values tell (D484, or an identifier where row ids are
not allowed) and is not after it, ``off`` the other way about, and nothing else is in either; a
column that a side does not reach by any form is not held, and those are counted. **No silence:**
where a column is answered after the edit and was not before, for any reason, some list names
something.

The releases are those of ``test_naming_links``, a table with a key beside foreign keys that share
its columns; the edits (``edits``) every kind of edit that moves a column, one draft of two edits
among them, each taken as it is and undone, so that a mark, a key, a relationship, its coverage
and its filter are all both made and taken away. The default run draws some pairs of each kind;
``tests/core/domain`` takes every edit of every release with at most one parent. ``OTHERWISE`` has
edits that uncover a column for another reason, which ``counting`` tells by the descriptor that
changed: scope columns with a step or a lookup after them, more steps than a clause or a path may
have, an order, a datatype, more categories than are listed, values that are not permitted.

Mutants: §5.4's identifier columns named in place of what names a unit, or beside it where row ids
are allowed; not named where they are not, or by the other side's setting; the sides swapped, or
one of them empty; a column of one side alone named; a text's named, a coverage table's, or no
list's, number's or time offset's; ``counting`` without a coverage, a column or a table.
"""

import itertools
import random
from collections import Counter
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
from tests.core.catalog.test_disclosure_fields import Kept
from tests.core.catalog.world import ticking_clock
from tests.core.engine.read_out import ORDER, Answers, answers, line, publish
from tests.core.engine.test_naming_links import Links, descriptors, shapes

from aibi.core.analyses.distribution import SUMMARISED
from aibi.core.catalog.service import Catalog
from aibi.core.engine import build
from aibi.core.engine.resolve import READ_OUT
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.release import check_release
from aibi.core.store.changes import disclosure_between
from aibi.core.store.store import Store

DRAWN = 3
KS = (2, 3, 5)
READ = (*SUMMARISED, "list<category>")
Edit = tuple[str, list[Descriptor]]


def edits(given: Sequence[Descriptor]) -> Iterator[Edit]:
    """Each edit, by its kind, where the release that it makes is valid."""
    for name, made in _edits(given):
        if not check_release(made):
            yield name, made


def _edits(given: Sequence[Descriptor]) -> Iterator[Edit]:
    def among(at: int, *new: Descriptor) -> list[Descriptor]:
        return [*given[:at], *new, *given[at + 1 :]]

    for at, found in enumerate(given):
        fields: dict[str, Any] = found.fields.model_dump(exclude_unset=True)
        cardinality = fields.get("cardinality")
        changed: list[tuple[str, dict[str, Any]]] = []
        if found.kind == "column":
            changed.append(("a mark", {"identifier": not fields.get("identifier")}))
            if found.id == "crops.kind":
                changed += [("a datatype", {"datatype": name}) for name in ("string", "boolean")]
                syntax = {"format": "delimited", "delimiter": ";"}
                items = {"datatype": "list<category>", "list_syntax": syntax}
                # No key holds a list (the gate takes its cells for none), so this draft edits two.
                key = build.table("crops", ["a"])
                yield (
                    "a list and a key",
                    [
                        key if one.id == "crops" else one
                        for one in among(at, build.descriptor("column", found.id, items))
                    ],
                )
        elif found.kind == "dataset":
            changed.append(
                ("row ids", {"disclosure": {"min_cell_count": 2, "allow_row_ids": False}})
            )
        elif found.kind == "table":
            changed.append(("a key", {"primary_key": None}))
            changed.append(("a withheld table", {"withhold_under_k": True}))
            if found.id == "crops":
                keys = [["a"], ["a", "b"], ["a", "kind"], ["a", "b", "kind"]]
                changed += [
                    ("a key", {"primary_key": k}) for k in keys if k != fields["primary_key"]
                ]
        elif found.kind == "relationship":
            other = "many-to-one" if cardinality == "one-to-one" else "one-to-one"
            changed.append(("a cardinality", {"cardinality": other}))
            covered = "cov:" + found.id.removeprefix("rel:")
            yield "a relationship", [one for one in among(at) if one.id != covered]
        elif found.kind == "coverage":
            yield "a coverage", among(at)
            if fields.get("record_filter"):
                changed.append(("a record filter", {"record_filter": None}))
        for name, new in changed:
            left = {key: value for key, value in {**fields, **new}.items() if value is not None}
            yield name, among(at, build.descriptor(found.kind, found.id, left))


TOLD_OTHERWISE = ("a datatype", "a withheld table")
"""The kinds that move no column's values into or out of what names units: ``counting`` tells the
one, and ``withheld`` the other."""
KINDS = (
    "a mark",
    "a datatype",
    "a list and a key",
    "a key",
    "a withheld table",
    "a relationship",
    "a cardinality",
    "a coverage",
    "a record filter",
    "row ids",
)


class Asked:
    """What the analyses answer of a release, each asked once under each smallest count."""

    def __init__(self, root: Path) -> None:
        self.store = Store(root / "data", clock=ticking_clock())
        self.workers = Kept()
        self.known: dict[str, Answers] = {}

    def close(self) -> None:
        self.workers.stop()
        self.store.close()

    def of(self, given: Sequence[Descriptor]) -> Answers:
        written = repr([(found.id, found.fields.model_dump(exclude_unset=True)) for found in given])
        if written not in self.known:
            n = len(self.known)
            publish(self.store, f"d{n}", given)
            floor = KS[n % len(KS)]
            catalog = Catalog(self.store, workers=self.workers, registry=None, floor=floor)
            self.known[written] = answers(catalog, f"d{n}", given)
        return self.known[written]


@pytest.fixture
def asked(tmp_path: Path) -> Iterator[Asked]:
    asking = Asked(tmp_path)
    try:
        yield asking
    finally:
        asking.close()


def readable(given: Sequence[Descriptor]) -> set[str]:
    """The columns of a datatype that the analyses read values out of, but a coverage table's."""
    asks = {one.id for one in given if one.kind == "table" and one.fields.role == "coverage"}
    return {
        one.id
        for one in given
        if one.kind == "column" and one.fields.datatype in READ and one.id.split(".")[0] not in asks
    }


def outcomes(asked: Asked, pairs: Sequence[tuple[str, Sequence[Descriptor], Sequence[Descriptor]]]):
    """What each pair moved, by the kind of its edit, both claims asserted."""
    seen: Counter[tuple[str, str]] = Counter()
    for name, before, after in pairs:
        was, now = asked.of(before), asked.of(after)
        found = disclosure_between(before, after)
        told = found.read_out
        shown = name, [one.fields for one in before], [one.fields for one in after]
        assert {*told.on, *told.off} <= readable(before) & readable(after), shown
        for column in readable(before) & readable(after):
            if any(column not in side.withheld | side.bounded | side.read for side in (was, now)):
                seen[name, "not reached"] += 1
                continue
            seen[name, "held"] += 1
            kept, keeps = column in was.withheld, column in now.withheld
            assert (column in told.on) == (kept and not keeps), (column, shown)
            assert (column in told.off) == (keeps and not kept), (column, shown)
        lists = found.withheld, found.identifiers, found.memberships, told
        named = [*found.counting, *(one for each in lists for one in (*each.on, *each.off))]
        if now.read - was.read:
            assert named, shown
            seen[name, "uncovers"] += 1
            seen[name, "otherwise"] += not told.on
        seen[name, "shows" if told.on else "keeps" if told.off else "same"] += 1
    return seen


def both(name: str, before: Sequence[Descriptor], after: Sequence[Descriptor]):
    return [(name, before, after), (name, after, before)]


def test_a_mark_on_one_column_of_a_key_names_the_others_that_can_be_read_again(
    asked: Asked,
) -> None:
    before = descriptors(Links(None, ("a", "kind"), None, None, None, None))
    after = descriptors(Links(None, ("a", "kind"), None, None, None, None, mark=True))
    assert outcomes(asked, both("a mark", before, after))["a mark", "shows"] == 1
    told = disclosure_between(before, after)
    assert told.read_out.on == ["crops.kind"]
    assert not {*told.identifiers.off, *told.memberships.off, *told.counting}


def _put(given: Sequence[Descriptor], *new: Descriptor) -> list[Descriptor]:
    by_id = {one.id: one for one in new}
    return [by_id.get(one.id, one) for one in given]


Pair = tuple[Sequence[Descriptor], Sequence[Descriptor]]


def _otherwise() -> Iterator[tuple[str, Pair, list[str], list[str]]]:
    """Releases before and after an edit, the columns that are read after it alone, and what
    ``counting`` has."""

    def keyed(table: int) -> Descriptor:
        return build.table(f"t{table}", ["k"])

    def codes(column: str, listed: int, *, items: bool = False) -> Descriptor:
        values = {"values": [{"value": f"v{n}"} for n in range(listed)]}
        if items:
            syntax = {"format": "delimited", "delimiter": ";"}
            return build.column(
                column, "list<category>", list_syntax=syntax, permissible_values=values
            )
        return build.column(column, "category", permissible_values=values)

    for name, after in ("a step after", "down"), ("a lookup after", "up"):
        scoped, _ = line(["down", after], 0)
        covered = _put(scoped, build.coverage("rel:t1.r0", "all"))
        rows = ["t2.n", "t2.o"]
        yield f"{name} a scoped one, covered", (scoped, covered), rows, ["cov:t1.r0"]
        # With a key the table is a unit, whose own columns are read as they are.
        yield (
            f"{name} a scoped one, keyed",
            (scoped, _put(scoped, keyed(2))),
            [*rows, "t2.s"],
            ["t2"],
        )
    deep, _ = line(["down"] * 9)
    yield "nine down", (deep, _put(deep, keyed(1))), ["t2.s", "t8.l", "t9.n", "t9.o"], ["t1"]
    far, _ = line(["up"] * 17)
    ends = ["t17.l", "t17.n", "t17.o", "t17.s"]
    yield "seventeen up", (far, _put(far, keyed(1))), ends, ["t1"]
    two, _ = line(["down", "down"])
    plain = _put(two, build.column("t2.o", "category"), build.column("t2.n", "string"))
    ordered = _put(plain, build.column("t2.o", "category", permissible_values=ORDER))
    yield "an order", (plain, ordered), ["t2.o"], ["t2.o"]
    offset = _put(plain, build.column("t2.n", "time_offset", units="d"))
    yield "a time offset", (plain, offset), ["t2.n"], ["t2.n"]
    one, _ = line(["down"])
    many = [*_put(one, codes("t1.s", 200)), build.coverage("rel:t1.r0", "all")]
    few = _put(many, build.coverage("rel:t1.r0", "all", record_filter={"s": ["v0", "v1"]}))
    yield "200 codes, two on record", (many, few), ["t1.s"], ["cov:t1.r0"]
    itself = _put(one, codes("t0.s", 151)), _put(one, codes("t0.s", 2))
    yield "151 codes cut to two", itself, ["t0.s"], ["t0.s"]
    # What is not listed takes a row, so that the last of 150 has none.
    itself = _put(one, codes("t0.s", 150)), _put(one, codes("t0.s", 149))
    yield "150 codes cut to 149", itself, ["t0.s"], ["t0.s"]
    items = (_put(one, codes("t0.l", listed, items=True)) for listed in (151, 2))
    yield "a list of 151 cut to two", (next(items), next(items)), ["t0.l"], ["t0.l"]
    scoped, _ = line(["down"], 0)
    [covers] = [one for one in scoped if one.kind == "coverage"]
    parents = covers.fields.parents
    assert parents is not None
    assert not isinstance(parents, str)
    listed = parents.model_dump(exclude_unset=True)
    other = build.column("t1.s", "category", permissible_values={"values": [{"value": "v1"}]})
    apart = _put(scoped, other, build.coverage("rel:t1.r0", listed, record_filter={"s": ["v0"]}))
    yield (
        "a record filter of no permitted value",
        (apart, _put(apart, codes("t1.s", 2))),
        ["t1.n"],
        ["t1.s"],
    )


OTHERWISE = [pytest.param(*rest, id=name) for name, *rest in _otherwise()]


@pytest.mark.parametrize(("pair", "read", "counting"), OTHERWISE)
def test_a_column_uncovered_for_another_reason_is_told_by_what_changed(
    asked: Asked, pair: Pair, read: list[str], counting: list[str]
) -> None:
    before, after = pair
    assert not check_release(before)
    assert not check_release(after)
    assert outcomes(asked, both("otherwise", before, after))["otherwise", "otherwise"] == 1
    assert sorted(asked.of(after).read - asked.of(before).read) == read
    found = disclosure_between(before, after)
    assert (found.read_out.on, found.read_out.off, found.counting) == ([], [], counting)


def test_a_mark_names_the_column_of_every_datatype_that_is_read_and_none_of_a_coverage_table(
    asked: Asked,
) -> None:
    assert {*READ} == READ_OUT
    # The coverage table's own scope column is of its key, and named on both sides.
    joined, _ = line(["down"], 0)
    joined.append(build.column("asked.c", "category"))
    before = _put(
        joined, build.column("t0.o", "time_offset", units="d"), build.column("t0.p", "boolean")
    )
    marks = [
        one
        if one.kind != "column"
        else build.descriptor(
            "column", one.id, {**one.fields.model_dump(exclude_unset=True), "identifier": True}
        )
        for one in before
        if one.id.split(".")[0] in ("t0", "asked")
    ]
    after = _put(before, *marks)
    assert not check_release(after)
    outcomes(asked, both("marks", before, after))
    assert disclosure_between(before, after).read_out.off == [
        *("t0.l", "t0.n", "t0.o", "t0.p", "t0.s"),
    ]


def test_values_declared_of_a_column_that_is_answered_already_are_told_by_its_descriptor(
    asked: Asked,
) -> None:
    """It is answered before with one row of other values, and after by value."""
    before, _ = line(["down"])
    after = _put(before, build.column("t0.s", "category", permissible_values=ORDER))
    outcomes(asked, both("values", before, after))
    assert "t0.s" in asked.of(before).read & asked.of(after).read
    found = disclosure_between(before, after)
    assert (found.read_out.on, found.read_out.off, found.counting) == ([], [], ["t0.s"])


def test_a_column_that_one_side_lacks_is_counted_and_not_named(asked: Asked) -> None:
    """The edit adds or takes away the column that the key names units by, and the other one."""
    given = descriptors(Links(None, ("a", "kind"), None, None, None, None))
    less = [one for one in _put(given, build.table("crops", ["a"])) if one.id != "crops.kind"]
    for before, after in ((given, less), (less, given)):
        outcomes(asked, [("a column", before, after)])
        found = disclosure_between(before, after)
        assert "crops.kind" not in {*found.read_out.on, *found.read_out.off}
        assert found.counting == ["crops", "crops.kind"]


def test_an_edit_of_any_kind_names_each_column_that_is_withheld_on_one_side_alone(
    asked: Asked,
) -> None:
    draw = random.Random(485)
    drawn = draw.sample(shapes(), 40)
    pools: dict[str, list[tuple[str, list[Descriptor], list[Descriptor]]]] = {}
    for shape in drawn:
        before = descriptors(shape)
        for name, after in edits(before):
            pools.setdefault(name, []).append((name, before, after))
    assert pools.keys() == {*KINDS}
    pairs = [
        pair
        for name in KINDS
        for moved in (True, False)
        for one in _some(draw, pools[name], moved)
        for pair in both(*one)
    ]
    seen = outcomes(asked, pairs)
    print(seen)
    for name in KINDS:
        named = seen[name, "shows"], seen[name, "keeps"]
        assert (max(named) == 0) if name in TOLD_OTHERWISE else (min(named) > 0), (name, seen)


def _some(draw: random.Random, pool: Sequence[Any], moved: bool) -> Sequence[Any]:
    """Some pairs of one kind that name a column, or that name none."""
    order = draw.sample(pool, len(pool))
    told = (pair for pair in order if _moves(disclosure_between(*pair[1:]).read_out) == moved)
    return [*itertools.islice(told, DRAWN if moved else 2)]


def _moves(found: Any) -> bool:
    return bool(found.on or found.off)
