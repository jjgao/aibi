"""Every descriptor field, changed both ways, against what the public tools then serve (SPEC D468).

A listing of a draft says what it changes of disclosure (``DisclosureChange``). It must never be
silent about a change after which a tool serves, under a count that stays, what the release before
it hid. The fields are read from the descriptor models, so a field that a model gains fails here
until it is sorted: into ``CASES``, which change it, or among the ``WORDS``, which one case changes
all together, or among those that no session can change (``APART``), which
``test_disclosure_writes.py`` holds by trying every way a session has to write them.

An orchard with small cells, under a ``min_cell_count`` of 3, is published once for each case, and
the case's release after it. Both are asked the same questions: counts of cohorts and their
explanation, every core analysis in the forms that a count hides or bounds, and every surface of
the catalogue (``tests.core.surfaces``: both descriptions, the queue, the analyses, the resources).
An answer is taken apart into **facts**, each number at its place and each note of the queue; a
refusal has none, and a suppressed count is ``null``. A fact that one release's answers have and
the other's lack or suppress was **hidden** there and is shown here, whatever hid it. The cases are
read both ways, so each field is given and taken away.

What must hold: where a fact was hidden before and is shown after, ``disclosure`` names the
descriptor that was changed, or the setting, or the column that it brings back (D485); the
memberships it says are withheld or served, by their relationship or their column, are those that
``run_analysis`` refuses (``WITHHELD_UNDER_K``) and serves; and it names a descriptor exactly where
a field that is not of the words changed. The oracle reads answers and the edits, and nothing of
``disclosure_between``'s own sorting. What it shares with it: the descriptors.
"""

import json
import pickle
import subprocess
import sys
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeAliasType, cast, get_args

import pytest
from pydantic import BaseModel, TypeAdapter, ValidationError
from tests.core.catalog.world import ADA, World, ticking_clock
from tests.core.surfaces import mask, surfaces

import aibi
from aibi.core.catalog.service import Catalog
from aibi.core.catalog.tools import BY_NAME, call
from aibi.core.engine.worker import Query, Rows, Workers
from aibi.core.schema import descriptors as models
from aibi.core.schema.curation import ChangeRequest
from aibi.core.schema.descriptors import ConceptDescriptor, Descriptor
from aibi.core.schema.document import ExistsLeaf
from aibi.core.schema.limits import MAX_QUERY_ANSWER_BYTES, QueryLimits
from aibi.core.schema.operator import DisclosureChange
from aibi.core.schema.output import text
from aibi.core.schema.pack_api import Pack, PackManifest, PackRegistry
from aibi.core.store import changes, sessions
from aibi.core.store.changes import disclosure_between
from aibi.core.store.store import Store

Json = dict[str, Any]
K = 3
KINDS: dict[str, type[models.Envelope]] = {
    "dataset": models.DatasetDescriptor,
    "table": models.TableDescriptor,
    "column": models.ColumnDescriptor,
    "relationship": models.RelationshipDescriptor,
    "coverage": models.CoverageDescriptor,
    "endpoint": models.EndpointDescriptor,
}
ANYWHERE = "any"
"""The kind of the members that every descriptor has."""


def fields_of_the_models() -> set[tuple[str, str]]:
    """Every member of every kind of a release's descriptors: its fields by kind, and the
    envelope's once."""
    found: set[tuple[str, str]] = set()
    for kind, model in KINDS.items():
        given = model.model_fields["fields"].annotation
        assert isinstance(given, type)
        assert issubclass(given, BaseModel)
        found |= {(kind, name) for name in given.model_fields}
        found |= {(ANYWHERE, name) for name in model.model_fields if name != "fields"}
    return found


def models_in(annotation: Any) -> list[type[BaseModel]]:
    """The models that a value of the annotation can hold, one level down."""
    if isinstance(annotation, TypeAliasType):
        return models_in(annotation.__value__)
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return [annotation]
    return [found for each in get_args(annotation) for found in models_in(each)]


def nested_in_the_models() -> tuple[dict[tuple[str, str], set[str]], dict[str, set[str]]]:
    """The models that each member reaches at any depth, by the member; and each one's members."""
    reached: dict[tuple[str, str], set[str]] = {}
    members: dict[str, set[str]] = {}
    for kind, model in KINDS.items():
        given = model.model_fields["fields"].annotation
        assert isinstance(given, type)
        assert issubclass(given, BaseModel)
        places = [((kind, name), one) for name, one in given.model_fields.items()]
        places += [
            ((ANYWHERE, name), one) for name, one in model.model_fields.items() if name != "fields"
        ]
        for place, one in places:
            pending, seen = models_in(one.annotation), set[type[BaseModel]]()
            while pending:
                found = pending.pop()
                if found not in seen:
                    seen.add(found)
                    members[found.__name__] = set(found.model_fields)
                    pending += [
                        inner
                        for each in found.model_fields.values()
                        for inner in models_in(each.annotation)
                    ]
            if seen:
                reached.setdefault(place, set()).update(each.__name__ for each in seen)
    return reached, members


# --- The orchard and its pack ---------------------------------------------------------------------


def concept(name: str, sort: str) -> ConceptDescriptor:
    return ConceptDescriptor.model_validate(
        {
            "kind": "concept",
            "id": f"groves:{name}",
            "version": 1,
            "label": name,
            "fields": {"sort": sort},
        }
    )


class Good:
    """A leaf whose harvests are the good ones: by the grades' mapping once an operator asserted
    it, else by the harvests' extension, else none are; and those of the first grade where the
    grades' column was no ``grade`` in its source."""

    @property
    def schema(self) -> Json:
        return {"type": "object", "properties": {"kind": {"const": "groves.good"}}}

    def compile(self, leaf: Any, release: Any, pack_version: str) -> list[Any]:
        grade = release.descriptors["harvests.grade"]
        entry = grade.curation.get("/fields/maps_to")
        extension = release.descriptors["harvests"].extensions.get("groves", {})
        if grade.fields.source is None or grade.fields.source.original_name != "grade":
            good = ["a"]
        elif entry is not None and entry.status == "asserted":
            good = sorted(grade.fields.maps_to.transform.value_map)
        elif "good" in extension:
            good = [extension["good"]]
        else:
            good = ["none"]
        where = {"kind": "value", "column": "harvests.grade", "values": good}
        return [
            ExistsLeaf.model_validate({"kind": "exists", "table": "harvests", "where": [where]})
        ]

    def summary(self, leaf: Any) -> list[Any]:
        return [text("Good harvests")]


