"""An output reads no key out (SPEC §8.4, D332, D484), asked through the tool.

Under *k* the columns whose values tell units apart are asked for by every core analysis, in each
form that takes a column: a table's key, a relationship's column on either side, a column declared
``identifier``, one derived from a key, and the column that a key is derived from. Every value is a
mark of its own, listed among its column's permissible values, so a text that names one is found
wherever it stands, in a result, a caveat, a readback or a refusal. What may be named is what the
view itself writes, and what a coverage's record filter lists, which its caveat quotes.

A refusal at the column says what is served in its place, and each form it offers is asked too. A
key's other column, which any number of units can share (``visits.kind``), is answered, and what
that can tell where units' values depend on one another, §8.4's Limit, is pinned.

Mutants: a kind of such column left out; a form let through, or ``count`` refused; one analysis
only; the setting of the dataset, or the floor, not read; a form offered that is refused."""

import json
import re
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, cast

import pytest
from tests.core.catalog.test_disclosure_fields import (
    Kept,
    curated,
    gone,
    put,
    set_,
    values,
)
from tests.core.catalog.world import World, ticking_clock

from aibi.core.analyses import columns, distribution
from aibi.core.analyses import views as views_module
from aibi.core.analyses.registry import CORE
from aibi.core.catalog.service import Catalog
from aibi.core.catalog.tools import BY_NAME, call
from aibi.core.store.store import Store

Json = dict[str, Any]
TREES, CROPS = 12, 36
FLOORS = (2, 3, 4, 5)
MARK = re.compile(r"(?:tree|badge|crop|code|ring|cut)_\d\d")


def marks(mark: str, *numbers: int) -> list[str]:
    return [f"{mark}_{number:02d}" for number in numbers]


def files() -> dict[str, bytes]:
    trees = ["tree_id,badge,months,fell"]
    trees += [f"tree_{n:02d},badge_{n:02d},{n},{('yes', 'no')[n % 2]}" for n in range(1, TREES + 1)]
    crops = ["crop_id,tree_id,number"]
    crops += [f"crop_{n:02d},tree_{1 + n * n % TREES:02d},{n}" for n in range(1, CROPS + 1)]
    rings = ["ring,wood", *(f"ring_{n:02d},{('oak', 'elm')[n % 2]}" for n in range(1, TREES + 1))]
    visits = ["tree_id,kind"]
    visits += [f"tree_{n:02d},{kind}" for n in range(1, TREES + 1) for kind in "pqr"[: 1 + n % 3]]
    written = {"trees": trees, "crops": crops, "rings": rings, "visits": visits}
    return {f"{name}.csv": ("\n".join(rows) + "\n").encode() for name, rows in written.items()}


COLUMNS = {
    "trees.tree_id": "tree",
    "trees.badge": "badge",
    "crops.crop_id": "crop",
    "crops.tree_id": "tree",
    "trees.code": "code",
    "rings.ring": "ring",
    "rings.cut": "cut",
}
"""The columns that name units or rows, with the mark of their values: two keys, one of them a
relationship's parent column, one declared ``identifier``, a relationship's child column, one
derived from a key, and a derived key with the column it is derived from."""
DERIVED = {"trees.code": "trees.tree_id", "rings.cut": "rings.ring"}
UNIT = {"trees": ("trees", "crops"), "crops": ("crops", "trees"), "rings": ("rings",)}
"""The units from which each table's columns are asked for."""
DECLARED = {
    column: marks(mark, *range(1, 1 + (CROPS if mark == "crop" else TREES)))
    for column, mark in COLUMNS.items()
}
FILTERED = marks("tree", *range(1, TREES + 1))
"""What the coverage's record filter lists of the crops' trees: all that they hold."""


