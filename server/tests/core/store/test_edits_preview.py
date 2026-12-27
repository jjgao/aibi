"""What edits would change of a draft (SPEC §11.2, §12.3, D471), held to what a change by them does.

**The domain** (``CASES``): one field of a derived column, whose descriptor a session can remove, in
five states (``STATES``: no value and no entry, an entry with an inference, an entry alone, an entry
of an operator over an inference, a tombstone), on four drafts (``STARTS``: the release's, one
edited beside it, and two in which a proposal was accepted, for the field and for the whole
descriptor); and on each every operation but ``accept`` (``OPS``: a value set, the one it has set,
with evidence; removed; confirmed by its pointer, with evidence, and with all the others; the
descriptor put as it is, with another value, without the field; the descriptor removed) alone, and
every ordered pair of those of ``PAIRED``, which leaves out the three that differ from another only
in what they say (their order has a test of its own). The draft edited beside the field takes the
operations alone.

**The verdict** (``held_to_the_change``) is ``changes_oracle.agree``, which rebuilds the draft that
the change made from the one before it and the answer's own JSON; the two manifests, read by
``desk.moved``; and the operator's listing of the draft before and after, for the proposals and the
settings of disclosure. None of them reads the preview, or what works it out. Which cases are
refused, with which code and at which edit, is told beforehand by ``expected``, from what each
operation needs alone, so that a case that is refused is not taken for one that was held.

**The walks** make random lists of random edits, of every operation and of every kind of descriptor
(``OF_A_KIND``), each previewed and then made; accepts of proposals between them, and edits that
give a draft again what a proposal it was edited away from gave."""

import hashlib
import json
import random
import threading
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from itertools import product
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError
from tests.core.store import changes_oracle as oracle
from tests.core.store.desk import (
    ADA,
    REGISTRY,
    Desk,
    Json,
    Opens,
    accept,
    desks,
    held,
    moved,
    peopled,
    remove,
    reopened,
    set_,
)
from tests.core.store.test_accept_preview import (
    ASSUMING,
    COVERAGE,
    FOLLOWS,
    LATE,
    LISTED,
    NEW_COLUMN,
    NEW_TABLE,
    NOTE,
    OVERDUE,
    PACKED,
    RANGE,
    STRICT,
    UNBUILT,
    as_written,
    nested,
    open_again,
    read_with,
    refused,
)

from aibi.core.schema.curation import DraftEdit
from aibi.core.schema.descriptors import RELEASE_KINDS
from aibi.core.schema.jsonio import canonical
from aibi.core.schema.loading import load_request
from aibi.core.schema.operator import DraftChanges, EditsPreview, EditsPreviewRequest
from aibi.core.schema.refusals import Refusal
from aibi.core.store import build, changes, proposals, sessions
from aibi.core.store.changes import edits_preview
from aibi.core.store.edits import edits_content
from aibi.core.store.erasure import erase
from aibi.core.store.tombstones import Tombstone

Library = Any
NOW = "2026-06-01T00:00:00Z"
NONE = "sha256:" + "0" * 64
READ: TypeAdapter[DraftEdit] = TypeAdapter(DraftEdit)


@pytest.fixture
def opens(tmp_path: Path, library: Library) -> Iterable[Opens]:
    with desks(tmp_path, library) as make:
        yield make


def preview(desk: Desk, *edits: Json, draft: str | None = None, by: str = ADA) -> EditsPreview:
    request = EditsPreviewRequest.model_validate(
        {"draft": draft or desk.draft, "edits": list(edits)}
    )
    given = (desk.store, "lib", request.draft, request.edits, by)
    return edits_preview(*given, registry=REGISTRY)


def put(descriptor: Json) -> Json:
    return {"op": "put", "descriptor": descriptor}


def confirm(descriptor: str, *pointers: str, **given: Any) -> Json:
    named = {"pointers": list(pointers)} if pointers else {}
    return {"op": "confirm", "descriptor": descriptor, **named, **given}


# --- The preview against the change ---------------------------------------------------------------


def test_every_member_of_the_listing_of_a_draft_s_changes_has_its_own_in_a_preview() -> None:
    """``LISTED`` holds the listing's members to a preview's, and fails for a new one."""
    assert LISTED.keys() == DraftChanges.model_fields.keys()
    told = {
        name
        for given in LISTED.values()
        if given not in (FOLLOWS, UNBUILT)
        for name in str(given).split()
    }
    assert told | {"edits", "edits_content"} == EditsPreview.model_fields.keys()


def declared(before: DraftChanges, after: DraftChanges) -> Json:
    """Some of what of disclosure moved between two drafts of one base, from the two listings
    against it: the answer has these, and may have more."""
    one, two = (json.loads(page.model_dump_json())["disclosure"] for page in (before, after))
    found: Json = {
        name: {"before": one[name]["after"], "after": two[name]["after"]}
        for name in ("min_cell_count", "allow_row_ids")
    }
    for name in ("withheld", "identifiers"):
        (on, off), (now_on, now_off) = (
            (set(given[name]["on"]), set(given[name]["off"])) for given in (one, two)
        )
        found[name] = {
            "on": sorted((now_on - on) | (off - now_off)),
            "off": sorted((on - now_on) | (now_off - off)),
        }
    return found


def held_to_the_change(
    desk: Desk, edits: Sequence[Json], monkeypatch: pytest.MonkeyPatch
) -> EditsPreview | list[Refusal]:
    """The preview, held in every member to the change that is then made of the same draft, which
    names what the preview showed; the refusals, where both are refused in the same words at the
    same places."""
    store, before, first = desk.store, desk.draft, desk.page()
    was, accepted = held(store, before), open_again(desk)
    with monkeypatch.context() as patch, store.pin() as pin:
        patch.setattr(store, "now", lambda: NOW)
        pin.manifest(before)
        try:
            shown = preview(desk, *edits)
        except changes.EditRefused:
            given = refused(lambda: preview(desk, *edits))
            asked = refused(lambda: desk.change(*edits))
            assert list(map(as_written, given)) == list(map(as_written, asked))
            assert desk.draft == before
            return asked
        desk.change(*edits, state=shown.state)
        told = json.loads(shown.model_dump_json())
        oracle.agree(was, held(store, desk.draft), told["changes"])
        found = moved(store, before, desk.draft)
        drafts = store.descriptors(before), store.descriptors(desk.draft)
    now, after = open_again(desk), desk.page()
    assert (shown.dataset, shown.session, shown.draft) == ("lib", desk.opened.session, before)
    assert shown.state == first.state
    # The edits given back are those read, in order, and their name is that of these bytes.
    assert [READ.validate_python(edit) for edit in told["edits"]] == [
        READ.validate_python(edit) for edit in edits
    ]
    digest = hashlib.sha256(canonical(told["edits"])).hexdigest()
    assert shown.edits_content == f"sha256:{digest}"
    assert found.cells <= set(shown.rebuilds)
    assert found.statistics <= {*shown.rebuilds, *shown.statistics}
    assert not {*shown.rebuilds} & {*shown.statistics}
    assert found.report <= shown.report_may_change
    assert found.other <= shown.other_may_change
    # The whole object, passed on as D468's function has it of the two drafts as they are stored.
    assert shown.disclosure == changes.disclosure_between(*drafts)
    known = declared(first, after)
    assert {name: told["disclosure"][name] for name in known} == known
    assert shown.no_longer_accepted == sorted(accepted - now)
    assert shown.accepted_again == sorted(now - accepted)
    return shown


