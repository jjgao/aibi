"""Erasure (SPEC §12.2, D223): after a re-import without a person's rows, no blob and no page of
the app DB holds their key, nothing else is erased (not the people linked to them), a query
still running on a withdrawn release, or a reader of the app DB, holds off the redaction until
it ends, and what fails after the withdrawals is finished later."""

import json
import re
import sqlite3
import threading
from collections.abc import Mapping
from pathlib import Path
from time import monotonic
from typing import Any

import pytest
from pydantic import JsonValue

import aibi
from aibi.core.engine import build
from aibi.core.schema.curation import ChangeRequest, ProposalInput
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.pack_api import Pack, PackManifest, PackRegistry, Proposal
from aibi.core.store import parquet, sessions
from aibi.core.store.build import BuildRefused, Layout
from aibi.core.store.erasure import Erased, _Person, erase  # pyright: ignore[reportPrivateUsage]
from aibi.core.store.manifest import hex_of
from aibi.core.store.proposals import (
    ProposersRun,
    propose_descriptor,
    reject_proposal,
    reject_proposals,
    run_proposers,
)
from aibi.core.store.redaction import MARK, Terms
from aibi.core.store.sources import TypedSource
from aibi.core.store.store import CHECKPOINT_RETRY, Pin, Store, StoreRefused

Library = Any
KEY = "m-17"


def _without_the_member(
    store: Store, library: Library, descriptors: list[Descriptor] | None = None
) -> str:
    """The library re-imported without m-17 and their loans, published as the next label."""
    members = b"\n".join(line for line in library.members.split(b"\n") if KEY.encode() not in line)
    loans = [loan for loan in library.loans if KEY not in loan]
    with store.pin() as pin:
        built = store.import_release(
            pin,
            "lib",
            library.descriptors() if descriptors is None else descriptors,
            library.sources(members=members, loans=loans),
            library.layouts,
        )
        store.publish("lib", built.manifest.hash, "operator:ada")
    return built.manifest.hash


def _mention(store: Store, manifest: str) -> None:
    """A proposal and an audit entry that name the member."""
    with store.db.transaction() as db:
        store.db.add_proposal(
            db,
            dataset="lib",
            release=manifest,
            descriptor="members.member_id",
            pointer="/fields/label",
            value={"note": f"as {KEY} said", KEY: 17},
            proposer="agent:helper",
            evidence=f"row {KEY}; not m-170",
            at=store.now(),
        )
        store.db.audit(db, store.now(), "lib", "operator:ada", "note", {"about": KEY})


def _note(store: Store, detail: JsonValue) -> None:
    with store.db.transaction() as db:
        store.db.audit(db, store.now(), "lib", "operator:ada", "note", detail)


def _propose(store: Store, manifest: str, pointer: str, value: JsonValue, evidence: str) -> None:
    with store.db.transaction() as db:
        store.db.add_proposal(
            db,
            dataset="lib",
            release=manifest,
            descriptor="books.genre",
            pointer=pointer,
            value=value,
            proposer="agent:helper",
            evidence=evidence,
            at=store.now(),
        )


def _details(store: Store, action: str) -> list[JsonValue]:
    rows = store.db.connection.execute(
        "SELECT detail FROM audit WHERE action = ? ORDER BY id", (action,)
    )
    return [json.loads(row[0]) for row in rows]


def _proposals(store: Store) -> list[tuple[str, JsonValue, str]]:
    rows = store.db.connection.execute("SELECT pointer, value, evidence FROM proposals ORDER BY id")
    return [(pointer, json.loads(value), evidence) for pointer, value, evidence in rows]


def _holds(store: Store, text: str) -> list[str]:
    """Where the store still holds ``text``: blobs as stored and as decoded, and the app DB's
    files, the write-ahead log included."""
    token = re.compile(rb"(?<![0-9A-Za-z])" + re.escape(text.encode()) + rb"(?![0-9A-Za-z])")
    found: list[str] = []
    for digest in store.blobs.digests():
        data = store.blobs.read(digest)
        if token.search(data):
            found.append(f"blob {digest}")
        try:
            columns = parquet.read(data)
        except Exception:
            continue
        if any(token.search(json.dumps(column.values, default=str).encode()) for column in columns):
            found.append(f"table {digest}")
    for path in Path(store.db.path).parent.glob("app.db*"):
        if token.search(path.read_bytes()):
            found.append(path.name)
    return found


def test_an_erased_person_is_left_nowhere(store: Store, library: Library, imported: str) -> None:
    _mention(store, imported)
    latest = _without_the_member(store, library)
    deleted: list[str] = []
    erased = erase(store, "lib", "members", [KEY], "operator:ada", uploads=deleted.append)
    assert erased.withdrawn == (1,)
    assert erased.redacted
    assert deleted == ["lib"]
    assert _holds(store, KEY) == []
    assert store.resolve("lib").manifest == latest
    assert store.resolve("lib", 1).status == "withdrawn"
    [(value, evidence)] = store.db.connection.execute(
        "SELECT value, evidence FROM proposals"
    ).fetchall()
    assert evidence == f"row {MARK}; not m-170"  # only whole tokens are erased
    assert MARK in value
    [(detail,)] = store.db.connection.execute(
        "SELECT detail FROM audit WHERE action = 'erase'"
    ).fetchall()
    assert KEY not in detail
    # Only the person's terms go: the books they borrowed, and the labels, stay.
    details = [row[0] for row in store.db.connection.execute("SELECT detail FROM audit")]
    assert any('"label":2' in detail for detail in details)
    assert _holds(store, "b-1")


def test_erasure_waits_for_a_re_import_without_the_person(store: Store, imported: str) -> None:
    with pytest.raises(StoreRefused) as refused:
        erase(store, "lib", "members", [KEY], "operator:ada")
    assert refused.value.refusal.code == "ERASURE_BLOCKED"


def test_a_query_that_pins_the_release_holds_off_the_redaction(
    store: Store, library: Library, imported: str
) -> None:
    _mention(store, imported)
    _without_the_member(store, library)
    query = store.pin()
    query.manifest(imported)
    erased = erase(store, "lib", "members", [KEY], "operator:ada")
    assert not erased.redacted
    assert store.load(imported).rows("members").cell(1, "member_id").value == KEY
    query.release()
    assert _holds(store, KEY) == []


def test_a_redaction_left_waiting_runs_when_the_store_opens_again(
    tmp_path: Path, library: Library
) -> None:
    root = tmp_path / "data"
    store = Store(root)
    with store.pin() as pin:
        built = store.import_release(
            pin, "lib", library.descriptors(), library.sources(), library.layouts
        )
        store.publish("lib", built.manifest.hash, "operator:ada")
    _mention(store, built.manifest.hash)
    _without_the_member(store, library)
    query = store.pin()
    query.manifest(built.manifest.hash)
    assert not erase(store, "lib", "members", [KEY], "operator:ada").redacted
    store.close()  # the process ends, and its pins with it
    reopened = Store(root)
    try:
        assert _holds(reopened, KEY) == []
    finally:
        reopened.close()


def test_the_keys_of_the_rows_below_the_person_are_erased_as_whole_values(
    store: Store, library: Library, imported: str
) -> None:
    """m-17's loans are 2 and 3: those numbers go where they are whole values, and stay in prose,
    in JSON Pointers and in the erasure's own counts."""
    _propose(store, imported, "/fields/permissible_values/values/2/label", {"min": 3}, "page 2")
    _propose(store, imported, "/fields/label", ["2", 2.0, 4, "loan 3", True], "3")
    _note(store, {"rows": 3, "text": "chapter 2 of m-17", "loan": [2]})
    _without_the_member(store, library)
    erased = erase(store, "lib", "members", [KEY], "operator:ada")
    assert erased.terms == 3  # m-17, and the loans 2 and 3
    assert _proposals(store) == [
        ("/fields/permissible_values/values/2/label", {"min": MARK}, "page 2"),
        ("/fields/label", [MARK, MARK, 4, "loan 3", True], MARK),
    ]
    assert _details(store, "note") == [
        {"loan": [MARK], "rows": MARK, "text": f"chapter 2 of {MARK}"}
    ]
    assert _details(store, "erase") == [
        {"mode": "withdraw", "table": "members", "terms": 3, "withdrawn": [1]}
    ]


def test_the_person_s_values_in_identifier_columns_are_erased(
    store: Store, library: Library
) -> None:
    def named(descriptors: list[Descriptor]) -> list[Descriptor]:
        return [
            build.column("members.name", "string", identifier=True)
            if descriptor.id == "members.name"
            else descriptor
            for descriptor in descriptors
        ]

    with store.pin() as pin:
        built = store.import_release(
            pin, "lib", named(library.descriptors()), library.sources(), library.layouts
        )
        store.publish("lib", built.manifest.hash, "operator:ada")
    _note(store, {"about": "Grace Hopper", "not": "Ada"})
    _without_the_member(store, library, named(library.descriptors()))
    assert erase(store, "lib", "members", [KEY], "operator:ada").terms == 4
    assert _details(store, "note") == [{"about": f"{MARK} Hopper", "not": "Ada"}]


def test_labels_and_the_erasure_s_own_entry_are_kept_when_they_equal_a_term(
    store: Store, library: Library, imported: str
) -> None:
    with store.pin() as pin:
        pin.manifest(imported)
        assert store.publish("lib", imported, "operator:ada") == 2  # 2 is also a loan of m-17
    _without_the_member(store, library)
    erased = erase(store, "lib", "members", [KEY], "operator:ada")
    assert erased.withdrawn == (1, 2)
    assert [detail["labels"] for detail in _details(store, "withdraw")] == [[1, 2]]  # type: ignore[index]
    assert [detail["label"] for detail in _details(store, "publish")] == [1, 2, 3]  # type: ignore[index]
    assert _details(store, "erase") == [
        {"mode": "withdraw", "table": "members", "terms": 3, "withdrawn": [1, 2]}
    ]


def _publish_shelf(
    store: Store,
    holds: tuple[tuple[str, str], ...],
    *,
    members: tuple[str, ...] | None = None,
    books: tuple[str, ...] = ("b-1", "b-2"),
    status: str = "asserted",
) -> None:
    """Members (those holding a book unless ``members`` are given), ``books``, and a link table
    of the books each member holds, keyed by both, with relationships of ``status``."""

    def source(name: str) -> dict[str, Any]:
        return {"kind": "sheet", "name": name, "original_name": name}

    descriptors = [
        build.dataset(),
        build.table("members", ["member_id"], source=source("members")),
        build.column("members.member_id", "string", identifier=True),
        build.table("books", ["book_id"], source=source("books")),
        build.column("books.book_id", "string"),
        build.table("holds", ["member_id", "book_id"], role="link", source=source("holds")),
        build.column("holds.member_id", "string"),
        build.column("holds.book_id", "string"),
        build.relationship("holds", ["member_id"], "members", role="member", status=status),
        build.relationship("holds", ["book_id"], "books", role="book", status=status),
    ]
    if members is None:
        members = tuple(sorted({member for member, _ in holds}))
    sources = {
        "members": TypedSource(("member_id",), tuple((member,) for member in members)),
        "books": TypedSource(("book_id",), tuple((book,) for book in books)),
        "holds": TypedSource(("member_id", "book_id"), holds),
    }
    layouts = {
        "members": Layout("members", (("member_id", "member_id"),)),
        "books": Layout("books", (("book_id", "book_id"),)),
        "holds": Layout("holds", (("member_id", "member_id"), ("book_id", "book_id"))),
    }
    with store.pin() as pin:
        built = store.import_release(pin, "lib", descriptors, sources, layouts)
        store.publish("lib", built.manifest.hash, "operator:ada")


