"""What the browser says of a confirmation and of a removal of one field, held to the server (D481).

The confirmation shows what the server's preview says would change, and besides that fixed sentences
of what such an edit does and of who then reads what: ``web/tests/fixtures/edit-words.json``, to
which ``edits.test.tsx`` holds the page word for word. Those on what is hidden by a setting are held
by ``test_disclosure_words.py``, and what a removal is offered of (``offered``) by
``test_removable_fields.py``. This file holds the others: each is, whole, the claims of ``CLAIMS``,
and each claim is met on a store, with what is so before the edit or without it beside what is so
after it, so that a sentence turned round fails. What each sentence on a re-import says of every
field that it stands at is held by ``test_edit_imports.py``, and those of a relationship, a coverage
and an endpoint alone (D486) by ``test_statement_imports.py``, and those of the removal of a whole
descriptor (D487) by ``test_removal_words.py``, and those of a table's key (D489) by
``test_key_words.py``.
"""

import json
from collections.abc import Callable, Mapping
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any, ClassVar, cast

import pytest
from pydantic import TypeAdapter
from tests.core.catalog.test_cohorts import answer, catalog_of
from tests.core.catalog.world import ADA, World, orchard_files
from tests.core.importers.asking import answering, at_fault, keeping, questions

import aibi
from aibi.core.importers.confine import Confinement
from aibi.core.importers.errors import ImportRefused
from aibi.core.importers.files import FileImporter
from aibi.core.importers.run import reimport_dataset
from aibi.core.schema.curation import ChangeRequest
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.document import Clause
from aibi.core.schema.limits import ImportLimits
from aibi.core.schema.operator import DraftSide, GivesUp
from aibi.core.schema.output import text
from aibi.core.schema.pack_api import ImportOptions, Pack, PackManifest, PackRegistry, Refused
from aibi.core.schema.refusals import Refusal
from aibi.core.store import sessions
from aibi.core.store.changes import draft_descriptor

Json = dict[str, Any]
Orchard = Callable[..., dict[str, bytes]]

FIXTURE = Path(__file__).resolve().parents[4] / "web" / "tests" / "fixtures" / "edit-words.json"
WORDS: dict[str, str] = json.loads(FIXTURE.read_text(encoding="utf-8"))
BO = "operator:Bo"
GUESSED = "Guessedwords"


class Guessing:
    """The core's file importer, which besides proposes a definition of the dataset and of every
    column and a mapping of the trees, with evidence."""

    def __init__(self, definition: str | None, withheld: bool | None) -> None:
        self.definition, self.withheld = definition, withheld

    def import_source(self, source: Any, options: Any) -> Any:
        result = FileImporter().import_source(source, options)
        return replace(result, descriptors=[self.written(one) for one in result.descriptors])

    def written(self, descriptor: Descriptor) -> Descriptor:
        given: Json = descriptor.model_dump(mode="json")
        entry = {**given["curation"]["/label"], "status": "proposed", "evidence": "A guess."}
        if given["kind"] in ("dataset", "column") and self.definition is not None:
            given["definition"] = self.definition
            given["curation"]["/definition"] = {**entry, "inferred": self.definition}
        if given["id"] == "trees":
            given["fields"]["maps_to"] = MAPPING
            given["curation"]["/fields/maps_to"] = {**entry, "inferred": MAPPING}
            if self.withheld is not None:
                given["fields"]["withhold_under_k"] = self.withheld
                withheld = {**entry, "inferred": self.withheld}
                given["curation"]["/fields/withhold_under_k"] = withheld
        return TypeAdapter[Descriptor](Descriptor).validate_python(given)


MAPPING = {"concept": "core:person", "transform": None}


class People:
    """A leaf of the trees that are people by a mapping: over one that nobody confirmed it refuses,
    or takes every tree for one."""

    schema: ClassVar[Json] = {"type": "object", "properties": {}}

    def __init__(self, *, refuses: bool) -> None:
        self.refuses = refuses

    def compile(self, leaf: Any, release: Any, pack_version: str) -> list[Any]:
        entry = release.descriptors["trees"].curation.get("/fields/maps_to")
        confirmed = entry is not None and entry.status == "asserted"
        if not confirmed and self.refuses:
            raise Refused(
                [Refusal(code="guessing.UNCONFIRMED", path="", message=[text("Not confirmed")])]
            )
        kinds = ["apple"] if confirmed else ["apple", "pear", "plum"]
        apples = {"kind": "value", "column": "trees.variety", "values": kinds}
        return [TypeAdapter[Any](Clause).validate_python(apples)]

    def summary(self, leaf: Any) -> list[Any]:
        return [text("people")]


