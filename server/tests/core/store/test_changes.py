"""What a session's draft changes against its base, through the store (SPEC §11.2, D463): sessions
on the lending library, whose drafts are built, gated and versioned as they are for an operator.
``test_changes_domain.py`` holds the comparison to its domain; here are the flags, the pages, the
proposals a publish accepts, the lock and the pins."""

import hashlib
import itertools
import json
import random
import shutil
import sqlite3
import threading
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter
from tests.core.catalog.world import ticking_clock
from tests.core.store import changes_oracle as oracle
from tests.core.store.set_aside import set_aside

import aibi
from aibi.core.catalog.service import Catalog
from aibi.core.schema.catalog import DescribeColumn, DescribeDataset
from aibi.core.schema.curation import ChangeRequest, ProposalInput
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.jsonio import JsonError, canonical
from aibi.core.schema.limits import MAX_CHANGES_BYTES, MAX_CHANGES_ITEMS
from aibi.core.schema.operator import DraftChanges, DraftNext
from aibi.core.schema.pack_api import Pack, PackManifest, PackRegistry
from aibi.core.store import changes, proposals, sessions, statistics
from aibi.core.store.build import read_report
from aibi.core.store.changes import Unlisted, draft_changes
from aibi.core.store.edits import EditRefused
from aibi.core.store.erasure import erase
from aibi.core.store.manifest import Declared, Manifest
from aibi.core.store.proposals import curation_queue, propose_descriptor, reject_proposal
from aibi.core.store.redaction import MARK, Terms
from aibi.core.store.sessions import Opened
from aibi.core.store.store import Pin, Store, StoreRefused

Library = Any
Json = dict[str, Any]
ADA = "operator:ada"
AT = "2026-01-01T00:00:00Z"
ADAPTER: TypeAdapter[Descriptor] = TypeAdapter(Descriptor)
ANY: Json = {"type": "object"}
SHELF = Pack(
    manifest=PackManifest(id="shelf", version="1.0.0", results_version=1, requires_core=">=0.0.1"),
    extension_schemas=dict.fromkeys(("dataset", "table", "column"), ANY),
)
REGISTRY = PackRegistry([SHELF], core_version=aibi.__version__)


def imported_by_a_file(descriptor: Descriptor, **given: Any) -> Descriptor:
    """The descriptor as an importer writes it: every entry with its inference."""
    written = {**descriptor.model_dump(mode="json"), "definition": "As imported", **given}
    values = {"/label": written["label"], "/definition": written["definition"]}
    values |= {f"/fields/{name}": value for name, value in written["fields"].items()}
    for pack, extension in written.get("extensions", {}).items():
        values |= {f"/extensions/{pack}/{name}": value for name, value in extension.items()}
    entry = {"status": "imported", "by": "importer:files@1", "at": AT}
    written["curation"] = {key: {**entry, "inferred": value} for key, value in values.items()}
    return ADAPTER.validate_json(json.dumps(written))


@dataclass
class Desk:
    """The library with an open session, and its draft."""

    store: Store
    opened: Opened
    draft: str
    seen: list[str] = field(default_factory=list[str])

    def change(self, *edits: Json) -> str:
        request = ChangeRequest.model_validate({"edits": list(edits)})
        self.draft = sessions.change(
            self.store, "lib", self.opened.handle, self.draft, request, ADA, registry=REGISTRY
        )
        return self.draft

    def publish(self, state: str | None = None) -> None:
        given = (self.store, "lib", self.opened.handle, self.draft, ADA)
        sessions.publish(*given, state=state, registry=REGISTRY)

    def discard(self, state: str | None = None) -> None:
        sessions.discard(self.store, "lib", self.opened.handle, self.draft, ADA, state=state)

    def page(self, start: int | None = None) -> DraftChanges:
        """The page from ``start`` on, at the session's state now."""
        state = None if start is None else self.page().state
        return draft_changes(self.store, "lib", self.draft, state=state, start=start)

    def after(self, following: DraftNext) -> DraftChanges:
        given = (self.store, "lib", self.draft)
        return draft_changes(*given, state=following.state, start=following.start)

    def pages(self) -> list[DraftChanges]:
        found = [self.page()]
        while (last := found[-1].next) is not None:
            assert len(found) < 1000
            found.append(self.after(last))
        return found

    def propose(self, descriptor: str, pointer: str = "/definition", **given: Any) -> int:
        fields = given or {"value": "Proposed"}
        proposal = ProposalInput.model_validate(
            {"descriptor": descriptor, "pointer": pointer, "evidence": "Why", **fields}
        )
        return propose_descriptor(self.store, "lib", proposal, "agent:helper", registry=REGISTRY)

    def body(self, descriptor: str, **given: Any) -> Json:
        [found] = [d for d in self.store.descriptors(self.draft) if d.id == descriptor]
        written = found.model_dump(mode="json")
        return {k: v for k, v in {**written, **given}.items() if k not in ("version", "curation")}


Opens = Callable[..., Desk]


@pytest.fixture
def opens(tmp_path: Path, library: Library) -> Iterable[Opens]:
    """A desk on the library as imported, after a release of ``edits`` if any are given."""
    made: list[Store] = []

    def make(
        *edits: Json, revise: Callable[[list[Descriptor]], list[Descriptor]] | None = None
    ) -> Desk:
        store = Store(tmp_path / f"data{len(made)}", clock=ticking_clock())
        made.append(store)
        descriptors = [imported_by_a_file(found) for found in library.descriptors()]
        if revise is not None:
            descriptors = revise(descriptors)
        with store.pin() as pin:
            built = store.import_release(
                pin, "lib", descriptors, library.sources(), library.layouts
            )
            store.publish("lib", built.manifest.hash, ADA)
        opened = sessions.open_session(store, "lib", ADA)
        desk = Desk(store, opened, opened.draft)
        if edits:
            desk.change(*edits)
            desk.publish()
            opened = sessions.open_session(store, "lib", ADA)
            desk = Desk(store, opened, opened.draft)
        return desk

    yield make
    for store in made:
        store.close()


def set_(descriptor: str, pointer: str, value: Any) -> Json:
    return {"op": "set", "descriptor": descriptor, "pointer": pointer, "value": value}


def remove(descriptor: str, pointer: str | None = None) -> Json:
    if pointer is None:
        return {"op": "remove_descriptor", "descriptor": descriptor}
    return {"op": "remove", "descriptor": descriptor, "pointer": pointer}


def accept(proposal: int) -> Json:
    return {"op": "accept", "proposal": proposal}


def items(page: DraftChanges) -> list[Json]:
    found: list[Json] = json.loads(page.model_dump_json())["changes"]
    return found


def held(store: Store, release: str) -> oracle.Stored:
    return oracle.stored(store.descriptors(release), store.tombstones(release))


# --- The whole, and its flags ---------------------------------------------------------------------

