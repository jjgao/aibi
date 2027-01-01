"""The fields whose removal the operator's page offers (D481): those that no count, result, build,
statistic or disclosure rule reads. ``web/tests/fixtures/removable-fields.json`` lists them by kind,
and ``searched`` those, by kind too, that the catalogue's search finds a dataset by; the web
package's ``edits.test.tsx`` holds the page's own lists to that file, and this module holds the file
to the server:

- every field of every kind of descriptor stands in the list or in ``KEPT``, with what reads
  it, so that a field added to a model fails here until somebody has decided;
- each listed one is removed from a draft that holds them all, and nothing but words changes: the
  tables, the statistics and the report are the same blobs, nothing of disclosure moves, and every
  count, result, readback, applicability and refusal of ``ASKED`` is the same, but for the release's
  own digest and what is named by it;
- two fields of ``KEPT``, removed so, are told by the same comparison, so that it can tell;
- the search finds the dataset by a listed field's own text, and by a label, exactly where
  ``searched`` says so."""

import json
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, cast

import pytest
from tests.core.catalog.test_cohorts import answer, catalog_of
from tests.core.catalog.world import ADA, World

from aibi.core.schema.descriptors import (
    ColumnFields,
    CoverageFields,
    DatasetFields,
    DescModel,
    EndpointFields,
    RelationshipFields,
    TableFields,
)
from aibi.core.schema.operator import EditsPreview, EditsPreviewRequest
from aibi.core.store.changes import edits_preview

Orchard = Callable[..., dict[str, bytes]]
Json = dict[str, Any]

FIXTURE = (
    Path(__file__).resolve().parents[4] / "web" / "tests" / "fixtures" / "removable-fields.json"
)
LISTED: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))
SEARCHED: dict[str, list[str]] = LISTED["searched"]
SAID: dict[str, str] = json.loads(FIXTURE.with_name("edit-words.json").read_text(encoding="utf-8"))
KINDS = ("dataset", "table", "column", "relationship", "coverage", "endpoint")
REMOVABLE = [(kind, pointer) for kind in KINDS for pointer in LISTED[kind]]

MODELS: Mapping[str, type[DescModel]] = {
    "dataset": DatasetFields,
    "table": TableFields,
    "column": ColumnFields,
    "relationship": RelationshipFields,
    "coverage": CoverageFields,
    "endpoint": EndpointFields,
}
KEPT: Mapping[str, Mapping[str, str]] = {
    "dataset": {
        "/label": "every descriptor has one",
        "/fields/source": "where the release came from: a record, not a word about it",
        "/fields/data_use": "the terms the data may be used under, which the search filters by",
        "/fields/disclosure": "what is hidden",
        "/fields/packs": "which packs a build and a query ask",
    },
    "table": {
        "/label": "every descriptor has one",
        "/fields/role": "what the table is to a query",
        "/fields/primary_key": "how rows are told apart",
        "/fields/maps_to": "what a concept finds",
        "/fields/time_origin": "what times are counted from",
        "/fields/source": "how the file is read",
        "/fields/withhold_under_k": "what is hidden",
    },
    "column": {
        "/label": "every descriptor has one",
        "/fields/datatype": "how cells are read",
        "/fields/units": "what a threshold is compared in",
        "/fields/range": "which cells are valid",
        "/fields/permissible_values": "which cells are valid",
        "/fields/missing_codes": "which cells are missing, and why",
        "/fields/identifier": "what is hidden",
        "/fields/maps_to": "what a concept finds",
        "/fields/derived": "how the column was made",
        "/fields/list_syntax": "how cells are read",
        "/fields/completeness": "what an absent value means",
        "/fields/source": "which column of the file is read",
        "/fields/absent": "which cells are absent",
        "/fields/assumed": "what a missing code is read as",
    },
    "relationship": {
        "/label": "every descriptor has one",
        "/fields/child_table": "what is joined",
        "/fields/child_columns": "what is joined",
        "/fields/parent_table": "what is joined",
        "/fields/parent_columns": "what is joined",
        "/fields/cardinality": "how many rows a unit can have",
        "/fields/role": "which of two relationships a path takes",
    },
    "coverage": {
        "/label": "every descriptor has one",
        "/fields/relationship": "whose rows are complete",
        "/fields/parents": "of whom they are",
        "/fields/record_filter": "which of them are",
        "/fields/parent_scope": "of whom they are",
    },
    "endpoint": {
        "/label": "every descriptor has one",
        "/fields/table": "what a time to an event is read from",
        "/fields/time_column": "what a time to an event is read from",
        "/fields/status_column": "what a time to an event is read from",
        "/fields/event_coding": "which rows have the event",
        "/fields/time_origin": "what times are counted from",
        "/fields/entry": "from when a unit is at risk",
        "/fields/maps_to": "what a concept finds",
    },
}
"""The fields that the page doesn't offer to remove, each with what reads it."""