def edits(given: Json) -> list[Json]:
    return [
        *(
            put(
                "column",
                column,
                datatype="category",
                derived={
                    "op": "value_map",
                    "input": source.split(".")[1],
                    "map": dict(zip(DECLARED[source], DECLARED[column], strict=True)),
                },
            )
            for column, source in DERIVED.items()
        ),
        *(set_(column, "datatype", "category") for column in COLUMNS if column not in DERIVED),
        set_("rings", "primary_key", ["cut"]),
        set_("visits", "primary_key", ["tree_id", "kind"]),
        set_("visits.tree_id", "datatype", "category"),
        set_("visits.kind", "datatype", "category"),
        set_("visits.kind", "permissible_values", values("p", "q", "r")),
        put(
            "relationship",
            "rel:visits.of",
            child_table="visits",
            child_columns=["tree_id"],
            parent_table="trees",
            parent_columns=["tree_id"],
            cardinality="many-to-one",
            role="of",
        ),
        put("coverage", "cov:visits.of", relationship="rel:visits.of", parents="all"),
        *(
            set_(column, "permissible_values", values(*listed, ordered=column == "crops.tree_id"))
            for column, listed in DECLARED.items()
        ),
        set_("trees", "primary_key", ["tree_id"]),
        set_("crops", "primary_key", ["crop_id"]),
        set_("trees.badge", "identifier", True),
        set_("crops.number", "identifier", True),
        set_("trees.months", "datatype", "time_offset"),
        set_("trees.months", "units", "mo"),
        put(
            "relationship",
            "rel:crops.of",
            child_table="crops",
            child_columns=["tree_id"],
            parent_table="trees",
            parent_columns=["tree_id"],
            cardinality="many-to-one",
            role="of",
        ),
        put(
            "coverage",
            "cov:crops.of",
            relationship="rel:crops.of",
            parents="all",
            record_filter={"tree_id": FILTERED},
        ),
        put(
            "endpoint",
            "ep:fell",
            table="trees",
            time_column="months",
            status_column="fell",
            event_coding={"event": ["yes"], "censored": ["no"]},
        ),
        set_("dataset", "disclosure", given),
    ]


FORMS: tuple[Json, ...] = tuple(
    {"column": column, **form}
    for column, mark in COLUMNS.items()
    for form in (
        {},
        {"each": "category"},
        {"count": "rows"},
        {"aggregate": "count"},
        {"aggregate": "max"},
        {"aggregate": "min"},
        {"aggregate": "some", "values": [f"{mark}_01"]},
    )
)
"""Every form of a variable, of every column."""
PLACES = {
    "summary.distribution": "columns",
    "compare.columns": "columns",
    "survival.cox": "covariates",
}


def views() -> Iterator[tuple[str, str, str | None, Json]]:
    """Each analysis's views: the unit, its id, the column asked for and its parameters."""
    for analysis in sorted(CORE):
        if (place := PLACES.get(analysis)) is not None:
            given: Json = {"endpoint": "ep:fell"} if place == "covariates" else {}
            for form in FORMS:
                for unit in UNIT[form["column"].split(".")[0]]:
                    yield unit, analysis, form["column"], {**given, place: [form]}
        elif analysis == "compare.existence":
            leaf = {"kind": "value", "column": "trees.tree_id", "values": ["tree_01"]}
            yield "trees", analysis, None, {"predicates": [leaf]}
        else:
            given = {"endpoint": "ep:fell"} if analysis == "survival.km" else {}
            yield "trees", analysis, None, given


@pytest.fixture(scope="module")
def kept(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Store, Kept]]:
    root = tmp_path_factory.mktemp("keys")
    (root / "imports").mkdir()
    store, workers = Store(root / "data", clock=ticking_clock()), Kept()
    world = World(root, store)
    for dataset, given in SETTINGS.items():
        world.publish(dataset, files())
        latest = store.latest(dataset)
        assert latest is not None
        found = [each.id for each in store.descriptors(latest.manifest)]
        inferred = [gone(each) for each in found if each.startswith(("cov:", "rel:"))]
        curated(store, dataset, inferred)
        curated(store, dataset, edits(given))
    yield store, workers
    workers.stop()
    store.close()