A, B, C = ({"min": 0, "max": top} for top in (7, 8, 9))
STATES: dict[str, tuple[str, Any, tuple[Json, ...]]] = {
    "no entry": (RANGE, None, ()),
    "an inference": ("/definition", "As imported", ()),
    "an entry alone": (RANGE, A, (set_(LATE, RANGE, A),)),
    "asserted": (
        "/definition",
        "Said",
        ({**set_(LATE, "/definition", "Said"), "evidence": "Once"},),
    ),
    "a tombstone": ("/definition", None, (remove(LATE, "/definition"),)),
}
"""The field, the value it has, and the edits that a release was made by."""
STARTS = ("the release's", "edited beside", "accepted there", "the whole accepted")


def without(body: Json, pointer: str, value: Any = None) -> Json:
    """The descriptor with ``value`` for the field, or without the field."""
    name = pointer.rpartition("/")[2]
    if pointer.startswith("/fields/"):
        fields = {key: given for key, given in body["fields"].items() if key != name}
        return {**body, "fields": fields if value is None else {**fields, name: value}}
    rest = {key: given for key, given in body.items() if key != name}
    return rest if value is None else {**rest, name: value}


def ops(pointer: str, body: Json) -> dict[str, Json]:
    """Every operation on the field at ``pointer`` of the descriptor whose ``body`` the draft
    holds."""
    has = without(body, pointer) != body
    other, another = (B, C) if pointer == RANGE else ("Other", "Another")
    name = pointer.rpartition("/")[2]
    value = body["fields"].get(name) if pointer == RANGE else body.get(name)
    return {
        "set": set_(LATE, pointer, other),
        "set as it is": set_(LATE, pointer, value if has else another),
        "set, why": {**set_(LATE, pointer, another), "evidence": "Why"},
        "remove": remove(LATE, pointer),
        "confirm": confirm(LATE, pointer),
        "confirm, why": confirm(LATE, "/label", pointer, evidence="Why"),
        "confirm all": confirm(LATE),
        "put as it is": put(body),
        "put another": {**put(without(body, pointer, another)), "evidence": "Why"},
        "put without": put(without(body, pointer)),
        "remove whole": remove(LATE),
    }


OPS = tuple(ops(RANGE, OVERDUE))


def expected(names: Sequence[str], has: bool, body_has: bool) -> tuple[str, int] | None:
    """The code that refuses the operations, in order, and the edit it is at, from what each needs:
    a descriptor that is there and, by its pointer, a value."""
    there = True
    for at, name in enumerate(names):
        if name.startswith("put"):
            there = True
            has = name == "put another" or (name == "put as it is" and body_has)
        elif not there:
            return "UNKNOWN_DESCRIPTOR", at
        elif name.startswith("set"):
            has = True
        elif name == "remove whole":
            there = False
        elif name != "confirm all":
            if not has:
                return "INVALID_VALUE", at
            has = name != "remove"
    return None


def started(desk: Desk, start: str, pointer: str) -> None:
    if start == "edited beside":
        desk.change(set_(LATE, "/label", "Edited"), set_("books.title", "/label", "Title"))
    elif start == "accepted there":
        value = {"min": 5, "max": 6} if pointer == RANGE else "Accepted"
        desk.change(accept(desk.propose(LATE, pointer, value=value)))
    elif start == "the whole accepted":
        value = {**desk.body(LATE), "label": "Accepted"}
        desk.change(accept(desk.propose(LATE, "", value=value)))


PAIRED = [name for name in OPS if name not in ("set, why", "confirm, why", "put as it is")]
ALONE: list[tuple[str, ...]] = [(name,) for name in OPS]
CASES = ALONE + list(product(PAIRED, PAIRED))


def cases(start: str) -> list[tuple[str, ...]]:
    return ALONE if start == "edited beside" else CASES


def test_the_size_of_the_domain() -> None:
    """The numbers D471 gives."""
    assert (len(STATES), len(STARTS), len(OPS), len(CASES)) == (5, 4, 11, 75)
    assert len(STATES) * sum(len(cases(start)) for start in STARTS) == 1180


@pytest.mark.parametrize("start", STARTS)
@pytest.mark.parametrize("state", STATES)
def test_a_preview_is_what_the_change_then_does(
    opens: Opens, monkeypatch: pytest.MonkeyPatch, state: str, start: str
) -> None:
    pointer, value, edits = STATES[state]
    desk = opens(*edits)
    started(desk, start, pointer)
    draft, body = desk.draft, desk.body(LATE)
    has = value is not None or start == "accepted there"
    assert has == (without(body, pointer) != body)
    made = ops(pointer, body)
    met: Counter[str] = Counter()
    with desk.store.pin() as pin:
        pin.manifest(draft)
        for names in cases(start):
            found = held_to_the_change(desk, [made[name] for name in names], monkeypatch)
            wrong = expected(names, has, has)
            if isinstance(found, EditsPreview):
                assert wrong is None, names
                met["shown" if found.changes else "no change"] += 1
                met["open again"] += bool(found.no_longer_accepted)
            else:
                [refusal] = found
                assert wrong is not None, names
                code, at = wrong
                assert refusal.code == code, names
                assert (refusal.path or "").startswith(f"/edits/{at}/"), names
                met[code] += 1
            # The next case is of the same draft, in the same session.
            with desk.store.db.transaction() as db:
                desk.store.db.set_draft(db, desk.opened.session, draft)
            desk.draft = draft
    assert met["no change"] >= 1  # put as it is
    if start != "edited beside":
        assert met["shown"] >= 30
        assert met["UNKNOWN_DESCRIPTOR"] >= 5
        assert met["INVALID_VALUE"] >= 4  # removed, then named again
    assert bool(met["open again"]) == start.endswith(("accepted there", "whole accepted"))


