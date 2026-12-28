"""Whatever makes a public tool serve less of a column or a table is asked for before it is lost
(SPEC D476), over every field that the models have.

**The domain.** Each field of ``ColumnFields`` and ``TableFields``, with values of its own
(``COLUMN``, ``TABLE``: a field that is new to a model fails until it is there), and each removal of
what an importer inferred; on a column of each type that the file importer infers (``TYPES``), with
few values, one of them rare, and with 160, more than are listed. What a type does not take is
refused by the session and left out.

**The oracle** knows neither ``curated.ALIKE`` nor any list of what hides. It reads
``describe_column``, ``summary.distribution`` with bins that a reader names, and ``count_cohort``,
without a floor and under each of ``FLOORS``, before the setting and after it: a setting *hides*
where any fact that was served is served no more. The next source then has the column under another
header, one of its cells another, so that nothing but the id says that it is gone.

``HIDES`` is what the tools were found to hide by, so that a domain in which nothing hides fails.

Mutants: each field of the models put on ``curated.ALIKE``, but those that are there; a value of a
field, ``category`` among them, taken for one that hides nothing."""

import csv
import io
import itertools
import json
import re
import zipfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import replace
from datetime import date, timedelta
from typing import Any, get_args

import pytest

import aibi
from aibi.core.catalog.analyses import run_analysis
from aibi.core.catalog.cohorts import count_cohort
from aibi.core.catalog.service import Catalog, ToolRefused
from aibi.core.engine.worker import Workers
from aibi.core.importers.files import FileImporter
from aibi.core.importers.infer import TRIED
from aibi.core.schema.catalog import DescribeColumn, DescribeDataset, SearchCatalog
from aibi.core.schema.cohorts import CountCohort, RunAnalysis
from aibi.core.schema.descriptors import ColumnFields, Descriptor, TableFields
from aibi.core.schema.limits import MAX_COHORTS, MAX_VIEWS, QueryLimits
from aibi.core.schema.pack_api import (
    ConfinedPath,
    ImportOptions,
    ImportResult,
    Pack,
    PackManifest,
    PackRegistry,
)

Server = Any
Json = dict[str, Any]
Fact = tuple[Any, ...]
FLOORS = (None, 2, 3, 4, 5)
ROWS = 320
WORKERS = Workers(QueryLimits())


def few(row: int) -> int:
    """Four values: of 157, 120, 40 and 3 rows."""
    return 3 if row in (5, 105, 205) else 2 if row % 8 == 0 else 1 if row % 8 < 4 else 0


def many(row: int) -> int:
    """160 values, each of two rows."""
    return row % 160


DAY = date(1950, 1, 1)
TYPES: dict[str, Callable[[int], str]] = {
    "integer": lambda n: str(10_000 + 7 * n),
    "number": lambda n: str(100.5 + n),
    "date": lambda n: (DAY + timedelta(31 * n)).isoformat(),
    "datetime": lambda n: (DAY + timedelta(31 * n)).isoformat() + "T10:00:00Z",
    "boolean": lambda n: "yes" if n % 2 else "no",
    "text": lambda n: f"word{n}",
    "list": lambda n: json.dumps([f"a{n}", f"b{n % 3}"]),
}
COLUMNS = {
    f"{name}_{width.__name__}": lambda row, cell=cell, width=width: cell(width(row))
    for name, cell in TYPES.items()
    for width in (few, many)
    if (name, width) != ("boolean", many)
}
"""By its header, the cells of each column."""


def cells(header: str) -> list[str]:
    return sorted({COLUMNS[header](row) for row in range(ROWS)})


