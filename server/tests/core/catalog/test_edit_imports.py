"""What the browser says that a re-import does to a field that was confirmed or removed (D481), to
a label or a definition that was typed (D483), or to a key that was chosen (D489), held to real
re-imports.

``web/tests/fixtures/import-words.json`` has, for each kind of descriptor whose fields the page
edits and each field of it, which sentences the page shows of a confirmation, of a removal and of a
text that is typed:
where an import gave the field a value (``imported``) and where none did (``own``). The page's own
test (``edit-writes.test.ts``) holds the page to it. Here each field is imported, set where no
import gave it, confirmed or removed in a session, and published; then the dataset is imported
again from a source that gives the same value, another or none, and what stands afterwards is held
to ``AFTER``, which is written by hand from the sentences and from nothing that the server's code
says. "The same" is what the last import gave, whatever stands there now: a
field for which an operator stated another value than the import's is held besides, against a
source that gives the import's, the operator's, a third or none (``STATED_OVER``). Every field of
the three models is in the file, so one that is added to a model fails until somebody has said
what becomes of it. A relationship, a coverage and an endpoint are held by
``test_statement_imports.py`` (D486).

Where a re-import asks for what is set (D482), nothing may have been published, and what is asked
for is kept, or given up: what then stands is the source's, or nothing, at the fields that were
given up and at no other. ``ASKED`` says at which sentence that may be, and ``HOLDS`` where it must,
once the source gives something else.
"""

import json
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal, cast

import pytest
from pydantic import TypeAdapter
from tests.core.catalog.test_edit_words import OF_REMOVALS, OF_STATEMENTS, WORDS
from tests.core.catalog.test_removable_fields import LISTED
from tests.core.catalog.world import ADA, World
from tests.core.importers.asking import answering, ends, keeping, naming

import aibi
from aibi.core.importers.confine import Confinement
from aibi.core.importers.errors import ImportRefused
from aibi.core.importers.files import FileImporter
from aibi.core.importers.run import reimport_dataset
from aibi.core.schema.curation import ChangeRequest
from aibi.core.schema.descriptors import (
    ColumnFields,
    ConceptDescriptor,
    DatasetFields,
    Descriptor,
    TableFields,
)
from aibi.core.schema.limits import ImportLimits
from aibi.core.schema.operator import GivesUp
from aibi.core.schema.output import DataSegment
from aibi.core.schema.pack_api import ImportOptions, Pack, PackManifest, PackRegistry
from aibi.core.schema.refusals import RefusalCode
from aibi.core.store import sessions

Json = dict[str, Any]
MISSING: Any = object()
Gives = Literal["the same", "another", "none"]
Stands = Literal["the confirmed value", "the source's value", "nothing"]
ASKED = ("import-holds", "import-keeps", "import-follows")
"""The sentences that say that a re-import may ask: of what an import gave, and of what none did."""
HOLDS = "import-holds"

FIXTURE = Path(__file__).resolve().parents[4] / "web" / "tests" / "fixtures" / "import-words.json"
SAID: Mapping[str, Mapping[str, Mapping[str, Mapping[str, list[str]]]]] = json.loads(
    FIXTURE.read_text(encoding="utf-8")
)
MODELS = {"dataset": DatasetFields, "table": TableFields, "column": ColumnFields}

AFTER: Mapping[str, Mapping[Gives, Stands]] = {
    # "A re-import keeps this value and its confirmation as long as its source gives here what the
    # last import gave. If it gives another value, that may replace this one; if it gives none, this
    # one may be removed. The confirmation then goes too, and what the re-import makes is published
    # at once."
    "import-replaces": {
        "the same": "the confirmed value",
        "another": "the source's value",
        "none": "nothing",
    },
    # "A re-import keeps this value and its confirmation unless its source gives another one here
    # than the last import gave. That one replaces it, confirmed by nobody, and is published at
    # once."
    "import-yields": {
        "the same": "the confirmed value",
        "another": "the source's value",
        "none": "the confirmed value",
    },
    # "A re-import keeps this value. Once its source gives something else here, it asks whether to
    # keep this or to give it up, and nothing is published until that is answered." Where it asks,
    # this is what it is when it is kept.
    "import-holds": {
        "the same": "the confirmed value",
        "another": "the confirmed value",
        "none": "the confirmed value",
    },
    # "A re-import takes what its source gives here now, and keeps what an operator has changed in
    # it. Once the source gives something else there, it asks whether to keep that or to give it
    # up." A confirmed one is not changed, and an import always gives one.
    "import-follows": {
        "the same": "the confirmed value",
        "another": "the source's value",
        "none": "the source's value",
    },
    # "What an import gave here stays out, whatever the source of a re-import gives, until an
    # operator sets a value here."
    "import-out": {"the same": "nothing", "another": "nothing", "none": "nothing"},
    # "A re-import does not replace or end this value, whatever its source gives, without asking
    # first."
    "import-keeps": {
        "the same": "the confirmed value",
        "another": "the confirmed value",
        "none": "the confirmed value",
    },
    # "A re-import does not end a withhold_under_k that is true, whatever its source gives; its
    # confirmation goes if the source gives true where the last import did not."
    "import-withholds": {
        "the same": "the confirmed value",
        "another": "the confirmed value",
        "none": "the confirmed value",
    },
    # "What an import gave here stays out only as long as every re-import gives the same. One that
    # gives another value puts that in, confirmed by nobody, and publishes it at once."
    "import-returns": {"the same": "nothing", "another": "the source's value", "none": "nothing"},
    # "The release has nothing here that the last import gave, so nothing keeps the field out later:
    # a re-import whose source gives a value puts that in, confirmed by nobody, and publishes it at
    # once."
    "import-gives": {
        "the same": "the source's value",
        "another": "the source's value",
        "none": "nothing",
    },
    # Of the dataset's (D482): "A re-import keeps this text as long as its source gives here what
    # the last import gave. If it gives another value, that may replace this text; if it gives none,
    # this text may be removed." A table's and a column's is "import-yields".
    "import-typed": {
        "the same": "the confirmed value",
        "another": "the source's value",
        "none": "nothing",
    },
}

