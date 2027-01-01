"""What the browser says that a re-import does to what was confirmed, typed or removed of a
relationship, a coverage and an endpoint (D486), held to real re-imports.

Such a descriptor stands on the import that proposes it: once one proposes it no more it is taken
out, its label and its definition with it, unless an operator stated or removed something of it that
can hide anything (D482). So what is said depends on more than the field, which is all that
``import-words.json`` tells: ``web/tests/fixtures/statement-words.json`` has a row for each case.
``descriptor`` and ``text`` are whether an import gave the descriptor, and the label or the
definition that is edited; ``beside``, what was done to the rest of it before. The page's own test
(``edit-writes.test.ts``) holds the page to the file. Here each row is done to one of each kind and
published, the dataset is imported again from sources that differ in one thing each, and what stands
then is held to ``AFTER``, which is written by hand from the sentences. The sentences that are of
these descriptors alone are held here too, claim by claim (``CLAIMS``), as ``test_edit_words.py``
holds the others; and so are those of a typed text, of its evidence, of a mapping and of the search,
which say as much of these as of a table.
"""

import json
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal, cast

import pytest
from pydantic import TypeAdapter
from tests.core.catalog.test_edit_words import (
    BO,
    OF_STATEMENTS,
    WORDS,
    Scene,
    confirm,
    remove,
    set_,
    unsettled,
)
from tests.core.catalog.world import ADA, World, orchard_files

import aibi
from aibi.core.importers.errors import ImportRefused
from aibi.core.importers.files import FileImporter
from aibi.core.schema.descriptors import ConceptDescriptor, CoverageFields, Descriptor
from aibi.core.schema.operator import EditsPreviewRequest
from aibi.core.schema.pack_api import Pack, PackManifest, PackRegistry
from aibi.core.schema.refusals import RefusalCode
from aibi.core.store import sessions
from aibi.core.store.changes import draft_descriptor, edits_preview

Json = dict[str, Any]
Gives = Literal["the same", "other words", "another statement", "none"]
Stands = Literal["mine", "the source's", "nothing", "gone", "asked"]

FIXTURE = Path(__file__).resolve().parents[4] / "web" / "tests" / "fixtures"
ROWS: list[Json] = json.loads((FIXTURE / "statement-words.json").read_text(encoding="utf-8"))

AFTER: Mapping[tuple[str, ...], Mapping[Gives, Stands]] = {
    # "A re-import keeps this value and its confirmation unless its source gives another one here
    # than the last import gave. That one replaces it, confirmed by nobody, and is published at
    # once." And: "A re-import whose source no longer gives this relationship, coverage or endpoint
    # can take it out without asking first, and its label and its definition with it."
    ("import-yields", "import-goes"): {
        "the same": "mine",
        "other words": "the source's",
        "another statement": "mine",
        "none": "gone",
    },
    # Without that last sentence, it is asked for first.
    ("import-yields",): {"the same": "mine", "other words": "the source's", "none": "asked"},
    # "A re-import does not replace this value, whatever its source gives."
    ("import-stays", "import-goes"): {
        "the same": "mine",
        "other words": "mine",
        "another statement": "mine",
        "none": "gone",
    },
    ("import-stays",): {"the same": "mine", "other words": "mine", "none": "asked"},
    # "A re-import does not replace or end what is confirmed here, whatever its source gives,
    # without asking first, and nothing is published until that is answered. Only a label, a
    # definition and a time_origin can be replaced without asking, by another one that its source
    # gives." And of each that is confirmed whole, "A field of it that has no value now can come to
    # have one that the source of a re-import gives, confirmed by nobody, without asking"
    # (the rows whose text is absent).
    ("import-asks", "import-fills"): {
        "the same": "mine",
        "other words": "the source's",
        "another statement": "asked",
        "none": "asked",
    },
    # "A re-import does not replace or end this value, whatever its source gives, without asking
    # first."
    ("import-keeps",): {
        "the same": "mine",
        "other words": "mine",
        "another statement": "asked",
        "none": "mine",
    },
    ("import-keeps", "import-fills"): {
        "the same": "mine",
        "other words": "mine",
        "another statement": "asked",
        "none": "mine",
    },
    ("import-yields", "import-goes", "import-fills"): {
        "the same": "mine",
        "other words": "the source's",
        "none": "gone",
    },
    # "What an import gave here stays out, whatever the source of a re-import gives, until an
    # operator sets a value here."
    ("import-out",): {
        "the same": "nothing",
        "other words": "nothing",
        "another statement": "nothing",
    },
    # "The release has nothing here that the last import gave, so nothing keeps the field out later:
    # a re-import whose source gives a value puts that in, confirmed by nobody, and publishes it at
    # once."
    ("import-gives",): {"the same": "nothing", "other words": "the source's"},
}

