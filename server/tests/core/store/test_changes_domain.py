"""The comparison behind a draft's changes, over an enumerated domain (SPEC D463).

**The domain.** Seven subjects: one of each kind a release holds (``RELEASE_KINDS``), and a derived
column, which an edit can remove; each with nine histories of its release: as imported, with field
tombstones, proposed without inferences, with inferences of ``null`` and a tombstone of one, with
an explicit empty ``extensions``, with an empty extension object, and, where an edit removes the
kind, removed, removed after some of its fields were, and removed and put back. On each, every edit
the models have (``Edit``'s operations, and ``accept`` of each sort of proposal), ``set`` for every
field of the kind's model with two values each, alone; and every ordered pair of a list that holds
each operation and each sort of place, as two changes and, on the history with field tombstones, as
two edits of one change (nothing is checked or versioned between them, so one history shows the
difference). An edit the store refuses is no case; that every operation, kind and field gives cases
is asserted.

**The verdict** is ``changes_oracle.agree``: the draft is rebuilt from its base and the answer's
JSON, and the base from the draft, on canonical bytes. The drafts themselves are the store's own
(``edits.apply``, ``writes.versions``), which the oracle does not read.

The pure function is then held, on descriptors no store writes, to the truth table of
``happened``: a grid of value, entry and tombstone on each side."""

import itertools
import json
from collections import Counter
from collections.abc import Iterator
from functools import cache
from typing import Any, get_args

import pytest
from pydantic import TypeAdapter
from tests.core.store import changes_oracle as oracle

from aibi.core.engine import build
from aibi.core.schema.curation import ChangeRequest, Edit
from aibi.core.schema.descriptors import RELEASE_KINDS, CurationStatus, Descriptor
from aibi.core.schema.operator import DraftEntry
from aibi.core.store.appdb import StoredProposal
from aibi.core.store.changes import Contents, Unlisted, compared, shown
from aibi.core.store.edits import EditRefused, apply
from aibi.core.store.tombstones import Tombstone
from aibi.core.store.writes import versions

Json = dict[str, Any]
AT = "2026-01-01T00:00:00Z"
LATER = "2026-01-02T00:00:00Z"
FILES = "importer:files@1"
ADA = "operator:ada"
ADAPTER: TypeAdapter[Descriptor] = TypeAdapter(Descriptor)
Release = tuple[tuple[Descriptor, ...], tuple[Tombstone, ...]]


def contents(release: Release) -> Contents:
    held = oracle.stored(*release)
    return Contents(dict(held.descriptors), {found.key: found for found in release[1]})


def listed(base: Release, draft: Release) -> list[Json]:
    """The answer's items, as JSON."""
    found = compared(contents(base), contents(draft))
    return [json.loads(shown(change)[0].model_dump_json()) for change in found]


# --- The subjects ---------------------------------------------------------------------------------