CODE = {"system": "NCIT", "code": "C1", "label": "A tree", "relation": "exact"}
OTHER = {**CODE, "code": "C2"}
PARSED = {
    "format": "csv", "delimiter": ",", "quote": '"', "header_row": 0, "skip_rows": 0,
    "encoding": "utf-8",
}  # fmt: skip
LISTS = "list<category>"
SOURCE = {"kind": "file", "name": "trees.csv", "original_name": "trees.csv"}


def words(*values: str) -> Json:
    return {"values": [{"value": value} for value in values], "ordered": False}


def maps(concept: str) -> Json:
    return {"concept": concept, "transform": None}


VALUES: Mapping[tuple[str, str], tuple[str, Any, Any]] = {
    ("dataset", "/label"): ("dataset", "Orchardlabel", "Grovelabel"),
    ("dataset", "/definition"): ("dataset", "One orchard", "One grove"),
    ("dataset", "/fields/name"): ("dataset", "Orchardname", "Grovename"),
    ("dataset", "/fields/description"): ("dataset", "Trees", "More trees"),
    ("dataset", "/fields/domain_tags"): ("dataset", ["fruit"], ["nuts"]),
    ("dataset", "/fields/citation"): ("dataset", ["Ada 2020"], ["Bo 2021"]),
    ("dataset", "/fields/references"): ("dataset", ["Ref 1"], ["Ref 2"]),
    ("dataset", "/fields/source"): (
        "dataset",
        {"kind": "files", "location": "orchard"},
        {"kind": "files", "location": "grove"},
    ),
    ("dataset", "/fields/license"): ("dataset", "Free", "Not free"),
    ("dataset", "/fields/data_use"): ("dataset", [CODE], [OTHER]),
    ("dataset", "/fields/disclosure"): ("dataset", {"min_cell_count": 3}, {"min_cell_count": 4}),
    ("dataset", "/fields/packs"): ("dataset", ["giving"], ["giving", "other"]),
    ("table", "/label"): ("trees", "Treeslabel", "Woodslabel"),
    ("table", "/definition"): ("trees", "The trees", "The woods"),
    ("table", "/fields/grain"): ("trees", "One tree", "One wood"),
    ("table", "/fields/role"): ("trees", "event", "measurement"),
    ("table", "/fields/primary_key"): ("trees", ["id"], ["other"]),
    ("table", "/fields/maps_to"): ("trees", maps("core:person"), maps("giving:tree")),
    ("table", "/fields/time_origin"): ("trees", "core:origin.birth", "core:origin.entry"),
    ("table", "/fields/source"): (
        "trees",
        {**SOURCE, "parse": PARSED},
        {**SOURCE, "parse": {**PARSED, "encoding": "utf-8-sig"}},
    ),
    ("table", "/fields/withhold_under_k"): ("trees", True, False),
    ("column", "/label"): ("trees.kind", "Kindlabel", "Sortlabel"),
    ("column", "/definition"): ("trees.kind", "The kind", "The sort"),
    ("column", "/fields/datatype"): ("trees.kind", "category", "string"),
    ("column", "/fields/units"): ("trees.height", "m", "cm"),
    ("column", "/fields/range"): ("trees.width", {"min": 0, "max": 99}, {"min": 1, "max": 99}),
    ("column", "/fields/permissible_values"): (
        "trees.colour",
        words("red", "green"),
        words("red", "green", "blue"),
    ),
    ("column", "/fields/missing_codes"): ("trees.colour", {"?": "UNKNOWN"}, {"-": "UNKNOWN"}),
    ("column", "/fields/identifier"): ("trees.height", True, False),
    ("column", "/fields/concepts"): ("trees.kind", [CODE], [OTHER]),
    ("column", "/fields/maps_to"): ("trees.width", maps("core:age_years"), maps("giving:size")),
    ("column", "/fields/list_syntax"): (
        "trees.tags",
        {"format": "delimited", "delimiter": ";"},
        {"format": "delimited", "delimiter": "|"},
    ),
    ("column", "/fields/completeness"): ("trees.kind", "complete", "partial"),
    ("column", "/fields/source"): (
        "trees.kind",
        {"original_name": "kind", "metadata": {"seen": "once"}},
        {"original_name": "kind", "metadata": {"seen": "twice"}},
    ),
    ("column", "/fields/assumed"): (
        "trees.flag",
        {"value": "up", "tokens": ["~"]},
        {"value": "up", "tokens": ["!"]},
    ),
    ("dataset", "/extensions/giving/part"): ("dataset", "north", "south"),
    ("table", "/extensions/giving/part"): ("trees", "north", "south"),
    ("column", "/extensions/giving/part"): ("trees.kind", "north", "south"),
}
"""Each field's descriptor, the value that was confirmed or removed, and another."""


