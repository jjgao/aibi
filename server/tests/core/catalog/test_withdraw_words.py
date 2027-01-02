"""The sentences of a withdrawal (SPEC D490; ``web/tests/fixtures/disclosure-words.json``), each
held to real stores, and what the preview names of the words that come back (``described``).
``test_disclosure_words.py`` holds what it says of numbers, and every phrase's place in its
sentence.

**The words** are those of ``test_disclosure_fields.py``, read from the models: every case, each
word of each kind alone and a confirmation alone are published by a session, and the release is then
withdrawn. The oracle is the descriptors that ``describe_dataset`` and ``describe_column`` serve
before and after, whole.

Mutants: curation left out of ``described``; the words of one kind; a descriptor that may be counted
otherwise, or that one release alone has, left out; a member of a descriptor that no curation
tells of left out; the notes' reports, or the releases between, not compared; a table whose cells
differ left to the session's rule; what each sentence says, turned round.
"""

import json
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import pytest
from tests.core.catalog.test_disclosure_fields import (
    ANYWHERE,
    BASE,
    COVER,
    DIRECT,
    EVERY,
    KINDS,
    LINK,
    REGISTRY,
    WORDS,
    Case,
    Json,
    covered,
    curated,
    cut,
    fields_of_the_models,
    files,
    gone,
    rewrite,
    set_,
    values,
)
from tests.core.catalog.world import ADA, World, orchard_files, ticking_clock
from tests.core.surfaces import surfaces

from aibi.core.importers.errors import ImportRefused
from aibi.core.importers.run import ImportOptions, import_dataset
from aibi.core.schema.curation import ProposalInput
from aibi.core.schema.limits import ImportLimits
from aibi.core.schema.operator import WithdrawPreview
from aibi.core.schema.refusals import Refusal
from aibi.core.store import changes, sessions
from aibi.core.store.changes import withdraw_preview
from aibi.core.store.erasure import Erased, erase
from aibi.core.store.proposals import propose_descriptor
from aibi.core.store.store import Store, StoreRefused


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    (tmp_path / "imports").mkdir()
    made = Store(tmp_path / "data", clock=ticking_clock())
    yield World(tmp_path, made)
    made.close()


def refused(asked: Any, *given: Any, **named: Any) -> Refusal:
    with pytest.raises((StoreRefused, ImportRefused)) as error:
        asked(*given, **named)
    if isinstance(error.value, StoreRefused):
        return error.value.refusal
    [found] = error.value.refusals
    return found


def latest(store: Store, dataset: str) -> str:
    found = store.latest(dataset)
    assert found is not None
    return found.manifest


# --- The words that come back ---------------------------------------------------------------------

ONE_OF = {
    "dataset": "dataset",
    "table": "trees",
    "column": "trees.variety",
    "relationship": LINK,
    "coverage": COVER,
    "endpoint": "ep:felled",
}


def alone() -> Iterator[Case]:
    """Each word of each kind by itself, and each kind's entries confirmed as they are."""
    for (of, name), value in WORDS.items():
        for kind, one in ONE_OF.items():
            if of not in (kind, ANYWHERE):
                continue
            edit = (
                rewrite(one, provenance=value)
                if name == "provenance"
                else set_(one, f"/{name}" if of == ANYWHERE else name, value)
            )
            yield Case(f"{one} {name}", frozenset({(of, name)}), frozenset(), (edit,))
    # What a session wrote is confirmed already, so an importer's alone.
    for one in ("dataset", "harvests", "harvests.by"):
        edit = {"op": "confirm", "descriptor": one}
        yield Case(f"{one} confirmed", frozenset(), frozenset(), (edit,))


Spoken = dict[str, Json]


