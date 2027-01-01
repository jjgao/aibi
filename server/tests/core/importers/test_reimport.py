"""Re-import (SPEC §5.1, §12.3, §13.2, D238–D243): curation is carried forward by comparing the
importer's inferences, removals stand until the evidence changes, and an unchanged re-import
publishes nothing. The lending library of ``fixtures/library`` is re-imported as its next
export, ``fixtures/library_next``."""

import io
import json
from collections.abc import Sequence
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from tests.core.importers import older
from tests.core.importers.asking import given_up, keeping

import aibi
from aibi.core.importers import files
from aibi.core.importers.errors import ImportRefused
from aibi.core.schema.curation import ChangeRequest
from aibi.core.schema.ids import normalise_names
from aibi.core.schema.operator import GivesUp
from aibi.core.schema.pack_api import PackRegistry
from aibi.core.store import sessions
from aibi.core.store.carry import Change
from aibi.core.store.edits import EditRefused
from aibi.core.store.proposals import curation_queue
from aibi.core.store.store import Store

Lifecycle = Any
Variant = Any
Roots = Any
Birds = Any
ADA = "operator:ada"
NEXT = Path(__file__).resolve().parents[4] / "fixtures" / "library_next"


def curate(store: Store, *edits: dict[str, Any], dataset: str = "d") -> str:
    """Publish the edits through a curation session; the new release's manifest."""
    opened = sessions.open_session(store, dataset, ADA)
    request = ChangeRequest.model_validate({"edits": list(edits)})
    draft = sessions.change(store, dataset, opened.handle, opened.draft, request, ADA)
    sessions.publish(store, dataset, opened.handle, draft, ADA)
    return draft


def descriptors(store: Store, manifest: str) -> dict[str, Any]:
    return {descriptor.id: descriptor for descriptor in store.descriptors(manifest)}


def codes(error: pytest.ExceptionInfo[ImportRefused]) -> list[tuple[str, str | None]]:
    return [(str(refusal.code), refusal.path) for refusal in error.value.refusals]


def test_curation_is_carried_forward_with_its_entries_byte_identical(
    lifecycle: Lifecycle, library_variant: Variant, store: Store
) -> None:
    lifecycle.import_(library_variant())
    curated = curate(
        store,
        {"op": "confirm", "descriptor": "shelvings", "pointers": ["/fields/primary_key"]},
        {"op": "confirm", "descriptor": "rel:copies.book_id"},
        {"op": "set", "descriptor": "members", "pointer": "/label", "value": "Members"},
    )
    before = descriptors(store, curated)
    after = descriptors(store, lifecycle.reimport(library_variant(source="library_next")).manifest)
    for identifier in ("shelvings", "rel:copies.book_id", "members"):
        assert after[identifier].model_dump() == before[identifier].model_dump(), identifier
    assert after["members"].curation["/label"].by == ADA


def test_a_changed_field_is_listed_in_the_queue(
    lifecycle: Lifecycle, library_variant: Variant, store: Store
) -> None:
    lifecycle.import_(library_variant())
    published = lifecycle.reimport(library_variant(source="library_next"))
    age = descriptors(store, published.manifest)["members.age"]
    assert (age.fields.datatype, age.curation["/fields/datatype"].status) == ("number", "proposed")
    queue = curation_queue(store, "d")
    assert ("members.age", "/fields/datatype", "proposed") in [
        (item.descriptor, item.pointer, item.status) for item in queue.fields
    ]
    reimported = {note.subject for note in queue.notes if note.kind == "reimported"}
    assert {"members.age/fields/datatype", "members.branch", "reviews"} <= reimported


def test_a_removed_proposal_stays_removed_until_another_thing_is_inferred(
    lifecycle: Lifecycle, library_variant: Variant, store: Store
) -> None:
    lifecycle.import_(library_variant())
    curate(store, {"op": "remove", "descriptor": "members.age", "pointer": "/fields/datatype"})
    reviews = (NEXT / "reviews.csv").read_bytes()
    kept = lifecycle.reimport(library_variant(files={"reviews.csv": reviews}))
    assert descriptors(store, kept.manifest)["members.age"].fields.datatype is None
    assert [t.key for t in store.tombstones(kept.manifest)] == [("members.age", "/fields/datatype")]
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(library_variant(source="library_next"))
    assert codes(refused) == [("CURATION_MOVED", "/descriptors/members.age")]
    keeps = keeping([each.model_dump(mode="json") for each in refused.value.refusals])
    other = lifecycle.reimport(library_variant(source="library_next"), **keeps)
    assert descriptors(store, other.manifest)["members.age"].fields.datatype is None
    [standing] = store.tombstones(other.manifest)
    assert (standing.key, standing.inferred) == (("members.age", "/fields/datatype"), "number")
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(library_variant(source="library_next"))
    assert codes(refused) == [("NO_CHANGE", None)]


