"""What a draft changes of disclosure (SPEC D468, D463, D466), held to what the catalogue serves.

The states are the settings a session can move of what is served: ``min_cell_count`` unset, 2 and 5
with ``allow_row_ids`` where it can be off, ``withhold_under_k`` on each table, a column's declared
``identifier``, a key, a relationship, and one datatype, which is no setting: every other field is
changed by the catalogue's ``test_disclosure_fields.py``. Every state is published, and what the
catalogue serves of it is read with no floor and with one of 3: the count it applies, the tables
served without a number of rows (each has more rows than any count here hides), the columns whose
distribution is none as ``identifier``, and whether the listing of members is unavailable for
``allow_row_ids``. ``disclosure`` is read from the listing of each draft on the way, and for every
pair of states from the function itself. The oracle reads the tools' answers and the edits, never
what the function reads.

Mutants: the count left out; the tables taken under a floor; ``on`` and ``off`` swapped; the
identifiers read by the declared field alone; the sides swapped; ``disclosure`` on every page; the
draft's withdrawal read outside the lock.
"""

import itertools
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from tests.core.catalog.world import ticking_clock
from tests.core.store.desk import (
    ADA,
    REGISTRY,
    Desk,
    Json,
    Opens,
    accept,
    desks,
    imported_by_a_file,
    remove,
    reopened,
    set_,
)

from aibi.core.catalog.service import Catalog
from aibi.core.schema.catalog import DescribeColumn, DescribeDataset
from aibi.core.schema.operator import DisclosureChange
from aibi.core.store import changes, sessions
from aibi.core.store.changes import disclosure_between
from aibi.core.store.sources import TextSource
from aibi.core.store.store import Store, StoreRefused

Library = Any
TABLES = ("books", "loans", "members")
FLOORS = (None, 3)
ROWS = 6


@dataclass(frozen=True)
class State:
    """The settings of one release, as the edits make them."""

    k: int | None = None
    rows: bool = True
    withheld: frozenset[str] = frozenset()
    declared: bool = False
    """``members.name`` is declared an identifier."""
    keyed: bool = True
    """The loans' key, ``loan_id``, is declared."""
    related: bool = True
    """The loans' relationship to the books is declared: their ``book_id``."""
    text: bool = False
    """``books.genre`` is text, and no category."""

    def counted(self) -> dict[str, Any]:
        """By hand: what the edits of this state write, by descriptor, but the settings and the
        words."""
        return {"loans": self.keyed, "rel:loans.book": self.related, "books.genre": self.text}

    @property
    def identifiers(self) -> set[str]:
        """By hand: the library's keys and relationships, and what this state moves of them."""
        found = {"members.member_id", "loans.member_id", "books.book_id"}
        found |= {"members.name"} if self.declared else set()
        found |= {"loans.loan_id"} if self.keyed else set()
        return found | ({"loans.book_id"} if self.related else set())

    @property
    def read_out(self) -> set[str]:
        """By hand: the numbers, the list and the category, where some table that is the unit gives
        them. A member's loans are of any number of books' genres, two steps away (D383)."""
        units = {"members", "books", *(["loans"] if self.keyed else [])} - self.withheld
        found: set[str] = set()
        if units & {"members", "loans"} or (self.related and units):
            found |= {"members.age", "members.age_months", "members.interests"}
            found |= {"loans.days", "loans.overdue"} | (set() if self.keyed else {"loans.loan_id"})
        if not self.text and ("books" in units or (self.related and "loans" in units)):
            found.add("books.genre")
        return found


SETTINGS = [(None, True), *itertools.product((2, 5), (True, False))]
FLAGS = [frozenset(some) for n in range(4) for some in itertools.combinations(TABLES, n)]
STATES = [State(k, rows, flags) for (k, rows), flags in itertools.product(SETTINGS, FLAGS)]
STATES += [
    State(k, True, flags, *others)
    for k, flags in ((None, FLAGS[0]), (5, frozenset({"loans"})))
    for others in itertools.product((False, True), repeat=4)
]
STATES = list(dict.fromkeys(STATES))