SNOMED = [{"system": "SNOMED", "code": "1"}]
FIELDS: dict[str, dict[str, tuple[Any, Any]]] = {
    "dataset": {
        "name": ("A", "B"),
        "description": ("A", "B"),
        "domain_tags": (["a"], []),
        "citation": (["a"], []),
        "references": (["a"], []),
        "source": ({"kind": "files", "location": "x"}, {"kind": "database", "location": "x"}),
        "license": ("CC0", "MIT"),
        "data_use": (SNOMED, []),
        "disclosure": ({"min_cell_count": 5}, {"min_cell_count": None}),
        "packs": (["shelf"], []),
    },
    "table": {
        "grain": ("one loan", "one book"),
        "role": ("event", "entity"),
        "primary_key": (["loan_id"], None),
        "maps_to": ({"concept": "core:x"}, {"concept": "core:y"}),
        "time_origin": ("core:x", "core:y"),
        "source": (
            {"kind": "sheet", "name": "a", "original_name": "A"},
            {"kind": "sheet", "name": "a", "original_name": "B"},
        ),
        "withhold_under_k": (True, False),
    },
    "column": {
        "datatype": ("number", "integer"),
        "units": ("a", "mo"),
        "range": ({"min": 0, "max": 1}, {"min": 0, "max": 2}),
        "permissible_values": ({"values": [{"value": "a"}]}, {"values": [{"value": "b"}]}),
        "missing_codes": ({"NA": "UNKNOWN"}, {}),
        "identifier": (True, False),
        "concepts": (SNOMED, []),
        "maps_to": ({"concept": "core:x"}, {"concept": "core:y"}),
        "derived": (
            {"op": "arith", "operator": "-", "args": ["days", 14]},
            {"op": "arith", "operator": "-", "args": ["days", 7]},
        ),
        "list_syntax": ({"format": "delimited", "delimiter": ";"}, {"format": "json"}),
        "completeness": ("complete", "partial"),
        "source": ({"original_name": "A"}, {"original_name": "B"}),
        "absent": (["-"], ["."]),
        "assumed": ({"tokens": ["-"], "value": "x"}, {"tokens": ["."], "value": "x"}),
    },
    "relationship": {
        "child_table": ("loans", "x"),
        "child_columns": (["member_id"], ["x"]),
        "parent_table": ("members", "x"),
        "parent_columns": (["member_id"], ["x"]),
        "cardinality": ("many-to-one", "one-to-one"),
        "role": ("member", "x"),
    },
    "coverage": {
        "relationship": ("rel:loans.member", "x"),
        "parents": ("all", {"table": "t", "parent_columns": ["a"], "columns": {"a": "b"}}),
        "record_filter": ({"kind": ["a"]}, {"kind": ["b"]}),
        "parent_scope": (
            {"kind": "value", "column": "members.age", "values": [1]},
            {"kind": "value", "column": "members.age", "values": [2]},
        ),
    },
    "endpoint": {
        "table": ("loans", "books"),
        "time_column": ("days", "age"),
        "status_column": ("late", "done"),
        "event_coding": (
            {"event": [1], "censored": [0]},
            {"event": [True], "censored": [False]},
        ),
        "time_origin": ("core:x", "core:y"),
        "entry": ("at_origin", {"column": "days"}),
        "maps_to": ({"concept": "core:x"}, {"concept": "core:y"}),
    },
}
"""Two values of every field of each kind."""
WITH = {
    "permissible_values": {"datatype": "category"},
    "list_syntax": {"datatype": "list<category>"},
}
"""What else a column holds where it has the field, which one ``set`` alone cannot give it."""
SUBJECTS: dict[str, tuple[str, Descriptor]] = {
    "dataset": ("dataset", build.dataset()),
    "table": ("table", build.table("loans", ["loan_id"], role="event")),
    "column": ("column", build.column("loans.days", "number", units="d")),
    "derived": (
        "column",
        build.column("loans.overdue", "number", derived=FIELDS["column"]["derived"][0]),
    ),
    "relationship": ("relationship", build.relationship("loans", ["member_id"], "members")),
    "coverage": ("coverage", build.coverage("rel:loans.member_id", "all")),
    "endpoint": ("endpoint", build.descriptor("endpoint", "ep:late", {"table": "loans"})),
}
REMOVABLE = {"derived", "relationship", "coverage", "endpoint"}
BOUND = {
    ("relationship", name)
    for name in ("child_table", "child_columns", "parent_table", "parent_columns", "role")
} | {("coverage", "relationship")}
"""Fields the descriptor's id is made of, which no edit changes."""


def test_the_subjects_have_every_kind_and_the_samples_every_field() -> None:
    assert {kind for kind, _ in SUBJECTS.values()} == set(RELEASE_KINDS) == set(FIELDS)
    for kind, found in SUBJECTS.values():
        fields = type(found).model_fields["fields"].annotation
        assert fields is not None
        assert set(FIELDS[kind]) == {
            info.alias or name for name, info in fields.model_fields.items()
        }, kind


