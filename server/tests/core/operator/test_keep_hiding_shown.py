"""What is asked for at a re-import is all that is moved, and what is not shows no more than the
importer's reading would; an answer gives up, or keeps, what it names and nothing else; and two
re-imports do what one does (SPEC D482).

**No more than the importer** (``test_nothing_that_is_not_asked_for_shows_more``;
``release_histories.py`` has it over whole datasets and chains of files). The domain: a column that
the importer reads as each type, its datatype confirmed or set to another, and next the cells of
each other type. The oracle is a plain import of the same cells: where nobody was asked, what is
served of the column is no more than there, without a floor and at 2, 3 and 5
(``test_keep_hiding.more``). ``test_keep_hiding`` has the same oracle over every field, and
``tests/core/store/test_keeping.py`` the rule itself.

**What an answer names** (``test_an_answer_gives_up_what_it_names``): every pair of files that end
something else of one column, the second in the first's place once that was refused.

**Two steps**, with an edit in between, are in ``test_keep_hiding_seen.py``.

Mutants: a move of a key, a role, ``identifier`` or a token not asked for; the fields that an
answer names not compared; the last
round that ends no more than the others; a pack's crash that ends what is set."""

import itertools
import json
import re
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from tests.core.importers.asking import STALE, TRIED, ending, keeping, others
from tests.core.operator.harness import Cli
from tests.core.operator.test_curation_moved import (
    OTHERS,
    codes,
    command,
    descriptors,
    hide,
    moved,
    set_,
    words,
)
from tests.core.operator.test_every_field import WORKERS
from tests.core.operator.test_keep_hiding import more
from tests.core.operator.test_keep_hiding_ways import (
    AREAS,
    ODD,
    ROWS,
    TEXT,
    ZIPS,
    Cells,
    File,
    field,
    file_of,
    marks,
    told,
)

import aibi
from aibi.core.catalog.cohorts import count_cohort
from aibi.core.catalog.service import Catalog, ToolRefused
from aibi.core.importers import run
from aibi.core.importers.files import FileImporter
from aibi.core.schema.catalog import (
    DescribeColumn,
    DescribeDataset,
    QueueRequest,
    SearchCatalog,
)
from aibi.core.schema.cohorts import CountCohort
from aibi.core.schema.output import Segment, text
from aibi.core.schema.pack_api import Pack, PackManifest, PackRegistry
from aibi.core.schema.refusals import Refusal, RefusalCode
from aibi.core.store.sources import TypedSource
from aibi.core.store.store import Store

Json = dict[str, Any]
Server = Any
CELLS: dict[str, Cells] = {
    "date": [f"19{50 + row // 2}-0{row % 9 + 1}-1{row % 7}" for row in range(ROWS)],
    "few dates": marks("1950-03-04", "1961-05-06", "1972-07-08"),
    "datetime": [f"2020-01-0{row % 9 + 1}T1{row % 7}:00:00" for row in range(ROWS)],
    "integer": [str(4_000_001 + 37 * row) for row in range(ROWS)],
    "few integers": ZIPS,
    "number": [str(100.5 + row) for row in range(ROWS)],
    "boolean": marks("true", "false"),
    "category": AREAS,
    "string": TEXT,
}
"""Cells that the importer reads as each type, all of which a category or text can hold."""


def kind(name: str) -> str:
    """What the importer reads the cells of that name as."""
    return name.removeprefix("few ").removesuffix("s")


@pytest.fixture
def file(server: Server) -> File:
    return File(server)


def confirm(descriptor: str, *names: str) -> Json:
    pointers = {"pointers": [f"/fields/{each}" for each in names]} if names else {}
    return {"op": "confirm", "descriptor": descriptor, **pointers}


def shown(server: Server, dataset: str, column: str = "t.code") -> list[Json]:
    """The column's distribution, without a floor and with each."""
    found: list[Json] = []
    for floor in (None, 2, 3, 5):
        catalog = Catalog(server.store, registry=None, floor=floor)
        said = catalog.describe_column(DescribeColumn(dataset=dataset, column=column)).statistics
        found.append(json.loads(said.distribution.model_dump_json()))
    return found


def bare(found: Sequence[Json]) -> str:
    """The distributions without their references, which name the release."""
    return re.sub(r"sha256:[0-9a-f]{64}", "", json.dumps(found))


def plainly(server: Server, body: Json, column: str = "t.code") -> list[Json]:
    """The same of a plain import of the same file."""
    turn = f"plain{next(TURNS)}"
    answer = server.post(f"/operator/datasets/{turn}/import", body)
    assert answer.status_code == 200, answer.text
    return shown(server, turn, column)


def descriptors_of(server: Server, dataset: str) -> dict[str, Any]:
    latest = server.store.latest(dataset)
    return {each.id: each for each in server.store.descriptors(latest.manifest)}


TURNS = itertools.count(1)


class Declaring:
    """The file importer, or, with ``said``, one that declares the type of ``t.code``."""

    said: str | None = None
    by: str | None = None
    """The version of it that the entries name, where it is another."""

    def import_source(self, source: Any, options: Any) -> Any:
        result = FileImporter().import_source(source, options)
        found = []
        for each in result.descriptors:
            if each.id == "t.code" and self.said is not None:
                made: Any = each.model_dump(mode="json", exclude_unset=True)
                made["fields"]["datatype"] = self.said
                entry = {**made["curation"]["/label"], "inferred": self.said}
                made["curation"]["/fields/datatype"] = entry
                each = type(each).model_validate(made)
            if self.by is not None:
                made = each.model_dump(mode="json", exclude_unset=True)
                for entry in made["curation"].values():
                    entry["by"] = self.by
                each = type(each).model_validate(made)
            found.append(each)
        return replace(result, descriptors=found)