REL, COV, EP = "rel:harvests.tree_id", "cov:trees.site_id", "ep:felled"
IDS = {REL: "relationship", COV: "coverage", EP: "endpoint"}
TALL = "trees.tall"
"""A derived column, which ``test_removal_words.py`` has given besides the three."""
FIELDS: Mapping[str, Json] = {
    REL: {
        "child_table": "harvests",
        "child_columns": ["tree_id"],
        "parent_table": "trees",
        "parent_columns": ["tree_id"],
        "cardinality": "many-to-one",
    },
    COV: {
        "relationship": "rel:trees.site_id",
        "parents": "all",
        "record_filter": {"variety": ["apple", "pear", "plum"]},
    },
    EP: {
        "table": "trees",
        "time_column": "height_m",
        "status_column": "variety",
        "event_coding": {"event": ["pear"], "censored": ["apple", "plum"]},
        "entry": "at_origin",
        "maps_to": {"concept": "guessing:felling", "transform": None},
        "time_origin": "core:origin.birth",
    },
    TALL: {
        "datatype": "category",
        "derived": {"op": "value_map", "input": "variety", "map": {"apple": "yes"}},
    },
}
HIDING: Mapping[str, tuple[str, Any]] = {
    REL: ("cardinality", "one-to-one"),
    COV: ("record_filter", {"variety": ["apple", "pear", "plum", "quince"]}),
    EP: ("event_coding", {"event": ["pear", "plum"], "censored": ["apple"]}),
    TALL: ("derived", {"op": "value_map", "input": "variety", "map": {"apple": "no"}}),
}
"""A field of each that can hide, and another value that a source gives there."""
STATED: Mapping[str, str] = {REL: "cardinality", COV: "parents", EP: "event_coding"}
"""The one that an operator stated beside a text."""
ORIGINS = {"time_origin": "core:origin.entry"}


class Stating:
    """The core's file importer, which gives each of ``ids`` with these texts, or none of them, and
    whose heights are times."""

    def __init__(
        self,
        gives: Gives,
        texts: Mapping[str, str],
        words_alone: bool,
        without: str | None,
        ids: Mapping[str, str],
        beside: Mapping[str, Json],
    ) -> None:
        self.ids, self.beside = ids, beside
        self.gives, self.texts, self.words_alone = gives, texts, words_alone
        self.without = without

    def import_source(self, source: Any, options: Any) -> Any:
        result = FileImporter().import_source(source, options)
        found = [self.written(one) for one in result.descriptors if one.id not in self.ids]
        entry = result.descriptors[0].curation["/label"].model_dump(mode="json")
        made = [] if self.gives == "none" else [self.stated(at, entry) for at in self.ids]
        return replace(result, descriptors=[*found, *made])

    def written(self, descriptor: Descriptor) -> Descriptor:
        given: Json = descriptor.model_dump(mode="json")
        if given["id"] == "trees.height_m":
            for name, value in (("datatype", "time_offset"), ("units", "d")):
                given["fields"][name] = value
                entry = {**given["curation"]["/label"], "status": "proposed", "inferred": value}
                given["curation"][f"/fields/{name}"] = entry
        return TypeAdapter[Descriptor](Descriptor).validate_python(given)

    def stated(self, at: str, entry: Json) -> Descriptor:
        fields = {**FIELDS[at], **self.beside.get(at, {})}
        if self.words_alone and at == EP:
            fields = {"time_origin": fields["time_origin"]}
        fields.pop(self.without or "", None)
        if self.gives == "another statement":
            name, other = HIDING[at]
            fields[name] = other
        if self.gives == "other words" and at == EP:
            fields |= ORIGINS
        held: Json = {**self.texts, **{f"fields/{name}": one for name, one in fields.items()}}
        curation = {
            f"/{name}": {**entry, "status": "proposed", "inferred": value}
            for name, value in held.items()
        }
        made = {
            "kind": self.ids[at],
            "id": at,
            "version": 1,
            "fields": fields,
            "curation": curation,
        }
        return TypeAdapter[Descriptor](Descriptor).validate_python({**made, **self.texts})