def body(descriptor: Descriptor | Json, **given: Any) -> Json:
    """The descriptor as ``put`` takes it, with other members (``None`` leaves one out)."""
    written = (
        descriptor.model_dump(mode="json") if not isinstance(descriptor, dict) else dict(descriptor)
    )
    found = {name: value for name, value in written.items() if name not in ("version", "curation")}
    return {name: value for name, value in {**found, **given}.items() if value is not None}


def imported(subject: Descriptor, *, null: bool = False, **given: Any) -> Descriptor:
    """The subject as an importer writes it, with a definition: each entry with its inference."""
    written = {**subject.model_dump(mode="json"), "definition": "As imported", **given}
    values = {"/label": written["label"], "/definition": written["definition"]}
    values |= {f"/fields/{name}": value for name, value in written["fields"].items()}
    for pack, extension in written.get("extensions", {}).items():
        values |= {f"/extensions/{pack}/{name}": value for name, value in extension.items()}
    written["curation"] = {
        pointer: {
            "status": "imported",
            "by": FILES,
            "at": AT,
            "evidence": "Read",
            "inferred": None if null else value,
        }
        for pointer, value in values.items()
    }
    return ADAPTER.validate_json(json.dumps(written))


def edited(base: Release, start: Release, *edits: Json) -> Release:
    """The draft after a change of ``edits`` on ``start``, in a session on ``base``; an edit
    ``{"op": "accept", "of": …}`` accepts that proposal."""
    proposals: dict[int, StoredProposal] = {}
    written: list[Json] = []
    for number, edit in enumerate(edits, start=1):
        if "of" in edit:
            of = {"value": None, "remove": False, "pointer": "", **edit["of"]}
            proposals[number] = StoredProposal(
                id=number, dataset="d", release="", proposer="agent:a", evidence="Why", at=AT,
                status="open", **of,
            )  # fmt: skip
            edit = {"op": "accept", "proposal": number}
        written.append(edit)
    request = ChangeRequest.model_validate({"edits": written})
    applied = apply(*start, request.edits, by=ADA, at=LATER, proposals=proposals)
    return versions(base[0], applied.descriptors, base[1]), applied.tombstones


def _histories(name: str) -> Iterator[tuple[str, Release]]:
    kind, subject = SUBJECTS[name]
    fresh: Release = ((imported(subject),), ())
    given = body(subject)
    optional = [field for field in given["fields"] if (kind, field) not in BOUND]
    kept = name in ("derived", "relationship")  # whose fields are not optional
    fields = [f"/fields/{field}" for field in optional[-1:] if not kept]
    yield "fresh", fresh
    gone = [
        {"op": "remove", "descriptor": subject.id, "pointer": pointer}
        for pointer in ["/definition", *fields]
    ]
    yield "field tombstones", edited(fresh, fresh, *gone)
    if name in REMOVABLE:
        removed = edited(fresh, fresh, {"op": "remove_descriptor", "descriptor": subject.id})
        yield "removed", removed
        yield "put back", edited(removed, removed, {"op": "put", "descriptor": given})
        less = edited(fresh, fresh, *gone)
        yield "both", edited(less, less, {"op": "remove_descriptor", "descriptor": subject.id})
    entry = {"status": "proposed", "by": FILES, "at": AT}
    written = {**imported(subject).model_dump(mode="json")}
    written["curation"] = dict.fromkeys(written["curation"], entry)
    yield "proposed", ((ADAPTER.validate_json(json.dumps(written)),), ())
    nulls: Release = ((imported(subject, null=True),), ())
    yield "null inferences", edited(nulls, nulls, gone[0])
    yield "empty extensions", ((imported(subject, extensions={}),), ())
    yield "empty extension", ((imported(subject, extensions={"shelf": {}, "b": {"n": 1}}),), ())


HISTORIES = 9


@cache
def histories(name: str) -> dict[str, Release]:
    return dict(_histories(name))


