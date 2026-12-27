"""Every member of every descriptor, written by every route that a session has, against what a
listing and a preview then say of disclosure (SPEC D468).

``test_disclosure_fields.py`` sorts the members into those that are counted, the words and those
that no session can write. This file holds both halves of that by trying.

**The routes** (``ROUTES``): a field set or removed; a put of the whole descriptor; an accepted
proposal of the field, and of the whole descriptor, each previewed first (D466, D471). Each case of
the other file (``EVERY``), and of ``WITHIN``, which has the members inside a field that no case
there changes, is written by each route that can: all make the same descriptors, so what is said is
the same.

**The domain** is held to the models: over the cases, every member of every kind is seen to change
in what the store then holds, and every member of every model inside a field, at any depth, but for
those of ``ABSENT``, which are exactly those that no route writes: each is tried by each route, and
by an extension that has its name. A member that a model gains fails until a case changes it.

**What must hold.** A table that a change builds again, whose cells or statistics are stored
otherwise, or that a preview names for either, is told of: it, or a column of it, is in
``counting`` or in ``identifiers``, whichever way the change is read. The oracle reads the
manifests and their blobs (``desk.moved``). The other way is not held: a name can be a false alarm,
and never a silence. ``MOVES`` writes down which members were seen to make a table again, so that
the rule is met by each of them.

Mutants: a table's ``source`` among the words, or its ``parse``, or one member of it; each field a
column is built from; a range and the declared values; the identifiers left out; ``provenance``
named; a delimiter or a format that moves no cell unnamed; the tables of a release without
statistics unnamed.
"""

import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any, cast

import pytest
from pydantic import BaseModel
from tests.core.catalog import test_disclosure_fields as fields
from tests.core.catalog.test_disclosure_fields import (
    ANYWHERE,
    BASE,
    CLAUSES,
    COVER,
    EVERY,
    KINDS,
    LINK,
    REGISTRY,
    Case,
    Json,
    body,
    covered,
    curated,
    edited,
    put,
    rewrite,
    set_,
)
from tests.core.catalog.world import ADA, World, ticking_clock
from tests.core.importers.builders import build_xlsx
from tests.core.store.desk import moved

from aibi.core.operator import cli
from aibi.core.schema.curation import ChangeRequest, ProposalInput
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.operator import (
    AcceptPreview,
    DisclosureChange,
    DraftChanges,
    EditsPreview,
    EditsPreviewRequest,
)
from aibi.core.store import sessions
from aibi.core.store.changes import (
    accept_preview,
    disclosure_between,
    draft_changes,
    edits_preview,
)
from aibi.core.store.edits import EditRefused
from aibi.core.store.manifest import Manifest
from aibi.core.store.proposals import propose_descriptor
from aibi.core.store.store import Pin, Store, StoreRefused

# --- The members inside a field ------------------------------------------------------------------

FILES = {
    **fields.files(),
    # Its header is there twice, so that another row can be it.
    "leaves.csv": "leaf,shade\nleaf,shade\nl1,'x'\nl2,é\n".encode(),
    # One column, which any delimiter leaves one.
    "codes.csv": b"code\nc1\nc2\n",
    "days.csv": b"day,one,two,three\n"
    b"d1,2020-01-01,2021-02-03,2022-03-04\nd2,2020-05-01,,2022-03-04\n",
    # The tables of a coverage, each with another column that could be read for each of its own.
    "audits.csv": b"of,again,season,plot\n"
    b"tree1,tree1,x1,p1\ntree1,tree1,x1,p1\ntree2,tree2,x1,p0\n",
    "plots.csv": b"of,again,plot,next\ntree1,tree1,p1,p0\ntree1,tree1,p1,p0\ntree2,tree2,p0,p1\n",
    "plans.csv": b"plot,next,season,whole\np0,p1,x1,true\np1,p0,x1,false\n",
    "beds.xlsx": build_xlsx([("beds", [["bed", "size"], ["b1", 3], ["b2", 4]])]),
    "drafts.csv": b"plot,season\np0,x1\np1,x1\n",
}


