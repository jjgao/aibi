"""What accepting a proposal would change of a draft (SPEC §11.2, §12.3, D466), held to what the
accept then does.

**The domain** (``PROPOSED``): a field set where the draft has no entry, over one with an inference,
over one without, over a tombstone, and to the value it has; a removal with and without an
inference; a whole descriptor that is new, equal, that drops fields, and that was removed; a whole
removal; an extension member set and removed. Each is proposed on the release a session is open on
and on an earlier one (stale), and each on five drafts (``STARTS``): the release's, one edited
beside it, one that holds by hand what it proposes, one whose descriptor is removed, and one made by
an accept of another proposal.

**The verdict** is ``changes_oracle.agree``, which rebuilds the draft the accept made from the draft
before it and the preview's own JSON, on canonical bytes; it reads neither the preview nor what the
preview calls. The store's clock is stopped meanwhile, so that the one member that may differ, the
time of an entry, may not. Where the accept is refused, the preview is, with the same refusals, but
for their paths, which ``as_asked`` states by itself.

``REMADE`` holds the tables a preview names to what the build then does to each: cells and
statistics, for every field that either is computed from, set and removed."""

import json
import threading
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from tests.core.store import changes_oracle as oracle
from tests.core.store.conftest import parse
from tests.core.store.desk import (
    ADA,
    REGISTRY,
    Desk,
    Json,
    Opens,
    accept,
    desks,
    held,
    items,
    peopled,
    remove,
    reopened,
    said,
    set_,
)
from tests.core.store.set_aside import set_aside

import aibi
from aibi.core.catalog.service import Catalog, ToolRefused
from aibi.core.schema.catalog import DescribeColumn
from aibi.core.schema.curation import ChangeRequest
from aibi.core.schema.operator import AcceptPreview
from aibi.core.schema.pack_api import Pack, PackManifest, PackRegistry
from aibi.core.schema.refusals import Refusal
from aibi.core.store import build as builds
from aibi.core.store import changes, sessions, statistics
from aibi.core.store.changes import accept_preview
from aibi.core.store.edits import EditRefused, content_of
from aibi.core.store.erasure import erase
from aibi.core.store.proposals import curation_queue, reject_proposal
from aibi.core.store.store import Store, StoreRefused

Library = Any
NOW = "2026-06-01T00:00:00Z"
GRAIN = "/fields/grain"
NOTE = "/extensions/shelf/note"


@pytest.fixture
def opens(tmp_path: Path, library: Library) -> Iterable[Opens]:
    with desks(tmp_path, library) as make:
        yield make


# --- The preview against the accept ---------------------------------------------------------------

OVERDUE: Json = {
    "kind": "column",
    "id": "loans.overdue",
    "label": "Overdue",
    "fields": {
        "datatype": "number",
        "derived": {"op": "arith", "operator": "-", "args": ["days", 14]},
    },
}
COVERAGE: Json = {
    "kind": "coverage",
    "id": "cov:loans.member",
    "label": "Every member",
    "fields": {"relationship": "rel:loans.member", "parents": "all"},
}
Proposed = Callable[[Desk], Json]


def field(descriptor: str, pointer: str, value: Any) -> Proposed:
    return lambda desk: {"descriptor": descriptor, "pointer": pointer, "value": value}


def gone(descriptor: str, pointer: str = "") -> Proposed:
    return lambda desk: {"descriptor": descriptor, "pointer": pointer, "remove": True}


def whole(descriptor: str, **given: Any) -> Proposed:
    """The descriptor as the draft holds it, with other members; ``None`` leaves one out."""

    def proposed(desk: Desk) -> Json:
        body = {**desk.body(descriptor), **given}
        value = {name: member for name, member in body.items() if member is not None}
        return {"descriptor": descriptor, "pointer": "", "value": value}

    return proposed


PACKED = set_("dataset", "/fields/packs", ["shelf"])
PROPOSED: dict[str, tuple[Sequence[Json], Proposed]] = {
    "set, no entry": ((), field("books", GRAIN, "One book")),
    "set, over an inference": ((), field("members", "/definition", "Proposed")),
    "set, over an entry alone": ((set_("books", GRAIN, "A"),), field("books", GRAIN, "One book")),
    "set, over a tombstone": (
        (remove("members", "/definition"),),
        field("members", "/definition", "Proposed"),
    ),
    "set, equal": ((), field("members", "/definition", "As imported")),
    "removed, with an inference": ((), gone("members", "/definition")),
    "removed, without": ((set_("books", GRAIN, "A"),), gone("books", GRAIN)),
    "whole, new": (
        (),
        lambda desk: {"descriptor": COVERAGE["id"], "pointer": "", "value": COVERAGE},
    ),
    "whole, equal": ((), whole("loans.overdue")),
    "whole, fields dropped": (
        (set_("loans.overdue", "/fields/range", {"min": 0, "max": 99}),),
        whole("loans.overdue", definition=None, fields=OVERDUE["fields"], label="Late"),
    ),
    "whole, removed before": (
        (remove("loans.overdue", "/definition"), remove("loans.overdue")),
        lambda desk: {"descriptor": OVERDUE["id"], "pointer": "", "value": OVERDUE},
    ),
    "whole removal": ((remove("loans.overdue", "/definition"),), gone("loans.overdue")),
    "extension member": ((PACKED,), field("members", NOTE, {"n": [1, None]})),
    "extension member, removed": ((PACKED, set_("members", NOTE, 1)), gone("members", NOTE)),
}
STARTS = ("the release's", "edited beside", "held by hand", "descriptor removed", "accepted before")