THIRD: Mapping[tuple[str, str], Any] = {
    ("dataset", "/label"): "Coppicelabel",
    ("dataset", "/definition"): "One coppice",
    ("dataset", "/fields/name"): "Coppicename",
    ("dataset", "/fields/description"): "Other trees",
    ("dataset", "/fields/domain_tags"): ["bark"],
    ("dataset", "/fields/citation"): ["Cy 2022"],
    ("dataset", "/fields/references"): ["Ref 3"],
    ("dataset", "/fields/source"): {"kind": "files", "location": "coppice"},
    ("dataset", "/fields/license"): "Partly free",
    ("dataset", "/fields/data_use"): [CODE, OTHER],
    ("dataset", "/fields/disclosure"): {"min_cell_count": 5},
    ("dataset", "/fields/packs"): ["other"],
    ("table", "/label"): "Coppicelabel",
    ("table", "/definition"): "The coppice",
    ("table", "/fields/grain"): "One coppice",
    ("table", "/fields/role"): "entity",
    ("table", "/fields/primary_key"): ["id", "other"],
    ("table", "/fields/maps_to"): maps("giving:shrub"),
    ("table", "/fields/time_origin"): "core:origin.calendar",
    ("table", "/fields/source"): {**SOURCE, "parse": {**PARSED, "encoding": "ascii"}},
    ("column", "/label"): "Typelabel",
    ("column", "/definition"): "The type",
    ("column", "/fields/units"): "mm",
    ("column", "/fields/range"): {"min": 0, "max": 98},
    ("column", "/fields/permissible_values"): words("red", "green", "white"),
    ("column", "/fields/missing_codes"): {"~": "UNKNOWN"},
    ("column", "/fields/concepts"): [CODE, OTHER],
    ("column", "/fields/maps_to"): maps("giving:length"),
    ("column", "/fields/list_syntax"): {"format": "delimited", "delimiter": ","},
    ("column", "/fields/completeness"): "unknown",
    ("column", "/fields/source"): {"original_name": "kind", "metadata": {"seen": "thrice"}},
    ("column", "/fields/assumed"): {"value": "up", "tokens": ["#"]},
    ("dataset", "/extensions/giving/part"): "east",
    ("table", "/extensions/giving/part"): "east",
    ("column", "/extensions/giving/part"): "east",
}
"""A third value of each field that has one: what neither an import nor an operator gave."""
NO_THIRD: Mapping[tuple[str, str], str] = {
    ("table", "/fields/withhold_under_k"): "true or false",
    ("column", "/fields/identifier"): "true or false",
    ("column", "/fields/datatype"): "a column of words is a category or a string",
}
Held = tuple[Literal["stated", "third"], Literal["asserted", "proposed"]] | None
"""Whose value stands after a re-import, and as what; ``None`` where none does."""
Sourced = Literal["the import's", "the stated", "a third", "none"]
STATED_OVER: Mapping[str, Mapping[Sourced, Held]] = {
    # What is compared is what the last import gave, and never the value that is shown.
    "import-replaces": {
        "the import's": ("stated", "asserted"),
        "the stated": ("stated", "proposed"),
        "a third": ("third", "proposed"),
        "none": None,
    },
    "import-yields": {
        "the import's": ("stated", "asserted"),
        "the stated": ("stated", "proposed"),
        "a third": ("third", "proposed"),
        "none": ("stated", "asserted"),
    },
    "import-holds": {
        "the import's": ("stated", "asserted"),
        "the stated": ("stated", "asserted"),
        "a third": ("stated", "asserted"),
        "none": ("stated", "asserted"),
    },
    # What was changed is kept in it, whatever the source gives of that.
    "import-follows": {
        "the import's": ("stated", "asserted"),
        "the stated": ("stated", "asserted"),
        "a third": ("stated", "asserted"),
    },
    "import-out": {"the import's": None, "the stated": None, "a third": None, "none": None},
    "import-keeps": {
        "the import's": ("stated", "asserted"),
        "the stated": ("stated", "asserted"),
        "a third": ("stated", "asserted"),
        "none": ("stated", "asserted"),
    },
    # True is what was stated, over the import's false: it never ends, and its confirmation does
    # where the source comes to give true.
    "import-withholds": {
        "the import's": ("stated", "asserted"),
        "the stated": ("stated", "proposed"),
        "none": ("stated", "asserted"),
    },
    "import-returns": {
        "the import's": None,
        "the stated": ("stated", "proposed"),
        "a third": ("third", "proposed"),
        "none": None,
    },
    # A source that comes to give the very text that was typed gives another value than the last
    # import's, so the text stands on and the name goes.
    "import-typed": {
        "the import's": ("stated", "asserted"),
        "the stated": ("stated", "proposed"),
        "a third": ("third", "proposed"),
        "none": None,
    },
}
"""What stands after a re-import of a field to which an import gave one value and an operator
another, confirmed or removed since: by hand from the same sentences."""