def test_what_a_change_makes_again_is_named(opens: Opens, monkeypatch: pytest.MonkeyPatch) -> None:
    """The tables read and counted again, and the note of an assumption (D450), beside an edit that
    makes nothing again."""
    desk = opens()
    label = set_("members", "/label", "People")
    codes = set_("loans.book_id", "/fields/missing_codes", {"b-2": "UNKNOWN"})
    assumed = set_("books.genre", "/fields/assumed", ASSUMING["value"])
    for edits, rebuilds, report in (
        ([label], [], False),
        ([label, codes], ["loans"], False),
        ([codes, label, assumed], ["books", "loans"], True),
    ):
        shown = preview(desk, *edits)
        assert (shown.rebuilds, shown.report_may_change) == (rebuilds, report)
    before = desk.draft
    assert isinstance(held_to_the_change(desk, [label, assumed], monkeypatch), EditsPreview)
    assert moved(desk.store, before, desk.draft).report


# --- What an edit does to another's effect --------------------------------------------------------


def test_what_the_edits_do_together_is_shown_and_each_is_given_back_in_order(opens: Opens) -> None:
    desk = opens()
    said = {**set_("members", "/definition", "Said"), "evidence": "Why"}
    twice = (set_("members", "/definition", "First"), said)

    def after(*edits: Json) -> tuple[Any, Any]:
        [change] = preview(desk, *edits).changes
        assert change.after is not None
        assert change.after.entry is not None
        return change.after.value, change.after.entry.evidence

    # A confirm drops the evidence that a set before it gave, and keeps none for one after it.
    assert after(said, confirm("members", "/definition")) == ("Said", None)
    assert after(confirm("members", "/definition"), said) == ("Said", "Why")
    assert after(*twice) == ("Said", "Why")
    assert preview(desk, *twice).edits == list(twice)
    # Set and removed again: nothing is left of it but the edits themselves.
    grain = set_("books", "/fields/grain", "One book")
    idle = preview(desk, grain, remove("books", "/fields/grain"))
    assert (idle.changes, len(idle.edits)) == ([], 2)


# --- Walks ----------------------------------------------------------------------------------------


def attempted(desk: Desk, number: int) -> str | list[Refusal]:
    """The draft once the proposal is accepted, or why the draft takes it no more."""
    try:
        return desk.change(accept(number))
    except changes.EditRefused as error:
        return list(error.refusals)


WALKED = ("dataset", "members", "members.age", "books", "books.genre", LATE, "loans.days")
OF_A_KIND: dict[str, list[tuple[str, list[Any]]]] = {
    "dataset": [
        ("/fields/disclosure", [{"min_cell_count": 5}, {"allow_row_ids": False}]),
        ("/fields/description", ["One", "Two"]),
        (NOTE, [1, {"n": [None]}]),
    ],
    "table": [
        ("/fields/withhold_under_k", [True, False]),
        ("/fields/grain", ["One of them", "Two"]),
        (NOTE, [1, {"n": [None]}]),
    ],
    "column": [
        ("/fields/identifier", [True, False]),
        (NOTE, ["a", {"n": [None]}]),
        ("/fields/missing_codes", [{"cs": "UNKNOWN"}, {"zz": "UNKNOWN"}]),
        ("/fields/datatype", ["number", "integer", "string"]),
        ("/fields/units", ["d", "a"]),
    ],
    "relationship": [("/fields/role", ["reader", "borrower"])],
    "coverage": [],
    "endpoint": [
        ("/fields/time_column", ["days", "nothing"]),  # refused: the library has no time offset
        ("/fields/status_column", ["book_id", "member_id"]),
        ("/fields/event_coding", [{"event": ["b-1"], "censored": ["b-2"]}]),
    ],
}
ENDPOINT: Json = {
    "kind": "endpoint",
    "id": "ep:returned",
    "label": "Returned",
    "fields": {"table": "loans", "status_column": "book_id"},
}
WHOLE = {given["id"]: given for given in (OVERDUE, COVERAGE, ENDPOINT)}
"""The descriptors that a session can remove, and put again."""
ANY_KIND: list[tuple[str, list[Any]]] = [
    ("/label", ["One", "Two", "Three"]),
    ("/definition", ["As imported", "Said"]),
]


def random_edit(desk: Desk, rng: random.Random) -> Json:
    """An edit of what the draft holds, or of what it held or could hold; many are refused, for
    what another edit of the same list did, or for the draft."""
    descriptors = {found.id: found for found in desk.store.descriptors(desk.draft)}
    identifier = rng.choice([*WALKED, "rel:loans.book", COVERAGE["id"], ENDPOINT["id"]])
    if identifier not in descriptors or rng.random() < 0.1:
        whole = WHOLE.get(identifier)
        if whole is not None:
            return put(whole)
    if identifier not in descriptors:
        identifier = "books"
    kind = str(descriptors[identifier].kind)
    pointer, values = rng.choice([*ANY_KIND, *OF_A_KIND[kind]])
    why = {"evidence": "Why"} if rng.random() < 0.3 else {}
    chosen = rng.random()
    if chosen < 0.45:
        return {**set_(identifier, pointer, rng.choice(values)), **why}
    if chosen < 0.6:
        return remove(identifier, pointer)
    if chosen < 0.75:
        return {**confirm(identifier, *([pointer] if rng.random() < 0.6 else [])), **why}
    if chosen < 0.92 or (kind != "relationship" and identifier not in WHOLE):
        body = desk.body(identifier)
        given = (
            without(body, pointer, rng.choice([None, *values])) if "ext" not in pointer else body
        )
        return {**put(given if "label" in given else body), **why}
    return remove(identifier)


def away(desk: Desk, given: Json, rng: random.Random) -> Json:
    """An edit of the field that ``given`` sets, to something else."""
    [kind] = {of.kind for of in desk.store.descriptors(desk.draft) if of.id == given["descriptor"]}
    values = dict([*ANY_KIND, *OF_A_KIND[kind]])[given["pointer"]]
    others = [value for value in values if value != given["value"]]
    if not others:
        return remove(given["descriptor"], given["pointer"])
    return set_(given["descriptor"], given["pointer"], rng.choice(others))


def test_a_walk_edits_every_kind_of_descriptor() -> None:
    assert {*RELEASE_KINDS} == OF_A_KIND.keys()


