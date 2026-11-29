"""Twin releases of a declared assumption: one typed table, a different total of assumed cells
(SPEC §8.4, D450, D277).

Twins read the same typed cells: in one a cell holds the value, in the other it is blank and the
assumption reads it as the value. Under any disclosure setting the whole output of every public
tool is then the same across the twins, whatever the total (0, 1, 2, *k* and *k* + 1): the total
subtracts from the value's category count, and a note written only above 0 would show whether it
is 0. With no setting the total is in the caveat's words and in the queue's note count, and
nowhere else. The ids that hash the release's manifest, which holds the statistics blob, are not
compared: a release's id is a hash, never the total.
"""

import json
import re
from collections.abc import Iterator
from typing import Any, cast

import pytest
from pydantic import JsonValue
from tests.core.catalog.test_assumed_routes import (
    COHORTS,
    GOLD,
    SILVER,
    VIEWS,
    WEB,
    document,
)
from tests.core.catalog.world import World, ticking_clock
from tests.core.ledger import REGISTRY, Ledger

from aibi.core.catalog.service import Catalog
from aibi.core.catalog.tools import BY_NAME, call
from aibi.core.engine.worker import Workers
from aibi.core.schema.limits import QueryLimits
from aibi.core.schema.refusals import Refusal, RefusalCode
from aibi.core.store.store import Store

WORKERS = Workers(QueryLimits())
PAID = {"kind": "value", "column": "invoices.paid", "values": ["no"]}
DOCUMENT: dict[str, Any] = {
    "aibi": "1",
    "dataset": "ledger",
    "unit": "invoices",
    "cohorts": {"c": {"all": [PAID]}},
}
RUN: dict[str, Any] = {
    **DOCUMENT,
    "views": [
        {
            "analysis": "summary.distribution",
            "cohorts": ["c"],
            "params": {"columns": [{"column": "invoices.paid"}]},
        }
    ],
}
OVERLAP = document(
    "invoices",
    {"c": [PAID], "d": [WEB]},
    [{"analysis": "compare.existence", "cohorts": ["c", "d"], "params": {"predicates": [WEB]}}],
)
"""Two cohorts that share units: run_analysis refuses with ``COHORTS_OVERLAP``, the one refusal
that carries cohort counts (``Refusal.counts``)."""
CALLS: dict[str, JsonValue] = {
    "curation_queue": {"dataset": "ledger", "release": 1},
    "describe_column": {"dataset": "ledger", "column": "invoices.paid"},
    "describe_dataset": {"dataset": "ledger"},
    "search_catalog": {},
    "count_cohort": {"document": DOCUMENT},
    "validate_document": {"document": DOCUMENT},
    "run_analysis": {"document": RUN},
    "run_analysis, overlap": {"document": OVERLAP},
}
for _path, (_unit, _clauses, _reads) in COHORTS.items():
    _written = document(_unit, {"c": _clauses})
    CALLS[f"count_cohort, {_path}"] = {"document": _written}
    CALLS[f"validate_document, {_path}"] = {"document": _written}
for _path, (_unit, _view, _affects) in VIEWS.items():
    _written = document(_unit, {"c": [GOLD], "d": [SILVER]}, [_view])
    CALLS[f"run_analysis, {_path}"] = {"document": _written}
"""Every public tool once, and every route the route tables hold (``COHORTS`` and ``VIEWS``, so a
route added there joins this test), over the twins."""
UNORDERED = {"run_analysis, predicate"}
"""The calls whose answer lists cohorts in the order of ids that hash the manifest."""
TOTALS = {2: (0, 1, 2, 2, 3), 5: (0, 1, 2, 5, 6)}
"""For each *k*, the totals compared: 0, 1, 2, *k* and *k* + 1."""
NO_CELLS = 6


def paid(total: int) -> tuple[str, ...]:
    """Six cells that read ``no``, the first ``total`` of them blank, and six ``yes``."""
    return ("",) * total + ("no",) * (NO_CELLS - total) + ("yes",) * 6


@pytest.fixture(scope="module")
def worlds(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[int, World]]:
    found: dict[int, World] = {}
    for total in sorted({n for each in TOTALS.values() for n in each}):
        root = tmp_path_factory.mktemp(f"twin{total}")
        (root / "imports").mkdir()
        world = World(root, Store(root / "data", clock=ticking_clock()))
        world.publish("ledger", Ledger(paid=paid(total)).write(), registry=REGISTRY, pack="ledger")
        found[total] = world
    yield found
    for world in found.values():
        world.store.close()