def by_hand(proposed: Json) -> Json:
    """The edit that writes what a proposal proposes."""
    descriptor, pointer = proposed["descriptor"], proposed.get("pointer", "")
    if proposed.get("remove"):
        return remove(descriptor, pointer or None)
    if pointer:
        return set_(descriptor, pointer, proposed["value"])
    return {"op": "put", "descriptor": proposed["value"]}


def started(desk: Desk, start: str, proposed: Json) -> bool:
    """The draft edited before the accept; not where the store takes no such edit."""
    descriptor = proposed["descriptor"]
    present = {found.id for found in desk.store.descriptors(desk.draft)}
    if start == "the release's":
        return True
    if start == "held by hand":
        desk.change(by_hand(proposed))
        return True
    if start == "descriptor removed":
        if descriptor not in present or "." not in descriptor:
            return False
        desk.change(remove(descriptor))
        return True
    beside = descriptor if descriptor in present else "loans"
    if start == "edited beside":
        desk.change(set_(beside, "/label", "Edited"), set_("books.title", "/label", "Title"))
    else:
        desk.change(accept(desk.propose(beside, "/label", value="Accepted")))
    return True


def as_asked(refusal: Refusal) -> tuple[Any, ...]:
    """What the preview says of what a change of the one edit says."""
    said_, path = json.loads(refusal.model_dump_json()), refusal.path
    if path in ("/edits/0/proposal", "/edits/0/content"):
        path = None
    elif path is not None and path.startswith("/edits/0/"):
        path = path.replace("/edits/0", "", 1)
    assert path is None or path.startswith(("/proposal/", "/draft")), path
    return path, {name: member for name, member in said_.items() if name != "path"}


def refused(given: Callable[[], object]) -> list[Refusal]:
    with pytest.raises((StoreRefused, EditRefused)) as found:
        given()
    error = found.value
    return [error.refusal] if isinstance(error, StoreRefused) else list(error.refusals)


def as_written(refusal: Refusal) -> tuple[Any, ...]:
    said_ = json.loads(refusal.model_dump_json())
    return refusal.path, {name: member for name, member in said_.items() if name != "path"}


def alike(desk: Desk, proposal: int) -> list[Refusal]:
    """What the preview refuses, which is what the change refuses, in its order."""
    before = desk.draft
    shown = refused(lambda: desk.preview(proposal))
    asked = refused(lambda: desk.change(accept(proposal)))
    assert [as_written(found) for found in shown] == [as_asked(found) for found in asked]
    assert shown
    assert desk.draft == before
    return shown


def moved(store: Store, before: str, after: str) -> tuple[set[str], set[str]]:
    """The tables whose cells, and those whose statistics, are not what they were."""
    one, two = (
        {entry.id: entry.hash for entry in store.manifest(release).tables}
        for release in (before, after)
    )
    counted: list[dict[str, bytes]] = []
    for release in (before, after):
        blob = store.manifest(release).statistics
        assert blob is not None
        found = statistics.decode(store.blobs.read(blob))
        counted.append({t: json.dumps(s, sort_keys=True).encode() for t, s in found.items()})
    assert one.keys() == two.keys() == counted[0].keys() == counted[1].keys()
    return (
        {table for table in one if one[table] != two[table]},
        {table for table in one if counted[0][table] != counted[1][table]},
    )


def compared(desk: Desk, proposal: int, monkeypatch: pytest.MonkeyPatch) -> AcceptPreview | None:
    """The preview, held to the accept that is then made of the same draft; none where both are
    refused alike."""
    store = desk.store
    before, was = desk.draft, held(store, desk.draft)
    listed = next(p for p in curation_queue(store, "lib").proposals if p.id == proposal)
    with monkeypatch.context() as patch, store.pin() as pin:
        patch.setattr(store, "now", lambda: NOW)
        pin.manifest(before)
        try:
            preview = desk.preview(proposal)
        except EditRefused:
            alike(desk, proposal)
            return None
        desk.change({**accept(proposal), "content": preview.content})
        oracle.agree(was, held(store, desk.draft), items(preview))
        cells, counted = moved(store, before, desk.draft)
    assert (preview.dataset, preview.session, preview.draft) == (
        "lib",
        desk.opened.session,
        before,
    )
    assert preview.proposal == listed
    assert cells <= set(preview.rebuilds)
    assert counted <= {*preview.rebuilds, *preview.statistics}
    assert not {*preview.rebuilds} & {*preview.statistics}
    return preview