class Giving:
    """The core's file importer, which gives these fields these values, and no other of them."""

    def __init__(self, gives: Mapping[tuple[str, str], Any]) -> None:
        self.gives = gives

    def import_source(self, source: Any, options: Any) -> Any:
        result = FileImporter().import_source(source, options)
        return replace(result, descriptors=[self.written(one) for one in result.descriptors])

    def written(self, descriptor: Descriptor) -> Descriptor:
        given: Json = descriptor.model_dump(mode="json")
        given["extensions"] = {**(given.get("extensions") or {})}
        entry = {**given["curation"]["/label"], "status": "proposed"}
        if given["id"] == "trees.flag":
            given["fields"]["datatype"] = "category"
            given["fields"]["permissible_values"] = words("up", "down")
            for name in ("datatype", "permissible_values"):
                inferred = given["fields"][name]
                given["curation"][f"/fields/{name}"] = {**entry, "inferred": inferred}
        for (kind, pointer), (identifier, *_) in VALUES.items():
            if kind != given["kind"] or identifier != given["id"]:
                continue
            within = given["fields"] if pointer.startswith("/fields/") else given
            if pointer.startswith("/extensions/"):
                within = given["extensions"].setdefault("giving", {})
            name = pointer.rsplit("/", 1)[-1]
            within.pop(name, None)
            given["curation"].pop(pointer, None)
            if (kind, pointer) in self.gives:
                value = self.gives[(kind, pointer)]
                within[name] = value
                given["curation"][pointer] = {**entry, "inferred": value}
                if name == "list_syntax":
                    within["datatype"] = LISTS
                    given["curation"]["/fields/datatype"] = {**entry, "inferred": LISTS}
        if given["extensions"].get("giving") == {}:
            del given["extensions"]["giving"]
        return TypeAdapter[Descriptor](Descriptor).validate_python(given)


def registry(gives: Mapping[tuple[str, str], Any]) -> PackRegistry:
    manifests = {
        name: PackManifest(id=name, version="1.0.0", results_version=1, requires_core=">=0.0.1")
        for name in ("giving", "other")
    }
    concepts = [
        ConceptDescriptor.model_validate(
            {
                "kind": "concept",
                "id": f"giving:{name}",
                "version": 1,
                "label": name,
                "fields": {"sort": sort, **more},
            }
        )
        for name, sort, more in (
            ("tree", "table", {}),
            ("shrub", "table", {}),
            ("size", "value", {"units": "a"}),
            ("length", "value", {"units": "a"}),
        )
    ]
    part: Any = {
        "type": "object",
        "properties": {"part": {"type": "string"}},
        "additionalProperties": False,
    }
    giving = Pack(
        manifest=manifests["giving"],
        importer=cast(Any, Giving(gives)),
        concepts=concepts,
        extension_schemas=dict.fromkeys(MODELS, part),
    )
    return PackRegistry([giving, Pack(manifest=manifests["other"])], core_version=aibi.__version__)


def files(rows: int) -> dict[str, bytes]:
    lines = ["id,other,kind,height,width,colour,tags,flag"]
    lines += [
        f"t{n},o{n},{('oak', 'elm')[n % 2]},{n}.5,{n % 9 + 1},{('red', 'green')[n % 2]},a;b,up"
        for n in range(1, rows + 1)
    ]
    return {"trees.csv": ("\n".join(lines) + "\n").encode()}


ALWAYS: Mapping[str, str] = {
    "/label": "a descriptor has one, so an import gives one",
    "/fields/source": "an import says what it read",
}
"""The fields that every import gives, so that no value of an operator's stands there that none
gave, and none is gone at the next."""
ELSEWHERE: Mapping[tuple[str, str], str] = {
    ("column", "/fields/derived"): "an operator's alone: a column of its own test below",
    ("column", "/fields/absent"): "given by a pack that reshapes a table alone (D401), which an "
    "operator can confirm; carried by the rule of every other field",
}
HIDES = ("dataset", "/fields/disclosure")
KEY = "/fields/primary_key"
LEFT = (MISSING, None)
ROWS: Mapping[Gives, int] = {"the same": 25, "another": 24, "none": 24}
"""How many rows the table has then: other ones where nothing else changes, and the same where the
importer gives something else, a name among it, so that the table is known to be the same."""


def curate(world: World, packs: PackRegistry, edits: list[Json]) -> None:
    opened = sessions.open_session(world.store, "orchard", ADA)
    request = ChangeRequest.model_validate({"edits": edits})
    given = (world.store, "orchard", opened.handle)
    draft = sessions.change(*given, opened.draft, request, ADA, registry=packs)
    sessions.publish(*given, draft, ADA, registry=packs)