TARGET = {
    "dataset": "dataset",
    "table": "trees",
    "column": "trees.variety",
    "relationship": "rel:harvests.tree_id",
    "coverage": "cov:harvests.tree_id",
    "endpoint": "ep:felled",
}
COVERAGE: Json = {
    "kind": "coverage",
    "id": "cov:harvests.tree_id",
    "label": "Harvests are all there",
    "fields": {"relationship": "rel:harvests.tree_id", "parents": "all"},
}
DAYS: Json = {
    "kind": "column",
    "id": "trees.days",
    "label": "Days",
    "fields": {
        "datatype": "time_offset",
        "units": "d",
        "derived": {"op": "arith", "operator": "*", "args": ["height_m", 100]},
    },
}
ENDPOINT: Json = {
    "kind": "endpoint",
    "id": "ep:felled",
    "label": "Felled",
    "fields": {
        "table": "trees",
        "time_column": "days",
        "status_column": "variety",
        "event_coding": {"event": ["pear"], "censored": ["apple", "plum"]},
        "entry": "at_origin",
    },
}
WORDS: Mapping[tuple[str, str], Any] = {
    ("dataset", "/definition"): "Datasetdefinition of the orchard",
    ("dataset", "/fields/name"): "Namedorchard",
    ("dataset", "/fields/description"): "Describedorchard at length",
    ("dataset", "/fields/license"): "Licensedorchard",
    ("dataset", "/fields/domain_tags"): ["taggedorchard"],
    ("dataset", "/fields/citation"): ["Citedorchard"],
    ("dataset", "/fields/references"): ["Referencedorchard"],
    ("table", "/definition"): "Tabledefinition of the trees",
    ("table", "/fields/grain"): "Grainoftrees",
    ("column", "/definition"): "Columndefinition of the variety",
    ("column", "/fields/concepts"): [
        {"system": "NCIT", "code": "C1", "label": "Conceptoftrees", "relation": "exact"}
    ],
    ("relationship", "/definition"): "Relationshipdefinition of the harvests",
    ("coverage", "/definition"): "Coveragedefinition of the harvests",
    ("endpoint", "/definition"): "Endpointdefinition of the felling",
}
"""Each listed field's value in the draft: a text that nothing else holds."""


TALL: Json = {"kind": "value", "column": "trees.height_m", "range": {"gte": 3}}
APPLES: Json = {"kind": "value", "column": "trees.variety", "values": ["apple"]}
PEARS: Json = {"kind": "value", "column": "trees.variety", "values": ["pear"]}
LIGHT: Json = {
    "kind": "exists",
    "table": "harvests",
    "where": [{"kind": "value", "column": "harvests.kg", "range": {"lt": 12}}],
}
DOCUMENT: Json = {
    "aibi": "1",
    "dataset": "orchard@draft",
    "unit": "trees",
    "cohorts": {"pears": {"all": [PEARS]}, "apples": {"all": [APPLES]}},
    "views": [
        {
            "analysis": "summary.distribution",
            "cohorts": ["pears", "apples"],
            "params": {"columns": [{"column": "trees.height_m"}, {"column": "trees.variety"}]},
        },
        {
            "analysis": "compare.existence",
            "cohorts": ["pears", "apples"],
            "params": {"predicates": [TALL, LIGHT]},
        },
        {
            "analysis": "summary.members",
            "cohorts": ["pears"],
        },
        {
            "analysis": "survival.km",
            "cohorts": ["pears", "apples"],
            "params": {"endpoint": "ep:felled"},
        },
    ],
}
REFUSED: Json = {**DOCUMENT, "unit": "varieties"}
ASKED: tuple[tuple[str, Json], ...] = (
    ("count_cohort", {"document": DOCUMENT}),
    ("validate_document", {"document": DOCUMENT}),
    ("run_analysis", {"document": DOCUMENT}),
    ("list_analyses", {"dataset": "orchard", "release": "draft", "unit": "trees"}),
    ("count_cohort", {"document": REFUSED}),
)
"""What is asked of the draft: counts, readbacks, results of four kinds, what applies to a unit
and a refusal."""

NAMES = re.compile(r"[0-9a-f]{64}|iss:[0-9A-Z]+")
"""The digests, and the ids of issuances: every one is a release's own, or a call's."""


def _members(pairs: list[tuple[str, Any]]) -> list[tuple[str, Any]]:
    """An object as its members in order: two keys that ``NAMES`` hides are one text."""
    return sorted(pairs, key=repr)


def _told(world: World) -> list[Any]:
    """What ``ASKED`` is answered, without the draft's own digest and what is named by it."""
    catalog = catalog_of(world)
    told: list[Any] = []
    refused: list[bool] = []
    for tool, body in ASKED:
        found = answer(catalog, tool, body)
        refused.append(isinstance(found, list))
        dumped = json.dumps(
            [one.model_dump(mode="json") for one in found]
            if isinstance(found, list)
            else found.model_dump(mode="json"),
        )
        told.append(json.loads(NAMES.sub("*", dumped), object_pairs_hook=_members))
    assert refused == [False] * (len(ASKED) - 1) + [True], told
    return told


def _set(descriptor: str, pointer: str, value: Any) -> Json:
    return {"op": "set", "descriptor": descriptor, "pointer": pointer, "value": value}