def test_a_link_table_s_foreign_key_to_a_row_not_the_person_s_is_no_term(store: Store) -> None:
    _publish_shelf(store, (("m-1", "b-1"), (KEY, "b-2")))
    _note(store, {"book": "b-2", "member": KEY})
    _publish_shelf(store, (("m-1", "b-1"),))
    assert erase(store, "lib", "members", [KEY], "operator:ada").terms == 1
    assert _details(store, "note") == [{"book": "b-2", "member": MARK}]


def test_an_orphan_s_foreign_key_to_a_row_not_the_person_s_is_no_term(store: Store) -> None:
    """The hold left behind names neither its member nor its book in the second release: its
    member is the person, so it is theirs, but its book is no one's there."""
    _publish_shelf(store, (("m-1", "b-1"), (KEY, "b-2")))
    _note(store, {"book": "b-2", "member": KEY})
    left = (("m-1", "b-1"), (KEY, "b-2"))
    _publish_shelf(store, left, members=("m-1",), books=("b-1",), status="proposed")
    _publish_shelf(store, (("m-1", "b-1"),))
    erased = erase(store, "lib", "members", [KEY], "operator:ada")
    assert (erased.withdrawn, erased.terms) == ((1, 2), 1)
    assert _details(store, "note") == [{"book": "b-2", "member": MARK}]


def test_erasure_is_refused_while_a_session_is_open_on_the_dataset(
    store: Store, library: Library, imported: str
) -> None:
    with store.db.transaction() as db:
        store.db.open_session(db, "lib", "h" * 64, imported, store.now(), "operator:ada")
    _without_the_member(store, library)
    with pytest.raises(StoreRefused) as refused:
        erase(store, "lib", "members", [KEY], "operator:ada")
    assert refused.value.refusal.code == "ERASURE_BLOCKED"
    assert store.resolve("lib", 1).status == "published"


def _erased_while_read(
    store: Store, library: Library, imported: str, *, background: bool = False
) -> tuple[int, Pin]:
    """A proposal that names the member, then their erasure, whose redaction a query on the
    withdrawn release holds off: the proposal's id, and the query's pin (a tool call's, with
    ``background``)."""
    _propose(store, imported, "/label", f"Genre, as {KEY} said", "page 2")
    _without_the_member(store, library)
    query = store.pin(background=background)
    query.manifest(imported)
    assert not erase(store, "lib", "members", [KEY], "operator:ada").redacted
    return store.db.proposals("lib")[0].id, query


def _genre(store: Store) -> str:
    """The genre column's label in the latest release."""
    latest = store.latest("lib")
    assert latest is not None
    return {d.id: d.label for d in store.descriptors(latest.manifest)}["books.genre"]


def _accept(proposal: int) -> ChangeRequest:
    return ChangeRequest.model_validate({"edits": [{"op": "accept", "proposal": proposal}]})


RELABEL = {"op": "set", "descriptor": "books", "pointer": "/label", "value": "Books"}


@pytest.mark.parametrize("beside", ["alone", "after a set", "with another accept"])
def test_no_proposal_is_accepted_until_the_erasure_s_redaction_has_rewritten_it(
    store: Store, library: Library, imported: str, beside: str
) -> None:
    proposal, query = _erased_while_read(store, library, imported)
    _propose(store, imported, "/fields/ontology", None, "page 3")
    other = store.db.proposals("lib")[1].id
    opened = sessions.open_session(store, "lib", "operator:ada")
    accept: dict[str, JsonValue] = {"op": "accept", "proposal": proposal}
    given = {
        "alone": [accept],
        "after a set": [RELABEL, accept],
        "with another accept": [accept, {"op": "accept", "proposal": other}],
    }[beside]
    with pytest.raises(StoreRefused) as refused:
        sessions.change(
            store,
            "lib",
            opened.handle,
            opened.draft,
            ChangeRequest.model_validate({"edits": given}),
            "operator:ada",
        )
    assert refused.value.refusal.code == "DATASET_BUSY"
    # An edit that reads no proposal is not held up, and starts from the draft the refusal left.
    edits = ChangeRequest.model_validate({"edits": [RELABEL]})
    draft = sessions.change(store, "lib", opened.handle, opened.draft, edits, "operator:ada")
    query.release()
    draft = sessions.change(store, "lib", opened.handle, draft, _accept(proposal), "operator:ada")
    sessions.publish(store, "lib", opened.handle, draft, "operator:ada")
    assert _genre(store) == f"Genre, as {MARK} said"
    assert _holds(store, KEY) == []


def test_a_redaction_that_nothing_holds_off_runs_before_a_proposal_is_accepted(
    store: Store, library: Library, imported: str
) -> None:
    """The erasure committed and its upload hook faulted, so it ended before its redaction ran:
    no reader is left to wait for."""
    _propose(store, imported, "/label", f"Genre, as {KEY} said", "page 2")
    _without_the_member(store, library)
    with pytest.raises(RuntimeError, match="broken"):
        erase(store, "lib", "members", [KEY], "operator:ada", uploads=_faulting)
    opened = sessions.open_session(store, "lib", "operator:ada")
    assert store.waiting_redactions("lib")
    proposal = store.db.proposals("lib")[0].id
    draft = sessions.change(
        store, "lib", opened.handle, opened.draft, _accept(proposal), "operator:ada"
    )
    sessions.publish(store, "lib", opened.handle, draft, "operator:ada")
    assert _genre(store) == f"Genre, as {MARK} said"
    assert _holds(store, KEY) == []