def reimport(
    world: World,
    gives: Mapping[tuple[str, str], Any],
    rows: int,
    gives_up: GivesUp | None = None,
    source_files: Mapping[str, bytes] | None = None,
    **answers: Any,
) -> None:
    world.write("orchard", source_files or files(rows))
    confinement = Confinement.of(world.root / "imports")
    source = confinement.confine(world.root / "imports" / "orchard")
    options = ImportOptions(
        dataset="orchard", reader=confinement, limits=ImportLimits(), at=world.store.now()
    )
    packs = registry(gives)
    shown = world.store.resolve("orchard").manifest
    more: Any = answers | ({} if gives_up is None else {"gives_up": gives_up})
    more |= {"expected": shown} if more else {}
    given = (world.store, source, options, ADA)
    answering(reimport_dataset)(*given, registry=packs, pack="giving", **more)


def answered(
    world: World,
    given: Mapping[tuple[str, str], Any],
    rows: int,
    disclosure: bool | None = None,
    *,
    keeps: bool = False,
) -> tuple[set[str], set[str]]:
    """Imported again, with one of the answers that the refusal names where it is refused for what
    is set (D482): the ids and pointers that it asked for, and those of them that ended."""
    up = None if disclosure is None else GivesUp(disclosure=disclosure)
    before = world.store.resolve("orchard")
    try:
        reimport(world, given, rows, up)
        return set(), set()
    except ImportRefused as error:
        refused = error
    assert {one.code for one in refused.refusals} == {RefusalCode.CURATION_MOVED}
    assert world.store.resolve("orchard") == before
    ids = {str(one.path).split("/")[2] for one in refused.refusals}
    parts = [part for one in refused.refusals for part in one.message]
    said = {part.data for part in parts if isinstance(part, DataSegment)}
    asked = {at for at in said if "/" in at and at.partition("/")[0] in ids}
    settings = {str(one.path).split("/")[2]: ends(one) for one in refused.refusals}
    ended, kept = asked, dict[str, Any]()
    if keeps:
        kept = keeping([one.model_dump(mode="json") for one in refused.refusals])
        try:
            reimport(world, given, rows, up, **kept)
            return asked, set()
        except ImportRefused as error:
            again = error.refusals
        # What does not hold beside what the source gives, or no longer gives: a list's syntax. It
        # may be why, as may what is set beside it and on the table.
        may = naming([one.model_dump(mode="json") for one in again])
        assert "/fields/list_syntax" in may["trees.tags"]
        settings = {"trees.tags": may["trees.tags"]}
        del kept["keeps"]["trees.tags"]
        ended = {f"trees.tags{pointer}" for pointer in settings["trees.tags"]}
    answer = {"settings": settings, **({} if up is None else {"disclosure": True})}
    reimport(world, given, rows, GivesUp.model_validate(answer), **kept)
    return asked, ended


def test_what_is_asked_for_is_what_the_source_gives_otherwise(world: World) -> None:
    """So that the tests below can't pass by a re-import that asks for everything."""
    cells = _cells("confirm", "imported")
    first = {cell: VALUES[cell][1] for cell in VALUES}
    world.publish("orchard", files(24), registry=registry(first), pack="giving")
    curate(world, registry(first), _editing("confirm", cells))
    another = {cell: VALUES[cell][2] for cell in VALUES}
    assert answered(world, another, 24)[0] == {
        VALUES[cell][0] + cell[1]
        for cell in cells
        if SAID[cell[0]][cell[1]]["confirm"]["imported"] == [HOLDS]
    }


def holds(world: World, kind: str, pointer: str) -> tuple[Any, str | None]:
    """What the latest release holds of a field, or ``MISSING``, and the entry's status."""
    identifier = VALUES[(kind, pointer)][0]
    manifest = world.store.resolve("orchard").manifest
    [found] = [one for one in world.store.descriptors(manifest) if one.id == identifier]
    held: Any = found.model_dump(mode="json", exclude_unset=True)
    for step in pointer.split("/")[1:]:
        held = held.get(step, MISSING) if held is not MISSING else MISSING
    entry = found.curation.get(pointer)
    return held, None if entry is None else entry.status


def stands(world: World, kind: str, pointer: str) -> tuple[Stands, str | None]:
    """The same, by whose value it is."""
    _, confirmed, another = VALUES[(kind, pointer)]
    held, status = holds(world, kind, pointer)
    if held is MISSING:
        return "nothing", status
    assert held in (confirmed, another), (pointer, held)
    if held == confirmed and status == "asserted":
        return "the confirmed value", status
    return "the source's value", status


def _cells(op: str, had: str) -> list[tuple[str, str]]:
    return [
        (kind, pointer)
        for kind, fields in SAID.items()
        for pointer, said in fields.items()
        if op in said
        and (kind, pointer) not in ELSEWHERE
        and not (had == "own" and pointer in ALWAYS)
    ]