def read_as(table: str, **parse: Any) -> Json:
    source = {"kind": "file", "name": table, "original_name": f"{table}.csv"}
    return set_(table, "source", {**source, "parse": {**fields.PARSED, **parse}})


def within(name: str, *edits: Json, first: Sequence[Json] = ()) -> Case:
    return Case(name, frozenset(), frozenset(), edits, tuple(first))


def direct(**given: Any) -> Json:
    return covered(parents={**fields.DIRECT, **given})


def grouped(assignment: Json | None = None, groups: Json | None = None) -> Json:
    one = {**fields.GROUPED["assignment"], **(assignment or {})}
    return covered(
        parents={"assignment": one, "groups": {**fields.GROUPED["groups"], **(groups or {})}}
    )


def computed(identifier: str, op: str, **given: Any) -> Json:
    return put("column", identifier, datatype="number", derived={"op": op, **given})


def gap(**given: Any) -> Json:
    return computed("days.gap", "date_diff", **{"from": "one", "to": "two", "units": "d", **given})


def later(**given: Any) -> Json:
    return computed("trees.later", "unit_convert", **{"input": "months", "units": "d", **given})


def valued(**given: Any) -> Json:
    first = {"value": "a", "label": "Good", "concepts": [TERM]}
    listed = [{**first, **given}, {"value": "b"}, {"value": "c"}]
    return set_("harvests.grade", "permissible_values", {"values": listed, "ordered": False})


def mapped(concept: str, transform: Json | None) -> Json:
    return set_("trees.months", "maps_to", {"concept": concept, "transform": transform})