def test_a_removed_relationship_and_its_coverage_stay_removed(
    lifecycle: Lifecycle, library_variant: Variant, store: Store
) -> None:
    lifecycle.import_(library_variant())
    curate(
        store,
        {"op": "remove_descriptor", "descriptor": "cov:copies.book_id"},
        {"op": "remove_descriptor", "descriptor": "rel:copies.book_id"},
    )
    published = lifecycle.reimport(library_variant(source="library_next"))
    found = descriptors(store, published.manifest)
    assert "rel:copies.book_id" not in found
    assert "cov:copies.book_id" not in found
    assert [t.key for t in store.tombstones(published.manifest)] == [
        ("cov:copies.book_id", ""),
        ("rel:copies.book_id", ""),
    ]


def test_an_unchanged_re_import_is_refused(
    lifecycle: Lifecycle, library_variant: Variant, store: Store
) -> None:
    lifecycle.import_(library_variant())
    curate(store, {"op": "confirm", "descriptor": "members"})
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(library_variant())
    assert codes(refused) == [("NO_CHANGE", None)]
    assert [label.label for label in store.labels("d")] == [1, 2]


def test_a_re_import_is_refused_while_a_session_is_open(
    lifecycle: Lifecycle, library_variant: Variant, store: Store
) -> None:
    lifecycle.import_(library_variant())
    sessions.open_session(store, "d", ADA)
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(library_variant(source="library_next"))
    assert codes(refused) == [("DATASET_BUSY", None)]


def test_a_re_import_needs_a_published_release(
    lifecycle: Lifecycle, library_variant: Variant
) -> None:
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(library_variant())
    assert codes(refused) == [("UNKNOWN_RELEASE", None)]


def test_a_carried_asserted_key_that_the_new_data_break_is_asked_for(
    lifecycle: Lifecycle, roots: Roots, store: Store
) -> None:
    path = roots.write("people.csv", b"id,name\np1,Ada\np2,Grace\n")
    lifecycle.import_(path)
    curate(
        store,
        {"op": "set", "descriptor": "people", "pointer": "/fields/primary_key", "value": ["name"]},
    )
    path.write_bytes(b"id,name\np1,Ada\np2,Grace\np3,Ada\n")
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(path)
    key = ("KEY_NOT_UNIQUE", "/descriptors/people/fields/primary_key")
    assert codes(refused) == [("CURATION_MOVED", None), key]
    published, ended = given_up(store, "d", partial(lifecycle.reimport, path))
    assert ended == {"people": {"primary_key"}}
    assert descriptors(store, published.manifest)["people"].fields.primary_key == ["id"]


def test_a_carried_proposed_key_that_the_new_data_break_is_dropped_and_noted(
    lifecycle: Lifecycle, roots: Roots, birds: Birds, store: Store
) -> None:
    def survey(**changes: Any) -> Path:
        written = birds.survey(keys_proposed=True, **changes)
        return roots.write("survey.json", json.dumps(written).encode())

    lifecycle.import_(survey(), registry=birds.registry, pack="birds")
    counts = [
        {"checklist_id": "c1", "species": "wren", "count": 3},
        {"checklist_id": "c1", "species": "wren", "count": 4},
    ]
    published = lifecycle.reimport(survey(counts=counts), registry=birds.registry, pack="birds")
    assert descriptors(store, published.manifest)["counts"].fields.primary_key is None
    assert ("dropped", "counts") in [(note.kind, note.subject) for note in published.notes]
    declared = roots.write("survey.json", json.dumps(birds.survey(counts=counts)).encode())
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(declared, registry=birds.registry, pack="birds")
    assert ("KEY_NOT_UNIQUE", "/descriptors/counts/fields/primary_key") in codes(refused)


