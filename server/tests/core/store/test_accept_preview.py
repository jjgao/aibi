"""What accepting a proposal would change of a draft (SPEC §11.2, §12.3, D466), held to what the
accept then does.

**The domain** (``PROPOSED``): a field set where the draft has no entry, over one with an inference,
over one without, over a tombstone, and to the value it has; a removal with and without an
inference; an extension member set and removed; each of a table and of a derived column. A whole
descriptor that is new, equal, that drops fields, and that was removed; a whole removal. Each is
proposed on the release a session is open on and on an earlier one (stale), and each on eight drafts
(``STARTS``): the release's, one edited beside it, one that holds by hand what it proposes, one
whose descriptor is removed, and four made by accepts of other proposals. ``ENDS`` writes down how
every one of them ends, so that a pair that is refused is not taken for one that was held.

**The verdict** is ``changes_oracle.agree``, which rebuilds the draft the accept made from the draft
before it and the preview's own JSON, on canonical bytes; it reads neither the preview nor what the
preview calls. The store's clock is stopped meanwhile, so that the one member that may differ, the
time of an entry, may not. Where the accept is refused, the preview is, with the same refusals, but
for their paths, which ``as_asked`` states by itself. ``LISTED``
holds each member of the listing (``DraftChanges``) to the members of the preview that tell it, and
fails for one that is in neither.

``REMADE`` holds the tables a preview names to what the build then does to each: cells and
statistics, for every field that either is computed from, set and removed."""

import hashlib
import json
import threading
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
    moved,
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
from aibi.core.schema.operator import AcceptPreview, DraftChanges
from aibi.core.schema.pack_api import Pack, PackManifest, PackRegistry
from aibi.core.schema.refusals import Refusal
from aibi.core.store import build as builds
from aibi.core.store import changes, proposals, sessions
from aibi.core.store.changes import accept_preview, disclosure_between
from aibi.core.store.edits import EditRefused, content_of, edits_content
from aibi.core.store.edits import holds as holding_
from aibi.core.store.erasure import erase
from aibi.core.store.proposals import curation_queue, reject_proposal
from aibi.core.store.store import StoreRefused

Library = Any
NOW = "2026-06-01T00:00:00Z"
Compared = AcceptPreview | list[Refusal]
GRAIN = "/fields/grain"
NOTE = "/extensions/shelf/note"
RANGE = "/fields/range"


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


LATE = "loans.overdue"
"""A derived column, the one field's descriptor here that a session can remove."""
PACKED = set_("dataset", "/fields/packs", ["shelf"])


def of_a_field(identifier: str, bare: str) -> dict[str, tuple[Sequence[Json], Proposed]]:
    """The proposals of a field: of ``identifier``, whose definition was imported, and of ``bare``,
    which has no ``grain`` or, where it is a derived column, no ``range``."""
    defined = field(identifier, "/definition", "Proposed")
    unset, value = (RANGE, {"min": 0, "max": 9}) if "." in bare else (GRAIN, "One book")
    given = {"min": 3, "max": 9} if "." in bare else "A"
    note = set_(identifier, NOTE, 1)
    return {
        "set, no entry": ((), field(bare, unset, value)),
        "set, over an inference": ((), defined),
        "set, over an entry alone": ((set_(bare, unset, given),), field(bare, unset, value)),
        "set, over a tombstone": ((remove(identifier, "/definition"),), defined),
        "set, equal": ((), field(identifier, "/definition", "As imported")),
        "removed, with an inference": ((), gone(identifier, "/definition")),
        "removed, without": ((set_(bare, unset, given),), gone(bare, unset)),
        "extension member": ((PACKED,), field(identifier, NOTE, {"n": [1, None]})),
        "extension member, removed": ((PACKED, note), gone(identifier, NOTE)),
    }