CODED = {"NA": "UNKNOWN"}
COLUMN: dict[str, Callable[[str], list[Any]]] = {
    "datatype": lambda _: [
        *("number", "integer", "string", "boolean", "date", "datetime", "category", "time_offset"),
        "list<category>",
    ],
    "units": lambda _: ["mo"],
    "range": lambda _: [{"min": 0, "max": 1_000_000}],
    "permissible_values": lambda at: [{"values": [{"value": cells(at)[0], "label": "X"}]}],
    "missing_codes": lambda at: [dict.fromkeys(cells(at)[:2], "UNKNOWN")],
    "identifier": lambda _: [True, False],
    "concepts": lambda _: [[{"system": "own", "code": "x", "label": "X", "relation": "exact"}]],
    "maps_to": lambda _: [{"concept": "core:age_years"}, {"concept": "core:sex"}],
    "derived": lambda _: [{"op": "value_map", "input": "key", "map": {"x": "y"}}],
    "list_syntax": lambda _: [{"format": "json"}, {"format": "delimited", "delimiter": "o"}],
    "completeness": lambda _: ["complete", "partial", "unknown"],
    "source": lambda _: [{"original_name": "other"}],
    "absent": lambda at: [cells(at)[:1]],
    "assumed": lambda at: [{"value": "none", "tokens": cells(at)[:2]}],
}
"""By each field of a column, values for the column with that header."""
HIDES = {
    "datatype",
    "identifier",
    "range",
    "permissible_values",
    "missing_codes",
    "assumed",
    "list_syntax",
}
NOT_TAKEN = {"derived", "absent"}
"""Those that no column of a source takes in a session."""
TABLE_HIDES = {
    "role": {'"coverage"'},
    "primary_key": {'["key", "text_few"]'},
    "withhold_under_k": {"true"},
}
"""By field, the values that hide."""
TABLE: dict[str, list[Any]] = {
    "grain": ["one of them"],
    "role": [*get_args(get_args(TableFields.model_fields["role"].annotation)[0])],
    "primary_key": [["key", "text_few"]],
    "maps_to": [{"concept": "core:person"}],
    "time_origin": ["core:origin.birth"],
    "source": [],
    "withhold_under_k": [True, False],
}
"""By each field of a table, values; ``source``, which holds how it is parsed, is given below."""


# --- What the tools serve ------------------------------------------------------------------------


NAMES = re.compile(r"[0-9a-f]{64}|\bp\.[a-z_0-9]+")
"""A digest, which a leaf's key and a link are by, and a column's id."""


def facts(at: Fact, found: Any) -> Iterator[Fact]:
    """Each value of an answer, with where it is, but for what names the release or the column."""
    if isinstance(found, dict):
        for name, value in found.items():
            yield from facts((*at, NAMES.sub("", name)), value)
    elif isinstance(found, list):
        for index, value in enumerate(found):
            yield from facts((*at, index), value)
    elif found is not None:
        yield (*at, NAMES.sub("", found) if isinstance(found, str) else found)


BINS: Mapping[str, Json] = {
    "integer": {"bins": [10_000, 10_010, 10_400, 12_000]},
    "number": {"bins": [100, 103, 200, 300]},
}
"""By type, edges that a reader names."""
VALUE: Mapping[str, Any] = {"integer": 10_000, "number": 100.5, "boolean": True, "list": "a0"}
"""By type, a value that a reader counts, where it is not the cell as it is written."""


def views(header: str) -> Json:
    column = {"column": f"p.{header}", **BINS.get(header.partition("_")[0], {})}
    return {
        "analysis": "summary.distribution",
        "cohorts": ["every"],
        "params": {"columns": [column]},
    }


def cohort(header: str) -> Json:
    kind = header.partition("_")[0]
    value = VALUE.get(kind, TYPES[kind](0))
    return {"all": [{"kind": "value", "column": f"p.{header}", "values": [value]}]}


def run(catalog: Catalog, dataset: str, headers: Sequence[str], tool: str) -> dict[str, Any]:
    """By header, what the tool gives of it; those that are refused are left out, and the others
    asked again."""
    base = {"aibi": "1", "dataset": dataset, "unit": "p"}
    while headers:
        try:
            if tool == "count_cohort":
                written = {**base, "cohorts": {each: cohort(each) for each in headers}}
                counts = count_cohort(catalog, CountCohort(document=written)).counts
                return {each.cohort.data: each.count.population for each in counts}
            written = {**base, "cohorts": {"every": {"all": []}}, "views": [*map(views, headers)]}
            results = run_analysis(catalog, RunAnalysis(document=written)).results
            return dict(zip(headers, (each.values for each in results), strict=True))
        except ToolRefused as error:
            parts = [(each.path or "").split("/") for each in error.refusals]
            named = {part[2] for part in parts if len(part) > 2 and part[1] in ("cohorts", "views")}
            left = [
                each
                for at, each in enumerate(headers)
                if (each if tool == "count_cohort" else str(at)) not in named
            ]
            # One that is refused as a whole says nothing of any.
            headers = left if len(left) < len(headers) else []
    return {}


TOOLS = (("count_cohort", MAX_COHORTS), ("run_analysis", MAX_VIEWS))
"""The tools that serve a column's values besides ``describe_column``, and how many each takes."""


