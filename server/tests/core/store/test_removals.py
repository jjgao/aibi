"""What the server says that the removal of a whole descriptor lets be shown (SPEC D487), held to
what the tools show of the draft before the removal and after it, under a smallest count of 2 to 5.

The page's confirmation says what ``edits_preview`` gives, each list by its sentence (D468, D485).
Here a session is opened on a release, the preview of each removal is asked for, the removal is
made, and **the oracle** asks the tools of the draft, before beside after, by what they serve alone:

- ``read_out``: ``run_analysis`` of each column (``read_out.answers``). ``on`` has each that is
  refused before for what its values tell and is not after, ``off`` the other way about.
- ``memberships``: ``run_analysis`` of the units of each relationship's parent over the categories
  of a column of the child that is in no key. ``off`` has each relationship where that is refused
  before, for the rows that a unit reaches, and is answered after or has gone; ``on`` those that are
  refused after alone.
- ``identifiers``: ``describe_column`` of each column, which gives no distribution and says that it
  is an identifier. ``off`` has each of which that is so before alone, or that has gone; ``on``
  each of which it is so after alone.
- ``counting`` is the removed descriptor and nothing else, and no setting moves.

A side that answers a question with neither is not held, and is counted, before and after apart;
what goes from there to an answer that no list names is none in the domain (``UNNAMED``; what a
coverage's scope alone kept from being asked does so, outside it, which is D485's stated limit). No
release of the domain has a withheld table. ``disclosure_between``, which works the lists out,
chooses what the default run draws and is asked for nothing else, nor is any rule that it reads.

**The domain** (``removals``): the releases of ``test_naming_links`` that ``test_read_out_domain``
takes, each with a filter of ``kind`` on the coverage of ``sites``, a category of no key, a derived
column of the key's (marked or not) and an endpoint, and with row ids allowed or not. Each
relationship, coverage, derived column and endpoint is removed that nothing names; a relationship
with a coverage, from the draft without it, which is how a person gets there. The default run draws
one of each kind for each list that it can name something in, each under two of the counts;
``tests/core/domain`` takes all, each under one, by turns.

Mutants: the sides of each list swapped, or one of them empty; a list left empty; ``counting``
without the removed descriptor; a relationship or a derived column that has gone left out.
"""

import json
import random
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from tests.core.catalog.test_disclosure_fields import Kept
from tests.core.catalog.world import ADA, ticking_clock
from tests.core.engine.read_out import Answers, answers, line, publish
from tests.core.engine.test_naming_links import Links, descriptors, shapes
from tests.core.store.test_read_out import readable, without_row_ids

from aibi.core.catalog.service import Catalog
from aibi.core.catalog.tools import BY_NAME, call
from aibi.core.engine import build
from aibi.core.schema.curation import ChangeRequest
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.operator import DisclosureChange, EditsPreviewRequest
from aibi.core.schema.release import check_release
from aibi.core.store import sessions
from aibi.core.store.changes import disclosure_between, edits_preview
from aibi.core.store.store import Store

KS = (2, 3, 4, 5)
KINDS = ("relationship", "coverage", "column", "endpoint")
MADE, ENDS = "crops.made", "ep:cut"


@dataclass(frozen=True)
class Removal:
    """A release, and what is removed of it, by its kind. ``test_keys.py`` has another edit in its
    place, of the descriptor ``removed``."""

    given: tuple[Descriptor, ...]
    removed: str
    kind: str

    @property
    def edit(self) -> dict[str, Any]:
        return {"op": "remove_descriptor", "descriptor": self.removed}

    @property
    def after(self) -> list[Descriptor]:
        return [one for one in self.given if one.id != self.removed]


def plain(given: Sequence[Descriptor]) -> list[Descriptor]:
    """With a category of no key in each table but a coverage's."""
    tables = [one.id for one in given if one.kind == "table" and one.fields.role != "coverage"]
    return [*given, *(build.column(f"{one}.sort", "category") for one in tables)]