PROPOSED: dict[str, tuple[Sequence[Json], Proposed]] = {
    **of_a_field("members", "books"),
    **{f"{name}, of {LATE}": case for name, case in of_a_field(LATE, LATE).items()},
    "whole, new": (
        (),
        lambda desk: {"descriptor": COVERAGE["id"], "pointer": "", "value": COVERAGE},
    ),
    "whole, equal": ((), whole(LATE)),
    "whole, fields dropped": (
        (set_(LATE, "/fields/range", {"min": 0, "max": 99}),),
        whole(LATE, definition=None, fields=OVERDUE["fields"], label="Late"),
    ),
    "whole, removed before": (
        (remove(LATE, "/definition"), remove(LATE)),
        lambda desk: {"descriptor": LATE, "pointer": "", "value": OVERDUE},
    ),
    "whole removal": ((remove(LATE, "/definition"),), gone(LATE)),
}
STARTS = (
    "the release's",
    "edited beside",
    "held by hand",
    "descriptor removed",
    "accepted beside",
    "another accepted there",
    "the whole accepted",
    "accepted, then edited away",
)
OPEN = "shown, 1 open again"
SOURCES = "not taken: COLUMNS_CHANGED"
"""The source's descriptors are not removed in a session (D245)."""


def ends(by_hand: str, removed: str, beside: str = "shown", whole: str = OPEN) -> tuple[str, ...]:
    """How the accept of one proposal ends on each of ``STARTS``: shown, and which other proposals
    it opens or accepts again; the code that the preview and the accept both refuse it with; or the
    code that the store refuses the start itself with."""
    return ("shown", "shown", by_hand, removed, beside, OPEN, whole, "shown, 1 accepted again")


ENDS: dict[str, tuple[str, ...]] = {
    "whole, new": ends("no change", "not taken: UNKNOWN_DESCRIPTOR"),
    "whole, equal": ("no change", *ends("no change", "shown", OPEN)[1:]),
    "whole, fields dropped": ends("no change", "shown", OPEN),
    "whole, removed before": ends("no change", "not taken: UNKNOWN_DESCRIPTOR"),
    "whole removal": ends("UNKNOWN_DESCRIPTOR", "UNKNOWN_DESCRIPTOR", OPEN),
}
for proposal_ in of_a_field(LATE, LATE):
    held_ = "INVALID_VALUE" if "removed" in proposal_ else "shown"
    # The whole descriptor accepted holds the definition it has.
    after_ = "shown" if proposal_ == "set, equal" else OPEN
    ENDS[proposal_] = ends(held_, SOURCES, whole=after_)
    ENDS[f"{proposal_}, of {LATE}"] = ends(held_, "UNKNOWN_DESCRIPTOR", whole=after_)


def test_how_many_accepts_are_shown_refused_or_not_reached() -> None:
    """The numbers D466 gives, each made twice: on the latest release and on an earlier one."""
    assert ENDS.keys() == PROPOSED.keys()
    found = [end for name in ENDS for end in ENDS[name]]
    assert (len(ENDS), len(STARTS), len(found)) == (23, 8, 184)
    shown = sum(end.startswith(("shown", "no change")) for end in found)
    not_taken = sum(end.startswith("not taken") for end in found)
    assert (shown, not_taken, len(found) - shown - not_taken) == (156, 11, 17)


def by_hand(proposed: Json) -> Json:
    """The edit that writes what a proposal proposes."""
    descriptor, pointer = proposed["descriptor"], proposed.get("pointer", "")
    if proposed.get("remove"):
        return remove(descriptor, pointer or None)
    if pointer:
        return set_(descriptor, pointer, proposed["value"])
    return {"op": "put", "descriptor": proposed["value"]}


def started(desk: Desk, start: str, proposed: Json) -> str | None:
    """The draft edited before the accept; where the store does not take the edit, its refusal's
    code."""
    descriptor, pointer = proposed["descriptor"], proposed.get("pointer", "")
    present = {found.id for found in desk.store.descriptors(desk.draft)}
    beside = descriptor if descriptor in present else "loans"
    body = desk.body(descriptor) if descriptor in present else proposed.get("value")
    if start == "the release's":
        return None
    if start == "held by hand":
        edits = [by_hand(proposed)]
    elif start == "descriptor removed":
        edits = [remove(descriptor)]
    elif start == "edited beside":
        edits = [set_(beside, "/label", "Edited"), set_("books.title", "/label", "Title")]
    else:
        if start == "accepted beside":
            made = desk.propose(beside, "/label", value="Accepted")
        elif start == "another accepted there" and pointer:
            another = {"min": 1, "max": 9} if pointer == RANGE else "Another"
            made = desk.propose(descriptor, pointer, value=another)
        elif start == "accepted, then edited away":
            made = desk.propose(**proposed, evidence="Made before")
        else:
            assert isinstance(body, dict)
            made = desk.propose(descriptor, "", value={**body, "label": "Another"})
        edits = [accept(made)]
    try:
        desk.change(*edits)
        if start == "accepted, then edited away":
            away = {"op": "put", "descriptor": body}
            if pointer:
                value = {"min": 2, "max": 9} if pointer == RANGE else "Away"
                away = set_(descriptor, pointer, value)
            elif not proposed.get("remove"):
                away = set_(descriptor, "/label", "Away")
            desk.change(away)
    except EditRefused as error:
        return str(error.refusals[0].code)
    return None


