"""``ASSUMED_VALUES`` on every route that reads a column with a declared assumption, and on none
that does not (SPEC §5.4, §8.3, §8.4, D450), over the ledger (``tests.core.ledger``).

The routes are organised by the resolution path that reads the column (a value leaf, an
``exists`` with a ``where``, a coverage's record filter, a distribution's variable, an aggregate,
a category membership, a view's predicate), each over ``invoices.paid`` and over the derived
``invoices.paid_flag``, through ``validate_document``, ``count_cohort`` and ``run_analysis``; and
``describe_column`` and ``describe_dataset``. Each column's total of assumed cells is in the
message only where no disclosure setting applies; the brute force holds that under *k* from 2 to 5
the message is the same whatever the total (0 to *k* + 1) and the real count of the value are, and
the ids and digests never depend on the total.
"""

import ast
import json
import re
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from pydantic import JsonValue
from tests.core.catalog.world import World, ticking_clock
from tests.core.ledger import PACK, REGISTRY, Ledger

import aibi
from aibi.core.analyses.registry import CORE
from aibi.core.catalog import analyses as catalog_analyses
from aibi.core.catalog import cohorts as catalog_cohorts
from aibi.core.catalog.service import Catalog
from aibi.core.catalog.tools import BY_NAME, call
from aibi.core.engine.worker import Workers
from aibi.core.schema.catalog import ColumnDescription, DatasetDescription
from aibi.core.schema.caveats import Caveat, CaveatCode
from aibi.core.schema.cohorts import AnalysisResults, CohortCounts, DocumentValidation
from aibi.core.schema.descriptors import AnalysisDescriptor
from aibi.core.schema.limits import QueryLimits
from aibi.core.schema.output import Output
from aibi.core.schema.pack_api import AnalysisInputs, Pack, PackManifest, PackRegistry
from aibi.core.schema.refusals import Refusal
from aibi.core.store.store import Store

WORKERS = Workers(QueryLimits())
CODE = CaveatCode.ASSUMED_VALUES
PAID = {"kind": "value", "column": "invoices.paid", "values": ["no"]}
FLAG = {"kind": "value", "column": "invoices.paid_flag", "values": ["false"]}
GOLD = {"kind": "value", "column": "accounts.tier", "values": ["gold"]}
WEB = {"kind": "value", "column": "invoices.channel", "values": ["web"]}
SILVER = {"kind": "value", "column": "accounts.tier", "values": ["silver"]}


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    (tmp_path / "imports").mkdir()
    found = World(tmp_path, Store(tmp_path / "data", clock=ticking_clock()))
    yield found
    found.store.close()


def publish(world: World, ledger: Ledger, dataset: str = "ledger") -> str:
    return world.publish(dataset, ledger.write(), registry=REGISTRY, pack="ledger").manifest


def catalog(world: World, floor: int | None = None, *, cache: bool = True) -> Catalog:
    return Catalog(world.store, workers=WORKERS, floor=floor, cache=cache)


def tool(found: Catalog, name: str, body: JsonValue) -> Output | list[Refusal]:
    return call(found, BY_NAME[name], json.dumps(body).encode())


def document(
    unit: str, cohorts: Mapping[str, Sequence[Any]], views: Sequence[Any] = ()
) -> dict[str, Any]:
    written: dict[str, Any] = {
        "aibi": "1",
        "dataset": "ledger",
        "unit": unit,
        "cohorts": {name: {"all": list(clauses)} for name, clauses in cohorts.items()},
    }
    if views:
        written["views"] = list(views)
    return written


def assumed(caveats: Sequence[Caveat]) -> list[Caveat]:
    return [caveat for caveat in caveats if caveat.code == CODE]


def words(caveat: Caveat) -> str:
    return "".join(
        getattr(part, "text", None) or getattr(part, "data", "") for part in caveat.message
    )


def counted(found: Catalog, written: Mapping[str, Any]) -> dict[str, list[Caveat]]:
    answer = tool(found, "count_cohort", {"document": dict(written)})
    assert isinstance(answer, CohortCounts), answer
    return {named.cohort.data: assumed(named.count.caveats) for named in answer.counts}


def validated(found: Catalog, written: Mapping[str, Any]) -> list[Caveat]:
    answer = tool(found, "validate_document", {"document": dict(written)})
    assert isinstance(answer, DocumentValidation), answer
    assert answer.valid, answer.refusals
    return [caveat for check in answer.cohorts for caveat in assumed(check.caveats)]


def ran(found: Catalog, written: Mapping[str, Any]) -> AnalysisResults:
    answer = tool(found, "run_analysis", {"document": dict(written)})
    assert isinstance(answer, AnalysisResults), answer
    return answer