# --- The edits ------------------------------------------------------------------------------------


def sets(name: str) -> list[Json]:
    """``set`` of every field, with two values, of the label, the definition and an extension."""
    kind, subject = SUBJECTS[name]
    places = {f"/fields/{field}": values for field, values in FIELDS[kind].items()}
    places |= {"/label": ("One", "Two"), "/definition": ("One", "As imported")}
    places |= {"/extensions/b/n": (1, True), "/extensions/shelf/n": (None, {"n": []})}
    alone: list[Json] = [
        {"op": "set", "descriptor": subject.id, "pointer": pointer, "value": value}
        for pointer, values in places.items()
        for value in values
    ]
    together: list[Json] = [
        {"op": "put", "descriptor": body(imported(subject), fields={**other, field: value})}
        for field, other in WITH.items()
        if name == "column"
        for value in FIELDS[kind][field]
    ]
    return alone + together


def others(name: str) -> list[Json]:
    """Every other operation, at each sort of place, and ``set`` once at each."""
    kind, subject = SUBJECTS[name]
    given = body(imported(subject))
    at = {"descriptor": subject.id}
    optional = [field for field in FIELDS[kind] if (kind, field) not in BOUND]
    field = f"/fields/{optional[0]}"
    changed = {**given["fields"], optional[0]: FIELDS[kind][optional[0]][1]}
    return [
        {"op": "set", **at, "pointer": "/definition", "value": "One"},
        {"op": "set", **at, "pointer": field, "value": FIELDS[kind][optional[0]][0]},
        {"op": "set", **at, "pointer": "/extensions/b/n", "value": True},
        {"op": "remove", **at, "pointer": "/definition"},
        {"op": "remove", **at, "pointer": field},
        {"op": "remove", **at, "pointer": "/extensions/b/n"},
        {"op": "confirm", **at},
        {"op": "confirm", **at, "pointers": ["/label"], "evidence": "Seen"},
        {"op": "put", "descriptor": given},
        {"op": "put", "descriptor": body(given, definition=None, provenance={"method": "m"})},
        {"op": "put", "descriptor": body(given, provenance={}, extensions={"shelf": {}})},
        {"op": "put", "descriptor": body(given, extensions={"b": {}}, fields=changed)},
        {"op": "remove_descriptor", **at},
        {"op": "accept", "of": {**at, "pointer": "/definition", "value": "As imported"}},
        {"op": "accept", "of": {**at, "pointer": "/definition", "remove": True}},
        {"op": "accept", "of": {**at, "value": body(given, label="Accepted")}},
        {"op": "accept", "of": {**at, "remove": True}},
    ]


def test_every_operation_is_an_edit_of_the_domain() -> None:
    union = get_args(get_args(Edit)[0])
    kinds = [get_args(member)[0] if get_args(member) else member for member in union]
    operations = {get_args(kind.model_fields["op"].annotation)[0] for kind in kinds}
    assert operations == {edit["op"] for edit in others("column")}


def edited_or_none(base: Release, start: Release, *edits: Json) -> Release | None:
    """The draft after a change; none where the store refuses it."""
    try:
        return edited(base, start, *edits)
    except EditRefused:
        return None


@pytest.mark.parametrize("name", SUBJECTS)
def test_one_edit_is_rebuilt_from_what_is_listed(name: str) -> None:
    met: Counter[str] = Counter()
    changed: set[str] = set()
    assert len(histories(name)) == HISTORIES - 3 * (name not in REMOVABLE)
    for history, base in histories(name).items():
        for edit in [*sets(name), *others(name)]:
            draft = edited_or_none(base, base, edit)
            if draft is None:
                continue
            met[edit["op"]] += 1
            met[history] += 1
            found = listed(base, draft)
            changed |= {change["pointer"] for change in found}
            oracle.agree(oracle.stored(*base), oracle.stored(*draft), found)
    operations = {"set", "remove", "confirm", "put", "accept"}
    assert operations | set(histories(name)) <= met.keys()
    assert name not in REMOVABLE or met["remove_descriptor"]
    kind, _ = SUBJECTS[name]
    either = {"column": {"derived"}, "derived": set(WITH)}.get(name, set())
    bound = {field for field in FIELDS[kind] if (kind, field) in BOUND}
    unchanged = {field for field in FIELDS[kind] if f"/fields/{field}" not in changed}
    assert unchanged - bound == either