def test_a_redaction_that_runs_as_the_proposal_is_read_does_not_let_it_through(
    store: Store, library: Library, imported: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The query ends just after the change has read the proposal: whether a redaction waits must
    have been asked before."""
    proposal, query = _erased_while_read(store, library, imported)
    opened = sessions.open_session(store, "lib", "operator:ada")
    real = store.db.proposals

    def read(*args: Any, **given: Any) -> Any:
        found = real(*args, **given)
        query.release()
        return found

    monkeypatch.setattr(store.db, "proposals", read)
    with pytest.raises(StoreRefused) as refused:
        sessions.change(
            store, "lib", opened.handle, opened.draft, _accept(proposal), "operator:ada"
        )
    assert refused.value.refusal.code == "DATASET_BUSY"
    query.release()
    assert _holds(store, KEY) == []


def test_another_dataset_s_waiting_redaction_holds_up_no_proposal(
    store: Store, library: Library, imported: str
) -> None:
    _, query = _erased_while_read(store, library, imported)
    with store.pin() as pin:
        other = store.import_release(
            pin, "annex", library.descriptors(), library.sources(), library.layouts
        )
        store.publish("annex", other.manifest.hash, "operator:ada")
    with store.db.transaction() as db:
        proposal = store.db.add_proposal(
            db,
            dataset="annex",
            release=other.manifest.hash,
            descriptor="books.genre",
            pointer="/label",
            value="Kind",
            proposer="agent:helper",
            evidence="page 2",
            at=store.now(),
        )
    opened = sessions.open_session(store, "annex", "operator:ada")
    sessions.change(store, "annex", opened.handle, opened.draft, _accept(proposal), "operator:ada")
    query.release()


def _reject(store: Store, dataset: str, proposal: int, by_proposer: bool) -> None:
    """Reject ``proposal``, alone or as its proposer's."""
    if by_proposer:
        by = store.db.proposals(dataset, ids=[proposal])[0].proposer
        reject_proposals(store, dataset, "operator:ada", proposer=by)
    else:
        reject_proposal(store, dataset, proposal, "operator:ada")


@pytest.mark.parametrize("by_proposer", [False, True])
def test_a_rejection_succeeds_just_after_the_query_that_held_the_redaction_off_ends(
    store: Store, library: Library, imported: str, by_proposer: bool
) -> None:
    """A tool call's pin is dropped at once and its sweep and redaction are left to the
    housekeeping thread, which the store's lock holds off here: the redaction is due while the
    rejection's transaction is open. The rejection leaves it to that thread."""
    proposal, query = _erased_while_read(store, library, imported, background=True)
    sessions.open_session(store, "lib", "operator:ada")
    with store.lock:
        query.release()
        assert not store.pinned
        _reject(store, "lib", proposal, by_proposer)
        assert store.db.proposals("lib") == []
        assert store.waiting_redactions("lib")
    assert store.housekept(timeout=30)
    assert store.waiting_redactions("lib") == []
    assert _holds(store, KEY) == []


@pytest.mark.parametrize("by_proposer", [False, True])
def test_another_dataset_s_due_redaction_neither_fails_a_rejection_nor_lets_a_held_one_through(
    store: Store, library: Library, imported: str, by_proposer: bool
) -> None:
    """A redaction that is due is run whichever dataset's pin is released, and only another
    dataset's draft can hold an accepted proposal while it waits (D223, D248)."""
    with store.pin() as pin:
        annex = store.import_release(
            pin, "annex", library.descriptors(), library.sources(), library.layouts
        )
        store.publish("annex", annex.manifest.hash, "operator:ada")
    held, other = (
        propose_descriptor(
            store,
            "annex",
            ProposalInput(descriptor="books.genre", pointer="/label", value=value, evidence="p. 2"),
            "agent:helper",
        )
        for value in ("Kind", "Sort")
    )
    _, query = _erased_while_read(store, library, imported, background=True)
    opened = sessions.open_session(store, "annex", "operator:ada")
    sessions.change(store, "annex", opened.handle, opened.draft, _accept(held), "operator:ada")
    with store.lock:
        query.release()
        assert not store.pinned
        if not by_proposer:
            with pytest.raises(StoreRefused) as refused:
                _reject(store, "annex", held, by_proposer)
            assert refused.value.refusal.code == "CONFLICT"
        _reject(store, "annex", other, by_proposer)
        assert [found.id for found in store.db.proposals("annex")] == [held]
        assert store.waiting_redactions("lib")
    assert store.housekept(timeout=30)
    assert store.waiting_redactions("lib") == []


def _shelved(library: Library, genre: str) -> list[Descriptor]:
    """The library's descriptors, its dataset listing the pack ``shelf`` and its genre labelled."""
    return [
        build.dataset(packs=["shelf"])
        if d.kind == "dataset"
        else (d.model_copy(update={"label": genre}) if d.id == "books.genre" else d)
        for d in library.descriptors()
    ]


def _shelf(propose: Any) -> PackRegistry:
    manifest = PackManifest(id="shelf", version="1.0.0", results_version=1, requires_core=">=0")
    return PackRegistry([Pack(manifest=manifest, proposer=propose)], core_version=aibi.__version__)


def _naming_the_member(store: Store, library: Library, *, fuller: bool = False) -> int:
    """A release that holds the member and whose genre label names them; its label. A
    ``fuller`` one has another label, other members and other loans, so that the two share no
    blob that a release without the member does not hold too."""
    genre = f"Genre, as {KEY} wrote" if fuller else f"Genre, as {KEY} said"
    sources = library.sources()
    if fuller:
        extra = library.members + b"m-90,Zed,2019-05-01,33,chess\n"
        sources = library.sources(members=extra, loans=library.loans[:-1])
    with store.pin() as pin:
        built = store.import_release(pin, "lib", _shelved(library, genre), sources, library.layouts)
        return store.publish("lib", built.manifest.hash, "operator:ada")


@pytest.mark.parametrize(
    "withdrawn",
    ["by the erasure", "by hand", "by hand, another by it", "by hand, then another by hand"],
)
def test_what_a_proposer_makes_of_a_release_erased_meanwhile_is_redacted(
    store: Store, library: Library, withdrawn: str
) -> None:
    """A pack's proposer reads a release whose label names the member, and while it works the
    member is re-imported away and erased: the redaction waits until its proposal is recorded,
    whoever withdrew the release it read."""
    if withdrawn == "by hand, another by it":
        _naming_the_member(store, library, fuller=True)
    read = _naming_the_member(store, library)
    others = withdrawn == "by hand, then another by hand"
    erased: list[Erased] = []

    def propose(release: Any) -> list[Proposal]:
        said = release.descriptors["books.genre"].label
        by_hand = withdrawn != "by the erasure"
        if by_hand:
            store.withdraw("lib", read, "operator:ada")
        if others:
            store.withdraw("lib", _naming_the_member(store, library, fuller=True), "operator:ada")
        _without_the_member(store, library, _shelved(library, "Genre"))
        redact_only = withdrawn == "by hand" or others
        erased.append(
            erase(store, "lib", "members", [KEY], "operator:ada", redact_only=redact_only)
        )
        return [Proposal("books.genre", "/definition", f"Called {said}")]

    ran = run_proposers(store, "lib", _shelf(propose))
    assert (len(ran.proposals), ran.skipped) == (1, ())
    assert not erased[0].redacted
    by_it = withdrawn in ("by the erasure", "by hand, another by it")
    assert erased[0].withdrawn == ((1,) if by_it else ())
    assert store.housekept(60)
    assert [value for _, value, _ in _proposals(store)] == [f"Called Genre, as {MARK} said"]
    assert store.waiting_redactions("lib") == []
    assert _holds(store, KEY) == []


@pytest.mark.parametrize("withdrawn", [1, 4])
def test_the_live_releases_are_read_once_however_many_withdrawn_ones_are_asked_of(
    store: Store, library: Library, withdrawn: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every pin's release asks whether the redaction may run, under the store's lock."""
    query = store.pin()
    for number in range(withdrawn):
        with store.pin() as pin:
            labelled = _shelved(library, f"Genre {number}")
            built = store.import_release(pin, "lib", labelled, library.sources(), library.layouts)
            label = store.publish("lib", built.manifest.hash, "operator:ada")
        if number < withdrawn - 1:
            store.withdraw("lib", label, "operator:ada")
        else:
            query.manifest(built.manifest.hash)
    _without_the_member(store, library)
    assert not erase(store, "lib", "members", [KEY], "operator:ada").redacted
    read: list[int] = []
    real = store.referenced

    def counted() -> set[str]:
        read.append(1)
        return real()

    monkeypatch.setattr(store, "referenced", counted)
    assert store.run_pending_redactions() == 0
    assert len(read) == 1
    query.release()
    assert store.waiting_redactions("lib") == []


def test_a_redaction_that_fails_as_the_proposers_end_does_not_fail_the_publish(
    store: Store, library: Library, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The publish has committed: what it answers is its label and what the proposers did."""
    _naming_the_member(store, library)

    def propose(release: Any) -> list[Proposal]:
        _without_the_member(store, library, _shelved(library, "Genre"))
        assert not erase(store, "lib", "members", [KEY], "operator:ada").redacted
        return []

    def full(*args: object) -> None:
        raise sqlite3.OperationalError("database or disk is full")

    opened = sessions.open_session(store, "lib", "operator:ada")
    edits = ChangeRequest.model_validate({"edits": [RELABEL]})
    draft = sessions.change(store, "lib", opened.handle, opened.draft, edits, "operator:ada")
    with monkeypatch.context() as patched:
        patched.setattr("aibi.core.store.store.redaction.redact", full)
        published = sessions.publish(
            store, "lib", opened.handle, draft, "operator:ada", registry=_shelf(propose)
        )
        assert store.housekept(60)
    assert (published.label, published.proposers) == (
        2,
        ProposersRun((), (), release=published.manifest),
    )
    assert len(store.waiting_redactions("lib")) == 1
    with store.pin():
        pass
    assert store.waiting_redactions("lib") == []


def test_the_proposers_pin_the_latest_release_before_it_can_be_withdrawn(
    store: Store, imported: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A withdrawal that comes as the latest release is read waits until it is pinned; it would
    sweep the release otherwise, or let an erasure's redaction run before the proposers read."""
    real = store.latest
    withdrawing = threading.Thread(target=store.withdraw, args=("lib", 1, "operator:ada"))

    def read(dataset: str) -> Any:
        found = real(dataset)
        withdrawing.start()
        withdrawing.join(0.3)
        return found

    with monkeypatch.context() as patched:
        patched.setattr(store, "latest", read)
        ran = run_proposers(store, "lib", PackRegistry([], core_version=aibi.__version__))
    withdrawing.join()
    assert ran.proposals == ()
    assert store.resolve("lib", 1).status == "withdrawn"


def test_a_redaction_that_fails_waits_to_be_run_again(
    store: Store, library: Library, imported: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _mention(store, imported)
    _without_the_member(store, library)

    def full(*args: object) -> None:
        raise sqlite3.OperationalError("database or disk is full")

    with monkeypatch.context() as patched:
        patched.setattr("aibi.core.store.store.redaction.redact", full)
        with pytest.raises(sqlite3.OperationalError):
            erase(store, "lib", "members", [KEY], "operator:ada")
    assert len(store.waiting_redactions("lib")) == 1
    with store.pin():
        pass
    assert store.waiting_redactions("lib") == []
    assert _holds(store, KEY) == []


def test_a_redaction_is_recorded_with_the_withdrawal_it_follows(
    store: Store, library: Library, imported: str
) -> None:
    """Whatever stops the erasure once its transaction has committed, the redaction is recorded."""
    _mention(store, imported)
    _without_the_member(store, library)

    def stopped(manifest: str) -> None:
        raise RuntimeError("stopped")

    store.on_withdraw(stopped)
    with pytest.raises(RuntimeError, match="stopped"):
        erase(store, "lib", "members", [KEY], "operator:ada")
    assert store.resolve("lib", 1).status == "withdrawn"
    assert len(store.waiting_redactions("lib")) == 1


def test_an_erasure_neither_waits_for_housekeeping_that_cannot_start_nor_says_it_redacted(
    store: Store, library: Library, imported: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A tool call's pin on the release with the person, released while the store was busy,
    stays counted where no thread can be had: the erasure goes on, and answers that the
    redaction has not run (D300)."""
    real = threading.Thread.start

    def start(thread: threading.Thread) -> None:
        if thread.name == "aibi-store-housekeeping":
            raise RuntimeError("can't start new thread")
        real(thread)

    monkeypatch.setattr(threading.Thread, "start", start)
    query = store.pin(background=True)
    query.manifest(imported)
    _without_the_member(store, library)
    held, done = threading.Event(), threading.Event()

    def busy() -> None:
        with store.lock:
            held.set()
            done.wait(30)

    holder = threading.Thread(target=busy)
    holder.start()
    try:
        assert held.wait(30)
        query.release()
    finally:
        done.set()
        holder.join(30)
    erased: list[Erased] = []
    erasing = threading.Thread(
        target=lambda: erased.append(erase(store, "lib", "members", [KEY], "operator:ada")),
        daemon=True,
    )
    erasing.start()
    erasing.join(30)
    assert erased, "the erasure still waits"
    assert not erased[0].redacted
    assert store.waiting_redactions("lib")


def test_a_proposal_already_rejected_is_redacted_too(
    store: Store, library: Library, imported: str
) -> None:
    _mention(store, imported)
    reject_proposal(store, "lib", store.db.proposals("lib")[0].id, "operator:ada")
    _without_the_member(store, library)
    assert erase(store, "lib", "members", [KEY], "operator:ada").redacted
    assert _holds(store, KEY) == []


def test_a_query_on_the_new_release_does_not_hold_off_the_redaction(
    store: Store, library: Library, imported: str
) -> None:
    _mention(store, imported)
    latest = _without_the_member(store, library)
    with store.pin() as query:
        query.manifest(latest)
        assert erase(store, "lib", "members", [KEY], "operator:ada").redacted
        assert _holds(store, KEY) == []


def test_a_pin_on_the_withdrawn_manifest_alone_holds_off_the_redaction(
    store: Store, library: Library, imported: str
) -> None:
    _mention(store, imported)
    _without_the_member(store, library)
    with store.pin() as operation:
        operation.add(hex_of(imported))
        assert not erase(store, "lib", "members", [KEY], "operator:ada").redacted
        assert _holds(store, KEY)
    assert _holds(store, KEY) == []


def test_a_reader_of_the_app_db_holds_off_the_redaction_until_it_ends(
    store: Store, library: Library, imported: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _mention(store, imported)
    _without_the_member(store, library)
    reader = sqlite3.connect(store.db.path)
    try:
        reader.execute("BEGIN")
        reader.execute("SELECT count(*) FROM audit").fetchone()
        assert not erase(store, "lib", "members", [KEY], "operator:ada").redacted
        assert _holds(store, KEY)  # the old pages are still in the WAL
    finally:
        reader.close()
    later = monotonic() + CHECKPOINT_RETRY
    monkeypatch.setattr("aibi.core.store.store.monotonic", lambda: later)
    with store.pin():
        pass  # releasing a pin retries the checkpoint, a second later
    assert _holds(store, KEY) == []


def test_a_release_withdrawn_before_is_passed_over(
    store: Store, library: Library, imported: str
) -> None:
    store.withdraw("lib", 1, "operator:ada")  # its blobs are swept
    with store.pin() as pin:
        built = store.import_release(
            pin,
            "lib",
            library.descriptors(),
            library.sources(loans=library.loans[1:]),
            library.layouts,
        )
        store.publish("lib", built.manifest.hash, "operator:ada")
    _without_the_member(store, library)
    assert erase(store, "lib", "members", [KEY], "operator:ada").withdrawn == (2,)


def test_the_person_s_numeric_key_is_erased_from_free_text_too(
    store: Store, library: Library
) -> None:
    """A member's number is the person's; a surrogate key below them stays in prose."""
    number = "104233"
    members = library.members.replace(KEY.encode(), number.encode())
    loans = tuple(tuple(number if v == KEY else v for v in loan) for loan in library.loans)
    with store.pin() as pin:
        built = store.import_release(
            pin, "lib", library.descriptors(), library.sources(members, loans), library.layouts
        )
        store.publish("lib", built.manifest.hash, "operator:ada")
    _propose(store, built.manifest.hash, "/fields/label", "x", f"member {number} asked, twice")
    _note(store, {"text": f"call member {number} about loan 2", "n": 104233, "loan": 2})
    with store.pin() as pin:
        rest = store.import_release(
            pin,
            "lib",
            library.descriptors(),
            library.sources(
                b"\n".join(line for line in members.split(b"\n") if number.encode() not in line),
                tuple(loan for loan in loans if number not in loan),
            ),
            library.layouts,
        )
        store.publish("lib", rest.manifest.hash, "operator:ada")
    assert erase(store, "lib", "members", [number], "operator:ada").terms == 3
    assert _proposals(store) == [("/fields/label", "x", f"member {MARK} asked, twice")]
    assert _details(store, "note") == [
        {"loan": MARK, "n": MARK, "text": f"call member {MARK} about loan 2"}
    ]


def test_a_key_is_typed_by_its_columns_datatypes(store: Store, library: Library) -> None:
    with store.pin() as pin:
        built = store.import_release(
            pin, "lib", library.descriptors(), library.sources(), library.layouts
        )
        store.publish("lib", built.manifest.hash, "operator:ada")
        rest = store.import_release(
            pin,
            "lib",
            library.descriptors(),
            library.sources(loans=[loan for loan in library.loans if loan[0] != 3]),
            library.layouts,
        )
        store.publish("lib", rest.manifest.hash, "operator:ada")
    _note(store, {"loan": 3, "loans": [3, 4]})
    erased = erase(store, "lib", "loans", ["3"], "operator:ada")  # as an operator types it
    assert (erased.withdrawn, erased.terms) == ((1,), 1)
    assert _details(store, "note") == [{"loan": MARK, "loans": [MARK, 4]}]


@pytest.mark.parametrize(
    ("table", "key"),
    [
        ("loans", ["three"]),
        ("loans", [True]),
        ("members", ["m-99"]),
        ("members", [KEY, 1]),
        ("shelves", [KEY]),
    ],
)
def test_a_key_not_of_its_datatypes_or_held_by_no_release_is_refused(
    store: Store, library: Library, imported: str, table: str, key: list[Any]
) -> None:
    _without_the_member(store, library)
    with pytest.raises(StoreRefused) as refused:
        erase(store, "lib", table, key, "operator:ada")
    assert refused.value.refusal.code == "INVALID_KEY"
    assert "redact_only" not in str(refused.value)  # no release is withdrawn
    assert [label.withdrawn for label in store.labels("lib")] == [False, False]
    assert _details(store, "erase") == []


def _without_the_members_table(store: Store, library: Library) -> None:
    """The library re-imported without its members table, and m-17's loans."""
    descriptors = [
        descriptor
        for descriptor in library.descriptors()
        if descriptor.id != "rel:loans.member"
        and descriptor.id != "members"
        and not descriptor.id.startswith("members.")
    ]
    sources = library.sources(loans=[loan for loan in library.loans if KEY not in loan])
    del sources["members"]
    layouts = {name: layout for name, layout in library.layouts.items() if name != "members"}
    with store.pin() as pin:
        built = store.import_release(pin, "lib", descriptors, sources, layouts)
        store.publish("lib", built.manifest.hash, "operator:ada")


def test_a_latest_release_without_the_person_s_table_does_not_hold_them(
    store: Store, library: Library, imported: str
) -> None:
    _without_the_members_table(store, library)
    assert erase(store, "lib", "members", [KEY], "operator:ada").withdrawn == (1,)
    assert _holds(store, KEY) == []


# --- Rows below the person, and rows that name them ------------------------------------------

Rows = tuple[tuple[Any, ...], ...]
CLUB: dict[str, tuple[tuple[str, ...], Rows]] = {
    "members": (("member_id", "referred_by"), (("m-1", None), (KEY, "m-1"), ("m-3", KEY))),
    "guests": (("guest_id", "host_id"), (("g-1", KEY),)),
    "loans": (("loan_id", "member_id"), ((2, KEY), (3, KEY), (4, "m-3"))),
    "renewals": (("renewal_id", "loan_id"), ((7, 2), (8, 4))),
    "staff": (("staff_id", "handled"), (("s-1", 3),)),
}
"""Members, who may refer one another, their guests (other people), their loans and the loans'
renewals, and the staff (other people again), each with the loan they last handled: m-17
referred m-3, hosts g-1, and has loans 2 and 3, loan 2 was renewed as 7, and s-1 handled 3."""
GONE: dict[str, Rows] = {
    "members": (("m-1", None), ("m-3", None)),
    "guests": (("g-1", None),),
    "loans": ((4, "m-3"),),
    "renewals": ((8, 4),),
    "staff": (("s-1", None),),
}
"""The club re-imported without m-17, their loans and renewals, and every mention of them."""


def _publish_club(
    store: Store,
    rows: Mapping[str, Rows] | None = None,
    *,
    status: str = "asserted",
    loan_ids: str = "integer",
) -> str:
    """The club, with ``rows`` in place of its own, and relationships of ``status``: a
    ``proposed`` one that a row left behind breaks is dropped by the gate (D230), as a re-import
    that no longer finds it would leave it out, so the release keeps the row without it. Loan
    ids, and the columns that name them, have the datatype ``loan_ids``."""

    def source(name: str) -> dict[str, Any]:
        return {"kind": "sheet", "name": name, "original_name": name}

    descriptors = [
        build.dataset(),
        build.table("members", ["member_id"], source=source("members")),
        build.column("members.member_id", "string", identifier=True),
        build.column("members.referred_by", "string"),
        build.table("guests", ["guest_id"], source=source("guests")),
        build.column("guests.guest_id", "string"),
        build.column("guests.host_id", "string"),
        build.table("loans", ["loan_id"], role="event", source=source("loans")),
        build.column("loans.loan_id", loan_ids),
        build.column("loans.member_id", "string"),
        build.table("renewals", ["renewal_id"], role="event", source=source("renewals")),
        build.column("renewals.renewal_id", "integer"),
        build.column("renewals.loan_id", loan_ids),
        build.table("staff", ["staff_id"], source=source("staff")),
        build.column("staff.staff_id", "string"),
        build.column("staff.handled", loan_ids),
        build.relationship(
            "members", ["referred_by"], "members", ["member_id"], role="referrer", status=status
        ),
        build.relationship(
            "guests", ["host_id"], "members", ["member_id"], role="host", status=status
        ),
        build.relationship("loans", ["member_id"], "members", role="member", status=status),
        build.relationship("renewals", ["loan_id"], "loans", role="loan", status=status),
        build.relationship(
            "staff", ["handled"], "loans", ["loan_id"], role="handler", status=status
        ),
    ]
    tables = {
        name: (columns, (rows or {}).get(name, given)) for name, (columns, given) in CLUB.items()
    }
    sources = {name: TypedSource(columns, given) for name, (columns, given) in tables.items()}
    layouts = {
        name: Layout(name, tuple((column, column) for column in columns))
        for name, (columns, _) in tables.items()
    }
    with store.pin() as pin:
        built = store.import_release(pin, "lib", descriptors, sources, layouts)
        store.publish("lib", built.manifest.hash, "operator:ada")
    return built.manifest.hash


def test_the_rows_below_the_person_are_theirs_at_every_depth_and_other_people_are_not(
    store: Store,
) -> None:
    _publish_club(store)
    _note(
        store,
        {"member": KEY, "referred": "m-3", "guest": "g-1", "loans": [2, 3, 4], "renewals": [7, 8]},
    )
    _publish_club(store, GONE)
    assert erase(store, "lib", "members", [KEY], "operator:ada").terms == 4  # m-17, 2, 3 and 7
    assert _details(store, "note") == [
        {"guest": "g-1", "loans": [MARK, MARK, 4], "member": MARK, "referred": "m-3",
         "renewals": [MARK, 8]}
    ]  # fmt: skip
    assert _holds(store, KEY) == []


LEFT = [
    ({"loans": ((2, KEY), (4, "m-3"))}, "rel:loans.member"),  # a loan of theirs
    ({"renewals": ((7, 2), (8, 4))}, "rel:renewals.loan"),  # a renewal of a loan of theirs
    ({"members": (("m-1", None), ("m-3", KEY))}, "rel:members.referrer"),  # a member naming them
    ({"guests": (("g-1", KEY),)}, "rel:guests.host"),  # a guest of theirs
    ({"staff": (("s-1", 3),)}, "rel:staff.handler"),  # staff who handled a loan of theirs
]
"""A re-import that leaves a row behind whose parent is gone, and the relationship it breaks."""


@pytest.mark.parametrize(("left", "broken"), LEFT)
def test_a_declared_relationship_never_leaves_a_row_below_the_person_in_a_release(
    store: Store, left: dict[str, Rows], broken: str
) -> None:
    _publish_club(store)
    with pytest.raises(BuildRefused) as refused:
        _publish_club(store, {**GONE, **left})
    assert [refusal.code for refusal in refused.value.refusals] == ["DANGLING_REFERENCE"]
    assert [label.label for label in store.labels("lib")] == [1]


@pytest.mark.parametrize(("left", "broken"), LEFT)
def test_a_latest_release_still_holding_a_row_below_the_person_or_naming_them_is_refused(
    store: Store, left: dict[str, Rows], broken: str
) -> None:
    """The relationship the row left behind breaks is dropped from the latest release, so only
    the earlier release's relationship finds the row."""
    _publish_club(store)
    latest = _publish_club(store, {**GONE, **left}, status="proposed")
    relationships = [relationship.id for relationship in store.load(latest).relationships]
    assert broken not in relationships
    assert len(relationships) == 4
    with pytest.raises(StoreRefused) as refused:
        erase(store, "lib", "members", [KEY], "operator:ada")
    assert refused.value.refusal.code == "ERASURE_BLOCKED"
    assert [label.withdrawn for label in store.labels("lib")] == [False, False]


def test_an_earlier_release_holding_only_rows_below_the_person_holds_them(store: Store) -> None:
    _publish_club(store)
    kept = {"loans": CLUB["loans"][1], "renewals": CLUB["renewals"][1]}
    second = _publish_club(store, {**GONE, **kept}, status="proposed")
    assert "rel:loans.member" not in [r.id for r in store.load(second).relationships]
    _publish_club(store, GONE)
    erased = erase(store, "lib", "members", [KEY], "operator:ada")
    assert (erased.withdrawn, erased.terms) == ((1, 2), 4)
    assert _holds(store, KEY) == []


def test_rows_below_a_person_no_release_holds_are_no_one_s(store: Store) -> None:
    """With the person's row in no release, a relationship to it dangles in every release: the
    gate refuses a declared one and drops a proposed one, so no release says whose the loans
    are, and the key is held by none."""
    kept = {"loans": CLUB["loans"][1], "renewals": CLUB["renewals"][1]}
    with pytest.raises(BuildRefused) as refused:
        _publish_club(store, {**GONE, **kept})
    assert [refusal.code for refusal in refused.value.refusals] == ["DANGLING_REFERENCE"]
    _publish_club(store, {**GONE, **kept}, status="proposed")
    with pytest.raises(StoreRefused) as unheld:
        erase(store, "lib", "members", [KEY], "operator:ada")
    assert unheld.value.refusal.code == "INVALID_KEY"


def test_other_people_s_rows_that_name_the_person_hold_them_but_are_not_theirs(
    store: Store,
) -> None:
    _publish_club(store)
    _publish_club(store, {**GONE, "staff": CLUB["staff"][1]}, status="proposed")  # loan 3 gone
    _publish_club(store, GONE)
    erased = erase(store, "lib", "members", [KEY], "operator:ada")
    assert (erased.withdrawn, erased.terms) == ((1, 2), 4)  # s-1 is no term


def test_a_release_only_naming_a_person_no_release_holds_holds_them(store: Store) -> None:
    _publish_club(store, {**GONE, "guests": CLUB["guests"][1]}, status="proposed")  # g-1's host
    _publish_club(store, GONE)
    erased = erase(store, "lib", "members", [KEY], "operator:ada")
    assert (erased.withdrawn, erased.terms) == ((1,), 1)  # g-1 is no term


RENUMBERED: dict[str, Rows] = {
    **GONE,
    "loans": ((2, "m-3"), (4, "m-3")),
    "renewals": ((8, 4), (9, 2)),
}
"""The club re-imported without m-17, its loans numbered afresh: loan 2 is m-3's now, renewed as
9."""


def test_a_key_reused_by_a_re_import_names_another_person_s_row_there(store: Store) -> None:
    _publish_club(store)
    _note(store, {"renewals": [7, 9]})
    _publish_club(store, RENUMBERED)
    erased = erase(store, "lib", "members", [KEY], "operator:ada")
    assert (erased.withdrawn, erased.terms) == ((1,), 4)  # m-17, 2, 3 and 7
    assert _details(store, "note") == [{"renewals": [MARK, 9]}]


def test_a_release_that_never_held_the_person_is_not_withdrawn_for_a_key_it_reuses(
    store: Store,
) -> None:
    _publish_club(store, RENUMBERED)
    _publish_club(store)
    _note(store, {"renewals": [7, 9]})
    _publish_club(store, GONE)
    assert erase(store, "lib", "members", [KEY], "operator:ada").withdrawn == (2,)
    assert [label.withdrawn for label in store.labels("lib")] == [False, True, False]
    assert _details(store, "note") == [{"renewals": [MARK, 9]}]


def test_a_row_left_dangling_on_a_row_of_theirs_in_a_later_release_is_theirs(
    store: Store,
) -> None:
    _publish_club(store)
    renewed = {**GONE, "renewals": ((8, 4), (9, 2))}  # 9 renews loan 2, gone
    _publish_club(store, renewed, status="proposed")
    _note(store, {"renewals": [7, 8, 9]})
    _publish_club(store, GONE)
    erased = erase(store, "lib", "members", [KEY], "operator:ada")
    assert (erased.withdrawn, erased.terms) == ((1, 2), 5)  # m-17, 2, 3, 7 and 9
    assert _details(store, "note") == [{"renewals": [MARK, 8, MARK]}]


def test_a_row_left_dangling_is_theirs_whatever_datatype_a_re_import_gives_its_key(
    store: Store,
) -> None:
    """Loan 2 is the integer 2 in the first release and the string ``2`` in the second, whose
    renewal 7 names it: the keys are compared by their canonical strings."""
    _publish_club(store)
    renewed = {**GONE, "renewals": ((7, "2"), (8, "4"))}
    _publish_club(store, renewed, status="proposed", loan_ids="string")
    _publish_club(store, GONE)
    erased = erase(store, "lib", "members", [KEY], "operator:ada")
    assert (erased.withdrawn, erased.terms) == ((1, 2), 4)  # m-17, 2, 3 and 7


def _publish_branches(
    store: Store, members: Rows, loans: Rows, *, status: str = "asserted"
) -> None:
    """Members, keyed by branch and number, with a phone number (an identifier), and their loans,
    whose foreign key names the key's columns the other way round, by a relationship of
    ``status`` (a ``proposed`` one that a loan left behind breaks is dropped, D230)."""

    def source(name: str) -> dict[str, Any]:
        return {"kind": "sheet", "name": name, "original_name": name}

    descriptors = [
        build.dataset(),
        build.table("members", ["branch", "number"], source=source("members")),
        build.column("members.branch", "string"),
        build.column("members.number", "integer"),
        build.column("members.phone", "integer", identifier=True),
        build.table("loans", ["loan_id"], role="event", source=source("loans")),
        build.column("loans.loan_id", "integer"),
        build.column("loans.number", "integer"),
        build.column("loans.branch", "string"),
        build.relationship(
            "loans",
            ["number", "branch"],
            "members",
            ["number", "branch"],
            role="member",
            status=status,
        ),
    ]
    tables = {
        "members": (("branch", "number", "phone"), members),
        "loans": (("loan_id", "number", "branch"), loans),
    }
    sources = {name: TypedSource(columns, rows) for name, (columns, rows) in tables.items()}
    layouts = {
        name: Layout(name, tuple((column, column) for column in columns))
        for name, (columns, _) in tables.items()
    }
    with store.pin() as pin:
        built = store.import_release(pin, "lib", descriptors, sources, layouts)
        store.publish("lib", built.manifest.hash, "operator:ada")


BRANCH_MEMBERS: Rows = (("n-1", 17, 5550123), ("n-1", 3, 5))


def test_the_person_s_own_key_is_matched_in_the_order_a_relationship_names_its_columns(
    store: Store,
) -> None:
    _publish_branches(store, BRANCH_MEMBERS[1:], ((5, 17, "n-1"), (6, 3, "n-1")), status="proposed")
    _publish_branches(store, BRANCH_MEMBERS[1:], ((6, 3, "n-1"),))
    erased = erase(store, "lib", "members", ["n-1", "17"], "operator:ada")
    assert (erased.withdrawn, erased.terms) == ((1,), 3)  # n-1, 17 and the loan 5


def test_a_latest_release_holding_an_orphan_named_by_the_person_s_key_is_refused(
    store: Store,
) -> None:
    _publish_branches(store, BRANCH_MEMBERS, ((5, 17, "n-1"),))
    _publish_branches(store, BRANCH_MEMBERS[1:], ((5, 17, "n-1"),), status="proposed")
    with pytest.raises(StoreRefused) as refused:
        erase(store, "lib", "members", ["n-1", 17], "operator:ada")
    assert refused.value.refusal.code == "ERASURE_BLOCKED"


def test_the_person_s_numeric_identifier_values_are_erased_from_free_text(store: Store) -> None:
    _publish_branches(store, BRANCH_MEMBERS, ())
    _note(store, {"text": "phone 5550123 was lost"})
    _publish_branches(store, BRANCH_MEMBERS[1:], ())
    assert erase(store, "lib", "members", ["n-1", 17], "operator:ada").terms == 3
    assert _details(store, "note") == [{"text": f"phone {MARK} was lost"}]


def _publish_visits(store: Store, visits: Rows) -> None:
    """Visits, each of which may follow another: a table of events, not of people."""
    source = {"kind": "sheet", "name": "visits", "original_name": "visits"}
    descriptors = [
        build.dataset(),
        build.table("visits", ["visit_id"], role="event", source=source),
        build.column("visits.visit_id", "string"),
        build.column("visits.follows", "string"),
        build.relationship("visits", ["follows"], "visits", ["visit_id"], role="previous"),
    ]
    layouts = {"visits": Layout("visits", (("visit_id", "visit_id"), ("follows", "follows")))}
    sources = {"visits": TypedSource(("visit_id", "follows"), visits)}
    with store.pin() as pin:
        built = store.import_release(pin, "lib", descriptors, sources, layouts)
        store.publish("lib", built.manifest.hash, "operator:ada")


def test_the_rows_below_never_reach_into_the_erased_row_s_own_table(store: Store) -> None:
    _publish_visits(store, (("v-1", None), ("v-2", "v-1")))
    _note(store, {"erased": "v-1", "kept": "v-2"})
    _publish_visits(store, (("v-2", None),))
    assert erase(store, "lib", "visits", ["v-1"], "operator:ada").terms == 1
    assert _details(store, "note") == [{"erased": MARK, "kept": "v-2"}]


def test_a_key_with_no_term_is_no_retry_of_a_waiting_erasure(
    store: Store, library: Library, imported: str
) -> None:
    _without_the_member(store, library)
    with store.pin() as query:
        query.manifest(imported)
        assert not erase(store, "lib", "members", [KEY], "operator:ada").redacted
        with pytest.raises(StoreRefused) as refused:
            erase(store, "lib", "members", [""], "operator:ada")
    assert refused.value.refusal.code == "INVALID_KEY"


def test_another_person_s_waiting_erasure_is_no_retry_of_a_key(
    store: Store, library: Library, imported: str
) -> None:
    _without_the_member(store, library)
    with store.pin() as query:
        query.manifest(imported)
        assert not erase(store, "lib", "members", [KEY], "operator:ada").redacted
        with pytest.raises(StoreRefused) as refused:
            erase(store, "lib", "members", ["m-99"], "operator:ada")
    assert refused.value.refusal.code == "INVALID_KEY"


def test_a_key_among_only_the_terms_below_a_waiting_erasure_is_no_retry_of_it(
    store: Store, library: Library, imported: str
) -> None:
    _without_the_member(store, library)
    with store.pin() as query:
        query.manifest(imported)
        assert not erase(store, "lib", "members", [KEY], "operator:ada").redacted
        with pytest.raises(StoreRefused) as refused:  # loan 2, m-17's, is a term below them
            erase(store, "lib", "loans", [2], "operator:ada")
    assert refused.value.refusal.code == "INVALID_KEY"


def test_a_retry_is_recognised_by_the_key_as_its_columns_type_it(
    store: Store, library: Library, imported: str
) -> None:
    rest = [loan for loan in library.loans if loan[0] != 3]
    with store.pin() as pin:
        built = store.import_release(
            pin, "lib", library.descriptors(), library.sources(loans=rest), library.layouts
        )
        store.publish("lib", built.manifest.hash, "operator:ada")
    _note(store, {"loan": 3})
    with store.pin() as query:
        query.manifest(imported)
        assert not erase(store, "lib", "loans", ["3"], "operator:ada").redacted
        again = erase(store, "lib", "loans", ["3.0"], "operator:ada")
        assert (again.withdrawn, again.terms, again.redacted) == ((), 1, False)
    assert _details(store, "note") == [{"loan": MARK}]


# --- A person only withdrawn releases held ------------------------------------------------------


def _withdrawn_at_once(store: Store, library: Library) -> None:
    """m-17 named in the app DB, then re-imported without and the release holding them
    withdrawn, before any erasure."""
    _note(store, {"member": KEY, "text": f"member {KEY} asked"})
    _without_the_member(store, library)
    store.withdraw("lib", 1, "operator:ada")


def test_a_person_only_a_withdrawn_release_held_is_refused_without_redact_only(
    store: Store, library: Library, imported: str
) -> None:
    _withdrawn_at_once(store, library)
    with pytest.raises(StoreRefused) as refused:
        erase(store, "lib", "members", [KEY], "operator:ada")
    assert refused.value.refusal.code == "INVALID_KEY"
    assert (
        "check the key; if only a release withdrawn earlier held the person, erase with "
        "redact_only" in str(refused.value)
    )
    assert _details(store, "erase") == []


def test_redact_only_is_refused_while_no_release_is_withdrawn(
    store: Store, library: Library, imported: str
) -> None:
    _note(store, {"member": "m-99"})
    _without_the_member(store, library)
    with pytest.raises(StoreRefused) as refused:
        erase(store, "lib", "members", ["m-99"], "operator:ada", redact_only=True)
    assert refused.value.refusal.code == "INVALID_KEY"
    assert "check the key" not in str(refused.value)
    assert str(refused.value).endswith(
        "No published release holds that row, and no erasure of it waits; "
        "redact_only needs a release withdrawn earlier, and there is none"
    )
    assert _details(store, "erase") == []
    assert _details(store, "note") == [{"member": "m-99"}]


def test_redact_only_erases_the_key_from_the_app_db_alone(
    store: Store, library: Library, imported: str
) -> None:
    _withdrawn_at_once(store, library)
    deleted: list[str] = []
    erased = erase(
        store, "lib", "members", [KEY], "operator:ada", uploads=deleted.append, redact_only=True
    )
    assert erased == Erased((), 1, True, False)
    assert deleted == ["lib"]
    assert _details(store, "note") == [{"member": MARK, "text": f"member {MARK} asked"}]
    assert _details(store, "erase") == [
        {"mode": "redact_only", "table": "members", "terms": 1, "withdrawn": []}
    ]
    assert _holds(store, KEY) == []


def test_redact_only_still_withdraws_a_release_that_holds_the_person(
    store: Store, library: Library, imported: str
) -> None:
    _without_the_member(store, library)
    assert erase(store, "lib", "members", [KEY], "operator:ada", redact_only=True).withdrawn == (1,)
    assert _details(store, "erase")[0]["mode"] == "withdraw"  # type: ignore[index]


@pytest.mark.parametrize("key", [["three"], [3, 1], [""]])
def test_redact_only_types_the_key_by_the_latest_release_with_its_table(
    store: Store, library: Library, imported: str, key: list[Any]
) -> None:
    _withdrawn_at_once(store, library)
    with pytest.raises(StoreRefused) as refused:
        erase(store, "lib", "loans", key, "operator:ada", redact_only=True)
    assert refused.value.refusal.code == "INVALID_KEY"
    assert _details(store, "erase") == []


def test_redact_only_takes_the_key_as_given_when_no_live_release_has_its_table(
    store: Store, library: Library, imported: str
) -> None:
    _note(store, {"text": f"member {KEY} asked"})
    _without_the_members_table(store, library)
    store.withdraw("lib", 1, "operator:ada")
    with pytest.raises(StoreRefused) as refused:
        erase(store, "lib", "members", [KEY], "operator:ada")
    assert refused.value.refusal.code == "INVALID_KEY"
    assert "erase with redact_only" in str(refused.value)
    erased = erase(store, "lib", "members", [KEY], "operator:ada", redact_only=True)
    assert erased == Erased((), 1, True, False)
    assert _details(store, "note") == [{"text": f"member {MARK} asked"}]
    assert _details(store, "erase") == [
        {"mode": "redact_only", "table": "members", "terms": 1, "withdrawn": []}
    ]


def test_redact_only_erases_a_numeric_key_as_its_column_types_it(
    store: Store, library: Library, imported: str
) -> None:
    _note(store, {"loan": 3, "text": "loan 3.0"})
    rest = [loan for loan in library.loans if loan[0] != 3]
    with store.pin() as pin:
        built = store.import_release(
            pin, "lib", library.descriptors(), library.sources(loans=rest), library.layouts
        )
        store.publish("lib", built.manifest.hash, "operator:ada")
    store.withdraw("lib", 1, "operator:ada")
    erased = erase(store, "lib", "loans", ["3.0"], "operator:ada", redact_only=True)
    assert erased.terms == 1
    assert _details(store, "note") == [{"loan": MARK, "text": f"loan {MARK}.0"}]


# --- Failures after the withdrawals ------------------------------------------------------------


def _failing(dataset: str) -> None:
    raise OSError("the upload area is unavailable")


def _faulting(dataset: str) -> None:
    """A hook's fault, which propagates: the call ends after its transaction and before its
    redaction runs, as a process that stops there does."""
    raise RuntimeError("the hook is broken")


def _reader(store: Store) -> Pin:
    """A reader of release 1, which holds a redaction off."""
    pin = store.pin()
    pin.manifest(store.labels("lib")[0].manifest)
    return pin


def test_an_erasure_whose_upload_deletion_fails_is_finished_by_erasing_again(
    store: Store, library: Library, imported: str
) -> None:
    """The hook faults twice, so the redaction still waits each time, with no reader: the call
    after runs the hook and then the redaction."""
    _note(store, {"loans": [2, 3], "member": KEY})
    _without_the_member(store, library)
    for _ in range(2):
        with pytest.raises(RuntimeError, match="broken"):
            erase(store, "lib", "members", [KEY], "operator:ada", uploads=_faulting)
        assert store.waiting_redactions("lib")
    assert store.resolve("lib", 1).status == "withdrawn"  # and its blobs are swept
    deleted: list[str] = []
    again = erase(store, "lib", "members", [KEY], "operator:ada", uploads=deleted.append)
    assert again == Erased((), 3, True, False)
    assert deleted == ["lib"]
    assert _details(store, "note") == [{"loans": [MARK, MARK], "member": MARK}]
    assert _details(store, "erase") == [
        {"mode": "withdraw", "table": "members", "terms": 3, "withdrawn": [1]}
    ]
    assert _holds(store, KEY) == []
    with pytest.raises(StoreRefused) as refused:  # nothing is left to do
        erase(store, "lib", "members", [KEY], "operator:ada", uploads=deleted.append)
    assert refused.value.refusal.code == "INVALID_KEY"


def test_an_upload_failure_is_answered_while_a_reader_holds_and_finished_by_erasing_again(
    store: Store, library: Library, imported: str
) -> None:
    _note(store, {"loans": [2, 3], "member": KEY})
    _without_the_member(store, library)
    query = _reader(store)
    first = erase(store, "lib", "members", [KEY], "operator:ada", uploads=_failing)
    assert first == Erased((1,), 3, False, True)
    assert store.resolve("lib", 1).status == "withdrawn"
    deleted: list[str] = []
    again = erase(store, "lib", "members", [KEY], "operator:ada", uploads=deleted.append)
    assert again == Erased((), 3, False, False)
    assert deleted == ["lib"]
    query.release()
    assert _details(store, "note") == [{"loans": [MARK, MARK], "member": MARK}]
    assert _details(store, "erase") == [
        {"mode": "withdraw", "table": "members", "terms": 3, "withdrawn": [1]}
    ]
    assert _holds(store, KEY) == []
    with pytest.raises(StoreRefused) as refused:  # nothing is left to do
        erase(store, "lib", "members", [KEY], "operator:ada", uploads=deleted.append)
    assert refused.value.refusal.code == "INVALID_KEY"


def test_an_upload_area_left_to_delete_is_no_retry_of_another_key_and_is_reported(
    store: Store, library: Library, imported: str
) -> None:
    _without_the_member(store, library)
    query = _reader(store)
    assert erase(store, "lib", "members", [KEY], "operator:ada", uploads=_failing).uploads_pending
    for table, key in [("members", "m-99"), ("books", "nope")]:
        with pytest.raises(StoreRefused) as refused:
            erase(store, "lib", table, [key], "operator:ada")
        assert refused.value.refusal.code == "INVALID_KEY"
    again = erase(store, "lib", "members", [KEY], "operator:ada")  # without uploads
    assert (again.redacted, again.uploads_pending) == (False, True)
    query.release()
    assert _holds(store, KEY) == []


def test_a_later_erasure_reports_an_upload_area_still_to_delete(
    store: Store, library: Library, imported: str
) -> None:
    _without_the_member(store, library)
    assert erase(store, "lib", "members", [KEY], "operator:ada", uploads=_failing).uploads_pending
    members = b"\n".join(line for line in library.members.split(b"\n") if b"m-3," not in line)
    with store.pin() as pin:
        built = store.import_release(
            pin,
            "lib",
            library.descriptors(),
            library.sources(
                members.replace(b"m-17,", b"m-0,"),
                [loan for loan in library.loans if loan[1] == "m-1"],
            ),
            library.layouts,
        )
        store.publish("lib", built.manifest.hash, "operator:ada")
    erased = erase(store, "lib", "members", ["m-3"], "operator:ada")
    assert (erased.withdrawn, erased.uploads_pending) == ((2,), True)


def test_an_erasure_whose_upload_deletion_fails_is_redacted_when_the_store_opens_again(
    tmp_path: Path, library: Library
) -> None:
    root = tmp_path / "data"
    store = Store(root)
    with store.pin() as pin:
        built = store.import_release(
            pin, "lib", library.descriptors(), library.sources(), library.layouts
        )
        store.publish("lib", built.manifest.hash, "operator:ada")
    _note(store, {"loans": [2, 3], "member": KEY})
    _without_the_member(store, library)
    with pytest.raises(RuntimeError, match="broken"):
        erase(store, "lib", "members", [KEY], "operator:ada", uploads=_faulting)
    store.close()  # the process ends before it redacts
    reopened = Store(root)
    try:
        assert _holds(reopened, KEY) == []
        assert _details(reopened, "note") == [{"loans": [MARK, MARK], "member": MARK}]
        with pytest.raises(StoreRefused) as refused:  # the key is nowhere to recognise it by
            erase(reopened, "lib", "members", [KEY], "operator:ada")
        assert refused.value.refusal.code == "INVALID_KEY"
        assert str(refused.value).endswith(
            "erase with redact_only, which also deletes every upload of the dataset, later ones "
            "included"
        )
        deleted: list[str] = []
        again = erase(
            reopened,
            "lib",
            "members",
            [KEY],
            "operator:ada",
            uploads=deleted.append,
            redact_only=True,
        )
        assert (again.withdrawn, again.redacted, again.uploads_pending) == ((), True, False)
        assert deleted == ["lib"]
    finally:
        reopened.close()


def test_an_upload_area_that_cannot_be_deleted_is_answered_and_the_redaction_runs(
    store: Store, library: Library, imported: str, caplog: pytest.LogCaptureFixture
) -> None:
    """The error's message may name a path or the person: only its type is logged."""
    _note(store, {"member": KEY})
    _without_the_member(store, library)

    def held(dataset: str) -> None:
        raise OSError(f"cannot delete /data/uploads/{dataset}/{KEY}.csv")

    erased = erase(store, "lib", "members", [KEY], "operator:ada", uploads=held)
    assert erased == Erased((1,), 3, True, True)
    assert _holds(store, KEY) == []
    [record] = [r for r in caplog.records if r.name == "aibi.core.store.erasure"]
    assert record.getMessage().endswith("still to delete: OSError")
    assert (record.exc_info, record.stack_info) == (None, None)
    assert KEY not in caplog.text
    assert "/data" not in caplog.text


def test_a_failure_after_an_earlier_call_deleted_the_uploads_is_still_reported(
    store: Store, library: Library, imported: str
) -> None:
    """The first call cleared the record, and the redaction waits: a file uploaded since that
    cannot be deleted is recorded again, and reported."""
    _without_the_member(store, library)
    query = _reader(store)
    deleted: list[str] = []
    erase(store, "lib", "members", [KEY], "operator:ada", uploads=deleted.append)
    again = erase(store, "lib", "members", [KEY], "operator:ada", uploads=_failing)
    assert again == Erased((), 3, False, True)
    assert store.db.upload_pending("lib")
    query.release()


def test_redact_only_erases_from_a_dataset_whose_every_release_is_withdrawn(
    store: Store, library: Library, imported: str
) -> None:
    """The sole release holds the person and was withdrawn at once, to stop it being read."""
    _note(store, {"member": KEY})
    store.withdraw("lib", 1, "operator:ada")
    with pytest.raises(StoreRefused) as refused:
        erase(store, "lib", "members", [KEY], "operator:ada")
    assert refused.value.refusal.code == "UNKNOWN_RELEASE"
    assert str(refused.value).endswith("erase with redact_only")
    store.db.connection.execute("INSERT INTO pending_uploads (dataset) VALUES ('lib')")
    with pytest.raises(StoreRefused) as recorded:  # an upload area is still to delete
        erase(store, "lib", "members", [KEY], "operator:ada")
    assert str(recorded.value).endswith(
        "erase with redact_only, which also deletes every upload of the dataset, later ones "
        "included"
    )
    deleted: list[str] = []
    erased = erase(
        store, "lib", "members", [KEY], "operator:ada", uploads=deleted.append, redact_only=True
    )
    assert erased == Erased((), 1, True, False)
    assert deleted == ["lib"]
    assert _details(store, "note") == [{"member": MARK}]


def test_the_uploads_still_to_delete_are_deleted_first_and_no_redaction_runs_with_them(
    store: Store, library: Library, imported: str
) -> None:
    """A call refused for another row deletes what an earlier erasure asked for, says so, and
    leaves that erasure's redaction waiting."""
    _without_the_member(store, library)
    with pytest.raises(RuntimeError, match="broken"):
        erase(store, "lib", "members", [KEY], "operator:ada", uploads=_faulting)
    deleted: list[str] = []
    with pytest.raises(StoreRefused) as refused:
        erase(
            store,
            "lib",
            "members",
            ["m-1"],
            "operator:ada",
            uploads=deleted.append,
            redact_only=True,
        )
    assert refused.value.refusal.code == "ERASURE_BLOCKED"
    assert str(refused.value).endswith(
        "; every upload of the dataset is deleted, later ones included"
    )
    assert deleted == ["lib"]
    assert not store.db.upload_pending("lib")
    assert store.waiting_redactions("lib")


def test_a_query_s_pin_does_not_wait_for_the_first_deletion(
    store: Store, library: Library, imported: str
) -> None:
    """The deletion of the uploads an earlier erasure left holds no lock a pin takes: the hook
    waits until another thread has pinned a release, and would wait in vain under that lock."""
    _without_the_member(store, library)
    erase(store, "lib", "members", [KEY], "operator:ada", uploads=_failing)
    live = store.labels("lib")[-1].manifest
    entered, pinned = threading.Event(), threading.Event()
    in_time: list[bool] = []

    def query() -> None:
        assert entered.wait(60)
        with store.pin() as pin:
            pin.manifest(live)
            pinned.set()

    def slow(dataset: str) -> None:
        entered.set()
        in_time.append(pinned.wait(10))  # the limit is met only if the pin is blocked

    reader = threading.Thread(target=query)
    reader.start()
    erased = erase(store, "lib", "members", [KEY], "operator:ada", uploads=slow, redact_only=True)
    reader.join(60)
    assert in_time == [True]
    assert not erased.uploads_pending


def test_the_uploads_go_before_the_link_registry_is_drained(
    store: Store, library: Library, imported: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first deletion comes before anything is read of the releases, so a drain that fails
    leaves no upload behind."""
    _without_the_member(store, library)
    erase(store, "lib", "members", [KEY], "operator:ada", uploads=_failing)

    def broken(dataset: str | None = None) -> None:
        raise RuntimeError("the drain failed")

    monkeypatch.setattr(store, "record_known_links", broken)
    deleted: list[str] = []
    with pytest.raises(RuntimeError, match="drain"):
        erase(
            store,
            "lib",
            "members",
            [KEY],
            "operator:ada",
            uploads=deleted.append,
            redact_only=True,
        )
    assert deleted == ["lib"]
    assert not store.db.upload_pending("lib")


UNREADABLE = ["corrupt", "a directory", "a symlink"]


def _damage(store: Store, manifest: str, how: str = "corrupt") -> None:
    """Damage the manifest's blob, and drop what the store keeps of it, as a restart would. The
    symlink leads to the blob's own bytes, so that only its being a link is wrong."""
    path = store.blobs.path(hex_of(manifest))
    if how == "corrupt":
        path.chmod(0o644)
        path.write_bytes(b"damaged")
    else:
        moved = store.root / "moved"
        path.rename(moved)
        if how == "a directory":
            path.mkdir()
        else:
            path.symlink_to(moved)
    store._manifests.clear()  # pyright: ignore[reportPrivateUsage]


def _waits_on_a_reader(store: Store, library: Library) -> tuple[Pin, str]:
    """An erasure whose redaction a reader of release 1 holds off; release 1's manifest."""
    _note(store, {"member": KEY})
    _without_the_member(store, library)
    query = _reader(store)
    assert not erase(store, "lib", "members", [KEY], "operator:ada").redacted
    return query, store.labels("lib")[0].manifest


@pytest.mark.parametrize("damage_first", [True, False], ids=["damage first", "redaction first"])
@pytest.mark.parametrize("how", UNREADABLE)
def test_the_store_opens_over_a_damaged_withdrawn_manifest_and_redacts(
    tmp_path: Path, library: Library, how: str, damage_first: bool
) -> None:
    root = tmp_path / "data"
    store = Store(root)
    with store.pin() as pin:
        built = store.import_release(
            pin, "lib", library.descriptors(), library.sources(), library.layouts
        )
        store.publish("lib", built.manifest.hash, "operator:ada")
    if damage_first:
        _note(store, {"member": KEY})
        _without_the_member(store, library)
        store.withdraw("lib", 1, "operator:ada")
        _damage(store, store.labels("lib")[0].manifest, how)
        store.pin().add("0" * 64)  # something no live release references
        erased = erase(store, "lib", "members", [KEY], "operator:ada", redact_only=True)
        assert not erased.redacted
    else:
        _, withdrawn = _waits_on_a_reader(store, library)
        _damage(store, withdrawn, how)
    assert store.waiting_redactions("lib")
    store.close()  # with the pin still there, as a process that ends
    reopened = Store(root)
    try:
        assert not reopened.waiting_redactions("lib")
        assert _details(reopened, "note") == [{"member": MARK}]
    finally:
        reopened.close()


@pytest.mark.parametrize("error", [*UNREADABLE, "unparsable"])
def test_a_damaged_withdrawn_manifest_holds_a_redaction_while_anything_not_live_is_pinned(
    store: Store, library: Library, imported: str, monkeypatch: pytest.MonkeyPatch, error: str
) -> None:
    """A pin of a live release holds nothing off; one of a blob no live release references does,
    since the damaged manifest may reference it."""
    query, withdrawn = _waits_on_a_reader(store, library)
    only_withdrawn = store.manifest(withdrawn).blobs() - store.referenced()
    live = store.labels("lib")[-1].manifest
    if error != "unparsable":
        _damage(store, withdrawn, error)
    else:
        real = store.manifest

        def unparsable(manifest: str) -> Any:
            if manifest == withdrawn:
                raise ValueError("not a manifest")
            return real(manifest)

        monkeypatch.setattr(store, "manifest", unparsable)
    other, reader = store.pin(), store.pin()
    other.add(sorted(only_withdrawn)[0])
    reader.manifest(live)
    query.release()
    assert store.waiting_redactions("lib")
    other.release()
    assert not store.waiting_redactions("lib")  # the live release's reader holds nothing off
    assert _details(store, "note") == [{"member": MARK}]
    reader.release()


def test_a_damaged_live_manifest_stops_no_redaction_in_a_running_store(
    store: Store, library: Library, imported: str
) -> None:
    """It was read when it was published, and is kept."""
    query, _ = _waits_on_a_reader(store, library)
    live = store.labels("lib")[-1].manifest
    blob = store.blobs.path(hex_of(live))
    blob.chmod(0o644)
    blob.write_bytes(b"damaged")
    reader = store.pin()
    reader.add(hex_of(live))
    query.release()
    assert not store.waiting_redactions("lib")
    reader.release()


def test_erasure_holds_the_store_s_lock_from_its_checks_to_its_withdrawals(
    store: Store, library: Library, imported: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _without_the_member(store, library)
    opening: list[threading.Thread] = []
    latest = store.latest

    def open_session() -> None:
        with store.db.transaction() as db:
            store.db.open_session(db, "lib", "h" * 64, imported, store.now(), "operator:ada")

    def checking(dataset: str) -> Any:
        if not opening:
            opening.append(threading.Thread(target=open_session))
            opening[0].start()
            opening[0].join(0.2)
            assert opening[0].is_alive()  # the session waits for the erasure
        return latest(dataset)

    monkeypatch.setattr(store, "latest", checking)
    assert erase(store, "lib", "members", [KEY], "operator:ada").withdrawn == (1,)
    opening[0].join()
    assert any(session.open for session in store.db.sessions("lib"))


def test_erasure_decides_on_the_releases_published_once_it_holds_the_store_s_lock(
    store: Store, library: Library, imported: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _without_the_member(store, library)
    load = store.load
    loaded: list[str] = []

    def loading(manifest: str) -> Any:
        if not loaded:  # a re-import that still holds the member is published meanwhile
            with store.pin() as pin:
                built = store.import_release(
                    pin,
                    "lib",
                    library.descriptors(),
                    library.sources(loans=library.loans[1:]),
                    library.layouts,
                )
                store.publish("lib", built.manifest.hash, "operator:ada")
        loaded.append(manifest)
        return load(manifest)

    monkeypatch.setattr(store, "load", loading)
    with pytest.raises(StoreRefused) as refused:
        erase(store, "lib", "members", [KEY], "operator:ada")
    assert refused.value.refusal.code == "ERASURE_BLOCKED"
    assert len(loaded) == 3  # the release published meanwhile, loaded under the lock


def test_a_release_withdrawn_while_the_erasure_loads_is_passed_over(
    store: Store, library: Library, imported: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _without_the_member(store, library)
    load = store.load

    def loading(manifest: str) -> Any:
        if manifest == imported:  # the store's own step: the slot keeps operations out (D236)
            with store.db.transaction() as db:
                store.record_withdrawal(db, "lib", imported, "operator:ada")
            store.withdrawn([imported])
        return load(manifest)

    monkeypatch.setattr(store, "load", loading)
    with pytest.raises(StoreRefused) as refused:
        erase(store, "lib", "members", [KEY], "operator:ada")
    assert refused.value.refusal.code == "INVALID_KEY"


# --- Redaction ----------------------------------------------------------------------------------


def test_tokens_are_bounded_by_letters_digits_and_marks_of_any_script_and_match_exactly() -> None:
    terms = Terms(["Jos", KEY, "Ann"])
    kept = ["José", "Anné", "M-17", "Жm-17", "m-17٣"]
    assert [terms.text(text) for text in kept] == kept
    assert Terms(["Jose"]).text("Jose\u0301") == "Jose\u0301"  # é as e and a combining accent
    marked = ["कि", "กิ", "محمدٌ"]  # a Devanagari vowel sign, a Thai one, an Arabic tanwin
    assert [Terms(["क", "ก", "محمد"]).text(text) for text in marked] == marked
    assert Terms(["क", "محمد"]).text("क और محمد") == f"{MARK} और {MARK}"
    assert [terms.text(text) for text in ["_m-17_", "x.m-17", "m-17-b", "Ann Lee", "(Jos)"]] == [
        f"_{MARK}_",
        f"x.{MARK}",
        f"{MARK}-b",
        f"{MARK} Lee",
        f"({MARK})",
    ]


def test_the_longest_term_is_erased_first() -> None:
    assert Terms(["m-1"], ["m-1-a"]).text("m-1-a and m-1") == f"{MARK} and {MARK}"


def test_numbers_below_the_person_are_erased_only_as_whole_values() -> None:
    terms = Terms(["104233"], ["2"], numbers=["2"])
    assert terms.text("page 2 of 104233") == f"page 2 of {MARK}"
    assert terms.json({"n": 2, "m": "2", "k": 104233}) == {"k": MARK, "m": MARK, "n": MARK}


def test_text_below_the_person_that_reads_as_a_number_is_erased_as_a_token() -> None:
    terms = Terms(["m-1"], ["2", "3"], numbers=["3"])
    assert terms.text("page 2 of 3") == f"page {MARK} of 3"
    assert terms.numbers == frozenset({"3"})
    assert Terms.loads(terms.dumps()).numbers == frozenset({"3"})


def test_object_keys_that_are_terms_are_erased_and_kept_apart(
    store: Store, library: Library, imported: str
) -> None:
    _note(store, {KEY: "a", "2": "b", "loan 3": "c"})
    _without_the_member(store, library)
    erase(store, "lib", "members", [KEY], "operator:ada")
    assert _details(store, "note") == [{MARK: "b", f"{MARK} (2)": "a", "loan 3": "c"}]


def test_only_the_store_s_own_entries_keep_their_labels_and_manifests(
    store: Store, library: Library, imported: str
) -> None:
    _note(store, {"label": KEY, "labels": [2], "manifest": KEY})
    _without_the_member(store, library)
    erase(store, "lib", "members", [KEY], "operator:ada")
    assert _details(store, "note") == [{"label": MARK, "labels": [MARK], "manifest": MARK}]
    assert [detail["label"] for detail in _details(store, "publish")] == [1, 2]  # type: ignore[index]


def test_another_dataset_s_rows_are_left_alone(
    store: Store, library: Library, imported: str
) -> None:
    with store.db.transaction() as db:
        store.db.audit(db, store.now(), "other", "operator:ada", "note", {"about": KEY})
        store.db.add_proposal(
            db,
            dataset="other",
            release=imported,
            descriptor="members.member_id",
            pointer="/fields/label",
            value=KEY,
            proposer="agent:helper",
            evidence=KEY,
            at=store.now(),
        )
    _without_the_member(store, library)
    erase(store, "lib", "members", [KEY], "operator:ada")
    assert _details(store, "note") == [{"about": KEY}]
    assert _proposals(store) == [("/fields/label", KEY, KEY)]


def test_a_pin_on_a_blob_of_the_withdrawn_release_alone_holds_off_the_redaction(
    store: Store, library: Library, imported: str
) -> None:
    _mention(store, imported)
    _without_the_member(store, library)
    members = store.manifest(imported).table("members")
    assert members is not None
    with store.pin() as operation:
        operation.add(members.hash)
        assert not erase(store, "lib", "members", [KEY], "operator:ada").redacted
    assert _holds(store, KEY) == []


def test_redact_says_whether_its_own_redaction_ran(store: Store, imported: str) -> None:
    with store.db.transaction() as db:
        store.request_redaction(db, "lib", Terms(["x"]), [])  # free, but not run yet
    with store.pin() as query:
        query.manifest(imported)
        assert not store.redact("lib", Terms(["y"]), [imported])
        assert list(store.pending_redactions("lib")) == [2]
        assert store.redact("lib", Terms(["z"]), [])
    assert store.pending_redactions("lib") == {}


def test_a_checkpoint_a_reader_kept_from_finishing_is_retried_at_most_once_a_second(
    store: Store, library: Library, imported: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _mention(store, imported)
    _without_the_member(store, library)
    now = [monotonic()]
    monkeypatch.setattr("aibi.core.store.store.monotonic", lambda: now[0])
    reader = sqlite3.connect(store.db.path)
    try:
        reader.execute("BEGIN")
        reader.execute("SELECT count(*) FROM audit").fetchone()
        assert not erase(store, "lib", "members", [KEY], "operator:ada").redacted
        checkpoints: list[bool] = []
        checkpoint = store.db.checkpoint

        def counted(wait: float = 0.1) -> bool:
            checkpoints.append(checkpoint(wait))
            return checkpoints[-1]

        monkeypatch.setattr(store.db, "checkpoint", counted)
        for _ in range(20):
            with store.pin():
                pass
        assert checkpoints == []
        now[0] += CHECKPOINT_RETRY
        with store.pin():
            pass
        assert checkpoints == [False]
    finally:
        reader.close()


def test_a_checkpoint_left_unfinished_is_retried_when_the_store_opens(
    tmp_path: Path, library: Library
) -> None:
    root = tmp_path / "data"
    store = Store(root)
    with store.pin() as pin:
        built = store.import_release(
            pin, "lib", library.descriptors(), library.sources(), library.layouts
        )
        store.publish("lib", built.manifest.hash, "operator:ada")
    _mention(store, built.manifest.hash)
    _without_the_member(store, library)
    reader = sqlite3.connect(root / "app.db")
    try:
        reader.execute("BEGIN")
        reader.execute("SELECT count(*) FROM audit").fetchone()
        assert not erase(store, "lib", "members", [KEY], "operator:ada").redacted
        store.close()
        reader.commit()  # the reader stays connected, so closing checkpointed nothing
        assert _wal_holds(root, KEY)
        Store(root).close()
        assert not _wal_holds(root, KEY)
    finally:
        reader.close()


def _wal_holds(root: Path, text: str) -> bool:
    wal = root / "app.db-wal"
    return wal.exists() and text.encode() in wal.read_bytes()


def _plant(store: Store, text: str) -> None:
    """Write ``text`` into the unallocated space of the page of the app DB's labels, which no
    erasure writes, as a page that rebalancing rebuilt keeps the bytes of a row it moved; the WAL
    is checkpointed first, so that the file holds the page's latest version."""
    assert store.db.checkpoint()
    connection = store.db.connection
    size = int(connection.execute("PRAGMA page_size").fetchone()[0])
    root = int(
        connection.execute("SELECT rootpage FROM sqlite_schema WHERE name = 'labels'").fetchone()[0]
    )
    planted = f" {text} ".encode()
    with Path(store.db.path).open("r+b") as file:
        file.seek((root - 1) * size)
        page = file.read(size)
        assert page[0] == 13  # a table's leaf page
        used = 8 + 2 * int.from_bytes(page[3:5], "big")
        content = int.from_bytes(page[5:7], "big") or 65_536
        assert content - used > len(planted)
        file.seek((root - 1) * size + (used + content - len(planted)) // 2)
        file.write(planted)


@pytest.mark.parametrize("vacuumed", [True, False])
def test_erasure_leaves_no_copy_of_a_term_in_the_unallocated_space_of_a_page(
    store: Store, library: Library, imported: str, monkeypatch: pytest.MonkeyPatch, vacuumed: bool
) -> None:
    _mention(store, imported)
    _without_the_member(store, library)
    _plant(store, KEY)
    if not vacuumed:
        monkeypatch.setattr(store.db, "vacuum", lambda: None)
    assert erase(store, "lib", "members", [KEY], "operator:ada").redacted
    assert _holds(store, KEY) == ([] if vacuumed else ["app.db"])


def _full() -> None:
    raise sqlite3.OperationalError("database or disk is full")


def test_a_vacuum_that_fails_leaves_the_redaction_pending_until_one_finishes(
    store: Store, library: Library, imported: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _mention(store, imported)
    _without_the_member(store, library)
    _plant(store, KEY)
    vacuum = store.db.vacuum
    monkeypatch.setattr(store.db, "vacuum", _full)
    assert not erase(store, "lib", "members", [KEY], "operator:ada").redacted
    assert store.pending_redactions("lib") == {}
    assert store.db.vacuum_is_due()
    assert not store.redacted([1])
    assert "app.db" in _holds(store, KEY)
    monkeypatch.setattr(store.db, "vacuum", vacuum)
    later = monotonic() + CHECKPOINT_RETRY
    monkeypatch.setattr("aibi.core.store.store.monotonic", lambda: later)
    with store.pin():
        pass
    assert store.redacted([1])
    assert not store.db.vacuum_is_due()
    assert _holds(store, KEY) == []


def test_a_vacuum_that_failed_is_retried_when_the_store_opens(
    tmp_path: Path, library: Library, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "data"
    store = Store(root)
    with store.pin() as pin:
        built = store.import_release(
            pin, "lib", library.descriptors(), library.sources(), library.layouts
        )
        store.publish("lib", built.manifest.hash, "operator:ada")
    _mention(store, built.manifest.hash)
    _without_the_member(store, library)
    _plant(store, KEY)
    monkeypatch.setattr(store.db, "vacuum", _full)
    assert not erase(store, "lib", "members", [KEY], "operator:ada").redacted
    store.close()
    again = Store(root)
    try:
        assert again.redacted([1])
        assert not again.db.vacuum_is_due()
        assert _holds(again, KEY) == []
    finally:
        again.close()


def test_the_person_s_repr_names_their_table_and_releases_and_never_their_key(
    store: Store, imported: str
) -> None:
    shown = repr(_Person("members", {imported: store.load(imported)}, [KEY]))
    assert shown == f"_Person(table='members', releases={[imported]!r})"


NOTE: JsonValue = {"about": "\xad", "also": "\u200b", "who": "m-1", "text": "call \xad at 3"}
"""An audit note that names the person whose key is a soft hyphen, as a whole and in text."""
ERASED_NOTE: JsonValue = {"about": MARK, "also": MARK, "who": "m-1", "text": "call  at 3"}


@pytest.mark.parametrize("mode", ["fresh", "again while it waits", "redact_only"])
def test_a_key_of_format_characters_alone_is_erased_whole_and_from_text(
    store: Store, library: Library, mode: str
) -> None:
    """A soft hyphen is a key (#156): nothing once ``normal``, it has no token, so the erasure is
    neither refused nor crashed, whichever way it builds the person's terms: a fresh erasure
    (``_Person.terms``); one whose redaction a pin keeps waiting, read back (``Terms.loads``)
    and finished by erasing the key again (``_waiting``) rather than refused; and, once it has
    run, ``redact_only`` (``_redact_only``) for what names them later. Every value that is
    nothing once ``normal`` is erased, and free text loses every format character, while other
    values stay."""
    key = "\xad"
    members = library.members.replace(KEY.encode(), key.encode())
    loans = tuple(tuple(key if v == KEY else v for v in loan) for loan in library.loans)
    with store.pin() as pin:
        built = store.import_release(
            pin, "lib", library.descriptors(), library.sources(members, loans), library.layouts
        )
        store.publish("lib", built.manifest.hash, "operator:ada")
    _note(store, NOTE)
    with store.pin() as pin:
        rest = store.import_release(
            pin,
            "lib",
            library.descriptors(),
            library.sources(
                b"\n".join(line for line in members.split(b"\n") if key.encode() not in line),
                tuple(loan for loan in loans if key not in loan),
            ),
            library.layouts,
        )
        store.publish("lib", rest.manifest.hash, "operator:ada")
    if mode == "again while it waits":
        query = store.pin()
        query.manifest(built.manifest.hash)
        try:  # a failed erasure must not leave its pin to hold off the store's teardown
            erased = erase(store, "lib", "members", [key], "operator:ada")
            assert not erased.redacted
            [waiting] = store.pending_redactions("lib").values()
            assert waiting.person == {""}
            again = erase(store, "lib", "members", [key], "operator:ada")
            assert (again.withdrawn, again.redacted) == ((), False)
            assert len(store.pending_redactions("lib")) == 1
        finally:
            query.release()
    else:
        erased = erase(store, "lib", "members", [key], "operator:ada")
        assert (erased.withdrawn, erased.redacted) == ((1,), True)
    assert store.pending_redactions("lib") == {}
    assert _details(store, "note") == [ERASED_NOTE]
    if mode == "redact_only":
        _note(store, NOTE)
        later = erase(store, "lib", "members", [key], "operator:ada", redact_only=True)
        assert (later.withdrawn, later.redacted) == ((), True)
        assert _details(store, "note") == [ERASED_NOTE, ERASED_NOTE]


def test_an_identifier_of_format_characters_alone_below_the_person_is_a_term(
    store: Store, library: Library
) -> None:
    """A stray zero-width space in an identifier column of a row below the person (#156) makes
    the term that ``normal`` empties one of theirs: empty and format-only values are erased,
    and free text loses its format characters, while the other rows' identifiers stay."""
    descriptors = library.descriptors(extra=[build.column("loans.code", "string", identifier=True)])
    layouts = {
        **library.layouts,
        "loans": Layout("loans", (*library.layouts["loans"].columns, ("code", "Code"))),
    }
    codes = {1: "c-1", 2.0: "\u200b", 3: "c-3", 4: "c-4"}
    loans = tuple((*loan, codes[loan[0]]) for loan in library.loans)

    def sources(members: bytes, kept: tuple[tuple[Any, ...], ...]) -> dict[str, Any]:
        found = library.sources(members=members)
        header = ("Loan", "Member", "Book", "Borrowed", "Days", "Code")
        return {**found, "loans": TypedSource(header, kept)}

    with store.pin() as pin:
        built = store.import_release(
            pin, "lib", descriptors, sources(library.members, loans), layouts
        )
        store.publish("lib", built.manifest.hash, "operator:ada")
    _note(store, {"empty": "", "bom": "\ufeff", "text": "a\u200bb c-1", "keep": "c-1", "c-3": 1})
    members = b"\n".join(line for line in library.members.split(b"\n") if KEY.encode() not in line)
    with store.pin() as pin:
        rest = store.import_release(
            pin,
            "lib",
            descriptors,
            sources(members, tuple(loan for loan in loans if KEY not in loan)),
            layouts,
        )
        store.publish("lib", rest.manifest.hash, "operator:ada")
    assert erase(store, "lib", "members", [KEY], "operator:ada").redacted
    assert _details(store, "note") == [
        {"empty": MARK, "bom": MARK, "text": "ab c-1", "keep": "c-1", MARK: 1}
    ]
