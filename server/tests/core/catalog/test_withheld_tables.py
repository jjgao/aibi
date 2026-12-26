"""A table withheld whole under a disclosure setting (SPEC §5.3, D451): a table that declares
``withhold_under_k: true`` serves no catalogue statistic wherever an effective *k* applies (the
floor's, the dataset's or a draft's published one), whatever its counts; it is no unit there;
and the compiler is told none of its rows (D449). Without *k* it is served as any table.

- Every served surface (``describe_dataset``, ``describe_column`` of every column, a search hit,
  ``min_rows`` and completeness, the queue's note, the HTML pages) withholds it under *k*, with
  ``SUPPRESSED`` raised alike by every tool, and serves it at *k* None. A flagged table whose
  descriptors its pack declares from the format (D451's pack duty) serves the same under *k*
  over rows that cross every threshold of D228's inference, and without the flag it does not
  (power); every descriptor field an importer derives from a table's rows is served under *k*,
  flagged or not, D451's stated residual (a general gap of §8.4 and D271), which a test pins.
- The one predicate of which tables may be the unit (``data.Units``) is read by resolution and
  applicability alike: for every table of a release (keyed, unkeyed, a coverage table by its
  role or by a coverage's naming, keyed or not, flagged) under *k* or not, with a unit named or
  none, ``validate_document`` refuses exactly the units ``list_analyses`` finds no unit for, and
  each refusal lists the tables that may be.
- A pure-function brute force over every transaction table of up to 12 rows, *k* from 2 to 6 and
  ``m`` of 2 and 3: what the catalogue, the compiler's sizes and the unit predicate give of the
  entries table depends on no row (so pins nothing beyond the transactions' own, D297's
  Limits); without the flag it pins (power). Through the tools, a sweep of journals adds the
  documents with the transactions as the unit that read the entries and the transactions' own
  two-valued collapses, under the same criterion, which counts a pinned total or sum of two as
  well as a pinned count.
- D450's assumed totals are served at *k* None as before (the flag does nothing there) and are
  absent under *k*, as before.
- An AST guard: the statistics blob is decoded only where the disclosure pass reads it.
"""

import ast
import itertools
import json
import re
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any, cast

import pytest
from tests.core.catalog import journal
from tests.core.catalog.test_grouped_sources import REGISTRY as PLOTS
from tests.core.catalog.test_grouped_sources import TABLES, plots, publish
from tests.core.catalog.world import World, orchard_files, ticking_clock
from tests.core.ledger import REGISTRY as LEDGER
from tests.core.ledger import Ledger

import aibi
from aibi.core.analyses import registry
from aibi.core.api.page import catalogue_page, dataset_page
from aibi.core.catalog import disclosure
from aibi.core.catalog.disclosure import (
    References,
    column_output,
    disclose_table,
    withheld_table,
)
from aibi.core.catalog.index import disclosed_of
from aibi.core.catalog.service import Catalog
from aibi.core.engine import grouped
from aibi.core.engine.data import PRESENT, Cell, Units, missing, withheld_tables
from aibi.core.schema.catalog import (
    CatalogHits,
    ColumnDescription,
    DatasetDescription,
    DescribeColumn,
    DescribeDataset,
    ListAnalyses,
    QueueOut,
    QueueRequest,
    SearchCatalog,
)
from aibi.core.schema.descriptors import ColumnFields, Descriptor, TableDescriptor
from aibi.core.schema.refusals import RefusalCode
from aibi.core.schema.semantics import ObservationState
from aibi.core.store import statistics
from aibi.core.store.store import Store
from aibi.core.store.tables import TableSource

FLAG = "/fields/withhold_under_k"
SUPPRESSED = "SUPPRESSED"
SRC = Path(aibi.__file__).parent


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    (tmp_path / "imports").mkdir()
    found = World(tmp_path, Store(tmp_path / "data", clock=ticking_clock()))
    yield found
    found.store.close()


def _flag(table: str = "harvests", value: bool = True) -> dict[str, Any]:
    return {"op": "set", "descriptor": table, "pointer": FLAG, "value": value}


def _codes(caveats: Sequence[Any]) -> set[str]:
    return {str(caveat.code) for caveat in caveats}


def _orchard(world: World, dataset: str, *, harvests: int, flag: bool, setting: int | None) -> None:
    world.publish(dataset, orchard_files(24, harvests=harvests, unparsed=3))
    edits = [_flag()] if flag else []
    if setting is not None:
        edits.append(journal.setting(setting))
    if edits:
        world.curate(dataset, *edits)


def _latest(world: World, dataset: str) -> str:
    found = world.store.latest(dataset)
    assert found is not None
    return found.manifest


def _columns(world: World, dataset: str, table: str) -> list[str]:
    manifest = _latest(world, dataset)
    return sorted(
        d.id
        for d in world.store.descriptors(manifest)
        if d.kind == "column" and d.id.startswith(table + ".")
    )