def outputs(world: World, k: int | None) -> dict[str, Any]:
    catalog = Catalog(world.store, workers=WORKERS, floor=k, cache=False)
    found: dict[str, Any] = {}
    for name, body in CALLS.items():
        answer = call(catalog, BY_NAME[name.split(",")[0]], json.dumps(body).encode())
        listed = answer if isinstance(answer, list) else [answer]
        if name == "run_analysis, overlap":
            assert [each.code for each in listed if isinstance(each, Refusal)] == [
                RefusalCode.COHORTS_OVERLAP
            ], (k, listed)
            assert all(each.counts for each in listed if isinstance(each, Refusal))
        found[name] = [each.model_dump(mode="json") for each in listed]
    return found


def _words(said: str, *, totals: bool) -> str:
    said = re.sub(r"sha256:[0-9a-f]{64}", "H", said)
    said = re.sub(r"^[0-9a-f]{64}$", "H", said)
    said = re.sub(r"(cnt|res|iss|run|rel|doc|drv)[-_:][A-Za-z0-9_-]{8,}", r"\1:X", said)
    if totals:
        said = re.sub(r" \(\d+ cells? assumed\)", "", said)
    return said


def _tree(found: Any, *, totals: bool, unordered: bool) -> Any:
    if isinstance(found, str):
        return _words(found, totals=totals)
    if isinstance(found, dict):
        pairs = cast(dict[str, Any], found)
        if totals and pairs.get("kind") == "assumed":
            pairs = {name: each for name, each in pairs.items() if name != "count"}
        held = [
            [_words(name, totals=totals), _tree(each, totals=totals, unordered=unordered)]
            for name, each in pairs.items()
        ]
        return sorted(held, key=lambda pair: json.dumps(pair))
    if isinstance(found, list):
        items = [_tree(each, totals=totals, unordered=unordered) for each in cast(list[Any], found)]
        return sorted(items, key=json.dumps) if unordered else items
    return found


def scrubbed(found: Any, *, totals: bool, unordered: bool = False) -> str:
    """The output as text, without what hashes the manifest, and, where ``totals``, without the
    two places a total shows with no disclosure setting. Where ``unordered``, a list's order is
    not compared: ``compare.existence`` sorts its cohorts by an id that hashes the manifest, which
    holds the statistics blob, so the order is no function of the total but differs across twins."""
    return json.dumps(_tree(found, totals=totals, unordered=unordered))


@pytest.mark.parametrize("k", sorted(TOTALS))
def test_every_public_tool_is_the_same_across_twins_under_k(
    worlds: dict[int, World], k: int
) -> None:
    held = {total: outputs(worlds[total], k) for total in TOTALS[k]}
    first = TOTALS[k][0]
    for name in CALLS:
        for total in TOTALS[k][1:]:
            assert scrubbed(
                held[total][name], totals=False, unordered=name in UNORDERED
            ) == scrubbed(held[first][name], totals=False, unordered=name in UNORDERED), (
                name,
                first,
                total,
            )


def test_the_queue_lists_the_note_whatever_the_total_under_k(worlds: dict[int, World]) -> None:
    """The note of a column that declares an assumption is listed at total 0 as at any other,
    its count suppressed (D277): the bit the queue once gave."""
    for total in (0, 1):
        [queue] = outputs(worlds[total], 2)["curation_queue"]
        [note] = [each for each in queue["queue"]["notes"] if each.get("kind") == "assumed"]
        assert note["subject"] == "invoices.paid"
        assert note["count"] is None
        assert note["not_estimable"] == {"/count": "suppressed"}


def test_with_no_setting_a_total_shows_in_the_caveat_and_the_note_alone(
    worlds: dict[int, World],
) -> None:
    held = {total: outputs(worlds[total], None) for total in (0, 1, 2, 6)}
    for total in (1, 2, 6):
        for name in CALLS:
            assert scrubbed(
                held[total][name], totals=True, unordered=name in UNORDERED
            ) == scrubbed(held[0][name], totals=True, unordered=name in UNORDERED), (name, total)
    said = {total: json.dumps(held[total]["count_cohort"]) for total in held}
    assert "(0 cells assumed)" in said[0]
    assert "(1 cell assumed)" in said[1]
    assert "(2 cells assumed)" in said[2]
    assert "(6 cells assumed)" in said[6]
    assert "(6 cells assumed)" in json.dumps(held[6]["run_analysis, overlap"])
    assert "(1 cell assumed)" in json.dumps(held[1]["run_analysis, overlap"])
    [queue] = held[6]["curation_queue"]
    [note] = [each for each in queue["queue"]["notes"] if each.get("kind") == "assumed"]
    assert note["count"] == 6