def served(
    server: Server,
    dataset: str,
    headers: Sequence[str],
    floors: Sequence[int | None] = FLOORS,
    tools: Sequence[tuple[str, int]] = TOOLS,
) -> dict[str, set[Fact]]:
    """By header, every fact that the tools serve of its values."""
    found: dict[str, set[Fact]] = {header: set() for header in headers}
    for floor in floors:
        catalog = Catalog(server.store, registry=None, floor=floor, workers=WORKERS)
        for header in headers:
            asked = DescribeColumn(dataset=dataset, column=f"p.{header}")
            try:
                said = catalog.describe_column(asked).statistics
            except ToolRefused:
                continue
            found[header] |= {*facts((floor, "describe"), json.loads(said.model_dump_json()))}
        for tool, size in tools:
            for start in range(0, len(headers), size):
                gave = run(catalog, dataset, headers[start : start + size], tool)
                for header, said in gave.items():
                    found[header] |= {*facts((floor, tool), json.loads(said.model_dump_json()))}
    return found


# --- The sources ---------------------------------------------------------------------------------


class Sources:
    def __init__(self, server: Server, *, pack: str | None = None) -> None:
        self.server = server
        self.pack = {} if pack is None else {"pack": pack}
        self.turns = itertools.count(1)

    def write(self, headers: Mapping[str, str], *, edited: bool, name: str = "p") -> Json:
        """A file of ``ROWS`` rows with a key and, by header, the cells of a column of
        ``COLUMNS``; ``edited``, two cells of each have changed places."""
        made = {header: [COLUMNS[of](row) for row in range(ROWS)] for header, of in headers.items()}
        for each in made.values() if edited else ():
            each[0], each[1] = each[1], each[0]
        at = self.server.imports / f"s{next(self.turns)}.zip"
        lines = io.StringIO()
        out = csv.writer(lines, lineterminator="\n")
        out.writerow(["key", *headers])
        out.writerows([f"k{row}", *(each[row] for each in made.values())] for row in range(ROWS))
        with zipfile.ZipFile(at, "w") as written:
            written.writestr(f"{name}.csv", lines.getvalue())
        return {"source": {"path": str(at)}, **self.pack}

    def begin(self, dataset: str, headers: Mapping[str, str]) -> None:
        route = f"/operator/datasets/{dataset}/import"
        answer = self.server.post(route, self.write(headers, edited=False))
        assert answer.status_code == 200, answer.text

    def asked(self, dataset: str, body: Json) -> set[str]:
        answer = self.server.post(f"/operator/datasets/{dataset}/reimport", body)
        if answer.status_code == 200:
            return set()
        return {each["path"].split("/")[2] for each in answer.json()["refusals"]}

    def curate(self, dataset: str, edits: Mapping[str, Sequence[Json]]) -> set[str]:
        """Publish the edits, by the header they are of; the headers of those the session took."""
        held = dict(edits)
        while held:
            opened = self.server.open(dataset)
            whose = [name for name, some in held.items() for _ in some]
            changed = self.server.change(
                dataset, opened, *(each for some in held.values() for each in some)
            )
            draft = opened["draft"]
            if changed.status_code == 200:
                draft = changed.json()["draft"]
                changed = self.server.end(dataset, opened, draft, "publish")
                if changed.status_code == 200:
                    return {*held}
            self.server.end(dataset, opened, draft, "discard")
            parts = [(each["path"] or "").split("/") for each in changed.json()["refusals"]]
            bad = {
                whose[int(part[2])] if part[1] == "edits" else part[2].partition(".")[2]
                for part in parts
            }
            assert bad & held.keys(), changed.text
            held = {name: some for name, some in held.items() if name not in bad}
        return set()


@pytest.fixture(scope="module")
def plain() -> dict[str, set[Fact]]:
    """By header of ``COLUMNS``, what is served of it where nothing is set: filled once."""
    return {}


Edits = Mapping[str, Sequence[Sequence[Json]]]
"""By a name of ``COLUMNS``, edits that are each made on such a column of its own."""