def pack(**given: Any) -> PackRegistry:
    manifest = PackManifest(id="own", version="1.0.0", results_version=1, requires_core=">=0")
    return PackRegistry([Pack(manifest=manifest, **given)], core_version=aibi.__version__)


class Odd(FileImporter):
    """Of a pack: what it reads holds, once ``on``, a string that no store can write."""

    on = False

    def import_source(self, source: Any, options: Any) -> Any:
        result = super().import_source(source, options)
        cells = TypedSource(("id", "code"), (("r0", "\ud800"),))
        return replace(result, sources=dict.fromkeys(result.sources, cells)) if self.on else result


def test_a_source_that_cannot_be_stored_is_refused_and_nothing_asked_beside(
    make_server: Any,
) -> None:
    """It has no digest that an answer could carry, so no question could be answered."""
    odd = Odd()
    server = make_server(registry=pack(importer=odd))
    file = File(server)
    first = {**file.write(code=AREAS), "pack": "own"}
    assert server.post("/operator/datasets/d/import", first).status_code == 200
    server.curate("d", set_("t.code", "datatype", "string"))
    body = {**file.write(code=ZIPS), "pack": "own"}
    assert codes(file.send(body)) == moved("t.code")
    odd.on = True
    answer = file.send(body)
    assert [code for code, _ in codes(answer)] == ["UNPARSEABLE_SOURCE"]
    assert answer.status_code == 422


# --- No more than the importer --------------------------------------------------------------------


@pytest.mark.parametrize("first", ["category", "few integers", "boolean", "date"])
def test_nothing_that_is_not_asked_for_shows_more(server: Server, file: File, first: str) -> None:
    asked, dataset = {}, "/operator/datasets/{}/{}".format
    sets = [confirm("t.code", "datatype"), set_("t.code", "datatype", "category")]
    for (name, cells), (how, edit) in itertools.product(CELLS.items(), enumerate(sets)):
        at = f"d{next(TURNS)}"
        body = file.write(code=CELLS[first])
        assert server.post(dataset(at, "import"), body).status_code == 200
        if how and first == "category":
            continue
        server.curate(at, edit)
        body = file.write(code=cells)
        answer = server.post(dataset(at, "reimport"), body)
        asked[name, how] = codes(answer) not in ([], [("NO_CHANGE", None)])
        if asked[name, how]:
            assert codes(answer) == moved("t.code"), answer.text
        elif how == 0 or kind(name) != kind(first):
            # Else the importer infers what it did when that was set, which is not judged again.
            assert not more(shown(server, at), plainly(server, body)), (first, name, how)
    # Not where the importer infers what it did.
    assert not asked[first, 0]
    assert any(asked.values())


def named(server: Server, dataset: str, cells: Cells) -> set[tuple[str, int | None, str]]:
    """The cells that the tools name which give no column's distribution, by the tool and floor."""
    found = set[tuple[str, int | None, str]]()
    for floor in (None, 3):
        catalog = Catalog(server.store, registry=None, floor=floor, workers=WORKERS)
        hits = catalog.search_catalog(SearchCatalog()).hits
        answers = {
            "describe_dataset": catalog.describe_dataset(DescribeDataset(dataset=dataset)),
            "search_catalog": next(each for each in hits if each.dataset == dataset),
            "curation_queue": catalog.curation_queue(QueueRequest(dataset=dataset)),
        }
        for tool, answer in answers.items():
            said = answer.model_dump_json()
            found |= {(tool, floor, cell) for cell in {*cells} if cell and cell in said}
    return found


@pytest.mark.parametrize("next_", ["string", "few integers", "date"])
def test_no_other_tool_names_more_cells(server: Server, file: File, next_: str) -> None:
    """After a category is kept, or given up where that is asked for."""
    file.import_(code=CELLS["category"])
    server.curate("d", confirm("t.code", "datatype"))
    body = file.write(code=CELLS[next_])
    if codes(file.send(body)):
        assert codes(file.send(body, "t.code")) == []
    answer = server.post("/operator/datasets/plain/import", body)
    assert answer.status_code == 200, answer.text
    # None names a cell at all, by the kept reading or by the importer's.
    assert named(server, "d", CELLS[next_]) == named(server, "plain", CELLS[next_]) == set()


@pytest.mark.parametrize("first", ["few integers", "date", "boolean", "category"])
def test_nor_where_a_pack_s_importer_declares_text(make_server: Any, first: str) -> None:
    """Of the same cells. Kept, the operator's reading is shown, and is asked for no more; given
    up, the importer's is."""
    importer = Declaring()
    server = make_server(registry=pack(importer=importer))
    file = File(server)
    body = {**file.write(code=CELLS[first]), "pack": "own"}
    for keeps in (True, False):
        dataset = f"/operator/datasets/p{keeps:d}"
        importer.said = None
        assert server.post(f"{dataset}/import", body).status_code == 200
        server.curate(f"p{keeps:d}", confirm("t.code", "datatype"))
        before = shown(server, f"p{keeps:d}")
        importer.said = "string"
        refused = server.post(f"{dataset}/reimport", body)
        assert codes(refused) == moved("t.code")
        [each] = refused.json()["refusals"]
        assert "and the importer infers [string] now" in words(each)
        given = keeping([each]) if keeps else {"gives_up": {"settings": {"t.code": ending(each)}}}
        given["expected"] = server.store.latest(f"p{keeps:d}").manifest
        assert codes(server.post(f"{dataset}/reimport", {**body, **given})) == []
        text_ = [{"kind": "none", "reason": "text"}] * 4
        assert bare(shown(server, f"p{keeps:d}")) == bare(before if keeps else text_)
        again = server.post(f"{dataset}/reimport", body)
        assert codes(again) == [("NO_CHANGE", None)]