TOTAL = " (4 cells assumed)"
"""The ledger's total: 2 blank and 2 ``n.a.`` cells of ``paid``."""

# --- Cohorts, by resolution path ---------------------------------------------------------------

COHORTS: dict[str, tuple[str, list[Any], bool]] = {
    "value leaf": ("invoices", [PAID], True),
    "value leaf, derived": ("invoices", [FLAG], True),
    "exists, where": ("accounts", [{"kind": "exists", "table": "invoices", "where": [PAID]}], True),
    "exists, where, derived": (
        "accounts",
        [{"kind": "exists", "table": "invoices", "where": [FLAG]}],
        True,
    ),
    "every": (
        "accounts",
        [{"kind": "exists", "table": "invoices", "quantifier": "every", "where": [PAID]}],
        True,
    ),
    "record filter": ("accounts", [{"kind": "exists", "table": "invoices"}], True),
    "lookup, no assumed column": ("invoices", [GOLD], False),
    "another column": ("accounts", [GOLD], False),
}
"""Each cohort's unit, clauses and whether it reads ``paid``: an ``exists`` over the invoices,
with no ``where``, still reads ``paid`` through the coverage's record filter."""


@pytest.mark.parametrize("path", sorted(COHORTS))
def test_a_cohort_s_count_says_so_where_it_reads_the_column(world: World, path: str) -> None:
    publish(world, Ledger())
    unit, clauses, reads = COHORTS[path]
    written = document(unit, {"c": clauses})
    [found] = counted(catalog(world), written).values()
    [under_k] = counted(catalog(world, 2), written).values()
    static = validated(catalog(world), written)
    if not reads:
        assert (found, under_k, static) == ([], [], [])
        return
    [caveat] = found
    assert caveat.affects == ["/population"]
    assert caveat.severity.value == "warn"
    assert words(caveat).endswith("invoices.paid" + TOTAL)
    [hidden] = under_k
    assert not re.search(r"[0-9]", words(hidden).replace("§5.4", ""))
    assert words(hidden).endswith("invoices.paid")
    [said] = static
    assert words(said) == words(hidden)


VIEWS: dict[str, tuple[str, dict[str, Any], str | None]] = {
    "variable": (
        "invoices",
        {"analysis": "summary.distribution", "cohorts": ["c"],
         "params": {"columns": [{"column": "invoices.paid"}]}},
        "/values",
    ),
    "variable, derived": (
        "invoices",
        {"analysis": "summary.distribution", "cohorts": ["c"],
         "params": {"columns": [{"column": "invoices.paid_flag"}]}},
        "/values",
    ),
    "aggregate over a down step": (
        "accounts",
        {"analysis": "summary.distribution", "cohorts": ["c"],
         "params": {"columns": [{"column": "invoices.paid", "aggregate": "some",
                                 "values": ["no"]}]}},
        "/values",
    ),
    "count of rows with a where": (
        "accounts",
        {"analysis": "summary.distribution", "cohorts": ["c"],
         "params": {"columns": [{"column": "invoices.invoice_id", "aggregate": "count",
                                 "where": [PAID, WEB], "bins": [0, 1, 2, 3]}]}},
        "/values",
    ),
    "membership": (
        "accounts",
        {"analysis": "summary.distribution", "cohorts": ["c"],
         "params": {"columns": [{"column": "invoices.paid", "each": "category"}]}},
        "/values",
    ),
    "predicate": (
        "accounts",
        {"analysis": "compare.existence", "cohorts": ["c", "d"],
         "params": {"predicates": [{"kind": "exists", "table": "invoices", "where": [FLAG]}]}},
        "/values",
    ),
    "another column": (
        "accounts",
        {"analysis": "summary.distribution", "cohorts": ["c"],
         "params": {"columns": [{"column": "accounts.tier"}]}},
        None,
    ),
}  # fmt: skip
"""Each view, over cohorts that read only ``accounts.tier``, and where its own reading of ``paid``
shows."""


@pytest.mark.parametrize("path", sorted(VIEWS))
def test_a_view_s_result_says_so_where_it_reads_the_column(world: World, path: str) -> None:
    publish(world, Ledger())
    unit, view, affects = VIEWS[path]
    written = document(unit, {"c": [GOLD], "d": [SILVER]}, [view])
    [result] = ran(catalog(world, cache=False), written).results
    found = assumed(result.caveats)
    if affects is None:
        assert found == []
        return
    [caveat] = found
    assert caveat.affects == [affects]
    assert words(caveat).endswith("invoices.paid" + TOTAL)