def packs(
    gives: Gives,
    texts: Mapping[str, str],
    words_alone: bool = False,
    without: str | None = None,
    ids: Mapping[str, str] = IDS,
    beside: Mapping[str, Json] = MappingProxyType({}),
) -> PackRegistry:
    """A pack whose importer is ``Stating``, which gives ``beside`` over each one's fields."""
    manifest = PackManifest(
        id="guessing", version="1.0.0", results_version=1, requires_core=">=0.0.1"
    )
    importer = cast(Any, Stating(gives, texts, words_alone, without, ids, beside))
    felling: Any = {
        "kind": "concept",
        "id": "guessing:felling",
        "version": 1,
        "label": "Felling",
        "fields": {"sort": "endpoint"},
    }
    concepts = [ConceptDescriptor.model_validate(felling)]
    pack = Pack(manifest=manifest, importer=importer, concepts=concepts)
    return PackRegistry([pack], core_version=aibi.__version__)


class Stated(Scene):
    """An orchard on sites, as the importer of ``registry`` gives it."""

    def __init__(self, world: World, registry: PackRegistry) -> None:
        self.world, self.store, self.registry = world, world.store, registry
        files = orchard_files(harvests=20, sites=True)
        world.publish("orchard", files, registry=registry, pack="guessing")

    def of(self, at: str) -> Descriptor | None:
        manifest = self.store.resolve("orchard").manifest
        found = [one for one in self.store.descriptors(manifest) if one.id == at]
        return found[0] if found else None


GIVEN = {"label": "Givenlabel", "definition": "Givenwords"}
OTHERS = {"label": "Otherlabel", "definition": "Otherwords"}
MINE = {"label": "Mylabel", "definition": "Mywords"}


def whole(at: str) -> Json:
    """The edit that the page sends for all of a descriptor: with no pointer."""
    return {"op": "confirm", "descriptor": at}


def edits(row: Json, at: str, pointer: str) -> tuple[list[Json], list[Json]]:
    """What was done to a descriptor before a row's edit, and that edit."""
    before: list[Json] = []
    has = row["text"] != "absent"
    if row["descriptor"] == "own":
        texts = {name: text for name, text in MINE.items() if f"/{name}" != pointer or has}
        put = {"kind": IDS[at], "id": at, **texts, "fields": FIELDS[at]}
        before.append({"op": "put", "descriptor": put})
    elif row["text"] == "own":
        before.append(set_(at, pointer, MINE[pointer[1:]]))
    elif row["text"] == "removed":
        before.append(remove(at, pointer))
    if row["beside"] == "a statement":
        before.append(confirm(at, f"/fields/{STATED[at]}"))
    elif row["beside"] == "a removal":
        before.append(remove(at, "/definition"))
        # And of what can hide, which the page offers no removal of.
        before.extend([remove(at, "/fields/entry")] if at == EP else [])
    if row["to"] == "all of it":
        return before, [whole(at)]
    if row["does"] == "set":
        return before, [set_(at, pointer, MINE[pointer[1:]])]
    if row["does"] == "remove":
        return before, [remove(at, pointer)]
    return before, [confirm(at, pointer)]


def texts_of(row: Json) -> list[str]:
    """The pointers that a row can be of: an import gives each of these descriptors a label, and
    none is ever without one."""
    if row["beside"] == "a removal":
        return ["/label"]
    given_over = row["descriptor"] == "imported" and row["text"] in ("own", "removed")
    given_over = given_over or row["text"] == "absent"
    return ["/definition"] if given_over or row["does"] == "remove" else ["/label", "/definition"]