def test_a_table_that_is_gone_takes_what_names_it_with_it(
    lifecycle: Lifecycle, library_variant: Variant, store: Store
) -> None:
    lifecycle.import_(library_variant())
    endpoint = {
        "kind": "endpoint",
        "id": "ep:copied",
        "label": "Copied",
        "fields": {"table": "copies"},
    }
    curate(store, {"op": "put", "descriptor": endpoint})
    without = library_variant(without=["copies.csv"])
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(without)
    assert codes(refused) == [("CURATION_MOVED", "/descriptors/copies")]
    published = lifecycle.reimport(without, gives_up=GivesUp(settings={"copies": ["all"]}))
    found = descriptors(store, published.manifest)
    assert not [identifier for identifier in found if "copies" in identifier]
    assert "ep:copied" not in found
    happened = {(c.descriptor, c.happened) for c in published.changes}
    assert {
        ("copies", "gone"),
        ("copies.copy_id", "gone"),
        ("rel:copies.book_id", "removed"),
        ("cov:copies.book_id", "removed"),
        ("rel:loans_loans.copy_id", "removed"),
        ("ep:copied", "gone"),
    } <= happened


def test_the_dataset_descriptor_is_carried_by_inference_like_every_other(
    lifecycle: Lifecycle, library_variant: Variant, store: Store
) -> None:
    lifecycle.import_(library_variant())
    curated = curate(
        store, {"op": "set", "descriptor": "dataset", "pointer": "/label", "value": "The library"}
    )
    before = descriptors(store, curated)["dataset"]
    published = lifecycle.reimport(library_variant(source="library_next"))
    assert descriptors(store, published.manifest)["dataset"] == before
    renamed = lifecycle.reimport(library_variant(source="library"), name="Renamed")
    after = descriptors(store, renamed.manifest)["dataset"]
    assert after.label == "Renamed"
    assert after.curation["/label"].by.startswith("importer:")
    assert Change("dataset", "/label", "proposed") in renamed.changes
    assert after.fields.packs == before.fields.packs


def test_previous_ids_survive_a_moved_column_a_duplicate_header_and_an_empty_header(
    lifecycle: Lifecycle, roots: Roots, store: Store
) -> None:
    directory = roots.inside / "tallies"
    directory.mkdir()
    (directory / "T.csv").write_bytes(b"id,x\n1,a\n2,b\n")
    (directory / "t.csv").write_bytes(b"id,x,x,,y\n1,a,b,c,d\n2,e,f,g,h\n")
    first = lifecycle.import_(directory)
    table: Any = store.manifest(first.manifest).table("t_2")
    assert [(c.id, c.name) for c in table.columns] == [
        ("id", "id"),
        ("x", "x"),
        ("x_2", "x"),
        ("c_4", ""),
        ("y", "y"),
    ]
    curate(store, {"op": "set", "descriptor": "t_2.c_4", "pointer": "/label", "value": "Blank"})
    (directory / "T.csv").unlink()
    (directory / "t.csv").write_bytes(b"x,,id,x,y,z\na,c,1,b,d,z\ne,g,2,f,h,z\n")
    published = lifecycle.reimport(directory)
    found = store.manifest(published.manifest)
    assert [entry.id for entry in found.tables] == ["t_2"]
    assert [(c.id, c.name) for c in found.tables[0].columns] == [
        ("x", "x"),
        ("c_4", ""),
        ("id", "id"),
        ("x_2", "x"),
        ("y", "y"),
        ("z", "z"),
    ]
    assert descriptors(store, published.manifest)["t_2.c_4"].label == "Blank"


def test_versions_bump_only_on_the_descriptors_that_changed(
    lifecycle: Lifecycle, library_variant: Variant, store: Store
) -> None:
    lifecycle.import_(library_variant())
    published = lifecycle.reimport(library_variant(source="library_next"))
    found = descriptors(store, published.manifest)
    versions = {i: found[i].version for i in ("members.age", "members", "books", "reviews")}
    assert versions == {"members.age": 2, "members": 1, "books": 1, "reviews": 1}


def test_a_re_import_of_a_withdrawn_release_s_bytes_is_refused(
    lifecycle: Lifecycle, library_variant: Variant, store: Store
) -> None:
    lifecycle.import_(library_variant())
    lifecycle.reimport(library_variant(source="library_next"))
    store.withdraw("d", 2, ADA)
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(library_variant(source="library_next"))
    assert codes(refused) == [("RELEASE_WITHDRAWN", None)]


# --- Derived columns, re-created descriptors, new proposals, the dataset -----------------------

AGE2 = {
    "kind": "column",
    "id": "members.age2",
    "label": "Age x2",
    "fields": {
        "datatype": "number",
        "derived": {"op": "arith", "operator": "*", "args": ["age", 2]},
    },
}