def spoken(store: Store, dataset: str) -> tuple[Spoken, Json]:
    """Every descriptor that the two descriptions serve, whole but for its version, by its id; and
    what else ``describe_dataset`` says of its analyses."""
    found: Spoken = {}
    names: list[str] = []
    answers = surfaces(store, REGISTRY, dataset, None)
    for name, served in answers.items():
        if name.startswith("column "):
            one = json.loads(served)["descriptor"]
            found[one["id"]] = one
            names.append(one["id"])
    whole = json.loads(answers["describe_dataset"])
    inner = [whole["descriptor"], *(table["descriptor"] for table in whole["tables"])]
    for one in (*inner, *whole["relationships"], *whole["coverage"], *whole["endpoints"]):
        found[one["id"]] = one
    listed = [column["id"] for table in whole["tables"] for column in table["columns"]]
    assert sorted(listed) == sorted(names)
    return (
        {name: {k: v for k, v in one.items() if k != "version"} for name, one in found.items()},
        whole["applicable_analyses"],
    )


def unsourced(found: Spoken) -> Spoken:
    """The descriptors without the evidence of their entries."""
    return {
        name: {
            **one,
            "curation": {
                at: {k: v for k, v in entry.items() if k != "evidence"}
                for at, entry in one["curation"].items()
            },
        }
        for name, one in found.items()
    }


Served = tuple[Spoken, Json]


def undone(
    store: Store, dataset: str, base: Served, name: str
) -> tuple[WithdrawPreview, set[str], set[str]]:
    """The latest release withdrawn, after which ``base`` is served: the preview, which names every
    descriptor that is served otherwise, by its own id, and nothing else; those; and the kinds of
    them, with ``analyses`` where what is said of the analyses is otherwise."""
    before, usable = spoken(store, dataset)
    manifest = latest(store, dataset)
    found = withdraw_preview(store, dataset, manifest)
    store.withdraw(dataset, manifest, ADA)
    after = spoken(store, dataset)
    assert after == base, name
    assert found.disclosure is not None
    assert found.described is not None
    k = found.disclosure.min_cell_count
    sides = before, after[0]
    if None in (k.before, k.after) and k.before != k.after:
        # An importer's evidence has counts, which a smallest count hides wherever it stands.
        sides = unsourced(before), unsourced(after[0])
    differ = {n for n in {**before, **after[0]} if sides[0].get(n) != sides[1].get(n)}
    assert differ, name
    assert found.described == sorted(differ), name
    kinds = {{**before, **after[0]}[one]["kind"] for one in differ}
    return found, differ, kinds | ({"analyses"} if usable != after[1] else set())


def planted(world: World, dataset: str, *first: Json) -> Served:
    world.publish(dataset, files())
    curated(world.store, dataset, [*BASE, *first])
    return spoken(world.store, dataset)


def test_every_word_that_comes_back_is_named(world: World) -> None:
    """Of each case and each word alone. A case may take a descriptor away or bring one."""
    store = world.store
    started: dict[str, tuple[str, Served]] = {}
    met: set[str] = set()
    lone: set[str] = set()
    for case in (*EVERY, *alone()):
        key = json.dumps(case.first)
        if key not in started:
            dataset = f"orchard{len(started)}"
            started[key] = dataset, planted(world, dataset, *case.first)
        dataset, base = started[key]
        curated(store, dataset, case.edits)
        held = {*spoken(store, dataset)[0]}
        _, differ, kinds = undone(store, dataset, base, case.name)
        met |= kinds
        lone |= {"on" for one in differ if one not in held}
        lone |= {"off" for one in differ if one not in base[0]}
    assert met == {*ONE_OF, "analyses"}
    assert lone == {"on", "off"}


COUNTED: dict[str, Json] = {
    "dataset": cut("dataset", "packs"),
    "table": set_("trees", "maps_to", {"concept": "groves:row", "transform": None}),
    "column": set_("trees.variety", "permissible_values", values("apple", "plum")),
    "relationship": set_(LINK, "cardinality", "one-to-one"),
    "coverage": set_(COVER, "parents", DIRECT),
    "endpoint": set_("ep:felled", "time_column", "seen"),
}
"""Of each kind, a change of what may be counted otherwise."""