def served(world: World, catalog: Catalog, dataset: str) -> dict[str, Any]:
    """Every surface that serves a release's statistics, for ``dataset``: its search hit,
    ``describe_dataset``, ``describe_column`` of every column, the queue, and the HTML pages."""
    hits = catalog.search_catalog(SearchCatalog.model_validate({}))
    hit = [one for one in hits.hits if one.dataset == dataset]
    described = catalog.describe_dataset(DescribeDataset.model_validate({"dataset": dataset}))
    found: dict[str, Any] = {
        "search": CatalogHits(hits=hit, total=len(hit), caveats=hits.caveats),
        "dataset": described,
        "queue": catalog.curation_queue(QueueRequest.model_validate({"dataset": dataset})),
        "dataset page": dataset_page("", described, 0),
        "catalogue page": catalogue_page("", CatalogHits(hits=hit, total=1, caveats=[]), 0),
    }
    for table in ("trees", "harvests"):
        for column in _columns(world, dataset, table):
            found[column] = catalog.describe_column(
                DescribeColumn.model_validate({"dataset": dataset, "column": column})
            )
    return found


def _dumped(value: Any, dataset: str) -> str:
    text = value.decode() if isinstance(value, bytes) else value.model_dump_json()
    text = re.sub(r"[0-9a-f]{64}", "<hash>", text)
    text = re.sub(r"\d{4}-\d\d-\d\dT[0-9:.]+Z", "<at>", text)
    return text.replace(dataset, "<dataset>")


KS = [(3, None), (None, 3), (2, 3)]
"""(floor, the dataset's setting): the floor alone, the setting alone, both."""


@pytest.mark.parametrize(("floor", "setting"), KS)
def test_every_surface_withholds_a_flagged_table_under_k(
    world: World, floor: int | None, setting: int | None
) -> None:
    """Under the effective *k*, whichever setting gives it, the flagged ``harvests`` serves no
    count anywhere, every surface carries ``SUPPRESSED`` for it, ``min_rows`` and completeness
    never match it, and the queue serves no note its rows decide (its ``unparsed`` note, D453);
    the unflagged twin under the same *k* serves its rows, its ``grade`` column without
    ``SUPPRESSED``, its unparsed note with its count at reference 0, and is matched."""
    for flag in (True, False):
        dataset = f"o{flag:d}"
        _orchard(world, dataset, harvests=60, flag=flag, setting=setting)
    catalog = world.catalog(floor=floor)
    for flag in (True, False):
        dataset = f"o{flag:d}"
        found = served(world, catalog, dataset)
        described = cast(DatasetDescription, found["dataset"])
        rows = {table.id: table.rows.count for table in described.tables}
        [hit] = cast(CatalogHits, found["search"]).hits
        hit_rows = {table.id: table.rows.count for table in hit.tables}
        queue = cast(QueueOut, found["queue"])
        unparsed = [note for note in queue.queue.notes if note.kind == "unparsed"]
        grade = cast(ColumnDescription, found["harvests.grade"])
        assert rows["trees"] == hit_rows["trees"] == 24
        least = catalog.search_catalog(SearchCatalog.model_validate({"min_rows": 25}))
        if not flag:
            assert rows["harvests"] == hit_rows["harvests"] == 60
            assert [(note.count, note.reference) for note in unparsed] == [
                (
                    3,
                    f"stat:{_latest(world, dataset)}/dataset/report/0?floor={floor}"
                    if floor is not None
                    else f"stat:{_latest(world, dataset)}/dataset/report/0",
                )
            ]
            assert SUPPRESSED not in _codes(grade.caveats)
            assert dataset in {one.dataset for one in least.hits}
            continue
        assert rows["harvests"] is None
        assert hit_rows["harvests"] is None
        assert unparsed == []
        assert queue.queue.notes == []
        assert dataset not in {one.dataset for one in least.hits}
        assert SUPPRESSED in _codes(described.caveats)
        assert SUPPRESSED in _codes(cast(CatalogHits, found["search"]).caveats)
        assert SUPPRESSED in _codes(queue.caveats)
        for column in _columns(world, dataset, "harvests"):
            answer = cast(ColumnDescription, found[column])
            stats = answer.statistics
            assert stats.rows.count is None, column
            counts = stats.states.model_dump()
            assert all(counts[state]["count"] is None for state in counts), column
            assert stats.distribution.model_dump() == {"kind": "none", "reason": "suppressed"}
            assert SUPPRESSED in _codes(answer.caveats), column


