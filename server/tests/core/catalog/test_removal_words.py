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
from functools import partial
from typing import Any, Literal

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
    ORIGINS,
    OTHERS,
    REL,
    TALL,
    Gives,
    Stated,
    files_,
    packs,
)
from tests.core.catalog.world import ADA, World, ticking_clock
from tests.core.engine.read_out import line, publish

from aibi.core.catalog.service import Catalog
from aibi.core.catalog.tools import BY_NAME, call
from aibi.core.engine import build
from aibi.core.importers.errors import ImportRefused
from aibi.core.schema.curation import ChangeRequest, ProposalInput
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.operator import EditsPreviewRequest
from aibi.core.schema.refusals import RefusalCode
from aibi.core.store import sessions
from aibi.core.store.changes import draft_descriptor, edits_preview
from aibi.core.store.edits import EditRefused
from aibi.core.store.erasure import erase
from aibi.core.store.proposals import propose_descriptor
from aibi.core.store.store import Store, StoreRefused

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


def asked_once_its_scope_is_gone(world: World) -> None:
    """A number beside a scope that lists the values it is complete for: its greatest is refused
    with the coverage, as open and not as hidden, and answered without it."""
    made, path = line(["down", "down"], 0)
    publish(world.store, "line", made)
    column = {"column": "t2.n", "via": path, "aggregate": "max", "bins": [0, 1]}
    view = {"analysis": "summary.distribution", "cohorts": ["c"], "params": {"columns": [column]}}
    workers = Kept()

    def asked(floor: int | None) -> Any:
        given: dict[str, Any] = {} if floor is None else {"floor": floor}
        catalog = Catalog(world.store, workers=workers, registry=None, **given)
        cohorts = {"c": {"all": []}}
        document = {"aibi": "1", "dataset": "line@draft", "unit": "t0", "cohorts": cohorts}
        body = json.dumps({"document": {**document, "views": [view]}}).encode()
        found = call(catalog, BY_NAME["run_analysis"], body)
        return {str(one.code) for one in found} if isinstance(found, list) else "answered"

    opened = sessions.open_session(world.store, "line", ADA)
    edit = ChangeRequest.model_validate({"edits": [gone("cov:t1.r0")]})
    try:
        assert [asked(floor) for floor in (None, 2)] == [{"OPEN_SCOPE"}] * 2
        sessions.change(world.store, "line", opened.handle, opened.draft, edit, ADA)
        assert [asked(floor) for floor in (None, 2)] == ["answered"] * 2
    finally:
        workers.stop()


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


def proposed(scene: Stated, at: str, pointer: str, value: Any) -> int:
    given_ = {"descriptor": at, "pointer": pointer, "value": value, "evidence": "Why"}
    proposal = ProposalInput.model_validate(given_)
    return propose_descriptor(scene.store, "orchard", proposal, "agent:x", registry=scene.registry)


def body_of(scene: Stated, at: str) -> Json:
    """All that is said of one in the latest release, without who said it."""
    held = scene.of(at)
    assert held is not None
    body = {"kind": REMOVED[at], "id": at, "label": held.label, "definition": held.definition}
    return {**body, "fields": held.fields.model_dump(mode="json", exclude_unset=True)}


def open_ones_stay(world: World) -> None:
    scene = given(world)
    made = {at: proposed(scene, at, "/definition", "Proposed") for at in REMOVED}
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


def one_of_the_whole_puts_it_back(world: World) -> None:
    """Beside one of a field of it, which is refused still: by the edit of D467, which the page
    sends."""
    scene = given(world)
    for at in REMOVED:
        body = body_of(scene, at)
        field = proposed(scene, at, "/definition", "Proposed")
        whole = proposed(scene, at, "", {**body, "label": "Proposed whole"})
        scene.open()
        scene.change(gone(at))
        with pytest.raises(EditRefused):
            scene.change({"op": "accept", "proposal": field})
        scene.change({"op": "accept", "proposal": whole})
        held = scene.held(at, "/label")
        assert held is not None
        assert held.value == "Proposed whole"
        sessions.discard(scene.store, "orchard", scene.session.handle, scene.draft, ADA)


def erased_no_further(world: World) -> None:
    """A tree is erased whose harvests a re-import has left: refused while the release that led to
    them is published, and done once it is withdrawn, with its harvests there. The relationship is
    removed in the release between."""
    for withdrawn in (False, True):
        inner = World(world.root / f"erased{withdrawn}", Store(world.root / f"e{withdrawn}"))
        inner.store.clock = ticking_clock()
        try:
            scene = given(inner)
            scene.curate(gone(REL))
            files = files_(25)
            kept = [one for one in files["trees.csv"].splitlines() if not one.startswith(b"tree2,")]
            files["trees.csv"] = b"\n".join(kept)
            scene.registry = packs("none", GIVEN, ids=REMOVED)
            scene.reimport(files)
            if withdrawn:
                inner.store.withdraw("orchard", 1, ADA)
                done = erase(inner.store, "orchard", "trees", ["tree2"], ADA)
                assert (done.withdrawn, done.redacted) == ((2,), True)
            else:
                with pytest.raises(StoreRefused) as refused:
                    erase(inner.store, "orchard", "trees", ["tree2"], ADA)
                assert refused.value.refusal.code == RefusalCode.ERASURE_BLOCKED
            left = {"kind": "value", "column": "harvests.tree_id", "values": ["tree2"]}
            document = {
                "aibi": "1",
                "dataset": "orchard",
                "unit": "harvests",
                "cohorts": {"c": {"all": [left]}},
            }
            [found] = scene.asked("count_cohort", {"document": document})["counts"]
            assert found["count"]["population"]["n_true"] > 0
        finally:
            inner.store.close()


