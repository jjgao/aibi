"""What the browser says of the removal of a whole descriptor from a draft (D487), held to the
server.

The confirmation lists what the server's preview says would go, and what it changes of what is
hidden (``test_disclosure_words.py``, and ``tests/core/domain/test_removals_domain.py`` for what it
names). Besides, it says by fixed sentences what no list of the descriptor's own members tells. Each
is, whole, the claims of ``CLAIMS``, and each claim is met on a store, before the removal beside
after it, so that a sentence turned round fails. What a re-import does is asked of each of the four
kinds that the page removes, given by an import or by an operator, and of each thing that a source
can give of it next (``AFTER``, by hand from the sentences).
"""

import json
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import pytest
from tests.core.catalog.test_disclosure_fields import Kept
from tests.core.catalog.test_edit_words import OF_REMOVALS, WORDS, confirm, set_
from tests.core.catalog.test_statement_imports import (
    COV,
    EP,
    FIELDS,
    GIVEN,
    IDS,
    MINE,
    OTHERS,
    TALL,
    Gives,
    Stated,
    files_,
    packs,
)
from tests.core.catalog.world import ADA, World, ticking_clock
from tests.core.engine.read_out import publish

from aibi.core.catalog.service import Catalog
from aibi.core.catalog.tools import BY_NAME, call
from aibi.core.engine import build
from aibi.core.importers.errors import ImportRefused
from aibi.core.schema.curation import ChangeRequest, ProposalInput
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.operator import EditsPreviewRequest
from aibi.core.schema.refusals import RefusalCode
from aibi.core.store import sessions
from aibi.core.store.changes import edits_preview
from aibi.core.store.edits import EditRefused
from aibi.core.store.proposals import propose_descriptor
from aibi.core.store.store import Store

Json = dict[str, Any]
REMOVED = {**IDS, TALL: "column"}
"""One of each kind that the page removes."""


def gone(at: str) -> Json:
    """The edit that the page sends."""
    return {"op": "remove_descriptor", "descriptor": at}


def given(world: World, gives: Gives = "the same") -> Stated:
    return Stated(world, packs(gives, GIVEN, ids=REMOVED))


def counted(store: Store, workers: Kept, dataset: str, rows: str) -> Any:
    """How many loans have no row of ``rows``, and for how many it is not known; or the codes of
    the refusal."""
    none = {"not": {"kind": "exists", "table": rows}}
    document = {
        "aibi": "1",
        "dataset": dataset,
        "unit": "loans",
        "cohorts": {"c": {"all": [none]}},
    }
    catalog = Catalog(store, workers=workers, registry=None)
    found = call(catalog, BY_NAME["count_cohort"], json.dumps({"document": document}).encode())
    if isinstance(found, list):
        return [str(one.code) for one in found]
    [cohort] = json.loads(found.model_dump_json())["counts"]
    return cohort["count"]["population"]["n_true"], cohort["count"]["population"]["n_unknown"]


def lent(*more: Descriptor) -> list[Descriptor]:
    """Loans of books, and notes of the loans of which a coverage says that they are complete for
    the loans of some books. It names the column of the books, and no path there."""
    scope = {"kind": "value", "column": "books.genre", "values": ["v0"]}
    return [
        build.dataset(),
        build.table("books", ["id"]),
        build.column("books.id", "string"),
        build.column("books.genre", "category"),
        build.table("loans", ["id"]),
        *(build.column(f"loans.{name}", "string") for name in ("id", "book", "other")),
        build.table("notes", ["id"]),
        *(build.column(f"notes.{name}", "string") for name in ("id", "loan")),
        build.relationship("loans", ["book"], "books", ["id"], role="lent"),
        build.relationship("notes", ["loan"], "loans", ["id"], role="of"),
        build.coverage("rel:notes.of", "all", parent_scope=scope),
        *more,
    ]


