"""A declared assumption at the seam, in the build, the statistics and the report (SPEC §5.4,
§6.2, D270, D277, D450), over the ledger (``tests.core.ledger``, non-biomedical).

The metamorphic property: a ledger whose ``paid`` declares ``assumed`` gives the same typed tables,
statistics (but the ``assumed`` total) and answers, from the reference evaluator and from SQL on
both of D449's paths, as the same ledger with its tokens written as the value and no assumption.
"""

import json
import shutil
import sqlite3
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path
from typing import Any, cast

import pytest
from pydantic import JsonValue
from tests.core.catalog.world import World, ticking_clock
from tests.core.ledger import ASSUMED, PAID, REGISTRY, Ledger

from aibi.core.catalog.service import Catalog
from aibi.core.catalog.tools import BY_NAME, call
from aibi.core.engine import grouped
from aibi.core.engine.data import EMPTY, PRESENT, Cell
from aibi.core.engine.evaluate import evaluate
from aibi.core.engine.resolve import resolve
from aibi.core.engine.worker import Workers
from aibi.core.importers.run import reimport_dataset
from aibi.core.schema.cohorts import CohortCounts
from aibi.core.schema.curation import ChangeRequest
from aibi.core.schema.descriptors import Assumed
from aibi.core.schema.limits import ImportLimits, QueryLimits
from aibi.core.schema.loading import load_document
from aibi.core.schema.pack_api import ImportOptions
from aibi.core.schema.semantics import ObservationState
from aibi.core.store import cells as cells_module
from aibi.core.store import derive, erasure, sessions, statistics
from aibi.core.store.build import read_report
from aibi.core.store.cells import ColumnCells
from aibi.core.store.erasure import erase
from aibi.core.store.sources import ErrorCell
from aibi.core.store.store import Store

UNKNOWN = ObservationState.UNKNOWN
WORKERS = Workers(QueryLimits())
NO = Assumed(value="no", tokens=["", "n.a."])


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    (tmp_path / "imports").mkdir()
    found = World(tmp_path, Store(tmp_path / "data", clock=ticking_clock()))
    yield found
    found.store.close()


def publish(world: World, dataset: str, ledger: Ledger) -> str:
    return world.publish(dataset, ledger.write(), registry=REGISTRY, pack="ledger").manifest


def stats(world: World, manifest: str) -> dict[str, Any]:
    found = world.store.manifest(manifest).statistics
    assert found is not None
    return cast(dict[str, Any], statistics.decode(world.store.blobs.read(found)))


def report(world: World, manifest: str) -> list[dict[str, JsonValue]]:
    found = world.store.manifest(manifest).report
    assert found is not None
    return read_report(world.store.blobs.read(found))


def latest(world: World, dataset: str) -> str:
    found = world.store.latest(dataset)
    assert found is not None
    return found.manifest


def blobs(world: World, manifest: str) -> dict[str, str]:
    return {entry.id: entry.hash for entry in world.store.manifest(manifest).tables}


def without_assumed(found: Mapping[str, Any]) -> dict[str, Any]:
    tables = json.loads(json.dumps(found))
    for table in tables.values():
        for column in table["columns"].values():
            column.pop("assumed", None)
    return cast(dict[str, Any], tables)


# --- The seam ---------------------------------------------------------------------------------


def test_a_token_reads_as_the_present_value_and_is_counted() -> None:
    column = ColumnCells("category", {"NA": "UNKNOWN"}, None, NO)
    read = [column.cell(token) for token in ("", "n.a.", "no", "yes", "NA", "N.A.", " n.a.")]
    assert read == [
        Cell(PRESENT, "no"),
        Cell(PRESENT, "no"),
        Cell(PRESENT, "no"),
        Cell(PRESENT, "yes"),
        Cell(UNKNOWN),
        Cell(PRESENT, "N.A."),
        Cell(PRESENT, " n.a."),
    ]
    assert column.assumed == 2


def test_a_null_stays_unknown_with_the_empty_token_declared() -> None:
    """``""`` is the text with no characters, never a null (a typed source's ``None``)."""
    column = ColumnCells("category", None, None, NO)
    assert column.cell(None) == EMPTY
    assert column.cell("") == Cell(PRESENT, "no")
    assert column.assumed == 1


def test_error_cells_and_non_finite_numbers_are_never_assumed() -> None:
    tokens = Assumed(value="no", tokens=["#N/A", "Infinity", "NaN", "nan"])
    column = ColumnCells("category", None, None, tokens)
    for value in (ErrorCell("#N/A"), float("nan"), float("inf")):
        assert column.cell(value).state is UNKNOWN
    assert column.cell("NaN") == Cell(PRESENT, "no")
    assert column.cell(7) == Cell(PRESENT, "7")
    assert column.assumed == 1