GROWN = {
    "time_column": "kg",
    "status_column": "grade",
    "event_coding": {"event": ["a"], "censored": ["b"]},
}
TERM = {"system": "s", "code": "c", "label": "x", "relation": "exact"}
DATED = [set_(f"days.{name}", "datatype", "date") for name in ("one", "two", "three")]
PLANS = [
    set_("plans.whole", "datatype", "boolean"),
    set_("drafts", "role", "coverage"),
    set_("drafts", "primary_key", ["plot"]),
]
DATASET = {"kind": "files", "location": "here", "commit": "c0"}
PAGE = {"source": "A page", "pipeline": {"name": "p", "version": "1"}, "citation": ["A book"]}
RANGED = set_("trees.height", "range", {"min": 0, "max": 20})
ASSUMED = set_("trees.variety", "assumed", {"value": "plum", "tokens": ["quince"]})
NO_QUINCE = set_("trees.variety", "permissible_values", fields.values("apple", "pear", "plum"))
WITHIN: list[Case] = [
    within("another quote", read_as("leaves", quote="'")),
    within("another encoding", read_as("leaves", encoding="latin-1")),
    within("another header row", read_as("leaves", header_row=1)),
    within("a row skipped", read_as("leaves", skip_rows=1)),
    within("another delimiter", read_as("codes", delimiter=";")),
    within(
        "another format alone",
        read_as("codes", format="tsv", delimiter="\t"),
        first=[read_as("codes", delimiter="\t")],
    ),
    within(
        "a source of another kind",
        set_("beds_beds", "source", {"kind": "database", "name": "b", "original_name": "Bed"}),
    ),
    within("another table of coverage", direct(table="plots"), first=[direct()]),
    within(
        "another column of parents", direct(parent_columns={"again": "tree_id"}), first=[direct()]
    ),
    within("a scope", direct(scope_columns={"season": "season"}), first=[direct()]),
    within("another assignment", grouped({"table": "audits"}), first=[grouped()]),
    within(
        "another assigned column",
        grouped({"parent_columns": {"again": "tree_id"}}),
        first=[grouped()],
    ),
    within("another group", grouped({"group_column": "next"}), first=[grouped()]),
    within(
        "another table of groups", grouped(None, {"table": "drafts"}), first=[*PLANS, grouped()]
    ),
    within("another column of groups", grouped(None, {"group_column": "next"}), first=[grouped()]),
    within(
        "groups with a scope",
        grouped(None, {"scope_columns": {"season": "season"}}),
        first=[grouped()],
    ),
    within(
        "groups that cover all",
        grouped(None, {"scope_columns": {"season": "season"}, "covers_all_column": "whole"}),
        first=[*PLANS, grouped()],
    ),
    within("another start", gap(**{"from": "three"}), first=[*DATED, gap()]),
    within("another end", gap(to="three"), first=[*DATED, gap()]),
    within("another unit of a gap", gap(units="mo"), first=[*DATED, gap()]),
    within("another converted column", later(input="seen"), first=[later()]),
    within("units that a conversion reads", set_("trees.months", "units", "a"), first=[later()]),
    within("another converted unit", later(units="a"), first=[later()]),
    within(
        "another operator",
        computed("harvests.half", "arith", operator="+", args=["kg", 3]),
        first=[computed("harvests.half", "arith", operator="*", args=["kg", 3])],
    ),
    within(
        "other arguments",
        computed("harvests.half", "arith", operator="*", args=["kg", 2]),
        first=[computed("harvests.half", "arith", operator="*", args=["kg", 3])],
    ),
    within(
        "a conversion for arithmetic",
        computed("harvests.half", "unit_convert", input="kg", units="kg"),
        first=[
            set_("harvests.kg", "units", "kg"),
            computed("harvests.half", "arith", operator="*", args=["kg", 3]),
        ],
    ),
    within(
        "a mapping for a difference",
        put(
            "column",
            "days.gap",
            datatype="category",
            derived={"op": "value_map", "input": "day", "map": {"d1": "x", "d2": "y"}},
        ),
        first=[*DATED, gap()],
    ),
    within(
        "another mapped column",
        set_("harvests.mark", "derived", {**fields.MARKS, "input": "season"}),
        first=[fields.MARKED],
    ),
    within(
        "another assumed value",
        set_("trees.variety", "assumed", {"value": "pear", "tokens": ["quince"]}),
        first=[NO_QUINCE, ASSUMED],
    ),
    within(
        "other assumed tokens",
        set_("trees.variety", "assumed", {"value": "plum", "tokens": ["quinces"]}),
        first=[NO_QUINCE, ASSUMED],
    ),
    within(
        "another end of a range",
        set_("trees.height", "range", {"min": 1, "max": 21}),
        first=[RANGED],
    ),
    within("a list as JSON", set_("trees.tags", "list_syntax", {"format": "json"})),
    within(
        "a column's metadata",
        set_("trees.fell", "source", {"original_name": "fell", "metadata": {"a": "b"}}),
    ),
    within(
        "another concept",
        mapped("groves:mark", None),
        first=[mapped("groves:size", {"unit_from": "mo", "unit_to": "d"})],
    ),
    within(
        "other units of a mapping",
        mapped("groves:size", {"unit_from": "d", "unit_to": "a"}),
        first=[mapped("groves:size", {"unit_from": "mo", "unit_to": "d"})],
    ),
    within(
        "other values of a mapping",
        set_(
            "harvests.grade",
            "maps_to",
            {"concept": "groves:mark", "transform": {"value_map": {"b": "good"}}},
        ),
        first=[set_("harvests.grade", "maps_to", fields.MAPPED)],
    ),
    within("another value", valued(value="d"), first=[valued()]),
    within("a value's label", valued(label="Better"), first=[valued()]),
    within(
        "a value's concept",
        valued(concepts=[{"system": "t", "code": "d", "label": "y", "relation": "related"}]),
        first=[valued()],
    ),
    within(
        "another entry",
        put("endpoint", "ep:felled", **{**fields.ENDED, "entry": {"column": "height"}}),
        first=[
            set_("trees.height", "datatype", "time_offset"),
            set_("trees.height", "units", "mo"),
            put("endpoint", "ep:felled", **{**fields.ENDED, "entry": {"column": "seen"}}),
        ],
    ),
    within(
        "another table's endpoint",
        put("endpoint", "ep:felled", **{**fields.ENDED, "table": "harvests", **GROWN}),
        first=[
            set_("harvests.kg", "datatype", "time_offset"),
            set_("harvests.kg", "units", "mo"),
            put("endpoint", "ep:felled", **fields.ENDED),
        ],
    ),
    within(
        "an endpoint of no table",
        {"op": "remove", "descriptor": "ep:felled", "pointer": "/fields/table"},
        first=[put("endpoint", "ep:felled", **fields.ENDED)],
    ),
    within(
        "where the files were",
        set_("dataset", "source", {"kind": "pack", "location": "there", "commit": "c1"}),
        first=[set_("dataset", "source", DATASET)],
    ),
    within(
        "where a table is from",
        rewrite(
            "trees",
            provenance={
                "source": "B",
                "pipeline": {"name": "q", "version": "2"},
                "citation": ["Another"],
            },
        ),
        first=[rewrite("trees", provenance=PAGE)],
    ),
]
"""The members of the models inside a field, where no case of ``CASES`` changes them."""
CASES = [*EVERY, *WITHIN]