@pytest.mark.parametrize("seed", range(6))
def test_everything_a_walk_of_previewed_edits_moved_had_been_named(
    opens: Opens, monkeypatch: pytest.MonkeyPatch, seed: int
) -> None:
    rng = random.Random(seed)
    desk = opens(PACKED, put(ENDPOINT))
    met: Counter[str] = Counter()
    taken: dict[int, Json] = {}
    for _ in range(60):
        if rng.random() < 0.2:
            edit = random_edit(desk, rng)
            if edit["op"] == "set" and desk.store.db.open_session_of("lib") is not None:
                given = {name: edit[name] for name in ("descriptor", "pointer", "value")}
                try:
                    number = desk.propose(**given)
                except changes.EditRefused:  # of a field the release cannot be given
                    continue
                if not isinstance(attempted(desk, number), list):
                    met["accepted"] += 1
                    taken[number] = set_(**given)
        edits = [random_edit(desk, rng) for _ in range(rng.choice((1, 1, 1, 2, 3)))]
        if taken and rng.random() < 0.4:  # away from what a proposal gave, or back to it
            number, back = rng.choice(sorted(taken.items()))
            edits = [away(desk, back, rng) if number in open_again(desk) else back, *edits[1:]]
        found = held_to_the_change(desk, edits, monkeypatch)
        if isinstance(found, EditsPreview):
            met["made"] += 1
            met.update({str(change.kind) for change in found.changes})
            for name in ("changes", "rebuilds", "statistics", "no_longer_accepted"):
                met[name] += bool(getattr(found, name))
            met["again"] += bool(found.accepted_again)
            met["disclosure"] += found.disclosure != preview(desk, confirm("books")).disclosure
        else:
            met["refused"] += 1
        whole_draft_is_shown(desk)
    assert met["made"] >= 15, met
    assert met["changes"] >= 12, met
    assert met["accepted"] >= 1, met
    assert min(met["no_longer_accepted"], met["again"]) >= 1, met
    assert all(met[kind] for kind in OF_A_KIND), met


# --- What is refused ------------------------------------------------------------------------------

REFUSED: dict[str, tuple[Json | tuple[Json, ...], str, str | None]] = {
    "a new table, before a column that is wrong": (
        (put(NEW_TABLE), set_(LATE, "/fields/datatype", "string")),
        "COLUMNS_CHANGED",
        "/draft/shelves",
    ),
    "a column the source has not": (put(NEW_COLUMN), "COLUMNS_CHANGED", "/draft/books.shelf"),
    "a source column said to be derived": (
        set_("loans.days", "/fields/derived", {"op": "arith", "operator": "+", "args": [1, 2]}),
        "INVALID_VALUE",
        "/draft/loans.days/fields/derived",
    ),
    "a source column's removal": (
        remove("books.title"),
        "COLUMNS_CHANGED",
        "/edits/1/descriptor",
    ),
    "a derived column's own datatype": (
        set_(LATE, "/fields/datatype", "string"),
        "INVALID_VALUE",
        f"/draft/{LATE}/fields/datatype",
    ),
    "the units a derivation reads": (
        remove("members.age", "/fields/units"),
        "UNITS_UNCONVERTIBLE",
        "/draft/members.age_months/fields/derived/input",
    ),
    "a descriptor the draft has not": (
        set_("shelves", "/label", "S"),
        "UNKNOWN_DESCRIPTOR",
        "/edits/1/descriptor",
    ),
    "not the pointer of a field": (
        set_("members", "/fields", {}),
        "INVALID_VALUE",
        "/edits/1/pointer",
    ),
    "a label's removal": (remove("members", "/label"), "INVALID_VALUE", "/edits/1/pointer"),
    "a removal of nothing": (
        remove("members", "/fields/grain"),
        "INVALID_VALUE",
        "/edits/1/pointer",
    ),
    "a confirm of nothing": (
        confirm("members", "/label", "/fields/grain"),
        "INVALID_VALUE",
        "/edits/1/pointers/1",
    ),
    "a put with what the server sets": (
        put({**COVERAGE, "version": 3}),
        "INVALID_VALUE",
        "/edits/1/descriptor/version",
    ),
    "a table's removal": (remove("books"), "COLUMNS_CHANGED", "/edits/1/descriptor"),
    "a new table": (
        put(NEW_TABLE),
        "COLUMNS_CHANGED",
        "/draft/shelves",
    ),
    "a value no model takes": (
        set_("members", "/fields/grain", [1]),
        "WRONG_TYPE",
        "/draft/members/fields/grain",
    ),
    "a relationship that a coverage names": (
        remove("rel:loans.member"),
        "UNKNOWN_DESCRIPTOR",
        "/draft/cov:loans.member/fields/relationship",
    ),
    "a pack not installed": (
        set_("members", "/extensions/other/n", 1),
        "INVALID_VALUE",
        "/draft/members/extensions/other",
    ),
}