def guessing(definition: str | None = GUESSED, withheld: bool | None = None) -> PackRegistry:
    manifest = PackManifest(
        id="guessing", version="1.0.0", results_version=1, requires_core=">=0.0.1"
    )
    pack = Pack(
        manifest=manifest,
        importer=cast(Any, Guessing(definition, withheld)),
        leaf_kinds=cast(
            Any,
            {"guessing.strict": People(refuses=True), "guessing.loose": People(refuses=False)},
        ),
    )
    return PackRegistry([pack], core_version=aibi.__version__)


class Scene:
    """The orchard, with what an importer guessed of it, and its open session."""

    def __init__(self, world: World, files: dict[str, bytes]) -> None:
        self.world, self.store, self.registry = world, world.store, guessing()
        world.publish("orchard", files, registry=self.registry, pack="guessing")

    def open(self) -> None:
        self.session = sessions.open_session(self.store, "orchard", ADA)
        self.draft = self.session.draft

    def change(self, *edits: Json, by: str = ADA) -> None:
        request = ChangeRequest.model_validate({"edits": list(edits)})
        given = (self.store, "orchard", self.session.handle, self.draft)
        self.draft = sessions.change(*given, request, by, registry=self.registry)

    def publish(self) -> None:
        given = (self.store, "orchard", self.session.handle, self.draft)
        sessions.publish(*given, ADA, registry=self.registry)

    def curate(self, *edits: Json, by: str = ADA) -> None:
        self.open()
        self.change(*edits, by=by)
        self.publish()

    def reimport(
        self,
        files: Mapping[str, bytes],
        directory: str = "orchard",
        name: str | None = None,
        gives_up: str | None = None,
        keeps: str | None = None,
    ) -> None:
        """The dataset imported again from this directory's files, by the importer as it is now,
        and by the answer that what is set on ``gives_up`` may end, or that ``keeps`` is kept."""
        self.world.write(directory, files)
        confinement = Confinement.of(self.world.root / "imports")
        source = confinement.confine(self.world.root / "imports" / directory)
        options = ImportOptions(
            dataset="orchard",
            reader=confinement,
            limits=ImportLimits(),
            at=self.store.now(),
            name=name,
        )
        given = (self.store, source, options, ADA)
        answer: Any = {}
        send = partial(answering(reimport_dataset), *given, registry=self.registry, pack="guessing")
        if keeps is not None or gives_up is not None:
            with pytest.raises(ImportRefused) as asked:
                send()
            answer = {"expected": self.store.resolve("orchard").manifest}
            if keeps is not None:
                named = keeping([each.model_dump(mode="json") for each in asked.value.refusals])
                assert [*named["keeps"]] == [keeps]
                answer |= named
            else:
                wire = [each.model_dump(mode="json") for each in asked.value.refusals]
                named = {at: each["gives_up.settings"] for at, each in questions(wire).items()}
                named |= at_fault(wire)
                assert [*named] == [gives_up]
                answer["gives_up"] = GivesUp(settings=named)
        send(**answer)

    def published(self, descriptor: str, pointer: str) -> tuple[Any, str | None]:
        """What the latest release holds of a field, and its entry's status."""
        manifest = self.store.resolve("orchard").manifest
        [found] = [one for one in self.store.descriptors(manifest) if one.id == descriptor]
        value: Any = found.model_dump(mode="json")
        for step in pointer.split("/")[1:]:
            value = value.get(step)
        entry = found.curation.get(pointer)
        return value, None if entry is None else entry.status

    def held(self, descriptor: str, pointer: str) -> DraftSide | None:
        """What the open draft holds of a field."""
        fields = draft_descriptor(self.store, "orchard", self.draft, descriptor).fields
        [found] = [one.held for one in fields if one.pointer == pointer] or [None]
        return found

    def asked(self, tool: str, body: Json) -> Any:
        found = answer(catalog_of(self.world, registry=self.registry), tool, body)
        return json.loads(cast(Any, found).model_dump_json(exclude_none=True))

    def finds(self, **filters: Any) -> bool:
        return self.asked("search_catalog", filters)["hits"] != []

    def available(self) -> set[str]:
        """The analyses of the trees that apply with no word of what is unconfirmed."""
        body = {"dataset": "orchard", "release": "draft", "unit": "trees"}
        found = self.asked("list_analyses", body)["applicable"]
        return {one["analysis"] for one in found if one["status"] == "available"}


def confirm(descriptor: str, *pointers: str) -> Json:
    return {"op": "confirm", "descriptor": descriptor, "pointers": list(pointers)}


def remove(descriptor: str, pointer: str) -> Json:
    return {"op": "remove", "descriptor": descriptor, "pointer": pointer}


def set_(descriptor: str, pointer: str, value: Any, **more: Any) -> Json:
    return {"op": "set", "descriptor": descriptor, "pointer": pointer, "value": value, **more}


VARIETY = "trees.variety"
STATED = set_(VARIETY, "/definition", "Statedwords", evidence="A book.")