@pytest.mark.parametrize("stale", [False, True], ids=["latest", "stale"])
@pytest.mark.parametrize("name", PROPOSED)
def test_a_preview_is_what_the_accept_then_changes(
    opens: Opens, monkeypatch: pytest.MonkeyPatch, name: str, stale: bool
) -> None:
    edits, proposing = PROPOSED[name]
    met: Counter[str] = Counter()
    desk = opens(*edits)
    for start in STARTS:
        proposed = proposing(desk)
        number = desk.propose(**proposed)
        if stale:
            desk.change(set_("books.genre", "/label", f"Genre {start}"))
            desk.publish()
            desk = reopened(desk)
        base = desk.opened.base
        if started(desk, start, proposed):
            preview = compared(desk, number, monkeypatch)
            # 2 where the accept was made, 1 where both were refused.
            met[start] = 1 if preview is None else 2
            if preview is not None:
                assert preview.proposal.stale == stale
                if start == "the release's":
                    # The operator's own listing of the draft against its release says the same.
                    assert items(desk.page()) == items(preview)
                    assert desk.page().base == base
        desk.discard()
        reject_proposal(desk.store, "lib", number, ADA)
        desk = reopened(desk)
    assert met["the release's"] == met["edited beside"] == met["accepted before"] == 2, met
    assert met["held by hand"], met


def test_accepting_what_the_draft_holds_changes_nothing_of_it(opens: Opens) -> None:
    desk = opens()
    proposed = whole("loans.overdue")(desk)
    number = desk.propose(**proposed)
    preview = desk.preview(number)
    assert (preview.changes, preview.rebuilds, preview.statistics) == ([], [], [])
    before = desk.draft
    assert desk.change(accept(number)) == before
    # Decided nonetheless: it is not accepted twice.
    [found] = refused(lambda: desk.preview(number))
    assert (found.code, found.path) == ("UNKNOWN_PROPOSAL", None)