@pytest.mark.parametrize("name", REFUSED)
def test_what_a_change_refuses_before_its_build_the_preview_refuses_alike(
    opens: Opens, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    given, code, path = REFUSED[name]
    edits = given if isinstance(given, tuple) else (given,)
    desk = opens(PACKED, put(COVERAGE))
    found = held_to_the_change(desk, [set_("books", "/label", "Volumes"), *edits], monkeypatch)
    assert isinstance(found, list)
    assert (found[0].code, found[0].path) == (code, path)


def test_every_table_whose_columns_are_wrong_is_refused_at_once(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    """And before a source is read: the change reads no blob of one either."""
    desk = opens()
    edits = [
        remove("members.age", "/fields/units"),
        set_(LATE, "/fields/datatype", "string"),
        put(NEW_COLUMN),
        remove("books", "/fields/source"),
    ]
    monkeypatch.setattr(build, "decode", lambda *given: pytest.fail("a source is read"))
    found = held_to_the_change(desk, edits, monkeypatch)
    assert isinstance(found, list)
    assert {(refusal.code, refusal.path) for refusal in found} == {
        ("UNITS_UNCONVERTIBLE", "/draft/members.age_months/fields/derived/input"),
        ("INVALID_VALUE", f"/draft/{LATE}/fields/datatype"),
        ("COLUMNS_CHANGED", "/draft/books.shelf"),
        ("UNPARSEABLE_SOURCE", "/draft/books"),
    }


# Parse settings that no source is read with, whatever it holds, against SPEC §5.3 and §13.2: a
# text file has them, a typed source has none, and each member is one that a text can be read with.
CHARACTERS = {",": True, ";": True, '"': True, "\t": True, "\n": False, "\r": False}
"""What may delimit or quote, and whether it can."""
ENCODINGS = {
    "utf-8": True,
    "utf-8-sig": True,
    "utf-16": True,
    "latin-1": True,
    "ascii": True,
    "no-such-encoding": False,
    "hex": False,
    "rot13": False,
    "undefined": False,
    "utf\0-8": False,
    "punycode": True,
    "idna": True,
}
"""Names of codecs, and whether each is of a text."""


def readable(table: str, settings: Json | None) -> bool:
    if table == "loans":  # a sheet
        return settings is None
    if settings is None:
        return False
    delimiter, quote = settings["delimiter"], settings["quote"]
    apart = delimiter != quote and CHARACTERS[delimiter] and CHARACTERS[quote]
    return apart and ENCODINGS[settings["encoding"]]


@pytest.mark.parametrize("table", ["members", "loans"])
def test_parse_settings_that_no_source_is_read_with_are_refused_before_one_is_read(
    opens: Opens, monkeypatch: pytest.MonkeyPatch, table: str
) -> None:
    """By the preview as by the change; the others are shown, and what the file holds decides."""
    desk = opens()
    draft = desk.draft
    source = {**desk.body(table)["fields"]["source"], "kind": "file"}
    source.pop("parse", None)
    plain = {"format": "csv", "header_row": 0, "skip_rows": 0}
    given: list[Json | None] = [None]
    given += [
        {**plain, "delimiter": delimiter, "quote": quote, "encoding": encoding}
        for delimiter, quote, encoding in product(CHARACTERS, CHARACTERS, ENCODINGS)
    ]
    assert len(given) == 433
    reading = False
    real = build.decode

    def decoded(*asked: Any) -> Any:
        assert reading, "a source is read"
        return real(*asked)

    monkeypatch.setattr(build, "decode", decoded)
    met: Counter[str] = Counter()
    with desk.store.pin() as pin:
        pin.manifest(draft)
        for settings in given:
            parse = {} if settings is None else {"parse": settings}
            edit = set_(table, "/fields/source", {**source, **parse})
            if readable(table, settings):
                assert preview(desk, edit).changes, settings
                reading = True
                try:
                    desk.change(edit)
                    met["made"] += 1
                except changes.EditRefused:
                    met["refused for what the file holds"] += 1
                reading = False
                with desk.store.db.transaction() as db:
                    desk.store.db.set_draft(db, desk.opened.session, draft)
                desk.draft = draft
                continue
            found = held_to_the_change(desk, [edit], monkeypatch)
            assert isinstance(found, list), settings
            [refusal] = found
            at = "" if settings is None else "/fields/source/parse"
            assert (refusal.code, refusal.path) == ("UNPARSEABLE_SOURCE", f"/draft/{table}{at}")
            met["refused"] += 1
    assert met["made"] >= 1, met
    assert met["refused"] >= 100, met


# A derived column and what it reads, against SPEC §5.7: what each derivation takes and gives.
NUMBERS = ("number", "integer", "time_offset")
READS: dict[str, tuple[Json, tuple[str, ...], tuple[str, ...]]] = {
    "date_diff": (
        {"op": "date_diff", "from": "days", "to": "days", "units": "d"},
        ("date", "datetime"),
        ("number", "time_offset"),
    ),
    "arith": ({"op": "arith", "operator": "-", "args": ["days", 14]}, NUMBERS, NUMBERS),
    "unit_convert": (
        {"op": "unit_convert", "input": "days", "units": "d"},
        NUMBERS,
        ("number", "time_offset"),
    ),
    "value_map": (
        {"op": "value_map", "input": "days", "map": {"1": "one"}},
        ("number", "integer", "time_offset", "string", "boolean", "category", "date", "datetime"),
        ("number", "integer", "time_offset", "string", "boolean", "category", "date", "datetime"),
    ),
}
"""Each derivation, the datatypes of a column it reads and those of the column it gives."""
SYNTAX = {"format": "delimited", "delimiter": ";"}
DATATYPES = (*READS["value_map"][1], "list<category>")
GIVEN: list[tuple[str, str | None]] = [
    ("number", "d"),
    ("number", None),
    ("integer", "a"),
    ("time_offset", "%"),
    *((datatype, None) for datatype in DATATYPES if datatype not in NUMBERS),
]
"""What the column that is read may be: its datatype and its units."""
MADE: list[tuple[str | None, str | None]] = [
    (None, None),
    *((datatype, None) for datatype in DATATYPES),
    *((datatype, units) for datatype in NUMBERS for units in ("d", "h")),
]
"""The same of the derived column."""


def derivable(
    name: str, given: tuple[str, str | None], made: tuple[str | None, str | None]
) -> bool:
    """Whether the column can be made whatever the cells hold, by SPEC §5.7 as ``READS`` has it."""
    _, reads, gives = READS[name]
    if given[0] not in reads or (made[0] is not None and made[0] not in gives):
        return False
    if name == "unit_convert" and given[1] in (None, "%"):
        return False  # undeclared, or not a time, which the derivation gives
    # The derivation's own units, where it has some, are the column's.
    return name not in ("date_diff", "unit_convert") or made[1] in (None, "d")


def test_the_size_of_the_domain_of_derived_columns() -> None:
    """The number D471 gives."""
    assert len(READS) * len(GIVEN) * len(MADE) == 640


@pytest.mark.parametrize("name", READS)
def test_what_a_derived_column_cannot_be_is_refused_by_the_preview_as_by_the_change(
    opens: Opens, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    desk = opens(remove(LATE))
    draft = desk.draft
    met: Counter[str] = Counter()
    with desk.store.pin() as pin:
        pin.manifest(draft)
        for given, made in product(GIVEN, MADE):
            read, late = (
                {
                    "datatype": datatype,
                    "units": units,
                    "list_syntax": SYNTAX if datatype == "list<category>" else None,
                }
                for datatype, units in (given, made)
            )
            kept = desk.body("loans.days")["fields"]
            edits = [
                put({**desk.body("loans.days"), "fields": stated({**kept, **read})}),
                put({**OVERDUE, "fields": stated({**late, "derived": READS[name][0]})}),
            ]
            found = held_to_the_change(desk, edits, monkeypatch)
            assert isinstance(found, EditsPreview) == derivable(name, given, made), (given, made)
            met["shown" if isinstance(found, EditsPreview) else str(found[0].code)] += 1
            with desk.store.db.transaction() as db:
                desk.store.db.set_draft(db, desk.opened.session, draft)
            desk.draft = draft
    assert met["shown"] >= 10, met
    assert met["INVALID_VALUE"] >= 10, met


def stated(fields: Json) -> Json:
    return {name: value for name, value in fields.items() if value is not None}


@pytest.mark.parametrize(("form", "deepest", "kept"), [("set", 61, 60), ("put", 58, 58)])
def test_what_a_release_cannot_hold_for_its_depth_is_refused_alike(
    opens: Opens, form: str, deepest: int, kept: int
) -> None:
    """At every depth up to the deepest that a body may have, which the edits given back have
    too."""
    desk = opens(PACKED)
    body = desk.body("members")
    for depth in range(56, 63):
        note = nested(depth)
        whole = put({**body, "extensions": {"shelf": {"note": note}}})
        edit = set_("members", NOTE, note) if form == "set" else whole
        written = json.dumps({"draft": desk.draft, "edits": [edit]}).encode()
        assert (load_request(written, EditsPreviewRequest).value is None) == (depth > deepest)
        if depth > deepest:
            break
        try:
            shown = preview(desk, edit)
        except changes.EditRefused:
            found = refused(lambda edit=edit: preview(desk, edit))
            asked = refused(lambda edit=edit: desk.change(edit))
            assert [refusal.code for refusal in found] == ["LIMIT_EXCEEDED"]
            assert list(map(as_written, found)) == list(map(as_written, asked))
            assert depth > kept
        else:
            assert shown.edits == [edit]
            desk.change(edit, state=shown.state)
            assert depth <= kept


def test_an_accept_is_no_edit_of_a_preview_and_is_refused_with_where_its_own_is(
    opens: Opens,
) -> None:
    desk = opens()
    for op in ("accept", "publish", None):
        with pytest.raises(ValidationError) as found:
            preview(desk, set_("books", "/label", "B"), {"op": op, "proposal": 1})
        [error] = found.value.errors()
        assert (error["type"], error["loc"]) == ("unknown_kind", ("edits", 1))
        for word in ("set", "remove", "confirm", "put", "remove_descriptor", "/session/proposals/"):
            assert word in error["msg"]


def test_the_packs_now_installed_are_asked(opens: Opens) -> None:
    desk = opens(PACKED)
    edits = [READ.validate_python(set_("members", NOTE, 1))]
    given = (desk.store, "lib", desk.draft, edits, ADA)
    assert edits_preview(*given, registry=REGISTRY).changes
    [found] = refused(lambda: edits_preview(*given, registry=STRICT))
    assert found.path == "/draft/members/extensions/shelf/note"


@pytest.mark.parametrize("by", ["the gate, on two loans of one member", "the source's header"])
def test_what_needs_the_data_is_shown_and_may_still_be_refused(opens: Opens, by: str) -> None:
    """The stated limit: the build and the gate read the tables, which a preview does not."""
    desk = opens()
    edit = set_("loans", "/fields/primary_key", ["member_id"])
    if by == "the source's header":
        edit = set_("members", "/fields/source", read_with(desk, ";"))
    assert preview(desk, edit).changes
    before = desk.draft
    assert refused(lambda: desk.change(edit))
    assert desk.draft == before


def test_no_session_and_another_draft_are_refused_and_a_waiting_redaction_is_not(
    opens: Opens, library: Library, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A change without an accept is made while one waits, and so it is previewed."""
    desk, [read, *_] = peopled(opens, library)
    desk.discard()
    assert not erase(desk.store, "lib", "members", [read.person], ADA).redacted
    label = set_("shelves", "/label", "S")  # refused itself, but after what is asked here
    [found] = refused(lambda: preview(desk, label, draft=NONE))
    assert found.code == "NO_SESSION"
    desk = reopened(desk)
    [found] = refused(lambda: preview(desk, label, draft=NONE))
    assert found.code == "CONFLICT"
    for edits in (
        [set_("books", "/definition", "Volumes")],
        [confirm("books")],
        [remove("books", "/definition")],
    ):
        assert desk.store.waiting_redactions("lib")
        assert isinstance(held_to_the_change(desk, edits, monkeypatch), EditsPreview)
    assert desk.store.waiting_redactions("lib")


def test_it_is_an_operator_s(opens: Opens) -> None:
    desk = opens()
    edit = set_("books", "/label", "B")
    [found] = refused(lambda: preview(desk, edit, by="agent:helper"))
    assert found.code == "INVALID_VALUE"
    [change] = preview(desk, edit, by="operator:grace").changes
    assert change.after is not None
    assert change.after.entry is not None
    assert change.after.entry.by == "operator:grace"


def test_an_answer_larger_than_the_limit_is_refused_and_never_cut(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The bound is of the whole answer: the values that the edits take away, and the edits
    themselves, though they change nothing."""
    desk = opens(set_("members", "/definition", "x" * 5000))
    taken = remove("members", "/definition")
    idle = put(desk.body("members"))
    assert preview(desk, idle).changes == []
    for edit in (taken, idle):
        size = len(preview(desk, edit).model_dump_json().encode())
        assert size > 5000
        monkeypatch.setattr(changes, "MAX_CHANGES_BYTES", size)
        preview(desk, edit)
        monkeypatch.setattr(changes, "MAX_CHANGES_BYTES", size - 1)
        [found] = refused(lambda edit=edit: preview(desk, edit))
        monkeypatch.undo()
        assert found.code == "LIMIT_EXCEEDED"
        assert found.limit is not None
        assert (found.limit.name, found.limit.max) == ("changes_bytes", size - 1)
        said = found.model_dump_json()
        assert "with the edits themselves" in said
        assert "`aibi changes`" in said
        assert "x" * 20 not in said


def test_nothing_more_is_worked_out_once_the_changes_are_too_large(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Counted, for a bound at each change's own end, one byte under it and one over: how many
    changes are taken whole, how many proposals are replayed, and whether an answer is made."""
    desk = opens(*(set_(name, "/definition", "x" * 3000) for name in WALKED))
    for name in WALKED:
        desk.change(accept(desk.propose(name, "/definition", value="Said")))
    accepted = open_again(desk)
    edits = [remove(name, "/definition") for name in WALKED]
    sizes = [len(change.model_dump_json().encode()) for change in preview(desk, *edits).changes]
    assert len(sizes) == len(WALKED)
    most = sum(sizes)
    assert len(json.dumps(edits)) < 1500
    met: Counter[str] = Counter()

    def counted(holder: Any, name: str) -> None:
        real = getattr(holder, name)

        def called(*given: Any, **named: Any) -> Any:
            met[name] += 1
            return real(*given, **named)

        monkeypatch.setattr(holder, name, called)

    counted(changes, "_whole")
    counted(proposals, "holds")
    counted(changes, "disclosure_between")
    counted(changes, "EditsPreview")
    for taken in range(1, len(sizes) + 1):
        end = sum(sizes[:taken])
        for bound in {end - 1, *([end] if end < most else [])}:
            monkeypatch.setattr(changes, "MAX_CHANGES_BYTES", bound)
            met.clear()
            [found] = refused(lambda: preview(desk, *edits))
            assert found.code == "LIMIT_EXCEEDED"
            assert "with the edits themselves" in found.model_dump_json()
            # The change that passes the bound is taken, and none after it.
            assert met == {"_whole": taken + (bound == end)}, bound
    # The changes fit, and the answer, which has more than the changes, does not: it is made.
    monkeypatch.setattr(changes, "MAX_CHANGES_BYTES", most)
    met.clear()
    [found] = refused(lambda: preview(desk, *edits))
    assert found.code == "LIMIT_EXCEEDED"
    assert met["_whole"] == len(sizes)
    assert met["holds"] == 2 * len(accepted)
    assert met["EditsPreview"] == 1


# --- What names it --------------------------------------------------------------------------------


def test_an_edit_is_given_back_with_the_nulls_it_holds_and_without_a_default(opens: Opens) -> None:
    desk = opens(PACKED)
    note = set_("members", NOTE, {"n": [None], "evidence": None})
    null = set_("loans", "/fields/primary_key", None)
    given = ({**note, "evidence": None}, null, {**confirm("books"), "pointers": None})
    shown = preview(desk, *given)
    assert shown.edits == [note, null, {"op": "confirm", "descriptor": "books"}]
    edits = EditsPreviewRequest.model_validate({"draft": NONE, "edits": shown.edits}).edits
    assert edits_content(edits) == shown.edits_content


def test_the_state_tells_a_change_that_would_open_a_proposal_the_preview_did_not_name(
    opens: Opens,
) -> None:
    """An accept from another window that leaves the draft its bytes."""
    desk = opens()
    number = desk.propose("members", "", value=desk.body("members"))
    edit = set_("members", "/label", "People")
    shown = preview(desk, edit)
    assert shown.no_longer_accepted == []
    draft = desk.draft
    assert desk.change(accept(number)) == draft
    [found] = refused(lambda: desk.change(edit, state=shown.state))
    assert (found.code, desk.draft) == ("CONFLICT", draft)
    now = preview(desk, edit)
    assert (now.edits_content, now.draft) == (shown.edits_content, shown.draft)
    assert now.no_longer_accepted == [number]
    desk.change(edit, state=now.state)
    assert open_again(desk) == set()
    assert preview(desk, put(desk.body("members") | {"label": "members"})).accepted_again == [
        number
    ]


@pytest.mark.parametrize("asked", ["edits", "an accept"])
def test_the_state_given_is_the_one_before_the_change_was_worked_out(
    opens: Opens, monkeypatch: pytest.MonkeyPatch, asked: str
) -> None:
    """A proposal accepted while the change is worked out leaves the draft its bytes, and may be
    missing from what the preview names: a change at the state given is refused."""
    desk = opens()
    number = desk.propose("members", "", value=desk.body("members"))
    other = desk.propose("members", "/label", value="People")
    draft = desk.draft
    real = sessions.applied

    def meanwhile(*given: Any) -> Any:
        monkeypatch.undo()
        assert desk.change(accept(number)) == draft
        return real(*given)

    edit = set_("members", "/label", "People") if asked == "edits" else accept(other)
    monkeypatch.setattr(sessions, "applied", meanwhile)
    shown = preview(desk, edit) if asked == "edits" else desk.preview(other)
    assert (shown.draft, shown.no_longer_accepted) == (draft, [])
    [found] = refused(lambda: desk.change(edit, state=shown.state))
    assert (found.code, desk.draft) == ("CONFLICT", draft)
    # The proposal is one that the change would open: asked again, the preview names it.
    again = preview(desk, edit) if asked == "edits" else desk.preview(other)
    assert again.no_longer_accepted == [number]
    desk.change(edit, state=again.state)


# --- The lock, the pins, and the store as it was --------------------------------------------------


def test_a_preview_writes_nothing_and_takes_no_slot(opens: Opens) -> None:
    desk = opens()

    def state() -> tuple[list[str], set[str]]:
        return list(desk.store.db.connection.iterdump()), set(desk.store.blobs.digests())

    before = state()
    with desk.store.exclusive("lib", "session"):
        assert preview(desk, remove(LATE), set_("books", "/label", "B")).changes
        refused(lambda: preview(desk, remove("books")))
    assert state() == before
    assert not desk.store.pinned


def test_the_first_reads_are_one_moment_and_the_store_s_lock_is_free_after_them(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = opens()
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
    probed(changes, "session_state")
    probed(desk.store.db, "session_decisions")
    probed(sessions, "applied")
    probed(changes, "compared")
    assert preview(desk, set_("books", "/label", "B")).changes
    assert free == {
        "open_session_of": False,
        "session_state": False,
        "session_decisions": False,
        "applied": True,
        "compared": True,
    }


@pytest.mark.parametrize("name", ["the preview", "the list", "one descriptor"])
def test_a_session_ended_and_swept_while_it_is_read_is_still_readable(
    opens: Opens, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    desk = opens()
    desk.change(set_("books.genre", "/fields/missing_codes", {"cs": "UNKNOWN"}))
    monkeypatch.setattr(desk.store, "now", lambda: NOW)
    draft, base = desk.draft, desk.opened.base
    reading: dict[str, Callable[[], Any]] = {
        "the preview": lambda: preview(desk, set_("books", "/label", "B"), draft=draft),
        "the list": lambda: changes.draft_descriptors(desk.store, "lib", draft),
        "one descriptor": lambda: changes.draft_descriptor(desk.store, "lib", draft, "books"),
    }
    expected_ = reading[name]()
    real, ended = desk.store.tombstones if name == "one descriptor" else None, []
    reader = desk.store.manifest if real is not None else desk.store.descriptors

    def discarded(release: str) -> Any:
        if not ended:
            ended.append(1)
            pinned = [draft, base] if name == "the preview" else [draft]
            for one in pinned:
                assert one.removeprefix("sha256:") in desk.store.pinned
            desk.discard()
            desk.store._manifests.clear()  # pyright: ignore[reportPrivateUsage]
            desk.store._descriptors.clear()  # pyright: ignore[reportPrivateUsage]
        return reader(release)

    # The first read that is not under the lock.
    taken = "_contents" if name == "one descriptor" else None
    if taken is not None:
        contents = changes._contents  # pyright: ignore[reportPrivateUsage]

        def first(store: Any, release: str) -> Any:
            discarded(release)
            return contents(store, release)

        monkeypatch.setattr(changes, "_contents", first)
    else:
        monkeypatch.setattr(desk.store, "descriptors", discarded)
    assert reading[name]() == expected_
    assert ended
    monkeypatch.undo()
    assert not desk.store.blobs.exists(draft.removeprefix("sha256:"))


# --- The draft's descriptors ----------------------------------------------------------------------


def listed(desk: Desk) -> list[tuple[str, str, str]]:
    """Every page of the draft's descriptors."""
    found: list[tuple[str, str, str]] = []
    after: str | None = None
    while True:
        page = changes.draft_descriptors(desk.store, "lib", desk.draft, after=after)
        assert page.descriptors
        assert (page.dataset, page.session, page.draft) == ("lib", desk.opened.session, desk.draft)
        found += [(item.descriptor, item.kind, item.label) for item in page.descriptors]
        assert page.total >= len(found)
        if page.next is None:
            assert page.total == len(found)
            return found
        assert page.next == found[-1][0]
        after = page.next


def whole_draft_is_shown(desk: Desk) -> None:
    """The list has every descriptor once, and each one's answer is all that is stored of it: the
    oracle puts the descriptor together from the answer alone."""
    stored = held(desk.store, desk.draft)
    found = listed(desk)
    assert sorted(found) == sorted(
        (identifier, given["kind"], given["label"])
        for identifier, given in stored.descriptors.items()
    )
    for identifier, kind, _ in found:
        answer = changes.draft_descriptor(desk.store, "lib", desk.draft, identifier)
        assert (answer.dataset, answer.session, answer.draft) == (
            "lib",
            desk.opened.session,
            desk.draft,
        )
        assert (answer.descriptor, answer.kind) == (identifier, kind)
        fields = json.loads(answer.model_dump_json())["fields"]
        pointers = [field["pointer"] for field in fields]
        assert pointers == sorted(set(pointers))
        # As though all of it were added to a release that has nothing.
        itself = {"descriptor": identifier, "pointer": "", "kind": kind, "happened": "added"}
        added = [
            {
                "descriptor": identifier,
                "pointer": field["pointer"],
                "happened": "added" if "held" in field else "tombstone",
                **({"after": field["held"]} if "held" in field else {}),
                **({"tombstone_after": field["tombstone"]} if "tombstone" in field else {}),
            }
            for field in fields
        ]
        made = oracle.rebuilt(oracle.Stored({}, {}), [itself, *added])
        own = oracle.Stored(
            {identifier: stored.descriptors[identifier]},
            {key: given for key, given in stored.tombstones.items() if key[0] == identifier},
        )
        assert made.written(version=False) == own.written(version=False), identifier


ORDER = [
    "dataset",
    *("books", "books.book_id", "books.genre", "books.title"),
    *("loans", "loans.book_id", "loans.borrowed", "loans.days", "loans.loan_id"),
    *("loans.member_id", "loans.overdue"),
    *("members", "members.age", "members.age_months", "members.interests", "members.joined"),
    *("members.member_id", "members.name"),
    *("rel:loans.book", "rel:loans.member", "cov:loans.member", "ep:alpha", "ep:beta"),
]
ENDPOINTS = [
    put(
        {
            "kind": "endpoint",
            "id": f"ep:{name}",
            "label": name.title(),
            "fields": {"table": "loans"},
        }
    )
    for name in ("beta", "alpha")
]


def test_the_list_is_the_dataset_each_table_with_its_columns_and_then_the_rest(
    opens: Opens,
) -> None:
    desk = opens(put(COVERAGE), *ENDPOINTS)
    assert [identifier for identifier, _, _ in listed(desk)] == ORDER
    desk.change(remove(LATE, "/definition"), set_("books", "/label", "Volumes"))
    assert ("books", "table", "Volumes") in listed(desk)
    whole_draft_is_shown(desk)


@pytest.mark.parametrize("most", [1, 2, 5, len(ORDER) - 1, len(ORDER)])
def test_a_page_holds_as_many_as_fit_and_the_pages_are_the_list(
    opens: Opens, monkeypatch: pytest.MonkeyPatch, most: int
) -> None:
    desk = opens(put(COVERAGE), *ENDPOINTS)
    everything = listed(desk)
    given = [
        changes.draft_descriptors(desk.store, "lib", desk.draft, after=after)
        for after in (None, *ORDER[:-1])
    ]
    assert [page.descriptors[0].descriptor for page in given] == ORDER
    monkeypatch.setattr(changes, "MAX_CHANGES_ITEMS", most)
    first = changes.draft_descriptors(desk.store, "lib", desk.draft)
    assert len(first.descriptors) == most
    assert first.next == (None if most == len(ORDER) else ORDER[most - 1])
    assert listed(desk) == everything
    monkeypatch.undo()
    # And by their bytes: the first is given though it is larger than a page by itself.
    sizes = [len(item.model_dump_json().encode()) for item in given[0].descriptors]
    for bound, count in ((1, 1), (sum(sizes[:most]), most), (sum(sizes[:most]) - 1, most - 1)):
        monkeypatch.setattr(changes, "MAX_CHANGES_BYTES", bound)
        page = changes.draft_descriptors(desk.store, "lib", desk.draft)
        assert len(page.descriptors) == max(count, 1)
        assert listed(desk) == everything


def test_the_reads_of_descriptors_are_refused_for_the_session_the_draft_and_the_id(
    opens: Opens,
) -> None:
    desk = opens()
    desk.change(remove(LATE))

    def one(draft: str, identifier: str) -> list[Refusal]:
        return refused(lambda: changes.draft_descriptor(desk.store, "lib", draft, identifier))

    def after(draft: str, identifier: str) -> list[Refusal]:
        return refused(
            lambda: changes.draft_descriptors(desk.store, "lib", draft, after=identifier)
        )

    # What the session removed is not there, though the release has it and the draft its tombstone.
    for identifier in (LATE, "nothing", ""):
        assert [found.code for found in one(desk.draft, identifier)] == ["NOT_FOUND"]
        assert [found.code for found in after(desk.draft, identifier)] == ["INVALID_VALUE"]
    base = desk.opened.base
    assert [found.code for found in (*one(base, LATE), *after(base, LATE))] == ["CONFLICT"] * 2
    desk.discard()
    assert [found.code for found in (*one(base, LATE), *after(base, LATE))] == ["NO_SESSION"] * 2


def test_a_field_with_a_value_and_a_tombstone_is_shown_with_both(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No change leaves the two together, since a value lifts a tombstone (D245); a draft that held
    them would be shown as it is."""
    desk = opens()
    real = changes._contents  # pyright: ignore[reportPrivateUsage]
    kept = Tombstone("books", "/label", "Were", 1)

    def both(store: Any, release: str) -> changes.Contents:
        found = real(store, release)
        return changes.Contents(found.descriptors, {**found.tombstones, kept.key: kept})

    monkeypatch.setattr(changes, "_contents", both)
    shown = changes.draft_descriptor(desk.store, "lib", desk.draft, "books")
    [label] = [found for found in shown.fields if found.pointer == "/label"]
    assert label.held is not None
    assert label.held.value == "books"
    assert label.tombstone is not None
    assert label.tombstone.inferred is not None
    assert label.tombstone.inferred.value == "Were"


def test_a_descriptor_larger_than_the_limit_is_refused_and_never_cut(
    opens: Opens, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = opens()
    desk.change(set_("books", "/definition", "x" * 5000), remove("books", "/definition"))

    def one() -> Any:
        return changes.draft_descriptor(desk.store, "lib", desk.draft, "books")

    size = len(one().model_dump_json().encode())
    monkeypatch.setattr(changes, "MAX_CHANGES_BYTES", size)
    one()
    monkeypatch.setattr(changes, "MAX_CHANGES_BYTES", size - 1)
    [found] = refused(one)
    assert found.code == "LIMIT_EXCEEDED"
    assert found.limit is not None
    assert (found.limit.name, found.limit.max) == ("changes_bytes", size - 1)
    assert "`aibi show <dataset> <descriptor> --release draft`" in found.model_dump_json()


def test_the_two_reads_of_descriptors_write_nothing_and_take_no_slot(opens: Opens) -> None:
    desk = opens()
    before = list(desk.store.db.connection.iterdump()), set(desk.store.blobs.digests())
    with desk.store.exclusive("lib", "session"):
        whole_draft_is_shown(desk)
    assert (list(desk.store.db.connection.iterdump()), set(desk.store.blobs.digests())) == before
    assert not desk.store.pinned