def restated(scene: Scene) -> None:
    """A field that Ada stated with evidence, confirmed by Bo."""
    scene.open()
    scene.change(STATED)
    before = scene.held(VARIETY, "/definition")
    scene.change(confirm(VARIETY, "/definition"), by=BO)
    after = scene.held(VARIETY, "/definition")
    assert before is not None
    assert after is not None
    assert before.entry is not None
    assert after.entry is not None
    assert (before.value, before.entry.by, before.entry.evidence) == (
        after.value,
        ADA,
        "A book.",
    )
    assert (after.entry.status, after.entry.by, after.entry.evidence) == ("asserted", BO, None)


def draft_alone(scene: Scene) -> None:
    """No reader who names no release is served the edit before a publish; and each is after it."""
    body = {"dataset": "orchard", "column": VARIETY}
    before = scene.asked("describe_column", body)
    scene.open()
    scene.change(remove(VARIETY, "/definition"))
    assert scene.asked("describe_column", body) == before
    assert GUESSED not in json.dumps(scene.asked("describe_column", {**body, "release": "draft"}))
    assert GUESSED in json.dumps(before)


def published_or_deleted(scene: Scene) -> None:
    draft_alone(scene)
    sessions.discard(scene.store, "orchard", scene.session.handle, scene.draft, ADA)
    scene.open()
    held = scene.held(VARIETY, "/definition")
    assert held is not None
    scene.change(remove(VARIETY, "/definition"))
    scene.publish()
    body = {"dataset": "orchard", "column": VARIETY}
    assert GUESSED not in json.dumps(scene.asked("describe_column", body))


def unsettled(scene: Scene, descriptor: str) -> set[str]:
    fields = draft_descriptor(scene.store, "orchard", scene.draft, descriptor).fields
    return {
        one.pointer
        for one in fields
        if one.held is not None
        and one.held.entry is not None
        and one.held.entry.status in ("imported_default", "proposed")
    }


def one_field_more(scene: Scene) -> None:
    for edit in (confirm(VARIETY, "/definition"), remove(VARIETY, "/definition")):
        scene.open()
        before = unsettled(scene, VARIETY)
        scene.change(edit)
        assert before - unsettled(scene, VARIETY) == {"/definition"}
        assert unsettled(scene, VARIETY) < before
        sessions.discard(scene.store, "orchard", scene.session.handle, scene.draft, ADA)


def no_longer_unconfirmed(scene: Scene) -> None:
    """All else confirmed, the last field of the one column that an analysis can use."""
    for edit in (confirm(VARIETY, "/definition"), remove(VARIETY, "/definition")):
        scene.open()
        for one in scene.store.descriptors(scene.draft):
            waiting = unsettled(scene, one.id) - {"/definition"}
            if waiting:
                scene.change(confirm(one.id, *sorted(waiting)))
        before = scene.available()
        scene.change(edit)
        assert before < scene.available()
        sessions.discard(scene.store, "orchard", scene.session.handle, scene.draft, ADA)


def found_by_mapping(scene: Scene) -> None:
    """A mapping that nobody confirmed finds nothing; confirmed in a draft, nothing yet; published,
    the dataset."""
    assert not scene.finds(concepts=["core:person"])
    scene.open()
    scene.change(confirm("trees", "/fields/maps_to"))
    assert not scene.finds(concepts=["core:person"])
    scene.publish()
    assert scene.finds(concepts=["core:person"])


def answered_by_mapping(scene: Scene) -> None:
    """A pack that refuses a question of a table whose mapping nobody confirmed, and one that
    counts otherwise: of the draft, each answers by the mapping as soon as it is confirmed there;
    of the release, only once it is published."""

    def people(release: str, kind: str) -> Any:
        document = {
            "aibi": "1",
            "dataset": "orchard@draft" if release == "draft" else "orchard",
            "unit": "trees",
            "cohorts": {"c": {"all": [{"kind": kind}]}},
        }
        catalog = catalog_of(scene.world, registry=scene.registry)
        found = answer(catalog, "count_cohort", {"document": document})
        if isinstance(found, list):
            return [one.code for one in found]
        [named] = cast(Any, found).counts
        return named.count.size.numerator

    strict, loose = "guessing.strict", "guessing.loose"
    scene.open()
    unsure = (["guessing.UNCONFIRMED"], people("latest", loose))
    for release in ("draft", "latest"):
        assert (people(release, strict), people(release, loose)) == unsure
    scene.change(confirm("trees", "/fields/maps_to"))
    sure = (people("draft", strict), people("draft", loose))
    assert sure[0] == sure[1] != unsure[1]
    assert (people("latest", strict), people("latest", loose)) == unsure
    scene.publish()
    assert (people("latest", strict), people("latest", loose)) == sure