def test_a_word_is_named_of_what_is_counted_otherwise_too(world: World) -> None:
    """Each word of each kind, changed together with a counted field of the same descriptor, and
    after a re-import that changes the trees: that it may be counted otherwise says nothing of its
    words."""
    store = world.store
    base = planted(world, "orchard")
    trees = files()["trees.csv"]
    kinds: dict[str, set[str]] = {"with a field": set(), "after a re-import": set()}
    for number, case in enumerate(alone()):
        [edit] = case.edits
        one = edit["descriptor"]
        kind = base[0][one]["kind"]
        if one == ONE_OF[kind]:
            curated(store, "orchard", [*case.edits, COUNTED[kind]])
            found, differ, _ = undone(store, "orchard", base, f"{case.name}, with a field")
            assert found.disclosure is not None
            assert one in {*found.disclosure.counting} & differ, case.name
            kinds["with a field"].add(kind)
        taller = trees.replace(b"tree1,apple,1,", b"tree1,apple,%d," % (number + 20))
        assert taller != trees
        between = world.reimport("orchard", {**files(), "trees.csv": taller}, registry=REGISTRY)
        curated(store, "orchard", case.edits)
        store.withdraw("orchard", between.manifest, ADA)
        found, differ, _ = undone(store, "orchard", base, f"{case.name}, after a re-import")
        assert found.disclosure is not None
        assert found.tables is not None
        assert one in differ
        if one == "trees":
            assert one in {*found.disclosure.counting} & {*found.tables.otherwise}, case.name
        kinds["after a re-import"].add(kind)
    assert all(met == {*ONE_OF} for met in kinds.values()), kinds


@dataclass(frozen=True)
class Written:
    """A descriptor as it is written: no value of its members is checked."""

    written: Json

    @property
    def id(self) -> str:
        return self.written["id"]

    def model_dump(self, *, exclude: Collection[str], **given: Any) -> Json:
        return {name: value for name, value in self.written.items() if name not in exclude}


def test_a_descriptor_differs_by_each_member_but_its_version(world: World) -> None:
    """Of each kind, each member alone, its curation left as it is, as no session leaves it: each
    field too, and one that only one side has."""
    planted(world, "orchard")
    held = {one.id: one for one in world.store.descriptors(latest(world.store, "orchard"))}

    def differing(*sides: Sequence[Json]) -> set[str]:
        one, two = ([Written(each) for each in side] for side in sides)
        return changes._differing(cast(Any, one), cast(Any, two))  # pyright: ignore[reportPrivateUsage]

    met: set[str] = set()
    for kind, one in ONE_OF.items():
        written = held[one].model_dump(mode="json")
        assert differing([written], [written]) == set()
        members = {*KINDS[kind].model_fields} - {"id", "kind", "fields"}
        fields = {name for of, name in fields_of_the_models() if of == kind}
        moved = {name: {**written, name: "another"} for name in members} | {
            f"fields {name}": {**written, "fields": {**written["fields"], name: "another"}}
            for name in fields
        }
        for name, other in moved.items():
            differ = differing([written], [other])
            assert differ == differing([other], [written]), name
            assert differ == (set() if name == "version" else {one}), name
        met |= moved.keys()
        assert differing([written], []) == differing([], [written]) == {one}
    assert {"version", "label", "definition", "extensions", "provenance", "curation"} <= met


# --- The notes that come back ---------------------------------------------------------------------


def queued(store: Store, dataset: str, floor: int | None) -> list[str]:
    answer = surfaces(store, REGISTRY, dataset, floor)["curation_queue"]
    return notes_of(json.loads(answer))


@pytest.mark.parametrize("floor", [None, 2, 3, 4, 5])
def test_a_name_that_a_note_alone_had_is_served_again_and_said_to_be(
    world: World, floor: int | None
) -> None:
    """``withdraw-notes``: of a file that was skipped, and of what a column was called in its
    source. Nothing else of the preview has the names. Under a smallest count a note has fixed
    words, and the queue still lists both."""
    store = world.store
    first = orchard_files()
    spelled = first["trees.csv"].replace(b"height_m", b"Height  M")
    names = ("Jane Roe withdrew consent.docx", "Height  M")
    world.publish("orchard", {**first, "trees.csv": spelled, names[0]: b"x"})
    world.reimport("orchard", orchard_files(25), registry=REGISTRY)
    was = queued(store, "orchard", floor)
    found = withdraw_preview(store, "orchard", latest(store, "orchard"))
    assert found.notes is True
    assert not any(name in found.model_dump_json() for name in names)
    store.withdraw("orchard", 2, ADA)
    now = queued(store, "orchard", floor)
    kinds = [{json.loads(note)["kind"] for note in notes} for notes in (was, now)]
    assert kinds[1] - kinds[0] == {"skipped_source", "renamed"}
    for name in names:
        assert name not in "".join(was)
        assert (name in "".join(now)) == (floor is None)