CASES = [
    pytest.param(row, pointer, gives, id=f"{number}{pointer}-{gives}")
    for number, row in enumerate(ROWS)
    for pointer in texts_of(row)
    for gives in AFTER[tuple(row["says"])]
]


@pytest.mark.parametrize(("row", "pointer", "gives"), CASES)
def test_a_re_import_does_what_the_page_says_of_it(
    world: World, row: Json, pointer: str, gives: Gives
) -> None:
    name, alone = pointer[1:], row["beside"] == "words alone"
    own, none_given = row["descriptor"] == "own", row["text"] == "own"
    absent = row["text"] == "absent"
    left = absent or (none_given and (not own or row["does"] == "remove"))
    first = {one: text for one, text in GIVEN.items() if not (left and one == name)}
    scene = Stated(world, packs("none" if own else "the same", first, alone))
    ids = [EP] if alone else [*IDS]
    for at in ids:
        before, edit = edits(row, at, pointer)
        if before:
            scene.curate(*before)
        scene.curate(*edit)
        held = scene.of(at)
        assert held is not None
        if row["to"] == "all of it":
            assert {entry.status for entry in held.curation.values()} == {"asserted"}
    # A source that gives the words that were typed, or none, as it did; or others.
    then = OTHERS if gives == "other words" else first
    scene.registry = packs(gives, then, alone)
    files = orchard_files(25, harvests=20, sites=True)
    wanted = AFTER[tuple(row["says"])][gives]
    release = scene.store.resolve("orchard")
    if wanted == "asked":
        with pytest.raises(ImportRefused) as refused:
            scene.reimport(files)
        assert {one.code for one in refused.value.refusals} == {RefusalCode.CURATION_MOVED}
        assert {str(one.path).split("/")[2] for one in refused.value.refusals} == set(ids)
        assert scene.store.resolve("orchard") == release
        return
    # A relationship of another cardinality is another reading, so a removal on it is asked for
    # (D482): what the operator keeps is as the sentence says.
    asks = gives == "another statement" and "remov" in row["does"] + row["beside"]
    scene.reimport(files, keeps=REL if asks else None)
    assert scene.store.resolve("orchard") != release
    for at in ids:
        held = scene.of(at)
        if wanted == "gone":
            assert held is None, at
            continue
        assert held is not None, at
        value, entry = getattr(held, name), held.curation.get(pointer)
        status, by = (None, None) if entry is None else (entry.status, entry.by)
        if absent:
            # "A field of it that has no value now can come to have one."
            filled = (OTHERS[name], "proposed") if gives == "other words" else (None, None)
            assert (value, status) == filled, at
        elif wanted == "nothing":
            assert (value, entry) == (None, None), at
        elif wanted == "the source's":
            if row["to"] == "all of it" and none_given:
                # "By another one that its source gives": of a text that no import gave, none does.
                assert (value, status) == (MINE[name], "asserted"), at
            else:
                assert (value, status) == (OTHERS[name], "proposed"), at
        else:
            mine = MINE if none_given or own or row["does"] == "set" else GIVEN
            assert (value, status, by) == (mine[name], "asserted", ADA), at
        if row["to"] == "all of it":
            words = {"/label", "/definition", "/fields/time_origin"}
            words -= {pointer} if none_given else set[str]()
            replaced = words if wanted == "the source's" else set[str]()
            replaced |= {pointer} if absent else set[str]()
            for other, one in held.curation.items():
                assert (one.status == "asserted") is (other not in replaced), (at, other)


WHOLE_OWN = ("all of it", "own", "own")