def table(server: Server, file: File, **columns: Cells) -> Json:
    """A table of these columns, in this order, and no other."""
    at = server.imports / f"q{next(file.turns)}"
    at.mkdir()
    rows = [",".join(row) for row in zip(*columns.values(), strict=True)]
    (at / "t.csv").write_text("\n".join([",".join(columns), *rows, ""]))
    return {"source": {"path": str(at)}}


KEYS = [f"r{row}" for row in range(ROWS)]


@pytest.mark.parametrize("ssn", ["integer", "string"])
@pytest.mark.parametrize("how", ["confirmed", "set", "removed"])
def test_a_key_is_asked_for_where_the_importer_infers_another(
    server: Server, file: File, how: str, ssn: str
) -> None:
    """Whatever the columns of either are: a key names rows in every tool, by any type
    (``summary.members`` lists them)."""
    file.import_(code=AREAS)
    server.curate(
        "d",
        {
            "confirmed": confirm("t", "primary_key"),
            "set": set_("t", "primary_key", ["id", "code"]),
            "removed": {"op": "remove", "descriptor": "t", "pointer": "/fields/primary_key"},
        }[how],
    )
    body = table(server, file, ssn=CELLS[ssn], id=KEYS, code=AREAS)
    refused = file.send(body)
    assert codes(refused) == moved("t"), refused.text
    says = {
        "confirmed": " (set to [id], and ",
        "set": " (set to [id, code], and ",
        "removed": ", which was removed (",
    }[how]
    said = words(refused.json()["refusals"][0])
    assert f"[t/fields/primary_key]{says}the importer infers [ssn] now)" in said
    assert codes(file.send(body, "t")) == []
    assert shown(server, "d", "t.ssn") == plainly(server, body, "t.ssn")


def test_a_column_that_was_said_to_be_no_identifier_is_asked_for_when_it_becomes_one(
    make_server: Any,
) -> None:
    class Naming(Declaring):
        def import_source(self, source: Any, options: Any) -> Any:
            result = super().import_source(source, options)
            found = [
                type(each).model_validate(
                    {
                        **(made := each.model_dump(mode="json", exclude_unset=True)),
                        "fields": {**made["fields"], "identifier": self.said is not None},
                        "curation": {
                            **made["curation"],
                            "/fields/identifier": {
                                **made["curation"]["/label"],
                                "inferred": self.said is not None,
                            },
                        },
                    }
                )
                if each.id == "t.code"
                else each
                for each in FileImporter().import_source(source, options).descriptors
            ]
            return replace(result, descriptors=found)

    importer = Naming()
    server = make_server(registry=pack(importer=importer))
    file = File(server)
    body = {**file.write(code=AREAS), "pack": "own"}
    assert server.post("/operator/datasets/d/import", body).status_code == 200
    server.curate("d", confirm("t.code", "identifier"))
    importer.said = "category"
    body = {**file.write(code=AREAS[::-1]), "pack": "own"}
    refused = file.send(body)
    assert codes(refused) == moved("t.code")
    [each] = refused.json()["refusals"]
    assert ending(each) == ["/fields/identifier"]
    assert codes(file.send(body, "t.code")) == []
    assert field(server, "identifier") is True


@pytest.mark.parametrize("rows", [ROWS, 0])
@pytest.mark.parametrize("how", ["no key", "coverage"])
def test_a_table_is_no_unit_that_the_importer_makes_none(
    make_server: Any, how: str, rows: int
) -> None:
    """By a pack's importer that gives a table no key any more, or says that it only tells what
    was covered, where the operator confirmed its key or its role. A table without a row is asked
    about as well, before it has one."""

    class Saying(FileImporter):
        role = "entity"
        keyed = True

        def import_source(self, source: Any, options: Any) -> Any:
            result = super().import_source(source, options)
            found = []
            for each in result.descriptors:
                if each.id == "t":
                    made: Any = each.model_dump(mode="json", exclude_unset=True)
                    made["fields"]["role"] = self.role
                    said = {**made["curation"]["/label"], "inferred": self.role}
                    made["curation"]["/fields/role"] = said
                    if not self.keyed:
                        made["fields"].pop("primary_key", None)
                        made["curation"].pop("/fields/primary_key", None)
                    each = type(each).model_validate(made)
                found.append(each)
            return replace(result, descriptors=found)

    def counted() -> bool:
        """Whether a cohort of the table's rows is counted."""
        written = {"aibi": "1", "dataset": "d", "unit": "t", "cohorts": {"every": {"all": []}}}
        catalog = Catalog(server.store, registry=None, workers=WORKERS)
        try:
            found = count_cohort(catalog, CountCohort(document=written))
        except ToolRefused:
            return False
        return found.counts[0].count.population.n_true == ROWS

    importer = Saying()
    server = make_server(registry=pack(importer=importer))
    file = File(server)
    body = {**file.write(code=AREAS), "pack": "own"}
    assert server.post("/operator/datasets/d/import", body).status_code == 200
    name = "primary_key" if how == "no key" else "role"
    server.curate("d", confirm("t", name))
    importer.keyed, importer.role = how != "no key", "coverage" if how == "coverage" else "entity"
    body = {**table(server, file, id=KEYS[:rows], code=AREAS[::-1][:rows]), "pack": "own"}
    refused = file.send(body)
    assert codes(refused) == moved("t"), refused.text
    [each] = refused.json()["refusals"]
    assert ending(each) == [f"/fields/{name}"]
    assert counted()
    assert codes(file.send(body, "t")) == []
    assert not counted()