def scope_looked_up_through_it(world: World) -> None:
    """The preview of each removal is refused for nothing and names no coverage. Without the only
    path to the books the question is refused, which was answered; without one of two it is
    answered, which was refused."""
    wanted = build.relationship("loans", ["other"], "books", ["id"], role="wanted")
    workers = Kept()
    try:
        for name, made, removed, before, after in (
            ("one", lent(), "rel:loans.lent", (0, 0), ["NO_PATH"]),
            ("two", lent(wanted), "rel:loans.wanted", ["AMBIGUOUS_PATH"], (0, 0)),
        ):
            publish(world.store, name, made)
            opened = sessions.open_session(world.store, name, ADA)
            asked = ChangeRequest.model_validate({"edits": [gone(removed)]})
            shown = EditsPreviewRequest.model_validate(
                {"draft": opened.draft, "edits": [gone(removed)]}
            )
            told = edits_preview(world.store, name, opened.draft, shown.edits, ADA)
            assert {one.descriptor for one in told.changes} == {removed}
            assert told.disclosure.counting == [removed]
            assert counted(world.store, workers, name, "notes") == before
            sessions.change(world.store, name, opened.handle, opened.draft, asked, ADA)
            assert counted(world.store, workers, f"{name}@draft", "notes") == after
    finally:
        workers.stop()


def no_row_is_no_longer_none(world: World) -> None:
    """Sites with no tree planted since 2030: with the coverage, all six; without it, that is not
    known. And so it is where a smallest count applies."""
    scene = given(world)
    files = files_(25)
    files["sites.csv"] += b"".join(b"site%d,Field\n" % n for n in range(3, 7))
    scene.reimport(files)
    young = [{"kind": "value", "column": "trees.planted", "op": ">", "value": "2030-01-01"}]
    barren = {"all": [{"not": {"kind": "exists", "table": "trees", "where": young}}]}

    def sites(release: str) -> tuple[Any, Any]:
        document = {"aibi": "1", "dataset": release, "unit": "sites", "cohorts": {"c": barren}}
        [found] = scene.asked("count_cohort", {"document": document})["counts"]
        said = found["count"]["population"]
        return said.get("n_true"), said.get("n_unknown")

    for k in (None, 2):
        if k is not None:
            scene.curate(set_("dataset", "/fields/disclosure", {"min_cell_count": k}))
        scene.open()
        before = sites("orchard@draft")
        scene.change(gone(COV))
        assert (before, sites("orchard"), sites("orchard@draft")) == ((6, 0), (6, 0), (0, 6))
        sessions.discard(scene.store, "orchard", scene.session.handle, scene.draft, ADA)


def found_no_more(world: World) -> None:
    """By its id, its label, a column's definition, and a concept confirmed of it; and by a text
    that another has too, still."""
    scene = given(world)
    texts = {
        at: {"/label": f"Label{n}", "/definition": f"Words{n}"} for n, at in enumerate([TALL, EP])
    }
    scene.curate(
        *(set_(at, pointer, text) for at, two in texts.items() for pointer, text in two.items()),
        set_("trees.variety", "/definition", "Words0 and more"),
        set_(TALL, "/fields/maps_to", {"concept": "core:sex", "transform": None}),
        confirm(EP, "/fields/maps_to"),
    )
    by: dict[str, list[Json]] = {
        TALL: [{"text": TALL}, {"text": "Label0"}, {"concepts": ["core:sex"]}],
        EP: [{"text": EP}, {"text": "Label1"}, {"concepts": ["guessing:felling"]}],
    }
    for at, filters in by.items():
        assert [scene.finds(**one) for one in filters] == [True] * len(filters)
        scene.open()
        scene.change(gone(at))
        assert [scene.finds(**one) for one in filters] == [True] * len(filters)
        scene.publish()
        assert [scene.finds(**one) for one in filters] == [False] * len(filters)
    assert scene.finds(text="Words0")
    scene.curate(set_("trees.variety", "/definition", "Other"))
    assert not scene.finds(text="Words0")