def test_what_an_operator_added_ends_with_its_column_and_is_asked_for_first(world: World) -> None:
    """ "It can end with a table or a column that is no longer in the source", and not before it is
    asked for at the column that is gone."""
    scene = Stated(world, packs("none", {}))
    [row] = [row for row in ROWS if (row["to"], row["descriptor"], row["text"]) == WHOLE_OWN]
    assert row["says"] == ["import-keeps", "import-fills"]
    for at in (REL, EP):
        before, edit = edits(row, at, "/label")
        scene.curate(*before, *edit)
    files = orchard_files(25, harvests=20, sites=True)
    for name, column in (("trees.csv", "variety"), ("harvests.csv", "tree_id")):
        header, *rows = files[name].decode().splitlines()
        at = header.split(",").index(column)
        kept = [[v for n, v in enumerate(one.split(",")) if n != at] for one in [header, *rows]]
        files[name] = "\n".join([*map(",".join, kept), ""]).encode()
    release = scene.store.resolve("orchard")
    with pytest.raises(ImportRefused) as refused:
        scene.reimport(files)
    asked = {str(one.path).split("/")[2] for one in refused.value.refusals}
    assert asked == {"harvests.tree_id", "trees.variety"}
    assert scene.store.resolve("orchard") == release


def guessed(world: World) -> Stated:
    return Stated(world, packs("the same", GIVEN))


def files_(rows: int) -> dict[str, bytes]:
    return orchard_files(rows, harvests=20, sites=True)


def entries(scene: Scene, at: str) -> dict[str, tuple[Any, str, str, str | None]]:
    """What the open draft holds of each field that has an entry, and whose it is, in what status
    and with what evidence."""
    fields = draft_descriptor(scene.store, "orchard", scene.draft, at).fields
    held = {one.pointer: one.held for one in fields if one.held is not None}
    return {
        pointer: (side.value, side.entry.status, side.entry.by, side.entry.evidence)
        for pointer, side in held.items()
        if side.entry is not None
    }


def restated_whole(world: World) -> None:
    """A descriptor of which Ada stated a field, with evidence, confirmed by Bo as the page does."""
    scene = guessed(world)
    scene.open()
    for at in IDS:
        scene.change(set_(at, "/definition", "Statedwords", evidence="A book."))
        before = entries(scene, at)
        assert before["/definition"] == ("Statedwords", "asserted", ADA, "A book.")
        assert {status for _, status, _, _ in before.values()} == {"asserted", "proposed"}
        scene.change(whole(at), by=BO)
        assert entries(scene, at) == {
            pointer: (value, "asserted", BO, None) for pointer, (value, *_) in before.items()
        }


KINDS_OF_TREE = {"all": [{"kind": "value", "column": "trees.variety", "values": ["pear"]}]}
TREES_OF_A_SITE = {"all": [{"kind": "exists", "table": "trees"}]}
HARVESTED = {"all": [{"kind": "exists", "table": "harvests"}]}
ASKED: Mapping[str, tuple[str, Json]] = {
    REL: ("count_cohort", {"unit": "trees", "cohorts": {"c": HARVESTED}}),
    COV: ("count_cohort", {"unit": "sites", "cohorts": {"c": TREES_OF_A_SITE}}),
    EP: (
        "run_analysis",
        {
            "unit": "trees",
            "cohorts": {"c": KINDS_OF_TREE},
            "views": [
                {"analysis": "survival.km", "cohorts": ["c"], "params": {"endpoint": EP}},
            ],
        },
    ),
}
"""What is asked that rests on each of the three."""


def within(answered: Any) -> list[Json]:
    """Every object of an answer."""
    found: list[Json] = []
    waiting: list[Any] = [answered]
    while waiting:
        one = waiting.pop()
        found += [one] if isinstance(one, dict) else []
        waiting += one.values() if isinstance(one, dict) else one if isinstance(one, list) else []
    return found


def settled_by_all(world: World) -> None:
    """All else confirmed, what is asked says that it rests on a descriptor that is unconfirmed, and
    no more once all of it is confirmed."""
    scene = guessed(world)

    def unsure(at: str) -> bool:
        tool, asked = ASKED[at]
        document = {"aibi": "1", "dataset": "orchard@draft", **asked}
        said = [one for one in within(scene.asked(tool, {"document": document})) if "code" in one]
        unsure = [one for one in said if one["code"] == "UNCONFIRMED_SEMANTICS"]
        return at in json.dumps(unsure)

    for at in IDS:
        scene.open()
        for one in scene.store.descriptors(scene.draft):
            waiting = unsettled(scene, one.id)
            if waiting and one.id != at:
                scene.change(confirm(one.id, *sorted(waiting)))
        assert unsettled(scene, at) == set(entries(scene, at))
        assert unsure(at), at
        scene.change(whole(at))
        assert unsettled(scene, at) == set()
        assert not unsure(at), at
        sessions.discard(scene.store, "orchard", scene.session.handle, scene.draft, ADA)