@pytest.mark.parametrize("withheld", [False, True])
@pytest.mark.parametrize("between", [False, True])
@pytest.mark.parametrize("before", [False, True])
def test_the_notes_that_a_release_withdrawn_between_hid_are_said_to_come_back(
    world: World, withheld: bool, between: bool, before: bool
) -> None:
    """The reports are one. With a table withheld, a release withdrawn before the latest one hides
    the notes of what it may have joined otherwise (D453), and not of a release before it."""
    store = world.store
    first = files()
    more = {**first, "harvests.csv": first["harvests.csv"] + b"h99,tree14,tree2,x1,true,a,3\n"}
    world.publish("orchard", first)
    curated(store, "orchard", [*BASE, covered(parents=DIRECT)])
    world.reimport("orchard", more, registry=REGISTRY)
    curated(store, "orchard", [set_("plots", "withhold_under_k", withheld)])
    for name in ("Beds", "Rows"):
        curated(store, "orchard", [set_("plots", "/label", name)])
    for gone_, label in ((before, 1), (between, 5)):
        if gone_:
            store.withdraw("orchard", label, ADA)
    was = queued(store, "orchard", None)
    found = withdraw_preview(store, "orchard", latest(store, "orchard"))
    store.withdraw("orchard", latest(store, "orchard"), ADA)
    now = queued(store, "orchard", None)
    assert found.notes == (was != now) == (withheld and between and not before)


# --- The releases that stay -----------------------------------------------------------------------


def notes_of(served: Json) -> list[str]:
    """The queue's notes, each but for its number in the list."""
    notes = served["queue"].pop("notes")
    served["caveats"] = []
    return sorted(json.dumps({**note, "reference": None}, sort_keys=True) for note in notes)


def test_the_other_releases_serve_the_same_but_for_the_notes_of_a_withheld_table(
    world: World,
) -> None:
    """``withdraw-others``, of each of four releases withdrawn in turn: every surface of every
    other one. A note goes where a release before its own can no longer be read (D453)."""
    store = world.store
    first = files()
    more = {**first, "harvests.csv": first["harvests.csv"] + b"h99,tree14,tree2,x1,true,a,3\n"}
    fewer: set[tuple[int, int]] = set()
    for withheld in (False, True):
        for number in range(1, 5):
            dataset = f"orchard{number}{int(withheld)}"
            world.publish(dataset, first)
            curated(store, dataset, [*BASE, covered(parents=DIRECT)])
            flag = set_("plots", "withhold_under_k", True)
            curated(store, dataset, [flag if withheld else set_("plots", "/label", "Beds")])
            world.reimport(dataset, more, registry=REGISTRY)
            others = [n for n in range(1, 5) if n != number]
            before = {n: surfaces(store, REGISTRY, dataset, None, n) for n in others}
            store.withdraw(dataset, number, ADA)
            for n in others:
                was, now = before[n], surfaces(store, REGISTRY, dataset, None, n)
                # These two are of the latest release, whichever is named.
                for name in ("search_catalog", "catalogue_page"):
                    del was[name], now[name]
                queue = [json.loads(served.pop("curation_queue")) for served in (was, now)]
                listed, left = map(notes_of, queue)
                assert queue[0] == queue[1], (withheld, number, n)
                assert was == now, (withheld, number, n)
                assert {*left} <= {*listed}
                if left != listed:
                    assert withheld
                    fewer.add((number, n))
    assert fewer
    assert all(number < n for number, n in fewer), "a later one alone"


# --- The release that goes ------------------------------------------------------------------------