def imported_again(scene: Scene, rows: int, definition: str | None, of: str = VARIETY) -> Any:
    """The definition ``of`` a descriptor in the release that a re-import published, and its entry's
    status, where the importer gives this one now."""
    scene.registry = guessing(definition)
    scene.reimport(orchard_files(rows))
    return scene.published(of, "/definition")


THE_DATASET = set_("dataset", "/definition", "Statedwords", evidence="A book.")


def published_at_once(scene: Scene) -> None:
    scene.curate(confirm("dataset", "/definition"))
    assert imported_again(scene, 25, "Otherwords", "dataset") == ("Otherwords", "proposed")


def replaced(scene: Scene) -> None:
    """A confirmed value and its confirmation stay where the source gives the same, and are gone
    where it gives another."""
    scene.curate(confirm("dataset", "/definition"))
    assert imported_again(scene, 25, GUESSED, "dataset") == (GUESSED, "asserted")
    assert imported_again(scene, 26, "Otherwords", "dataset") == ("Otherwords", "proposed")


def _compared(scene: Scene, of: str, stated: Json) -> None:
    """What the source gives is compared with what the last import gave, and not with the value
    that stands: a value stated over the import's stays, with its confirmation, while the source
    gives the import's, and one that comes to give the stated value itself ends the confirmation."""
    scene.curate(stated)
    scene.curate(confirm(of, "/definition"), by=BO)
    assert imported_again(scene, 25, GUESSED, of) == ("Statedwords", "asserted")
    assert imported_again(scene, 26, "Statedwords", of) == ("Statedwords", "proposed")
    scene.curate(confirm(of, "/definition"))
    assert imported_again(scene, 27, "Statedwords", of) == ("Statedwords", "asserted")


def kept_over_an_import_s(scene: Scene) -> None:
    _compared(scene, "dataset", THE_DATASET)


def ended(scene: Scene) -> None:
    scene.curate(confirm("dataset", "/definition"))
    assert imported_again(scene, 25, None, "dataset") == (None, None)


def kept_unless_another(scene: Scene) -> None:
    """Of a column, whose value stays where the source gives none (D482)."""
    _compared(scene, VARIETY, STATED)
    assert imported_again(scene, 28, None) == ("Statedwords", "asserted")


def yields(scene: Scene) -> None:
    scene.curate(confirm(VARIETY, "/definition"))
    assert imported_again(scene, 25, "Otherwords") == ("Otherwords", "proposed")


HEIGHT, READ_AS = "trees.height_m", "/fields/datatype"


def _heights(rows: int, write: Callable[[int], str]) -> dict[str, bytes]:
    files = orchard_files(rows)
    header, *lines = files["trees.csv"].decode().splitlines()
    at = header.split(",").index("height_m")
    cells = [line.split(",") for line in lines]
    written = [
        ",".join([*each[:at], write(n), *each[at + 1 :]]) for n, each in enumerate(cells, start=1)
    ]
    return {**files, "trees.csv": "\n".join([header, *written, ""]).encode()}


def kept_as_it_was(scene: Scene) -> None:
    """How a column is read, while its cells are what they were to the importer."""
    assert scene.published(HEIGHT, READ_AS)[0] == "number"
    scene.curate(set_(HEIGHT, READ_AS, "string"))
    scene.reimport(_heights(25, lambda n: str(1.5 + n % 7)))
    assert scene.published(HEIGHT, READ_AS) == ("string", "asserted")


def kept_or_asked_for(scene: Scene) -> None:
    """And once they are not: asked for, nothing published before the answer, and then either."""
    scene.curate(set_(HEIGHT, READ_AS, "string"))
    whole = _heights(26, lambda n: str(n % 20))
    for keeps, stands in ((HEIGHT, ("string", "asserted")), (None, ("number", "proposed"))):
        before = scene.store.resolve("orchard")
        with pytest.raises(ImportRefused, match=f"CURATION_MOVED at /descriptors/{HEIGHT}"):
            scene.reimport(whole)
        assert scene.store.resolve("orchard") == before
        scene.reimport(whole, keeps=keeps, gives_up=None if keeps else HEIGHT)
        assert scene.published(HEIGHT, READ_AS) == stands
        whole = _heights(27, lambda n: str(1.5 + n % 7))


def follows_its_file(scene: Scene) -> None:
    """How the trees' file is read, confirmed, and then with another quote of an operator's."""
    was = scene.published("trees", "/fields/source")[0]
    assert was["parse"]["delimiter"] == ","
    scene.curate(confirm("trees", "/fields/source"))

    def separated(rows: int, by: str) -> dict[str, bytes]:
        files = {**orchard_files(rows)}
        text_ = files["trees.csv"].decode().replace(";", "/").replace(",", by)
        return {**files, "trees.csv": text_.encode()}

    scene.reimport(separated(25, ";"))
    assert scene.published("trees", "/fields/source")[0]["parse"]["delimiter"] == ";"
    now = scene.published("trees", "/fields/source")[0]
    quoted = {**now, "parse": {**now["parse"], "quote": "'"}}
    scene.curate(set_("trees", "/fields/source", quoted))
    scene.reimport(separated(26, "|"))
    found, status = scene.published("trees", "/fields/source")
    assert (found["parse"]["quote"], found["parse"]["delimiter"]) == ("'", "|")
    assert status == "asserted"


