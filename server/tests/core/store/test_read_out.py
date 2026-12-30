"""The columns whose values an edit lets the analyses read out, or keeps them from (SPEC D485).

``DisclosureChange.read_out`` is held to ``run_analysis``, which ``read_out.py`` asks for each
column of a published release under a smallest count, 2 or 3: ``on`` is what is answered after the
edit and was refused before it, ``off`` the other way about, and nothing else is named. The
releases are those of ``test_naming_links``, a table with a key beside foreign keys that share its
columns; the edits (``edits``) every kind of edit that moves a column, one draft of two edits
among them, each taken as it is and undone, so that a mark, a key, a relationship, its coverage
and its filter are all both made and taken away. ``test_what_a_form_needs`` adds what those
releases don't hold: scope columns, a lookup after a step, longer lines of steps than a clause or
a path may have, an ordered category and a time offset below more steps than one. The default run
draws some pairs of each kind; ``tests/core/domain`` takes every edit of every release with at most
one parent.

Mutants: §5.4's identifier columns read in place of what names a unit; the sides swapped; the
edited descriptor's table alone; the parents of one side answered for the other; the marks left
out; a table that no unit reaches read; a category under a bounded step read.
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
from tests.core.engine.read_out import ORDER, line, publish, read_out
from tests.core.engine.test_naming_links import Links, descriptors, shapes

from aibi.core.catalog.service import Catalog
from aibi.core.engine import build
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.release import check_release
from aibi.core.store.changes import disclosure_between
from aibi.core.store.store import Store

DRAWN = 3
KS = (2, 3)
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
        self.known: dict[str, set[str]] = {}

    def close(self) -> None:
        self.workers.stop()
        self.store.close()

    def of(self, given: Sequence[Descriptor]) -> set[str]:
        written = repr([(found.id, found.fields.model_dump(exclude_unset=True)) for found in given])
        if written not in self.known:
            n = len(self.known)
            publish(self.store, f"d{n}", given)
            floor = KS[n % len(KS)]
            catalog = Catalog(self.store, workers=self.workers, registry=None, floor=floor)
            self.known[written] = read_out(catalog, f"d{n}", given)
        return self.known[written]


@pytest.fixture
def asked(tmp_path: Path) -> Iterator[Asked]:
    asking = Asked(tmp_path)
    try:
        yield asking
    finally:
        asking.close()


def outcomes(asked: Asked, pairs: Sequence[tuple[str, Sequence[Descriptor], Sequence[Descriptor]]]):
    """What each pair moved, by the kind of its edit, the field asserted to be what the analyses
    answer."""
    seen: Counter[tuple[str, str]] = Counter()
    for name, before, after in pairs:
        was, now = asked.of(before), asked.of(after)
        told = disclosure_between(before, after).read_out
        shown = [found.fields for found in before], [found.fields for found in after]
        assert told.on == sorted(now - was), (name, shown)
        assert told.off == sorted(was - now), (name, shown)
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


LIST = build.column("crops.kind", "list<category>")
KEYLESS = build.table("crops")


def test_a_table_without_a_key_is_read_out_only_from_the_units_that_reach_it(asked: Asked) -> None:
    """Alone, no unit reaches it, whatever it holds; below a one-to-one step its list is read out
    and its category is not."""

    def changed(given: Sequence[Descriptor], *new: Descriptor) -> list[Descriptor]:
        by_id = {one.id: one for one in new}
        return [by_id.get(one.id, one) for one in given]

    alone = descriptors(Links(None, ("a", "kind"), None, None, None, None, mark=True))
    below = descriptors(Links(None, ("a", "kind"), "open", None, None, None, one=True))
    named: list[list[str]] = []
    for before, new in ((alone, [KEYLESS, LIST]), (below, [KEYLESS]), (below, [KEYLESS, LIST])):
        after = changed(before, *new)
        outcomes(asked, both("a key", before, after))
        named.append(disclosure_between(before, after).read_out.off)
    assert named == [["crops.b", "crops.kind"], ["crops.kind"], []]


def _put(given: Sequence[Descriptor], *new: Descriptor) -> list[Descriptor]:
    by_id = {one.id: one for one in new}
    return [by_id.get(one.id, one) for one in given]


Pair = tuple[Sequence[Descriptor], Sequence[Descriptor]]


def _needs() -> Iterator[tuple[str, Pair, list[str]]]:
    """Releases before and after an edit, and the columns that it lets be read out."""

    def keyed(table: int) -> Descriptor:
        return build.table(f"t{table}", ["k"])

    for name, after in ("a step after", "down"), ("a lookup after", "up"):
        scoped, _ = line(["down", after], 0)
        covered = _put(scoped, build.coverage("rel:t1.r0", "all"))
        yield f"{name} a scoped one, covered", (scoped, covered), ["t2.n", "t2.o"]
        # With a key the table is a unit, whose own columns are read as they are.
        yield (
            f"{name} a scoped one, keyed",
            (scoped, _put(scoped, keyed(2))),
            [
                "t2.n",
                "t2.o",
                "t2.s",
            ],
        )
    deep, _ = line(["down"] * 9)
    yield "nine down", (deep, _put(deep, keyed(1))), ["t2.s", "t8.l", "t9.n", "t9.o"]
    far, _ = line(["up"] * 17)
    yield "seventeen up", (far, _put(far, keyed(1))), ["t17.l", "t17.n", "t17.o", "t17.s"]
    two, _ = line(["down", "down"])
    plain = _put(two, build.column("t2.o", "category"), build.column("t2.n", "string"))
    ordered = _put(plain, build.column("t2.o", "category", permissible_values=ORDER))
    yield "an order", (plain, ordered), ["t2.o"]
    offset = _put(plain, build.column("t2.n", "time_offset", units="d"))
    yield "a time offset", (plain, offset), ["t2.n"]


NEEDS = [pytest.param(pair, named, id=name) for name, pair, named in _needs()]


@pytest.mark.parametrize(("pair", "named"), NEEDS)
def test_what_a_form_needs(asked: Asked, pair: Pair, named: list[str]) -> None:
    before, after = pair
    assert not check_release(before)
    assert not check_release(after)
    outcomes(asked, both("a form", before, after))
    assert disclosure_between(before, after).read_out.on == named


def test_an_edit_of_any_kind_names_each_column_that_an_analysis_reads_out_on_one_side_alone(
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
        assert min(seen[name, "shows"], seen[name, "keeps"]) > 0, (name, seen)


def _some(draw: random.Random, pool: Sequence[Any], moved: bool) -> Sequence[Any]:
    """Some pairs of one kind that name a column, or that name none."""
    order = draw.sample(pool, len(pool))
    told = (pair for pair in order if _moves(disclosure_between(*pair[1:]).read_out) == moved)
    return [*itertools.islice(told, DRAWN if moved else 2)]


def _moves(found: Any) -> bool:
    return bool(found.on or found.off)