def told_by_its_relationship(world: World) -> None:
    """A coverage names its relationship, and no table or column that this joins; the page's own
    answer lists that field each time, be it confirmed already, and the draft holds the other."""
    joins = {"child_table", "child_columns", "parent_table", "parent_columns"}
    assert joins & set(CoverageFields.model_fields) == set()
    assert joins < set(FIELDS[REL])
    scene = guessed(world)
    scene.open()
    for _ in range(2):
        edit = EditsPreviewRequest.model_validate(
            {"draft": scene.draft, "edits": [whole(COV)]}
        ).edits
        found = edits_preview(scene.store, "orchard", scene.draft, edit, ADA)
        named = {one.pointer: one.after for one in found.changes}
        side = named["/fields/relationship"]
        assert side is not None
        other = side.value
        assert isinstance(other, str)
        fields = draft_descriptor(scene.store, "orchard", scene.draft, other).fields
        assert {f"/fields/{name}" for name in joins} < {one.pointer for one in fields}
        scene.change(whole(COV))


def confirmed(world: World, without: str | None = None) -> Stated:
    """Each of the three confirmed whole."""
    scene = Stated(world, packs("the same", GIVEN, without=without))
    scene.curate(*map(whole, IDS))
    return scene


def asks_before_it_goes(world: World) -> None:
    scene = confirmed(world)
    release = scene.store.resolve("orchard")
    for gives in ("another statement", "none"):
        scene.registry = packs(gives, GIVEN)
        with pytest.raises(ImportRefused) as refused:
            scene.reimport(files_(25))
        assert {str(one.path).split("/")[2] for one in refused.value.refusals} == set(IDS)
        assert scene.store.resolve("orchard") == release


def words_replaced(world: World) -> None:
    scene = confirmed(world)
    scene.registry = packs("other words", OTHERS)
    scene.reimport(files_(25))
    for at in IDS:
        held = scene.of(at)
        assert held is not None
        other = {pointer for pointer, one in held.curation.items() if one.status != "asserted"}
        assert other == {"/label", "/definition"} | ({"/fields/time_origin"} if at == EP else set())
        assert (held.label, held.definition) == (OTHERS["label"], OTHERS["definition"])


def comes_to_have_one(world: World) -> None:
    scene = confirmed(world, without="record_filter")
    held = scene.of(COV)
    assert held is not None
    assert "/fields/record_filter" not in held.curation
    scene.registry = packs("the same", GIVEN)
    scene.reimport(files_(25))
    held = scene.of(COV)
    assert held is not None
    assert {at for at, one in held.curation.items() if one.status == "proposed"} == {
        "/fields/record_filter"
    }


def stays_as_it_is(world: World) -> None:
    scene = Stated(world, packs("the same", {"label": GIVEN["label"]}))
    scene.curate(*(set_(at, "/definition", MINE["definition"]) for at in IDS))
    scene.registry = packs("other words", OTHERS)
    scene.reimport(files_(25))
    for at in IDS:
        held = scene.of(at)
        assert held is not None
        assert (held.label, held.definition) == (OTHERS["label"], MINE["definition"])


def goes_with_its_words(world: World) -> None:
    """Of texts that somebody confirmed and typed, the release that the re-import published at once
    has neither; where another field was stated besides, it is asked for first."""
    scene = guessed(world)
    edits = [set_(at, "/definition", MINE["definition"]) for at in IDS]
    scene.curate(*(confirm(at, "/label") for at in IDS), *edits)
    scene.registry = packs("none", GIVEN)
    scene.reimport(files_(25))
    assert [scene.of(at) for at in IDS] == [None] * 3