@pytest.fixture
def full(world: World, orchard: Orchard) -> World:
    """The orchard, its published release with every listed field in it."""
    world.publish("orchard", orchard())
    world.curate(
        "orchard",
        {"op": "put", "descriptor": COVERAGE},
        {"op": "put", "descriptor": DAYS},
        {"op": "put", "descriptor": ENDPOINT},
        *(_set(TARGET[kind], pointer, value) for (kind, pointer), value in WORDS.items()),
        _set("trees.height_m", "/fields/units", "m"),
    )
    return world


def _changed(world: World, edit: Json) -> tuple[EditsPreview, list[Any], list[Any], bool]:
    """What the preview of an edit says; what is told of the draft before and after it; and whether
    the draft's tables, statistics and report are the release's own blobs still."""
    store = world.store
    opened = world.open("orchard")
    before = _told(world)
    edits = EditsPreviewRequest.model_validate({"draft": opened.draft, "edits": [edit]}).edits
    preview = edits_preview(store, "orchard", opened.draft, edits, ADA)
    draft = world.change("orchard", opened, opened.draft, edit)
    with store.pin() as pin:
        one, two = pin.manifest(opened.draft), pin.manifest(draft)
    same = (one.tables, one.statistics, one.report) == (two.tables, two.statistics, two.report)
    return preview, before, _told(world), same


@pytest.mark.parametrize("kind", KINDS)
def test_every_field_is_listed_or_says_what_reads_it(kind: str) -> None:
    fields = {f"/fields/{name}" for name in MODELS[kind].model_fields}
    assert not set(LISTED[kind]) & set(KEPT[kind])
    assert set(LISTED[kind]) | set(KEPT[kind]) == fields | {"/label", "/definition"}
    assert set(SEARCHED) == set(KINDS)
    assert set(SEARCHED[kind]) <= {*LISTED[kind], "/label"}


def test_the_page_says_no_more_of_a_removal_than_is_tested_here() -> None:
    assert SAID["offered"] == (
        "A field can be confirmed as it stands, or removed, by the button beside it. A removal of "
        "a field is offered only where no count, no result and no build reads the field."
    )
    assert SAID["statement"] == (
        "All of it is confirmed at once, as it stands, by the button below, since its fields say "
        "one thing together. Its label and its definition can be confirmed by themselves too, or "
        "the definition removed, by the button beside each. A removal of a field is offered only "
        "where no count, no result and no build reads the field."
    )


@pytest.mark.parametrize(("kind", "pointer"), REMOVABLE)
def test_removing_a_listed_field_changes_no_count_result_build_or_statistic(
    full: World, kind: str, pointer: str
) -> None:
    edit = {"op": "remove", "descriptor": TARGET[kind], "pointer": pointer}
    preview, before, after, same = _changed(full, edit)
    assert [(found.descriptor, found.pointer) for found in preview.changes] == [
        (TARGET[kind], pointer)
    ]
    assert (preview.rebuilds, preview.statistics) == ([], [])
    assert (preview.report_may_change, preview.other_may_change) == (False, False)
    moved = preview.disclosure
    assert moved.min_cell_count.before == moved.min_cell_count.after
    assert moved.allow_row_ids.before == moved.allow_row_ids.after
    for pair in (moved.withheld, moved.identifiers, moved.memberships, moved.read_out):
        assert (pair.on, pair.off) == ([], [])
    assert moved.counting == []
    assert same
    assert after == before


@pytest.mark.parametrize(
    "edit",
    [
        {"op": "remove", "descriptor": "trees.height_m", "pointer": "/fields/units"},
        {"op": "remove", "descriptor": "trees.height_m", "pointer": "/fields/missing_codes"},
        {"op": "remove", "descriptor": "cov:harvests.tree_id", "pointer": "/fields/parents"},
        {"op": "remove", "descriptor": "ep:felled", "pointer": "/fields/entry"},
    ],
    ids=lambda edit: str(edit["pointer"]),
)
def test_the_comparison_tells_a_field_that_is_read(full: World, edit: Json) -> None:
    """The mutants of the comparison above: a field that something reads, removed, is told."""
    _, before, after, _ = _changed(full, edit)
    assert after != before


def test_the_search_finds_a_dataset_by_the_listed_fields_that_the_page_says_it_does(
    full: World,
) -> None:
    def finds(text: str) -> bool:
        found = answer(catalog_of(full), "search_catalog", {"text": text})
        return "orchard" in json.dumps(cast(Any, found).model_dump(mode="json")["hits"])

    for (kind, pointer), value in WORDS.items():
        [text] = [value] if isinstance(value, str) else value
        text = text["label"] if isinstance(text, dict) else text
        searched = pointer in SEARCHED[kind]
        assert finds(text) is searched, (kind, pointer)
        full.curate("orchard", {"op": "remove", "descriptor": TARGET[kind], "pointer": pointer})
        assert not finds(text), (kind, pointer)
    for kind, target in TARGET.items():
        full.curate("orchard", _set(target, "/label", f"Labelof{kind}"))
        assert finds(f"Labelof{kind}") is ("/label" in SEARCHED[kind]), kind