Wanted = Literal["out", "asked", "in"]
AFTER: Mapping[str, Mapping[Sequence[Gives], Wanted]] = {
    # "A re-import does not put it back, whatever its source gives, unless an operator gives its
    # removal up. It may ask about that, and publishes nothing until it is answered."
    "given": {
        ("the same",): "out",
        ("other words",): "out",
        ("other words", "the same"): "out",
        ("another statement",): "asked",
        ("none",): "out",
        ("none", "the same"): "asked",
    },
    # "The last import did not give it, so nothing keeps it out later: a re-import whose source
    # gives it can put it in, confirmed by nobody, and publish it at once."
    "own": {
        ("the same",): "in",
        ("other words",): "in",
        ("another statement",): "in",
        ("none",): "out",
        ("none", "the same"): "in",
    },
    "kept": {("the same",): "in", ("another statement",): "in"},
}
"""By where it is from: given by the last import, an operator's own, or given once, confirmed, and
kept over a source that gave none (D482)."""


def each_way(claim: Callable[[World], None], world: World, name: str) -> None:
    """A claim in a store of its own."""
    inner = World(world.root / name, Store(world.root / f"s{name}"))
    inner.store.clock = ticking_clock()
    try:
        claim(inner)
    finally:
        inner.store.close()


def imported_again(*origins: str) -> Callable[[World], None]:
    """Each way, of each kind, one dataset a way. What the answer keeps out is out after it."""

    def claim(world: World) -> None:
        for origin in origins:
            for n, (gives, wanted) in enumerate(AFTER[origin].items()):
                # One question is answered at a time.
                groups = [[at] for at in REMOVED] if origin == "kept" else [[*REMOVED]]
                for m, ats in enumerate(groups):
                    again = partial(_again, origin=origin, ats=ats, gives=gives, wanted=wanted)
                    each_way(again, world, f"{origin}{n}{m}")

    return claim


def comes_back(world: World) -> None:
    """It does, but for a coverage whose relationship is kept out: that one is dropped."""
    imported_again("own", "kept")(world)

    def of_one_kept_out(inner: World) -> None:
        scene = given(inner, "none")
        scene.curate(
            {
                "op": "put",
                "descriptor": {"kind": "coverage", "id": COV, **MINE, "fields": FIELDS[COV]},
            }
        )
        assert not says_given(scene, COV)
        scene.curate(gone(COV))
        scene.curate(gone("rel:trees.site_id"))
        scene.registry = packs("the same", GIVEN, ids=REMOVED)
        scene.reimport(files_(30))
        assert (scene.of("rel:trees.site_id"), scene.of(COV)) == (None, None)

    each_way(of_one_kept_out, world, "out")


def says_given(scene: Stated, at: str) -> bool:
    """What the page reads to choose between the two sentences."""
    scene.open()
    fields = draft_descriptor(scene.store, "orchard", scene.draft, at).fields
    sessions.discard(scene.store, "orchard", scene.session.handle, scene.draft, ADA)
    entries = [one.held.entry for one in fields if one.held is not None]
    return any(one is not None and one.inferred is not None for one in entries)


def asked_about(scene: Stated, files: Mapping[str, bytes]) -> set[str]:
    """What a re-import asks about, with nothing published."""
    release = scene.store.resolve("orchard")
    with pytest.raises(ImportRefused) as refused:
        scene.reimport(files)
    assert {found.code for found in refused.value.refusals} == {RefusalCode.CURATION_MOVED}
    assert scene.store.resolve("orchard") == release
    return {str(found.path).split("/")[2] for found in refused.value.refusals}