@pytest.mark.parametrize("floor", [2, 5])
def test_a_view_under_a_disclosure_setting_gives_no_total(world: World, floor: int) -> None:
    publish(world, Ledger(paid=("no",) * 8 + ("",) * 3 + ("yes",) * 8))
    written = document(
        "invoices",
        {"c": [{"kind": "value", "column": "invoices.channel", "values": ["web", "post"]}]},
        [{"analysis": "summary.distribution", "cohorts": ["c"],
          "params": {"columns": [{"column": "invoices.paid"}]}}],
    )  # fmt: skip
    [result] = ran(catalog(world, floor, cache=False), written).results
    [caveat] = assumed(result.caveats)
    assert words(caveat).endswith("invoices.paid")


def test_a_cohort_and_a_view_that_read_it_both_say_so(world: World) -> None:
    publish(world, Ledger())
    written = document(
        "invoices",
        {"c": [PAID]},
        [{"analysis": "summary.distribution", "cohorts": ["c"],
          "params": {"columns": [{"column": "invoices.paid_flag"}]}}],
    )  # fmt: skip
    [result] = ran(catalog(world, cache=False), written).results
    assert sorted(c.affects[0] for c in assumed(result.caveats)) == ["/population", "/values"]


# --- describe_column and describe_dataset ------------------------------------------------------


@pytest.mark.parametrize("floor", [None, 2])
@pytest.mark.parametrize("column", ["invoices.paid", "invoices.paid_flag", "invoices.channel"])
def test_describe_column_says_its_counts_include_assumed_cells(
    world: World, column: str, floor: int | None
) -> None:
    publish(world, Ledger())
    answer = tool(catalog(world, floor), "describe_column", {"dataset": "ledger", "column": column})
    assert isinstance(answer, ColumnDescription), answer
    found = assumed(answer.caveats)
    if column == "invoices.channel":
        assert found == []
        return
    [caveat] = found
    assert caveat.affects == ["/statistics"]
    expected = "invoices.paid" + (TOTAL if floor is None else "") + "; the counts here include them"
    assert words(caveat).endswith(expected)
    served = json.dumps(answer.statistics.model_dump(mode="json"))
    assert "assumed" not in served


def test_describe_dataset_lists_the_columns_that_declare_an_assumption(world: World) -> None:
    publish(world, Ledger())
    answer = tool(catalog(world), "describe_dataset", {"dataset": "ledger"})
    assert isinstance(answer, DatasetDescription), answer
    [caveat] = assumed(answer.caveats)
    tables = [str(table.id) for table in answer.tables]
    assert caveat.affects == [f"/tables/{tables.index('invoices')}"]
    assert words(caveat).endswith("invoices.paid")


def test_a_release_without_an_assumption_says_nothing(world: World) -> None:
    publish(world, Ledger().substituted())
    written = document("invoices", {"c": [PAID], "f": [FLAG]})
    assert counted(catalog(world), written) == {"c": [], "f": []}
    answer = tool(catalog(world), "describe_dataset", {"dataset": "ledger"})
    assert isinstance(answer, DatasetDescription)
    assert assumed(answer.caveats) == []


def test_an_unconfirmed_assumption_is_an_unconfirmed_field(world: World) -> None:
    """A proposed ``assumed`` raises ``UNCONFIRMED_SEMANTICS`` where it is read, through a derived
    column too; the pack's ``imported`` one does not."""
    for dataset, status in (("ledger", "imported"), ("proposed", "proposed")):
        publish(world, Ledger(status=status), dataset)
        written = {**document("invoices", {"c": [FLAG]}), "dataset": dataset}
        answer = tool(catalog(world), "count_cohort", {"document": written})
        assert isinstance(answer, CohortCounts), answer
        caveats = answer.counts[0].count.caveats
        said = " ".join(words(c) for c in caveats if c.code == "UNCONFIRMED_SEMANTICS")
        assert ("invoices.paid/fields/assumed (proposed)" in said) == (status == "proposed")
        described = tool(catalog(world), "describe_dataset", {"dataset": dataset})
        assert isinstance(described, DatasetDescription), described
        column = tool(
            catalog(world), "describe_column", {"dataset": dataset, "column": "invoices.paid"}
        )
        assert isinstance(column, ColumnDescription), column
        for output in (described, column):
            held = " ".join(words(c) for c in output.caveats if c.code == "UNCONFIRMED_SEMANTICS")
            assert ("invoices.paid/fields/assumed (proposed)" in held) == (status == "proposed")