def without(listed: dict[str, bytes], tree: str) -> dict[str, bytes]:
    """The files without a tree and its harvests."""
    return {
        name: b"".join(
            line
            for line in content.splitlines(keepends=True)
            if tree.encode() not in line.rstrip().split(b",")[:2]
        )
        for name, content in listed.items()
    }


def grown(world: World) -> tuple[str, str]:
    """The orchard, and a release after it without one tree and its harvest."""
    first = world.publish("orchard", orchard_files()).manifest
    return first, world.reimport("orchard", without(orchard_files(), "tree24")).manifest


def test_who_names_the_release_is_refused_and_its_data_is_deleted(world: World) -> None:
    """``withdraws``: but for what another published release has, and its manifest, which holds no
    row."""
    store = world.store
    one = world.publish("orchard", orchard_files()).manifest
    fewer = {**orchard_files(), "trees.csv": orchard_files(23)["trees.csv"]}
    other = world.reimport("orchard", fewer).manifest
    its, theirs = store.manifest(one).blobs(), store.manifest(other).blobs()
    assert its & theirs
    assert its - theirs
    store.withdraw("orchard", one, ADA)
    catalog = world.catalog()
    for release in (1, one):
        answer = world.tool(catalog, "describe_dataset", {"dataset": "orchard", "release": release})
        assert isinstance(answer, list)
        assert [refusal.code for refusal in answer] == ["RELEASE_WITHDRAWN"]
    assert {blob for blob in its if store.blobs.exists(blob)} == its & theirs
    assert all(store.blobs.exists(blob) for blob in theirs)


def test_a_re_import_that_would_give_the_same_release_is_refused(world: World) -> None:
    """``withdraw-final``: until the file is another."""
    _, second = grown(world)
    world.store.withdraw("orchard", second, ADA)
    fewer = without(orchard_files(), "tree24")
    assert refused(world.reimport, "orchard", fewer).code == "RELEASE_WITHDRAWN"
    assert world.reimport("orchard", without(fewer, "tree23")).label == 3


# --- What stays, and an erasure -------------------------------------------------------------------


def erased(world: World, tree: str = "tree24", *, redact_only: bool = False) -> Erased:
    return erase(world.store, "orchard", "trees", [tree], ADA, redact_only=redact_only)


def rows_of(store: Store) -> dict[str, list[Any]]:
    return {
        name: [*map(tuple, store.db.connection.execute(f"SELECT * FROM {name} ORDER BY rowid"))]
        for name in ("proposals", "audit")
    }


def test_a_withdrawal_leaves_the_proposals_and_the_log(world: World) -> None:
    grown(world)
    proposal = ProposalInput.model_validate(
        {"descriptor": "trees", "pointer": "/label", "value": "tree24 and others"}
    )
    propose_descriptor(world.store, "orchard", proposal, "agent:helper")
    before = rows_of(world.store)
    world.store.withdraw("orchard", 1, ADA)
    after = rows_of(world.store)
    assert after["proposals"] == before["proposals"]
    assert after["audit"][:-1] == before["audit"]


def test_an_erasure_finds_less_after_a_withdrawal_than_before_it(
    tmp_path: Path, world: World
) -> None:
    """``withdraw-erases-none``: why somebody is not to be withdrawn first. Before it, an erasure
    withdraws the release that holds the tree itself, and redacts its harvest too; after it, it
    finds nothing, and looks for the key alone where it is told to."""
    (tmp_path / "second" / "imports").mkdir(parents=True)
    second = Store(tmp_path / "second" / "data", clock=ticking_clock())
    other = World(tmp_path / "second", second)
    try:
        for each in (world, other):
            grown(each)
        whole = erased(world)
        assert whole.withdrawn == (1,)
        second.withdraw("orchard", 1, ADA)
        assert refused(erased, other).code == "INVALID_KEY"
        alone_ = erased(other, redact_only=True)
        assert (whole.terms, alone_.terms) == (2, 1)
        second.withdraw("orchard", 2, ADA)
        assert refused(erased, other).code == "UNKNOWN_RELEASE"
    finally:
        second.close()