# --- The routes ----------------------------------------------------------------------------------


@dataclass
class Bench:
    """One release of the orchard, published for each different start of a case."""

    store: Store
    world: World
    made: dict[str, str] = field(default_factory=dict[str, str])

    def of(self, case: Case) -> str:
        key = json.dumps(case.first)
        if key not in self.made:
            self.made[key] = f"orchard{len(self.made):03d}"
            self.world.publish(self.made[key], FILES)
            opened = sessions.open_session(self.store, self.made[key], ADA)
            inferred = sorted(
                each.id
                for each in self.store.descriptors(opened.draft)
                if each.kind in ("coverage", "relationship")
            )
            sessions.discard(self.store, self.made[key], opened.handle, opened.draft, ADA)
            # What the import inferred between these tables is not the orchard's.
            edits = [fields.gone(one) for one in inferred]
            edits += [edit for edit in BASE if edit["op"] != "remove_descriptor"]
            curated(self.store, self.made[key], [*edits, *case.first])
        return self.made[key]


@dataclass
class Written:
    """What one route made of a base, and what was said of it."""

    before: tuple[Descriptor, ...]
    after: tuple[Descriptor, ...]
    built: set[str]
    """The tables whose cells or statistics are stored otherwise, read from the manifests."""
    page: DraftChanges
    preview: AcceptPreview | EditsPreview


def attempt(
    store: Store, dataset: str, edits: Sequence[Json], proposed: Json | None = None
) -> Written:
    """The edits, or the accept of what is proposed, in a session that is then discarded."""
    opened = sessions.open_session(store, dataset, ADA)
    draft = opened.draft
    try:
        with store.pin() as pin:
            pin.manifest(opened.base)
            preview = None
            if proposed is not None:
                given = ProposalInput.model_validate({"evidence": "Why", **proposed})
                number = propose_descriptor(
                    store, dataset, given, "agent:helper", registry=REGISTRY
                )
                preview = accept_preview(store, dataset, draft, number, ADA, registry=REGISTRY)
                edits = [{"op": "accept", "proposal": number}]
            request = ChangeRequest.model_validate({"edits": list(edits)})
            refused = None
            if preview is None:
                asked = {"draft": draft, "edits": list(edits)}
                shown = EditsPreviewRequest.model_validate(asked).edits
                try:
                    preview = edits_preview(store, dataset, draft, shown, ADA, registry=REGISTRY)
                except (EditRefused, StoreRefused) as error:
                    refused = refusal(error)
            try:
                draft = sessions.change(
                    store, dataset, opened.handle, draft, request, ADA, registry=REGISTRY
                )
            except (EditRefused, StoreRefused) as error:
                if refused is not None and refused != refusal(error):
                    pytest.fail(f"the preview refuses otherwise: {refused}")
                raise
            assert preview is not None, refused
            found = moved(store, opened.base, draft)
            return Written(
                tuple(store.descriptors(opened.base)),
                tuple(store.descriptors(draft)),
                found.cells | found.statistics,
                draft_changes(store, dataset, draft),
                preview,
            )
    finally:
        sessions.discard(store, dataset, opened.handle, draft, ADA)