def asks_for_what_was_changed(scene: Scene) -> None:
    """The encoding that an operator set, over a file that has a third."""
    was = scene.published("trees", "/fields/source")[0]
    scene.curate(
        set_("trees", "/fields/source", {**was, "parse": {**was["parse"], "encoding": "cp1252"}})
    )
    before = scene.store.resolve("orchard")
    files = orchard_files(25)
    third = {**files, "trees.csv": files["trees.csv"].decode().encode("utf-8-sig")}
    with pytest.raises(ImportRefused, match="CURATION_MOVED at /descriptors/trees"):
        scene.reimport(third)
    assert scene.store.resolve("orchard") == before
    scene.reimport(third, gives_up="trees")
    assert scene.published("trees", "/fields/source")[0]["parse"]["encoding"] == "utf-8-sig"


def stays_or_is_asked_for(scene: Scene) -> None:
    """Words, and a mark that a source comes to give otherwise."""
    stays(scene)
    mark = (VARIETY, "/fields/identifier")
    scene.registry = guessing(None)
    scene.curate(set_(*mark, value=True))
    scene.reimport(orchard_files(28))
    assert scene.published(*mark) == (True, "asserted")


def stays(scene: Scene) -> None:
    """What no import gave, over a source that gives none, and then one."""
    scene.registry = guessing(None)
    scene.reimport(orchard_files(25))
    scene.curate(STATED)
    scene.curate(confirm(VARIETY, "/definition"), by=BO)
    assert imported_again(scene, 26, None) == ("Statedwords", "asserted")
    assert imported_again(scene, 27, "Otherwords") == ("Statedwords", "asserted")


def goes_with_its_column(scene: Scene) -> None:
    """And a key that no import gave, once two rows have the same."""
    key = ("notes", "/fields/primary_key")
    once = {**orchard_files(), "notes.csv": b"tree,note\ntree1,a\ntree1,b\ntree2,b\n"}
    twice = {**orchard_files(), "notes.csv": b"tree,note\ntree1,a\ntree1,a\ntree2,b\n"}
    scene.registry = guessing(None)
    scene.reimport(once)
    assert scene.published(*key) == (None, None)
    scene.curate(set_(*key, ["tree", "note"]))
    with pytest.raises(ImportRefused, match="KEY_NOT_UNIQUE at /descriptors/notes"):
        scene.reimport(twice)
    assert scene.published(*key) == (["tree", "note"], "asserted")
    scene.reimport(twice, gives_up="notes")
    assert scene.published(*key) == (None, None)
    stays(scene)
    files = orchard_files(28)
    header, *rows = files["trees.csv"].decode().splitlines()
    at = header.split(",").index("variety")
    without = [",".join(v for n, v in enumerate(row.split(",")) if n != at) for row in rows]
    names = ",".join(name for name in header.split(",") if name != "variety")
    scene.registry = guessing(None)
    scene.reimport({**files, "trees.csv": "\n".join([names, *without, ""]).encode()})
    manifest = scene.store.resolve("orchard").manifest
    assert VARIETY not in {one.id for one in scene.store.descriptors(manifest)}


def withheld(
    scene: Scene, first: bool, then: bool | None, rows: int, stated: Json | None = None
) -> tuple[Any, str]:
    """The trees' ``withhold_under_k`` confirmed as the importer gave it, or as ``stated`` sets it,
    and what a re-import that gives ``then`` leaves of it."""
    scene.registry = guessing(GUESSED, first)
    scene.reimport(orchard_files(rows))
    scene.curate(stated or confirm("trees", "/fields/withhold_under_k"))
    scene.registry = guessing(GUESSED, then)
    scene.reimport(orchard_files(rows + 1))
    manifest = scene.store.resolve("orchard").manifest
    [trees] = [one for one in scene.store.descriptors(manifest) if one.id == "trees"]
    fields: Any = trees.model_dump(mode="json")["fields"]
    return fields.get("withhold_under_k"), trees.curation["/fields/withhold_under_k"].status


def stays_withheld(scene: Scene) -> None:
    assert withheld(scene, True, False, 25) == (True, "asserted")


def stays_withheld_without_one(scene: Scene) -> None:
    assert withheld(scene, True, None, 25) == (True, "asserted")
    stays_withheld(scene)


def withheld_by_the_source_too(scene: Scene) -> None:
    true = {**remove("trees", "/fields/withhold_under_k"), "op": "set", "value": True}
    assert withheld(scene, False, True, 25, true) == (True, "proposed")
    assert withheld(scene, False, False, 27, true) == (True, "asserted")