@pytest.mark.parametrize(("floor", "setting"), KS)
def test_completeness_never_matches_a_flagged_table(
    world: World, floor: int | None, setting: int | None
) -> None:
    """A completeness filter only a ``trees`` column meets (``planted``, the one date column,
    present in every row): under *k* with ``trees`` flagged its rows and present counts are
    withheld, so no column of it is complete; unflagged, it is."""
    for flag in (True, False):
        dataset = f"c{flag:d}"
        world.publish(dataset, orchard_files(24, harvests=40))
        edits = [_flag("trees")] if flag else []
        if setting is not None:
            edits.append(journal.setting(setting))
        if edits:
            world.curate(dataset, *edits)
    catalog = world.catalog(floor=floor)
    asked = {"completeness": {"min_present": 0.5, "datatype": "date"}}
    found = catalog.search_catalog(SearchCatalog.model_validate(asked))
    assert {one.dataset for one in found.hits} == {"c0"}
    with_k = catalog.search_catalog(SearchCatalog.model_validate({}))
    [hit] = [one for one in with_k.hits if one.dataset == "c1"]
    assert {t.id: t.rows.count for t in hit.tables} == {"trees": None, "harvests": 40}


@pytest.mark.parametrize(("floor", "setting"), [(None, None)])
def test_without_k_a_flagged_table_is_served_as_any(
    world: World, floor: int | None, setting: int | None
) -> None:
    """With no disclosure setting the flag withholds nothing: every surface of the flagged
    release is the unflagged twin's (D271: without *k* every count is shown)."""
    for flag in (True, False):
        _orchard(world, f"o{flag:d}", harvests=60, flag=flag, setting=setting)
    catalog = world.catalog(floor=floor)
    flagged, plain = (served(world, catalog, f"o{flag:d}") for flag in (True, False))
    for name in plain:
        if "." not in name:
            continue
        mine = cast(ColumnDescription, flagged[name])
        theirs = cast(ColumnDescription, plain[name])
        assert _dumped(mine.statistics, "o1") == _dumped(theirs.statistics, "o0"), name
        assert _codes(mine.caveats) == _codes(theirs.caveats), name
    described = cast(DatasetDescription, flagged["dataset"])
    assert {t.id: t.rows.count for t in described.tables} == {"trees": 24, "harvests": 60}
    notes = [cast(QueueOut, found["queue"]).queue.notes for found in (flagged, plain)]
    assert [_dumped(n, "o1") for n in notes[0]] == [_dumped(n, "o0") for n in notes[1]]
    assert [n.count for n in notes[0] if n.kind == "unparsed"] == [3]


JOURNALS = [
    ("",),
    ("", ""),
    ("", "", ""),
    ("open",),
    ("open", "closed"),
    ("open", "open", "closed", "", ""),
    ("closed",) * 3 + ("open",) * 2,
    ("open", "closed", "") * 20,
]
"""Journals whose entries cross every threshold a row-inferring importer would decide on (D228:
two entries of two sides, four, six; one distinct status or two; none present) and lie well past
them (120 entries), all under ``m`` = 2."""


def _entries_served(world: World, catalog: Catalog, dataset: str) -> dict[str, str]:
    """Everything the tools serve about the journal's entries table, masked of names and
    releases: its describe_dataset entry (descriptor included), each column's
    ``describe_column``, its search row and the queue's items that name it."""
    found: dict[str, Any] = {}
    described = catalog.describe_dataset(DescribeDataset.model_validate({"dataset": dataset}))
    [table] = [t for t in described.tables if t.id == "entries"]
    found["table"] = table.model_dump(mode="json")
    for column in _columns(world, dataset, "entries"):
        found[column] = catalog.describe_column(
            DescribeColumn.model_validate({"dataset": dataset, "column": column})
        ).model_dump(mode="json")
    hits = catalog.search_catalog(SearchCatalog.model_validate({"text": dataset}))
    [hit] = [h for h in hits.hits if h.dataset == dataset]
    found["hit"] = [t.model_dump(mode="json") for t in hit.tables if t.id == "entries"]
    queue = catalog.curation_queue(QueueRequest.model_validate({"dataset": dataset}))
    found["queue"] = [
        item
        for item in json.loads(queue.queue.model_dump_json())["fields"]
        + json.loads(queue.queue.model_dump_json())["proposals"]
        + json.loads(queue.queue.model_dump_json())["notes"]
        if "entries" in json.dumps(item)
    ]
    return {
        name: json.dumps(journal.normal(value)).replace(dataset, "<dataset>")
        for name, value in found.items()
    }


@pytest.mark.parametrize(("floor", "setting"), KS)
def test_a_declared_withheld_table_serves_the_same_whatever_its_rows(
    world: World, floor: int | None, setting: int | None
) -> None:
    """Over ``JOURNALS``, whose entries cross every threshold of D228's inference and lie well
    past them, a flagged entries table whose descriptors its pack declares from the format (D451's
    pack duty: the journal pack infers nothing from rows) serves the same on every surface under
    *k*, names and releases masked; without the flag what is served differs (the control). The
    class of inputs is the rows; the descriptors are the pack's declaration, which D451 requires of
    a withheld table, and a row-inferring importer's are its stated residual
    (``test_a_row_inferred_descriptor_of_a_withheld_table_is_served``)."""
    served_by: dict[bool, list[dict[str, str]]] = {True: [], False: []}
    for flag in (True, False):
        for number, statuses in enumerate(JOURNALS):
            dataset = f"d{flag:d}x{number}"
            given = journal.Journal(statuses, m=2, flag=True if flag else None)
            world.publish(dataset, given.write(), registry=journal.REGISTRY, pack="journal")
            if setting is not None:
                world.curate(dataset, journal.setting(setting))
    catalog = Catalog(world.store, floor=floor, registry=journal.REGISTRY)
    for flag in (True, False):
        for number in range(len(JOURNALS)):
            served_by[flag].append(_entries_served(world, catalog, f"d{flag:d}x{number}"))
    first = served_by[True][0]
    assert all(one == first for one in served_by[True])
    assert any(one != served_by[False][0] for one in served_by[False])