def test_a_derived_column_is_curation_and_survives_a_re_import(
    lifecycle: Lifecycle, library_variant: Variant, store: Store
) -> None:
    lifecycle.import_(library_variant())
    curated = curate(store, {"op": "put", "descriptor": AGE2})
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(library_variant())
    assert codes(refused) == [("NO_CHANGE", None)]
    published = lifecycle.reimport(library_variant(source="library_next"))
    found = descriptors(store, published.manifest)
    assert found["members.age2"] == descriptors(store, curated)["members.age2"]
    assert "members.age2" not in {change.descriptor for change in published.changes}


def test_a_derived_column_whose_input_is_gone_goes_with_it(
    lifecycle: Lifecycle, library_variant: Variant, store: Store
) -> None:
    lifecycle.import_(library_variant())
    curate(store, {"op": "put", "descriptor": AGE2})
    members = (NEXT.parent / "library" / "members.csv").read_text().splitlines()
    header = members[1].split(",")
    at = header.index("age")
    rows = [",".join(v for i, v in enumerate(line.split(",")) if i != at) for line in members[1:]]
    without = "\n".join([members[0], *rows]) + "\n"
    variant = library_variant(files={"members.csv": without.encode()})
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(variant)
    assert codes(refused) == [("CURATION_MOVED", "/descriptors/members.age")]
    published = lifecycle.reimport(variant, gives_up=GivesUp(settings={"members.age": ["all"]}))
    assert "members.age2" not in descriptors(store, published.manifest)
    assert Change("members.age2", "", "gone") in published.changes


def test_removing_then_putting_a_descriptor_keeps_the_removal_of_a_field_it_leaves_out(
    lifecycle: Lifecycle, library_variant: Variant, store: Store
) -> None:
    lifecycle.import_(library_variant())
    coverage = {
        "kind": "coverage",
        "id": "cov:copies.book_id",
        "label": "Coverage of rel:copies.book_id",
        "fields": {"relationship": "rel:copies.book_id"},
    }
    curated = curate(
        store,
        {"op": "remove_descriptor", "descriptor": "cov:copies.book_id"},
        {"op": "put", "descriptor": coverage},
    )
    assert [(t.key, t.inferred) for t in store.tombstones(curated)] == [
        (("cov:copies.book_id", "/fields/parents"), "all")
    ]
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(library_variant())
    assert codes(refused) == [("NO_CHANGE", None)]


def test_a_new_proposal_that_conflicts_with_curation_is_dropped_not_refused(
    lifecycle: Lifecycle, library_variant: Variant, store: Store
) -> None:
    lifecycle.import_(library_variant())
    key = ["book_id", "title"]
    curate(
        store,
        {"op": "set", "descriptor": "books", "pointer": "/fields/primary_key", "value": key},
        {"op": "remove_descriptor", "descriptor": "cov:copies.book_id"},
        {"op": "remove_descriptor", "descriptor": "rel:copies.book_id"},
        {"op": "remove_descriptor", "descriptor": "cov:shelvings.book_id"},
        {"op": "remove_descriptor", "descriptor": "rel:shelvings.book_id"},
    )
    published = lifecycle.reimport(library_variant(source="library_next"))
    found = descriptors(store, published.manifest)
    assert found["books"].fields.primary_key == key
    assert "rel:reviews.book_id" not in found
    assert "reviews" in found
    assert Change("rel:reviews.book_id", "", "dropped") in published.changes
    notes = {(note.kind, note.subject) for note in published.notes}
    assert ("reimported", "rel:reviews.book_id") in notes


def test_a_pack_s_dataset_extension_is_carried_by_its_inference(
    lifecycle: Lifecycle, roots: Roots, birds: Birds, store: Store
) -> None:
    def survey(**changes: Any) -> Path:
        return roots.write("survey.json", json.dumps(birds.survey(**changes)).encode())

    first = lifecycle.import_(survey(), registry=birds.registry, pack="birds")
    entry = descriptors(store, first.manifest)["dataset"].curation["/extensions/birds/protocol"]
    assert entry.inferred == "stationary"
    published = lifecycle.reimport(
        survey(protocol="travelling"), registry=birds.registry, pack="birds"
    )
    dataset = descriptors(store, published.manifest)["dataset"]
    assert dataset.extensions["birds"]["protocol"] == "travelling"
    assert dataset.fields.packs == ["birds"]
    assert Change("dataset", "/extensions/birds/protocol", "proposed") in published.changes