def test_an_entry_of_the_preview_is_the_operator_s_at_the_time_of_the_preview(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = opens()
    number = desk.propose("members")
    monkeypatch.setattr(desk.store, "now", lambda: NOW)
    given = (desk.store, "lib", desk.draft, number, "operator:grace")
    [change] = accept_preview(*given, registry=REGISTRY).changes
    assert change.after is not None
    assert change.after.entry is not None
    entry = change.after.entry
    assert (entry.by, entry.at, entry.status) == ("operator:grace", NOW, "asserted")


# --- The tables it makes again --------------------------------------------------------------------

BOOKS_SOURCE: Json = {"kind": "file", "name": "books", "original_name": "books.tsv"}
DELIMITED: Json = {"format": "delimited", "delimiter": ","}
Remade = tuple[Sequence[Json], Proposed, list[str], list[str]]
"""Edits published before, the proposal, and the tables it names: built, and counted again."""
REMADE: dict[str, Remade] = {
    "datatype": ((), field("members.joined", "/fields/datatype", "string"), ["members"], []),
    "missing_codes set": (
        (),
        field("books.genre", "/fields/missing_codes", {"cs": "UNKNOWN"}),
        ["books"],
        [],
    ),
    "missing_codes removed": (
        (set_("books.genre", "/fields/missing_codes", {"cs": "UNKNOWN"}),),
        gone("books.genre", "/fields/missing_codes"),
        ["books"],
        [],
    ),
    "list_syntax set": (
        (),
        field("members.interests", "/fields/list_syntax", DELIMITED),
        ["members"],
        [],
    ),
    "derived": (
        (),
        field(
            "loans.overdue",
            "/fields/derived",
            {"op": "arith", "operator": "-", "args": ["days", 7]},
        ),
        ["loans"],
        [],
    ),
    "derived column removed": ((), gone("loans.overdue"), ["loans"], []),
    "derived column new": (
        (remove("loans.overdue"),),
        lambda desk: {"descriptor": OVERDUE["id"], "pointer": "", "value": OVERDUE},
        ["loans"],
        [],
    ),
    "units set": ((), field("members.age", "/fields/units", "mo"), ["members"], []),
    "units removed": ((), gone("loans.days", "/fields/units"), ["loans"], []),
    "assumed set": (
        (),
        field("books.genre", "/fields/assumed", {"tokens": ["cs"], "value": "other"}),
        ["books"],
        [],
    ),
    "assumed removed": (
        (set_("books.genre", "/fields/assumed", {"tokens": ["cs"], "value": "other"}),),
        gone("books.genre", "/fields/assumed"),
        ["books"],
        [],
    ),
    "a parse setting": (
        (),
        field(
            "books",
            "/fields/source",
            {**BOOKS_SOURCE, "parse": parse(format="tsv", delimiter="\t", quote="'")},
        ),
        ["books"],
        [],
    ),
    "identifier set": ((), field("books.title", "/fields/identifier", True), [], ["books"]),
    "identifier removed": (
        (set_("books.title", "/fields/identifier", True),),
        gone("books.title", "/fields/identifier"),
        [],
        ["books"],
    ),
    "range set": ((), field("loans.days", "/fields/range", {"min": 0, "max": 5}), [], ["loans"]),
    "range removed": (
        (set_("loans.days", "/fields/range", {"min": 0, "max": 5}),),
        gone("loans.days", "/fields/range"),
        [],
        ["loans"],
    ),
    "permissible_values set": (
        (),
        field("books.genre", "/fields/permissible_values", {"values": [{"value": "zzz"}]}),
        [],
        ["books"],
    ),
    "permissible_values removed": (
        (set_("books.genre", "/fields/permissible_values", {"values": [{"value": "zzz"}]}),),
        gone("books.genre", "/fields/permissible_values"),
        [],
        ["books"],
    ),
    "a key set": (
        (remove("books", "/fields/primary_key"), remove("rel:loans.book")),
        field("books", "/fields/primary_key", ["title"]),
        [],
        ["books"],
    ),
    "a key removed": (
        (remove("rel:loans.book"),),
        gone("books", "/fields/primary_key"),
        [],
        ["books"],
    ),
    "a relationship new": (
        (remove("rel:loans.book"),),
        lambda desk: {
            "descriptor": "rel:loans.book",
            "pointer": "",
            "value": {
                "kind": "relationship",
                "id": "rel:loans.book",
                "label": "book",
                "fields": {
                    "child_table": "loans",
                    "child_columns": ["book_id"],
                    "parent_table": "books",
                    "parent_columns": ["book_id"],
                    "cardinality": "many-to-one",
                    "role": "book",
                },
            },
        },
        [],
        ["loans"],
    ),
    "a relationship removed": ((), gone("rel:loans.book"), [], ["loans"]),
    "a coverage new": ((), PROPOSED["whole, new"][1], [], []),
    "a coverage removed": (
        ({"op": "put", "descriptor": COVERAGE},),
        gone(COVERAGE["id"]),
        [],
        [],
    ),
    "a definition": ((), field("books", "/definition", "Volumes"), [], []),
}
CELLS_STAY = {"a parse setting", "units removed"}
"""What is built again to the same cells: that is known only once it is built."""


def test_the_tables_domain_has_every_field_a_table_is_built_or_counted_from() -> None:
    fields = builds._PARSE_FIELDS  # pyright: ignore[reportPrivateUsage]
    for name in (*fields, "a parse", "identifier", "range", "permissible", "a key"):
        assert any(case.startswith(name) for case in REMADE), name


@pytest.mark.parametrize("name", REMADE)
def test_the_tables_a_preview_names_are_those_whose_cells_and_statistics_may_move(
    opens: Opens, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    edits, proposing, rebuilds, recounted = REMADE[name]
    desk = opens(*edits)
    proposed = proposing(desk)
    number = desk.propose(**proposed)
    before = desk.draft
    with desk.store.pin() as pin:
        pin.manifest(before)
        preview = compared(desk, number, monkeypatch)
        assert preview is not None
        cells, counted = moved(desk.store, before, desk.draft)
    assert (preview.rebuilds, preview.statistics) == (rebuilds, recounted)
    # Each case moves what it is named for, or says that it does not.
    assert cells == (set() if name in CELLS_STAY else set(rebuilds))
    if recounted:
        assert counted == set(recounted)


# --- What is refused ------------------------------------------------------------------------------

PLAIN = Pack(
    manifest=PackManifest(id="shelf", version="1.0.0", results_version=1, requires_core=">=0.0.1"),
    extension_schemas={"table": {"type": "object", "properties": {"note": {"type": "string"}}}},
)
STRICT = PackRegistry([PLAIN], core_version=aibi.__version__)
"""The pack as another version of it would be, installed since the proposal was made."""


def row(desk: Desk, *, dataset: str = "lib", pointer: str = "", **given: Any) -> int:
    """A proposal as an earlier version of the server, or other packs, could have stored it: its
    own checks are not run."""
    fields = {"value": None, **given}
    with desk.store.db.transaction() as db:
        return desk.store.db.add_proposal(
            db,
            dataset=dataset,
            release=desk.opened.base,
            pointer=pointer,
            proposer="agent:helper",
            evidence=None,
            at=NOW,
            **fields,
        )


def rejected(desk: Desk) -> int:
    number = desk.propose("members")
    reject_proposal(desk.store, "lib", number, ADA)
    return number


def in_the_draft(desk: Desk) -> int:
    number = desk.propose("members")
    desk.change(accept(number))
    return number


def with_its_descriptor_gone(desk: Desk) -> int:
    number = desk.propose("loans.overdue")
    desk.change(remove("loans.overdue"))
    return number


def needed(desk: Desk) -> int:
    number = desk.propose("rel:loans.member", pointer="", remove=True)
    desk.change({"op": "put", "descriptor": COVERAGE})
    return number


NEW_COLUMN: Json = {
    "kind": "column",
    "id": "books.shelf",
    "label": "Shelf",
    "fields": {"datatype": "string"},
}
NEW_TABLE: Json = {"kind": "table", "id": "shelves", "label": "Shelves", "fields": {}}
REFUSED: dict[str, tuple[Callable[[Desk], int], str, str | None]] = {
    "never made": (lambda desk: 999, "UNKNOWN_PROPOSAL", None),
    "rejected": (rejected, "UNKNOWN_PROPOSAL", None),
    "accepted in the draft": (in_the_draft, "UNKNOWN_PROPOSAL", None),
    "another dataset's": (
        lambda desk: row(desk, dataset="other", descriptor="members", value="x", pointer="/label"),
        "UNKNOWN_PROPOSAL",
        None,
    ),
    "a descriptor the draft has not": (
        with_its_descriptor_gone,
        "UNKNOWN_DESCRIPTOR",
        None,
    ),
    "no such field": (
        lambda desk: row(desk, descriptor="members", pointer="/fields/nothing", value=1),
        "UNKNOWN_MEMBER",
        "/draft/members/fields/nothing",
    ),
    "a value no model takes": (
        lambda desk: row(desk, descriptor="members", pointer="/fields/grain", value=[1]),
        "WRONG_TYPE",
        "/draft/members/fields/grain",
    ),
    "a removal of nothing": (
        lambda desk: row(desk, descriptor="members", pointer=GRAIN, remove=True),
        "INVALID_VALUE",
        "/proposal/pointer",
    ),
    "a relationship that a coverage names": (
        needed,
        "UNKNOWN_DESCRIPTOR",
        "/draft/cov:loans.member/fields/relationship",
    ),
    "a pack not installed": (
        lambda desk: row(desk, descriptor="members", pointer="/extensions/other/n", value=1),
        "INVALID_VALUE",
        "/draft/members/extensions/other",
    ),
    "a new table": (
        lambda desk: row(desk, descriptor="shelves", value=NEW_TABLE),
        "COLUMNS_CHANGED",
        "/draft/shelves",
    ),
    "a table's removal": (
        lambda desk: row(desk, descriptor="books", remove=True),
        "COLUMNS_CHANGED",
        "/proposal/descriptor",
    ),
}


@pytest.mark.parametrize("name", REFUSED)
def test_what_a_change_refuses_before_its_build_the_preview_refuses_alike(
    opens: Opens, name: str
) -> None:
    making, code, path = REFUSED[name]
    desk = opens(PACKED)
    number = making(desk)
    [found, *_] = alike(desk, number)
    assert found.code == code
    assert found.path == path


def nested(depth: int) -> Any:
    value: Any = 1
    for _ in range(depth):
        value = [value]
    return value


NESTED = {
    "a field": lambda desk, value: {"pointer": NOTE, "value": value},
    "a whole descriptor": lambda desk, value: {
        "pointer": "",
        "value": {**desk.body("members"), "extensions": {"shelf": {"note": value}}},
    },
}
TOO_DEEP = "/members/extensions/shelf/note" + "/0" * 60


@pytest.mark.parametrize("depth", [60, 61, 62])
@pytest.mark.parametrize("form", NESTED)
def test_what_a_release_cannot_hold_for_its_depth_is_not_proposed_and_not_accepted(
    opens: Opens, form: str, depth: int
) -> None:
    """A release's list, the descriptor, its extensions and the pack's take 4 of the 64 levels."""
    desk = opens(PACKED)
    given = NESTED[form](desk, nested(depth))
    if depth == 60:
        number = desk.propose("members", **given)
        assert desk.preview(number).changes
        desk.change(accept(number))
        assert desk.page().changes
        desk.publish()
        return
    before = desk.draft
    by_operator = {**given, "descriptor": "members", "op": "set"}
    if not given["pointer"]:
        by_operator = {"op": "put", "descriptor": given["value"]}
    if not given["pointer"] and depth == 62:
        # Deeper than JSON is read at, by itself: no request holds it.
        for reading in (
            lambda: desk.propose("members", **given),
            lambda: desk.change(by_operator),
        ):
            with pytest.raises(ValidationError, match="nested too deep"):
                reading()
        return
    for root, refusing in (
        ("/descriptors", lambda: desk.propose("members", **given)),
        ("/draft", lambda: desk.change(by_operator)),
    ):
        [found] = refused(refusing)
        assert (found.code, found.path) == ("LIMIT_EXCEEDED", root + TOO_DEEP)
        assert found.limit is not None
        assert (found.limit.name, found.limit.max) == ("nesting_depth", 64)
    assert desk.draft == before


@pytest.mark.parametrize("form", NESTED)
def test_a_proposal_stored_deeper_than_a_release_holds_is_refused_in_words_and_can_be_rejected(
    opens: Opens, form: str
) -> None:
    """At the depth that a proposal could be stored at before it was refused."""
    desk = opens(PACKED)
    number = row(desk, descriptor="members", **NESTED[form](desk, nested(61)))
    [found] = alike(desk, number)
    assert (found.code, found.path) == ("LIMIT_EXCEEDED", "/draft" + TOO_DEEP)
    [asked] = refused(lambda: desk.change({**accept(number), "content": "sha256:" + "0" * 64}))
    assert (asked.code, asked.path) == ("CONFLICT", "/edits/0/content")
    reject_proposal(desk.store, "lib", number, ADA)
    assert not curation_queue(desk.store, "lib").proposals


def test_the_packs_now_installed_are_asked(opens: Opens) -> None:
    desk = opens(PACKED)
    number = desk.propose("members", pointer=NOTE, value=1)
    assert desk.preview(number).changes
    given = (desk.store, "lib", desk.draft, number, ADA)
    shown = refused(lambda: accept_preview(*given, registry=STRICT))
    request = ChangeRequest.model_validate({"edits": [accept(number)]})
    asked = refused(
        lambda: sessions.change(
            desk.store, "lib", desk.opened.handle, desk.draft, request, ADA, registry=STRICT
        )
    )
    assert [as_written(found) for found in shown] == [as_asked(found) for found in asked]
    assert shown


@pytest.mark.parametrize(
    "proposed",
    [
        {"descriptor": "loans", "pointer": "/fields/primary_key", "value": ["member_id"]},
        {"descriptor": "books.shelf", "value": NEW_COLUMN},
    ],
    ids=["the gate, on two loans of one member", "the source, which has no such column"],
)
def test_what_needs_the_data_is_shown_and_may_still_be_refused(
    opens: Opens, proposed: Json
) -> None:
    """The stated limit: the build and the gate read the tables, which a preview does not."""
    desk = opens()
    number = row(desk, **proposed)
    assert desk.preview(number).changes
    before = desk.draft
    assert refused(lambda: desk.change(accept(number)))
    assert desk.draft == before


def test_no_session_another_draft_and_a_waiting_redaction_are_refused_in_that_order(
    opens: Opens, library: Library
) -> None:
    desk, [read, *_] = peopled(opens, library)
    number, draft = desk.propose("books"), desk.draft
    desk.discard()
    assert not erase(desk.store, "lib", "members", [read.person], ADA).redacted
    [found] = refused(lambda: desk.preview(999, "sha256:" + "0" * 64))
    assert found.code == "NO_SESSION"
    desk = reopened(desk)
    [found] = refused(lambda: desk.preview(999, "sha256:" + "0" * 64))
    assert found.code == "CONFLICT"
    [found] = refused(lambda: desk.preview(999))
    assert found.code == "DATASET_BUSY"
    assert refused(lambda: desk.change(accept(number))) == [found]
    with set_aside(desk.store):
        assert desk.preview(number, draft).changes
    # Once the query ends the redaction runs, and the preview is given.
    read.query.release()
    assert desk.preview(number).changes


def test_an_answer_larger_than_the_limit_is_refused_and_never_cut(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = opens()
    number = desk.propose("members", value="x" * 500)
    size = len(desk.preview(number).model_dump_json().encode())
    monkeypatch.setattr(changes, "MAX_CHANGES_BYTES", size)
    assert desk.preview(number).changes
    # A page of the draft's changes sends a change that is larger by itself without its values; here
    # it would leave an answer within the bound that does not say what the removal takes away.
    monkeypatch.undo()
    desk.change(set_("members", "/definition", "x" * 5000))
    removal = desk.propose("members", remove=True)
    assert len(desk.preview(removal).model_dump_json().encode()) > 5000
    for refusing, bound in ((number, size - 1), (removal, 4000)):
        monkeypatch.setattr(changes, "MAX_CHANGES_BYTES", bound)
        [found] = refused(lambda refusing=refusing: desk.preview(refusing))
        assert found.code == "LIMIT_EXCEEDED"
        assert found.limit is not None
        assert (found.limit.name, found.limit.max) == ("changes_bytes", bound)
        assert "x" * 20 not in found.model_dump_json()


# --- The content an accept names ------------------------------------------------------------------


def named(desk: Desk, number: int, content: str) -> list[Refusal]:
    before = desk.draft
    found = refused(lambda: desk.change({**accept(number), "content": content}))
    assert desk.draft == before
    return found


def test_a_proposal_s_content_is_its_descriptor_pointer_value_and_removal(opens: Opens) -> None:
    desk = opens()
    proposed: list[Json] = [
        {"descriptor": "members", "pointer": "/definition", "value": "a"},
        {"descriptor": "books", "pointer": "/definition", "value": "a"},
        {"descriptor": "members", "pointer": "/label", "value": "a"},
        {"descriptor": "members", "pointer": "/definition", "value": "b"},
        {"descriptor": "members", "pointer": "/definition", "remove": True},
    ]
    numbers = [desk.propose(**given) for given in proposed]
    again = [desk.propose(**given, evidence="Another reason") for given in proposed]
    contents = [desk.preview(number).content for number in numbers]
    assert len(set(contents)) == len(contents)
    # Neither the evidence nor who proposed it is written by an accept.
    assert [desk.preview(number).content for number in again] == contents
    # A removal is told from a value of null.
    null = row(desk, descriptor="members", pointer=GRAIN, value=None)
    removal = row(desk, descriptor="members", pointer=GRAIN, remove=True)
    rows = {found.id: found for found in desk.store.db.proposals("lib")}
    assert content_of(rows[null]) != content_of(rows[removal])
    # Each is refused under any other's content, and taken under its own.
    for number, own in zip(numbers, contents, strict=True):
        for other in {*contents, "sha256:" + "0" * 64} - {own}:
            [found] = named(desk, number, other)
            assert (found.code, found.path) == ("CONFLICT", "/edits/0/content")
    desk.change({**accept(numbers[0]), "content": contents[0]})


def test_the_refused_edit_is_named_among_several(opens: Opens) -> None:
    desk = opens()
    one, two = desk.propose("members"), desk.propose("books")
    content = desk.preview(one).content
    before = desk.draft
    edits = [{**accept(one), "content": content}, {**accept(two), "content": content}]
    [found] = refused(lambda: desk.change(*edits))
    assert (found.code, found.path, desk.draft) == ("CONFLICT", "/edits/1/content", before)


def test_a_proposal_that_an_erasure_rewrote_is_not_accepted_as_what_was_shown(
    opens: Opens, library: Library
) -> None:
    """Over two sessions whose drafts have the same bytes, so that the draft does not tell them
    apart: only the content does."""
    desk, [read, *_] = peopled(opens, library)
    read.query.release()
    number = desk.propose("books", value=said(read.person))
    shown = desk.preview(number)
    draft = desk.draft
    desk.discard()
    erase(desk.store, "lib", "members", [read.person], ADA)
    desk = reopened(desk)
    assert desk.draft == draft == shown.draft
    [found] = named(desk, number, shown.content)
    assert (found.code, found.path) == ("CONFLICT", "/edits/0/content")
    assert read.person not in found.model_dump_json()
    again = desk.preview(number)
    assert again.content != shown.content
    assert read.person not in again.model_dump_json()
    desk.change({**accept(number), "content": again.content})


def test_a_proposal_rewritten_while_it_is_previewed_is_refused_not_shown_as_another(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = opens()
    number = desk.propose("members")
    real = sessions.applied

    def rewritten(*given: Any) -> Any:
        with desk.store.db.transaction() as db:
            db.execute("UPDATE proposals SET value = ? WHERE id = ?", ('"Other"', number))
        return real(*given)

    monkeypatch.setattr(sessions, "applied", rewritten)
    [found] = refused(lambda: desk.preview(number))
    assert (found.code, found.path) == ("CONFLICT", None)


# --- The release an opening names -----------------------------------------------------------------


def test_an_opening_that_names_the_latest_release_is_refused_once_it_is_another(
    opens: Opens,
) -> None:
    desk = opens()
    store, first = desk.store, desk.opened.base
    desk.discard()
    opened = sessions.open_session(store, "lib", ADA, release=first)
    assert (opened.base, opened.draft) == (first, first)
    desk = Desk(store, opened, opened.draft)
    desk.change(set_("members", "/label", "Readers"))
    desk.publish()
    [label] = [found for found in store.labels("lib") if found.label == 2]
    second = label.manifest

    def none_opened(release: str) -> None:
        [found] = refused(lambda: sessions.open_session(store, "lib", ADA, release=release))
        assert (found.code, found.path) == ("CONFLICT", None)
        assert store.db.open_session_of("lib") is None

    none_opened(first)
    store.withdraw("lib", 2, ADA)
    none_opened(second)
    opened = sessions.open_session(store, "lib", ADA, release=first)
    assert opened.base == first


def test_an_opening_without_a_release_to_open_is_refused_as_that_first(opens: Opens) -> None:
    desk = opens()
    store, base = desk.store, desk.opened.base
    [found] = refused(lambda: sessions.open_session(store, "lib", ADA, release="sha256:0"))
    assert found.code == "DATASET_BUSY"
    desk.discard()
    store.withdraw("lib", 1, ADA)
    [found] = refused(lambda: sessions.open_session(store, "lib", ADA, release=base))
    assert found.code == "UNKNOWN_RELEASE"


# --- The lock, the pins, and the store as it was --------------------------------------------------


def test_a_preview_writes_nothing_and_takes_no_slot(opens: Opens) -> None:
    desk = opens()
    numbers = [desk.propose("members"), desk.propose("loans.overdue", pointer="", remove=True)]

    def state() -> tuple[list[str], set[str]]:
        return list(desk.store.db.connection.iterdump()), set(desk.store.blobs.digests())

    before = state()
    with desk.store.exclusive("lib", "session"):
        assert all(desk.preview(number).changes for number in numbers)
        refused(lambda: desk.preview(999))
    assert state() == before
    assert not desk.store.pinned


def test_the_first_reads_are_one_moment_and_the_store_s_lock_is_free_after_them(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = opens()
    number = desk.propose("members")
    free: dict[str, bool] = {}

    def probed(holder: Any, name: str) -> None:
        real = getattr(holder, name)

        def read(*given: Any, **named: Any) -> Any:
            def take() -> None:
                taken = desk.store.lock.acquire(blocking=False)
                free.setdefault(name, taken)
                if taken:
                    desk.store.lock.release()

            other = threading.Thread(target=take)
            other.start()
            other.join()
            return real(*given, **named)

        monkeypatch.setattr(holder, name, read)

    probed(desk.store.db, "open_session_of")
    probed(desk.store, "latest")
    probed(desk.store, "waiting_redactions")
    probed(desk.store.db, "proposals")
    probed(sessions, "applied")
    probed(changes, "compared")
    assert desk.preview(number).changes
    assert free == {
        "open_session_of": False,
        "latest": False,
        "waiting_redactions": False,
        "proposals": False,
        "applied": True,
        "compared": True,
    }


def test_a_session_ended_and_swept_while_its_preview_is_made_is_still_readable(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = opens()
    desk.change(set_("books.genre", "/fields/missing_codes", {"cs": "UNKNOWN"}))
    number = desk.propose("members")
    monkeypatch.setattr(desk.store, "now", lambda: NOW)
    expected = desk.preview(number)
    real = sessions.applied
    ended: list[int] = []

    def discarded(*given: Any) -> Any:
        for pinned in (desk.opened.base, desk.draft):
            blobs = desk.store.manifest(pinned).blobs()
            assert {pinned.removeprefix("sha256:"), *blobs} <= desk.store.pinned.keys()
        desk.discard()
        desk.store._manifests.clear()  # pyright: ignore[reportPrivateUsage]
        desk.store._descriptors.clear()  # pyright: ignore[reportPrivateUsage]
        ended.append(1)
        return real(*given)

    monkeypatch.setattr(sessions, "applied", discarded)
    assert desk.preview(number) == expected
    assert ended
    assert not desk.store.blobs.exists(expected.draft.removeprefix("sha256:"))


# --- Who sees a draft -----------------------------------------------------------------------------


def test_readers_see_what_was_accepted_only_if_they_ask_for_the_draft(opens: Opens) -> None:
    """The words of D466: "Readers see the draft only if they ask for it (as @draft, or by its
    hash), from now until the session ends"."""
    desk = opens()
    number = desk.propose("members.name", value="Accepted text")
    desk.change(accept(number))
    catalog = Catalog(desk.store, registry=REGISTRY)

    def seen(release: int | str | None = None) -> bool:
        asked = DescribeColumn.model_validate(
            {"dataset": "lib", "column": "members.name", "release": release}
        )
        return "Accepted text" in catalog.describe_column(asked).model_dump_json()

    draft = desk.draft
    assert not seen()
    assert not seen(1)
    assert seen("draft")
    assert seen(draft)
    desk.discard()
    assert not seen()
    for ended in ("draft", draft):
        with pytest.raises(ToolRefused):
            seen(ended)