def told(preview: AcceptPreview) -> str:
    """What a preview is, in the words of ``ENDS``."""
    words = ["shown" if preview.changes else "no change"]
    if preview.no_longer_accepted:
        words.append(f"{len(preview.no_longer_accepted)} open again")
    if preview.accepted_again:
        words.append(f"{len(preview.accepted_again)} accepted again")
    return ", ".join(words)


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


def open_again(desk: Desk) -> set[int]:
    """The proposals that a publish of the draft would mark accepted, as D463 lists them."""
    return {found.id for page in desk.pages() for found in page.accepted}


FOLLOWS = "it follows from the others"
UNBUILT = "it is of the manifest that the accept builds, whose hash no preview has"
LISTED: dict[str, str | None] = {
    "dataset": "dataset",
    "session": "session",
    "base": FOLLOWS,  # the session's, which no change moves
    "draft": "draft",
    "state": "state",
    "total": FOLLOWS,
    "changes": "changes",
    "cells": "rebuilds",
    "statistics": "statistics",
    "report": "report_may_change",
    "disclosure": "disclosure",
    "other": "other_may_change",
    "withdrawn": UNBUILT,
    "accepted": "no_longer_accepted accepted_again",
    "next": FOLLOWS,
}
"""Each member of D463's listing of a draft's changes, and those of a preview that say what an
accept does to it. A member that the listing gains is here only once the preview deals with it."""


def test_every_member_of_the_listing_of_a_draft_s_changes_has_its_own_in_a_preview() -> None:
    assert LISTED.keys() == DraftChanges.model_fields.keys()
    told = {
        name
        for given in LISTED.values()
        if given not in (FOLLOWS, UNBUILT)
        for name in str(given).split()
    }
    # The rest of a preview is about the proposal and what an accept can name.
    named_ = {"proposal", "content", "edits_content"}
    assert told | named_ == AcceptPreview.model_fields.keys()


def compared(desk: Desk, proposal: int, monkeypatch: pytest.MonkeyPatch) -> Compared:
    """The preview, held to the accept that is then made of the same draft, for every member of
    ``LISTED``; the refusals where both are refused alike."""
    store = desk.store
    before, was, first = desk.draft, held(store, desk.draft), desk.page()
    accepted = open_again(desk)
    listed = next(p for p in curation_queue(store, "lib").proposals if p.id == proposal)
    with monkeypatch.context() as patch, store.pin() as pin:
        patch.setattr(store, "now", lambda: NOW)
        pin.manifest(before)
        try:
            preview = desk.preview(proposal)
        except EditRefused:
            return alike(desk, proposal)
        desk.change({**accept(proposal), "content": preview.content}, state=preview.state)
        oracle.agree(was, held(store, desk.draft), items(preview))
        found = moved(store, before, desk.draft)
    now = open_again(desk)
    assert (preview.dataset, preview.session, preview.draft) == (
        "lib",
        desk.opened.session,
        before,
    )
    assert preview.state == first.state
    assert preview.proposal == listed
    assert found.cells <= set(preview.rebuilds)
    assert found.statistics <= {*preview.rebuilds, *preview.statistics}
    assert not {*preview.rebuilds} & {*preview.statistics}
    # Never silent where one moves; that one is named and stays is counted by the tests of it.
    assert found.report <= preview.report_may_change
    assert found.other <= preview.other_may_change
    assert preview.no_longer_accepted == sorted(accepted - now)
    assert preview.accepted_again == sorted(now - accepted - {proposal})
    assert proposal in now
    # The answer names the edit that the change then ran.
    ran = ChangeRequest.model_validate(
        {"edits": [{**accept(proposal), "content": preview.content}]}
    )
    assert preview.edits_content == edits_content(ran.edits)
    if first.draft == first.base:
        after = desk.page()
        assert after.cells == sorted(found.cells)
        assert after.statistics == sorted(found.statistics)
        assert (after.report, after.other) == (found.report, found.other)
        assert after.disclosure == preview.disclosure
        # The operator's own listing of the draft against its release says the same.
        assert items(after) == items(preview)
        assert after.base == first.base
    return preview