def test_an_erasure_no_longer_follows_what_a_withdrawn_release_alone_declared(
    world: World,
) -> None:
    """Of a tree that another release holds too: its harvest is found by a relationship of the one
    withdrawn."""
    terms: list[int] = []
    for number, first in enumerate((False, True)):
        root = world.root / f"again{number}"
        (root / "imports").mkdir(parents=True)
        each = World(root, Store(root / "data", clock=ticking_clock()))
        each.publish("orchard", orchard_files())
        each.curate("orchard", gone("rel:harvests.tree_id"))
        each.reimport("orchard", without(orchard_files(), "tree24"))
        if first:
            each.store.withdraw("orchard", 1, ADA)
        done = erased(each)
        assert done.withdrawn == ((2,) if first else (1, 2))
        terms.append(done.terms)
        each.store.close()
    assert terms == [2, 1]


def test_withdrawing_the_release_without_somebody_blocks_their_erasure(world: World) -> None:
    grown(world)
    world.store.withdraw("orchard", 2, ADA)
    assert refused(erased, world).code == "ERASURE_BLOCKED"


def test_an_erasure_is_refused_while_the_latest_release_holds_them(world: World) -> None:
    """``withdraw-erases-none``: of the tree itself, and of a harvest of it that is left. Once a
    re-import has neither, the erasure withdraws the releases that hold them."""
    lacking = without(orchard_files(), "tree24")
    world.publish("orchard", lacking)
    world.reimport("orchard", orchard_files())
    assert refused(erased, world).code == "ERASURE_BLOCKED"
    world.reimport("orchard", {**orchard_files(), "trees.csv": lacking["trees.csv"]})
    assert refused(erased, world).code == "ERASURE_BLOCKED"
    world.reimport("orchard", without(lacking, "tree23"))
    assert erased(world).withdrawn == (2, 3)
    status = [(label.label, label.withdrawn) for label in world.store.labels("orchard")]
    assert status == [(1, False), (2, True), (3, True), (4, False)]


# --- What follows ---------------------------------------------------------------------------------


def label_of(store: Store, dataset: str, one: str) -> Any:
    return next(d.label for d in store.descriptors(latest(store, dataset)) if d.id == one)


def test_the_next_session_and_a_re_import_start_from_the_release_served_next(
    world: World,
) -> None:
    store = world.store
    world.publish("orchard", orchard_files())
    world.curate("orchard", set_("trees", "/label", "Second"))
    second = latest(store, "orchard")
    world.curate("orchard", set_("trees", "/label", "Third"))
    found = withdraw_preview(store, "orchard", latest(store, "orchard"))
    store.withdraw("orchard", 3, ADA)
    assert found.next is not None
    opened = world.open("orchard")
    assert opened.base == second == found.next.manifest
    sessions.discard(store, "orchard", opened.handle, opened.draft, ADA)
    world.reimport("orchard", orchard_files(25))
    assert label_of(store, "orchard", "trees") == "Second"


def test_an_import_starts_anew_where_no_release_is_left(world: World) -> None:
    """``withdraw-none``: a plain import and a re-import are refused."""
    store = world.store
    world.publish("orchard", orchard_files())
    settings = set_("dataset", "disclosure", {"min_cell_count": 3})
    world.curate("orchard", set_("trees", "/label", "Second"), settings)
    store.withdraw("orchard", 1, ADA)
    assert withdraw_preview(store, "orchard", latest(store, "orchard")).next is None
    store.withdraw("orchard", 2, ADA)
    assert refused(world.publish, "orchard", orchard_files()).code == "PROTECTION_LOST"
    assert refused(world.reimport, "orchard", orchard_files()).code == "UNKNOWN_RELEASE"
    source, confinement = world._source("orchard", orchard_files())  # pyright: ignore[reportPrivateUsage]
    options = ImportOptions(
        dataset="orchard", reader=confinement, limits=ImportLimits(), at=store.now()
    )
    assert import_dataset(store, source, options, ADA, after_withdrawal=True).label == 3
    assert label_of(store, "orchard", "trees") == "trees"
    [dataset] = [d for d in store.descriptors(latest(store, "orchard")) if d.kind == "dataset"]
    assert dataset.fields.disclosure is None