def full(shape: Links, *, marked: bool, row_ids: bool) -> tuple[Descriptor, ...]:
    """A release of the shape with the columns and the endpoint that the shapes have none of."""
    given = descriptors(shape)
    mark: dict[str, Any] = {"identifier": True} if marked else {}
    mapped = {"op": "value_map", "input": "kind", "map": {"v0": "v0"}}
    coding = {"event": ["v0"], "censored": ["v1"]}
    fields = {
        "table": "crops",
        "time_column": "days",
        "status_column": "sort",
        "event_coding": coding,
    }
    if shape.sites:
        given.append(build.coverage("rel:crops.to_sites", "all", record_filter={"kind": ["v0"]}))
    given = [
        *plain(given),
        build.column(MADE, "category", derived=mapped, **mark),
        build.column("crops.days", "time_offset", units="d"),
        build.descriptor("endpoint", ENDS, fields),
    ]
    return tuple(given if row_ids else without_row_ids(given))


def removals(shape: Links) -> Iterator[Removal]:
    for marked, row_ids in ((False, True), (True, True), (True, False)):
        given = full(shape, marked=marked, row_ids=row_ids)
        for at in given:
            derived = at.kind == "column" and at.fields.derived is not None
            if at.kind in ("dataset", "table") or (at.kind == "column" and not derived):
                continue
            covers = f"cov:{at.id.removeprefix('rel:')}" if at.kind == "relationship" else ""
            before = tuple(one for one in given if one.id != covers)
            # Of what moves no derived column, the mark of one is not asked twice.
            if (marked and at.id == ENDS) or (marked and row_ids and not derived):
                continue
            assert not check_release([one for one in before if one.id != at.id]), at.id
            yield Removal(before, at.id, at.kind)


@dataclass(frozen=True)
class Said:
    """What the tools say of a draft under one smallest count."""

    columns: Answers
    identifiers: frozenset[str]
    bounded: frozenset[str]
    """The relationships over which the memberships are refused, and answered."""
    spread: frozenset[str]


class Asking:
    """Releases, each with an open session, and what is said of its draft."""

    def __init__(self, root: Path) -> None:
        self.store = Store(root / "data", clock=ticking_clock())
        self.workers = Kept()
        self.names: dict[str, str] = {}
        self.known: dict[tuple[str, int], Said] = {}

    def close(self) -> None:
        self.workers.stop()
        self.store.close()

    def named(self, given: tuple[Descriptor, ...]) -> str:
        written = repr([(one.id, one.fields.model_dump(exclude_unset=True)) for one in given])
        if written not in self.names:
            self.names[written] = f"d{len(self.names)}"
            publish(self.store, self.names[written], given)
        return self.names[written]

    def before(self, name: str, given: tuple[Descriptor, ...], k: int) -> Said:
        if (name, k) not in self.known:
            self.known[name, k] = self.said(f"{name}@draft", given, k)
        return self.known[name, k]

    def said(self, dataset: str, given: Sequence[Descriptor], k: int) -> Said:
        catalog = Catalog(self.store, workers=self.workers, registry=None, floor=k)
        columns = [one.id for one in given if one.kind == "column"]
        links = [one for one in given if one.kind == "relationship"]
        spread = {one.id: _spread(catalog, dataset, one.fields) for one in links}
        return Said(
            answers(catalog, dataset, given),
            frozenset(one for one in columns if _identifier(catalog, dataset, one)),
            frozenset(at for at, found in spread.items() if found == "refused"),
            frozenset(at for at, found in spread.items() if found == "answered"),
        )

    def removed(
        self, asked: Removal, ks: Sequence[int]
    ) -> tuple[DisclosureChange, list[tuple[Said, Said]]]:
        """What the preview says of a removal, and what the tools say before it and after it."""
        name = self.named(asked.given)
        edits = [asked.edit]
        opened = sessions.open_session(self.store, name, ADA)
        body = EditsPreviewRequest.model_validate({"draft": opened.draft, "edits": edits})
        told = edits_preview(self.store, name, opened.draft, body.edits, ADA).disclosure
        was = [self.before(name, asked.given, k) for k in ks]
        change = ChangeRequest.model_validate({"edits": edits})
        draft = sessions.change(self.store, name, opened.handle, opened.draft, change, ADA)
        after = self.store.descriptors(draft)
        now = [self.said(f"{name}@draft", after, k) for k in ks]
        sessions.discard(self.store, name, opened.handle, draft, ADA)
        return told, [*zip(was, now, strict=True)]