def test_a_row_inferred_descriptor_of_a_withheld_table_is_served(world: World) -> None:
    """The stated residual of D451 (tracked in a follow-up issue), pinned, not claimed closed:
    every descriptor field an importer derives from a table's rows, flagged or not (D228's
    datatype and its notes, D229's key, role and cardinality, the queue's proposals), is served
    under *k*, a general gap of §8.4 and D271. One instance: an importer that infers a withheld
    table's descriptors from its rows (here the core's file
    importer, D228: a column is a category when twice its distinct values are at most its present
    cells) serves the inference under *k*. Journals of one and two transactions of no status
    serve the same transactions' outputs, but the entries' ``side`` is proposed a ``string`` over
    two entries and a ``category`` over four, so the flag does not hide the count. D451 makes a
    pack that flags a table declare every such field from the format, never from its rows."""
    proposed: list[Any] = []
    for size in (1, 2):
        dataset = f"inferred{size}"
        transactions = ["txn_id,status"] + [f"t{n}," for n in range(size)]
        entries = ["entry_id,txn_id,side,status"] + [
            f"t{n}-{side},t{n},{side}," for n in range(size) for side in ("debit", "credit")
        ]
        files = {
            "transactions.csv": ("\n".join(transactions) + "\n").encode(),
            "entries.csv": ("\n".join(entries) + "\n").encode(),
        }
        world.publish(dataset, files)
        world.curate(dataset, _flag("entries"))
        catalog = world.catalog(floor=3)
        side = catalog.describe_column(
            DescribeColumn.model_validate({"dataset": dataset, "column": "entries.side"})
        )
        assert side.statistics.rows.count is None
        proposed.append(cast(dict[str, Any], side.descriptor["fields"])["datatype"])
    assert proposed == ["string", "category"]


def test_the_withheld_object_has_every_column_and_state_and_reads_no_count() -> None:
    """``withheld_table`` of three column names: every state of each ``None``, every distribution
    suppressed, ``suppressed`` set, nothing pooled; the tools read every column of it."""
    found = withheld_table(["a", "b", "c"])
    states = [state.value for state in statistics.STATES]
    assert found.n_rows is None
    assert found.suppressed is True
    assert found.pooled == frozenset()
    assert {name: list(by) for name, by in found.states.items()} == dict.fromkeys("abc", states)
    assert all(v is None for by in found.states.values() for v in by.values())
    assert dict(found.distributions) == {n: {"kind": "none", "reason": "suppressed"} for n in "abc"}
    references = References("sha256:" + "0" * 64, None)
    for name in "abc":
        out = column_output("t", name, found, references)
        assert out.rows.count is None


# --- D450's totals --------------------------------------------------------------------------


@pytest.mark.parametrize("floor", [None, 2])
def test_an_assumed_total_is_served_at_k_none_and_not_under_k_as_before(
    world: World, floor: int | None
) -> None:
    """A flagged ``invoices`` table's assumed total (D450) is in ``describe_column``'s message at
    *k* None, where the flag does nothing, and under *k* there is none, as without the flag."""
    for flag in (True, False):
        dataset = f"l{flag:d}"
        world.publish(dataset, Ledger().write(), registry=LEDGER, pack="ledger")
        if flag:
            world.curate(dataset, _flag("invoices"))
    catalog = Catalog(world.store, floor=floor)
    messages: list[str] = []
    for flag in (True, False):
        answer = catalog.describe_column(
            DescribeColumn.model_validate({"dataset": f"l{flag:d}", "column": "invoices.paid"})
        )
        [caveat] = [c for c in answer.caveats if str(c.code) == "ASSUMED_VALUES"]
        messages.append(
            "".join(getattr(p, "text", None) or getattr(p, "data", "") for p in caveat.message)
        )
    assert messages[0] == messages[1]
    assert ("(4 cells assumed)" in messages[0]) == (floor is None)


# --- The unit (one predicate) ---------------------------------------------------------------

KEYED_COVERAGE = {
    **TABLES,
    "plans": (["plan", "area", "every"], ["plan"], "coverage", {"every": "boolean"}),
}
"""The plots with their groups table keyed: a coverage table by its role that has a key."""