def edits(was: State, now: State, relationship: Json) -> list[Json]:
    found: list[Json] = []
    if (was.k, was.rows) != (now.k, now.rows):
        value = {"min_cell_count": now.k, "allow_row_ids": now.rows}
        found.append(moving("dataset", "/fields/disclosure", None if now.k is None else value))
    found += [
        moving(table, "/fields/withhold_under_k", True if table in now.withheld else None)
        for table in sorted(was.withheld ^ now.withheld)
    ]
    if was.declared != now.declared:
        found.append(set_("members.name", "/fields/identifier", now.declared))
    if was.keyed != now.keyed:
        found.append(moving("loans", "/fields/primary_key", ["loan_id"] if now.keyed else None))
    if was.related != now.related:
        put = {"op": "put", "descriptor": relationship}
        found.append(put if now.related else remove("rel:loans.book"))
    if was.text != now.text:
        found.append(set_("books.genre", "/fields/datatype", "string" if now.text else "category"))
    return found


def moving(descriptor: str, pointer: str, value: Any) -> Json:
    return remove(descriptor, pointer) if value is None else set_(descriptor, pointer, value)


@dataclass(frozen=True)
class Served:
    """What the catalogue serves of a release under one floor, as its tools answer."""

    k: int | None
    hidden: frozenset[str]
    """The tables served without their number of rows."""
    identifiers: frozenset[str]
    """The columns without a distribution since they are identifiers."""
    told: frozenset[str]
    """The columns of the tables that are not hidden."""
    row_ids: bool


def served(store: Store, floor: int | None) -> Served:
    catalog = Catalog(store, registry=REGISTRY, floor=floor)
    dataset = catalog.describe_dataset(DescribeDataset(dataset="lib"))
    hidden = frozenset(table.id for table in dataset.tables if table.rows.count is None)
    told = [
        column.id for table in dataset.tables if table.id not in hidden for column in table.columns
    ]
    [listing] = [a for a in dataset.applicable_analyses if a.analysis == "summary.members"]
    return Served(
        dataset.disclosure.min_cell_count,
        hidden,
        frozenset(column for column in told if reason(catalog, column) == "identifier"),
        frozenset(told),
        "allow_row_ids" not in listing.missing,
    )


def reason(catalog: Catalog, column: str) -> str | None:
    asked = DescribeColumn(dataset="lib", column=column)
    distribution = catalog.describe_column(asked).statistics.distribution
    return distribution.reason if distribution.kind == "none" else None


@dataclass(frozen=True)
class Release:
    state: State
    manifest: str
    served: dict[int | None, Served]
    listed: DisclosureChange
    """What the listing of the draft that became it said, against the release before."""


@dataclass(frozen=True)
class Walk:
    store: Store
    releases: list[Release]


def grown(library: Library) -> dict[str, Any]:
    """The library's sources with ``ROWS`` rows in each table."""
    members = "member_id,name,joined,age,interests\n" + "".join(
        f"m-{n},Name {n % 2},2020-01-0{n + 1},{30 + n},maths\n" for n in range(ROWS)
    )
    loans = tuple((n, f"m-{n}", f"b-{n}", None, float(n)) for n in range(ROWS))
    books = "book_id\ttitle\tgenre\n" + "".join(f"b-{n}\tTitle {n}\tcs\n" for n in range(ROWS))
    given = library.sources(members=members.encode(), loans=loans)
    return {**given, "books": TextSource(books.encode())}


@pytest.fixture(scope="module")
def walk(tmp_path_factory: pytest.TempPathFactory, library: Library) -> Iterator[Walk]:
    """Every state published, each by a session on the one before, and read by the catalogue."""
    store = Store(tmp_path_factory.mktemp("walk") / "data", clock=ticking_clock())
    try:
        with store.pin() as pin:
            descriptors = [imported_by_a_file(found) for found in library.descriptors()]
            built = store.import_release(pin, "lib", descriptors, grown(library), library.layouts)
            store.publish("lib", built.manifest.hash, ADA)
        opened = sessions.open_session(store, "lib", ADA)
        desk = Desk(store, opened, opened.draft)
        relationship = desk.body("rel:loans.book")
        releases: list[Release] = []
        was = State()
        for number, state in enumerate(STATES):
            if releases:
                desk = reopened(desk)
            # A label too, so that each is a release of its own.
            label = set_("books", "/label", f"Books {number}")
            desk.change(label, *edits(was, state, relationship))
            listed = desk.page().disclosure
            assert listed is not None
            manifest = desk.draft
            desk.publish()
            found = {floor: served(store, floor) for floor in FLOORS}
            releases.append(Release(state, manifest, found, listed))
            was = state
        yield Walk(store, releases)
    finally:
        store.close()