def is_withheld(scene: Scene) -> None:
    assert withheld(scene, False, True, 25) == (True, "proposed")


def kept_out(scene: Scene) -> None:
    """The removed value stays out while each import gives it, comes back where one gave none in
    between, and another one comes at once."""
    scene.curate(remove("dataset", "/definition"))
    assert imported_again(scene, 25, GUESSED, "dataset") == (None, None)
    assert imported_again(scene, 26, None, "dataset") == (None, None)
    assert imported_again(scene, 27, GUESSED, "dataset") == (GUESSED, "proposed")


def put_in(scene: Scene) -> None:
    scene.curate(remove("dataset", "/definition"))
    assert imported_again(scene, 25, "Otherwords", "dataset") == ("Otherwords", "proposed")


def stays_out(scene: Scene) -> None:
    """Of a column: whatever is given, and after an import that gave none (D482)."""
    scene.curate(remove(VARIETY, "/definition"))
    for rows, given in ((25, GUESSED), (26, "Otherwords"), (27, None), (28, GUESSED)):
        assert imported_again(scene, rows, given) == (None, None), given
    scene.curate(STATED)
    assert imported_again(scene, 29, GUESSED) == ("Statedwords", "asserted")


def not_kept_out(scene: Scene) -> None:
    """A value that no import gave, removed: the first that one gives stands, be it the same."""
    scene.registry = guessing(None)
    scene.reimport(orchard_files(25))
    scene.curate(STATED)
    scene.curate(remove(VARIETY, "/definition"))
    assert imported_again(scene, 26, None) == (None, None)
    assert imported_again(scene, 27, "Statedwords") == ("Statedwords", "proposed")


def named_by_file(scene: Scene) -> None:
    """A confirmed label is replaced where the file has another name; not where the import names
    the dataset as it is named."""

    def label() -> str:
        manifest = scene.store.resolve("orchard").manifest
        return next(one.label for one in scene.store.descriptors(manifest) if one.id == "dataset")

    assert label() == "orchard"
    scene.curate(confirm("dataset", "/label"))
    scene.reimport(orchard_files(25), "grove", name="orchard")
    assert label() == "orchard"
    scene.reimport(orchard_files(26), "grove")
    assert label() == "grove"


def searched(scene: Scene) -> None:
    """Published without it, the dataset is found by the text no longer; but where it stands
    elsewhere too, by that."""
    scene.curate(STATED)
    assert scene.finds(text="Statedwords")
    scene.open()
    scene.change(remove(VARIETY, "/definition"))
    assert scene.finds(text="Statedwords")
    scene.publish()
    assert not scene.finds(text="Statedwords")
    # Every other column has the guessed words.
    scene.curate(remove("trees.height_m", "/definition"))
    assert scene.finds(text=GUESSED)


def typed_in(scene: Scene) -> None:
    """A text over a value, and one where there is none, each stated by whoever gives it."""
    scene.open()
    for pointer in ("/label", "/definition"):
        scene.change(set_(VARIETY, pointer, "Typedwords"))
        held = scene.held(VARIETY, pointer)
        assert held is not None
        assert held.entry is not None
        assert (held.value, held.entry.status, held.entry.by) == ("Typedwords", "asserted", ADA)
    scene.change(remove(VARIETY, "/definition"))
    scene.change(set_(VARIETY, "/definition", "Otherwords"))
    held = scene.held(VARIETY, "/definition")
    assert held is not None
    assert held.value == "Otherwords"


def kept_as_it_is(*texts: str) -> Callable[[Scene], None]:
    """Each of these is held, and once published served, as it was given."""

    def claim(scene: Scene) -> None:
        for typed in texts:
            scene.open()
            scene.change(set_(VARIETY, "/definition", typed, evidence=typed))
            held = scene.held(VARIETY, "/definition")
            assert held is not None
            assert held.entry is not None
            assert (held.value, held.entry.evidence) == (typed, typed)
            scene.publish()
            assert described(scene, "latest") == (typed, ADA, typed)

    return claim


def described(scene: Scene, release: str) -> tuple[Any, Any, Any]:
    """The variety's definition as a public tool serves it, whose it is and with what evidence."""
    body = {"dataset": "orchard", "column": VARIETY}
    body |= {"release": release} if release != "latest" else {}
    found = scene.asked("describe_column", body)["descriptor"]
    entry = found["curation"]["/definition"]
    return found["definition"], entry["by"], entry.get("evidence")


def seen_by_readers(scene: Scene) -> None:
    before = described(scene, "latest")
    scene.open()
    scene.change(STATED)
    assert described(scene, "draft") == ("Statedwords", ADA, "A book.")
    assert described(scene, "latest") == before
    scene.publish()
    assert described(scene, "latest") == ("Statedwords", ADA, "A book.")