def pointers(descriptor: Json) -> dict[str, Any]:
    """The members that a pointer of a session's reaches, by it, and ``provenance``, by none."""
    found = {f"/{name}": value for name, value in descriptor.items()}
    for name in ("id", "kind", "fields", "extensions"):
        found.pop(f"/{name}", None)
    found |= {f"/fields/{name}": value for name, value in descriptor["fields"].items()}
    for pack, given in descriptor.get("extensions", {}).items():
        found |= {f"/extensions/{pack}/{name}": value for name, value in given.items()}
    return found


Step = tuple[list[Json], Json | None]
"""The edits, or what is proposed."""


def routes(before: Sequence[Descriptor], after: Sequence[Descriptor]) -> dict[str, Step]:
    """The change from the one to the other, written by each route that can write it."""
    old, new = (
        {each.id: json.dumps(body(side, each.id)) for each in side} for side in (before, after)
    )
    changed = sorted(one for one in old.keys() | new.keys() if old.get(one) != new.get(one))
    found: dict[str, Step] = {}
    whole: list[Json] = []
    parts: list[Json] | None = []
    # A relationship goes after its coverage, and comes before it.
    for one in sorted(changed, key=lambda one: (one.startswith("rel:") == (one not in new), one)):
        if one not in new:
            whole.append({"op": "remove_descriptor", "descriptor": one})
            parts = None
            continue
        target = json.loads(new[one])
        whole.append({"op": "put", "descriptor": target})
        if one not in old:
            parts = None
            continue
        was, now = pointers(json.loads(old[one])), pointers(target)
        for pointer in sorted(was.keys() | now.keys()):
            if was.get(pointer) == now.get(pointer) and (pointer in was) == (pointer in now):
                continue
            if pointer == "/provenance":
                parts = None
            if parts is None:
                break
            edit = {"op": "remove", "descriptor": one, "pointer": pointer}
            parts.append(edit if pointer not in now else set_(one, pointer, now[pointer]))
    found["a put"] = (whole, None)
    if parts:
        found["a field"] = (parts, None)
    if len(whole) == 1:
        [edit] = whole
        given = {"value": edit["descriptor"]} if edit["op"] == "put" else {"remove": True}
        found["an accepted descriptor"] = ([], {"descriptor": changed[0], "pointer": "", **given})
    if parts is not None and len(parts) == 1:
        [edit] = parts
        given = {"remove": True} if edit["op"] == "remove" else {"value": edit["value"]}
        proposed = {"descriptor": edit["descriptor"], "pointer": edit["pointer"], **given}
        found["an accepted field"] = ([], proposed)
    return found


ROUTES = {"a put", "a field", "an accepted descriptor", "an accepted field"}


@pytest.fixture(scope="module")
def bench(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Bench]:
    root = tmp_path_factory.mktemp("writes")
    (root / "imports").mkdir()
    store = Store(root / "data", clock=ticking_clock())
    try:
        yield Bench(store, World(root, store))
    finally:
        store.close()


@pytest.fixture(scope="module")
def written(bench: Bench) -> dict[str, dict[str, Written]]:
    """Each case by each route, and as the case itself has it (``""``)."""
    found: dict[str, dict[str, Written]] = {}
    for case in CASES:
        dataset = bench.of(case)
        latest = bench.store.latest(dataset)
        assert latest is not None
        base = tuple(bench.store.descriptors(latest.manifest))
        own = attempt(bench.store, dataset, edited(base, case.edits))
        found[case.name] = {"": own}
        for route, (edits, proposed) in routes(own.before, own.after).items():
            found[case.name][route] = attempt(bench.store, dataset, edits, proposed)
    return found


# --- What must hold ------------------------------------------------------------------------------


def told(found: DisclosureChange) -> set[str]:
    """The tables that something is said of."""
    names = [*found.counting, *found.identifiers.on, *found.identifiers.off]
    return {name.split(".", 1)[0] for name in names}


def contents(side: Sequence[Descriptor]) -> dict[str, Json]:
    return {each.id: body(side, each.id) for each in side}