def test_a_chain_of_two_derivations_reaches_the_assumed_column(world: World) -> None:
    """``paid_label`` is derived from ``paid_flag``, which is derived from ``paid``: a cohort, a
    view, ``describe_column`` and ``validate_document`` over it say so, as over one hop."""
    publish(world, Ledger(chain=True))
    label = {"kind": "value", "column": "invoices.paid_label", "values": ["open"]}
    written = document(
        "invoices",
        {"c": [label]},
        [{"analysis": "summary.distribution", "cohorts": ["c"],
          "params": {"columns": [{"column": "invoices.paid_label"}]}}],
    )  # fmt: skip
    [counted_] = counted(catalog(world), written).values()
    [caveat] = counted_
    assert caveat.affects == ["/population"]
    assert words(caveat).endswith("invoices.paid" + TOTAL)
    assert [words(c) for c in validated(catalog(world), written)] == [
        words(c) for c in counted(catalog(world, 2), written)["c"]
    ]
    [result] = ran(catalog(world, cache=False), written).results
    assert sorted(c.affects[0] for c in assumed(result.caveats)) == ["/population", "/values"]
    column = tool(
        catalog(world), "describe_column", {"dataset": "ledger", "column": "invoices.paid_label"}
    )
    assert isinstance(column, ColumnDescription), column
    [said] = assumed(column.caveats)
    assert words(said).endswith("invoices.paid" + TOTAL + "; the counts here include them")


# --- Every analysis lists the code ------------------------------------------------------------


@pytest.mark.parametrize("analysis", sorted(CORE))
def test_every_core_analysis_lists_the_code_it_can_raise(analysis: str) -> None:
    """An entry lists every code its analysis can raise, exhaustively (§9.1), and every core
    analysis reads columns: a list without ``ASSUMED_VALUES`` states less than it raises."""
    assert CODE.value in CORE[analysis].entry.fields.caveats


class Echo:
    """A pack's analysis (D341): it lists the code, as the core's entries do."""

    def __init__(self) -> None:
        self.entry = AnalysisDescriptor.model_validate(
            {
                "kind": "analysis",
                "id": "groves.echo",
                "version": "1.0.0",
                "label": "Echo",
                "fields": {
                    "requires": [
                        {"role": "cohorts", "min": 1, "max": 6},
                        {"role": "measure", "kind": "column", "min": 1},
                    ],
                    "params": {"type": "object"},
                    "returns": {"type": "object"},
                    "methods": {},
                    "assumptions": [],
                    "uses_reference": False,
                    "assumes_independent_groups": False,
                    "cross_dataset": None,
                    "caveats": [CODE.value],
                },
            }
        )

    def run(self, inputs: AnalysisInputs) -> Mapping[str, JsonValue]:
        return {
            "positions": [
                {
                    "units": position.units,
                    "values": [list(column) for column in position.values],
                    "excluded": [[list(r) for r in column] for column in position.excluded],
                }
                for position in inputs.positions
            ],
            "view": {"overlapping": inputs.overlapping},
        }


def test_a_pack_s_analysis_over_the_column_carries_the_code(world: World) -> None:
    """The builder raises the code for a pack's analysis as for the core's, from the descriptors
    alone, and the entry that lists it is the pack's own."""
    groves = Pack(
        manifest=PackManifest(
            id="groves", version="1.0.0", results_version=1, requires_core=">=0.0.1"
        ),
        analyses=[Echo()],
    )
    registry = PackRegistry([PACK, groves], core_version=aibi.__version__)
    world.publish("ledger", Ledger().write(), registry=registry, pack="ledger")
    found = Catalog(world.store, workers=WORKERS, registry=registry, cache=False)
    cases: list[tuple[dict[str, Any], str, list[str]]] = [
        (PAID, "invoices.paid", ["/population", "/values"]),
        (GOLD, "invoices.paid_flag", ["/values"]),
        (GOLD, "accounts.tier", []),
    ]
    for clause, column, affects in cases:
        written = document(
            "invoices",
            {"c": [clause]},
            [{"analysis": "groves.echo", "cohorts": ["c"],
              "params": {"columns": {"measure": [{"column": column}]}}}],
        )  # fmt: skip
        [result] = ran(found, written).results
        assert sorted(c.affects[0] for c in assumed(result.caveats)) == affects


# --- Disclosure: the brute force ---------------------------------------------------------------


def ledger_of(real: int, total: int) -> Ledger:
    """``real`` cells ``no``, ``total`` blank cells (assumed ``no``) and 6 ``yes``."""
    return Ledger(paid=("no",) * real + ("",) * total + ("yes",) * 6)