def test_only_text_is_assumed_whatever_a_typed_value_would_print() -> None:
    """A workbook's number ``0``, boolean, date or datetime is PRESENT as itself though its text
    is a token, where the same text in a CSV is assumed (D450)."""
    tokens = Assumed(
        value="no",
        tokens=["", "0", "0.0", "2020-01-01", "2020-01-01T00:00:00", "False", "false", "true"],
    )
    column = ColumnCells("category", None, None, tokens)
    typed: list[tuple[Any, str]] = [
        (0, "0"),
        (0.0, "0"),
        (False, "false"),
        (True, "true"),
        (date(2020, 1, 1), "2020-01-01"),
        (datetime(2020, 1, 1), "2020-01-01T00:00:00"),
    ]
    for value, shown in typed:
        assert column.cell(value) == Cell(PRESENT, shown), value
    assert column.assumed == 0
    for text in ("0", "False", "2020-01-01", ""):
        assert column.cell(text) == Cell(PRESENT, "no")
    assert column.assumed == 4


def test_a_missing_code_comes_before_the_assumption() -> None:
    """``check_release`` refuses a token that is a missing code; were one met anyway, the code
    wins and the cell stays missing."""
    column = ColumnCells("category", {"n.a.": "NOT_ASSESSED"}, None, NO)
    assert column.cell("n.a.").state.value == "NOT_ASSESSED"
    assert column.cell("") == Cell(PRESENT, "no")
    assert column.assumed == 1


def test_without_an_assumption_nothing_is_counted() -> None:
    column = ColumnCells("category", None)
    assert column.cell("") == EMPTY
    assert column.assumed == 0