# --- What an answer names -------------------------------------------------------------------------

SWAPPED: dict[str, Cells] = {
    "as it was": marks("10115", "10117", "10119", "NA")[::-1],
    "words": [*marks("10115", "10117", "10119", "NA")[:-4], "x1", "x2", "x3", "x4"],
    "a token": [*marks("10115", "10117", "10119", "NA")[:-1], "N/A"],
    "both": [*marks("10115", "10117", "10119", "NA")[:-5], "N/A", "x1", "x2", "x3", "x4"],
}
OF_CODE = [
    confirm("t.code", "datatype"),
    set_("t.code", "missing_codes", {"NA": "UNKNOWN", "10119": "UNKNOWN"}),
]


def test_an_answer_gives_up_what_it_names(server: Server) -> None:
    """Every pair, the second file where the first was."""
    ends: dict[str, set[str]] = {}
    for asks, then in [*zip(SWAPPED, SWAPPED, strict=True), *itertools.permutations(SWAPPED, 2)]:
        at = f"/operator/datasets/s{next(TURNS)}"
        file = File(server)
        file.turns = TURNS
        body = file.write(code=marks("10115", "10117", "10119", "NA"))
        assert server.post(f"{at}/import", body).status_code == 200
        dataset = at.rpartition("/")[2]
        server.curate(dataset, *OF_CODE)
        body = file.write(code=SWAPPED[asks])
        refused = server.post(f"{at}/reimport", body)
        if refused.status_code == 200:
            ends[asks] = set()
            continue
        assert codes(refused) == moved("t.code")
        named = ending(refused.json()["refusals"][0])
        ends[asks] = {*named}
        if asks == then:
            continue
        cells = Path(file.write(code=SWAPPED[then])["source"]["path"], "t.csv").read_text()
        Path(body["source"]["path"], "t.csv").write_text(cells)
        given: Json = {
            "expected": server.store.latest(dataset).manifest,
            "gives_up": {"settings": {"t.code": named}},
        }
        answer = server.post(f"{at}/reimport", {**body, **given})
        left = ends[then] - {*named}
        if not ends[then]:  # Nothing is asked for: the answer is to nothing.
            assert codes(answer) == [("INVALID_VALUE", "/gives_up/settings/t.code")]
        elif left:
            assert codes(answer) == moved("t.code"), (asks, then)
            again = ending(answer.json()["refusals"][0])
            assert {*again} == ends[then], "the full list, and no less"
        else:
            happened = told(answer)
            gone = {"/fields/datatype", "/fields/missing_codes"} & ends[then]
            now = descriptors_of(server, dataset)["t.code"].curation
            assert {each for each in gone if now[each].status != "asserted"} == gone, happened
            for each in {"/fields/datatype", "/fields/missing_codes"} - gone:
                assert now[each].status == "asserted", (asks, then, each)
    assert ends == {
        "as it was": set(),
        "words": {"/fields/datatype"},
        "a token": {"/fields/missing_codes"},
        "both": {"/fields/datatype", "/fields/missing_codes"},
    }


def test_an_answer_keeps_what_it_names(server: Server, file: File) -> None:
    """An id of which one of two is kept is asked for again, with both to keep: what is named of an
    id is the whole answer for it."""
    file.import_(code=marks("10115", "10117", "10119", "NA"))
    server.curate("d", *OF_CODE)
    body = file.write(code=SWAPPED["both"])
    given = keeping(file.send(body).json()["refusals"])
    both = given["keeps"]["t.code"]
    assert both == ["/fields/datatype", "/fields/missing_codes"]
    given["expected"] = server.store.latest("d").manifest
    for one in both:
        refused = file.send(body, **{**given, "keeps": {"t.code": [one]}})
        assert codes(refused) == moved("t.code")
        [each] = refused.json()["refusals"]
        assert ending(each) == [at for at in both if at != one]
        assert keeping([each])["keeps"] == {"t.code": both}
    assert codes(file.send(body, **given)) == []


def test_the_same_of_a_table_s_and_a_relationship_s(server: Server, file: File) -> None:
    """``same`` beside ``gives_up.settings``: each answers for its own id alone."""
    file.import_(code=ZIPS, more=AREAS)
    server.curate("d", confirm("t.code", "datatype"), hide("t.more"))
    # Another header, which takes the id, and cells of the other that are no numbers.
    body = table(server, file, **{"id": KEYS, "code": ODD, "more!": AREAS})
    assert codes(file.send(body)) == moved("t.code", "t.more")
    given: Json = {"expected": server.store.latest("d").manifest, "same": ["t.more"]}
    assert codes(file.send(body, **given)) == moved("t.code")
    settings = {"gives_up": {"settings": {"t.code": ["/fields/datatype"]}}}
    assert codes(file.send(body, **settings, expected=given["expected"])) == moved("t.more")
    assert codes(file.send(body, **given, **settings)) == []
    assert field(server, "identifier", "t.more") is True


