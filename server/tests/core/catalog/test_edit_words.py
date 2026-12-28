"""What the browser says of a confirmation and of a removal of one field, held to the server (D481).

The confirmation shows what the server's preview says would change, and besides that fixed sentences
of what such an edit does and of who then reads what: ``web/tests/fixtures/edit-words.json``, to
which ``edits.test.tsx`` holds the page word for word. Those on what is hidden by a setting are held
by ``test_disclosure_words.py``, and what a removal is offered of (``offered``) by
``test_removable_fields.py``. This file holds the others: each is, whole, the claims of ``CLAIMS``,
and each claim is met on a store, with what is so before the edit or without it beside what is so
after it, so that a sentence turned round fails.
"""

import json
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from pydantic import TypeAdapter
from tests.core.catalog.test_cohorts import answer, catalog_of
from tests.core.catalog.world import ADA, World, orchard_files

import aibi
from aibi.core.importers.confine import Confinement
from aibi.core.importers.files import FileImporter
from aibi.core.importers.run import reimport_dataset
from aibi.core.schema.curation import ChangeRequest
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.limits import ImportLimits
from aibi.core.schema.operator import DraftSide
from aibi.core.schema.pack_api import ImportOptions, Pack, PackManifest, PackRegistry
from aibi.core.store import sessions
from aibi.core.store.changes import draft_descriptor

Json = dict[str, Any]
Orchard = Callable[..., dict[str, bytes]]

FIXTURE = Path(__file__).resolve().parents[4] / "web" / "tests" / "fixtures" / "edit-words.json"
WORDS: dict[str, str] = json.loads(FIXTURE.read_text(encoding="utf-8"))
BO = "operator:Bo"
GUESSED = "Guessedwords"


class Guessing:
    """The core's file importer, which besides proposes a definition of every column and a mapping
    of the trees, with evidence."""

    def __init__(self, definition: str) -> None:
        self.definition = definition

    def import_source(self, source: Any, options: Any) -> Any:
        result = FileImporter().import_source(source, options)
        return replace(result, descriptors=[self.written(one) for one in result.descriptors])

    def written(self, descriptor: Descriptor) -> Descriptor:
        given: Json = descriptor.model_dump(mode="json")
        entry = {**given["curation"]["/label"], "status": "proposed", "evidence": "A guess."}
        if given["kind"] == "column":
            given["definition"] = self.definition
            given["curation"]["/definition"] = {**entry, "inferred": self.definition}
        if given["id"] == "trees":
            given["fields"]["maps_to"] = MAPPING
            given["curation"]["/fields/maps_to"] = {**entry, "inferred": MAPPING}
        return TypeAdapter[Descriptor](Descriptor).validate_python(given)


MAPPING = {"concept": "core:person", "transform": None}


def guessing(definition: str = GUESSED) -> PackRegistry:
    manifest = PackManifest(
        id="guessing", version="1.0.0", results_version=1, requires_core=">=0.0.1"
    )
    pack = Pack(manifest=manifest, importer=cast(Any, Guessing(definition)))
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
        self, files: Mapping[str, bytes], directory: str = "orchard", name: str | None = None
    ) -> None:
        """The dataset imported again from this directory's files, by the importer as it is now."""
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
        reimport_dataset(*given, registry=self.registry, pack="guessing")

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


def mapping(scene: Scene) -> None:
    """A mapping that nobody confirmed finds nothing; confirmed in a draft, nothing yet; published,
    the dataset."""
    assert not scene.finds(concepts=["core:person"])
    scene.open()
    scene.change(confirm("trees", "/fields/maps_to"))
    assert not scene.finds(concepts=["core:person"])
    scene.publish()
    assert scene.finds(concepts=["core:person"])


def replaced(scene: Scene) -> None:
    """A confirmed value and its confirmation stay where the source gives the same, and are gone
    where it gives another."""
    scene.curate(confirm(VARIETY, "/definition"))
    for rows, definition, kept in ((25, GUESSED, True), (26, "Otherwords", False)):
        scene.registry = guessing(definition)
        scene.reimport(orchard_files(rows))
        scene.open()
        held = scene.held(VARIETY, "/definition")
        assert held is not None
        assert held.entry is not None
        assert (held.entry.status == "asserted") is kept, definition
        assert definition in held.model_dump_json()
        sessions.discard(scene.store, "orchard", scene.session.handle, scene.draft, ADA)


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
        "The evidence it has now is not kept: a confirmation from this page gives none.": restated,
    },
    "settles": {
        "This descriptor then counts as settled by one field more.": one_field_more,
        "Analyses may no longer say that they rest on something unconfirmed.": (
            no_longer_unconfirmed
        ),
    },
    "maps": {
        "The catalogue uses a confirmed mapping alone: once the draft is published, it uses this "
        "one.": mapping,
    },
    "import-replaces": {
        "A re-import whose source gives another value here may replace this one, and its "
        "confirmation with it.": replaced,
        "A dataset's label comes from the name of its file, unless the import gives another.": (
            named_by_file
        ),
    },
    "search-loses": {
        "Once the draft is published, the catalogue's search no longer finds the dataset by this "
        "text, unless the text stands elsewhere in it too.": searched,
    },
}


@pytest.mark.parametrize(
    ("word", "claim"), [(word, claim) for word, claims in CLAIMS.items() for claim in claims]
)
def test_each_claim_is_so(world: World, orchard: Orchard, word: str, claim: str) -> None:
    CLAIMS[word][claim](Scene(world, orchard()))


def test_each_sentence_is_its_claims() -> None:
    assert {word: " ".join(claims) for word, claims in CLAIMS.items()} == {
        word: sentence for word, sentence in WORDS.items() if word != "offered"
    }