@pytest.mark.parametrize("stale", [False, True], ids=["latest", "stale"])
@pytest.mark.parametrize("name", PROPOSED)
def test_a_preview_is_what_the_accept_then_changes(
    opens: Opens, monkeypatch: pytest.MonkeyPatch, name: str, stale: bool
) -> None:
    edits, proposing = PROPOSED[name]
    desk = opens(*edits)
    found_: list[str] = []
    for start in STARTS:
        proposed = proposing(desk)
        number = desk.propose(**proposed)
        if stale:
            desk.change(set_("books.genre", "/label", f"Genre {start}"))
            desk.publish()
            desk = reopened(desk)
        not_taken = started(desk, start, proposed)
        if not_taken is None:
            found = compared(desk, number, monkeypatch)
            if isinstance(found, AcceptPreview):
                assert found.proposal.stale == stale
                found_.append(told(found))
            else:
                found_.append(str(found[0].code))
        else:
            found_.append(f"not taken: {not_taken}")
        desk.discard()
        reject_proposal(desk.store, "lib", number, ADA)
        desk = reopened(desk)
    assert dict(zip(STARTS, found_, strict=True)) == dict(zip(STARTS, ENDS[name], strict=True))


def test_a_descriptor_put_back_goes_on_from_the_version_it_was_removed_at(opens: Opens) -> None:
    """D243, whose tombstone's version the listing shows and whose own it does not."""
    desk = opens(set_(LATE, "/label", "Renamed"))
    desk.change(remove(LATE))
    desk.publish()
    desk = reopened(desk)
    [tombstone] = [found for found in desk.store.tombstones(desk.draft) if found.pointer == ""]
    assert tombstone.version == 2
    desk.change(accept(desk.propose(LATE, "", value=OVERDUE)))
    [found] = [d for d in desk.store.descriptors(desk.draft) if d.id == LATE]
    assert found.version == 3