def test_each_route_that_can_write_a_change_writes_the_same_one(
    written: dict[str, dict[str, Written]],
) -> None:
    met: dict[str, int] = {}
    for name, by_route in written.items():
        own = by_route[""]
        for route, made in by_route.items():
            met[route] = met.get(route, 0) + 1
            assert contents(made.after) == contents(own.after), (name, route)
            assert made.page.disclosure == own.page.disclosure, (name, route)
            assert (made.page.cells, made.page.statistics) == (own.page.cells, own.page.statistics)
    assert met.keys() - {""} == ROUTES
    assert min(met.values()) > 40, met


def test_a_table_that_is_made_again_is_never_without_a_word_of_it(
    written: dict[str, dict[str, Written]],
) -> None:
    for name, by_route in written.items():
        for route, made in by_route.items():
            assert made.page.cells is not None
            assert made.page.statistics is not None
            assert {*made.page.cells, *made.page.statistics} == made.built
            # The descriptors alone account for it: nothing was added for want of statistics.
            found = disclosure_between(made.before, made.after)
            assert made.built <= told(found), (name, route)
            assert made.page.disclosure == found
            back = disclosure_between(made.after, made.before)
            assert made.built <= told(back), (name, route)
            again = {*made.preview.rebuilds, *made.preview.statistics}
            assert made.built <= again
            assert again <= told(made.preview.disclosure), (name, route)
            assert made.preview.disclosure == made.page.disclosure


def test_a_member_inside_a_field_is_told_of_though_nothing_is_made_again(
    written: dict[str, dict[str, Written]],
) -> None:
    """A delimiter that a file of one column has no use for moves no cell of it, and is named."""
    silent: set[str] = set()
    for case in WITHIN:
        [edit] = case.edits
        given = edit["descriptor"]["id"] if edit["op"] == "put" else edit["descriptor"]
        made = written[case.name][""]
        for found in (
            disclosure_between(made.before, made.after),
            disclosure_between(made.after, made.before),
        ):
            assert found.counting in ([given], []), case.name
            if not found.counting:
                silent.add(case.name)
    assert silent == {"where the files were", "where a table is from"}


def test_the_command_line_says_that_nothing_is_named_only_where_nothing_was_made_again(
    written: dict[str, dict[str, Written]],
) -> None:
    said = {
        name
        for name, by_route in written.items()
        for lines in [cli._disclosure(by_route[""].page.disclosure)]  # pyright: ignore
        if lines[-1].strip() == cli._DISCLOSED["hides-same"]  # pyright: ignore
    }
    # The last declares an identifier that a key makes one already.
    words = {"words", "where the files were", "where a table is from"}
    assert said == {*words, "an identifier that a key makes one"}
    assert not any(written[name][""].built for name in said)


def differing(one: Any, two: Any) -> Iterator[tuple[str, str]]:
    """The members, by model, that differ between two values of a field, at any depth."""
    if isinstance(one, BaseModel) and isinstance(two, BaseModel) and type(one) is not type(two):
        # Two models of a union are told apart by the one member that says which.
        yield from ((type(each).__name__, "op") for each in (one, two) if hasattr(each, "op"))
    elif isinstance(one, BaseModel) and type(one) is type(two):
        for name in type(one).model_fields:
            left, right = getattr(one, name), getattr(two, name)
            if left != right or type(left) is not type(right):
                yield type(one).__name__, name
                yield from differing(left, right)
    elif isinstance(one, dict) and isinstance(two, dict):
        given, other = cast(Json, one), cast(Json, two)
        for name in given.keys() & other.keys():
            yield from differing(given[name], other[name])
    elif isinstance(one, list | tuple) and isinstance(two, list | tuple):
        for left, right in zip(one, two, strict=False):
            yield from differing(left, right)


def changed_members(made: Written) -> set[tuple[str, str]]:
    """The members, by kind and by model, that a change moved in what the store holds."""
    found: set[tuple[str, str]] = set()
    old, new = ({each.id: each for each in side} for side in (made.before, made.after))
    for one in old.keys() & new.keys():
        left, right = old[one], new[one]
        for name in type(left).model_fields:
            if getattr(left, name) != getattr(right, name) and name != "fields":
                found.add((ANYWHERE, name))
                found |= {*differing(getattr(left, name), getattr(right, name))}
        for model, name in differing(left.fields, right.fields):
            found.add((left.kind, name) if model == type(left.fields).__name__ else (model, name))
    return found