@pytest.mark.parametrize("name", SUBJECTS)
def test_two_edits_in_one_change_or_two_are_rebuilt_from_what_is_listed(name: str) -> None:
    met: Counter[str] = Counter()
    for history, base in histories(name).items():
        before = oracle.stored(*base)
        first = {n: edited_or_none(base, base, one) for n, one in enumerate(others(name))}
        for (n, one), two in itertools.product(enumerate(others(name)), others(name)):
            start = first[n]
            cases = [None if start is None else edited_or_none(base, start, two)]
            # In one change nothing is checked or versioned in between: one history shows it.
            if history == "field tombstones":
                cases.append(edited_or_none(base, base, one, two))
            for draft in cases:
                if draft is None:
                    continue
                found = listed(base, draft)
                oracle.agree(before, oracle.stored(*draft), found)
                met[history] += 1
                met["nothing"] += not found
                met.update({change["happened"] for change in found})
                met["no kind"] += any("kind" not in change for change in found)
    assert set(histories(name)) <= met.keys()
    # An edit undone gives the base again, and is listed as nothing.
    assert met["nothing"], met
    assert all(met[word] for word in ("added", "removed", "changed", "curation", "tombstone")), met
    # Put back and removed again: on neither side, and only its tombstone tells it.
    assert bool(met["no kind"]) == (name in REMOVABLE), met


# --- The pure function, on what no store writes ---------------------------------------------------

ENTRY: Json = {"status": "asserted", "by": ADA, "at": AT}
VALUES: list[tuple[Any, str]] = [
    (None, "null"),
    (1, "1"),
    (1.0, "1"),
    (True, "true"),
    ({}, "{}"),
]
"""Values, and what JSON's canonical form writes them as: Python has three of them equal."""
ENTRIES: list[tuple[Json | None, str]] = [
    (None, "none"),
    (ENTRY, "entry"),
    ({**ENTRY, "inferred": None}, "entry, inferred null"),
    ({**ENTRY, "inferred": 1}, "entry, inferred 1"),
    ({**ENTRY, "inferred": 1.0}, "entry, inferred 1"),
    ({**ENTRY, "inferred": True}, "entry, inferred true"),
    ({**ENTRY, "evidence": "Seen"}, "entry, evidence"),
]
KEPT_OUT: list[tuple[tuple[Any, int] | None, str]] = [
    (None, "none"),
    ((None, 1), "null at 1"),
    ((None, 2), "null at 2"),
    ((0, 1), "0 at 1"),
    ((False, 1), "false at 1"),
]
ABSENT = "absent"
Held = tuple[str, str, str, Contents]
"""A side: what its value, entry and tombstone are written as, and the side."""


def side(name: str, value: Any, entry: Json | None, kept: tuple[Any, int] | None) -> Contents:
    written: Json = {"id": "loans", "kind": "table", "version": 1, "label": "L", "curation": {}}
    if value != ABSENT:
        written["extensions"] = {"p": {name: value}}
        token = name.replace("~", "~0").replace("/", "~1")
        if entry is not None:
            written["curation"][f"/extensions/p/{token}"] = entry
    if not written["curation"]:
        del written["curation"]
    pointer = "/extensions/p/" + name.replace("~", "~0").replace("/", "~1")
    tombs = [] if kept is None else [Tombstone("loans", pointer, *kept)]
    return Contents({"loans": written}, {found.key: found for found in tombs})