@pytest.mark.parametrize("k", [None, 3])
@pytest.mark.parametrize("plans", [None, KEYED_COVERAGE], ids=["unkeyed", "keyed"])
def test_resolution_and_applicability_agree_on_every_table_as_the_unit(
    world: World, monkeypatch: pytest.MonkeyPatch, k: int | None, plans: Any
) -> None:
    """For each table of the plots (keyed ``sites`` and ``visits``, ``notes`` flagged, the
    unkeyed coverage tables ``assign`` and ``assign2``, and ``plans``, a coverage table keyed or
    not; the gate refuses a table a coverage names whose role is not ``coverage``, so the two
    ways of being a coverage table meet here, and the applicability oracle draws them apart) and
    an absent one: ``validate_document`` with it as the unit is refused exactly when
    ``list_analyses`` with it finds no unit for any analysis, the refusal (``INVALID_UNIT``,
    ``UNKNOWN_TABLE`` for the absent one) lists the tables that may be the unit, in order, and
    with no unit named applicability judges only those (``registry._index``). Resolution reads
    each cohort's own release's *k*; a document over two releases of different *k* is not drawn
    here: reading any release's *k* for all would only refuse more (the restrictive direction),
    so it is equivalent for disclosure."""
    if plans is not None:
        monkeypatch.setattr("tests.core.catalog.test_grouped_sources.TABLES", plans)
    publish(world, "p", {**plots(5, 5, 5), "flagged": {"notes": True}}, k)
    catalog = Catalog(world.store, floor=None, registry=PLOTS)
    allowed = ["sites", "visits"] if k is not None else ["notes", "sites", "visits"]
    descriptors = world.store.descriptors(_latest(world, "p"))
    units = Units.of(descriptors, under_k=k is not None)
    assert sorted(units.allowed) == allowed
    assert sorted(registry._index(descriptors, None, units).units) == allowed
    for unit in [*TABLES, "ghost"]:
        written = {"aibi": "1", "dataset": "p", "unit": unit, "cohorts": {"c": {"all": []}}}
        out = world.tool(catalog, "validate_document", {"document": written})
        refusals = list(cast(Any, out).refusals) if not isinstance(out, list) else out
        refused = [r for r in refusals if r.path == "/unit"]
        if unit == "ghost":
            [refusal] = refused
            assert refusal.code == RefusalCode.UNKNOWN_TABLE
            assert [s.model_dump()["data"] for s in refusal.alternatives] == allowed
            continue
        listing = catalog.list_analyses(ListAnalyses.model_validate({"dataset": "p", "unit": unit}))
        applicable = listing.applicable or []
        no_unit = all("unit" in one.missing for one in applicable)
        assert no_unit == (unit not in allowed), unit
        assert bool(refused) == (unit not in allowed), (unit, refused)
        if unit == "notes" and k is not None:
            assert all({"unit", "min_cell_count"} <= set(one.missing) for one in applicable)
        if refused:
            [refusal] = refused
            assert refusal.code == RefusalCode.INVALID_UNIT, unit
            assert [s.model_dump()["data"] for s in refusal.alternatives] == allowed, unit
    whole = catalog.list_analyses(ListAnalyses.model_validate({"dataset": "p"}))
    described = catalog.describe_dataset(DescribeDataset.model_validate({"dataset": "p"}))
    assert [a.model_dump() for a in whole.applicable or []] == [
        a.model_dump() for a in described.applicable_analyses
    ]


def test_a_draft_under_its_published_setting_refuses_a_flagged_unit(world: World) -> None:
    """A draft whose own setting is cleared is under its latest published one (D275): the
    flagged table is refused as the unit there too."""
    publish(world, "p", {**plots(5, 5, 5), "flagged": {"notes": True}}, 3)
    opened = world.open("p")
    clear = {"op": "remove", "descriptor": "dataset", "pointer": "/fields/disclosure"}
    world.change("p", opened, opened.draft, clear)
    catalog = Catalog(world.store, floor=None, registry=PLOTS)
    written = {"aibi": "1", "dataset": "p@draft", "unit": "notes", "cohorts": {"c": {"all": []}}}
    out = world.tool(catalog, "validate_document", {"document": written})
    assert not isinstance(out, list)
    assert [r.code for r in cast(Any, out).refusals] == [RefusalCode.INVALID_UNIT]


BY_STATUS = {
    "proposed": "agent:bot",
    "imported_default": "importer:journal@1.0.0",
    "imported": "importer:journal@1.0.0",
    "asserted": "operator:Ada",
}