@pytest.mark.parametrize("k", [2, 3, 4, 5])
def test_no_total_shows_under_any_disclosure_setting(tmp_path: Path, k: int) -> None:
    """For every total from 0 to *k* + 1 and real count of the value from 0 to *k* + 1, the
    caveat's words under *k* are one text, with no number in it, on every route; with no setting
    the total is the one counted."""
    seen: set[str] = set()
    for real in range(k + 2):
        for total in range(k + 2):
            root = tmp_path / f"{real}-{total}"
            (root / "imports").mkdir(parents=True)
            world = World(root, Store(root / "data", clock=ticking_clock()))
            try:
                publish(world, ledger_of(real, total))
                written = document("invoices", {"c": [PAID]})
                [under_k] = counted(catalog(world, k), written)["c"]
                [shown] = counted(catalog(world), written)["c"]
                column = tool(
                    catalog(world, k), "describe_column",
                    {"dataset": "ledger", "column": "invoices.paid"},
                )  # fmt: skip
                assert isinstance(column, ColumnDescription), column
                [described] = assumed(column.caveats)
                seen.update({words(under_k), words(described)})
                cells = "1 cell" if total == 1 else f"{total} cells"
                assert words(shown).endswith(f" ({cells} assumed)")
            finally:
                world.store.close()
    assert len(seen) == 2
    for said in seen:
        assert not re.search(r"[0-9]", said.replace("§5.4", ""))


def test_ids_and_digests_do_not_depend_on_the_total(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The total is in a message alone, outside every id and digest (§7.6, D450)."""
    publish(world, Ledger())
    written = document(
        "invoices",
        {"c": [PAID]},
        [{"analysis": "summary.distribution", "cohorts": ["c"],
          "params": {"columns": [{"column": "invoices.paid_flag"}]}}],
    )  # fmt: skip
    shown = ran(catalog(world, cache=False), written)
    monkeypatch.setattr(catalog_analyses, "assumed_totals", lambda *_: None)
    monkeypatch.setattr(catalog_cohorts, "assumed_totals", lambda *_: None)
    hidden = ran(catalog(world, cache=False), written)
    [a], [b] = shown.results, hidden.results
    assert (a.derivation.id, a.digest) == (b.derivation.id, b.digest)
    assert [words(c) for c in assumed(a.caveats)] != [words(c) for c in assumed(b.caveats)]
    counts = tool(catalog(world), "count_cohort", {"document": written})
    monkeypatch.undo()
    again = tool(catalog(world), "count_cohort", {"document": written})
    assert isinstance(counts, CohortCounts)
    assert isinstance(again, CohortCounts)
    first, second = counts.counts[0].count, again.counts[0].count
    assert (first.id, first.digest) == (second.id, second.digest)
    assert words(assumed(second.caveats)[0]).endswith(TOTAL)
    assert not words(assumed(first.caveats)[0]).endswith(TOTAL)


# --- One builder -------------------------------------------------------------------------------

SOURCE = Path(aibi.__file__).parent
ALLOWED: dict[str, str] = {
    "core/engine/assumed.py": "the builder",
    "core/schema/caveats.py": "the code and its severity",
    "core/analyses/existence.py": "CAVEATS",
    "core/analyses/distribution.py": "CAVEATS",
    "core/analyses/members.py": "CAVEATS",
    "core/analyses/columns.py": "CAVEATS",
    "core/analyses/survival.py": "CAVEATS",
}
"""Where ``ASSUMED_VALUES`` may be named; in an analysis, only in its ``CAVEATS`` list (§9.1)."""


def _named_in(tree: ast.AST) -> list[ast.AST]:
    found: list[ast.AST] = []
    for node in ast.walk(tree):
        attribute = isinstance(node, ast.Attribute) and node.attr == CODE.value
        if attribute or (isinstance(node, ast.Constant) and node.value == CODE.value):
            found.append(node)
    return found


def test_only_the_builder_makes_the_caveat() -> None:
    """No module but ``engine/assumed.py`` names the code, save the allow-list; a route that
    leaves the call out is what the route tests above find."""
    offending: list[str] = []
    for path in sorted(SOURCE.rglob("*.py")):
        relative = path.relative_to(SOURCE).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        named = _named_in(tree)
        if not named:
            continue
        allowed = ALLOWED.get(relative)
        if allowed is None:
            offending.append(relative)
        elif allowed == "CAVEATS":
            inside = {
                id(node)
                for assign in ast.walk(tree)
                if isinstance(assign, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "CAVEATS" for t in assign.targets)
                for node in ast.walk(assign)
            }
            offending += [relative for node in named if id(node) not in inside]
    assert offending == []