def said(was: State, now: State) -> Json:
    """What a change from one state to the other does to disclosure, by hand."""
    return {
        "min_cell_count": {"before": was.k, "after": now.k},
        "allow_row_ids": {"before": was.rows, "after": now.rows},
        "withheld": {
            "on": sorted(now.withheld - was.withheld),
            "off": sorted(was.withheld - now.withheld),
        },
        "identifiers": {
            "on": sorted(now.identifiers - was.identifiers),
            "off": sorted(was.identifiers - now.identifiers),
        },
        # The loans' key is a free one, and without it nothing bounds them (D383).
        "memberships": {"on": [], "off": []},
        "read_out": {
            "on": sorted(now.read_out - was.read_out),
            "off": sorted(was.read_out - now.read_out),
        },
        "counting": sorted(
            name for name, held in was.counted().items() if held != now.counted()[name]
        ),
    }


def agree(was: Served, now: Served, floor: int | None, found: DisclosureChange) -> None:
    """What is served on each side, held to what ``disclosure`` says of it, both ways."""
    k = found.min_cell_count
    assert (was.k, now.k) == tuple(
        max((n for n in (floor, side) if n is not None), default=None)
        for side in (k.before, k.after)
    )
    rows = found.allow_row_ids
    assert (was.row_ids, now.row_ids) == (rows.before, rows.after)
    on, off = set(found.withheld.on), set(found.withheld.off)
    if was.k is not None and now.k is not None:
        # With a count applied on both sides, the tables served otherwise are those it names.
        assert (now.hidden - was.hidden, was.hidden - now.hidden) == (on, off)
    # A table that is hidden on one side alone is named, or the count applies on one side alone.
    assert on <= now.hidden or now.k is None
    assert off <= was.hidden or was.k is None
    assert not was.hidden or was.k is not None
    assert not now.hidden or now.k is not None
    both = was.told & now.told
    marked, unmarked = set(found.identifiers.on), set(found.identifiers.off)
    assert (now.identifiers - was.identifiers) & both == marked & both
    assert (was.identifiers - now.identifiers) & both == unmarked & both


def test_the_states_are_the_settings_and_each_moves_what_is_served(walk: Walk) -> None:
    """So that the comparisons below have something to tell apart."""
    assert len(walk.releases) == len(STATES) == 70
    assert {release.state.k for release in walk.releases} == {None, 2, 5}
    for floor in FLOORS:
        found = [release.served[floor] for release in walk.releases]
        assert len({each.k for each in found}) == (3 if floor is None else 2)
        assert {each.row_ids for each in found} == {True, False}
        assert {each.hidden for each in found} == set(FLAGS)
        everything = max((each.identifiers for each in found), key=len)
        assert {"members.name", "loans.loan_id", "loans.book_id"} <= everything


def test_each_listing_says_what_its_publish_makes_the_catalogue_serve_otherwise(
    walk: Walk,
) -> None:
    for was, now in itertools.pairwise(walk.releases):
        assert now.listed.model_dump(mode="json") == said(was.state, now.state)
        for floor in FLOORS:
            agree(was.served[floor], now.served[floor], floor, now.listed)


def test_any_change_of_the_settings_is_told_and_nothing_else_is(walk: Walk) -> None:
    descriptors = [walk.store.descriptors(release.manifest) for release in walk.releases]
    for (was, one), (now, other) in itertools.product(
        zip(walk.releases, descriptors, strict=True), repeat=2
    ):
        found = disclosure_between(one, other)
        assert found.model_dump(mode="json") == said(was.state, now.state)
        for floor in FLOORS:
            agree(was.served[floor], now.served[floor], floor, found)
        if was is not now:
            told = found.model_dump(mode="json") != said(was.state, was.state)
            assert told, "a state moved and was not told"


@pytest.fixture
def opens(tmp_path: Path, library: Library) -> Iterator[Opens]:
    with desks(tmp_path, library) as make:
        yield make


SETTING = {"min_cell_count": 5, "allow_row_ids": False}
MOVES: list[tuple[str, str, Json]] = [
    ("dataset", "/fields/disclosure", {"value": SETTING}),
    ("dataset", "/fields/disclosure", {"value": {"min_cell_count": 2}}),
    ("dataset", "/fields/disclosure", {"remove": True}),
    ("members", "/fields/withhold_under_k", {"value": True}),
    ("loans", "/fields/withhold_under_k", {"remove": True}),
    ("members.name", "/fields/identifier", {"value": True}),
    ("books.title", "/fields/identifier", {"remove": True}),
    ("loans", "/fields/primary_key", {"remove": True}),
    ("members.name", "/label", {"value": "Name of a member"}),
]