def test_every_member_is_changed_by_a_case_or_is_one_that_no_route_writes(
    written: dict[str, dict[str, Written]],
) -> None:
    seen: set[tuple[str, str]] = set()
    again: set[tuple[str, str]] = set()
    for by_route in written.values():
        changed = changed_members(by_route[""])
        seen |= changed
        alone = {(kind, name) for kind, name in changed if kind in KINDS and kind != ANYWHERE}
        if by_route[""].built and len(alone) == 1:
            again |= alone
    _, members = fields.nested_in_the_models()
    inside = {
        (model, name) for model, names in members.items() if model not in CLAUSES for name in names
    }
    assert fields.fields_of_the_models() - seen == UNWRITTEN.keys() - {
        (ANYWHERE, "version"),
        (ANYWHERE, "curation"),
    }
    # What an importer inferred stays with the entry, which every change of the field writes.
    assert inside - seen == {("CurationStatus", "inferred")}
    assert again == MOVES


MOVES = {
    ("table", "primary_key"),
    ("table", "source"),
    ("column", "assumed"),
    ("column", "datatype"),
    ("column", "derived"),
    ("column", "identifier"),
    ("column", "list_syntax"),
    ("column", "missing_codes"),
    ("column", "permissible_values"),
    ("column", "range"),
    ("column", "units"),
    ("relationship", "child_columns"),
    ("coverage", "parents"),
}
"""The members that were seen to make a table again when they alone were changed."""


# --- The members that no route writes ------------------------------------------------------------

RESHAPED = (
    set_("beds_beds", "source", {"kind": "pack", "name": "b", "original_name": "Bed"}),
    set_("beds_beds", "primary_key", ["bed"]),
    set_("beds_beds.size", "datatype", "category"),
    set_("beds_beds.size", "permissible_values", fields.values("3", "4")),
)
"""All that a table with absent values is to have (D401), so that they alone are refused."""
UNWRITTEN: dict[tuple[str, str], tuple[str, Any]] = {
    (ANYWHERE, "id"): ("trees.fell", "trees.felled"),
    (ANYWHERE, "kind"): ("trees.fell", "table"),
    (ANYWHERE, "version"): ("trees.fell", 7),
    (ANYWHERE, "curation"): (
        "trees.fell",
        {"/label": {"status": "asserted", "by": "operator:Eve", "at": "2026-01-01T00:00:00Z"}},
    ),
    ("column", "absent"): ("beds_beds.size", ["z"]),
    ("relationship", "child_table"): (LINK, "twins"),
    ("relationship", "role"): (LINK, "by"),
    ("coverage", "relationship"): (COVER, "rel:harvests.by"),
}
"""For each a descriptor, and a value that it does not have there. The last three are in the
descriptor's id, so a session changes them only by removing one descriptor and adding another."""
NO_VALUE = dict.fromkeys(("set", "remove", "accept", "accept removal"), "INVALID_VALUE")
IN_THE_ID = {
    **dict.fromkeys(("set", "put", "accept", "accept whole"), "INVALID_VALUE"),
    **dict.fromkeys(("remove", "accept removal"), "MISSING_MEMBER"),
}
REFUSED: dict[tuple[str, str], dict[str, str]] = {
    (ANYWHERE, "id"): {**NO_VALUE, "put": "COLUMNS_CHANGED", "accept whole": "INVALID_VALUE"},
    (ANYWHERE, "kind"): {**NO_VALUE, "put": "UNKNOWN_MEMBER", "accept whole": "UNKNOWN_MEMBER"},
    (ANYWHERE, "version"): {**NO_VALUE, "put": "INVALID_VALUE", "accept whole": "INVALID_VALUE"},
    (ANYWHERE, "curation"): {**NO_VALUE, "put": "INVALID_VALUE", "accept whole": "INVALID_VALUE"},
    # There is none to remove: tests/core/importers/test_reshaped.py has one, of a pack's importer.
    ("column", "absent"): {
        **dict.fromkeys(("set", "put", "accept", "accept whole"), "COLUMNS_CHANGED"),
        **dict.fromkeys(("remove", "accept removal"), "INVALID_VALUE"),
    },
    ("relationship", "child_table"): IN_THE_ID,
    ("relationship", "role"): dict.fromkeys(IN_THE_ID, "INVALID_VALUE"),
    ("coverage", "relationship"): IN_THE_ID,
}