def test_a_proposed_flag_withholds_and_unsettles_its_table() -> None:
    """A flag of any status is honoured (the restrictive direction), and one not settled by an
    operator makes its table unsettled for applicability (``registry._unsettled``)."""
    for status in ("proposed", "imported_default", "imported", "asserted"):
        table = TableDescriptor.model_validate(
            {
                "kind": "table",
                "id": "t",
                "version": 1,
                "label": "t",
                "fields": {"primary_key": ["c"], "withhold_under_k": True},
                "curation": {
                    "/label": {
                        "status": "asserted",
                        "by": "operator:Ada",
                        "at": "2026-01-01T00:00:00Z",
                    },
                    "/fields/primary_key": {
                        "status": "asserted",
                        "by": "operator:Ada",
                        "at": "2026-01-01T00:00:00Z",
                    },
                    FLAG: {"status": status, "by": BY_STATUS[status], "at": "2026-01-01T00:00:00Z"},
                },
            }
        )
        assert withheld_tables([table], under_k=True) == {"t"}
        assert withheld_tables([table], under_k=False) == frozenset()
        unsettled = registry._unsettled(table)
        assert unsettled == (status in ("proposed", "imported_default")), status


# --- The pure-function brute force (T1a) ----------------------------------------------------

STATUS = ColumnFields.model_validate({"datatype": "category"})
STATES_OF = ("open", "closed", None)


def _stats(statuses: Sequence[str | None], m: int) -> statistics.TableStatistics:
    cells = [
        missing(ObservationState.UNKNOWN) if one is None else Cell(PRESENT, one)
        for one in statuses
        for _ in range(m)
    ]
    return statistics.table_statistics(len(cells), {"status": cells}, {"status": STATUS}, ())


def _table(name: str, flag: bool | None) -> TableDescriptor:
    fields: dict[str, Any] = {"primary_key": ["id"]}
    entry = {"status": "imported", "by": "importer:journal@1.0.0", "at": "2026-01-01T00:00:00Z"}
    curation: dict[str, Any] = {"/label": entry, "/fields/primary_key": entry}
    if flag is not None:
        fields["withhold_under_k"] = flag
        curation[FLAG] = entry
    return TableDescriptor.model_validate(
        {
            "kind": "table",
            "id": name,
            "version": 1,
            "label": name,
            "fields": fields,
            "curation": curation,
        }
    )


def _observed(statuses: Sequence[str | None], m: int, k: int, flag: bool) -> tuple[str, str]:
    """What a release of these transactions and their ``m`` entries each gives under ``k``: of
    the transactions (their statistics as served), and of the entries (their statistics as
    served, the rows the compiler is told, whether they may be the unit and, if so, the count a
    cohort of every entry shows, D297 at its least)."""
    descriptors: list[Descriptor] = [_table("transactions", None), _table("entries", flag)]
    raw = {"transactions": _stats(statuses, 1), "entries": _stats(statuses, m)}
    shown = disclosed_of(raw, k, descriptors)
    references = References("sha256:" + "0" * 64, None)

    def of(table: str) -> str:
        return column_output(table, "status", shown[table], references).model_dump_json()

    sources = {
        table: TableSource(path="", n_rows=cast(int, raw[table]["n_rows"]), columns=frozenset())
        for table in raw
    }
    sized = grouped.clamped(sources, k, withheld_tables(descriptors, under_k=True))
    bar = Units.of(descriptors, under_k=True).bar("entries")
    rows = cast(int, raw["entries"]["n_rows"])
    cohort = None if bar is not None else (None if 1 <= rows < k else rows)
    return of("transactions"), json.dumps([of("entries"), sized["entries"].n_rows, bar, cohort])


def worlds(n: int) -> Iterator[tuple[str | None, ...]]:
    """Every transaction table of up to ``n`` rows, by its counts of each status."""
    for size in range(n + 1):
        for counts in itertools.product(range(size + 1), repeat=2):
            if sum(counts) <= size:
                opened, closed = counts
                yield ("open",) * opened + ("closed",) * closed + (None,) * (size - sum(counts))


@pytest.mark.parametrize("m", [2, 3])
@pytest.mark.parametrize("k", [2, 3, 4, 5, 6])
def test_the_entries_pin_no_transaction_count_beyond_the_transactions_own(k: int, m: int) -> None:
    """Over every transaction table of up to 12 rows (three states of one category column), and
    its entries ``m`` per transaction: with the flag, everything the entries give (``_observed``)
    is one value across every table (it depends on no row), so it pins no transaction count
    beyond what the transactions' own statistics give (D297's Limits); without the flag, two
    tables the transactions' statistics cannot tell apart give different entries (the control
    finds the leak)."""
    by: dict[bool, dict[str, set[str]]] = {True: {}, False: {}}
    entries: set[str] = set()
    for statuses in worlds(12):
        for flag in (True, False):
            own, theirs = _observed(statuses, m, k, flag)
            by[flag].setdefault(own, set()).add(theirs)
            if flag:
                entries.add(theirs)
    assert len(entries) == 1
    assert all(len(found) == 1 for found in by[True].values())
    assert any(len(found) > 1 for found in by[False].values())