@pytest.mark.parametrize("move", MOVES, ids=[f"{d}{p}-{n}" for n, (d, p, _) in enumerate(MOVES)])
def test_a_preview_says_what_the_accept_then_does_to_disclosure(
    opens: Opens, move: tuple[str, str, Json]
) -> None:
    descriptor, pointer, given = move
    desk = opens(
        set_("dataset", "/fields/disclosure", {"min_cell_count": 3, "allow_row_ids": True}),
        set_("loans", "/fields/withhold_under_k", True),
        set_("books.title", "/fields/identifier", True),
    )
    number = desk.propose(descriptor, pointer, **given)
    still = desk.page().disclosure
    preview = desk.preview(number)
    desk.change(accept(number))
    after = desk.page().disclosure
    assert after is not None
    assert preview.disclosure == after
    assert (after == still) == (pointer == "/label")


def test_a_preview_is_of_the_draft_and_not_of_the_base(opens: Opens) -> None:
    desk = opens(set_("dataset", "/fields/disclosure", {"min_cell_count": 5}))
    desk.change(set_("dataset", "/fields/disclosure", {"min_cell_count": 3}))
    number = desk.propose("dataset", "/fields/disclosure", remove=True)
    preview = desk.preview(number).disclosure.min_cell_count
    assert (preview.before, preview.after) == (3, None)
    desk.change(accept(number))
    listed = desk.page().disclosure
    assert listed is not None
    assert (listed.min_cell_count.before, listed.min_cell_count.after) == (5, None)


def test_a_derived_column_that_the_draft_removes_is_among_the_identifiers_no_longer(
    opens: Opens,
) -> None:
    desk = opens(set_("loans.overdue", "/fields/identifier", True))
    desk.change(remove("loans.overdue"))
    found = desk.page().disclosure
    assert found is not None
    assert (found.identifiers.on, found.identifiers.off) == ([], ["loans.overdue"])


# --- A draft that is a withdrawn release ---------------------------------------------------------


def of_a_withdrawn_release(opens: Opens, monkeypatch: pytest.MonkeyPatch) -> Desk:
    """A desk whose draft is, byte for byte, the release that was withdrawn: the same edits of the
    same release, at the same time."""
    desk = opens()
    monkeypatch.setattr(desk.store, "now", lambda: "2026-05-01T00:00:00Z")
    same = set_("books", "/label", "Volumes"), set_("members", "/label", "People")
    withdrawn = desk.change(*same)
    desk.publish()
    desk.store.withdraw("lib", 2, ADA)
    desk = reopened(desk)
    assert desk.page().withdrawn is False
    assert desk.change(*same) == withdrawn
    return desk


def test_a_draft_that_is_a_withdrawn_release_is_said_to_be_on_every_page(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = of_a_withdrawn_release(opens, monkeypatch)
    page = desk.page()
    with monkeypatch.context() as small:
        small.setattr(changes, "MAX_CHANGES_ITEMS", 1)
        assert [found.withdrawn for found in desk.pages()] == [True, True]
    with pytest.raises(StoreRefused) as refused:
        desk.publish(page.state)
    assert refused.value.refusal.code == "RELEASE_WITHDRAWN"
    # What an open session holds off, so that the answer stays true while it is open.
    for label in (1, 2):
        with pytest.raises(StoreRefused) as busy:
            desk.store.withdraw("lib", label, ADA)
        assert busy.value.refusal.code in ("DATASET_BUSY", "RELEASE_WITHDRAWN")
    assert desk.page() == page
    # One more edit makes it another manifest, which may be published.
    desk.change(set_("books", "/definition", "Volumes"))
    assert desk.page().withdrawn is False
    desk.publish()


def test_the_withdrawal_is_read_with_the_session_under_the_store_s_lock(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = opens()
    store = desk.store
    held: list[bool] = []
    asked = store.db.is_withdrawn

    def is_withdrawn(manifest: str) -> bool:
        held.append(store.lock._is_owned())  # pyright: ignore
        return asked(manifest)

    monkeypatch.setattr(store.db, "is_withdrawn", is_withdrawn)
    desk.page()
    assert held == [True]


def test_disclosure_is_on_the_first_page_alone(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = opens()
    desk.change(set_("books", "/label", "B"), set_("loans", "/fields/withhold_under_k", True))
    monkeypatch.setattr(changes, "MAX_CHANGES_ITEMS", 1)
    first, second = desk.pages()
    assert first.disclosure is not None
    assert first.disclosure.withheld.on == ["loans"]
    assert "disclosure" not in second.model_dump(mode="json")