def document(dataset: str, unit: str, analysis: str, params: Json) -> Json:
    """A document of one view, over every unit and over some of them."""
    fell = {"column": "rings.wood", "values": ["oak"]}
    if unit != "rings":
        fell = {"column": "trees.fell", "values": [True]}
    some = {"kind": "value", **fell}
    view: Json = {"analysis": analysis, "cohorts": ["every", "some"], "params": params}
    if not analysis.startswith("summary."):
        view["overlap"] = "allow"
    return {
        "aibi": "1",
        "dataset": dataset,
        "unit": unit,
        "cohorts": {"every": {"all": []}, "some": {"all": [some]}},
        "views": [view],
    }


@pytest.fixture(scope="module")
def ask(kept: tuple[Store, Kept]) -> Any:
    store, workers = kept

    def answer(dataset: str, k: int | None, unit: str, analysis: str, params: Json) -> Any:
        """The view's text, whether it was refused by which codes, and what it shows."""
        catalog = Catalog(store, workers=workers, registry=None, floor=k)
        asked = json.dumps({"document": document(dataset, unit, analysis, params)}).encode()
        said = call(catalog, BY_NAME["run_analysis"], asked)
        if isinstance(said, list):
            return said, "".join(map(repr, said)), None
        written = said.model_dump_json()
        return [], written, json.loads(written)

    return answer


SETTINGS: dict[str, Json] = {
    "keys": {"allow_row_ids": True},
    "own": {"allow_row_ids": True, "min_cell_count": 2},
    "none": {"allow_row_ids": False, "min_cell_count": 2},
}


def reads_out(params: Json) -> bool:
    """Whether the view's one variable is a form that gives its column's values."""
    [[form]] = [given for name, given in params.items() if name != "endpoint"]
    return form.get("aggregate") not in ("count", "some")


def as_offered(form: Json, offered: str) -> Json:
    """The form of the column that an alternative names, with the members it says it needs."""
    named = offered.split('"')[1]
    given: Json = {"column": form["column"], "aggregate": named}
    if "with bins" in offered:
        given["bins"] = [0, 2, 40]
    if "with values" in offered:
        given["values"] = [DECLARED[form["column"]][0]]
    return given


@pytest.mark.parametrize("k", FLOORS)
def test_an_output_reads_no_key_out_and_what_is_offered_instead_runs(ask: Any, k: int) -> None:
    withheld: Counter[tuple[str, str]] = Counter()
    for unit, analysis, column, params in views():
        refused, text, _ = ask("keys", k, unit, analysis, params)
        written = {*MARK.findall(json.dumps(params))}
        filtered = {*FILTERED} if unit == "trees" and (column or "")[:6] == "crops." else set()
        assert {*MARK.findall(text)} <= written | filtered, (unit, analysis, params)
        if analysis not in ("summary.distribution", "compare.columns"):
            continue
        assert column is not None
        if not reads_out(params):
            single = column.split(".")[0] == unit or unit == "crops"
            assert {str(each.code) for each in refused} <= (
                {"AGGREGATE_NOT_ALLOWED"} if single else {"MISSING_MEMBER"}
            ), (unit, analysis, params)
            continue
        [refusal] = refused
        offered = [each.text for each in refusal.alternatives or [] if hasattr(each, "text")]
        for each in offered:
            assert "rows" not in each
            assert "category" not in each
        if refusal.code != "WITHHELD_UNDER_K":
            continue
        assert refusal.path == "/views/0/params/columns/0/column"
        assert "D484" in "".join(getattr(part, "text", "") for part in refusal.message)
        withheld[analysis, column] += 1
        [form] = params["columns"]
        for each in offered:
            again, found, _ = ask("keys", k, unit, analysis, {"columns": [as_offered(form, each)]})
            assert again == [], (form, each)
            assert {*MARK.findall(found)} <= {DECLARED[column][0]} | filtered
    asked = {(a, c) for a in ("summary.distribution", "compare.columns") for c in COLUMNS}
    assert set(withheld) == asked


def test_without_a_count_an_output_names_what_the_rows_hold(ask: Any) -> None:
    """So the test above would see them; and with one the dataset's own setting binds alone."""
    for column, mark in COLUMNS.items():
        params = {"columns": [{"column": column}]}
        unit = column.split(".")[0]
        for analysis in ("summary.distribution", "compare.columns"):
            _, text, _ = ask("keys", None, unit, analysis, params)
            assert len({*MARK.findall(text)}) == len(DECLARED[column]), (analysis, column, mark)
            [refusal] = ask("own", None, unit, analysis, params)[0]
            assert refusal.code == "WITHHELD_UNDER_K"