def test_an_operator_s_field_leaves_no_tombstone_and_the_importer_s_proposal_comes_back(
    lifecycle: Lifecycle, roots: Roots, store: Store
) -> None:
    """An accepted limitation (D239, D240): a field an operator wrote before the importer inferred
    it has no inference, so removing it leaves no tombstone, and the importer's proposal of it
    comes back, as ``proposed``, at the next re-import."""
    path = roots.write("people.csv", b"id,name\np1,Ada\np1,Ada\n")
    first = lifecycle.import_(path)
    assert "grain" not in descriptors(store, first.manifest)["people"].fields.model_fields_set
    grain = {"op": "set", "descriptor": "people", "pointer": "/fields/grain", "value": "A person"}
    curate(store, grain)
    path.write_bytes(b"id,name\np1,Ada\np2,Grace\n")
    inferred = lifecycle.reimport(path)
    people = descriptors(store, inferred.manifest)["people"]
    assert (people.fields.grain, people.curation["/fields/grain"].by) == ("A person", ADA)
    assert "inferred" not in people.curation["/fields/grain"].model_fields_set
    removed = curate(store, {"op": "remove", "descriptor": "people", "pointer": "/fields/grain"})
    assert store.tombstones(removed) == ()
    back = descriptors(store, lifecycle.reimport(path).manifest)["people"]
    assert back.fields.grain == "One row per id"
    assert back.curation["/fields/grain"].status == "proposed"


# --- Provenance, removals that stand, the pack checks ------------------------------------------


def test_an_operator_s_provenance_survives_a_re_import_that_sets_none(
    lifecycle: Lifecycle, library_variant: Variant, store: Store
) -> None:
    """D239: the core's importer sets no provenance, so an operator's put of it is kept, and an
    unchanged re-import publishes nothing."""
    lifecycle.import_(library_variant())
    dataset = descriptors(store, store.resolve("d").manifest)["dataset"]
    body = dataset.model_dump(mode="json", exclude_none=True, exclude={"version", "curation"})
    body["provenance"] = {"citation": ["doi:10.1000/xyz"]}
    curate(store, {"op": "put", "descriptor": body})
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(library_variant())
    assert codes(refused) == [("NO_CHANGE", None)]
    published = lifecycle.reimport(library_variant(source="library_next"))
    kept = descriptors(store, published.manifest)["dataset"].provenance
    assert kept is not None
    assert kept.model_dump(mode="json", exclude_none=True) == {"citation": ["doi:10.1000/xyz"]}


def _birds_coverage_changed(birds: Birds, monkeypatch: pytest.MonkeyPatch) -> None:
    """The birds importer now proposes a plain coverage of its relationship, which is unchanged."""
    original = birds.importer.import_source

    def import_source(source: Any, options: Any) -> Any:
        result = original(source, options)
        found = []
        for descriptor in result.descriptors:
            if descriptor.id == "cov:counts.checklist_id":
                dumped = descriptor.model_dump(mode="json")
                dumped["fields"]["parents"] = "all"
                descriptor = type(descriptor).model_validate(dumped)
            found.append(descriptor)
        return replace(result, descriptors=found)

    monkeypatch.setattr(birds.importer, "import_source", import_source)