def _stating(cells: list[tuple[str, str]]) -> list[Json]:
    return [
        {"op": "set", "descriptor": VALUES[cell][0], "pointer": cell[1], "value": VALUES[cell][1]}
        for cell in cells
    ]


def _editing(op: str, cells: list[tuple[str, str]]) -> list[Json]:
    return [
        {"op": "confirm", "descriptor": VALUES[cell][0], "pointers": [cell[1]]}
        if op == "confirm"
        else {"op": "remove", "descriptor": VALUES[cell][0], "pointer": cell[1]}
        for cell in cells
    ]


def test_every_field_that_the_page_edits_is_here() -> None:
    for kind, model in MODELS.items():
        fields = {f"/fields/{name}" for name in model.model_fields}
        assert set(SAID[kind]) == fields | {"/label", "/definition", "/extensions/giving/part"}
        assert {pointer for pointer, said in SAID[kind].items() if "remove" in said} == set(
            LISTED[kind]
        )
    cells = {(kind, pointer) for kind, fields in SAID.items() for pointer in fields}
    assert cells == set(VALUES) | set(ELSEWHERE)
    assert set(VALUES) == set(THIRD) | set(NO_THIRD)
    assert not set(THIRD) & set(NO_THIRD)
    assert all(value not in VALUES[cell][1:] for cell, value in THIRD.items())
    said = {
        word
        for fields in SAID.values()
        for ops in fields.values()
        for had in ops.values()
        for words in had.values()
        for word in words
    }
    mine = WORDS.keys() - OF_STATEMENTS - set(OF_REMOVALS)
    assert said == {word for word in mine if word.startswith("import-")}
    assert said - {"import-label"} == set(AFTER)
    assert set(AFTER) - set(STATED_OVER) == {"import-gives"}, "of a field that no import gave"


@pytest.mark.parametrize("keeps", [False, True])
@pytest.mark.parametrize("gives", ROWS)
@pytest.mark.parametrize("had", ["imported", "own"])
@pytest.mark.parametrize("op", ["confirm", "remove"])
def test_a_re_import_does_what_the_page_says_of_it(
    world: World, op: str, had: str, gives: Gives, keeps: bool
) -> None:
    cells = _cells(op, had)
    first = {cell: VALUES[cell][1] for cell in VALUES if had == "imported" or cell[1] in ALWAYS}
    world.publish("orchard", files(24), registry=registry(first), pack="giving")
    if had == "own":
        # A list's syntax stands beside its datatype alone.
        tags = {"op": "set", "descriptor": "trees.tags", "pointer": "/fields/datatype"}
        lists = [{**tags, "value": LISTS}] if ("column", "/fields/list_syntax") in cells else []
        curate(world, registry(first), [*lists, *_stating(cells)])
    curate(world, registry(first), _editing(op, cells))
    for cell in cells:
        assert stands(world, *cell)[0] == ("the confirmed value" if op == "confirm" else "nothing")
    place = 1 if gives == "the same" else 2
    given = {cell: VALUES[cell][place] for cell in VALUES if gives != "none" or cell[1] in ALWAYS}
    if gives == "none" and HIDES in first:
        # What hides small counts is asked for before it goes (D472), and goes as is said.
        with pytest.raises(ImportRefused, match="PROTECTION_LOST"):
            reimport(world, given, ROWS[gives])
        asked, ended = answered(world, given, ROWS[gives], disclosure=True, keeps=keeps)
    else:
        asked, ended = answered(world, given, ROWS[gives], keeps=keeps)
    for cell in cells:
        [word] = [one for one in SAID[cell[0]][cell[1]][op][had] if one != "import-label"]
        wanted = AFTER[word][gives]
        named = VALUES[cell][0] + cell[1] in asked
        assert named <= (word in ASKED and gives != "the same"), cell
        assert named or word != HOLDS or gives == "the same", cell
        if VALUES[cell][0] + cell[1] in ended:
            wanted = AFTER["import-replaces"][gives]
        if gives == "none" and cell[1] in ALWAYS:
            wanted = AFTER[word]["another"]
        found, status = stands(world, *cell)
        assert found == wanted, (*cell, word, status)
        assert (status == "asserted") is (found == "the confirmed value"), cell