def seen_without_its_evidence(scene: Scene) -> None:
    """Under a smallest count a reader is served the text and the name, and no evidence; an operator
    all three."""
    scene.curate(STATED)
    assert described(scene, "latest") == ("Statedwords", ADA, "A book.")
    scene.curate(set_("dataset", "/fields/disclosure", {"min_cell_count": 5}))
    assert described(scene, "latest") == ("Statedwords", ADA, None)
    scene.open()
    held = scene.held(VARIETY, "/definition")
    assert held is not None
    assert held.entry is not None
    assert held.entry.evidence == "A book."


def the_dataset(scene: Scene) -> tuple[Any, Any, Any]:
    """The latest release's definition of the dataset, whose it is and with what evidence."""
    manifest = scene.store.resolve("orchard").manifest
    [found] = [one for one in scene.store.descriptors(manifest) if one.id == "dataset"]
    entry = found.curation["/definition"]
    return found.definition, entry.by, entry.evidence


# Of the dataset: a text typed on a table or a column stays where the source gives none (D482), and
# the page says "import-yields" of it.


def stays_while_the_source_does(scene: Scene) -> None:
    scene.curate(THE_DATASET)
    assert imported_again(scene, 25, GUESSED, "dataset") == ("Statedwords", "asserted")
    assert the_dataset(scene) == ("Statedwords", ADA, "A book.")


def typed_over(scene: Scene) -> None:
    scene.curate(THE_DATASET)
    assert imported_again(scene, 25, "Otherwords", "dataset") == ("Otherwords", "proposed")


def typed_out(scene: Scene) -> None:
    scene.curate(THE_DATASET)
    assert imported_again(scene, 25, None, "dataset") == (None, None)


def goes_with_its_name(scene: Scene) -> None:
    """The release that the re-import published, with no session of anybody's, has neither."""
    typed_over(scene)
    _, by, evidence = the_dataset(scene)
    assert by != ADA
    assert evidence != "A book."
    # The very text that was typed, from the source: the text stands, and is nobody's statement.
    scene.curate(THE_DATASET)
    assert imported_again(scene, 26, "Statedwords", "dataset") == ("Statedwords", "proposed")


def read_by_the_search(scene: Scene) -> None:
    for at, descriptor in enumerate(("dataset", "trees", VARIETY)):
        for pointer in ("/label", "/definition"):
            before, after = (f"{word}{at}{pointer[1:]}" for word in ("Before", "After"))
            scene.curate(set_(descriptor, pointer, before))
            scene.open()
            scene.change(set_(descriptor, pointer, after))
            assert (scene.finds(text=before), scene.finds(text=after)) == (True, False)
            scene.publish()
            assert (scene.finds(text=before), scene.finds(text=after)) == (False, True)