def test_a_pack_s_changed_coverage_of_a_relationship_whose_removal_stands_is_asked_for(
    lifecycle: Lifecycle, roots: Roots, birds: Birds, store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D240, D482: the coverage's inference changed but its relationship's did not. Kept, both
    removals stand, the coverage's with what is inferred now, and the same survey changes nothing
    then."""

    def survey(**changes: Any) -> Path:
        return roots.write("survey.json", json.dumps(birds.survey(**changes)).encode())

    lifecycle.import_(survey(), registry=birds.registry, pack="birds")
    opened = sessions.open_session(store, "d", ADA)
    request = ChangeRequest.model_validate(
        {
            "edits": [
                {"op": "remove_descriptor", "descriptor": "cov:counts.checklist_id"},
                {"op": "remove_descriptor", "descriptor": "rel:counts.checklist_id"},
            ]
        }
    )
    draft = sessions.change(
        store, "d", opened.handle, opened.draft, request, ADA, registry=birds.registry
    )
    sessions.publish(store, "d", opened.handle, draft, ADA, registry=birds.registry)
    removed = store.tombstones(draft)
    _birds_coverage_changed(birds, monkeypatch)
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(survey(), registry=birds.registry, pack="birds")
    assert codes(refused) == [("CURATION_MOVED", "/descriptors/cov:counts.checklist_id")]
    keeps = keeping([each.model_dump(mode="json") for each in refused.value.refusals])
    published = lifecycle.reimport(survey(), registry=birds.registry, pack="birds", **keeps)
    found = descriptors(store, published.manifest)
    assert not {"cov:counts.checklist_id", "rel:counts.checklist_id"} & found.keys()
    assert [(c.descriptor, c.pointer, c.happened) for c in published.changes] == [
        ("cov:counts.checklist_id", "", "kept")
    ]
    coverage, relationship = store.tombstones(published.manifest)
    assert relationship == removed[1]
    assert coverage.key == removed[0].key
    assert coverage.inferred != removed[0].inferred
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(survey(), registry=birds.registry, pack="birds")
    assert codes(refused) == [("NO_CHANGE", None)]


def test_a_carried_extension_the_pack_s_schema_refuses_points_into_the_descriptors(
    lifecycle: Lifecycle, roots: Roots, birds: Birds, store: Store
) -> None:
    path = roots.write("survey.json", json.dumps(birds.survey()).encode())
    lifecycle.import_(path, registry=birds.registry, pack="birds")
    schema = {"type": "object", "properties": {"protocol": {"enum": ["travelling"]}}}
    stricter = replace(birds.pack, extension_schemas={"dataset": schema})
    registry = PackRegistry([stricter], core_version=aibi.__version__)
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(path, registry=registry, pack="birds")
    assert codes(refused) == [
        ("INVALID_EXTENSION", "/descriptors/dataset/extensions/birds/protocol")
    ]


def _named_alike(make_zip: Any, entry: Any, files: dict[str, str]) -> bytes:
    """An archive of tables of a key and a ``mark``, the same in every row of a file."""
    return make_zip(
        [
            entry(name, ("id,mark\n" + "".join(f"{n},{mark}\n" for n in range(1, 25))).encode())
            for name, mark in files.items()
        ]
    )


def _marks(store: Store, manifest: str) -> dict[str, set[str]]:
    """What each table's rows are marked with."""
    tables = store.load(manifest).tables
    return {name: {str(row["mark"].value) for row in table.rows} for name, table in tables.items()}


def _hide(store: Store, manifest: str, mark: str, kind: str) -> tuple[str, str]:
    """What an operator sets to hide the rows marked ``mark``: the descriptor, and the release."""
    [table] = [name for name, held in _marks(store, manifest).items() if held == {mark}]
    descriptor = f"{table}.mark" if kind == "identifier" else table
    edit = {"op": "set", "descriptor": descriptor, "pointer": f"/fields/{kind}", "value": True}
    return descriptor, curate(store, edit)


HIDES = pytest.mark.parametrize("hide", ["identifier", "withhold_under_k"])


@HIDES
@pytest.mark.parametrize(
    ("first", "source", "hidden"),
    [
        pytest.param(
            {"0/a_2.csv": "gone", "1/a.csv": "ash", "2/a.csv": "elm"},
            {"1/a.csv": "ash", "2/a.csv": "elm", "3/a.csv": "fir"},
            "elm",
            id="a suffix freed by a name that has gone",
        ),
        pytest.param(
            None,
            {
                "0/t_5.csv": "ash",
                "1/y.csv": "elm",
                "2/患.csv": "fir",
                "3/z.csv": "oak",
                "4/患.csv": "yew",
            },
            "fir",
            id="names without a letter or digit",
        ),
    ],
)
def test_the_same_source_again_leaves_curation_on_its_rows(
    lifecycle: Lifecycle,
    roots: Roots,
    store: Store,
    make_zip: Any,
    entry: Any,
    first: dict[str, str] | None,
    source: dict[str, str],
    hidden: str,
    hide: str,
) -> None:
    """D238: tables of one name keep their order when the same files are sent again, so what an
    operator set on one stays on its rows."""
    if first is not None:
        lifecycle.import_(roots.write("first.zip", _named_alike(make_zip, entry, first)))
    path = roots.write("source.zip", _named_alike(make_zip, entry, source))
    published = lifecycle.import_(path) if first is None else lifecycle.reimport(path)
    before = _marks(store, published.manifest)
    assert sorted(mark for held in before.values() for mark in held) == sorted(source.values())
    descriptor, release = _hide(store, published.manifest, hidden, hide)
    # The same files are the same release, so there is nothing to publish.
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(path)
    assert codes(refused) == [("NO_CHANGE", None)]
    # With one more file, one is published.
    more = roots.write("more.zip", _named_alike(make_zip, entry, {**source, "9/more.csv": "bay"}))
    after = lifecycle.reimport(more).manifest
    assert _marks(store, after) == {**before, "more": {"bay"}}
    assert descriptors(store, after)[descriptor] == descriptors(store, release)[descriptor]


def _parquet(rows: Sequence[Sequence[str]]) -> bytes:
    sink = io.BytesIO()
    pq.write_table(pa.table(dict(zip(rows[0], zip(*rows[1:], strict=True), strict=True))), sink)
    return sink.getvalue()


@HIDES
@pytest.mark.parametrize("written", ["csv", "parquet", "xlsx"])
def test_a_release_of_the_older_code_leaves_curation_on_its_rows(
    lifecycle: Lifecycle,
    roots: Roots,
    store: Store,
    make_zip: Any,
    make_xlsx: Any,
    entry: Any,
    hide: str,
    written: str,
) -> None:
    """D238: the ids of ``患`` are ``t_3_2`` and then ``t_3`` in a release that the older code
    re-imported, and stay so by the files' hashes, whichever file changes, comes or goes. Text and
    typed files alike; a header is not its column's id. An archive's release does not say where a
    table was, so that where another file of the name is new or has changed, the operator is asked
    whether the hidden one is still the same, or the other is not it (D472, D476)."""

    def write(name: str, held: dict[str, str]) -> Path:
        entries: list[Any] = []
        for path, mark in held.items():
            rows = [["Row No", "Mark"], *([str(n), mark] for n in range(1, 25))]
            content = {
                "csv": lambda rows=rows: "".join(",".join(row) + "\n" for row in rows).encode(),
                "parquet": lambda rows=rows: _parquet(rows),
                "xlsx": lambda rows=rows: make_xlsx([("\u60a3", rows)]),
            }[written]()
            entries.append(entry(path.replace(".csv", f".{written}"), content))
        return roots.write(name, make_zip(entries))

    source = {"1/患.csv": "fir", "2/b.csv": "elm", "2/患.csv": "yew"}
    with pytest.MonkeyPatch.context() as patch:
        older.install(patch)
        lifecycle.import_(write("1.zip", {"1/a.csv": "ash", "1/b.csv": "elm", "1/患.csv": "fir"}))
        lifecycle.reimport(write("2.zip", source))
        released = lifecycle.reimport(write("3.zip", source)).manifest
        assert _marks(store, released) == {"t_3_2": {"fir"}, "b": {"elm"}, "t_3": {"yew"}}
        descriptor, release = _hide(store, released, "fir", hide)
        with pytest.raises(ImportRefused) as refused:
            lifecycle.reimport(roots.inside / "3.zip")
        assert codes(refused) == [("NO_CHANGE", None)]
    kept = descriptors(store, release)[descriptor]
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(roots.inside / "3.zip")
    assert codes(refused) == [("NO_CHANGE", None)]
    for step, (change, expected) in enumerate(
        [
            ({"2/患.csv": "oak"}, {"t_3": {"oak"}}),
            ({"0/more.csv": "bay"}, {"more": {"bay"}}),
            ({"3/患.csv": "ivy"}, {"t_5": {"ivy"}}),
            ({"2/b.csv": None}, {}),
            ({"3/患.csv": None}, {}),
        ]
    ):
        gone = {name for name, mark in change.items() if mark is None}
        source = {name: mark for name, mark in {**source, **change}.items() if name not in gone}
        path, given = write(f"next-{step}.zip", source), dict[str, Any]()
        if set(change.values()) & {"oak", "ivy"}:
            with pytest.raises(ImportRefused) as refused:
                lifecycle.reimport(path)
            if hide == "identifier":
                assert codes(refused) == [("CURATION_MOVED", "/descriptors/t_3_2")]
                given = {"same": ["t_3_2"]}
            else:
                [other] = expected
                at = f"/descriptors/{other}/fields/withhold_under_k"
                assert codes(refused) == [("PROTECTION_LOST", at)]
                given = {"gives_up": GivesUp(tables=[other])}
        after = lifecycle.reimport(path, **given).manifest
        found = _marks(store, after)
        assert found["t_3_2"] == {"fir"}, step
        assert expected.items() <= found.items(), step
        assert sorted(m for held in found.values() for m in held) == sorted(source.values())
        assert descriptors(store, after)[descriptor] == kept, step


def test_equal_bytes_that_are_read_as_other_columns_are_not_equal(
    lifecycle: Lifecycle, roots: Roots, store: Store, make_zip: Any, entry: Any
) -> None:
    """One content as ``.csv`` and as ``.tsv`` is two tables, and each keeps its id."""
    content = ("a,b\tmark\n" + "".join(f"{n},x\ty\n" for n in range(1, 25))).encode()
    comma, tab = entry("1/x.csv", content), entry("2/x.tsv", content)

    def read(manifest: str) -> dict[str, list[str]]:
        tables = store.manifest(manifest).tables
        return {table.id: [column.name for column in table.columns] for table in tables}

    found = lifecycle.import_(roots.write("1.zip", make_zip([comma, tab]))).manifest
    expected = {"x": ["a", "b\tmark"], "x_2": ["a,b", "mark"]}
    assert read(found) == expected
    swapped = [entry("1/x.tsv", content), entry("2/x.csv", content)]
    more = entry("3/y.csv", b"id\n1\n")
    after = lifecycle.reimport(roots.write("2.zip", make_zip([*swapped, more]))).manifest
    assert read(after) == {**expected, "y": ["id"]}


def test_an_id_with_a_number_that_leaves_no_room_is_re_imported(
    lifecycle: Lifecycle, roots: Roots, store: Store, make_zip: Any, entry: Any
) -> None:
    """An importer may give a table an id that ends in more digits than can be counted on."""
    kept = "x_" + "9" * 62
    with pytest.MonkeyPatch.context() as patch:

        def given(names: list[str], kind: str, previous: Any = None, **_: Any) -> list[str]:
            return [kept] if kind == "table" else normalise_names(names, "column", previous)

        patch.setattr(files, "normalise_names", given)
        lifecycle.import_(roots.write("1.zip", _named_alike(make_zip, entry, {"1/x.csv": "ash"})))
    both = _named_alike(make_zip, entry, {"1/x.csv": "ash", "2/x.csv": "elm"})
    after = lifecycle.reimport(roots.write("2.zip", both)).manifest
    assert _marks(store, after) == {kept: {"ash"}, "x_2": {"elm"}}


def read_as(store: Store, table: str, encoding: str) -> dict[str, Any]:
    """The edit that has a text table's file read with another encoding."""
    [release] = [label.manifest for label in store.labels("d")]
    source = descriptors(store, release)[table].fields.source.model_dump(mode="json")
    source["parse"]["encoding"] = encoding
    return {"op": "set", "descriptor": table, "pointer": "/fields/source", "value": source}


def surrogate(library_variant: Variant) -> Path:
    """The library with a cell that utf-7 reads as a lone surrogate."""
    reviews = (NEXT / "reviews.csv").read_bytes()
    first = reviews.index(b"\n") + 1
    last = reviews.index(b"\n", first)
    cells = reviews[first:last].rsplit(b",", 1)[0] + b",+2AA-"
    return library_variant(
        source="library_next", files={"reviews.csv": reviews[:first] + cells + reviews[last:]}
    )


def test_a_change_to_an_encoding_that_reads_a_lone_surrogate_is_refused(
    lifecycle: Lifecycle, library_variant: Variant, store: Store
) -> None:
    lifecycle.import_(surrogate(library_variant))
    with pytest.raises(EditRefused) as refused:
        curate(store, read_as(store, "reviews", "utf-7"))
    assert [(str(r.code), r.path) for r in refused.value.refusals] == [
        ("UNPARSEABLE_SOURCE", "/draft/reviews/fields/source/parse")
    ]


def test_a_re_import_of_a_file_that_is_read_as_a_lone_surrogate_is_asked_for(
    lifecycle: Lifecycle, library_variant: Variant, store: Store
) -> None:
    lifecycle.import_(library_variant(source="library_next"))
    curate(store, read_as(store, "reviews", "utf-7"))
    path = surrogate(library_variant)
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(path)
    parse = ("UNPARSEABLE_SOURCE", "/descriptors/reviews/fields/source/parse")
    assert codes(refused) == [("CURATION_MOVED", None), parse]
    assert [label.label for label in store.labels("d")] == [1, 2]
    published, ended = given_up(store, "d", partial(lifecycle.reimport, path))
    assert (published.label, ended) == (3, {"reviews": {"source"}})