def test_without_k_nothing_is_withheld_by_the_flag() -> None:
    """At *k* None the flag changes no output of the pure functions."""
    descriptors: list[Descriptor] = [_table("entries", True)]
    raw = {"entries": _stats(("open", "closed", None, "open"), 2)}
    assert disclosed_of(raw, None, descriptors) == {"entries": disclose_table(raw["entries"], None)}
    source = {"entries": TableSource(path="", n_rows=8, columns=frozenset())}
    assert grouped.clamped(source, None, withheld_tables(descriptors, under_k=False)) == source
    assert Units.of(descriptors, under_k=False).bar("entries") is None


# --- Where the statistics are read (T7) -----------------------------------------------------

READERS = {
    ("kept_statistics", "catalog/index.py"): {"assumed_totals", "disclosed_tables"},
    ("kept_statistics", "catalog/service.py"): {"describe_column"},
    ("decode", "catalog/index.py"): {"kept_statistics"},
    ("decode", "store/build.py"): {"change_release"},
    ("decode", "store/changes.py"): {"_statistics"},
}
"""Each call of ``kept_statistics`` or ``statistics.decode`` in the core, by file, and the
functions it is made in: the choke points where the disclosure pass (``disclosed_tables``,
``disclosed_of``) or D450's totals read the blob, the build, which carries it, and the comparison of
a draft with its base, which gives the operator the ids of the tables that differ and no statistic
(D463; no tool's surface may import it, an import-linter contract)."""


def _calls(tree: ast.AST) -> Iterator[tuple[str, str]]:
    """Each call of ``kept_statistics`` or of the statistics' ``decode``, whether called on the
    module (``statistics.decode``) or imported from it bare (``from …statistics import decode``,
    under any name), with the function it is made in."""
    bare = {
        alias.asname or alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and (node.module or "").endswith("store.statistics")
        for alias in node.names
        if alias.name == "decode"
    }

    def walk(node: ast.AST, owner: str) -> Iterator[tuple[str, str]]:
        for child in ast.iter_child_nodes(node):
            name = owner
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                name = child.name
            if isinstance(child, ast.Call):
                func = child.func
                if isinstance(func, ast.Name) and func.id == "kept_statistics":
                    yield ("kept_statistics", name)
                if isinstance(func, ast.Name) and func.id in bare:
                    yield ("decode", name)
                if (
                    isinstance(func, ast.Attribute)
                    and func.attr == "decode"
                    and isinstance(func.value, ast.Name)
                    and func.value.id == "statistics"
                ):
                    yield ("decode", name)
            yield from walk(child, name)

    yield from walk(tree, "<module>")


def test_the_statistics_are_read_only_at_the_choke_points() -> None:
    """No module of the core reads the statistics blob but where the disclosure pass or the
    build does, or the comparison of a draft with its base, so that no surface serves a table's
    statistics around ``disclosed_of``."""
    found: dict[tuple[str, str], set[str]] = {}
    for path in sorted((SRC / "core").rglob("*.py")):
        relative = path.relative_to(SRC / "core").as_posix()
        for name, owner in _calls(ast.parse(path.read_text())):
            found.setdefault((name, relative), set()).add(owner)
    assert {key: found[key] for key in found} == {
        key: value for key, value in READERS.items() if key in found
    }
    assert set(found) == set(READERS), set(found) ^ set(READERS)


def test_disclosure_names_the_withheld_table_in_its_api() -> None:
    assert "withheld_table" in disclosure.__all__


# --- The world-level sweep (T1b) ------------------------------------------------------------

SMALL = [("open",) + ("closed",) * 7, ("open",) * 2 + ("closed",) * 6, ("closed",) * 8]
"""Three journals of eight transactions whose own outputs a floor of 3 cannot tell apart (one or
two open, suppressed, or none), so that the control has a pin to find."""

PAIR = [("open",) + ("closed",) * 2 + ("",), ("open",) * 2 + ("closed",) + ("",)]
"""Two journals of four transactions, (1, 2, 1) and (2, 1, 1), that a floor of 2 tells apart by
the entries unless the transactions' two-valued collapses are among their own outputs: the
pair gives the core suite power on the documents that read the entries (V)."""


@pytest.mark.parametrize("m", [2, 3])
def test_through_the_tools_the_entries_pin_nothing_beyond_the_transactions(
    world: World, m: int
) -> None:
    """``journal.sweep`` over ``SMALL`` at a floor of 3 and over ``PAIR`` at a floor of 2: what
    the tools give of the entries (their statistics, rows, search row and queue, documents with
    them as the unit, and documents with the transactions as the unit that read them: ``exists``
    in each form, a lift, ``compare.existence``, aggregates, ``each`` and rows) pins no
    transaction count, total or sum of two beyond what the transactions' own outputs pin, their
    two-valued collapses included (D297's Limits); without the flag it does (the control). The
    journal's descriptors are declared by its pack, never inferred from rows (D451's pack duty).
    CI's ``flagsweep`` job sweeps every journal of up to four transactions at floors 2 to 5
    (``tests/core/flagsweep/test_journal_sweep.py``)."""
    flagged = journal.sweep(world, SMALL, m, True, [3])
    control = journal.sweep(world, SMALL, m, False, [3])
    assert journal.beyond(flagged[3], 3) == set()
    assert journal.beyond(control[3], 3) != set()
    paired = journal.sweep(world, PAIR, m, True, [2], prefix="pair")
    assert journal.beyond(paired[2], 2) == set()