CLAIMS: Mapping[str, Mapping[str, Callable[[World], None]]] = {
    "confirms-whole": {
        "each value it has stays, and is recorded as stated by whoever confirms it": restated_whole,
    },
    "names-replaced": {
        "Somebody stated these fields already. Their name is replaced by the one below:": (
            restated_whole
        ),
    },
    "evidence-all-dropped": {
        "The evidence that these fields have now is not kept:": restated_whole,
    },
    "settles-all": {
        "Analyses may no longer say that they rest on something unconfirmed, since this descriptor "
        "then counts as settled by these fields more:": settled_by_all,
    },
    "joins-elsewhere": {
        "Which tables and columns it joins is said by its relationship, which is named above, and "
        "not here. Read that one first: it is in the list of what the draft holds.": (
            told_by_its_relationship
        ),
    },
    "import-asks": {
        "A re-import does not replace or end what is confirmed here, whatever its source gives, "
        "without asking first, and nothing is published until that is answered.": (
            asks_before_it_goes
        ),
        "Only a label, a definition and a time_origin can be replaced without asking, by another "
        "one that its source gives.": words_replaced,
    },
    "import-fills": {
        "A field of it that has no value now can come to have one that the source of a re-import "
        "gives, confirmed by nobody, without asking.": comes_to_have_one,
    },
    "import-stays": {
        "A re-import does not replace this value, whatever its source gives.": stays_as_it_is,
    },
    "import-goes": {
        "A re-import whose source no longer gives this relationship, coverage or endpoint can take "
        "it out without asking first, and its label and its definition with it.": (
            goes_with_its_words
        ),
    },
}


@pytest.mark.parametrize(
    ("word", "claim"), [(word, claim) for word, claims in CLAIMS.items() for claim in claims]
)
def test_each_claim_is_so(world: World, word: str, claim: str) -> None:
    CLAIMS[word][claim](world)


def test_each_sentence_is_its_claims() -> None:
    assert set(CLAIMS) == OF_STATEMENTS
    assert {word: " ".join(claims) for word, claims in CLAIMS.items()} == {
        word: WORDS[word] for word in OF_STATEMENTS
    }


def described(scene: Scene, at: str, release: str = "latest") -> tuple[Any, Any, Any]:
    """A descriptor's definition as a public tool serves it, whose it is and with what evidence."""
    body = {"dataset": "orchard"} | ({} if release == "latest" else {"release": release})
    answered = within(scene.asked("describe_dataset", body))
    [only] = [one for one in answered if one.get("id") == at and "curation" in one]
    entry = only["curation"]["/definition"]
    return only["definition"], entry["by"], entry.get("evidence")


def test_a_typed_text_and_its_evidence_are_seen_as_the_page_says(world: World) -> None:
    """ "typed-seen" and "evidence-seen", at these three."""
    scene = guessed(world)
    for at in IDS:
        before = described(scene, at)
        scene.open()
        scene.change(set_(at, "/definition", MINE["definition"], evidence="A book."))
        mine = (MINE["definition"], ADA, "A book.")
        assert (described(scene, at, "draft"), described(scene, at)) == (mine, before)
        scene.publish()
        assert described(scene, at) == mine
    scene.curate(set_("dataset", "/fields/disclosure", {"min_cell_count": 5}))
    for at in IDS:
        assert described(scene, at) == (MINE["definition"], ADA, None)
    scene.open()
    for at in IDS:
        assert entries(scene, at)["/definition"] == (MINE["definition"], "asserted", ADA, "A book.")


def test_an_endpoint_s_mapping_is_found_once_all_of_it_is_confirmed_and_published(
    world: World,
) -> None:
    """ "maps", at the one of the three that has a mapping."""
    scene = guessed(world)
    assert not scene.finds(concepts=["guessing:felling"])
    scene.open()
    scene.change(whole(EP))
    assert not scene.finds(concepts=["guessing:felling"])
    scene.publish()
    assert scene.finds(concepts=["guessing:felling"])


def test_the_rows_say_each_sentence_that_is_of_these_alone() -> None:
    said = {word for row in ROWS for word in row["says"]}
    assert said <= set(WORDS)
    assert {tuple(row["says"]) for row in ROWS} == set(AFTER)
    assert len({json.dumps({**row, "says": None}) for row in ROWS}) == len(ROWS)