CLAIMS: Mapping[str, Mapping[str, Callable[[Scene], None]]] = {
    "confirms-field": {
        "its value stays, and is recorded as stated by whoever confirms it": restated,
    },
    "edits": {
        "This is written into the session's draft, and nowhere else: the published release does "
        "not change.": draft_alone,
        "It is published with the rest of the draft, or deleted if the session is discarded.": (
            published_or_deleted
        ),
    },
    "name-replaced": {
        "Somebody stated this value already. Their name is replaced by the one below.": restated,
    },
    "evidence-dropped": {
        "The evidence it has now is not kept.": restated,
    },
    "settles": {
        "This descriptor then counts as settled by one field more.": one_field_more,
        "Analyses may no longer say that they rest on something unconfirmed.": (
            no_longer_unconfirmed
        ),
    },
    "maps": {
        "The catalogue finds the dataset by a mapping's concept only once the mapping is "
        "confirmed and published.": found_by_mapping,
        "A pack can refuse a question, or answer it otherwise, until the mapping is "
        "confirmed: of the draft, it may then answer as soon as this is made.": answered_by_mapping,
    },
    "import-replaces": {
        "A re-import keeps this value and its confirmation as long as its source gives here what "
        "the last import gave.": kept_over_an_import_s,
        "If it gives another value, that may replace this one;": replaced,
        "if it gives none, this one may be removed.": ended,
        "The confirmation then goes too, and what the re-import makes is published at once.": (
            published_at_once
        ),
    },
    "import-yields": {
        "A re-import keeps this value and its confirmation unless its source gives another one "
        "here than the last import gave.": kept_unless_another,
        "That one replaces it, confirmed by nobody, and is published at once.": yields,
    },
    "import-holds": {
        "A re-import keeps this value.": kept_as_it_was,
        "Once its source gives something else here, it asks whether to keep this or to give it up, "
        "and nothing is published until that is answered.": kept_or_asked_for,
    },
    "import-follows": {
        "A re-import takes what its source gives here now, and keeps what an operator has changed "
        "in it.": follows_its_file,
        "Once the source gives something else there, it asks whether to keep that or to give it "
        "up.": asks_for_what_was_changed,
    },
    "import-label": {
        "A dataset's label comes from the name of its file, unless the import gives another.": (
            named_by_file
        ),
    },
    "import-keeps": {
        "A re-import does not replace or end this value, whatever its source gives, without asking "
        "first.": stays_or_is_asked_for,
        "It can end with a table or a column that is no longer in the source.": (
            goes_with_its_column
        ),
    },
    "import-withholds": {
        "A re-import does not end a withhold_under_k that is true, whatever its source gives;": (
            stays_withheld_without_one
        ),
        "its confirmation goes if the source gives true where the last import did not.": (
            withheld_by_the_source_too
        ),
        "Another value than true may be replaced by the source's, and the confirmation "
        "then goes too.": is_withheld,
    },
    "import-returns": {
        "What an import gave here stays out only as long as every re-import gives the same.": (
            kept_out
        ),
        "One that gives another value puts that in, confirmed by nobody, and publishes it"
        " at once.": put_in,
    },
    "import-out": {
        "What an import gave here stays out, whatever the source of a re-import gives, until an "
        "operator sets a value here.": stays_out,
    },
    "import-gives": {
        "The release has nothing here that the last import gave, so nothing keeps the field out "
        "later: a re-import whose source gives a value puts that in, confirmed by nobody, and "
        "publishes it at once.": not_kept_out,
    },
    "search-loses": {
        "Once the draft is published, the catalogue's search no longer finds the dataset by this "
        "text, unless the text stands elsewhere in it too.": searched,
    },
    "sets-field": {"it is given the text below, in place of any value it has now": typed_in},
    "typed-edges": {
        "This text begins or ends with a space, a tab or a line break. That is kept.": (
            kept_as_it_is(" a", "a ", "\ta", "a\t", "\na", "a\n", " a\n")
        ),
    },
    "typed-blank": {
        "This text is nothing but spaces, tabs or line breaks. It is kept as it is.": (
            kept_as_it_is(" ", "\t", "\n", " \t\n ")
        ),
    },
    "typed-spelled": {
        "This text has, as plain characters, what this page writes for a character that may not be "
        "drawn (such as \\u200b). It is kept as those plain characters.": (
            kept_as_it_is("\\u200b", "a\\x00b", "\\U000e0041")
        ),
    },
    "typed-seen": {
        "Whoever is served this descriptor sees this text and the name below: from now on whoever "
        "asks for the draft, and every reader once the draft is published.": seen_by_readers,
    },
    "evidence-seen": {
        "Readers see this evidence too, unless a smallest count applies to what they are served: "
        "then it is left out for them, and operators still see it.": seen_without_its_evidence,
    },
    "import-typed": {
        "A re-import keeps this text as long as its source gives here what the last import gave.": (
            stays_while_the_source_does
        ),
        "If it gives another value, that may replace this text;": typed_over,
        "if it gives none, this text may be removed.": typed_out,
        "Your name and any evidence then go too, and what the re-import makes is published at "
        "once.": goes_with_its_name,
    },
    "search-reads": {
        "Once the draft is published, the catalogue's search reads this text in place of the one "
        "before.": read_by_the_search,
    },
}


@pytest.mark.parametrize(
    ("word", "claim"), [(word, claim) for word, claims in CLAIMS.items() for claim in claims]
)
def test_each_claim_is_so(world: World, orchard: Orchard, word: str, claim: str) -> None:
    CLAIMS[word][claim](Scene(world, orchard()))


OFFERED = {"offered", "statement"}
"""What ``test_removable_fields.py`` holds."""
OF_STATEMENTS = {
    "confirms-whole",
    "names-replaced",
    "evidence-all-dropped",
    "settles-all",
    "joins-elsewhere",
    "import-asks",
    "import-fills",
    "import-stays",
    "import-goes",
}
"""What ``test_statement_imports.py`` holds, by claims as here."""
OF_REMOVALS = {
    "scope-elsewhere",
    "erasure-loses",
    "none-unsaid",
    "search-loses-all",
    "proposals-stay",
    "import-stays-out",
    "import-brings",
    "no-way-back",
}
"""What ``test_removal_words.py`` holds, by claims as here."""
OF_KEYS = {
    "sets-key",
    "sets-no-key",
    "key-rows",
    "key-unit",
    "new-unit",
    "grain-stays",
    "erasure-by-key",
}
"""What ``test_key_words.py`` holds, by claims as here."""


def test_each_sentence_is_its_claims() -> None:
    assert {word: " ".join(claims) for word, claims in CLAIMS.items()} == {
        word: sentence
        for word, sentence in WORDS.items()
        if word not in OFFERED | OF_STATEMENTS | OF_REMOVALS | OF_KEYS
    }