def open_ones_stay(world: World) -> None:
    scene = given(world)

    def propose(at: str, **proposed: Any) -> int:
        proposal = ProposalInput.model_validate(
            {"descriptor": at, "pointer": "/definition", "evidence": "Why", **proposed}
        )
        return propose_descriptor(
            scene.store, "orchard", proposal, "agent:x", registry=scene.registry
        )

    made = {at: propose(at, value="Proposed") for at in REMOVED}
    for at, proposal in made.items():
        scene.open()
        scene.change(gone(at))
        open_now = {one.id for one in scene.store.db.proposals("orchard", status="open")}
        assert open_now == {*made.values()}
        with pytest.raises(EditRefused) as refused:
            scene.change({"op": "accept", "proposal": proposal})
        assert [one.code for one in refused.value.refusals] == [RefusalCode.UNKNOWN_DESCRIPTOR]
        sessions.discard(scene.store, "orchard", scene.session.handle, scene.draft, ADA)
        # Where the draft holds it, the same is accepted.
        scene.open()
        scene.change({"op": "accept", "proposal": proposal})
        sessions.discard(scene.store, "orchard", scene.session.handle, scene.draft, ADA)


AFTER: Mapping[str, Mapping[Sequence[Gives], str]] = {
    # "A re-import keeps it out while its source gives of it what the last import gave, or other
    # words alone. Once the source gives it otherwise, the re-import asks whether to keep it out,
    # and nothing is published until that is answered."
    "import-stays-out": {
        ("the same",): "out",
        ("other words",): "out",
        ("other words", "the same"): "out",
        ("another statement",): "asked",
        ("none",): "out",
        ("none", "the same"): "asked",
    },
    # "No import gave it, so nothing keeps it out later: a re-import whose source gives it puts it
    # in, confirmed by nobody, and publishes it at once."
    "import-brings": {
        ("the same",): "in",
        ("other words",): "in",
        ("another statement",): "in",
        ("none",): "out",
        ("none", "the same"): "in",
    },
}


def imported_again(word: str) -> Callable[[World], None]:
    """Each way, of each kind, one dataset a way. What the answer keeps out is out after it."""

    def claim(world: World) -> None:
        own = word == "import-brings"
        for number, (gives, wanted) in enumerate(AFTER[word].items()):
            inner = World(world.root / f"{word}{number}", Store(world.root / f"s{number}"))
            inner.store.clock = ticking_clock()
            try:
                _again(inner, own, gives, wanted)
            finally:
                inner.store.close()

    return claim


def _again(world: World, own: bool, gives: Sequence[Gives], wanted: str) -> None:
    scene = given(world, "none" if own else "the same")
    for at, kind in REMOVED.items():
        if own:
            put = {"kind": kind, "id": at, **MINE, "fields": FIELDS[at]}
            scene.curate({"op": "put", "descriptor": put})
        scene.curate(gone(at))
        assert scene.of(at) is None
    for n, one in enumerate(gives, 25):
        scene.registry = packs(one, OTHERS if one == "other words" else GIVEN, ids=REMOVED)
        release = scene.store.resolve("orchard")
        if wanted == "asked" and n == 24 + len(gives):
            with pytest.raises(ImportRefused) as refused:
                scene.reimport(files_(n))
            assert {found.code for found in refused.value.refusals} == {RefusalCode.CURATION_MOVED}
            asked = {str(found.path).split("/")[2] for found in refused.value.refusals}
            assert asked == set(REMOVED)
            assert scene.store.resolve("orchard") == release
            return
        scene.reimport(files_(n))
        assert scene.store.resolve("orchard") != release
    for at in REMOVED:
        held = scene.of(at)
        assert (held is not None) is (wanted == "in"), (at, gives)
        if held is not None:
            assert {entry.status for entry in held.curation.values()} == {"proposed"}