LISTED = {"op": "set", "descriptor": "dataset", "pointer": "/fields/packs", "value": ["shelf"]}
SESSIONS: dict[str, tuple[Sequence[Json], Sequence[Json]]] = {
    "nothing": ((), ()),
    "a label": ((), (set_("members", "/label", "Readers"),)),
    "a label and back": (
        (),
        (set_("members", "/label", "Readers"), set_("members", "/label", "members")),
    ),
    "a definition": ((), (set_("loans", "/definition", "One loan"),)),
    "units": ((), (set_("loans.days", "/fields/units", "h"),)),
    "a missing code that a cell holds": (
        (),
        (set_("books.genre", "/fields/missing_codes", {"cs": "UNKNOWN"}),),
    ),
    "a missing code that no cell holds": (
        (),
        (set_("books.genre", "/fields/missing_codes", {"zzz": "UNKNOWN"}),),
    ),
    "a datatype": ((), (set_("books.genre", "/fields/datatype", "string"),)),
    "an identifier": ((), (set_("books.title", "/fields/identifier", True),)),
    "a derived column gone": ((), (remove("loans.overdue"),)),
    "a derived column otherwise": (
        (),
        (
            set_(
                "loans.overdue",
                "/fields/derived",
                {"op": "arith", "operator": "-", "args": ["days", 1]},
            ),
        ),
    ),
    "a relationship gone": ((), (remove("rel:loans.book"),)),
    "a removed descriptor put back": (
        (remove("loans.overdue"),),
        (
            {
                "op": "put",
                "descriptor": {
                    "kind": "column",
                    "id": "loans.overdue",
                    "label": "Overdue",
                    "fields": {
                        "datatype": "number",
                        "derived": {"op": "arith", "operator": "-", "args": ["days", 14]},
                    },
                },
            },
        ),
    ),
    "a removed field set": (
        (remove("members", "/definition"),),
        (set_("members", "/definition", "As imported"),),
    ),
    "a removed field on a removed descriptor": (
        (remove("loans.overdue", "/definition"),),
        (remove("loans.overdue"),),
    ),
    "an extension": ((LISTED,), (set_("members", "/extensions/shelf/n", 1),)),
    "an extension from 1 to true": (
        (LISTED, set_("members", "/extensions/shelf/n", 1)),
        (set_("members", "/extensions/shelf/n", True),),
    ),
    "confirmed": ((), ({"op": "confirm", "descriptor": "members"},)),
}
"""By name: the edits of the release the session is on, and the session's, one change each."""


def unreferenced(value: Any) -> Any:
    """``value`` without its statistics' addresses, which name the release."""
    if isinstance(value, dict):
        found: Json = value
        return {name: unreferenced(member) for name, member in found.items() if name != "reference"}
    if isinstance(value, list):
        listed: list[Any] = value
        return [unreferenced(member) for member in listed]
    return value


def served(store: Store) -> tuple[dict[str, Json], Any]:
    """By table, what the catalogue serves of its rows' counts, and the queue's notes."""
    catalog = Catalog(store, registry=REGISTRY)
    described = catalog.describe_dataset(DescribeDataset(dataset="lib"))
    found: dict[str, Json] = {}
    for table in described.tables:
        columns = {
            column.id: unreferenced(
                catalog.describe_column(DescribeColumn(dataset="lib", column=column.id)).model_dump(
                    mode="json", include={"statistics"}
                )
            )
            for column in table.columns
        }
        rows = unreferenced(table.model_dump(mode="json")["rows"])
        found[table.id] = {"rows": rows, "columns": columns}
    queue = curation_queue(store, "lib")
    return found, queue.model_dump(mode="json")["notes"]


def blobs(store: Store, manifest: Manifest) -> dict[str, str]:
    return {entry.id: entry.hash for entry in manifest.tables}


def counted(store: Store, manifest: Manifest) -> dict[str, bytes]:
    assert manifest.statistics is not None
    decoded = statistics.decode(store.blobs.read(manifest.statistics))
    return {table: canonical(found) for table, found in decoded.items()}


def notes(store: Store, manifest: Manifest) -> bytes:
    digest = manifest.report
    return canonical([] if digest is None else [*read_report(store.blobs.read(digest))])


def differing(one: dict[str, Any], two: dict[str, Any]) -> list[str]:
    return sorted(key for key in one.keys() | two.keys() if one.get(key) != two.get(key))


@pytest.mark.parametrize("name", SESSIONS)
def test_a_session_s_changes_are_all_there_is_and_its_flags_say_what_a_publish_may_change(
    opens: Opens, name: str
) -> None:
    before, edits = SESSIONS[name]
    desk = opens(*before)
    store, base = desk.store, desk.opened.base
    for edit in edits:
        desk.change(edit)
    page = desk.page()
    assert (page.dataset, page.session) == ("lib", desk.opened.session)
    assert (page.base, page.draft, page.next) == (base, desk.draft, None)
    assert page.total == len(page.changes)
    oracle.agree(held(store, base), held(store, desk.draft), items(page))
    was, now = store.manifest(base), store.manifest(desk.draft)
    assert page.cells == differing(blobs(store, was), blobs(store, now))
    assert page.statistics == differing(counted(store, was), counted(store, now))
    assert page.report == (notes(store, was) != notes(store, now))
    assert not page.other
    nothing = not (page.total or page.cells or page.statistics or page.report)
    assert nothing == (desk.draft == base) == (name == "nothing"), items(page)
    if nothing:
        return
    rows, noted = served(store)
    desk.publish()
    rows_after, noted_after = served(store)
    # What a flag that is not set says nothing of is served as it was.
    assert page.statistics is not None
    for table in rows.keys() - set(page.statistics):
        for column, found in rows[table]["columns"].items():
            assert rows_after[table]["columns"].get(column, found) == found
        assert rows[table]["rows"] == rows_after[table]["rows"]
    assert page.report or noted == noted_after


def test_the_sessions_set_each_flag_and_leave_it(opens: Opens) -> None:
    """``cells`` alone, with ``statistics``, and neither. A change carries its base's report."""
    found: dict[str, tuple[bool, bool, bool]] = {}
    for name in (
        "a label",
        "a missing code that a cell holds",
        "a missing code that no cell holds",
    ):
        desk = opens(*SESSIONS[name][0])
        desk.change(*SESSIONS[name][1])
        page = desk.page()
        found[name] = bool(page.cells), bool(page.statistics), page.report
    assert found == {
        "a label": (False, False, False),
        "a missing code that a cell holds": (True, True, False),
        "a missing code that no cell holds": (True, False, False),
    }


def test_an_undone_edit_leaves_only_what_is_left_of_it(opens: Opens) -> None:
    """A value set back is a curation entry, and the same proposal accepted twice over is none."""
    desk = opens(set_("members", "/definition", "D"))
    desk.change(set_("members", "/definition", "E"))
    assert [change["happened"] for change in items(desk.page())] == ["changed"]
    desk.change(set_("members", "/definition", "D"))
    [change] = items(desk.page())
    assert (change["happened"], change["before"]["value"]) == ("curation", "D")
    assert change["before"]["entry"]["at"] < change["after"]["entry"]["at"]


def test_a_descriptor_removed_put_back_and_removed_again_is_its_tombstone_alone(
    opens: Opens,
) -> None:
    desk = opens(remove("loans.overdue"))
    [tombstone] = [t for t in desk.store.tombstones(desk.draft) if t.pointer == ""]
    put = SESSIONS["a removed descriptor put back"][1][0]
    desk.change(put)
    desk.change(remove("loans.overdue"))
    page = desk.page()
    listed = items(page)
    assert "" in {change["pointer"] for change in listed}
    for change in listed:
        assert change["happened"] == "tombstone"
        assert "kind" not in change
    whole = next(change for change in listed if change["pointer"] == "")
    assert whole["tombstone_before"]["version"] == tombstone.version
    assert whole["tombstone_after"]["version"] == tombstone.version + 1
    oracle.agree(held(desk.store, page.base), held(desk.store, page.draft), listed)


# --- Differences that are flagged, or that are an error -------------------------------------------


RESHAPED = Declared(column="genre", dropped=1, digest="0" * 64)


def altered(desk: Desk, **update: Any) -> None:
    """The draft's manifest reads with these members, whatever the store would write."""
    stored = desk.store.manifest(desk.draft)
    given = stored.model_copy(update=update)
    desk.store._manifests[desk.draft] = given  # pyright: ignore[reportPrivateUsage]


def test_any_other_member_of_a_manifest_that_differs_sets_other(opens: Opens) -> None:
    desk = opens()
    desk.change(set_("members", "/label", "Readers"))
    stored = desk.store.manifest(desk.draft)
    told = {"descriptors", "tombstones", "tables", "statistics", "report"}
    others: Json = {"format": 2, "dataset": "other", "sources": ()}
    assert set(Manifest.model_fields) == told | set(others)
    for name, value in others.items():
        altered(desk, **{name: value})
        page = desk.page()
        assert (page.other, page.cells, page.statistics, page.report) == (True, [], [], False)
        desk.store._manifests[desk.draft] = stored  # pyright: ignore[reportPrivateUsage]
    assert not desk.page().other