def test_erasure_and_derivation_never_pass_an_assumption(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Erasure compares a person's values, and derivation reads values, as the source holds them
    (D290): their ``ColumnCells`` are given no assumption, and an erasure of a ledger finds and
    removes as many terms with the assumption as without."""
    given: list[object] = []
    original = cells_module.ColumnCells

    class Spy(original):  # type: ignore[valid-type, misc]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            given.append(args[3] if len(args) > 3 else kwargs.get("assumed"))
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(erasure, "ColumnCells", Spy)
    monkeypatch.setattr(derive, "ColumnCells", Spy)
    for dataset, ledger in (("ledger", Ledger()), ("twin", Ledger().substituted())):
        publish(world, dataset, ledger)
        source, confinement = world._source(dataset, replace(ledger, drop=("a1",)).write())
        options = ImportOptions(
            dataset=dataset, reader=confinement, limits=ImportLimits(), at=world.store.now()
        )
        reimport_dataset(
            world.store, source, options, "operator:Ada", registry=REGISTRY, pack="ledger"
        )
    erased = erase(world.store, "ledger", "accounts", ["a1"], "operator:Ada")
    twin = erase(world.store, "twin", "accounts", ["a1"], "operator:Ada")
    assert given
    assert set(given) == {None}
    assert (erased.terms, erased.withdrawn) == (twin.terms, twin.withdrawn)


# --- The build: tables, statistics and the report ---------------------------------------------


def test_the_typed_tables_are_the_twin_s_and_the_total_is_kept(world: World) -> None:
    assumed = publish(world, "ledger", Ledger())
    twin = publish(world, "twin", Ledger().substituted())
    assert blobs(world, assumed) == blobs(world, twin)
    counted, plain = stats(world, assumed), stats(world, twin)
    assert without_assumed(counted) == plain
    expected = sum(cell in ("", "n.a.") for cell in PAID)
    assert counted["invoices"]["columns"]["paid"]["assumed"] == expected == 4
    assert [n for n in report(world, assumed) if n["kind"] == "assumed"] == [
        {
            "kind": "assumed",
            "subject": "invoices.paid",
            "message": [
                {"text": "Cells read as the value the column's declared assumption names (D450)"}
            ],
            "count": 4,
        }
    ]
    assert [n for n in report(world, twin) if n["kind"] == "assumed"] == []


def test_nothing_is_written_for_a_release_without_an_assumption(world: World) -> None:
    """The statistics and report of a release without ``assumed`` hold no trace of it: they are
    what main wrote (the golden ids and digests of every existing release are the evidence)."""
    manifest = world.store.manifest(publish(world, "twin", Ledger().substituted()))
    assert manifest.statistics is not None
    assert manifest.report is not None
    for blob in (manifest.statistics, manifest.report, manifest.descriptors):
        assert b"assumed" not in world.store.blobs.read(blob)


def test_a_declared_assumption_with_no_cell_to_assume(world: World) -> None:
    """A total of 0 is written, and a note: whether a column declares an assumption is the
    descriptors', and the queue lists the notes, so none depends on the total (D277, D450)."""
    manifest = publish(world, "ledger", Ledger(paid=("yes", "no", "yes", "no")))
    assert stats(world, manifest)["invoices"]["columns"]["paid"]["assumed"] == 0
    [note] = [n for n in report(world, manifest) if n["kind"] == "assumed"]
    assert (note["subject"], note["count"]) == ("invoices.paid", 0)


def _set(field: str, value: JsonValue) -> dict[str, JsonValue]:
    return {
        "op": "set",
        "descriptor": "invoices.paid",
        "pointer": f"/fields/{field}",
        "value": value,
    }


EDITS: dict[str, tuple[dict[str, JsonValue], Ledger]] = {
    "set": (_set("assumed", dict(ASSUMED)), Ledger()),
    "value": (
        _set("assumed", {"value": "yes", "tokens": ["", "n.a."]}),
        Ledger(assumed={"value": "yes", "tokens": ["", "n.a."]}),
    ),
    "added token": (
        _set("assumed", {"value": "no", "tokens": ["", "-", "n.a."]}),
        Ledger(assumed={"value": "no", "tokens": ["", "-", "n.a."]}),
    ),
    "removed token": (
        _set("assumed", {"value": "no", "tokens": [""]}),
        Ledger(assumed={"value": "no", "tokens": [""]}),
    ),
    "removed": (
        {"op": "remove", "descriptor": "invoices.paid", "pointer": "/fields/assumed"},
        Ledger(assumed=None),
    ),
}
"""Each edit of ``assumed`` in a session, and the ledger a fresh import of which it must equal."""


@pytest.mark.parametrize("edit", sorted(EDITS))
def test_every_edit_of_the_assumption_rebuilds_the_table(world: World, edit: str) -> None:
    """``assumed`` is a field that affects parsing (``_PARSE_FIELDS``, D220): a session's edit of
    it gives the typed table and statistics a fresh import with it gives."""
    change, fresh = EDITS[edit]
    base = Ledger(assumed=None, record_filter=None) if edit == "set" else Ledger(record_filter=None)
    publish(world, "ledger", base)
    world.curate("ledger", change)
    manifest = latest(world, "ledger")
    expected = publish(world, "fresh", replace(fresh, record_filter=None))
    assert blobs(world, manifest) == blobs(world, expected)
    assert stats(world, manifest) == stats(world, expected)


def test_a_recount_from_the_blob_keeps_the_assumed_total(world: World) -> None:
    """A permissible-values edit reuses the table's blob and counts its statistics again from it
    (D270), whose cells no longer show which were assumed: the total is the base's."""
    publish(world, "ledger", Ledger())
    values: JsonValue = {"values": [{"value": "no"}, {"value": "partly"}, {"value": "yes"}]}
    world.curate("ledger", _set("permissible_values", values))
    manifest = latest(world, "ledger")
    expected = publish(world, "fresh", Ledger(permissible=("no", "partly", "yes")))
    assert blobs(world, manifest) == blobs(world, expected)
    found = stats(world, manifest)["invoices"]["columns"]["paid"]
    assert found == stats(world, expected)["invoices"]["columns"]["paid"]
    assert found["assumed"] == 4
    assert found["distribution"]["categories"] == [["no", 7], ["partly", 0], ["yes", 4]]


# --- A draft change follows the descriptors ---------------------------------------------------


def assumed_notes(world: World, manifest: str) -> list[dict[str, JsonValue]]:
    return [n for n in report(world, manifest) if n["kind"] == "assumed"]


def report_hash(world: World, manifest: str) -> str | None:
    return world.store.manifest(manifest).report


def test_a_draft_that_removes_the_assumption_drops_the_note(world: World) -> None:
    base = publish(world, "ledger", Ledger(record_filter=None))
    assert [n["count"] for n in assumed_notes(world, base)] == [4]
    world.curate("ledger", EDITS["removed"][0])
    manifest = latest(world, "ledger")
    assert assumed_notes(world, manifest) == []
    fresh = publish(world, "fresh", Ledger(assumed=None, record_filter=None))
    assert report(world, manifest) == report(world, fresh)


def test_a_draft_that_adds_the_assumption_adds_the_note_with_its_total(world: World) -> None:
    publish(world, "ledger", Ledger(assumed=None, record_filter=None))
    assert assumed_notes(world, latest(world, "ledger")) == []
    world.curate("ledger", EDITS["set"][0])
    manifest = latest(world, "ledger")
    fresh = publish(world, "fresh", Ledger(record_filter=None))
    assert [n["count"] for n in assumed_notes(world, manifest)] == [4]
    assert assumed_notes(world, manifest) == assumed_notes(world, fresh)
    assert report(world, manifest) == report(world, fresh)


def test_a_draft_that_changes_the_assumption_gives_the_note_the_new_total(world: World) -> None:
    publish(world, "ledger", Ledger(record_filter=None))
    world.curate("ledger", EDITS["removed token"][0])
    manifest = latest(world, "ledger")
    assert [n["count"] for n in assumed_notes(world, manifest)] == [2]
    assert report(world, manifest) == report(
        world,
        publish(
            world,
            "fresh",
            Ledger(assumed={"value": "no", "tokens": [""]}, record_filter=None),
        ),
    )


def test_a_draft_that_leaves_the_assumption_keeps_the_report_byte_for_byte(world: World) -> None:
    base = publish(world, "ledger", Ledger())
    values: JsonValue = {"values": [{"value": "no"}, {"value": "partly"}, {"value": "yes"}]}
    world.curate("ledger", _set("permissible_values", values))
    assert report_hash(world, latest(world, "ledger")) == report_hash(world, base)
    other = publish(world, "other", Ledger().substituted())
    world.curate(
        "other",
        {"op": "set", "descriptor": "invoices.paid", "pointer": "/label", "value": "Paid"},
    )
    assert report_hash(world, latest(world, "other")) == report_hash(world, other)


def test_a_draft_that_leaves_the_assumption_keeps_a_format_1_report_byte_for_byte(
    tmp_path: Path,
) -> None:
    """A base report of ``aibi.import-report/1`` (a store written before D397, restored from
    ``fixtures/stores/report-1``) is kept as it is, not rewritten as format 2, by a draft change
    that touches nothing of ``assumed``: for a format 2 report a rewrite gives the same bytes, so
    only this base shows the shortcut."""
    fixture = Path(__file__).resolve().parents[4] / "fixtures" / "stores" / "report-1"
    meta = json.loads((fixture / "app.json").read_text())
    (tmp_path / "data").mkdir()
    database = sqlite3.connect(tmp_path / "data" / "app.db")
    database.execute(f"PRAGMA page_size = {int(meta['page_size'])}")
    database.executescript((fixture / "app.sql").read_text())
    database.execute(f"PRAGMA user_version = {int(meta['user_version'])}")
    database.commit()
    database.close()
    shutil.copytree(fixture / "blobs", tmp_path / "data" / "blobs")
    shutil.copytree(fixture / "imports", tmp_path / "imports")
    store = Store(tmp_path / "data")
    try:

        def stored(label: int) -> bytes:
            found = store.manifest(store.resolve("hostile", label).manifest).report
            assert found is not None
            return store.blobs.read(found)

        before = stored(1)
        assert b'"format":"aibi.import-report/1"' in before
        opened = sessions.open_session(store, "hostile", "operator:ada")
        edit = {"op": "set", "descriptor": "b", "pointer": "/definition", "value": "B again"}
        request = ChangeRequest.model_validate({"edits": [edit]})
        draft = sessions.change(
            store, "hostile", opened.handle, opened.draft, request, "operator:ada"
        )
        label = sessions.publish(store, "hostile", opened.handle, draft, "operator:ada").label
        assert label != 1
        assert stored(label) == before
    finally:
        store.close()


def test_a_recount_of_a_reused_table_keeps_the_note_s_total(world: World) -> None:
    """A table reused with a statistics blob counted again from it (``test_a_recount_from_the_
    blob_keeps_the_assumed_total``) keeps the base's total in the note: the note follows the
    recounted statistics."""
    publish(world, "ledger", Ledger())
    values: JsonValue = {"values": [{"value": "no"}, {"value": "partly"}, {"value": "yes"}]}
    world.curate("ledger", _set("permissible_values", values))
    assert [n["count"] for n in assumed_notes(world, latest(world, "ledger"))] == [4]


# --- The metamorphic property ------------------------------------------------------------------

UNIT_ACCOUNTS: dict[str, list[Any]] = {
    "unpaid": [
        {"kind": "exists", "table": "invoices",
         "where": [{"kind": "value", "column": "invoices.paid", "values": ["no"]}]}
    ],
    "unpaid_flag": [
        {"kind": "exists", "table": "invoices",
         "where": [{"kind": "value", "column": "invoices.paid_flag", "values": ["false"]}]}
    ],
    "all_paid": [
        {"kind": "exists", "table": "invoices", "quantifier": "every",
         "where": [{"kind": "value", "column": "invoices.paid", "values": ["yes"]}]}
    ],
    "two_unpaid": [
        {"kind": "exists", "table": "invoices", "min_count": 2,
         "where": [{"kind": "value", "column": "invoices.paid", "values": ["no"]}]}
    ],
    "any_invoice": [{"kind": "exists", "table": "invoices"}],
    "gold": [{"kind": "value", "column": "accounts.tier", "values": ["gold"]}],
}  # fmt: skip
UNIT_INVOICES: dict[str, list[Any]] = {
    "unpaid": [{"kind": "value", "column": "invoices.paid", "values": ["no"]}],
    "paid_flag": [{"kind": "value", "column": "invoices.paid_flag", "values": ["true"]}],
    "gold_and_unpaid": [
        {"kind": "value", "column": "invoices.paid", "values": ["no"]},
        {"kind": "value", "column": "accounts.tier", "values": ["gold"]},
    ],
}


def document(dataset: str, unit: str, cohorts: Mapping[str, Sequence[Any]]) -> dict[str, Any]:
    return {
        "aibi": "1",
        "dataset": dataset,
        "unit": unit,
        "cohorts": {name: {"all": list(clauses)} for name, clauses in cohorts.items()},
    }


def by_evaluator(
    store: Store, dataset: str, manifest: str, written: Mapping[str, Any]
) -> dict[str, tuple[int, ...]]:
    loaded = load_document(json.dumps(written))
    assert loaded.document is not None
    resolution = resolve(loaded.document, {dataset: store.load(manifest)}, loaded.positions)
    assert resolution.refusals == []
    found: dict[str, tuple[int, ...]] = {}
    for name, cohort in resolution.cohorts.items():
        result = evaluate(cohort)
        reasons = tuple(
            result.unknown_by_reason[reason] for reason in sorted(result.unknown_by_reason)
        )
        found[name] = (result.n_true, result.n_false, result.n_unknown, *reasons)
    return found


def by_sql(catalog: Catalog, written: Mapping[str, Any]) -> dict[str, tuple[int, ...]]:
    answer = call(
        catalog, BY_NAME["count_cohort"], json.dumps({"document": dict(written)}).encode()
    )
    assert isinstance(answer, CohortCounts), answer
    found: dict[str, tuple[int, ...]] = {}
    for named in answer.counts:
        population = named.count.population
        by_reason = population.unknown_by_reason
        assert by_reason is not None
        reasons = tuple(cast(int, by_reason[reason]) for reason in sorted(by_reason))
        found[named.cohort.data] = (
            cast(int, population.n_true),
            cast(int, population.n_false),
            cast(int, population.n_unknown),
            *reasons,
        )
    return found


@pytest.mark.parametrize("budget", [0, grouped.ROW_BUDGET], ids=["main", "one-group"])
def test_an_assumption_answers_as_its_tokens_written_as_the_value(
    world: World, monkeypatch: pytest.MonkeyPatch, budget: int
) -> None:
    """Every answer over the ledger, by the reference evaluator and by SQL, on main's path and on
    the one-group path of the grouped coverage (D449), is the twin's."""
    monkeypatch.setattr(grouped, "ROW_BUDGET", budget)
    admitted: set[str] = set()
    original = grouped.admitted

    def spy(coverages: Any) -> frozenset[str]:
        found = original(coverages)
        admitted.update(found)
        return found

    monkeypatch.setattr(grouped, "admitted", spy)
    manifests = {
        "ledger": publish(world, "ledger", Ledger()),
        "twin": publish(world, "twin", Ledger().substituted()),
        "raw": publish(world, "raw", Ledger(assumed=None, record_filter=None)),
    }
    catalog = Catalog(world.store, workers=WORKERS)
    seen: dict[str, list[dict[str, tuple[int, ...]]]] = {}
    for dataset, manifest in manifests.items():
        for unit, cohorts in (("accounts", UNIT_ACCOUNTS), ("invoices", UNIT_INVOICES)):
            written = document(dataset, unit, cohorts)
            evaluated = by_evaluator(world.store, dataset, manifest, written)
            assert by_sql(catalog, written) == evaluated, (dataset, unit)
            seen.setdefault(dataset, []).append(evaluated)
    assert seen["ledger"] == seen["twin"]
    assert admitted == ({"rel:invoices.account_id"} if budget else set())
    assert seen["raw"] != seen["ledger"], "the assumption decides some answer"