def test_the_cli_s_command_runs_as_it_is_printed(server: Server, file: File, run_cli: Cli) -> None:
    """Of two fields that end, and then of the file that ends another as well."""
    file.import_(code=marks("10115", "10117", "10119", "NA"))
    server.curate("d", *OF_CODE)
    body = file.write(code=SWAPPED["words"])
    path = body["source"]["path"]
    refused = run_cli("reimport", "d", path)
    assert "--gives-up-settings=t.code/fields/datatype" in command(refused.err)
    cells = Path(file.write(code=SWAPPED["both"])["source"]["path"], "t.csv").read_text()
    Path(path, "t.csv").write_text(cells)
    again = run_cli(*command(refused.err))
    assert again.code == 1
    printed = [each for each in command(again.err) if each.startswith("--gives-up-settings")]
    assert printed == [
        f"--gives-up-settings=t.code/fields/{each}" for each in ("datatype", "missing_codes")
    ]
    done = run_cli(*command(again.err))
    assert done.code == 0, done.err


# --- Two steps ------------------------------------------------------------------------------------


@pytest.mark.parametrize("comma", [",", ";"])
def test_an_encoding_that_was_set_is_kept_after_a_file_that_has_it(
    server: Server, file: File, comma: str
) -> None:
    """Though the file that has it differs in something else that nobody set, which follows it."""
    file.import_(code=marks("a", "b", "c"))
    source = descriptors(server)["t"].fields.source.model_dump(mode="json")
    source["parse"]["encoding"] = "cp1252"
    server.curate("d", {**set_("t", "source", source)})

    def send(encoding: str, cells: Cells) -> Any:
        body = file.write(code=cells)
        at = Path(body["source"]["path"], "t.csv")
        apart = comma if encoding == "cp1252" else ","
        at.write_bytes(at.read_text().replace(",", apart).encode(encoding))
        return file.send(body)

    for encoding, cells in (
        ("cp1252", marks("é", "b", "ü")),
        ("utf-8", marks("a", "b", "d")),
        ("cp1252", marks("é", "b", "ö")),
        ("ascii", marks("a", "b", "f")),
    ):
        assert codes(send(encoding, cells)) == []
        kept = descriptors(server)["t"].fields.source.parse.encoding
        assert kept == "cp1252", encoding


# --- What a check refuses -------------------------------------------------------------------------

COLUMNS = [f"c{at}" for at in range(12)]


class Checks:
    """A pack's validator that fails in the way named by ``mode``."""

    mode = "ok"
    calls = 0

    def validate_source(self, source: Any, result: Any) -> list[Refusal]:
        return []

    def validate_descriptors(self, release: Any) -> list[Refusal]:
        self.calls += 1
        if self.mode == "crashes":
            raise RuntimeError("x")
        for each in release.descriptors.values():
            status = each.curation.get("/fields/datatype")
            if self.mode == "ok" or status is None or status.status != "asserted":
                continue
            if self.mode == "crashes on what is set":
                raise RuntimeError("x")
            path = f"/{each.id}/fields/datatype" if self.mode == "one" else None
            return [Refusal(code="own.NO", path=path, message=[text("no")])]
        return []