def _again(
    world: World, origin: str, ats: Sequence[str], gives: Sequence[Gives], wanted: Wanted
) -> None:
    scene = given(world, "none" if origin == "own" else "the same")
    for at in ats:
        if origin == "own":
            put = {"kind": REMOVED[at], "id": at, **MINE, "fields": FIELDS[at]}
            scene.curate({"op": "put", "descriptor": put})
        if origin == "kept":
            scene.curate({"op": "confirm", "descriptor": at})
            scene.registry = packs("none", GIVEN, ids=REMOVED)
            scene.reimport(files_(25), keeps=at)
        assert says_given(scene, at) is (origin == "given")
        scene.curate(gone(at))
        assert scene.of(at) is None
    for n, one in enumerate(gives, 26):
        scene.registry = packs(one, OTHERS if one == "other words" else GIVEN, ids=REMOVED)
        release = scene.store.resolve("orchard")
        if wanted == "asked" and n == 25 + len(gives):
            assert asked_about(scene, files_(n)) == set(ats)
            return
        scene.reimport(files_(n))
        assert scene.store.resolve("orchard") != release
    for at in ats:
        held = scene.of(at)
        assert (held is not None) is (wanted == "in"), (at, gives)
        if held is not None:
            assert {entry.status for entry in held.curation.values()} == {"proposed"}


BESIDE: Mapping[str, Json] = {EP: ORIGINS, TALL: {"completeness": "partial"}}
"""What of each hides nothing and is no word (``curated.ALIKE``)."""


def never_unasked(world: World) -> None:
    """In each way of ``AFTER``; where the source gives another ``time_origin`` or
    ``completeness`` alone, which asks nothing; of a coverage whose relationship leads to another
    table, which is asked about though the source gives the same of it; and once it is given up,
    by itself or with a table that is gone, it is put in."""
    imported_again("given")(world)

    def origins(inner: World) -> None:
        scene = given(inner)
        for at in BESIDE:
            scene.curate(gone(at))
        scene.registry = packs("the same", GIVEN, ids=REMOVED, beside=BESIDE)
        scene.reimport(files_(25))
        assert [scene.of(at) for at in BESIDE] == [None] * len(BESIDE)

    def led_elsewhere(inner: World) -> None:
        scene = given(inner)
        scene.curate(gone(COV))
        files = files_(25)
        files["plots.csv"] = files["sites.csv"].replace(b"site_id", b"plot_id")
        files["sites.csv"] = b"site_id,name\nsite8,Far\nsite9,Farther\n"
        assert asked_about(scene, files) == {COV}

    def given_up(inner: World) -> None:
        for n, at in enumerate(REMOVED):
            each_way(partial(answered, at), inner, f"up{n}")

    def answered(at: str, inner: World) -> None:
        scene = given(inner)
        scene.curate(gone(at))
        scene.registry = packs("another statement", GIVEN, ids=REMOVED)
        scene.reimport(files_(25), gives_up=at)
        assert scene.of(at) is not None

    def with_its_table(inner: World) -> None:
        scene = given(inner)
        scene.curate(gone(REL))
        files = files_(25)
        del files["harvests.csv"]
        scene.registry = packs("none", GIVEN, ids=REMOVED)
        assert asked_about(scene, files) == {"harvests"}
        scene.reimport(files, gives_up="harvests")
        scene.registry = packs("the same", GIVEN, ids=REMOVED)
        scene.reimport(files_(26))
        assert scene.of(REL) is not None

    for n, claim in enumerate((origins, led_elsewhere, given_up, with_its_table)):
        each_way(claim, world, f"corner{n}")


def asks_first(world: World) -> None:
    """The same, asked of each kind once (``asked_about``)."""
    scene = given(world)
    for at in REMOVED:
        scene.curate(gone(at))
    scene.registry = packs("another statement", GIVEN, ids=REMOVED)
    assert asked_about(scene, files_(25)) == set(REMOVED)


def written_anew(world: World) -> None:
    """From a file of all of it, as ``aibi session put`` sends it."""
    scene = given(world)
    for at in REMOVED:
        body = body_of(scene, at)
        scene.curate(gone(at))
        assert scene.of(at) is None
        scene.curate({"op": "put", "descriptor": body})
        assert body_of(scene, at) == body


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
        "refused, answered otherwise, or answered where they were refused, afterwards.": (
            scope_looked_up_through_it
        ),
    },
    "erasure-loses": {
        "Once every release that declares it is withdrawn, an erasure no longer follows it: rows "
        "that it alone leads to stay, and nothing says so.": erased_no_further,
    },
    "none-unsaid": {
        "Without it, that no row is there does not mean that there is none: answers over its "
        "relationship can change, whether or not a smallest count applies.": (
            no_row_is_no_longer_none
        ),
        "A question that its scope alone kept from being answered may be answered.": (
            asked_once_its_scope_is_gone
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
        "One that proposes the whole descriptor can still be accepted, and puts it back.": (
            one_of_the_whole_puts_it_back
        ),
    },
    "import-stays-out": {
        "A re-import does not put it back, whatever its source gives, unless an operator gives its "
        "removal up.": never_unasked,
        "It may ask about that, and publishes nothing until it is answered.": asks_first,
    },
    "import-brings": {
        "The last import did not give it, so nothing keeps it out later: a re-import whose source "
        "gives it can put it in, confirmed by nobody, and publish it at once.": comes_back,
    },
    "no-way-back": {
        "Otherwise this page cannot write it anew.": by_the_page_s_edits,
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