@pytest.mark.parametrize("gives", ROWS)
@pytest.mark.parametrize("had", ["imported", "own", "removed"])
def test_a_re_import_does_to_a_typed_text_what_the_page_says_of_it(
    world: World, had: str, gives: Gives
) -> None:
    """A label and a definition of each kind, typed over what an import gave, where none gave one,
    and over a removal of what an import gave, which the text then takes the place of."""
    said = "own" if had == "own" else "imported"
    skips = (KEY, "/label") if had == "removed" else (KEY,)
    cells = [cell for cell in _cells("set", said) if cell[1] not in skips]
    assert len(cells) == (6 if had == "imported" else 3)
    first = {cell: VALUES[cell][1] for cell in VALUES if had != "own" or cell[1] in ALWAYS}
    world.publish("orchard", files(24), registry=registry(first), pack="giving")
    if had == "removed":
        of = [{"descriptor": VALUES[cell][0], "pointer": cell[1]} for cell in cells]
        curate(world, registry(first), [{"op": "remove", **one} for one in of])
    typed = {cell: f"Typed at {cell[0]}{cell[1]}" for cell in cells}
    edits: list[Json] = [
        {
            "op": "set",
            "descriptor": VALUES[cell][0],
            "pointer": cell[1],
            "value": value,
            "evidence": "Seen",
        }
        for cell, value in typed.items()
    ]
    curate(world, registry(first), edits)
    place = 1 if gives == "the same" else 2
    given = {cell: VALUES[cell][place] for cell in VALUES if gives != "none" or cell[1] in ALWAYS}
    gone = GivesUp(disclosure=True) if gives == "none" and HIDES in first else None
    reimport(world, given, ROWS[gives], gone)
    manifest = world.store.resolve("orchard").manifest
    kept = {one.id: one for one in world.store.descriptors(manifest)}
    for cell in cells:
        [word] = [one for one in SAID[cell[0]][cell[1]]["set"][said] if one != "import-label"]
        wanted = AFTER[word]["another" if gives == "none" and cell[1] in ALWAYS else gives]
        found = kept[VALUES[cell][0]]
        value = getattr(found, cell[1][1:])
        entry = found.curation.get(cell[1])
        mine = entry is not None and (entry.by, entry.evidence) == (ADA, "Seen")
        texts = {"the confirmed value": typed[cell], "nothing": None}
        assert value == texts.get(wanted, VALUES[cell][place]), (*cell, word)
        assert mine is (wanted == "the confirmed value"), cell


@pytest.mark.parametrize("keeps", [False, True])
@pytest.mark.parametrize("gives", ["the import's", "the stated", "a third", "none"])
@pytest.mark.parametrize("had", ["imported", "own"])
@pytest.mark.parametrize("chosen", [["other", "id"], None])
def test_a_re_import_does_to_a_chosen_key_what_the_page_says_of_it(
    world: World, chosen: list[str] | None, had: str, gives: Sourced, keeps: bool
) -> None:
    """A key of two columns in an order of its own, or none (``null``, which is a value too), over
    the key that an import gave and where none gave one. Once the source gives something else, it
    is asked for of what an import gave; kept or given up, as is answered, and never otherwise."""
    cell = ("table", KEY)
    first: dict[tuple[str, str], Any] = {cell: ["id"]} if had == "imported" else {}
    always: dict[tuple[str, str], Any] = {
        at: value for at, (_, value, _) in VALUES.items() if at[1] in ALWAYS
    }
    world.publish("orchard", files(24), registry=registry({**always, **first}), pack="giving")
    edit = {"op": "set", "descriptor": "trees", "pointer": KEY, "value": chosen}
    curate(world, registry({**always, **first}), [edit])
    key: dict[str, dict[tuple[str, str], Any]] = {
        "the import's": first,
        "the stated": {cell: chosen},
        "a third": {cell: ["other"]},
    }
    given = {**always, **key.get(gives, {})}
    asked, _ = answered(world, given, 25 if gives == "the import's" else 24, keeps=keeps)
    other = gives in ("a third", "none") and given != {**always, **first}
    [word] = SAID["table"][KEY]["set"][had]
    assert word == (HOLDS if had == "imported" else "import-keeps")
    if word == HOLDS:
        assert asked == ({f"trees{KEY}"} if other else set())
    if asked and not keeps:
        assert holds(world, *cell) == ((["other"], "proposed") if gives == "a third" else LEFT)
    else:
        assert holds(world, *cell) == (chosen, "asserted")


@pytest.mark.parametrize("keeps", [False, True])
@pytest.mark.parametrize("gives", ["the import's", "the stated", "a third", "none"])
@pytest.mark.parametrize("op", ["confirm", "remove", "set"])
def test_what_the_last_import_gave_is_compared_and_not_the_value_stated_over_it(
    world: World, op: str, gives: Sourced, keeps: bool
) -> None:
    """An import gave one value, an operator stated another, and it is confirmed or removed,
    or left as it was typed (D483)."""
    cells = _cells(op, "imported")
    first = {cell: another for cell, (_, _, another) in VALUES.items()}
    world.publish("orchard", files(24), registry=registry(first), pack="giving")
    curate(world, registry(first), _stating(cells))
    if op != "set":
        curate(world, registry(first), _editing(op, cells))
    for cell in cells:
        asked = (MISSING, None) if op == "remove" else (VALUES[cell][1], "asserted")
        assert holds(world, *cell) == asked, cell
    given = {
        "the import's": first,
        "the stated": {cell: stated for cell, (_, stated, _) in VALUES.items()},
        # A field with no third value gives what the import gave, and is not asked about.
        "a third": {**first, **THIRD},
        "none": {cell: value for cell, value in first.items() if cell[1] in ALWAYS},
    }[gives]
    rows = 25 if gives == "the import's" else 24
    # A smaller count than the import's, and none, are asked for before they are published (D472).
    lower = gives == "none" or (op != "confirm" and gives == "the stated")
    asked_for, ended = answered(world, given, rows, True if lower else None, keeps=keeps)
    held = 0
    for cell in cells:
        if (gives == "a third" and cell in NO_THIRD) or (gives == "none" and cell[1] in ALWAYS):
            continue
        [word] = [one for one in SAID[cell[0]][cell[1]][op]["imported"] if one != "import-label"]
        wanted = STATED_OVER[word][gives]
        named = VALUES[cell][0] + cell[1] in asked_for
        assert named <= (word in ASKED and gives in ("a third", "none")), cell
        assert named or word != HOLDS or gives in ("the import's", "the stated"), cell
        if VALUES[cell][0] + cell[1] in ended:
            wanted = STATED_OVER["import-replaces"][gives]
        value, status = holds(world, *cell)
        if wanted is None:
            assert value is MISSING, (*cell, word)
        else:
            whose, as_what = wanted
            assert value == (VALUES[cell][1] if whose == "stated" else THIRD[cell]), (*cell, word)
            assert status == as_what, (*cell, word)
        held += 1
    assert held > {"confirm": 20, "remove": 10, "set": 2}[op]