def hidden(server: Server, plain: dict[str, set[Fact]], edits: Edits) -> tuple[set[str], set[str]]:
    """The names of ``COLUMNS`` that some edit was taken on, and those that one hid. Where the
    tools serve less of a column, it is asked for once it is gone."""
    sources = Sources(server)
    if not plain:
        sources.begin("plain", {header: header for header in COLUMNS})
        plain |= served(server, "plain", [*COLUMNS])
        assert all(plain.values())
    of = {f"{header}_{at}": header for header, some in edits.items() for at in range(len(some))}
    sources.begin("d", of)
    taken = sources.curate(
        "d",
        {
            f"{header}_{at}": [{**each, "descriptor": f"p.{header}_{at}"} for each in edit]
            for header, some in edits.items()
            for at, edit in enumerate(some)
        },
    )
    now = served(server, "d", sorted(taken))
    less = {name for name in taken if plain[of[name]] - now[name]}
    asked = sources.asked("d", sources.write({f"x{name}": of[name] for name in of}, edited=True))
    assert {f"p.{name}" for name in less} <= asked
    return {of[name] for name in taken}, {of[name] for name in less}


def test_the_columns_are_of_every_type_that_is_inferred(server: Server) -> None:
    Sources(server).begin("d", {header: header for header in COLUMNS})
    latest = server.store.latest("d").manifest
    types = {
        each.id.partition(".")[2]: each.fields.datatype
        for each in server.store.descriptors(latest)
        if each.kind == "column"
    }
    assert {types[header] for header in COLUMNS} == {*TRIED, "category", "string", "list<category>"}


NO_LIST = {"op": "remove", "pointer": "/fields/list_syntax"}


@pytest.mark.parametrize("field", COLUMN)
def test_a_column_s_field_that_hides_is_asked_for(
    server: Server, plain: dict[str, set[Fact]], field: str
) -> None:
    assert {*COLUMN} == {*ColumnFields.model_fields}
    edits: dict[str, list[list[Json]]] = {
        header: [
            [
                *([NO_LIST] if field == "datatype" and header.startswith("list_") else []),
                {"op": "set", "pointer": f"/fields/{field}", "value": value},
            ]
            for value in COLUMN[field](header)
        ]
        for header in COLUMNS
    }
    taken, found = hidden(server, plain, edits)
    assert bool(taken) is (field not in NOT_TAKEN)
    assert bool(found) is (field in HIDES)
    if field in ("datatype", "identifier"):
        assert found == {*COLUMNS}


def test_a_removed_datatype_hides_and_is_asked_for(
    server: Server, plain: dict[str, set[Fact]]
) -> None:
    """All that the file importer infers of each column, but its label, which no session removes."""
    remove = {"op": "remove", "pointer": "/fields/datatype"}
    edits = {
        header: [[NO_LIST, remove] if header.startswith("list_") else [remove]]
        for header in COLUMNS
    }
    taken, found = hidden(server, plain, edits)
    assert taken == found == {*COLUMNS}


SAYS = {"p": "What the table is about", "p.integer_few": "What the header says of it"}


class Defining:
    """The core's file importer, giving some descriptors a definition, as a format may that has
    lines of words above its cells."""

    def import_source(self, source: ConfinedPath, options: ImportOptions) -> ImportResult:
        result = FileImporter().import_source(source, options)
        found: list[Descriptor] = []
        for each in result.descriptors:
            # Under another header, or file name, the source says the same of it.
            says = SAYS["p.integer_few" if each.kind == "column" else "p"]
            if each.kind not in ("table", "column") or each.id.endswith(".key"):
                found.append(each)
                continue
            written = each.model_dump(mode="json")
            entry = {"status": "imported", "by": "importer:defining@1.0.0", "at": options.at}
            written["definition"] = says
            written["curation"]["/definition"] = {**entry, "inferred": says}
            found.append(type(each).model_validate(written))
        return replace(result, descriptors=found)


def test_a_removed_definition_hides_and_is_asked_for(make_server: Any) -> None:
    """The words are served by nothing once they are removed, and would be again with a new id."""
    manifest = PackManifest(id="defining", version="1.0.0", results_version=1, requires_core=">=0")
    registry = PackRegistry(
        [Pack(manifest=manifest, importer=Defining())], core_version=aibi.__version__
    )
    server = make_server(registry=registry)
    sources = Sources(server, pack="defining")

    def says(dataset: str, name: str, words: str) -> bool:
        """Whether a tool says the words, of the table or the column."""
        catalog = Catalog(server.store, registry=registry, floor=None, workers=WORKERS)
        answers = [catalog.describe_dataset(DescribeDataset(dataset=dataset)).model_dump_json()]
        if "." in name:
            asked = DescribeColumn(dataset=dataset, column=name)
            answers.append(catalog.describe_column(asked).model_dump_json())
        hits = catalog.search_catalog(SearchCatalog(text=words)).hits
        shown = any(words in each for each in answers)
        assert shown is (dataset in {each.dataset for each in hits})
        return shown

    for at, (name, words) in enumerate(SAYS.items()):
        dataset = f"d{at}"
        sources.begin(dataset, {"integer_few": "integer_few"})
        assert says(dataset, name, words)
        edit = {"op": "remove", "descriptor": name, "pointer": "/definition"}
        taken = sources.curate(dataset, {"": [edit]})
        assert taken == {""}
        assert not says(dataset, name, words)
        column = "." in name
        new = {"other" if column else "integer_few": "integer_few"}
        source = sources.write(new, edited=True, name="p" if column else "r")
        assert sources.asked(dataset, source) == {name}
        answer = server.post(f"/operator/datasets/{dataset}/reimport", source)
        [refusal] = answer.json()["refusals"]
        said = "".join(part.get("text", "") for part in refusal["message"])
        assert "a definition as the importer gives it" in said