ANY: Json = {"type": "object"}
GROVES = Pack(
    manifest=PackManifest(id="groves", version="1.0.0", results_version=1, requires_core=">=0.0.1"),
    extension_schemas=dict.fromkeys(KINDS, ANY),
    concepts=(
        concept("mark", "value"),
        concept("size", "value"),
        concept("row", "table"),
        concept("start", "time_origin"),
        concept("end", "endpoint"),
    ),
    leaf_kinds={"groves.good": Good()},
)
REGISTRY = PackRegistry([GROVES], core_version=aibi.__version__)
CHILD = """
import pickle, sys
from aibi.core.engine import duck
for line in iter(lambda: sys.stdin.buffer.read(8), b""):
    paths, limit, threads, most, queries = pickle.loads(
        sys.stdin.buffer.read(int.from_bytes(line, "big"))
    )
    statements = [duck.Statement(*each) for each in queries]
    try:
        found = duck.run(duck.Session(paths, limit, threads), statements)
        written = duck.answer(found, most, [each.values for each in statements])
    except Exception as error:
        written = duck.ERROR + type(error).__name__.encode()
    sys.stdout.buffer.write(len(written).to_bytes(8, "big") + written)
    sys.stdout.buffer.flush()
"""


class Kept(Workers):
    """Query workers whose runs share one child, as a server's do not: the same statements, run
    and read by the same functions, without a process started for each."""

    def __init__(self) -> None:
        super().__init__(QueryLimits())
        piped = subprocess.PIPE
        self.child = subprocess.Popen([sys.executable, "-c", CHILD], stdin=piped, stdout=piped)

    def _run(
        self, paths: Sequence[str], queries: Sequence[Query], deadline: float, caller: bool
    ) -> list[Rows]:
        given = [(query.sql, dict(query.parameters), query.values) for query in queries]
        limits = self.limits
        request = (tuple(paths), limits.query_memory // 2, 1, MAX_QUERY_ANSWER_BYTES, given)
        assert self.child.stdin is not None
        assert self.child.stdout is not None
        written = pickle.dumps(request)
        self.child.stdin.write(len(written).to_bytes(8, "big") + written)
        self.child.stdin.flush()
        size = int.from_bytes(self.child.stdout.read(8), "big")
        return self._read(memoryview(self.child.stdout.read(size)), queries, deadline)

    def stop(self) -> None:
        self.child.kill()
        self.child.communicate()


VARIETIES = ["apple"] * 7 + ["pear"] * 4 + ["plum"] * 2 + ["quince"]
BARKS = ["smooth"] * 10 + ["rough"] * 2 + ["'rough'"] * 2
"""Two are rough and two are of another value, until an apostrophe is what quotes a cell."""
GRADES = ["a"] * 5 + ["b"] * 4 + ["c"]
"""Ten trees have one harvest each: shown 5 and 4 of 10 would pin the 1."""


def files() -> dict[str, bytes]:
    trees = ["tree_id,variety,height,tags,months,seen,fell,bark"] + [
        f"tree{n},{v},{n},{('old;tall', 'old', 'new')[n % 3]},{n},{n % 2},{('yes', 'no')[n % 2]},"
        + BARKS[n - 1]
        for n, v in enumerate(VARIETIES, 1)
    ]
    crops = ["harvest_id,tree_id,by,season,first,grade,kg"] + [
        f"h{n},tree{n},tree{1 + n % 7},x1,true,{g},{n}" for n, g in enumerate(GRADES, 1)
    ]
    written = {
        "trees": trees,
        "harvests": crops,
        "twins": ["tree_id,twin_id,side"]
        + [f"tree{n},tree{15 - n},{'l' if n < 3 else 'r'}" for n in range(1, 15)],
        # A tree is written twice in each, so that the import infers no key of them.
        "audits": ["of,season", "tree1,x1"] + [f"tree{n},x1" for n in range(1, 10)],
        "plots": ["of,plot", "tree1,p1"] + [f"tree{n},p{n % 2}" for n in range(1, 13)],
        "plans": ["plot,season", "p0,x1", "p1,x1"],
    }
    return {f"{name}.csv": ("\n".join(rows) + "\n").encode() for name, rows in written.items()}


# --- Edits ----------------------------------------------------------------------------------------


def set_(descriptor: str, name: str, value: Any) -> Json:
    return {
        "op": "set",
        "descriptor": descriptor,
        "pointer": name if name[0] == "/" else f"/fields/{name}",
        "value": value,
    }


def cut(descriptor: str, name: str) -> Json:
    return {"op": "remove", "descriptor": descriptor, "pointer": f"/fields/{name}"}


def gone(descriptor: str) -> Json:
    return {"op": "remove_descriptor", "descriptor": descriptor}


def put(kind: str, identifier: str, **given: Any) -> Json:
    written = {"kind": kind, "id": identifier, "label": identifier, "fields": given}
    return {"op": "put", "descriptor": written}


def linked(**given: Any) -> Json:
    """The harvests' relationship to the trees, whose id its role keeps whatever it joins."""
    joined = {
        "child_table": "harvests",
        "child_columns": ["tree_id"],
        "parent_table": "trees",
        "parent_columns": ["tree_id"],
        "cardinality": "many-to-one",
        "role": "of",
    }
    return put("relationship", LINK, **{**joined, **given})


def covered(**given: Any) -> Json:
    return put("coverage", COVER, relationship=LINK, **given)


def rewrite(descriptor: str, **members: Any) -> Json:
    """A put of the whole descriptor as the draft has it, with members of it written otherwise:
    ``edited`` makes it one."""
    return {"op": "rewrite", "descriptor": descriptor, "members": members}


def body(draft: Sequence[Descriptor], descriptor: str) -> Json:
    """The descriptor as a put gives it."""
    [found] = [each for each in draft if each.id == descriptor]
    written = found.model_dump(mode="json")
    return {name: value for name, value in written.items() if name not in ("version", "curation")}


def edited(draft: Sequence[Descriptor], edits: Sequence[Json]) -> list[Json]:
    return [
        {"op": "put", "descriptor": {**body(draft, edit["descriptor"]), **edit["members"]}}
        if edit["op"] == "rewrite"
        else edit
        for edit in edits
    ]


def values(*listed: str, ordered: bool = False) -> Json:
    return {"values": [{"value": value} for value in listed], "ordered": ordered}


DISCLOSURE = "/fields/disclosure"
LINK, COVER = "rel:harvests.of", "cov:harvests.of"
MAPPED = {"concept": "groves:mark", "transform": {"value_map": {"a": "good"}}}
ENDED: Json = {
    "table": "trees",
    "time_column": "months",
    "status_column": "fell",
    "event_coding": {"event": ["yes"], "censored": ["no"]},
    "time_origin": "groves:start",
    "entry": "at_origin",
}
DIRECT = {"table": "audits", "parent_columns": {"of": "tree_id"}}
GROUPED = {
    "assignment": {
        "table": "plots",
        "parent_columns": {"of": "tree_id"},
        "group_column": "plot",
    },
    "groups": {"table": "plans", "group_column": "plot"},
}
KEYED = (set_("harvests", "primary_key", ["tree_id", "season"]),)
"""One harvest a tree and season: a filter that fixes the season bounds them to one."""
SEASONS = (
    set_("harvests.season", "datatype", "category"),
    set_("harvests.season", "permissible_values", values("x1", "x2")),
)
MARKED = put("column", "harvests.mark", datatype="category")
MARKED["descriptor"]["fields"]["derived"] = {
    "op": "value_map",
    "input": "grade",
    "map": {"a": "good", "b": "good", "c": "bad"},
}

BASE: list[Json] = [
    set_("dataset", "disclosure", {"min_cell_count": K}),
    set_("dataset", "packs", ["groves"]),
    *(
        set_(f"trees.{name}", "datatype", kind)
        for name, kind in (
            ("variety", "category"),
            ("height", "number"),
            ("fell", "category"),
            ("bark", "category"),
        )
    ),
    set_("trees.bark", "permissible_values", values("smooth", "rough")),
    set_("trees.variety", "permissible_values", values(*dict.fromkeys(VARIETIES))),
    set_("trees.fell", "permissible_values", values("yes", "no")),
    set_("trees.tags", "datatype", "list<category>"),
    set_("trees.tags", "list_syntax", {"format": "delimited", "delimiter": ";"}),
    set_("trees.months", "datatype", "time_offset"),
    set_("trees.months", "units", "mo"),
    set_("trees.seen", "datatype", "time_offset"),
    set_("trees.seen", "units", "mo"),
    set_("trees", "primary_key", ["tree_id"]),
    set_("trees", "role", "entity"),
    set_("harvests", "role", "event"),
    set_("harvests", "primary_key", ["harvest_id"]),
    set_("harvests.grade", "datatype", "category"),
    set_("harvests.grade", "permissible_values", values("a", "b", "c")),
    set_("harvests.first", "datatype", "boolean"),
    set_("harvests.kg", "datatype", "number"),
    set_("plans", "primary_key", ["plot"]),
    gone("rel:plots.plot"),
    *(set_(name, "role", "coverage") for name in ("audits", "plots", "plans")),
    linked(),
    covered(parents="all"),
    put("endpoint", "ep:felled", **ENDED),
]


@dataclass(frozen=True)
class Case:
    name: str
    of: frozenset[tuple[str, str]]
    """The fields it changes, by kind."""
    changed: frozenset[str]
    """The descriptors it changes otherwise than in words or in a setting."""
    edits: tuple[Json, ...]
    first: tuple[Json, ...] = ()
    """Edits of the release it starts from, besides the base's."""


def case(name: str, of: str, *edits: Json, first: Sequence[Json] = ()) -> Case:
    """``of`` is ``kind.field``, several apart by spaces."""
    sorted_: list[tuple[str, str]] = []
    for one in of.split():
        kind, member = one.split(".")
        sorted_.append((kind, member))
    settings = {("dataset", "disclosure"), ("table", "withhold_under_k"), ("column", "identifier")}
    changed = {
        edit["descriptor"]["id"] if edit["op"] == "put" else edit["descriptor"] for edit in edits
    }
    told = frozenset() if set(sorted_) <= settings else frozenset(changed)
    return Case(name, frozenset(sorted_), told, edits, tuple(first))


MARKS = {"op": "value_map", "input": "grade", "map": {"a": "good", "b": "bad", "c": "bad"}}
HALF = {"op": "arith", "operator": "*", "args": ["kg", 3]}
TWICE = {**HALF, "args": ["kg", 2]}
APPLES = {"kind": "value", "column": "trees.variety", "values": ["apple"]}
DECLARED = "column.permissible_values"
PARSED = {
    "format": "csv",
    "delimiter": ",",
    "quote": '"',
    "header_row": 0,
    "skip_rows": 0,
    "encoding": "utf-8",
}
QUOTED = {
    "kind": "file",
    "name": "trees",
    "original_name": "trees.csv",
    "parse": {**PARSED, "quote": "'"},
}
"""The source that the import wrote, but for the quote."""

CASES = [
    case(
        "a lower count",
        "dataset.disclosure",
        set_("dataset", "disclosure", {"min_cell_count": 2}),
    ),
    case("no count", "dataset.disclosure", cut("dataset", "disclosure")),
    case(
        "no row ids",
        "dataset.disclosure",
        set_("dataset", "disclosure", {"min_cell_count": K, "allow_row_ids": False}),
    ),
    case("no pack", "dataset.packs", cut("dataset", "packs")),
    case("a role", "table.role", set_("twins", "role", "coverage")),
    case("no role", "table.role", cut("harvests", "role")),
    case(
        "a key that is the parent's",
        "table.primary_key",
        set_("harvests", "primary_key", ["tree_id"]),
    ),
    case(
        "a key with a boolean",
        "table.primary_key",
        set_("harvests", "primary_key", ["tree_id", "first"]),
    ),
    case("a key with the season", "table.primary_key", *KEYED),
    case("no key", "table.primary_key", cut("harvests", "primary_key")),
    case("the unit's key", "table.primary_key", cut("trees", "primary_key")),
    case(
        "a table's concept",
        "table.maps_to",
        set_("trees", "maps_to", {"concept": "groves:row", "transform": None}),
    ),
    case("a table's origin", "table.time_origin", set_("trees", "time_origin", "groves:start")),
    case("withheld", "table.withhold_under_k", set_("harvests", "withhold_under_k", True)),
    case("the unit withheld", "table.withhold_under_k", set_("trees", "withhold_under_k", True)),
    case(
        "not a category",
        "column.datatype",
        set_("trees.fell", "datatype", "string"),
        first=[cut("trees.fell", "permissible_values")],
    ),
    case("not a number", "column.datatype", set_("trees.height", "datatype", "string")),
    case(
        "a key's season as text",
        "column.datatype",
        set_("harvests.season", "datatype", "string"),
        first=KEYED,
    ),
    case(
        "a key's boolean as text",
        "column.datatype",
        set_("harvests.first", "datatype", "string"),
        first=[set_("harvests", "primary_key", ["tree_id", "first"])],
    ),
    case("a quote", "table.source", set_("trees", "source", QUOTED)),
    case(
        "a column's name in its source",
        "column.source",
        set_("harvests.grade", "source", {"original_name": "mark"}),
    ),
    case("units", "column.units", set_("harvests.kg", "units", "kg")),
    case("other units", "column.units", set_("trees.months", "units", "d")),
    case("a range", "column.range", set_("trees.height", "range", {"min": 0, "max": 20})),
    case("a child's range", "column.range", set_("harvests.kg", "range", {"min": 0, "max": 10})),
    case("no declared values", DECLARED, cut("harvests.grade", "permissible_values")),
    case(
        "fewer declared values",
        DECLARED,
        set_("trees.variety", "permissible_values", values("apple", "plum")),
    ),
    case(
        "ordered values",
        DECLARED,
        set_("harvests.grade", "permissible_values", values("c", "b", "a", ordered=True)),
    ),
    case(
        "a missing code",
        "column.missing_codes",
        set_("trees.variety", "missing_codes", {"pear": "UNKNOWN"}),
        first=[set_("trees.variety", "permissible_values", values("apple", "plum", "quince"))],
    ),
    case(
        "a number's missing codes",
        "column.missing_codes",
        set_("trees.height", "missing_codes", {"1": "UNKNOWN", "2": "NOT_ASSESSED"}),
    ),
    case("an identifier", "column.identifier", set_("trees.variety", "identifier", True)),
    case(
        "a mark in a key",
        "column.identifier",
        set_("harvests.harvest_id", "identifier", True),
        first=[set_("harvests", "primary_key", ["harvest_id", "grade"])],
    ),
    case(
        "an identifier that a key makes one",
        "column.identifier",
        set_("trees.tree_id", "identifier", False),
    ),
    case("a mapping", "column.maps_to", set_("harvests.grade", "maps_to", MAPPED)),
    case(
        "another derivation",
        "column.derived",
        set_("harvests.mark", "derived", MARKS),
        first=[MARKED],
    ),
    case("a derived column", "column.derived", MARKED),
    case(
        "a derivation in a key",
        "column.derived",
        set_("harvests.half", "derived", TWICE),
        first=[
            put("column", "harvests.half", datatype="number", derived=HALF),
            set_("harvests", "primary_key", ["tree_id", "half"]),
        ],
    ),
    case(
        "a list's syntax",
        "column.list_syntax",
        set_("trees.tags", "list_syntax", {"format": "delimited", "delimiter": "d;"}),
    ),
    case("complete", "column.completeness", set_("harvests.grade", "completeness", "partial")),
    case(
        "an assumption",
        "column.assumed",
        set_("trees.variety", "assumed", {"value": "plum", "tokens": ["quince"]}),
        first=[set_("trees.variety", "permissible_values", values("apple", "pear", "plum"))],
    ),
    case("one to one", "relationship.cardinality", linked(cardinality="one-to-one")),
    case("another child column", "relationship.child_columns", linked(child_columns=["by"])),
    case(
        "another parent column",
        "relationship.parent_columns table.primary_key",
        set_("twins", "primary_key", ["twin_id"]),
        linked(parent_table="twins", parent_columns=["twin_id"]),
        first=[set_("twins", "primary_key", ["tree_id"]), linked(parent_table="twins")],
    ),
    case("another parent", "relationship.parent_table", linked(parent_table="twins")),
    # A child table and a role are in the id: another one is another relationship.
    case("a relationship", "relationship.child_table relationship.role", gone(COVER), gone(LINK)),
    case("undeclared coverage", "coverage.parents", covered()),
    case("direct coverage", "coverage.parents", covered(parents=DIRECT)),
    case("grouped coverage", "coverage.parents", covered(parents=GROUPED)),
    case("a coverage", "coverage.relationship", gone(COVER)),
    case(
        "a record filter",
        "coverage.record_filter",
        covered(parents="all", record_filter={"season": ["x1"]}),
        first=[*KEYED, *SEASONS],
    ),
    case("a parent scope", "coverage.parent_scope", covered(parents="all", parent_scope=APPLES)),
    case("an endpoint", "endpoint.table", gone("ep:felled")),
    *(
        case(
            f"an endpoint's {name}",
            f"endpoint.{name}",
            put("endpoint", "ep:felled", **{**ENDED, name: value}),
        )
        for name, value in (
            ("time_column", "seen"),
            ("status_column", "variety"),
            ("event_coding", {"event": ["no"], "censored": ["yes"]}),
            ("entry", {"column": "seen"}),
            ("maps_to", {"concept": "groves:end", "transform": None}),
        )
    ),
    case(
        "an endpoint's origin",
        "endpoint.time_origin",
        put("endpoint", "ep:felled", **{k: v for k, v in ENDED.items() if k != "time_origin"}),
    ),
    case("an extension", "any.extensions", set_("harvests", "/extensions/groves/good", "b")),
]
"""Each field that is no word, changed by one case at least from the base orchard."""

WORDS = {
    ("dataset", "name"): "Orchard",
    ("dataset", "description"): "Trees and harvests",
    ("dataset", "domain_tags"): ["trees"],
    ("dataset", "citation"): ["A book"],
    ("dataset", "references"): ["A page"],
    ("dataset", "source"): {"kind": "files", "location": "elsewhere", "commit": "c0"},
    ("dataset", "license"): "CC0",
    ("dataset", "data_use"): [
        {"system": "DUO", "code": "DUO:0000004", "label": "x", "relation": "exact"}
    ],
    ("table", "grain"): "One of them",
    ("column", "concepts"): [{"system": "s", "code": "c", "label": "x", "relation": "exact"}],
    (ANYWHERE, "label"): "Another label",
    (ANYWHERE, "definition"): "Another definition",
    (ANYWHERE, "provenance"): {
        "source": "A page",
        "pipeline": {"name": "p", "version": "1"},
        "citation": ["A book"],
    },
}
"""The members that say nothing of what is counted, each with a value a session gives it."""

APART = {
    ("column", "absent"): "counted: a pack's importer's alone, in a table that the core rebuilds",
    (ANYWHERE, "id"): "what a descriptor is told by",
    (ANYWHERE, "kind"): "in the id",
    (ANYWHERE, "version"): "follows from the rest",
    (ANYWHERE, "curation"): "words, but the status of a mapping: a test of its own",
}
"""The members that no session can write, each held to be so by trying
(``test_disclosure_writes.py``); the function alone is asked of those that a release can hold."""


MAPPING = {"ConceptMapping", "UnitTransform", "ValueMapTransform"}
CLAUSES = {
    *(
        "AllClause",
        "AnyClause",
        "CohortLeaf",
        "CoveredLeaf",
        "ExistsLeaf",
        "IdsLeaf",
        "KnownClause",
    ),
    *("NotClause", "PackLeaf", "Range", "SomeAtLeast", "Step", "UnitKey", "UnknownClause"),
    "ValueLeaf",
}
REACHED = {
    (ANYWHERE, "curation"): {"CurationStatus"},
    (ANYWHERE, "provenance"): {"Pipeline", "Provenance"},
    ("dataset", "data_use"): {"OntologyRef"},
    ("dataset", "disclosure"): {"Disclosure"},
    ("dataset", "source"): {"DatasetSource"},
    ("table", "maps_to"): MAPPING,
    ("table", "source"): {"ParseSettings", "TableSource"},
    ("column", "assumed"): {"Assumed"},
    ("column", "concepts"): {"OntologyRef"},
    ("column", "derived"): {"Arith", "DateDiff", "UnitConvert", "ValueMap"},
    ("column", "list_syntax"): {"ListSyntax"},
    ("column", "maps_to"): MAPPING,
    ("column", "permissible_values"): {"OntologyRef", "PermissibleValue", "PermissibleValues"},
    ("column", "range"): {"DeclaredRange"},
    ("column", "source"): {"ColumnSource"},
    ("coverage", "parents"): {"Assignment", "DirectCoverage", "GroupedCoverage", "Groups"},
    ("coverage", "parent_scope"): CLAUSES,
    ("endpoint", "entry"): {"EntryColumn"},
    ("endpoint", "event_coding"): {"EventCoding"},
    ("endpoint", "maps_to"): MAPPING,
}
"""The models inside each member, at any depth."""
SETTINGS_WITHIN = {"Disclosure": "allow_row_ids min_cell_count"}
"""Each has a member of its own in ``DisclosureChange``."""
WORDS_WITHIN = {
    "CurationStatus": "at by evidence inferred status",
    "DatasetSource": "commit kind location",
    "OntologyRef": "code label relation system",
    "Pipeline": "name version",
    "Provenance": "citation pipeline source",
}
"""What a member that says nothing of what is counted holds: words too, but a mapping's status."""
COUNTED_WITHIN = {
    "AllClause": "all",
    "AnyClause": "any",
    "Arith": "args op operator",
    "Assignment": "group_column parent_columns table",
    "Assumed": "tokens value",
    "CohortLeaf": "cohort kind",
    "ColumnSource": "metadata original_name",
    "ConceptMapping": "concept transform",
    "CoveredLeaf": "kind lift scope table via",
    "DateDiff": "from_ op to units",
    "DeclaredRange": "max min",
    "DirectCoverage": "parent_columns scope_columns table",
    "EntryColumn": "column",
    "EventCoding": "censored event",
    "ExistsLeaf": "exclude_self kind lift min_count quantifier table via where",
    "GroupedCoverage": "assignment groups",
    "Groups": "covers_all_column group_column scope_columns table",
    "IdsLeaf": "ids kind",
    "KnownClause": "known",
    "ListSyntax": "delimiter format",
    "NotClause": "not_",
    "PackLeaf": "kind",
    "ParseSettings": "delimiter encoding format header_row quote skip_rows",
    "PermissibleValue": "concepts label value",
    "PermissibleValues": "ordered values",
    "Range": "gt gte lt lte",
    "SomeAtLeast": "some",
    "Step": "dir rel",
    "TableSource": "kind name original_name parse",
    "UnitConvert": "input op units",
    "UnitKey": "dataset key",
    "UnitTransform": "unit_from unit_to",
    "UnknownClause": "unknown",
    "ValueLeaf": "column kind lift match negate op quantifier range units value values via",
    "ValueMap": "input map op",
    "ValueMapTransform": "value_map",
}
"""What a member that is counted holds: it is compared whole, so each is told with it."""


def worded() -> Case:
    """Every word of every kind, changed at once, and the entries confirmed: what shows nothing
    together shows nothing alone."""
    subject = {
        "dataset": ["dataset"],
        "table": ["trees", "harvests"],
        "column": ["trees.variety", "harvests.grade", "harvests.kg"],
    }
    everything = [*subject["dataset"], *subject["table"], *subject["column"], LINK, COVER]
    everything.append("ep:felled")
    # A put is of the descriptor as the draft had it before the change, so the puts come first.
    provenance = WORDS[ANYWHERE, "provenance"]
    edits = [rewrite(one, provenance=provenance) for one in everything]
    edits += [
        set_(one, f"/{name}" if kind == ANYWHERE else name, value)
        for (kind, name), value in WORDS.items()
        if name != "provenance"
        for one in (everything if kind == ANYWHERE else subject[kind])
    ]
    # But not a table's source: the queue has the numbers in it, until it is asserted.
    rest = {"pointers": ["/fields/role", "/fields/primary_key"]}
    edits += [
        {"op": "confirm", "descriptor": one, **(rest if one in subject["table"] else {})}
        for one in (*everything, "trees.tree_id")
    ]
    return Case("words", frozenset(WORDS), frozenset(), tuple(edits))


EVERY = [*CASES, worded()]


# --- What is served -------------------------------------------------------------------------------


def view(analysis: str, *cohorts: str, unit: str = "trees", **params: Any) -> tuple[str, Json]:
    return unit, {"analysis": analysis, "cohorts": list(cohorts), "params": params}


def dist(column: str, unit: str = "trees", **form: Any) -> tuple[str, Json]:
    columns = [{"column": column, **form}]
    return view("summary.distribution", "every", unit=unit, columns=columns)


def graded(*grades: str) -> Json:
    return {
        "kind": "exists",
        "table": "harvests",
        "where": [{"kind": "value", "column": "harvests.grade", "values": list(grades)}],
    }


MEMBERSHIPS = "the grades of the trees' harvests"
VARIETY = {name: {**APPLES, "values": [name]} for name in dict.fromkeys(VARIETIES)}
COHORTS: Json = {
    "every": {"all": []},
    "apple": {"all": [VARIETY["apple"]]},
    "others": {"all": [{**VARIETY["apple"], "negate": True}]},
}
RUNS: dict[str, tuple[str, Json]] = {
    MEMBERSHIPS: dist("harvests.grade", each="category"),
    "the marks of the trees' harvests": dist("harvests.mark", each="category"),
    "varieties": dist("trees.variety"),
    "barks": dist("trees.bark"),
    "heights": dist("trees.height"),
    "heights in bins": dist("trees.height", bins=[0, 5, 10, 20]),
    "months": dist("trees.months"),
    "tags": dist("trees.tags"),
    "felled": dist("trees.fell"),
    "harvests of a tree": dist("harvests.harvest_id", aggregate="count", bins=[0, 1, 2]),
    "the heaviest harvest": dist("harvests.kg", aggregate="max", bins=[0, 5, 10]),
    "some grade": dist("harvests.grade", aggregate="some", values=["a"]),
    "grades of harvests": dist("harvests.grade", "harvests"),
    "marks of harvests": dist("harvests.mark", "harvests"),
    "weights": dist("harvests.kg", "harvests"),
    "seasons": dist("harvests.season", "harvests"),
    "varieties of harvests": dist("trees.variety", "harvests"),
    "existence": view(
        "compare.existence", "apple", "others", predicates=[graded("a"), graded("a", "b")]
    ),
    "columns": view("compare.columns", "apple", "others", columns=[{"column": "trees.fell"}]),
    "heights compared": view(
        "compare.columns", "apple", "others", columns=[{"column": "trees.height"}]
    ),
    "members": view("summary.members", "every"),
    "survival": view("survival.km", "apple", "others", endpoint="ep:felled"),
    "hazards": view("survival.cox", "apple", "others", endpoint="ep:felled"),
}
COUNTS: dict[str, tuple[str, list[Json]]] = {
    **{name: ("trees", [found]) for name, found in VARIETY.items()},
    **{f"graded {grade}": ("trees", [graded(grade)]) for grade in "abc"},
    "harvested": ("trees", [{"kind": "exists", "table": "harvests"}]),
    "never harvested": ("trees", [{"not": {"kind": "exists", "table": "harvests"}}]),
    "covered": ("trees", [{"kind": "covered", "table": "harvests"}]),
    "tagged": ("trees", [{"kind": "value", "column": "trees.tags", "values": ["old"]}]),
    "tall": ("trees", [{"kind": "value", "column": "trees.height", "range": {"gte": 13}}]),
    "good": ("trees", [{"kind": "groves.good"}]),
    "harvests of plums": ("harvests", [VARIETY["plum"]]),
    "all twins": ("twins", []),
    "twins on the left with a harvest": (
        "twins",
        [
            {"kind": "value", "column": "twins.side", "values": ["l"]},
            {"kind": "exists", "table": "harvests"},
        ],
    ),
}

ALONE = {
    MEMBERSHIPS,
    "the marks of the trees' harvests",
    "marks of harvests",
    "heights",
    "months",
    "weights",
    "members",
    "survival",
    "hazards",
    "good",
}
"""The questions that the base refuses, or that many cases do: each is asked by itself."""

Facts = dict[tuple[str, ...], Any]
_NAMING = ("id", "analysis", "column", "cohort", "table", "state", "subject")
_EDGES = ("lower", "upper", "lo", "hi", "from", "to")
_NEITHER = frozenset({"release", "label", "version", "position", "min_cell_count"})
"""Numbers that say which release answered, and the setting itself."""


def facts(found: Any, at: tuple[str, ...] = ()) -> Facts:
    """Each number of an answer at its place, ``None`` where it is suppressed, and each item of a
    list by what it is about where it says so, so that one that is pooled, merged or left out is
    another place. A note is a fact by being there."""
    told: Facts = {}
    if isinstance(found, dict):
        for name, value in cast(Json, found).items():
            if name not in _NEITHER:
                told |= facts(value, (*at, name))
    elif isinstance(found, list):
        for number, item in enumerate(cast(list[Any], found)):
            told |= facts(item, (*at, about(item, number)))
            if at[-1:] == ("notes",):
                told[(*at, about(item, number), "there")] = 1
    elif found is None or (isinstance(found, int | float) and not isinstance(found, bool)):
        told[at] = found
    return told


def about(item: Any, number: int) -> str:
    if isinstance(item, dict):
        given = cast(Json, item)
        named = {one: given[one] for one in ("kind", *_NAMING, "value", "values") if one in given}
        edges = {one: given[one] for one in _EDGES if one in given}
        if set(named) - {"kind"} or edges:
            return json.dumps([named, edges], sort_keys=True)
    return str(number)


@dataclass
class Answers:
    facts: Facts = field(default_factory=dict[tuple[str, ...], Any])
    refused: dict[str, str] = field(default_factory=dict[str, str])


def memberships_refused(store: Store, dataset: str, workers: Workers, floor: int | None) -> bool:
    """Whether the memberships are withheld under a floor of the server's, asked by themselves."""
    catalog = Catalog(store, workers=workers, registry=REGISTRY, floor=floor)
    view = RUNS[MEMBERSHIPS][1]
    document = {"aibi": "1", "dataset": dataset, "unit": "trees", "views": [view]}
    document["cohorts"] = {name: COHORTS[name] for name in view["cohorts"]}
    answer = call(catalog, BY_NAME["run_analysis"], json.dumps({"document": document}).encode())
    if isinstance(answer, list):
        assert [str(refusal.code) for refusal in answer] == ["WITHHELD_UNDER_K"]
        return True
    return False


def asked(store: Store, dataset: str, workers: Workers) -> Answers:
    """Every question's answer. Those of one unit are asked in one document, and each by itself
    where that is refused, since a refusal is of the whole document."""
    catalog = Catalog(store, workers=workers, registry=REGISTRY)
    found = Answers()

    def ask(tool: str, names: Sequence[str], body: Json) -> Any:
        """The answer; a refusal is kept where ``names`` is one question."""
        answer = call(catalog, BY_NAME[tool], json.dumps(body).encode())
        if not isinstance(answer, list):
            return json.loads(answer.model_dump_json())
        if len(names) == 1:
            found.refused[names[0]] = str(answer[0].code)
        return None

    def keep(tool: str, name: str, part: Any) -> None:
        found.facts |= facts(json.loads(mask(json.dumps(part), dataset)), (tool, name))

    def run(names: Sequence[str]) -> bool:
        views = [RUNS[name][1] for name in names]
        cohorts = {name: COHORTS[name] for view in views for name in view["cohorts"]}
        document = {**base(names, RUNS), "cohorts": cohorts, "views": views}
        read = ask("run_analysis", names, {"document": document})
        for name, part in zip(names, read["results"] if read else [], strict=False):
            keep("run_analysis", name, part)
        return read is not None

    def count(names: Sequence[str]) -> bool:
        cohorts = {f"c{n}": {"all": COUNTS[name][1]} for n, name in enumerate(names)}
        document = {**base(names, COUNTS), "cohorts": cohorts}
        read = ask("count_cohort", names, {"document": document})
        for name, part in zip(names, read["counts"] if read else [], strict=False):
            keep("count_cohort", name, part["count"])
            keep("explain", name, ask("explain", [name], {"id": part["count"]["id"]}))
        return read is not None

    def base(names: Sequence[str], questions: Mapping[str, tuple[str, Any]]) -> Json:
        packs = {"packs": {"groves": ">=1"}} if "good" in names else {}
        return {"aibi": "1", "dataset": dataset, "unit": questions[names[0]][0], **packs}

    for questions, answered in ((RUNS, run), (COUNTS, count)):
        together: dict[str, list[str]] = {}
        for name, (unit, _) in questions.items():
            together.setdefault(name if name in ALONE else unit, []).append(name)
        for names in together.values():
            if not answered(names) and len(names) > 1:
                for name in names:
                    answered([name])
    for name, served in surfaces(store, REGISTRY, dataset, None).items():
        if not name.endswith("_page"):
            found.facts |= facts(json.loads(served), ("surface", name))
    return found


def shown(before: Answers, after: Answers) -> list[tuple[str, ...]]:
    """What ``after`` serves that ``before`` hid."""
    return sorted(
        at
        for at, value in after.facts.items()
        if value is not None and before.facts.get(at) is None
    )


# --- The walk -------------------------------------------------------------------------------------


@dataclass
class Pair:
    case: Case
    descriptors: tuple[tuple[Descriptor, ...], tuple[Descriptor, ...]]
    answers: tuple[Answers, Answers]


def curated(store: Store, dataset: str, edits: Sequence[Json]) -> tuple[Descriptor, ...]:
    """A session's edits, in changes of one each and published: what the release then holds."""
    opened = sessions.open_session(store, dataset, ADA)
    given_ = edited(store.descriptors(opened.draft), edits)
    request = ChangeRequest.model_validate({"edits": given_})
    given = (store, dataset, opened.handle)
    draft = sessions.change(*given, opened.draft, request, ADA, registry=REGISTRY)
    sessions.publish(*given, draft, ADA, registry=REGISTRY)
    return tuple(store.descriptors(draft))


@pytest.fixture(scope="module")
def pairs(tmp_path_factory: pytest.TempPathFactory) -> Iterator[list[Pair]]:
    """Each case's two releases, each as the tools serve it."""
    root = tmp_path_factory.mktemp("fields")
    (root / "imports").mkdir()
    store = Store(root / "data", clock=ticking_clock())
    world = World(root, store)
    workers = Kept()
    asked_of: dict[str, Answers] = {}
    found: list[Pair] = []
    try:
        for number, case in enumerate(EVERY):
            dataset = f"orchard{number:03d}"
            world.publish(dataset, files())
            one = curated(store, dataset, [*BASE, *case.first])
            key = json.dumps(case.first)
            if key not in asked_of:
                asked_of[key] = asked(store, dataset, workers)
            other = curated(store, dataset, case.edits)
            found.append(Pair(case, (one, other), (asked_of[key], asked(store, dataset, workers))))
        yield found
    finally:
        workers.stop()
        store.close()


def test_every_field_of_the_models_is_sorted() -> None:
    """A field that a model gains is changed by a case, or said here to be a word."""
    changed = {one for each in CASES for one in each.of}
    assert changed.isdisjoint(WORDS)
    assert (changed | WORDS.keys()).isdisjoint(APART)
    assert changed | WORDS.keys() | APART.keys() == fields_of_the_models()


def test_every_member_within_a_field_is_sorted() -> None:
    """So is one that a model inside a field gains, at any depth, and a model that a field gains."""
    reached, members = nested_in_the_models()
    assert reached == REACHED
    sorts = SETTINGS_WITHIN, WORDS_WITHIN, COUNTED_WITHIN
    assert sum(map(len, sorts)) == len(members)
    assert {name: set(held.split()) for sort in sorts for name, held in sort.items()} == members
    # What only words or settings reach is no counted member's, and the other way about.
    silent = {*WORDS, *((kind, name) for kind, name in APART if name != "absent")}
    silent |= {("dataset", "disclosure")}
    within = {place: names for place, names in reached.items() if place in silent}
    assert set().union(*within.values()) == {*SETTINGS_WITHIN, *WORDS_WITHIN}
    told = set().union(*(names for place, names in reached.items() if place not in silent))
    assert told - {"OntologyRef"} == {*COUNTED_WITHIN}, "a declared value's concepts are both"


LATER = "a_later_field"


@pytest.mark.parametrize("kind", KINDS)
def test_a_member_that_a_later_version_adds_is_told(pairs: list[Pair], kind: str) -> None:
    """A field, a member of the envelope, and one of the dataset's settings beside the two that
    are written out: no model has them yet, so what the function reads of a descriptor is asked."""
    counted = changes._counted  # pyright: ignore[reportPrivateUsage]
    [base] = [pair.descriptors[0] for pair in pairs if pair.case.name == "words"]
    written = next(each for each in base if each.kind == kind).model_dump(mode="json")
    fields = written["fields"]
    later = [{**written, LATER: 1}, {**written, "fields": {**fields, LATER: 1}}]
    if kind == "dataset":
        settings = {"min_cell_count": K, "allow_row_ids": False}
        for given, told in ((settings, False), ({**settings, LATER: 1}, True), ({LATER: 1}, True)):
            other = {**written, "fields": {**fields, "disclosure": given}}
            assert (counted(json.dumps(other)) != counted(json.dumps(written))) == told, given
        plain = {**written, "fields": {**fields, "disclosure": "strict"}}
        assert counted(json.dumps(plain)) != counted(json.dumps(written))
        bare = {**written, "fields": {k: v for k, v in fields.items() if k != "disclosure"}}
        assert counted(json.dumps(bare)) == counted(json.dumps(written)), "no setting is k's own"
    if kind != "dataset":
        for given in ("strict", {"min_cell_count": K}):
            later.append({**written, "fields": {**fields, "disclosure": given}})
    for other in later:
        assert counted(json.dumps(other)) != counted(json.dumps(written))


NEVER_SHOWS = {
    ("table", "maps_to"),
    ("table", "time_origin"),
    ("column", "units"),
    ("column", "completeness"),
    *(("endpoint", name) for name in models.EndpointFields.model_fields),
}
"""The fields whose cases showed nothing that was hidden: they are named all the same, since no rule
says that they never can (an endpoint is read by the survival analyses, which a count withholds)."""


def ways(pair: Pair) -> Iterator[tuple[DisclosureChange, Answers, Answers]]:
    """Each change of a case, from one release to the other and back."""
    one, other = pair.descriptors
    was, now = pair.answers
    yield disclosure_between(one, other), was, now
    yield disclosure_between(other, one), now, was


def test_nothing_at_all_is_served_otherwise_where_words_alone_changed(pairs: list[Pair]) -> None:
    """Not only nothing that was hidden: every number and every refusal is the same."""
    [pair] = [pair for pair in pairs if pair.case.name == "words"]
    before, after = pair.answers
    assert before.facts == after.facts
    assert before.refused == after.refused
    assert len(before.facts) > 1500
    assert before.refused


def named(found: DisclosureChange) -> set[str]:
    k, rows = found.min_cell_count, found.allow_row_ids
    settings = {"dataset"} if k.before != k.after or rows.before != rows.after else set[str]()
    sides = found.withheld, found.identifiers, found.memberships, found.read_out
    return settings | {*found.counting} | {one for side in sides for one in (*side.on, *side.off)}


def test_what_was_hidden_and_is_shown_is_never_without_a_word_of_it(pairs: list[Pair]) -> None:
    showed: set[tuple[str, str]] = set()
    for pair in pairs:
        edited = {
            edit["descriptor"]["id"] if edit["op"] == "put" else edit["descriptor"]
            for edit in pair.case.edits
        }
        for found, before, after in ways(pair):
            seen = shown(before, after)
            if seen:
                if pair.case.name == "a mark in a key":
                    # The column was an identifier already (§5.4): what it brings back is named.
                    edited = {"harvests.grade"}
                    assert found.read_out.on == ["harvests.grade"], seen[:3]
                assert edited <= named(found), (pair.case.name, seen[:3])
                showed |= pair.case.of
    # So that the assertion above was met by something: each field but these brought something back.
    assert {one for each in CASES for one in each.of} - showed == NEVER_SHOWS


def test_the_descriptors_counted_otherwise_are_those_changed_in_more_than_words(
    pairs: list[Pair],
) -> None:
    for pair in pairs:
        for found, _, _ in ways(pair):
            assert set(found.counting) == pair.case.changed, pair.case.name


def test_the_memberships_named_are_those_that_the_analyses_withhold_and_serve(
    pairs: list[Pair],
) -> None:
    met: set[tuple[bool, bool]] = set()
    for pair in pairs:
        for found, before, after in ways(pair):
            refused = [each.refused.get(MEMBERSHIPS) for each in (before, after)]
            if None in (found.min_cell_count.before, found.min_cell_count.after):
                continue
            if not set(refused) <= {None, "WITHHELD_UNDER_K"}:
                # The trees are no unit, or no path leads to their harvests.
                assert LINK in found.counting or named(found) & {"trees", "harvests"}
                continue
            was, now = (one is not None for one in refused)
            met.add((was, now))
            moved = (now and not was, was and not now)
            sides = found.memberships
            if pair.case.name == "a mark in a key":
                # The step is open on both sides: it is the column that is read, or is not (D485).
                assert LINK not in {*sides.on, *sides.off}
                grades = "harvests.grade"
                assert (grades in found.read_out.off, grades in found.read_out.on) == moved
                assert True in moved
                continue
            assert (LINK in sides.on, LINK in sides.off) == moved, pair.case.name
    assert met >= {(False, False), (True, False), (False, True)}


def test_memberships_are_told_of_a_dataset_that_declares_no_count(tmp_path: Path) -> None:
    """A floor of the server's withholds them all the same, and no draft says what it is."""
    (tmp_path / "imports").mkdir()
    store = Store(tmp_path / "data", clock=ticking_clock())
    workers = Kept()
    try:
        World(tmp_path, store).publish("orchard", files())
        bare = [edit for edit in BASE if edit["op"] == "put" or edit.get("pointer") != DISCLOSURE]
        assert len(bare) == len(BASE) - 1
        sides = [curated(store, "orchard", bare)]
        refused = [[memberships_refused(store, "orchard", workers, k) for k in (None, 2, 3)]]
        for cardinality in ("one-to-one", "many-to-one"):
            edits = [linked(cardinality=cardinality)]
            sides.append(curated(store, "orchard", edits))
            refused.append(
                [memberships_refused(store, "orchard", workers, k) for k in (None, 2, 3)]
            )
    finally:
        workers.stop()
        store.close()
    served, withheld = [False] * 3, [False, True, True]
    assert refused == [served, withheld, served]
    on, off = (disclosure_between(*side).memberships for side in (sides[:2], sides[1:]))
    assert ((on.on, on.off), (off.on, off.off)) == (([LINK], []), ([], [LINK]))


def test_the_columns_of_a_coverage_are_identifiers_while_it_names_them(pairs: list[Pair]) -> None:
    """Of its table alone: the parent's key and the child's columns are identifiers besides."""
    for name, columns in (
        ("direct coverage", ["audits.of"]),
        ("grouped coverage", ["plots.of"]),
    ):
        [pair] = [pair for pair in pairs if pair.case.name == name]
        given, taken = (found.identifiers for found, _, _ in ways(pair))
        assert (given.on, given.off, taken.on, taken.off) == (columns, [], [], columns)


def rewritten(descriptors: Sequence[Descriptor], identifier: str, **given: Any) -> list[Descriptor]:
    """The descriptors with members of one written as an importer writes them."""
    adapter: TypeAdapter[Descriptor] = TypeAdapter(Descriptor)
    found: list[Descriptor] = []
    for descriptor in descriptors:
        if descriptor.id == identifier:
            written = descriptor.model_dump(mode="json")
            for pointer, value in given.items():
                if pointer in ("provenance", "curation"):
                    written[pointer] = {**written.get(pointer, {}), **value}
                else:
                    written["fields"][pointer] = value
                    written["curation"][f"/fields/{pointer}"] = IMPORTED
            descriptor = adapter.validate_json(json.dumps(written))
        found.append(descriptor)
    return found


IMPORTED = {"status": "imported", "by": "importer:files@1", "at": "2026-01-01T00:00:00Z"}
SOURCE = {"kind": "files", "location": "elsewhere"}
ORIGIN = {"original_name": "x"}


def test_what_an_importer_writes_is_sorted_as_what_a_session_does(pairs: list[Pair]) -> None:
    by_name = {pair.case.name: pair for pair in pairs}
    base = by_name["words"].descriptors[0]
    entry = {"/fields/datatype": {**IMPORTED, "by": "importer:another@1"}}
    for identifier, given, told in (
        ("dataset", {"source": SOURCE}, False),
        ("trees", {"source": {"kind": "file", "name": "x", **ORIGIN}}, True),
        ("trees.variety", {"source": ORIGIN}, True),
        ("trees.variety", {"provenance": {"source": "x"}}, False),
        ("trees.variety", {"curation": entry}, False),
        ("harvests.grade", {"absent": ["z"]}, True),
    ):
        other = rewritten(base, identifier, **given)
        assert other != list(base)
        for one, two in ((base, other), (other, base)):
            assert disclosure_between(one, two).counting == ([identifier] if told else [])


def test_a_mapping_s_status_is_told_and_no_other_s(pairs: list[Pair]) -> None:
    """A mapping counts once an operator asserts it (§5.7), so the pack's leaf reads it then."""
    [mapped] = [pair.descriptors[1] for pair in pairs if pair.case.name == "a mapping"]
    proposed = {"status": "proposed", "by": "agent:a", "at": IMPORTED["at"]}
    for pointer, told in (("/fields/maps_to", True), ("/fields/permissible_values", False)):
        other = rewritten(mapped, "harvests.grade", curation={pointer: proposed})
        found = disclosure_between(other, mapped)
        assert found.counting == (["harvests.grade"] if told else [])
    another = {**proposed, "status": "asserted", "by": "operator:another"}
    given = rewritten(mapped, "harvests.grade", curation={"/fields/maps_to": another})
    assert given != list(mapped)
    assert disclosure_between(given, mapped).counting == [], "asserted by whom is not told"


def test_a_field_that_a_session_changes_with_others_is_told_by_itself(pairs: list[Pair]) -> None:
    """An endpoint's table, and a mapping whose status stays. A relationship's child and role and a
    coverage's relationship are in the descriptor's id, so a change of them is another one."""
    base = next(pair.descriptors[0] for pair in pairs if pair.case.name == "words")
    mappings = [{**MAPPED, "transform": {"value_map": {one: "good"}}} for one in ("a", "b")]
    of_no_values = [{"concept": f"groves:{one}"} for one in ("start", "end")]
    for identifier, name, one, two in (
        ("ep:felled", "table", "trees", "harvests"),
        ("ep:felled", "maps_to", *of_no_values),
        ("trees", "maps_to", *of_no_values),
        ("harvests.grade", "maps_to", *mappings),
    ):
        given, other = (rewritten(base, identifier, **{name: value}) for value in (one, two))
        assert disclosure_between(given, other).counting == [identifier], (identifier, name)
    for identifier, name, value in (
        (LINK, "child_table", "twins"),
        (LINK, "role", "another"),
        (COVER, "relationship", "rel:twins.of"),
    ):
        with pytest.raises(ValidationError):
            rewritten(base, identifier, **{name: value})


def test_values_that_python_calls_equal_are_told_apart(pairs: list[Pair]) -> None:
    [pair] = [pair for pair in pairs if pair.case.name == "words"]
    base = pair.descriptors[0]
    [one, two] = [
        rewritten(base, "ep:felled", event_coding={"event": [event], "censored": ["no"]})
        for event in (1, True)
    ]
    assert disclosure_between(one, two).counting == ["ep:felled"]