@pytest.mark.parametrize("k", FLOORS)
def test_the_part_of_a_key_that_units_share_is_answered(ask: Any, k: int) -> None:
    """Each tree holds one, two or three kinds, four trees each: p is held by all twelve."""
    refused, _, found = ask("keys", k, "trees", "summary.distribution", KINDS)
    assert refused == []
    rows = found["results"][0]["values"]["positions"][0]["columns"][0]["categories"]
    counts = [row["proportion"]["numerator"] for row in rows]
    assert counts == ([12, 8, 4] if k < 5 else [12, None, None])
    assert ask("keys", k, "visits", "summary.distribution", KIND)[0] == []


@pytest.mark.parametrize("analysis", ["summary.distribution", "compare.columns"])
def test_a_number_that_names_a_row_is_read_out_in_no_form(ask: Any, analysis: str) -> None:
    """A histogram's bins may be as narrow as one crop's number, and a mean or a largest be one."""
    bins = {"bins": [0, 1, 2, 40]} if analysis == "summary.distribution" else {}
    forms: list[Json] = [{"aggregate": name, **bins} for name in ("max", "min", "mean")]
    if bins:
        forms.append({"count": "rows", **bins})
    for unit, given in [("crops", [{}, bins]), ("trees", forms)]:
        for form in given:
            params = {"columns": [{"column": "crops.number", **form}]}
            assert ask("keys", None, unit, analysis, params)[0] == [], form
            [refusal] = ask("keys", 3, unit, analysis, params)[0]
            assert refusal.code == "WITHHELD_UNDER_K"
            assert refusal.path == "/views/0/params/columns/0/column"
            offered = [each.text for each in refusal.alternatives if hasattr(each, "text")]
            asked = {name for each in offered for name in re.findall(r'"(\w+)"', each)}
            served = {"count"} if "bins" in form else {"count", "some", "every"}
            assert asked == (served if unit == "trees" else set[str]()), (form, offered)
    for k, more in ((None, {"max", "min", "mean"}), (3, set[str]())):
        [bare] = ask("keys", k, "trees", analysis, {"columns": [{"column": "crops.number"}]})[0]
        assert bare.code == "AGGREGATE_REQUIRED"
        offered = {each.text for each in bare.alternatives if hasattr(each, "text")}
        assert {name for name in offered if "rows" not in name} == {"count", "some", "every"} | more
        assert any("rows" in name for name in offered) is (k is None and bool(bins))
    counted = {"columns": [{"column": "crops.number", "aggregate": "count", **bins}]}
    assert ask("keys", 3, "trees", analysis, counted)[0] == []


KIND: Json = {"columns": [{"column": "visits.kind"}]}
KINDS: Json = {"columns": [{"column": "visits.kind", "each": "category"}]}


@pytest.mark.parametrize("k", FLOORS)
def test_where_row_ids_are_not_allowed_no_identifier_is_read(ask: Any, k: int) -> None:
    """§5.4's identifier columns, before anything is asked of *k*; a count of rows names none."""
    for unit, analysis, column, params in views():
        if column in (*DERIVED, "rings.ring") or analysis not in PLACES:
            continue
        refused, text, _ = ask("none", k, unit, analysis, params)
        assert refused or "count" in json.dumps(params), (unit, analysis, params)
        assert not {*MARK.findall(text)} - {*MARK.findall(json.dumps(params)), *FILTERED}


@pytest.mark.parametrize("column", ["trees.tree_id", "trees.badge", "trees.code"])
def test_the_question_a_refusal_names_counts_the_units_with_a_value(ask: Any, column: str) -> None:
    leaf = {"kind": "value", "column": column, "values": [DECLARED[column][0]]}
    refused, text, found = ask(
        "keys", 3, "trees", "compare.existence", {"predicates": [{"known": leaf}]}
    )
    assert refused == []
    assert {*MARK.findall(text)} == {DECLARED[column][0]}
    [first, _] = found["results"][0]["values"]["positions"]
    assert [one["proportion"]["numerator"] for one in first["predicates"]] == [TREES]