def test_a_table_only_one_side_has_and_a_table_s_entry_are_flagged(opens: Opens) -> None:
    desk = opens()
    desk.change(set_("members", "/label", "Readers"))
    stored = desk.store.manifest(desk.draft)
    altered(desk, tables=tuple(stored.tables[1:]))
    page = desk.page()
    assert (page.cells, page.other) == ([stored.tables[0].id], False)
    entry = stored.tables[0]
    others: Json = {"source": "other", "columns": (), "reshaped": RESHAPED}
    assert set(type(entry).model_fields) == {"id", "hash", *others}
    for name, value in others.items():
        changed = entry.model_copy(update={name: value})
        desk.store._manifests[desk.draft] = stored  # pyright: ignore[reportPrivateUsage]
        altered(desk, tables=(changed, *stored.tables[1:]))
        page = desk.page()
        assert (page.cells, page.other) == ([], True), name


def test_a_report_with_other_notes_is_flagged(opens: Opens) -> None:
    desk = opens()
    desk.change(set_("members", "/label", "Readers"))
    digest = desk.store.manifest(desk.opened.base).report
    assert digest is not None
    report: Json = json.loads(desk.store.blobs.read(digest))
    assert report["notes"]
    fewer = canonical({**report, "notes": report["notes"][1:]})
    for given in (desk.store.blobs.put(fewer), None):
        altered(desk, report=given)
        page = desk.page()
        assert (page.report, page.other) == (True, False)


@pytest.mark.parametrize("member", ["statistics", "report"])
def test_a_blob_written_otherwise_with_the_same_contents_sets_other_alone(
    opens: Opens, member: str
) -> None:
    desk = opens()
    desk.change(set_("members", "/label", "Readers"))
    digest = getattr(desk.store.manifest(desk.opened.base), member)
    spaced = json.dumps(json.loads(desk.store.blobs.read(digest)), indent=1).encode()
    altered(desk, **{member: desk.store.blobs.put(spaced)})
    page = desk.page()
    assert (page.other, page.cells, page.statistics, page.report) == (True, [], [], False)


def test_a_table_whose_statistics_only_one_side_has_is_flagged(opens: Opens) -> None:
    desk = opens()
    desk.change(set_("members", "/label", "Readers"))
    base, draft = desk.opened.base, desk.draft
    digest = desk.store.manifest(base).statistics
    assert digest is not None
    decoded = statistics.decode(desk.store.blobs.read(digest))
    fewer = {table: found for table, found in decoded.items() if table != "books"}
    given = desk.store.blobs.put(statistics.encode(fewer))
    whole = desk.store.manifest(draft)
    altered(desk, statistics=given)
    assert desk.page().statistics == ["books"]
    desk.store._manifests[draft] = whole  # pyright: ignore[reportPrivateUsage]
    was = desk.store.manifest(base).model_copy(update={"statistics": given})
    desk.store._manifests[base] = was  # pyright: ignore[reportPrivateUsage]
    assert desk.page().statistics == ["books"]


def test_a_release_without_a_change_but_with_a_flag_is_a_listing_and_no_error(
    opens: Opens,
) -> None:
    """An edit undone by a server that writes the statistics otherwise: the draft is not the base,
    and the flag says so."""
    desk = opens()
    base = desk.store.manifest(desk.opened.base)
    assert base.statistics is not None
    spaced = json.dumps(json.loads(desk.store.blobs.read(base.statistics)), indent=1).encode()
    desk.change(set_("members", "/label", "Readers"))
    altered(desk, **{**dict(base), "statistics": desk.store.blobs.put(spaced)})
    page = desk.page()
    assert page.base != page.draft
    assert (page.total, page.changes, page.other) == (0, [], True)
    assert (page.cells, page.statistics, page.report) == ([], [], False)


def test_a_release_whose_tables_stand_in_another_order_is_an_error(opens: Opens) -> None:
    """Nothing the store writes; a difference that no flag has a word for."""
    desk = opens()
    base = desk.store.manifest(desk.opened.base)
    desk.change(set_("members", "/label", "Readers"))
    altered(desk, **{**dict(base), "tables": base.tables[::-1]})
    with pytest.raises(Unlisted):
        desk.page()