def _asks(catalog: Catalog, tool: str, body: dict[str, Any]) -> Any:
    return call(catalog, BY_NAME[tool], json.dumps(body).encode())


def _identifier(catalog: Catalog, dataset: str, column: str) -> bool:
    """Whether the catalogue gives no distribution of a column since it is an identifier."""
    name, _, release = dataset.partition("@")
    found = _asks(
        catalog, "describe_column", {"dataset": name, "release": release, "column": column}
    )
    assert not isinstance(found, list), found
    return '"reason":"identifier"' in found.model_dump_json()


def _spread(catalog: Catalog, dataset: str, link: Any) -> str | None:
    """What is said of the parent's units over the categories of the child's rows."""
    step = {"rel": f"rel:{link.child_table}.{link.role}", "dir": "down"}
    asked = {"column": f"{link.child_table}.sort", "via": [step], "each": "category"}
    view = {
        "analysis": "summary.distribution",
        "cohorts": ["every"],
        "params": {"columns": [asked]},
    }
    document = {
        "aibi": "1",
        "dataset": dataset,
        "unit": link.parent_table,
        "cohorts": {"every": {"all": []}},
        "views": [view],
    }
    found = _asks(catalog, "run_analysis", {"document": document})
    if not isinstance(found, list):
        return "answered"
    path = "/views/0/params/columns/0/each"
    refused = ("WITHHELD_UNDER_K", path) in {(str(one.code), one.path) for one in found}
    return "refused" if refused else None


def outcomes(
    asking: Asking, pairs: Sequence[Removal], ks: Sequence[int] = KS
) -> Counter[tuple[str, str]]:
    """What each removal moved, by its kind, each list held."""
    seen: Counter[tuple[str, str]] = Counter()
    for asked in pairs:
        told, sides = asking.removed(asked, ks)
        kind, after = asked.kind, asked.after
        shown = asked.removed, [(one.id, one.fields) for one in asked.given]
        assert told.counting == [asked.removed], shown
        assert (told.withheld.on, told.withheld.off) == ([], [])
        assert told.min_cell_count.before == told.min_cell_count.after
        assert told.allow_row_ids.before == told.allow_row_ids.after
        stay = {one.id for one in after}
        both = readable(asked.given) & readable(after)
        assert {*told.read_out.on, *told.read_out.off} <= both, shown
        for was, now in sides:
            assert {*told.identifiers.off} == was.identifiers - now.identifiers, shown
            assert {*told.identifiers.on} == now.identifiers - was.identifiers, shown
            for column in both:
                said = [
                    one.columns.withheld | one.columns.bounded | one.columns.read
                    for one in (was, now)
                ]
                # What the tools said nothing of and answer after, by no list's word.
                unsaid = column not in said[0] and column in now.columns.read
                unnamed = unsaid and column not in told.read_out.on
                seen[kind, UNNAMED] += unnamed
                seen[kind, ELSEWHERE] += unnamed and column.split(".")[0] != asked.removed
                if any(column not in one for one in said):
                    seen[kind, "column not reached before"] += column not in said[0]
                    seen[kind, "column not reached after"] += column not in said[1]
                    continue
                kept, keeps = column in was.columns.withheld, column in now.columns.withheld
                assert (column in told.read_out.on) == (kept and not keeps), (column, shown)
                assert (column in told.read_out.off) == (keeps and not kept), (column, shown)
                seen[kind, "column held"] += 1
            for link in {one.id for one in asked.given if one.kind == "relationship"}:
                reached = [link in one.bounded | one.spread for one in (was, now)]
                unsaid = not reached[0] and link in now.spread
                seen[kind, UNNAMED] += unsaid and link not in told.memberships.off
                if not reached[0] or (link in stay and not reached[1]):
                    seen[kind, "link not reached before"] += not reached[0]
                    seen[kind, "link not reached after"] += not reached[1]
                    continue
                off = link in was.bounded and link not in now.bounded
                assert (link in told.memberships.off) == off, (link, shown)
                on = link in now.bounded and link not in was.bounded
                assert (link in told.memberships.on) == on, (link, shown)
                seen[kind, "link held"] += 1
            fresh = (now.columns.read - was.columns.read) & both
            seen[kind, "uncovers"] += bool(fresh)
            seen[kind, "uncovers, told by what was removed alone"] += bool(
                fresh - {*told.read_out.on} and not told.memberships.off
            )
        for name in ("read_out", "identifiers", "memberships"):
            moved = getattr(told, name)
            seen[kind, f"{name}.on"] += bool(moved.on)
            seen[kind, f"{name}.off"] += bool(moved.off)
        tables = {column.split(".")[0] for column in told.read_out.on}
        child = asked.removed.removeprefix("rel:").split(".")[0]
        seen[kind, "another table"] += kind == "relationship" and bool(tables - {child})
    return seen