def test_accepting_what_the_draft_holds_changes_nothing_of_it(opens: Opens) -> None:
    desk = opens()
    proposed = whole("loans.overdue")(desk)
    number = desk.propose(**proposed)
    preview = desk.preview(number)
    assert (preview.changes, preview.rebuilds, preview.statistics) == ([], [], [])
    assert (preview.report_may_change, preview.other_may_change) == (False, False)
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
ASSUMED = "/fields/assumed"
ASSUMING = set_("books.genre", ASSUMED, {"tokens": ["cs"], "value": "other"})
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
        field("books.genre", ASSUMED, ASSUMING["value"]),
        ["books"],
        [],
    ),
    "assumed removed": (
        (ASSUMING,),
        gone("books.genre", ASSUMED),
        ["books"],
        [],
    ),
    "assumed changed": (
        (ASSUMING,),
        field("books.genre", ASSUMED, {"tokens": ["zz"], "value": "other"}),
        ["books"],
        [],
    ),
    "assumed changed, none of it in a cell": (
        (ASSUMING,),
        field("books.genre", ASSUMED, {"tokens": ["cs", "zz"], "value": "other"}),
        ["books"],
        [],
    ),
    "missing_codes beside an assumption": (
        (ASSUMING,),
        field("books.title", "/fields/missing_codes", {"zz": "UNKNOWN"}),
        ["books"],
        [],
    ),
    "missing_codes beside no assumption in its table": (
        (ASSUMING,),
        field("members.name", "/fields/missing_codes", {"zz": "UNKNOWN"}),
        ["members"],
        [],
    ),
    "identifier beside an assumption": (
        (ASSUMING,),
        field("books.title", "/fields/identifier", True),
        [],
        ["books"],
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
CELLS_STAY = {
    "a parse setting",
    "units removed",
    "assumed changed, none of it in a cell",
}
"""What is built again to the same cells: that is known only once it is built."""
REPORTS = {
    "assumed set": True,
    "assumed removed": True,
    "assumed changed": True,
    "assumed changed, none of it in a cell": False,
    "missing_codes beside an assumption": False,
}
"""The cases whose preview says that the import report may change, and whether it then does: a count
made again may be what it was, which is known only once it is made."""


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
        assert isinstance(preview, AcceptPreview)
        found = moved(desk.store, before, desk.draft)
        told = disclosure_between(
            desk.store.descriptors(before), desk.store.descriptors(desk.draft)
        )
    assert (preview.rebuilds, preview.statistics) == (rebuilds, recounted)
    # What makes a table again may show what was hidden: the preview says so of that table (D468).
    assert preview.disclosure == told
    said = {one.split(".")[0] for one in (*told.counting, *told.identifiers.on)}
    assert {*rebuilds, *recounted} <= said | {one.split(".")[0] for one in told.identifiers.off}
    assert preview.report_may_change == (name in REPORTS)
    assert found.report == REPORTS.get(name, False)
    # No table of the library was reshaped: tests/core/importers/test_reshaped.py has one.
    assert (preview.other_may_change, found.other) == (False, False)
    # Each case moves what it is named for, or says that it does not.
    assert found.cells == (set() if name in CELLS_STAY else set(rebuilds))
    if recounted:
        assert found.statistics == set(recounted)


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


def read_with(desk: Desk, delimiter: str | None) -> Json:
    """The members' source, a text file, read with another delimiter, or without settings."""
    source = desk.body("members")["fields"]["source"]
    parse = source.pop("parse")
    return source if delimiter is None else {**source, "parse": {**parse, "delimiter": delimiter}}


NEW_COLUMN: Json = {
    "kind": "column",
    "id": "books.shelf",
    "label": "Shelf",
    "fields": {"datatype": "string"},
}
NEW_TABLE: Json = {"kind": "table", "id": "shelves", "label": "Shelves", "fields": {}}
REFUSED: dict[str, tuple[Callable[[Desk], int], str, str | None]] = {
    "a column the source has not": (
        lambda desk: row(desk, descriptor="books.shelf", value=NEW_COLUMN),
        "COLUMNS_CHANGED",
        "/draft/books.shelf",
    ),
    "a derived column's own datatype": (
        lambda desk: row(
            desk, descriptor="loans.overdue", pointer="/fields/datatype", value="string"
        ),
        "INVALID_VALUE",
        "/draft/loans.overdue/fields/datatype",
    ),
    "the units a derivation reads": (
        lambda desk: row(desk, descriptor="members.age", pointer="/fields/units", remove=True),
        "UNITS_UNCONVERTIBLE",
        "/draft/members.age_months/fields/derived/input",
    ),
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
    "a text file's parse settings taken away": (
        lambda desk: row(
            desk, descriptor="members", pointer="/fields/source", value=read_with(desk, None)
        ),
        "UNPARSEABLE_SOURCE",
        "/draft/members",
    ),
    "a delimiter that is the quote": (
        lambda desk: row(
            desk, descriptor="members", pointer="/fields/source", value=read_with(desk, '"')
        ),
        "UNPARSEABLE_SOURCE",
        "/draft/members/fields/source/parse",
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


def test_a_proposal_made_after_the_first_read_is_refused_as_one_that_is_not_there(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = opens()
    first = desk.propose("members")
    real, made = desk.store.db.proposals, []

    def later(*given: Any, **named_: Any) -> Any:
        found = real(*given, **named_)
        if not made:
            made.append(0)
            made.append(desk.propose("books"))
        return found

    monkeypatch.setattr(desk.store.db, "proposals", later)
    [found] = refused(lambda: desk.preview(first + 1))
    monkeypatch.undo()
    assert made == [0, first + 1]
    assert (found.code, found.path) == ("UNKNOWN_PROPOSAL", None)
    # In the words of the edit.
    desk.change(accept(first + 1))
    [again] = refused(lambda: desk.change(accept(first + 1)))
    assert found.message == again.message
    assert again.path == "/edits/0/proposal"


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


@pytest.mark.parametrize("by", ["the gate, on two loans of one member", "the source's header"])
def test_what_needs_the_data_is_shown_and_may_still_be_refused(opens: Opens, by: str) -> None:
    """The stated limit: the build and the gate read the tables, which a preview does not."""
    desk = opens()
    given: Json = {"descriptor": "loans", "pointer": "/fields/primary_key", "value": ["member_id"]}
    if by == "the source's header":
        given = {
            "descriptor": "members",
            "pointer": "/fields/source",
            "value": read_with(desk, ";"),
        }
    number = row(desk, **given)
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


def test_the_limit_is_of_the_whole_answer_and_not_of_the_changes_alone(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A proposal that changes nothing is shown with all it proposes."""
    desk = opens(set_("members", "/definition", "x" * 5000))
    number = desk.propose("members", "", value=desk.body("members"))
    shown = desk.preview(number)
    assert shown.changes == []
    size = len(shown.model_dump_json().encode())
    assert size > 5000
    monkeypatch.setattr(changes, "MAX_CHANGES_BYTES", size - 1)
    [found] = refused(lambda: desk.preview(number))
    assert found.code == "LIMIT_EXCEEDED"


# --- The other proposals of the session -----------------------------------------------------------


def test_the_other_proposals_that_an_accept_opens_or_accepts_again_are_named(opens: Opens) -> None:
    desk = opens()
    given: tuple[Json, ...] = (
        {"value": "A"},
        {"value": "B"},
        {"value": "A", "evidence": "Another reason"},
    )
    first, second, third = (desk.propose("members", **proposed) for proposed in given)
    beside = desk.propose("books")
    desk.change(accept(first), accept(beside))

    def lists(number: int) -> tuple[list[int], list[int]]:
        found = desk.preview(number)
        return found.no_longer_accepted, found.accepted_again

    assert lists(second) == ([first], [])
    assert lists(third) == ([], [])
    desk.change(accept(second))
    assert open_again(desk) == {second, beside}
    assert lists(third) == ([second], [first])
    # The one that is accepted is not its own effect, though it was accepted before.
    assert lists(first) == ([second], [])
    desk.change(accept(third))
    assert open_again(desk) == {first, beside, third}


def replaying(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """The ids of the proposals replayed from now on, in order."""
    found: list[int] = []

    def holds(descriptors: Any, proposal: Any) -> bool:
        found.append(proposal.id)
        return holding_(descriptors, proposal)

    monkeypatch.setattr(proposals, "holds", holds)
    return found


def test_only_the_proposals_of_what_an_accept_changes_are_replayed(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The others are held by the draft and by the result, or by neither."""
    desk = opens()
    of_it = [desk.propose("members"), desk.propose("members", "/label", value="People")]
    beside = [desk.propose(identifier) for identifier in ("books", "loans", LATE)]
    desk.change(*map(accept, (*of_it, *beside)))
    other = desk.propose("members", value="Another")
    same = desk.propose("members", "", value=desk.body("members"))
    replayed = replaying(monkeypatch)
    assert desk.preview(other).no_longer_accepted == of_it[:1]
    assert replayed == [*of_it, *of_it]
    replayed.clear()
    assert desk.preview(same).changes == []
    assert replayed == []


# --- The state an accept names --------------------------------------------------------------------


def refused_at_another_state(desk: Desk, shown: AcceptPreview) -> None:
    """The accept of what was shown, at the state shown: refused, with nothing written."""
    before = (desk.draft, desk.page())
    with pytest.raises(StoreRefused) as refused:
        desk.change({**accept(shown.proposal.id), "content": shown.content}, state=shown.state)
    assert (refused.value.refusal.code, refused.value.refusal.path) == ("CONFLICT", None)
    assert (desk.draft, desk.page()) == before


@pytest.mark.parametrize("guarded", [True, False], ids=["shown again", "no guard"])
def test_an_accept_from_another_window_that_leaves_the_draft_s_bytes_is_told_by_the_state(
    opens: Opens, guarded: bool
) -> None:
    desk = opens()
    body = desk.body("members")
    first = desk.propose("members", "", value=body)
    second = desk.propose("members", "", value={**body, "label": "People"})
    shown = desk.preview(second)
    assert (shown.no_longer_accepted, shown.accepted_again) == ([], [])
    draft = desk.draft
    desk.change(accept(first))
    assert desk.draft == draft
    refused_at_another_state(desk, shown)
    now = desk.preview(second)
    assert (now.draft, now.content, now.edits_content) == (
        shown.draft,
        shown.content,
        shown.edits_content,
    )
    assert now.no_longer_accepted == [first]
    if guarded:
        desk.change({**accept(second), "content": now.content}, state=now.state)
    else:
        desk.change(accept(second))
    assert open_again(desk) == {second}


@pytest.mark.parametrize("meanwhile", [False, True], ids=["after it", "while it is worked out"])
def test_a_rejection_after_a_preview_read_the_session_is_told_by_the_state(
    opens: Opens, monkeypatch: pytest.MonkeyPatch, meanwhile: bool
) -> None:
    desk = opens()
    first, second, third = (
        desk.propose("members", value=value, evidence=why)
        for value, why in (("A", "One"), ("B", "Two"), ("A", "Three"))
    )
    desk.change(accept(first))
    desk.change(accept(second))
    if meanwhile:
        real = changes.held

        def rejected(*given: Any, **named: Any) -> Any:
            monkeypatch.setattr(changes, "held", real)
            reject_proposal(desk.store, "lib", first, ADA)
            return real(*given, **named)

        monkeypatch.setattr(changes, "held", rejected)
    shown = desk.preview(third)
    if not meanwhile:
        assert (shown.no_longer_accepted, shown.accepted_again) == ([second], [first])
        reject_proposal(desk.store, "lib", first, ADA)
    refused_at_another_state(desk, shown)
    now = desk.preview(third)
    assert (now.no_longer_accepted, now.accepted_again) == ([second], [])
    desk.change({**accept(third), "content": now.content}, state=now.state)
    assert open_again(desk) == {third}


# --- The content an accept names ------------------------------------------------------------------


def digest(written: str) -> str:
    return "sha256:" + hashlib.sha256(written.encode()).hexdigest()


def test_a_content_is_the_digest_of_bytes_that_anybody_can_write(opens: Opens) -> None:
    """RFC 8785: no space, ``1.0`` as ``1``, text as it is and names by their UTF-16 code units."""
    desk = opens(PACKED)
    value = {"z": [None, True], "\ufb00": 1.0, "\U0001f600": "caf\xe9", "a": '"'}
    shown = desk.preview(desk.propose("members", NOTE, value=value))
    assert shown.content == digest(
        '{"descriptor":"members","pointer":"/extensions/shelf/note","remove":false,'
        '"value":{"a":"\\"","z":[null,true],"\U0001f600":"caf\xe9","\ufb00":1}}'
    )
    number = shown.proposal.id
    assert shown.edits_content == digest(
        f'[{{"content":"{shown.content}","op":"accept","proposal":{number}}}]'
    )
    removal = desk.preview(desk.propose("members", remove=True))
    assert removal.content == digest(
        '{"descriptor":"members","pointer":"/definition","remove":true,"value":null}'
    )


def test_what_names_a_change_s_edits_is_the_digest_of_them_without_their_defaults() -> None:
    given = {
        "edits": [
            {"value": None, "op": "set", "descriptor": "members", "pointer": "/x", "evidence": "e"},
            {"op": "set", "descriptor": "b", "pointer": "/x", "value": 1.0, "evidence": None},
            {"op": "confirm", "descriptor": "b", "pointers": None},
            {"op": "put", "descriptor": {"id": "\xe9", "definition": None, "fields": {}}},
            {"op": "accept", "proposal": 3, "content": None},
            {"op": "remove_descriptor", "descriptor": "b"},
        ]
    }
    edits = ChangeRequest.model_validate(given).edits
    whole_ = (
        '{"descriptor":"members","evidence":"e","op":"set","pointer":"/x","value":null}',
        '{"descriptor":"b","op":"set","pointer":"/x","value":1}',
        '{"descriptor":"b","op":"confirm"}',
        '{"descriptor":{"definition":null,"fields":{},"id":"\xe9"},"op":"put"}',
        '{"op":"accept","proposal":3}',
        '{"descriptor":"b","op":"remove_descriptor"}',
    )
    assert edits_content(edits) == digest(f"[{','.join(whole_)}]")
    assert edits_content(edits[::-1]) == digest(f"[{','.join(whole_[::-1])}]")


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