def _records(seen: Any) -> list[journal.Record]:
    """Every journal of up to four transactions, with what ``seen`` gives of each group: S the
    same for all (its counts suppressed), the other groups as ``seen`` says."""
    return [
        (counts, {"S": "same", "V": "", "D": "", "U": "", **seen(counts)})
        for size in range(5)
        for counts in map(journal.counts_of, journal.statuses_of(size))
    ]


@pytest.mark.parametrize(
    ("name", "seen"),
    [
        ("N", lambda c: {"D": str(sum(c))}),
        ("known", lambda c: {"V": str(c[0] + c[1])}),
        ("open+unknown", lambda c: {"U": str(c[0] + c[2])}),
        ("closed+unknown", lambda c: {"D": str(c[1] + c[2])}),
        ("open", lambda c: {"V": str(c[0])}),
    ],
)
@pytest.mark.parametrize("k", [2, 3, 4, 5])
def test_the_pin_criterion_sees_a_total_or_a_sum_of_two(k: int, name: str, seen: Any) -> None:
    """``journal.beyond`` finds a leak of a journal's total or of a sum of two counts, not only of
    one count: synthetic records whose S tells nothing and whose other group shows the quantity
    alone; shown by S as well, nothing is beyond."""
    pinned = journal.beyond(_records(seen), k)
    assert pinned != set()
    assert {quantity for _, quantity in pinned} >= {name}
    same = _records(lambda c: {**seen(c), "S": next(iter(seen(c).values()))})
    assert journal.beyond(same, k) == set()


def test_a_draft_that_clears_the_flag_serves_as_a_release_without_it(world: World) -> None:
    """By design (D451's stated residual): an operator's session that removes the flag makes a
    draft that, under the draft's *k* (its published setting, D275), serves the table's
    statistics as a release without the flag would, before it is published; the operator is
    trusted (§14), and the published release stays withheld."""
    publish(world, "p", {**plots(5, 5, 5), "flagged": {"notes": True}}, 3)
    opened = world.open("p")
    world.change(
        "p", opened, opened.draft, {"op": "remove", "descriptor": "notes", "pointer": FLAG}
    )
    catalog = Catalog(world.store, floor=None, registry=PLOTS)
    rows = {}
    for release in ("p", "p@draft"):
        dataset, _, label = release.partition("@")
        asked = {"dataset": dataset, **({"release": label} if label else {})}
        described = catalog.describe_dataset(DescribeDataset.model_validate(asked))
        rows[release] = {t.id: t.rows.count for t in described.tables}["notes"]
        assert described.disclosure.min_cell_count == 3
    assert rows == {"p": None, "p@draft": 4}


def test_the_guard_sees_a_bare_decode() -> None:
    """The guard's own power: a ``decode`` imported bare from the statistics, renamed or not, is
    a read it finds."""
    written = (
        "from aibi.core.store.statistics import decode as d\n"
        "from aibi.core.store.statistics import decode\n"
        "def f(blob):\n    return d(blob), decode(blob)\n"
    )
    assert list(_calls(ast.parse(written))) == [("decode", "f"), ("decode", "f")]


def test_a_table_is_refused_as_the_unit_for_its_first_reason() -> None:
    """``Units.bar``'s reasons in order: unknown, coverage, unkeyed, then withheld, so that a
    flagged coverage or unkeyed table is refused as what it is without *k* too, and only a keyed
    table's refusal names the setting (``min_cell_count``)."""
    keyed = _table("keyed", True)
    unkeyed = TableDescriptor.model_validate(
        {
            **keyed.model_dump(mode="json"),
            "id": "unkeyed",
            "fields": {"withhold_under_k": True},
            "curation": {
                k: v
                for k, v in keyed.model_dump(mode="json")["curation"].items()
                if k != "/fields/primary_key"
            },
        }
    )
    coverage = TableDescriptor.model_validate(
        {
            **keyed.model_dump(mode="json"),
            "id": "cover",
            "fields": {**keyed.model_dump(mode="json")["fields"], "role": "coverage"},
            "curation": {
                **keyed.model_dump(mode="json")["curation"],
                "/fields/role": keyed.model_dump(mode="json")["curation"]["/label"],
            },
        }
    )
    units = Units.of([keyed, unkeyed, coverage], under_k=True)
    assert [units.bar(t) for t in ("ghost", "cover", "unkeyed", "keyed")] == [
        "unknown",
        "coverage",
        "unkeyed",
        "withheld",
    ]
    assert units.allowed == ()