def test_no_session_removes_a_label(server: Server) -> None:
    sources = Sources(server)
    sources.begin("d", {"text_few": "text_few"})
    opened = server.open("d")
    for each in ("p", "p.key"):
        refused = server.change(
            "d", opened, {"op": "remove", "descriptor": each, "pointer": "/label"}
        )
        assert [found["code"] for found in refused.json()["refusals"]] == ["INVALID_VALUE"]


# --- Tables, and what names them -----------------------------------------------------------------


@pytest.mark.parametrize("field", TABLE)
def test_a_table_s_field_that_hides_is_asked_for(server: Server, field: str) -> None:
    """The file has another name in the next source, and one of its rows is another."""
    assert {*TABLE} == {*TableFields.model_fields}
    sources = Sources(server)
    headers = {header: header for header in ("integer_few", "text_few")}
    hides: set[str] = set()
    sources.begin("plain", headers)
    before = served(server, "plain", [*headers])
    [held] = [
        each
        for each in server.store.descriptors(server.store.latest("plain").manifest)
        if each.id == "p"
    ]
    source = held.model_dump(mode="json", exclude_unset=True)["fields"]["source"]
    other = {**source, "original_name": "o.csv", "parse": {**source["parse"], "encoding": "ascii"}}
    for at, value in enumerate(TABLE[field] or [other]):
        dataset = f"d{at}"
        sources.begin(dataset, headers)
        edit = {"op": "set", "descriptor": "p", "pointer": f"/fields/{field}", "value": value}
        assert sources.curate(dataset, {"": [edit]})
        now = served(server, dataset, [*headers])
        if any(before[header] - now[header] for header in headers):
            hides.add(json.dumps(value))
            assert "p" in sources.asked(dataset, sources.write(headers, edited=True, name="r"))
    assert hides == TABLE_HIDES.get(field, set())


def test_when_an_endpoint_s_clock_begins_hides_nothing(server: Server) -> None:
    """``/fields/time_origin``, which is on the list for an endpoint and a table: what
    ``survival.km`` gives is the same with it and without."""
    sources = Sources(server)
    headers = {header: header for header in ("number_many", "boolean_few")}
    fields: Json = {
        "table": "p",
        "time_column": "number_many",
        "status_column": "boolean_few",
        "event_coding": {"event": [True], "censored": [False]},
    }
    view = {"analysis": "survival.km", "cohorts": ["every"], "params": {"endpoint": "ep:death"}}
    found: list[set[Fact]] = []
    for at, more in enumerate([{}, {"time_origin": "core:origin.birth"}]):
        sources.begin(f"d{at}", headers)
        body = {"kind": "endpoint", "id": "ep:death", "label": "x", "fields": {**fields, **more}}
        times = [
            {
                "op": "set",
                "pointer": f"/fields/{name}",
                "value": value,
                "descriptor": "p.number_many",
            }
            for name, value in (("datatype", "time_offset"), ("units", "mo"))
        ]
        server.curate(f"d{at}", *times, {"op": "put", "descriptor": body})
        written = {"aibi": "1", "dataset": f"d{at}", "unit": "p", "views": [view]}
        # Under a floor the analysis is refused whole.
        catalog = Catalog(server.store, registry=None, workers=WORKERS)
        request = RunAnalysis(document={**written, "cohorts": {"every": {"all": []}}})
        [result] = run_analysis(catalog, request).results
        found.append({*facts((), json.loads(result.values.model_dump_json()))})
    assert found[0] == found[1] != set()