def _sides() -> list[Held]:
    found: list[Held] = []
    for kept, tombstone in KEPT_OUT:
        found.append((ABSENT, "none", tombstone, side("n", ABSENT, None, kept)))
        for (value, written), (entry, said) in itertools.product(VALUES, ENTRIES):
            found.append((written, said, tombstone, side("n", value, entry, kept)))
    return found


def _expected(before: Held, after: Held) -> str | None:
    """The table of D463, by what each side is written as."""
    if before[:3] == after[:3]:
        return None
    if before[0] == ABSENT:
        return "tombstone" if after[0] == ABSENT else "added"
    if after[0] == ABSENT:
        return "removed"
    if before[0] != after[0]:
        return "changed"
    return "curation" if before[1] != after[1] else "tombstone"


def test_what_happened_is_the_table_s_for_every_pair_of_sides() -> None:
    """180 states a side, a value and a tombstone together among them (which no store writes)."""
    states = _sides()
    assert len(states) == 180
    met: Counter[str | None] = Counter()
    for before, after in itertools.product(states, repeat=2):
        expected = _expected(before, after)
        met[expected] += 1
        found = compared(before[3], after[3])
        if expected is None:
            assert found == [], (before[:3], after[:3])
            continue
        [change] = found
        assert (change.pointer, change.happened) == ("/extensions/p/n", expected)
        given = json.loads(shown(change)[0].model_dump_json())
        for member, held in (("before", before), ("after", after)):
            assert (member in given) == (held[0] != ABSENT)
            assert (f"tombstone_{member}" in given) == (held[2] != "none")
            if member in given:
                assert json.dumps(given[member]["value"]).replace(".0", "") == held[0]
                assert ("entry" in given[member]) == (held[1] != "none")
                entry = given[member].get("entry", {})
                assert ("inferred" in entry) == ("inferred" in held[1])
                assert ("evidence" in entry) == ("evidence" in held[1])
            if held[2] != "none":
                kept = given[f"tombstone_{member}"]
                written = json.dumps(kept["inferred"]["value"])
                assert f"{written} at {kept['version']}" == held[2]
    assert set(met) == {None, "added", "removed", "changed", "curation", "tombstone"}


@pytest.mark.parametrize("pointer", ["", "/definition"])
def test_a_tombstone_that_differs_is_listed_where_neither_side_has_the_descriptor(
    pointer: str,
) -> None:
    states = [
        None,
        *(
            Tombstone("ep:x", pointer, None, at, infers)
            for at in (1, 2)
            for infers in (True, False)
        ),
    ]
    for one, two in itertools.permutations(states, 2):
        sides = [Contents({}, {} if held is None else {held.key: held}) for held in (one, two)]
        [change] = compared(*sides)
        assert (change.descriptor, change.pointer, change.kind) == ("ep:x", pointer, None)
        assert (change.happened, change.before, change.after) == ("tombstone", None, None)
        assert (change.tombstone_before, change.tombstone_after) == (one, two)


@pytest.mark.parametrize("before", [False, True])
@pytest.mark.parametrize("after", [False, True])
def test_the_descriptor_itself_is_listed_where_it_comes_goes_or_its_tombstone_differs(
    before: bool, after: bool
) -> None:
    whole: Json = {"id": "ep:x", "kind": "endpoint", "version": 3, "label": "X"}
    tombs = [None, Tombstone("ep:x", "", {"/label": None}, 1), Tombstone("ep:x", "", {}, 1)]
    for one, two in itertools.product(tombs, repeat=2):
        base = Contents({"ep:x": whole} if before else {}, {} if one is None else {one.key: one})
        draft = Contents({"ep:x": whole} if after else {}, {} if two is None else {two.key: two})
        found = {change.pointer: change for change in compared(base, draft)}
        assert ("/label" in found) == (before != after)
        assert ("" in found) == (before != after or one != two)
        if "" in found:
            itself = json.loads(shown(found[""])[0].model_dump_json())
            happened = "tombstone" if before == after else "added" if after else "removed"
            assert itself["happened"] == happened
            assert itself.get("kind") == ("endpoint" if before or after else None)
            assert "before" not in itself
            assert "after" not in itself