@pytest.fixture
def builds(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    count, real = [0], Store.import_release

    def counted(self: Store, *given: Any, **named: Any) -> Any:
        count[0] += 1
        return real(self, *given, **named)

    monkeypatch.setattr(Store, "import_release", counted)
    return count


@pytest.fixture
def checked(make_server: Any) -> tuple[Any, File, Checks, Callable[..., Json]]:
    checks = Checks()
    server = make_server(registry=pack(importer=FileImporter(), validator=checks))
    file = File(server)

    def body(cells: Cells) -> Json:
        return {**file.write(**dict.fromkeys(COLUMNS, cells)), "pack": "own"}

    assert server.post("/operator/datasets/d/import", body(ZIPS)).status_code == 200
    each = [set_(f"t.{name}", "datatype", "string") for name in COLUMNS]
    server.curate("d", *each, set_("t", "withhold_under_k"))
    return server, file, checks, body


TYPE = "/fields/datatype"


def refusals_of(answer: Any) -> list[Json]:
    return answer.json()["refusals"]


@pytest.mark.parametrize("mode", ["one", "nothing named"])
def test_whatever_a_check_names_all_that_is_set_is_named_at_once(
    checked: Any, builds: list[int], mode: str
) -> None:
    """A check that names one thing at a time, and one that names none. All that is kept against the
    importer is named, but ``withhold_under_k``, which another answer gives up (D472); the release
    is built once, and once more where something is given up."""
    server, file, checks, body = checked
    checks.mode = mode
    given, named = body(ODD), sorted(f"t.{name}" for name in COLUMNS)
    builds[0] = 0
    assert codes(file.send(given)) == moved(*named), "it holds without what is moved"
    assert builds[0] == 1
    checks.mode = "ok"
    kept = keeping(refusals_of(file.send(given)))
    kept["expected"] = server.store.latest("d").manifest
    checks.mode, builds[0] = mode, 0
    refused = file.send(given, **kept)
    path = f"/descriptors/t.{COLUMNS[0]}{TYPE}" if mode == "one" else None
    assert codes(refused) == [OTHERS, ("own.NO", path)]
    assert builds[0] == 1
    assert others(refusals_of(refused)) == [(at, TYPE) for at in named]
    [enough, *rest] = named
    ups = {"gives_up": {"settings": {enough: [TYPE]}}}
    keeps = {**kept, "keeps": {at: [TYPE] for at in rest}}
    builds[0] = 0
    refused = file.send(given, **keeps, **ups)
    assert builds[0] == 1, "it was out of the first already, so there is no other to try"
    assert {*codes(refused)} >= {OTHERS, *moved(enough)}, "keeping it may be what is missing"
    assert others(refusals_of(refused)) == [(at, TYPE) for at in rest]
    assert codes(file.send(given, *named)) == []
    assert field(server, "withhold_under_k", "t") is True


def test_what_is_given_up_goes_first_of_a_pack_s_refusal_too(
    checked: Any, builds: list[int]
) -> None:
    """Nothing is moved, and what the request names is enough; or it is not, and is said to be."""
    server, file, checks, body = checked
    given = body([*ZIPS[1:], ZIPS[0]])
    checks.mode = "nothing named"
    refused = file.send(given)
    assert codes(refused) == [OTHERS, ("own.NO", None)]
    named = sorted(f"t.{name}" for name in COLUMNS)
    assert others(refusals_of(refused)) == [(at, TYPE) for at in named]
    latest = {"expected": server.store.latest("d").manifest}
    [one, *rest] = named
    builds[0] = 0
    refused = file.send(given, **latest, gives_up={"settings": {one: [TYPE]}})
    assert builds[0] == 2
    assert others(refusals_of(refused)) == [(at, TYPE) for at in rest]
    assert others(refusals_of(refused), TRIED) == [(one, TYPE)]
    builds[0] = 0
    every = {"settings": {at: [TYPE] for at in named}}
    assert codes(file.send(given, **latest, gives_up=every)) == []
    assert builds[0] == 2


def test_nothing_is_given_up_where_the_source_is_another(checked: Any) -> None:
    """Nothing of the answer is taken: what would be given up is named as what may be why."""
    server, file, checks, _ = checked
    [moves, *rest] = COLUMNS
    given = {**file.write(**dict.fromkeys(COLUMNS, ZIPS) | {moves: ODD}), "pack": "own"}
    kept = keeping(refusals_of(file.send(given)))
    assert kept["keeps"] == {f"t.{moves}": [TYPE]}
    checks.mode = "nothing named"
    named = {f"t.{name}": [TYPE] for name in rest}
    kept |= {"read": f"sha256:{'0' * 64}", "expected": server.store.latest("d").manifest}
    refused = file.send(given, **kept, gives_up={"settings": named})
    assert codes(refused) == [OTHERS, ("own.NO", None), *moved(f"t.{moves}")]
    assert {at for at, _ in others(refusals_of(refused))} == {*named}
    for each in refusals_of(refused):
        assert words(each).startswith(STALE) == (each["code"] != "own.NO")


def test_nor_a_floor_that_the_importer_gave_and_an_operator_confirmed(make_server: Any) -> None:
    """The one that ``withhold_under_k`` is kept over: the importer gives none any more (D451)."""

    class Withholding(FileImporter):
        withholds = True

        def import_source(self, source: Any, options: Any) -> Any:
            result = super().import_source(source, options)
            found = []
            for each in result.descriptors:
                if each.id == "t" and self.withholds:
                    made: Any = each.model_dump(mode="json", exclude_unset=True)
                    made["fields"]["withhold_under_k"] = True
                    said = {**made["curation"]["/label"], "inferred": True}
                    made["curation"]["/fields/withhold_under_k"] = said
                    each = type(each).model_validate(made)
                found.append(each)
            return replace(result, descriptors=found)

    importer, checks = Withholding(), Checks()
    server = make_server(registry=pack(importer=importer, validator=checks))
    file = File(server)
    body = {**file.write(code=ZIPS), "pack": "own"}
    assert server.post("/operator/datasets/d/import", body).status_code == 200
    server.curate("d", confirm("t", "withhold_under_k"), set_("t.code", "datatype", "string"))
    importer.withholds, checks.mode = False, "nothing named"
    body = {**file.write(code=ODD), "pack": "own"}
    assert codes(file.send(body)) == moved("t.code")
    assert codes(file.send(body, "t.code")) == []
    assert field(server, "withhold_under_k", "t") is True


def test_all_that_is_set_is_named_whether_or_not_the_importer_says_the_same(
    server: Server, file: File
) -> None:
    file.import_(code=ZIPS)
    server.curate("d", set_("t.code", "units", "d"), set_("t.code", "identifier", True))
    # A key without a value, by the operator's word: nothing is moved, and no check takes it.
    server.curate("d", set_("t.id", "missing_codes", {"r99": "UNKNOWN"}))
    server.curate("d", confirm("t", "primary_key"), set_("t.code", "concepts", []))
    refused = file.send(table(server, file, id=[*KEYS[:-1], "r99"], code=ZIPS))
    assert others(refusals_of(refused)) == [
        *(("t.id", "/fields/missing_codes"), ("t", "/fields/primary_key")),
        *(("t.code", "/fields/identifier"), ("t.code", "/fields/units")),
    ], "the key or the code; and first what the refusal is about"


@pytest.mark.parametrize("mode", ["crashes", "crashes on what is set"])
def test_a_check_that_crashes_may_do_so_for_what_is_set(
    checked: Any, builds: list[int], mode: str
) -> None:
    """The refusal is as it was, and what is set is named beside it: a crash can be of a value that
    the pack does not know."""
    _, file, checks, body = checked
    given = body(ZIPS[::-1])
    checks.mode = mode
    refused = file.send(given)
    assert codes(refused) == [OTHERS, ("PACK_FAILED", None)]
    named = sorted(f"t.{name}" for name in COLUMNS)
    assert others(refusals_of(refused)) == [(at, TYPE) for at in named]
    builds[0] = 0
    answer = file.send(given, *named)
    assert builds[0] == 1 + 2, "it is asked again first"
    if mode == "crashes":
        assert codes(answer) == [OTHERS, ("PACK_FAILED", None)]
        assert others(refusals_of(answer)) == []
        assert others(refusals_of(answer), TRIED) == [(at, TYPE) for at in named]
    else:
        assert codes(answer) == []


def test_of_another_source_nothing_is_kept_in_the_first_build(checked: Any) -> None:
    """So what was kept is asked for again, and is not named with what may be why."""
    server, file, checks, body = checked
    server.curate("d", set_("t.id", "missing_codes", {"r99": "UNKNOWN"}))
    server.curate("d", confirm("t", "primary_key"))
    path = file_of(given := body(ODD))
    kept = keeping(refusals_of(file.send(given)))
    path.write_text(path.read_text().replace(f"r{ROWS - 1},", "r99,"))
    checks.mode = "one"
    refused = file.send(given, **kept, expected=server.store.latest("d").manifest)
    named = sorted(f"t.{name}" for name in COLUMNS)
    asks = [each for each in codes(refused) if each[0] == "CURATION_MOVED"]
    assert asks == [OTHERS, *moved(*named)]
    assert others(refusals_of(refused)) == [
        *(("t.id", "/fields/missing_codes"), ("t", "/fields/primary_key")),
    ]
    assert (
        "No read was given, or it is of another source, so nothing of the answer was taken"
        in words(refusals_of(refused)[1])
    )


def test_a_limit_that_is_reached_is_refused_as_it_is(
    server: Server, file: File, monkeypatch: pytest.MonkeyPatch
) -> None:
    """And with it what is set, which can be what it takes too many steps for."""
    real = run.check_writes

    def reached(descriptors: Any, *given: Any, **named: Any) -> Any:
        if any(
            entry.status == "asserted" and at == of[0]
            for each in descriptors
            for at, entry in each.curation.items()
        ):
            limit: list[Segment] = [text("Too many steps")]
            return [Refusal(code=RefusalCode.LIMIT_EXCEEDED, path=None, message=limit)]
        return real(descriptors, *given, **named)

    of = ["/fields/role"]
    file.import_(code=ZIPS)
    server.curate("d", confirm("t.code", "datatype"), set_("t", "role", "event"))
    body = file.write(code=ODD)
    kept = keeping(file.send(body).json()["refusals"])
    kept["expected"] = server.store.latest("d").manifest
    monkeypatch.setattr(run, "check_writes", reached)
    limit = ("LIMIT_EXCEEDED", None)
    assert codes(file.send(body)) == [OTHERS, limit, *moved("t.code")]
    of[0] = "/fields/datatype"
    refused = file.send(body, **kept)
    assert codes(refused) == [OTHERS, limit]
    assert others(refusals_of(refused)) == [("t.code", "/fields/datatype"), ("t", "/fields/role")]


def test_the_server_running_out_of_memory_is_refused_as_it_was(
    server: Server, file: File, monkeypatch: pytest.MonkeyPatch
) -> None:
    """While it builds again, without what does not hold (D225)."""
    turns, real = itertools.count(1), Store.import_release

    def second(self: Store, *given: Any, **named: Any) -> Any:
        if next(turns) == 2:
            raise MemoryError
        return real(self, *given, **named)

    file.import_(code=TEXT)
    server.curate("d", set_("t", "primary_key", ["code"]))
    monkeypatch.setattr(Store, "import_release", second)
    body = file.write(code=[*TEXT[:-1], "u0"])
    named = {"settings": {"t": ["/fields/primary_key"]}}
    refused = file.send(body, expected=server.store.latest("d").manifest, gives_up=named)
    assert [code for code, _ in codes(refused)] == ["LIMIT_EXCEEDED"]
    assert "import_bytes" in refused.text


def test_a_new_token_of_the_same_file_is_asked_for_before_nothing_changed(
    make_server: Any,
) -> None:
    """By a pack that reads one more token as no value than it did, of a column whose tokens the
    operator set: with them kept, the re-import would give the release again."""

    class Coding(FileImporter):
        tokens: tuple[str, ...] = ("NA",)

        def import_source(self, source: Any, options: Any) -> Any:
            result = super().import_source(source, options)
            found = []
            for each in result.descriptors:
                if each.id == "t.code":
                    made: Any = each.model_dump(mode="json", exclude_unset=True)
                    codes = dict.fromkeys(self.tokens, "UNKNOWN")
                    made["fields"]["missing_codes"] = codes
                    said = {**made["curation"]["/label"], "inferred": codes}
                    made["curation"]["/fields/missing_codes"] = said
                    each = type(each).model_validate(made)
                found.append(each)
            return replace(result, descriptors=found)

    importer = Coding()
    server = make_server(registry=pack(importer=importer))
    file = File(server)
    body = {**file.write(code=marks("sec0", "NA", "gone")), "pack": "own"}
    assert server.post("/operator/datasets/d/import", body).status_code == 200
    server.curate("d", confirm("t.code", "missing_codes"))
    assert codes(file.send(body)) == [("NO_CHANGE", None)]
    importer.tokens = ("NA", "gone")
    assert codes(file.send(body)) == moved("t.code")
    assert codes(file.send(body, "t.code")) == []


def test_a_keep_is_of_the_version_of_the_pack_that_asked(make_server: Any) -> None:
    """The same file, read by another: what it infers there wasn't in view."""
    importer = Declaring()
    server = make_server(registry=pack(importer=importer))
    file = File(server)
    body = {**file.write(code=AREAS), "pack": "own"}
    assert server.post("/operator/datasets/d/import", body).status_code == 200
    server.curate("d", confirm("t.code", "datatype"))
    importer.said = "string"
    given = keeping(file.send(body).json()["refusals"])
    given["expected"] = server.store.latest("d").manifest
    importer.by = "importer:own@2.0.0"
    refused = file.send(body, **given)
    assert codes(refused) == moved("t.code")
    [each] = refused.json()["refusals"]
    assert (
        "No read was given, or it is of another source, so nothing of the answer was taken"
        in words(each)
    )
    assert codes(file.keep(body)) == []


@pytest.mark.parametrize("now", ["withdrawn", "of another value"])
def test_a_declared_assumption_that_the_pack_changes_is_asked_for(
    make_server: Any, now: str
) -> None:
    """And no release says ``NO_CHANGE`` over it: the blank cells of a file that nobody touched are
    read otherwise by the pack's next version (round 3's first major)."""

    class Assuming(FileImporter):
        assumed: Json | None = {"value": "sec0", "tokens": ["none"]}  # noqa: RUF012

        def import_source(self, source: Any, options: Any) -> Any:
            result = super().import_source(source, options)
            found = []
            for each in result.descriptors:
                if each.id == "t.code" and self.assumed is not None:
                    made: Any = each.model_dump(mode="json", exclude_unset=True)
                    made["fields"]["assumed"] = self.assumed
                    said = {**made["curation"]["/label"], "inferred": self.assumed}
                    made["curation"]["/fields/assumed"] = said
                    each = type(each).model_validate(made)
                found.append(each)
            return replace(result, descriptors=found)

    importer = Assuming()
    server = make_server(registry=pack(importer=importer))
    file = File(server)
    body = {**file.write(code=marks("sec0", "sec1", "none")), "pack": "own"}
    assert server.post("/operator/datasets/d/import", body).status_code == 200
    server.curate("d", confirm("t.code", "assumed"))
    was = importer.assumed
    importer.assumed = None if now == "withdrawn" else {"value": "sec1", "tokens": ["none"]}
    refused = file.send(body)
    assert codes(refused) == moved("t.code")
    assert ending(refused.json()["refusals"][0]) == ["/fields/assumed"]
    for cell in ("sec0", "sec1"):
        assert cell not in refused.text
    assert codes(file.keep(body)) == []
    assert field(server, "assumed").model_dump(mode="json") == was
    assert codes(file.send(body)) == [("NO_CHANGE", None)]


@pytest.mark.parametrize("hides", ["identifier", "a key"])
def test_a_token_that_a_column_which_names_rows_lacks_is_asked_for(
    server: Server, file: File, hides: str
) -> None:
    """Where none of its values is listed, more rows have one than the importer counts."""
    cells = [*TEXT[:-1], "NA"]
    file.import_(code=cells)
    edit = hide("t.code") if hides == "identifier" else set_("t", "role", "event")
    server.curate("d", confirm("t.code", "missing_codes"), edit)
    body = file.write(code=[*TEXT[:-2], "N/A", "NA"])
    assert codes(file.send(body)) == moved("t.code")
    assert codes(file.send(body, "t.code")) == []
    assert {*field(server, "missing_codes")} == {"NA", "N/A"}


def test_nothing_else_is_asked_for_what_an_unmoved_setting_costs(
    server: Server, file: File
) -> None:
    """The operator's own code, over a file that has it in the key: the importer's key does not hold
    with it, and the column of another setting has no part in that (round 3's third major)."""
    file.import_(zip=ZIPS)
    server.curate(
        "d",
        set_("t.id", "missing_codes", {"r99": "UNKNOWN"}),
        confirm("t.zip", "datatype"),
    )
    body = table(server, file, id=[*KEYS[:-1], "r99"], zip=AREAS)
    [each] = file.send(body).json()["refusals"]
    assert each["path"] == "/descriptors/t.zip"
    assert "[t.zip/fields/datatype] (set to [integer]" in words(each)
    assert "t.id" not in words(each)


# --- Withdrawn in between --------------------------------------------------------------------


def test_a_release_that_was_withdrawn_in_between(server: Server, file: File) -> None:
    """The release that is replaced is the latest that is published, with what is set in it."""
    file.import_(code=ZIPS)
    server.curate("d", confirm("t.code", "datatype"))
    assert codes(file.send(file.write(code=ZIPS[::-1]))) == []
    refused = file.send(body := file.write(code=ODD))
    assert codes(refused) == moved("t.code")
    asked = server.store.latest("d").manifest
    answer = server.post("/operator/datasets/d/withdraw", {"release": 3})
    assert answer.status_code == 200, answer.text
    assert codes(file.send(body, "t.code", expected=asked)) == [("CONFLICT", None)]
    assert codes(file.send(body)) == moved("t.code")
    assert codes(file.send(body, "t.code")) == []