def written_anew(world: World) -> None:
    """From a file of all of it, as ``aibi session put`` sends it."""
    scene = given(world)
    for at, kind in REMOVED.items():
        before = scene.of(at)
        assert before is not None
        body = {"kind": kind, "id": at, "label": before.label, "definition": before.definition}
        body["fields"] = before.fields.model_dump(mode="json", exclude_unset=True)
        scene.curate(gone(at))
        assert scene.of(at) is None
        scene.curate({"op": "put", "descriptor": body})
        after = scene.of(at)
        assert after is not None
        assert (after.label, after.definition, after.fields) == (
            before.label,
            before.definition,
            before.fields,
        )


def undone_with_all_else(world: World) -> None:
    scene = given(world)
    for at in REMOVED:
        before = scene.of(at)
        scene.open()
        scene.change(set_("trees.variety", "/definition", "Otherwise"))
        scene.change(gone(at))
        sessions.discard(scene.store, "orchard", scene.session.handle, scene.draft, ADA)
        assert scene.of(at) == before
        scene.open()
        assert {one.id for one in scene.store.descriptors(scene.draft)} > {at}
        held = scene.held("trees.variety", "/definition")
        assert held is None or held.value != "Otherwise"
        sessions.discard(scene.store, "orchard", scene.session.handle, scene.draft, ADA)


def by_the_page_s_edits(world: World) -> None:
    """A text or a confirmation, which the page sends, is refused of what the draft does not
    hold."""
    scene = given(world)
    for at in REMOVED:
        scene.open()
        scene.change(gone(at))
        for edit in (set_(at, "/label", "Anew"), {"op": "confirm", "descriptor": at}):
            with pytest.raises(EditRefused) as refused:
                scene.change(edit)
            assert [one.code for one in refused.value.refusals] == [RefusalCode.UNKNOWN_DESCRIPTOR]
        sessions.discard(scene.store, "orchard", scene.session.handle, scene.draft, ADA)


CLAIMS: Mapping[str, Mapping[str, Callable[[World], None]]] = {
    "scope-elsewhere": {
        "Questions over a coverage whose scope is looked up through this relationship may be "
        "refused, or answered otherwise, afterwards.": scope_looked_up_through_it,
    },
    "none-unsaid": {
        "Without it, that no row is there does not mean that there is none: answers over its "
        "relationship can change, whether or not a smallest count applies.": (
            no_row_is_no_longer_none
        ),
    },
    "search-loses-all": {
        "Once the draft is published, the catalogue's search no longer finds the dataset by this "
        "descriptor's id, by its label, by a column's definition or by a concept confirmed of it, "
        "unless these stand elsewhere in it too.": found_no_more,
    },
    "proposals-stay": {
        "Open proposals about it stay open. While the draft does not hold it, one about a field of "
        "it is refused if it is accepted.": open_ones_stay,
    },
    "import-stays-out": {
        "A re-import keeps it out while its source gives of it what the last import gave, or other "
        "words alone. Once the source gives it otherwise, the re-import asks whether to keep it "
        "out, and nothing is published until that is answered.": imported_again("import-stays-out"),
    },
    "import-brings": {
        "No import gave it, so nothing keeps it out later: a re-import whose source gives it puts "
        "it in, confirmed by nobody, and publishes it at once.": imported_again("import-brings"),
    },
    "no-way-back": {
        "This page cannot write it anew.": by_the_page_s_edits,
        "The command line can, from a file that says all of it.": written_anew,
        "A discard of the session undoes the removal, and every other change in its draft too.": (
            undone_with_all_else
        ),
    },
}


@pytest.mark.parametrize(
    ("word", "claim"), [(word, claim) for word, claims in CLAIMS.items() for claim in claims]
)
def test_each_claim_is_so(world: World, word: str, claim: str) -> None:
    CLAIMS[word][claim](world)


def test_each_sentence_is_its_claims() -> None:
    assert {word: " ".join(claims) for word, claims in CLAIMS.items()} == {
        word: WORDS[word] for word in OF_REMOVALS
    }