NAMES = ["", "~", "/", "~1", "~0", "a/b~c", "~~//", "é", "\uff5e", "\U0001f333", "extensions"]


def test_names_with_a_pointer_s_own_characters_are_told_apart_and_ordered_by_code_point() -> None:
    """The last two but one are ordered otherwise by UTF-16, as RFC 8785 orders an object."""
    for draws in ([1, True], [True, ABSENT], [ABSENT, None]):
        sides: list[Json] = []
        for value in draws:
            written: Json = {"id": "loans", "kind": "table", "version": 1, "label": "L"}
            if value != ABSENT:
                written["extensions"] = {name or "p": dict.fromkeys(NAMES, value) for name in NAMES}
            sides.append(written)
        found = compared(*(Contents({"loans": written}, {}) for written in sides))
        given = [json.loads(shown(change)[0].model_dump_json()) for change in found]
        assert len(given) == len(NAMES) ** 2
        held = [oracle.Stored({"loans": {**written, "curation": {}}}, {}) for written in sides]
        oracle.agree(held[0], held[1], given)


WHOLE: Json = {
    "id": "loans",
    "kind": "table",
    "version": 1,
    "label": "L",
    "curation": {"/label": ENTRY},
}


def test_a_member_the_listing_does_not_know_is_listed_under_its_own_name() -> None:
    """A model that gains a member, or a ``fields`` or ``extensions`` of another shape."""
    base = Contents({"loans": WHOLE}, {})
    unknown: list[tuple[Json, str]] = [
        ({"notes/new": {"a": {"b": 1}}}, "/notes~1new"),
        ({"fields": 3}, "/fields"),
        ({"fields": {}}, "/fields"),
        ({"extensions": [1]}, "/extensions"),
        ({"extensions": {"p": 1}}, "/extensions/p"),
        ({"extensions": {"p": {}}}, "/extensions/p"),
    ]
    for given, pointer in unknown:
        [change] = compared(base, Contents({"loans": {**WHOLE, **given}}, {}))
        assert (change.pointer, change.happened) == (pointer, "added")


@pytest.mark.parametrize(
    "given",
    [
        {"version": 2},
        {"kind": "column"},
        {"curation": {"/label": {**ENTRY, "note": "SECRET"}}},
        {"curation": {"/label": {**ENTRY, "evidence": None}}},
        {"curation": {"/label": ENTRY, "/definition": {**ENTRY, "evidence": "SECRET"}}},
        {"curation": {"/label": ENTRY, "/curation/SECRET": ENTRY}, "definition": "D"},
    ],
    ids=["version alone", "kind", "entry's member", "null evidence", "no value", "no member"],
)
@pytest.mark.parametrize("swapped", [False, True])
def test_a_difference_that_cannot_be_shown_is_an_error_without_data(
    given: Json, swapped: bool
) -> None:
    sides = [Contents({"loans": WHOLE}, {}), Contents({"loans": {**WHOLE, **given}}, {})]
    with pytest.raises(Unlisted) as raised:
        compared(*(reversed(sides) if swapped else sides))
    assert str(raised.value) == "a draft differs from its base in a way the listing cannot show"
    assert raised.value.__cause__ is None


def test_a_tombstone_does_not_stand_for_a_version_that_nothing_explains() -> None:
    tombstone = Tombstone("loans", "/definition", None, 1)
    draft = Contents({"loans": {**WHOLE, "version": 2}}, {tombstone.key: tombstone})
    with pytest.raises(Unlisted):
        compared(Contents({"loans": WHOLE}, {}), draft)


def test_an_entry_of_the_answer_has_every_member_of_a_stored_one() -> None:
    assert set(DraftEntry.model_fields) == set(CurationStatus.model_fields)