@pytest.mark.parametrize("analysis", ["summary.distribution", "compare.columns"])
def test_a_result_computed_before_the_rule_is_not_given_and_is_explained_without_its_values(
    kept: tuple[Store, Kept], analysis: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A result cached under *k* before D484, by the same view: neither the cache nor
    ``explain`` of its id gives a value of it afterwards, and the check at the run holds alone."""
    store, workers = kept
    catalog = Catalog(store, workers=workers, registry=None, floor=3)
    written = document("keys", "trees", analysis, {"columns": [{"column": "trees.badge"}]})
    body = json.dumps({"document": written}).encode()
    with monkeypatch.context() as before:
        before.setattr(distribution, "withheld_under_k", lambda _: None)
        before.setattr(columns, "withheld_under_k", lambda _: None)
        for hit in (False, True):
            said = call(catalog, BY_NAME["run_analysis"], body)
            assert not isinstance(said, list)
            [result] = json.loads(said.model_dump_json())["results"]
            assert result["issuance"]["cache_hit"] is hit
            assert len({*MARK.findall(json.dumps(result))}) == len(DECLARED["trees.badge"])
    [refusal] = cast(list[Any], call(catalog, BY_NAME["run_analysis"], body))
    assert refusal.code == "WITHHELD_UNDER_K"
    for id in (result["issuance"]["id"], result["derivation"]["id"]):
        said = call(catalog, BY_NAME["explain"], json.dumps({"id": id}).encode())
        assert not isinstance(said, list), id
        assert MARK.findall(said.model_dump_json()) == []
    monkeypatch.setattr(views_module, "_withheld_form", lambda *_: None)
    with pytest.raises(ValueError, match="refused for disclosure is never run"):
        call(catalog, BY_NAME["run_analysis"], body)


VISITS = "abcdefgh"
PLATES = [f"plate_{n}" for n in range(8)]
ILL: Json = {"kind": "value", "column": "visits.ill", "values": [True]}


@contextmanager
def visited(root: Path, trees: list[str], visits: list[str], floor: int) -> Iterator[Any]:
    """The tools over trees and their visits, keyed by tree and kind, under a floor; and what
    edits the release that they read."""
    (root / "imports").mkdir(exist_ok=True)
    store, workers = Store(root / "data", clock=ticking_clock()), Kept()
    given = {"trees": ["tree_id,wood,plate", *trees], "visits": ["tree_id,kind,ill", *visits]}
    try:
        written = {name: ("\n".join(rows) + "\n").encode() for name, rows in given.items()}
        World(root, store).publish("few", {f"{name}.csv": b for name, b in written.items()})
        latest = store.latest("few")
        assert latest is not None
        found = [each.id for each in store.descriptors(latest.manifest)]
        curated(store, "few", [gone(each) for each in found if each.startswith(("cov:", "rel:"))])
        of = next(edit for edit in edits({}) if "rel:visits.of" in json.dumps(edit))
        typed = ("trees.tree_id", "trees.wood", "trees.plate", "visits.tree_id", "visits.kind")
        curated(
            store,
            "few",
            [
                *(set_(column, "datatype", "category") for column in typed),
                set_("trees", "primary_key", ["tree_id"]),
                set_("visits", "primary_key", ["tree_id", "kind"]),
                set_("visits.kind", "permissible_values", values(*VISITS)),
                set_("trees.plate", "permissible_values", values(*PLATES)),
                of,
            ],
        )
        catalog = Catalog(store, workers=workers, registry=None, floor=floor)

        def said(tool: str, unit: str, cohort: tuple[Json, ...], *views: Json) -> Any:
            document = {
                "aibi": "1",
                "dataset": "few",
                "unit": unit,
                "cohorts": {"some": {"all": list(cohort)}},
                "views": list(views),
            }
            body = json.dumps({"document": document}).encode()
            answer = call(catalog, BY_NAME[tool], body)
            return answer if isinstance(answer, list) else json.loads(answer.model_dump_json())

        def asked(unit: str, column: str, *cohort: Json) -> Any:
            """The categories' values and TRUE counts, or the refusals."""
            params = {"columns": [{"column": column}]}
            view = {"analysis": "summary.distribution", "cohorts": ["some"], "params": params}
            answer = said("run_analysis", unit, cohort, view)
            if isinstance(answer, list):
                return answer
            [result] = answer["results"]
            [shown] = result["values"]["positions"][0]["columns"]
            return [
                ([value["data"] for value in row["values"]], row["proportion"]["numerator"])
                for row in shown["categories"]
                if not row.get("other_values")
            ]

        def size(unit: str, *cohort: Json) -> Any:
            [counted] = said("count_cohort", unit, cohort)["counts"]
            return counted["count"]["population"]["n_true"]

        def mark(*columns: str) -> None:
            curated(store, "few", [set_(column, "identifier", True) for column in columns])

        yield asked, size, mark
    finally:
        workers.stop()
        store.close()


def test_a_value_that_few_units_hold_places_them_and_marking_its_column_withholds_it(
    tmp_path: Path,
) -> None:
    """Two of §8.4's Limits. ``visits.kind`` is answered, a key's category beside a foreign key
    that varies, and the cohort here leaves one tree, so each kind is one visit; and ``trees.plate``
    is one tree's in the rows, which no descriptor says. Marked ``identifier``, each is refused."""
    trees = [f"t{n},{'elm' if n == 0 else 'oak'},{plate}" for n, plate in enumerate(PLATES)]
    visits = [
        f"t{n},{kind},{'yes' if kind in 'cdef' else 'no'}" for n in range(8) for kind in VISITS
    ]
    elm = {"kind": "value", "column": "trees.wood", "values": ["elm"]}
    some = {"kind": "value", "column": "trees.plate", "values": PLATES[2:6]}
    with visited(tmp_path, trees, visits, 3) as (asked, _, mark):
        for unit, column, cohort, listed in (
            ("visits", "visits.kind", (elm, ILL), [*VISITS]),
            ("trees", "trees.plate", (some,), PLATES),
        ):
            assert asked(unit, column, *cohort) == [
                *(([value], 0) for value in listed[:2]),
                (listed[2:6], 4),
                *(([value], 0) for value in listed[6:]),
            ]
        mark("visits.kind", "trees.plate")
        for refused in (
            asked("visits", "visits.kind", elm, ILL),
            asked("trees", "trees.plate", some),
        ):
            assert [each.code for each in refused] == ["WITHHELD_UNDER_K"]


@pytest.mark.parametrize("k", FLOORS)
@pytest.mark.parametrize("last", [False, True], ids=["last tree out", "last tree in"])
def test_kinds_that_nearly_the_same_trees_hold_place_a_tree_in_a_cohort_of_any_size(
    tmp_path: Path, last: bool, k: int
) -> None:
    """The same Limit with many trees and nothing hidden. Every tree has kind ``a`` and all but
    the last have ``b``, and the cohort is by a condition on the tree. The two counts differ by one
    where the last tree is in it, and are equal where it is out. Marking the column withholds the
    counts, and the cohort's size, which §8.4 always shows, still differs."""
    ill = {1, 3, 5, 6, 8, 10, 13 if last else 12}
    trees = [f"t{n},{'elm' if n in ill else 'oak'},{PLATES[0]}" for n in range(14)]
    visits = [f"t{n},{kind},no" for kind in "ab" for n in range(14 if kind == "a" else 13)]
    elm = {"kind": "value", "column": "trees.wood", "values": ["elm"]}
    with visited(tmp_path, trees, visits, k) as (asked, size, mark):
        shown = asked("visits", "visits.kind", elm)
        assert shown[:2] == [(["a"], 7), (["b"], 6 if last else 7)]
        assert {count for _, count in shown[2:]} == {0}
        mark("visits.kind")
        assert [each.code for each in asked("visits", "visits.kind", elm)] == ["WITHHELD_UNDER_K"]
        assert size("visits", elm) == (13 if last else 14)