def refusal(error: EditRefused | StoreRefused) -> str:
    found = error.refusals[0] if isinstance(error, EditRefused) else error.refusal
    return found.model_dump(mode="json")["code"]


@pytest.mark.parametrize("member", UNWRITTEN, ids="-".join)
def test_what_is_said_to_be_an_importer_s_is_refused_by_every_route(
    bench: Bench, member: tuple[str, str]
) -> None:
    kind, name = member
    one, value = UNWRITTEN[member]
    dataset = bench.of(within("", first=RESHAPED))
    latest = bench.store.latest(dataset)
    assert latest is not None
    have = body(tuple(bench.store.descriptors(latest.manifest)), one)
    pointer = f"/{name}" if kind == ANYWHERE else f"/fields/{name}"
    whole = (
        {**have, name: value}
        if kind == ANYWHERE
        else {**have, "fields": {**have["fields"], name: value}}
    )
    at = {"descriptor": one, "pointer": pointer}
    tries: dict[str, Step] = {
        "set": ([{"op": "set", **at, "value": value}], None),
        "remove": ([{"op": "remove", **at}], None),
        "put": ([{"op": "put", "descriptor": whole}], None),
        "accept": ([], {**at, "value": value}),
        "accept removal": ([], {**at, "remove": True}),
        "accept whole": ([], {"descriptor": one, "pointer": "", "value": whole}),
    }
    got: dict[str, str] = {}
    for route, (edits, proposed) in tries.items():
        with pytest.raises((EditRefused, StoreRefused)) as refused:
            attempt(bench.store, dataset, edits, proposed)
        got[route] = refusal(refused.value)
    assert got == REFUSED[member]
    # A pack's extension of that name is the pack's own member, and leaves the core's as it was.
    made = attempt(bench.store, dataset, [set_(one, f"/extensions/groves/{name}", value)])
    old, new = ({each.id: each for each in side} for side in (made.before, made.after))
    assert {each for each in old if old[each] != new[each]} == {one}
    before, after = body(made.before, one), body(made.after, one)
    assert after.pop("extensions")["groves"][name] == value
    before.pop("extensions", None)
    assert before == after


# --- A release without statistics ----------------------------------------------------------------


def test_the_tables_counted_for_the_first_time_are_told_of(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A release from before D270 keeps no statistics, so the catalogue describes none of it. The
    descriptors say nothing of that, and any change makes them for every table."""
    dataset = bench.of(Case("", frozenset(), frozenset(), ()))
    latest = bench.store.latest(dataset)
    assert latest is not None
    base = bench.store.descriptors(latest.manifest)
    tables = {each.id for each in base if each.kind == "table"}
    pinned = Pin.manifest

    def uncounted(self: Pin, manifest: str) -> Manifest:
        found = pinned(self, manifest)
        if manifest != latest.manifest:
            return found
        return found.model_copy(update={"statistics": None})

    monkeypatch.setattr(Pin, "manifest", uncounted)
    word = {"descriptor": "trees", "pointer": "/label", "value": "Trees"}
    for made in (
        attempt(bench.store, dataset, [{"op": "set", **word}]),
        attempt(bench.store, dataset, [], word),
    ):
        assert disclosure_between(made.before, made.after).counting == []
        assert set(made.page.statistics or ()) == tables
        assert made.page.disclosure is not None
        assert made.page.disclosure.counting == sorted(tables)
        assert set(made.preview.statistics) == tables
        assert made.preview.disclosure == made.page.disclosure
    # A table is named once: one that something names already, or a column of it, is not again.
    height = set_("trees.height", "units", "m")
    made = attempt(bench.store, dataset, [height])
    assert made.page.disclosure is not None
    assert made.page.disclosure.counting == sorted({*tables, "trees.height"} - {"trees"})