def test_a_column_of_an_operator_s_stays_with_all_that_is_confirmed_of_it(world: World) -> None:
    """The one descriptor that no import gives, among those whose fields the page edits: a derived
    column, whose label no import gave either."""
    packs = registry({cell: VALUES[cell][1] for cell in VALUES if cell[1] in ALWAYS})
    world.publish("orchard", files(24), registry=packs, pack="giving")
    derived = {
        "kind": "column",
        "id": "trees.double",
        "label": "Double",
        "fields": {
            "datatype": "number",
            "derived": {"op": "arith", "operator": "*", "args": ["height", 2]},
        },
    }
    curate(world, packs, [{"op": "put", "descriptor": derived}])
    pointers = ["/label", "/fields/datatype", "/fields/derived"]
    curate(world, packs, [{"op": "confirm", "descriptor": "trees.double", "pointers": pointers}])

    def held() -> Json:
        manifest = world.store.resolve("orchard").manifest
        [found] = [one for one in world.store.descriptors(manifest) if one.id == "trees.double"]
        return found.model_dump(mode="json")

    before = held()
    assert all("inferred" not in before["curation"][pointer] for pointer in pointers)
    assert SAID["column"]["/fields/derived"]["confirm"]["own"] == ["import-keeps"]
    # Also where its input is an identifier then, which is no inference of its own (D482's limit).
    reimport(world, {cell: value for cell, (_, value, _) in VALUES.items()}, 25)
    assert held() == before


@pytest.mark.parametrize("gone", ["the columns", "the table"])
@pytest.mark.parametrize("op", ["confirm", "remove"])
def test_what_is_on_a_table_or_a_column_ends_with_it_and_is_asked_for_first_where_it_hides(
    world: World, op: str, gone: str
) -> None:
    """ "It can end with a table or a column that is no longer in the source": a re-import whose
    source has it no more is refused at the id while anything is set there that can hide (D476),
    as a removal and most settings are, and once the request gives that up it ends."""
    kinds = ("column",) if gone == "the columns" else ("table", "column")
    first = {cell: VALUES[cell][1] for cell in VALUES}
    world.publish("orchard", files(24), registry=registry(first), pack="giving")
    cells = [cell for cell in _cells(op, "imported") if cell[0] in kinds]
    edits: list[Json] = [
        {"op": "confirm", "descriptor": VALUES[(kind, pointer)][0], "pointers": [pointer]}
        if op == "confirm"
        else {"op": "remove", "descriptor": VALUES[(kind, pointer)][0], "pointer": pointer}
        for kind, pointer in cells
    ]
    curate(world, registry(first), edits)
    rows = files(25)["trees.csv"].decode().splitlines()
    if gone == "the columns":
        # Of the ids alone; the columns that nothing was done to.
        kept = [",".join(row.split(",")[:2]) for row in rows]
        source = {"trees.csv": ("\n".join(kept) + "\n").encode()}
    else:
        source = {"woods.csv": files(25)["trees.csv"]}
    with pytest.raises(ImportRefused) as refused:
        reimport(world, first, 25, None, source)
    asked: dict[RefusalCode | str, set[str]] = {}
    for one in refused.value.refusals:
        asked.setdefault(one.code, set()).add(str(one.path).split("/")[2])
    # A withheld table's rows are asked for besides, whatever an operator did (D472).
    withheld = {RefusalCode.PROTECTION_LOST} if gone == "the table" else set[RefusalCode]()
    assert set(asked) == {RefusalCode.CURATION_MOVED} | withheld
    up = GivesUp(
        settings={
            str(one.path).split("/")[2]: ends(one)
            for one in refused.value.refusals
            if one.code == RefusalCode.CURATION_MOVED
        },
        tables=["trees", "woods"] if withheld else [],
    )
    reimport(world, first, 25, up, source)
    manifest = world.store.resolve("orchard").manifest
    left = {one.id for one in world.store.descriptors(manifest)}
    assert left & {VALUES[cell][0] for cell in cells} == set()