@pytest.fixture
def asking(tmp_path: Path) -> Iterator[Asking]:
    made = Asking(tmp_path)
    try:
        yield made
    finally:
        made.close()


def domain() -> list[Removal]:
    """Every removal of every release of a stored key and at most one parent of each sort."""
    return [
        removal
        for shape in shapes()
        if (shape.derived, shape.beds, shape.areas, shape.mark) == (None, None, None, False)
        and shape.key != ("b", "kind")
        and None in (shape.plots, shape.sites)
        for removal in removals(shape)
    ]


UNNAMED = "answered after, not reached before, and in no list"
ELSEWHERE = f"{UNNAMED}, of another table than the one that is edited"


def none_unnamed(seen: Counter[tuple[str, str]]) -> bool:
    return not any(seen[kind, UNNAMED] for kind in KINDS)


MAY_SHOW: dict[str, tuple[str, ...]] = {
    "relationship": ("identifiers.off", "read_out.on", "memberships.off"),
    "coverage": ("read_out.on", "memberships.off"),
    "column": ("identifiers.off", "read_out.on"),
    "endpoint": (),
}
"""The lists in which a removal of each kind names, by hand, what may be shown after."""


def lists_of(asked: Removal) -> set[str]:
    """Which lists a removal names something in, for the draw alone."""
    told = disclosure_between(asked.given, asked.after)
    found = {name for name in MAY_SHOW["relationship"] if _named(told, name)}
    child = asked.removed.removeprefix("rel:").split(".")[0]
    others = {column.split(".")[0] for column in told.read_out.on} - {child}
    return found | ({"another table"} if others else set[str]()) or {"nothing"}


def _named(told: DisclosureChange, name: str) -> list[str]:
    member, side = name.split(".")
    return getattr(getattr(told, member), side)


def test_a_removal_names_all_that_the_tools_show_after_it_and_refuse_before(
    asking: Asking,
) -> None:
    draw, every = random.Random(487), domain()
    pairs: list[Removal] = []
    may = {name for names in MAY_SHOW.values() for name in names}
    assert {(one.kind, name) for one in every for name in lists_of(one) & may} == {
        (kind, name) for kind, names in MAY_SHOW.items() for name in names
    }
    for kind in KINDS:
        more = ("another table",) if kind == "relationship" else ()
        for name in (*MAY_SHOW[kind], *more, "nothing"):
            pool = [one for one in every if one.kind == kind and name in lists_of(one)]
            assert pool, (kind, name)
            pairs.append(draw.choice(pool))
    seen = outcomes(asking, pairs[::2], KS[::2]) + outcomes(asking, pairs[1::2], KS[1::2])
    for kind, names in MAY_SHOW.items():
        assert all(seen[kind, name] for name in names), (kind, seen)
    assert seen["relationship", "another table"]
    assert none_unnamed(seen)


def test_a_coverage_s_removal_names_the_columns_that_it_alone_makes_identifiers(
    asking: Asking,
) -> None:
    """Of a coverage table, and beside it a column that only its scope kept from being asked, which
    is told by the coverage's own id."""
    scoped, _ = line(["down", "down"], 0)
    scoped = [one for one in scoped if one.id != "asked"]
    scoped.append(build.table("asked", role="coverage"))
    asked = Removal(tuple(plain(scoped)), "cov:t1.r0", "coverage")
    seen = outcomes(asking, [asked])
    told, _ = asking.removed(asked, ())
    assert (told.identifiers.off, told.read_out.on, told.memberships.off) == (["asked.p"], [], [])
    assert seen["coverage", "column not reached before"]
    assert seen["coverage", UNNAMED], "D485's stated limit: the coverage's own id alone tells it"