def test_a_release_that_differs_where_nothing_shows_is_an_error_not_an_empty_listing(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = opens()
    desk.change(set_("members", "/label", "Readers"))
    monkeypatch.setattr(changes, "compared", lambda base, draft: [])
    with pytest.raises(Unlisted) as raised:
        desk.page()
    assert str(raised.value) == "a draft differs from its base in a way the listing cannot show"


# --- Pages ----------------------------------------------------------------------------------------


ALIKE = [
    *(None, True, False, "true", "null", "", " ", 0, -0.0, 1, 1.0, "1", "1.0", 10, 10.5, 1.05, 105),
    *(1e15, 10**15, 1e-7, "1e-7", "1E-7", 2**53 - 1, 2**53 - 2, "members", "Members", "MEMBERS"),
    *("member", "members ", "é", "e\u0301", "É", "\u00df", "ss", "\\", "\\\\", '"', "\n", "\\n"),
    *([], {}, [[]], [1], [True], [1.0], ["1"], [1, 2], [2, 1], [None], {"": None}, {"a": None}),
    *({"a": 1, "b": 2}, {"b": 2, "a": 1}, {"a": 2, "b": 1}, {"A": 1, "b": 2}, {"a": 1.0, "b": 2}),
    *({"a": [1.0]}, {"a": [1]}, {"a": [True]}, {"a": "[1]"}, {"a.0": 1}, {"a": 1}, "a", "A"),
]
"""JSON values close to one another: in case, in a digit or a sign, in type, in order, in space."""


def test_two_values_are_the_same_exactly_when_their_canonical_bytes_are() -> None:
    same = changes._same  # pyright: ignore[reportPrivateUsage]
    equal = 0
    for left, right in itertools.product(ALIKE, repeat=2):
        expected = canonical(left) == canonical(right)
        assert same(left, right) == expected, (left, right)
        equal += expected
    # Pairs of one value written in two ways are among them, and most pairs are not equal.
    assert len(ALIKE) < equal < 2 * len(ALIKE)


def busy(opens: Opens) -> Desk:
    """A draft of many changes, some of them proposals accepted."""
    desk = opens()
    for table in ("members", "loans", "books"):
        desk.propose(table, value=f"Accepted é {table}")
    numbers = [proposal.id for proposal in desk.store.db.proposals("lib")]
    desk.change(*(accept(number) for number in numbers))
    desk.change(
        set_("books.genre", "/fields/missing_codes", {"cs": "UNKNOWN"}),
        set_("members.name", "/label", "Name 🌳"),
        remove("loans.overdue"),
        remove("rel:loans.book"),
    )
    return desk


def test_pages_of_any_size_are_the_whole_in_order(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = busy(opens)
    whole = desk.page()
    assert whole.next is None
    sizes = [len(c.model_dump_json().encode()) for c in whole.changes]
    count = len(whole.changes) + len(whole.accepted)
    assert len(whole.changes) > 8
    assert len(whole.accepted) == 3
    bounds: list[tuple[str, int]] = [("MAX_CHANGES_ITEMS", n) for n in range(1, count + 2)]
    head = len(canonical([*(whole.cells or ())])) + len(canonical([*(whole.statistics or ())]))
    exact = head + sum(sizes[:4])
    bounds += [("MAX_CHANGES_BYTES", n) for n in (max(sizes), exact - 1, exact, exact + 1)]
    first: dict[tuple[str, int], int] = {}
    for name, bound in bounds:
        with monkeypatch.context() as patched:
            patched.setattr(changes, name, bound)
            pages = desk.pages()
        assert [c for page in pages for c in page.changes] == whole.changes
        assert [a for page in pages for a in page.accepted] == whole.accepted
        given = 0
        for number, page in enumerate(pages):
            assert (page.total, page.report, page.other) == (whole.total, False, False)
            assert page.state == whole.state
            assert (page.cells, page.statistics) == (
                (whole.cells, whole.statistics) if number == 0 else (None, None)
            )
            here = len(page.changes) + len(page.accepted)
            given += here
            # Only the last page may be empty, and only where a page was full at the last change.
            assert here or (number == len(pages) - 1 and given == whole.total)
            assert page.next in (None, DraftNext(state=whole.state, start=given))
            if name == "MAX_CHANGES_ITEMS":
                assert here <= bound
                assert here == bound or page.next is None or given == whole.total
            else:
                sent = [len(c.model_dump_json().encode()) for c in (*page.changes, *page.accepted)]
                size = sum(sent) + (head if number == 0 else 0)
                assert size <= bound or here == 1
        first[(name, bound)] = len(pages[0].changes)
    # The bound is met exactly, and one byte less leaves the last item to the next page.
    assert first[("MAX_CHANGES_BYTES", exact)] == 4
    assert first[("MAX_CHANGES_BYTES", exact - 1)] == 3


def test_a_page_full_at_the_last_change_gives_next_only_where_the_session_decided(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = opens()
    number = desk.propose("members")
    monkeypatch.setattr(changes, "MAX_CHANGES_ITEMS", 1)
    desk.change(set_("books", "/label", "Volumes"))
    assert desk.page().next is None

    def replayed(*given: Any) -> Any:
        raise AssertionError("the page is full: nothing is replayed for it")

    desk.change(accept(number), set_("books", "/label", "books"))
    # What was accepted is edited away, so that the last page is empty.
    desk.change(set_("members", "/definition", "As imported"))
    page = desk.page()
    while page.next is not None and page.next.start < page.total:
        page = desk.after(page.next)
    assert page.next is not None
    assert page.next.start == page.total
    with monkeypatch.context() as patched:
        patched.setattr(changes, "held", replayed)
        assert desk.page(page.total - 1 or None) == page
    # The same where the bytes are full and not the items.
    with monkeypatch.context() as patched:
        patched.setattr(changes, "MAX_CHANGES_ITEMS", 1000)
        patched.setattr(changes, "MAX_CHANGES_BYTES", 10**6)
        whole = desk.page()
        assert whole.next is None
        size = sum(len(change.model_dump_json().encode()) for change in whole.changes) + 4
        patched.setattr(changes, "MAX_CHANGES_BYTES", size)
        patched.setattr(changes, "held", replayed)
        full = desk.page()
        assert full.next == page.next
        assert full.changes == whole.changes
    last = desk.after(page.next)
    assert (last.changes, last.accepted, last.next) == ([], [], None)
    assert last.total == page.total


@pytest.mark.parametrize("past", [1, 2, 1000])
def test_a_start_past_the_last_item_is_refused(opens: Opens, past: int) -> None:
    desk = busy(opens)
    page = desk.page()
    end = page.total + len(page.accepted)
    empty = desk.page(end)
    assert (empty.changes, empty.accepted, empty.next) == ([], [], None)
    with pytest.raises(StoreRefused) as refused:
        desk.page(end + past)
    assert refused.value.refusal.code == "INVALID_VALUE"


def test_another_draft_or_none_open_is_refused(opens: Opens) -> None:
    desk = opens()
    earlier = desk.draft
    desk.change(set_("members", "/label", "Readers"))
    for draft in (earlier, "sha256:" + "0" * 64):
        with pytest.raises(StoreRefused) as refused:
            draft_changes(desk.store, "lib", draft)
        assert refused.value.refusal.code == "CONFLICT"
    desk.discard()
    with pytest.raises(StoreRefused) as refused:
        desk.page()
    assert refused.value.refusal.code == "NO_SESSION"


# --- An item larger than a page -------------------------------------------------------------------


def large(size: int) -> Callable[[list[Descriptor]], list[Descriptor]]:
    """The library with a table's extension of about ``size`` bytes, as only an importer writes
    one. Its removal gives it three times: the value, its entry's inference and its tombstone's."""

    def revise(descriptors: list[Descriptor]) -> list[Descriptor]:
        found: list[Descriptor] = []
        for descriptor in descriptors:
            if descriptor.id == "books":
                parts = ["é" * 5_000] * (size // 10_000) + ["x" * (size % 10_000)]
                descriptor = imported_by_a_file(descriptor, extensions={"shelf": {"n": parts}})
            found.append(descriptor)
        return found

    return revise


def test_an_importer_s_value_larger_than_a_page_is_given_by_its_size_and_nothing_of_it(
    opens: Opens,
) -> None:
    desk = opens(revise=large(MAX_CHANGES_BYTES // 3))
    desk.change(remove("books", "/extensions/shelf/n"), set_("books", "/label", "Volumes"))
    page = desk.page()
    assert page.next is None
    [extension, label] = items(page)
    assert label["pointer"] == "/label"
    assert "before" in label
    size = extension.pop("too_large")
    assert extension == {
        "descriptor": "books",
        "pointer": "/extensions/shelf/n",
        "kind": "table",
        "happened": "removed",
    }
    [stored] = [d for d in desk.store.descriptors(page.base) if d.id == "books"]
    value = stored.model_dump(mode="json")["extensions"]["shelf"]["n"]
    assert size > 3 * len(canonical(value)) > MAX_CHANGES_BYTES


def test_the_size_of_a_page_is_met_to_the_byte_and_the_answer_is_under_the_web_client_s(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An item of the bound exactly is sent whole; the whole answer stays under 8 MiB."""
    desk = opens(revise=large(MAX_CHANGES_BYTES // 3 - 5_000))
    desk.change(remove("books", "/extensions/shelf/n"))
    whole = desk.page()
    [item] = whole.changes
    size = len(item.model_dump_json().encode())
    assert MAX_CHANGES_BYTES * 0.99 < size <= MAX_CHANGES_BYTES
    monkeypatch.setattr(changes, "MAX_CHANGES_BYTES", size)
    assert desk.page().changes == [item]
    monkeypatch.setattr(changes, "MAX_CHANGES_BYTES", size - 1)
    [cut] = desk.page().changes
    assert (cut.too_large, cut.before) == (size, None)
    # Beside the items, whose bytes are bounded with the tables' ids, a page has a comma an item.
    page = whole.model_copy(update={"changes": [], "cells": [], "statistics": []})
    around = len(page.model_dump_json().encode()) + MAX_CHANGES_ITEMS
    assert MAX_CHANGES_BYTES + around < 8 * 2**20


@pytest.mark.parametrize("pointer", ["/extensions/shelf/n", None])
def test_the_deepest_value_the_store_holds_is_shown(opens: Opens, pointer: str | None) -> None:
    """The answer's models allow a value 64 levels, the stored list of descriptors less of one."""

    def nested(depth: int) -> Callable[[list[Descriptor]], list[Descriptor]]:
        value: Any = "in"
        for _ in range(depth):
            value = [value]
        given = {"extensions": {"shelf": {"n": value}}}

        def revise(descriptors: list[Descriptor]) -> list[Descriptor]:
            return [
                imported_by_a_file(found, **given) if found.id == "loans.overdue" else found
                for found in descriptors
            ]

        return revise

    with pytest.raises(JsonError):
        opens(revise=nested(61))
    desk = opens(revise=nested(60))
    desk.change(remove("loans.overdue", pointer))
    [change] = [c for c in items(desk.page()) if c["pointer"] == "/extensions/shelf/n"]
    assert change["before"]["value"] == change["before"]["entry"]["inferred"]["value"]
    assert json.dumps(change["before"]["value"]).count("[") == 60


# --- What a publish accepts -----------------------------------------------------------------------


def statuses(store: Store) -> dict[int, str]:
    rows = store.db.connection.execute("SELECT id, status FROM proposals").fetchall()
    return {int(row[0]): row[1] for row in rows}


@pytest.mark.parametrize("read", [100, 1, 2])
def test_the_accepted_are_what_a_publish_marks(
    opens: Opens, monkeypatch: pytest.MonkeyPatch, read: int
) -> None:
    """However many proposals are read at a time."""
    monkeypatch.setattr(proposals, "_PAGE", read)
    desk = opens()
    kept = desk.propose("members")
    away = desk.propose("loans")
    gone = desk.propose("books", remove=True)
    field_removed = desk.propose("rel:loans.book", "", remove=True)
    still_open = desk.propose("members.name")
    whole = desk.propose("books.title", "", value=desk.body("books.title", label="Title"))
    accepted = (kept, away, gone, field_removed, whole)
    desk.change(*(accept(number) for number in accepted))
    desk.change(set_("loans", "/definition", "My own words"))
    page = desk.page()
    assert [(item.id, item.descriptor, item.pointer) for item in page.accepted] == [
        (kept, "members", "/definition"),
        (gone, "books", "/definition"),
        (field_removed, "rel:loans.book", ""),
        (whole, "books.title", ""),
    ]
    assert page.total == len(page.changes)
    # One it holds can't be rejected; one it doesn't can.
    with pytest.raises(StoreRefused) as refused:
        reject_proposal(desk.store, "lib", kept, ADA)
    assert refused.value.refusal.code == "CONFLICT"
    assert statuses(desk.store) == dict.fromkeys((*accepted, still_open), "open")
    desk.publish()
    marked = {number for number, status in statuses(desk.store).items() if status == "accepted"}
    assert marked == {item.id for item in page.accepted}


# --- The state: what was listed is what a publish does --------------------------------------------

N = "/extensions/shelf/n"
Marks = dict[int, str]


def shelved(opens: Opens) -> Desk:
    """A base whose ``n`` an operator set, without an inference: removed, it leaves no entry and no
    tombstone, so the draft's bytes come back whatever was accepted in between."""
    return opens(LISTED, set_("members", N, 1))


@dataclass
class Listed:
    """A listing, and what then happened to its session without the draft's hash telling."""

    desk: Desk
    page: DraftChanges
    now: list[int]
    """The proposals accepted since."""

    @property
    def accepted(self) -> list[int]:
        return [item.id for item in self.page.accepted]


PEOPLE = ("m-90", "m-91", "m-92")
"""Members the library has not, each without a loan, for a test to erase."""


@dataclass
class Read:
    """A person whom an erasure would leave waiting: ``query`` still reads ``release``, the last
    that holds them."""

    person: str
    release: str
    query: Pin


def peopled(opens: Opens, library: Library, *edits: Json) -> tuple[Desk, list[Read]]:
    """A desk on the library after one release for each of ``PEOPLE``, each without the one the
    release before had first, and then one of ``edits``. Each earlier one is read by a query."""
    desk = opens()
    store = desk.store
    desk.discard()
    read: list[Read] = []
    for first in range(len(PEOPLE) + 1):
        rows = "".join(f"{name},Eve,2022-01-01,5,\n" for name in PEOPLE[first:]).encode()
        with store.pin() as pin:
            descriptors = [imported_by_a_file(found) for found in library.descriptors()]
            sources = library.sources(members=library.members + rows)
            built = store.import_release(pin, "lib", descriptors, sources, library.layouts)
            store.publish("lib", built.manifest.hash, ADA)
        if first < len(PEOPLE):
            query = store.pin()
            query.manifest(built.manifest.hash)
            read.append(Read(PEOPLE[first], built.manifest.hash, query))
    opened = sessions.open_session(store, "lib", ADA)
    desk = Desk(store, opened, opened.draft)
    if edits:
        desk.change(*edits)
        desk.publish()
        desk = reopened(desk)
    return desk, read


def reopened(desk: Desk) -> Desk:
    opened = sessions.open_session(desk.store, "lib", ADA)
    return Desk(desk.store, opened, opened.draft)


def said(name: str) -> str:
    return f"as {name} said"


def edited_away(desk: Desk, proposal: int) -> None:
    desk.change(set_("members", N, 2))
    reject_proposal(desk.store, "lib", proposal, ADA)
    desk.change(remove("members", N))


def grows(opens: Opens, monkeypatch: pytest.MonkeyPatch) -> Listed:
    desk = shelved(opens)
    proposal = desk.propose("members", N, remove=True)
    desk.change(remove("members", N), set_("books", "/label", "Volumes"))
    monkeypatch.setattr(changes, "MAX_CHANGES_ITEMS", 1)
    page = desk.page()
    desk.change(set_("members", N, 2), accept(proposal))
    return Listed(desk, page, [proposal])


def shrinks(opens: Opens, monkeypatch: pytest.MonkeyPatch) -> Listed:
    desk = shelved(opens)
    proposal = desk.propose("members", N, remove=True)
    desk.change(accept(proposal))
    monkeypatch.setattr(changes, "MAX_CHANGES_ITEMS", 1)
    page = desk.page()
    edited_away(desk, proposal)
    return Listed(desk, page, [])


def between_pages(opens: Opens, monkeypatch: pytest.MonkeyPatch) -> Listed:
    """The first page ends inside the accepted proposals, one of which is then rejected."""
    desk = shelved(opens)
    numbers = [desk.propose("members", N, remove=True), desk.propose("books")]
    numbers.append(desk.propose("loans"))
    desk.change(*(accept(number) for number in numbers))
    monkeypatch.setattr(changes, "MAX_CHANGES_ITEMS", desk.page().total + 1)
    page = desk.page()
    assert [item.id for item in page.accepted] == numbers[:1]
    edited_away(desk, numbers[0])
    return Listed(desk, page, numbers[1:])


def readers(desk: Desk, following: DraftNext) -> dict[str, Callable[[], object]]:
    """Everything that takes a state, given ``following``'s."""
    return {
        "publish": lambda: desk.publish(following.state),
        "discard": lambda: desk.discard(following.state),
        "next page": lambda: desk.after(following),
    }


MOVED = {"grows": grows, "shrinks": shrinks, "between pages": between_pages}


@pytest.mark.parametrize("reader", ["publish", "discard", "next page"])
@pytest.mark.parametrize("name", MOVED)
def test_a_session_whose_accepted_proposals_moved_under_the_same_draft_is_refused(
    opens: Opens, monkeypatch: pytest.MonkeyPatch, name: str, reader: str
) -> None:
    listed = MOVED[name](opens, monkeypatch)
    desk, page = listed.desk, listed.page
    assert page.next is not None
    assert (page.session, page.draft) == (desk.opened.session, desk.draft)
    assert page.next.state == page.state
    before = statuses(desk.store)
    given = readers(desk, page.next)[reader]
    with pytest.raises(StoreRefused) as refused:
        given()
    assert refused.value.refusal.code == "CONFLICT"
    assert statuses(desk.store) == before
    # Listed again, the session is published as it is listed.
    monkeypatch.setattr(changes, "MAX_CHANGES_ITEMS", MAX_CHANGES_ITEMS)
    again = desk.page()
    assert again.state != page.state
    assert [item.id for item in again.accepted] == listed.now
    desk.publish(again.state)
    marked = [number for number, status in statuses(desk.store).items() if status == "accepted"]
    assert marked == listed.now


@pytest.mark.parametrize("given", [{"start": 1}, {"state": "sha256:" + "0" * 64}])
def test_a_state_without_a_start_or_a_start_without_a_state_is_refused(
    opens: Opens, given: Json
) -> None:
    desk = busy(opens)
    given = {**given, **({"state": desk.page().state} if "state" in given else {})}
    with pytest.raises(StoreRefused) as refused:
        draft_changes(desk.store, "lib", desk.draft, **given)
    assert refused.value.refusal.code == "INVALID_VALUE"


@pytest.mark.parametrize("reader", ["publish", "discard", "next page"])
def test_a_state_of_another_session_with_the_same_draft_is_refused(
    opens: Opens, reader: str
) -> None:
    desk = opens()
    desk.change(set_("members", "/label", "Readers"))
    draft, state = desk.draft, desk.page().state
    desk.discard()
    opened = sessions.open_session(desk.store, "lib", ADA)
    # A set is dated, so the same edit gives another draft: the row is given the first one's.
    with desk.store.db.transaction() as db:
        db.execute("UPDATE sessions SET draft = ? WHERE id = ?", (draft, opened.session))
    later = Desk(desk.store, opened, draft)
    given = readers(later, DraftNext(state=state, start=1))[reader]
    with pytest.raises(StoreRefused) as refused:
        given()
    assert refused.value.refusal.code == "CONFLICT"
    assert desk.store.db.open_session_of("lib") is not None


@pytest.mark.parametrize("waiting", ["[]", "[1,3]"])
def test_the_state_is_the_hash_of_the_session_its_draft_its_open_decisions_and_what_waits(
    opens: Opens, waiting: str
) -> None:
    """The decisions of an earlier session, open again since its discard, are not this one's, nor
    are another dataset's redactions."""
    desk = opens()
    numbers = [desk.propose(table) for table in ("members", "loans", "books")]
    desk.change(accept(numbers[1]))
    desk.discard()
    query = desk.store.pin()
    query.manifest(desk.opened.base)
    if waiting != "[]":
        for dataset in ("lib", "other", "lib"):
            assert not desk.store.redact(dataset, Terms(["m-17"]), [desk.opened.base])
    opened = sessions.open_session(desk.store, "lib", ADA)
    desk = Desk(desk.store, opened, opened.draft)
    expected: list[int] = []
    for number in (None, numbers[2], numbers[0]):
        if number is not None:
            with set_aside(desk.store):
                desk.change(accept(number))
            expected = sorted([*expected, number])
        numbered = ",".join(map(str, expected))
        written = f'[{opened.session},"{desk.draft}",[{numbered}],{waiting}]'
        digest = hashlib.sha256(written.encode()).hexdigest()
        assert desk.page().state == f"sha256:{digest}"


def test_a_draft_that_moved_has_another_state(opens: Opens) -> None:
    desk = opens()
    states = [desk.page().state]
    for label in ("Readers", "People"):
        desk.change(set_("members", "/label", label))
        states.append(desk.page().state)
        with pytest.raises(StoreRefused):
            desk.discard(states[-2])
    assert len(set(states)) == 3


def test_a_state_that_differs_in_one_character_is_another(opens: Opens) -> None:
    desk = busy(opens)
    session, state = desk.store.db.open_session_of("lib"), desk.page().state
    assert session is not None
    proposals.check_state(desk.store, session, state)
    for at in range(len("sha256:"), len(state)):
        other = state[:at] + ("1" if state[at] == "0" else "0") + state[at + 1 :]
        with pytest.raises(StoreRefused) as refused:
            proposals.check_state(desk.store, session, other)
        assert refused.value.refusal.code == "CONFLICT"


@pytest.mark.parametrize("ending", ["publish", "discard"])
def test_the_draft_expected_is_compared_where_a_state_is_given_too(
    opens: Opens, ending: str
) -> None:
    desk = opens()
    earlier = desk.change(set_("members", "/label", "Readers"))
    desk.change(set_("members", "/label", "People"))
    refused: list[Any] = []
    state = desk.page().state
    desk.draft = earlier
    for given in (None, state):
        with pytest.raises(StoreRefused) as found:
            desk.publish(given) if ending == "publish" else desk.discard(given)
        refused.append(found.value.refusal)
    assert refused[0] == refused[1]
    assert desk.store.db.open_session_of("lib") is not None


@pytest.mark.parametrize("ending", ["publish", "discard"])
def test_a_take_over_changes_nothing_listed_and_not_the_state(opens: Opens, ending: str) -> None:
    desk = busy(opens)
    page = desk.page()
    bea = "operator:bea"
    taken = sessions.take_over(desk.store, "lib", bea, session=page.session, expected=page.draft)
    assert desk.page() == page
    # The handle comes first: the earlier holder's is refused at the right state too.
    refused: list[Any] = []
    for state in (page.state, "sha256:" + "0" * 64):
        with pytest.raises(StoreRefused) as found:
            desk.publish(state)
        refused.append(found.value.refusal)
    assert refused[0] == refused[1]
    given = (desk.store, "lib", taken.handle, page.draft, bea)
    if ending == "publish":
        sessions.publish(*given, state=page.state, registry=REGISTRY)
        rows = desk.store.db.connection.execute(
            "SELECT id, decided_by FROM proposals WHERE status = 'accepted'"
        )
        # Accepted by whoever published, not by whoever opened the session.
        assert dict(rows.fetchall()) == {item.id: bea for item in page.accepted} != {}
    else:
        sessions.discard(*given, state=page.state)
    audited = "SELECT action, actor FROM audit ORDER BY id DESC LIMIT 1"
    assert desk.store.db.connection.execute(audited).fetchone() == (ending, bea)
    assert desk.store.db.open_session_of("lib") is None


@pytest.mark.parametrize("ending", ["grows", "shrinks"])
def test_proposals_that_moved_under_the_same_draft_while_they_were_replayed_refuse_the_page(
    opens: Opens, monkeypatch: pytest.MonkeyPatch, ending: str
) -> None:
    desk = shelved(opens)
    first, second = (
        desk.propose("members", N, remove=True, evidence=f"Reason {n}") for n in (1, 2)
    )
    desk.change(accept(first))
    draft = desk.draft
    real = changes.held

    def moved(*given: Any) -> Any:
        if ending == "shrinks":
            edited_away(desk, first)
        else:
            desk.change(set_("members", N, 2), accept(second))
        assert desk.draft == draft
        return real(*given)

    monkeypatch.setattr(changes, "held", moved)
    with pytest.raises(StoreRefused) as refused:
        draft_changes(desk.store, "lib", draft)
    assert refused.value.refusal.code == "CONFLICT"


@dataclass
class Waiting:
    """A session listed while an erasure's redaction waited, which ran then: the draft and the
    proposals decided in it are as they were."""

    desk: Desk
    read: Read
    page: DraftChanges
    numbers: list[int]


@pytest.fixture
def waiting(opens: Opens, library: Library) -> Waiting:
    """Three proposals accepted, the first of which quotes the person erased: a state that no order
    of operations gives (``set_aside``), and that the state still tells apart."""
    desk, [read, *_] = peopled(opens, library)
    desk.discard()
    assert not erase(desk.store, "lib", "members", [read.person], ADA).redacted
    desk = reopened(desk)
    numbers = [desk.propose("books", value=said(read.person))]
    numbers += [desk.propose(table) for table in ("loans", "members")]
    with set_aside(desk.store):
        desk.change(*(accept(number) for number in numbers))
    return Waiting(desk, read, desk.page(), numbers)


@pytest.mark.parametrize("reader", ["publish", "discard", "next page"])
@pytest.mark.parametrize("now", ["shrinks", "grows"])
def test_a_redaction_that_waited_moves_the_state_when_it_runs(
    waiting: Waiting, monkeypatch: pytest.MonkeyPatch, now: str, reader: str
) -> None:
    """It rewrites what a proposal proposes, so that the draft no longer holds it, or, where the
    draft was edited to the words it leaves, holds it from then on."""
    desk, numbers = waiting.desk, waiting.numbers
    if now == "grows":
        desk.change(set_("books", "/definition", said(MARK)))
    held = {"shrinks": numbers, "grows": numbers[1:]}
    total = desk.page().total
    # The first page ends after the first proposal accepted.
    monkeypatch.setattr(changes, "MAX_CHANGES_ITEMS", total + 1)
    page = desk.page()
    assert [item.id for item in page.accepted] == held[now][:1]
    assert page.next is not None
    draft, before = desk.draft, statuses(desk.store)
    waiting.read.query.release()
    assert desk.store.waiting_redactions("lib") == []
    with pytest.raises(StoreRefused) as refused:
        readers(desk, page.next)[reader]()
    assert refused.value.refusal.code == "CONFLICT"
    assert statuses(desk.store) == before
    # Listed again, it is published as it is listed.
    monkeypatch.setattr(changes, "MAX_CHANGES_ITEMS", MAX_CHANGES_ITEMS)
    again = desk.page()
    assert (again.draft, again.changes) == (draft, desk.page().changes)
    assert [item.id for item in again.accepted] == held["shrinks" if now == "grows" else "grows"]
    assert again.state != page.state
    desk.publish(again.state)
    marked = [number for number, status in statuses(desk.store).items() if status == "accepted"]
    assert marked == [item.id for item in again.accepted]


@pytest.mark.parametrize("when", ["before the replay", "after it", "as they are marked"])
@pytest.mark.parametrize("what", ["a redaction", "a rejection"])
def test_a_publish_whose_state_moves_while_it_reads_the_proposals_is_refused(
    waiting: Waiting, monkeypatch: pytest.MonkeyPatch, what: str, when: str
) -> None:
    """Neither takes the dataset's slot. The state is compared again as the proposals are
    marked: without a state, the publish marks what it read."""
    desk, page = waiting.desk, waiting.page
    if what == "a rejection":
        # The draft no longer holds it, which is what may be rejected.
        desk.change(set_("books", "/definition", "Else"))
        page = desk.page()
    real = sessions.holding
    moved: list[int] = []

    def move() -> None:
        moved.append(1)
        if what == "a redaction":
            waiting.read.query.release()
        else:
            reject_proposal(desk.store, "lib", waiting.numbers[0], ADA)

    def holding(*given: Any) -> set[int]:
        if when == "before the replay":
            move()
        found = real(*given)
        if when == "after it":
            move()
        return found

    marking = desk.store.db.transaction

    def transaction() -> Any:
        if when == "as they are marked" and not moved:
            move()
        return marking()

    monkeypatch.setattr(sessions, "holding", holding)
    monkeypatch.setattr(desk.store.db, "transaction", transaction)
    latest = desk.store.latest("lib")
    with pytest.raises(StoreRefused) as refused:
        desk.publish(page.state)
    assert refused.value.refusal.code == "CONFLICT"
    assert moved
    assert "accepted" not in statuses(desk.store).values()
    assert desk.store.latest("lib") == latest
    assert desk.store.db.open_session_of("lib") is not None
    monkeypatch.setattr(sessions, "holding", real)
    desk.publish(desk.page().state)
    assert statuses(desk.store)[waiting.numbers[1]] == "accepted"


@pytest.mark.parametrize("ending", ["publish", "discard"])
def test_the_state_is_compared_once_the_slot_is_held(
    opens: Opens, monkeypatch: pytest.MonkeyPatch, ending: str
) -> None:
    """A session that moves just before the slot is taken is not ended by an earlier listing."""
    desk = shelved(opens)
    proposal = desk.propose("members", N, remove=True)
    desk.change(remove("members", N))
    draft, state = desk.draft, desk.page().state
    real = desk.store.exclusive
    moved: list[int] = []

    def exclusive(dataset: str, kind: Any) -> Any:
        if not moved:
            moved.append(1)
            desk.change(set_("members", N, 2), accept(proposal))
            assert desk.draft == draft
        return real(dataset, kind)

    monkeypatch.setattr(desk.store, "exclusive", exclusive)
    with pytest.raises(StoreRefused) as refused:
        desk.publish(state) if ending == "publish" else desk.discard(state)
    assert refused.value.refusal.code == "CONFLICT"
    assert moved
    assert desk.store.db.open_session_of("lib") is not None


def test_without_a_state_a_publish_accepts_what_the_draft_holds_then_listed_or_not(
    opens: Opens,
) -> None:
    """What an operator who gives none permits (D463)."""
    desk = shelved(opens)
    proposal = desk.propose("members", N, remove=True)
    desk.change(remove("members", N))
    listed = desk.page()
    desk.change(set_("members", N, 2), accept(proposal))
    assert (listed.draft, listed.accepted) == (desk.draft, [])
    desk.publish()
    assert statuses(desk.store) == {proposal: "accepted"}


def published_marks(desk: Desk, at: Path) -> Marks:
    """What a publish marks now, of the open proposals: done on a copy of the store. The
    redactions that wait are taken out of it, as no query holds them off there."""
    desk.store.db.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    shutil.copytree(desk.store.root, at)
    copied = sqlite3.connect(at / desk.store.db.path.relative_to(desk.store.root))
    copied.execute("DELETE FROM pending_redactions")
    copied.commit()
    copied.close()
    copy = Store(at, clock=ticking_clock())
    try:
        before = statuses(copy)
        opened = sessions.take_over(copy, "lib", ADA)
        sessions.publish(copy, "lib", opened.handle, desk.draft, ADA, registry=REGISTRY)
        after = statuses(copy)
    finally:
        copy.close()
        shutil.rmtree(at)
    return {number: status for number, status in after.items() if status != before[number]}


@pytest.mark.parametrize("seed", range(3))
def test_two_moments_of_one_state_list_the_same_and_a_publish_of_either_marks_the_same(
    opens: Opens, library: Library, tmp_path: Path, seed: int
) -> None:
    """A walk through a session's moves on two members: remove, set, accept, accept what the draft
    holds already, reject, and take over; and, of each of three people whom some proposals quote,
    an erasure whose redaction waits, between two sessions, and the redaction, in one. Moves the
    store refuses are left out, but an accept while a redaction waits, which is made with its row
    set aside (``set_aside``)."""
    edits = (LISTED, set_("members", N, 1), set_("books", N, 1))
    desk, people = peopled(opens, library, *edits)
    open_: dict[str, list[int]] = {
        table: [
            *(desk.propose(table, N, remove=True, evidence=f"Reason {n}") for n in range(6)),
            *(desk.propose(table, N, value=said(name)) for name in PEOPLE),
        ]
        for table in ("members", "books")
    }
    asked: list[Read] = []
    erased: list[Read] = []
    ran = moved = 0
    draw = random.Random(seed)
    seen: dict[str, tuple[DraftChanges, Marks]] = {}
    accepted: dict[str, set[tuple[int, ...]]] = {}
    again = 0
    for _ in range(160):
        table = draw.choice(sorted(open_))
        number = draw.choice(open_[table])
        moves = ["remove", "set", "accept", "over", "reject", "take over", "erase", "redact"]
        move = draw.choice(moves)
        text = draw.choice([2, said(MARK), said(draw.choice(PEOPLE))])
        try:
            if move == "remove":
                desk.change(remove(table, N))
            elif move == "set":
                desk.change(set_(table, N, text))
            elif move == "accept":
                with set_aside(desk.store):
                    desk.change(accept(number))
            elif move == "over":
                with set_aside(desk.store):
                    desk.change(set_(table, N, text), accept(number))
            elif move == "reject":
                reject_proposal(desk.store, "lib", number, ADA)
            elif move == "erase":
                if not people:
                    continue
                desk.discard()
                erased.append(people.pop(0))
                asked.append(erased[-1])
                assert not erase(desk.store, "lib", "members", [erased[-1].person], ADA).redacted
                desk = reopened(desk)
            elif move == "redact":
                if not erased:
                    continue
                read = erased.pop(draw.randrange(len(erased)))
                # A redaction waits for every query of a release withdrawn before it, so that of
                # the first erasure whose query goes on, and all after it, still wait.
                done = asked.index(erased[0]) if erased else len(asked)
                # One that quotes a person whose redaction runs now, or whose query has ended.
                runs = [PEOPLE.index(found.person) for found in asked[ran:done] or [read]]
                quoting = [
                    (each, numbers[at - len(PEOPLE)])
                    for each, numbers in open_.items()
                    for at in runs
                    if statuses(desk.store)[numbers[at - len(PEOPLE)]] == "open"
                    and numbers[at - len(PEOPLE)] not in {item.id for item in desk.page().accepted}
                ]
                if quoting and (draw.random() < 0.5 or not (people or erased or moved)):
                    # A draft that holds what quotes the person: too rare to wait for.
                    where, number = draw.choice(quoting)
                    with set_aside(desk.store):
                        desk.change(set_(where, N, text), accept(number))
                before = desk.page()
                read.query.release()
                after = desk.page()
                assert len(desk.store.waiting_redactions("lib")) == len(asked) - done
                moved += before.accepted != after.accepted
                assert (before.state != after.state) == (done > ran)
                ran = done
                assert before.changes == after.changes
            else:
                desk.opened = sessions.take_over(desk.store, "lib", ADA)
        except (StoreRefused, EditRefused):
            continue
        page = desk.page()
        assert page.next is None
        listed = tuple(item.id for item in page.accepted)
        accepted.setdefault(page.draft, set()).add(listed)
        if page.draft == page.base:
            continue
        again += page.state in seen
        marks = published_marks(desk, tmp_path / "copy")
        assert marks == dict.fromkeys(listed, "accepted")
        assert seen.setdefault(page.state, (page, marks)) == (page, marks)
    # The walk comes back to a state, and to a draft that by itself does not name what is accepted.
    assert again > 10
    assert max(len(found) for found in accepted.values()) > 3
    # Every redaction ran in a session, and one of them, at least, changed what its draft holds.
    assert (people, erased, ran) == ([], [], len(PEOPLE))
    assert moved


# --- The lock, the pins and the store as it was ---------------------------------------------------


def test_a_page_writes_nothing(opens: Opens, monkeypatch: pytest.MonkeyPatch) -> None:
    desk = busy(opens)
    monkeypatch.setattr(changes, "MAX_CHANGES_ITEMS", 2)

    def state() -> tuple[list[str], set[str]]:
        store = desk.store
        return list(store.db.connection.iterdump()), set(store.blobs.digests())

    before = state()
    assert len(desk.pages()) > 5
    assert state() == before
    assert not desk.store.pinned


def test_the_store_s_lock_is_free_while_the_releases_are_compared_and_proposals_replayed(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = busy(opens)
    met: list[str] = []

    def free(name: str) -> None:
        taken: list[bool] = []

        def take() -> None:
            taken.append(desk.store.lock.acquire(timeout=5))
            if taken[0]:
                desk.store.lock.release()

        other = threading.Thread(target=take)
        other.start()
        other.join()
        assert taken == [True], name
        met.append(name)

    for name in ("compared", "held", "_flags", "shown"):
        real = getattr(changes, name)

        def probed(*given: Any, _real: Any = real, _name: str = name) -> Any:
            free(_name)
            return _real(*given)

        monkeypatch.setattr(changes, name, probed)
    holds = proposals.holds

    def replayed(*given: Any) -> bool:
        free("holds")
        return holds(*given)

    monkeypatch.setattr(proposals, "holds", replayed)
    desk.page()
    assert set(met) == {"compared", "held", "_flags", "shown", "holds"}


@pytest.mark.parametrize("read", ["session_state", "open_decisions", "session_decisions"])
def test_nothing_changes_the_session_between_its_state_and_its_decisions(
    opens: Opens, monkeypatch: pytest.MonkeyPatch, read: str
) -> None:
    """They are one moment's: a change sent meanwhile waits for the store's lock."""
    desk = shelved(opens)
    proposal = desk.propose("members", N, remove=True)
    desk.change(remove("members", N))
    draft, before = desk.draft, desk.page()
    assert before.accepted == []
    reader: Any = changes if read == "session_state" else desk.store.db
    real = getattr(reader, read)
    sent: list[threading.Thread] = []

    def meanwhile(*given: Any) -> Any:
        if not sent:
            edits = (set_("members", N, 2), accept(proposal))
            sent.append(threading.Thread(target=desk.change, args=edits))
            sent[0].start()
            sent[0].join(timeout=1)
        return real(*given)

    monkeypatch.setattr(reader, read, meanwhile)
    assert draft_changes(desk.store, "lib", draft) == before
    sent[0].join()
    after = desk.page()
    assert (after.draft, [item.id for item in after.accepted]) == (draft, [proposal])
    assert after.state != before.state


def test_the_state_is_read_as_one_moment(opens: Opens, monkeypatch: pytest.MonkeyPatch) -> None:
    """Whoever asks for it, the store's lock is held from its first read to its last."""
    desk = busy(opens)
    session = desk.store.db.open_session_of("lib")
    assert session is not None
    free: list[bool] = []

    def take() -> None:
        free.append(desk.store.lock.acquire(blocking=False))
        if free[-1]:
            desk.store.lock.release()

    for holder, name in ((desk.store.db, "open_decisions"), (desk.store, "waiting_redactions")):
        real = getattr(holder, name)

        def read(given: Any, _real: Any = real) -> Any:
            other = threading.Thread(target=take)
            other.start()
            other.join()
            return _real(given)

        monkeypatch.setattr(holder, name, read)
    proposals.session_state(desk.store, session)
    assert free == [False, False]


def test_a_session_ended_and_swept_while_its_page_is_made_is_still_readable(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both releases are pinned: a discard after the page's first reads deletes nothing of them."""
    desk = opens()
    desk.change(set_("books.genre", "/fields/missing_codes", {"cs": "UNKNOWN"}))
    expected = desk.page()
    real = changes.compared
    contents = changes._contents  # pyright: ignore[reportPrivateUsage]
    ended: list[int] = []

    def discarded(store: Store, release: str) -> changes.Contents:
        if not ended:
            for pinned in (desk.opened.base, desk.draft):
                blobs = desk.store.manifest(pinned).blobs()
                assert {pinned.removeprefix("sha256:"), *blobs} <= desk.store.pinned.keys()
            desk.discard()
            desk.store._manifests.clear()  # pyright: ignore[reportPrivateUsage]
            desk.store._descriptors.clear()  # pyright: ignore[reportPrivateUsage]
            ended.append(1)
        return contents(store, release)

    monkeypatch.setattr(changes, "_contents", discarded)
    assert draft_changes(desk.store, "lib", expected.draft) == expected
    assert ended
    assert real is changes.compared
    # The pins gone, the draft is swept.
    assert not desk.store.blobs.exists(expected.draft.removeprefix("sha256:"))


@pytest.mark.parametrize("ending", ["publish", "discard", "reopen", "edit"])
def test_accepted_proposals_of_a_session_that_moved_are_refused_not_left_out(
    opens: Opens, monkeypatch: pytest.MonkeyPatch, ending: str
) -> None:
    """Published, the proposals are no longer open: a list read then would lack them."""
    desk = busy(opens)
    draft = desk.draft
    real = changes.held

    def moved(*given: Any) -> Any:
        if ending == "publish":
            desk.publish()
        elif ending == "edit":
            desk.change(set_("books", "/label", "Volumes"))
        else:
            desk.discard()
        if ending == "reopen":
            again = sessions.open_session(desk.store, "lib", ADA)
            with desk.store.db.transaction() as db:
                db.execute("UPDATE sessions SET draft = ? WHERE id = ?", (draft, again.session))
        return real(*given)

    monkeypatch.setattr(changes, "held", moved)
    with pytest.raises(StoreRefused) as refused:
        draft_changes(desk.store, "lib", draft)
    code = "NO_SESSION" if ending in ("publish", "discard") else "CONFLICT"
    assert refused.value.refusal.code == code
