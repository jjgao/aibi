"""What a release was refused for (SPEC D482): what a refusal names is known to be at fault, and
what is set on what it is about only may be. A database declares keys and relationships, which
arrive as ``imported``: a check refuses them rather than drop them, at descriptors on which nothing
is set.

``test_any_answer_that_is_enough_publishes`` runs every set of settings against every change, and
has its oracle from the runs: a set of settings holds where a dataset that has it and nothing else
is re-imported and nothing is asked.

Mutants: what the request gives up tried after something was blamed, or of a pack's refusal not; an
id's ``all`` taken for all that is set on it; what may be at fault said not to hold, or in the CLI's
command; what is beside the descriptor left out, or everything asked for at once; what was refused
once that ended said to be known."""

import itertools
import sqlite3
from argparse import Namespace
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from typing import Any

import pytest
from tests.core.importers.asking import ANY_OF, answers, keeping
from tests.core.operator.harness import Cli
from tests.core.operator.test_curation_moved import codes, descriptors, moved, served, set_, words
from tests.core.operator.test_keep_hiding_shown import pack
from tests.core.operator.test_keep_hiding_ways import AREAS, ZIPS, File

from aibi.core.importers import run
from aibi.core.importers.errors import refused
from aibi.core.importers.files import FileImporter
from aibi.core.operator.cli import _answering  # pyright: ignore[reportPrivateUsage]
from aibi.core.schema.output import data, text
from aibi.core.schema.refusals import Refusal, RefusalCode

Json = dict[str, Any]
Server = Any
ROWS = 36
BODY = {"source": {"connection": "db"}}
FILE = "clinic.sqlite"
OLD = """CREATE TABLE grades (id INTEGER PRIMARY KEY);
CREATE TABLE notes (nid TEXT PRIMARY KEY, person INTEGER, grade INTEGER);"""
NEW = OLD.replace("person INTEGER", "person INTEGER REFERENCES people (id)").replace(
    "grade INTEGER", "grade INTEGER REFERENCES grades (id)"
)


def write(server: Server, notes: str) -> None:
    """The database: ``people``, and ``notes`` and their ``grades`` where they are given."""
    path = server.imports / FILE
    path.unlink(missing_ok=True)
    with sqlite3.connect(path) as made:
        made.executescript("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT, hiv TEXT);")
        made.executescript(notes)
        for row in range(ROWS):
            person = (100 + row, f"Anna{row % 3}", ("reactive", "clear")[row % 2])
            made.execute("INSERT INTO people VALUES (?, ?, ?)", person)
            if notes:
                made.execute("INSERT INTO grades VALUES (?)", (500 + row,))
                note = (f"n{row}", 100 + row % 9, 500 + row % 4)
                made.execute("INSERT INTO notes VALUES (?, ?, ?)", note)
    made.close()


@pytest.fixture
def server(make_server: Any) -> Server:
    return make_server(databases={"db": {"kind": "sqlite", "path": f"imports/{FILE}"}})


def reimport(server: Server, dataset: str, **given: Any) -> Any:
    return server.post(f"/operator/datasets/{dataset}/reimport", {**BODY, **given})


def gives(server: Server, dataset: str, ends: Mapping[str, Sequence[str]]) -> Json:
    settings = {at: [*fields] for at, fields in ends.items()}
    return {"gives_up": {"settings": settings}, "expected": server.store.latest(dataset).manifest}


def test_a_new_table_that_names_a_key_of_another_type(server: Server, run_cli: Cli) -> None:
    """The question is of the key's type alone; and the command gives up nothing by itself."""
    write(server, "")
    assert server.post("/operator/datasets/d/import", BODY).status_code == 200
    server.curate(
        "d", set_("people.id", "datatype", "string"), hide_("people.name"), hide_("people.hiv")
    )
    write(server, NEW)
    answer = reimport(server, "d")
    assert codes(answer) == moved("people.id")
    [asked] = answer.json()["refusals"]
    assert answers(asked) == {ANY_OF: ["/fields/datatype"]}
    assert "may be why, or not" in words(asked)
    assert "does not hold" not in words(asked)
    printed = run_cli("reimport", "--connection", "d", "db").err
    [head, command, *_, choice] = printed.splitlines()[-4:]
    assert head == "With one of what is listed below added:"
    assert "gives-up" not in command
    assert choice == "    --gives-up-settings=people.id/fields/datatype"
    given = gives(server, "d", {"people.id": ["/fields/datatype"]})
    assert codes(reimport(server, "d", **given)) == []
    assert [descriptors(server)[f"people.{at}"].fields.identifier for at in ("name", "hiv")] == [
        True,
        True,
    ]
    assert not [mark for mark in ("Anna0", "reactive") if mark in served(server)]


def test_a_relationship_that_a_refusal_names_and_the_database_declares_too(
    server: Server, run_cli: Cli
) -> None:
    """The operator confirmed it: without that word it is refused as well, so it is no cause."""

    def declared(kind: str, prefix: str) -> None:
        path = server.imports / FILE
        path.unlink(missing_ok=True)
        with sqlite3.connect(path) as made:
            made.executescript(
                f"CREATE TABLE people (id {kind} PRIMARY KEY);"
                f"CREATE TABLE notes (person {kind} REFERENCES people (id));"
            )
            for row in range(ROWS):
                made.execute("INSERT INTO people VALUES (?)", (f"{prefix}{row}",))
                made.execute("INSERT INTO notes VALUES (?)", (f"{prefix}{row % 9}",))
        made.close()

    declared("TEXT", "p")
    assert server.post("/operator/datasets/d/import", BODY).status_code == 200
    for each in ("rel:notes.person", "people.id"):
        server.curate("d", {"op": "confirm", "descriptor": each})
    declared("INTEGER", "1")
    asked = reimport(server, "d")
    assert codes(asked) == moved("people.id")
    kept = {**keeping(asked.json()["refusals"]), "expected": server.store.latest("d").manifest}
    refused_ = reimport(server, "d", **kept)
    assert codes(refused_) == moved("people.id")
    [each] = refused_.json()["refusals"]
    assert [*answers(each)] == ["keeps", "read", ANY_OF], "it may be kept, if it is not at fault"
    said = ["--connection", f"--expected={kept['expected']}", f"--read={kept['read']}"]
    printed = run_cli("reimport", *said, "--keeps=people.id/fields/datatype", "d", "db").err
    [first, second] = [each for each in printed.splitlines() if each.startswith("    aibi")]
    assert "--keeps=people.id/fields/datatype" in first
    assert "--keeps" not in second
    assert not [each for each in (first, second) if "--gives-up-settings" in each]
    choice = "    --gives-up-settings=people.id/fields/datatype (in place of its --keeps)"
    assert printed.splitlines()[-1] == choice
    given = gives(server, "d", {"people.id": ["/fields/datatype"]})
    assert codes(reimport(server, "d", **given)) == []
    entry = descriptors(server)["rel:notes.person"].curation["/fields/parent_columns"]
    assert entry.status == "asserted"


def test_the_cli_names_all_of_an_id_by_the_id_alone() -> None:
    asked = Refusal(
        code=RefusalCode.CURATION_MOVED,
        path="/descriptors/cov:notes.person",
        message=[data("sha256:x")],
        alternatives=[text(ANY_OF), data("all")],
    )
    given = {"command": "reimport", "dataset": "d", "source": "db", "connection": True}
    names = ("upload", "pack", "gives_up", "gives_up_disclosure", "same", "keeps", "read")
    args = Namespace(**dict.fromkeys((*names, "gives_up_settings")), **given)
    assert _answering(args, [asked])[-1] == "    --gives-up-settings=cov:notes.person"


def hide_(column: str) -> Json:
    return set_(column, "identifier")


SETTINGS: dict[tuple[str, str], Json] = {
    ("people.id", "/fields/datatype"): set_("people.id", "datatype", "string"),
    ("notes.person", "/fields/datatype"): set_("notes.person", "datatype", "string"),
    ("notes.grade", "/fields/datatype"): set_("notes.grade", "datatype", "string"),
}
"""By its place: either of the first two is at fault, and both together are not; the third is by
itself."""
Places = frozenset[tuple[str, str]]


def subsets(of: Places) -> Iterator[Places]:
    some = sorted(of)
    for size in range(len(some) + 1):
        yield from map(frozenset, itertools.combinations(some, size))


def test_any_answer_that_is_enough_publishes(
    server: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whatever was asked; what is not named stays as it was set; and no question says that
    something does not hold which does."""
    published: list[dict[str, Any]] = []

    def publish(store: Any, dataset: str, built: Any, *_: Any) -> str:
        published.append({each.id: each for each in built.descriptors})
        raise refused(RefusalCode.NO_CHANGE, "It would be published")

    write(server, OLD)
    datasets: dict[Places, str] = {}
    for index, held in enumerate(subsets(frozenset(SETTINGS))):
        datasets[held] = dataset = f"d{index}"
        assert server.post(f"/operator/datasets/{dataset}/import", BODY).status_code == 200
        server.curate(dataset, hide_("people.name"), *(SETTINGS[each] for each in sorted(held)))
    write(server, NEW)
    monkeypatch.setattr(run, "_publish", publish)

    def holds(held: Places, ends: Places = frozenset()) -> tuple[dict[str, Any] | None, Any]:
        given: dict[str, list[str]] = {}
        for identifier, pointer in sorted(ends):
            given.setdefault(identifier, []).append(pointer)
        said = gives(server, datasets[held], given) if ends else {}
        published.clear()
        answer = reimport(server, datasets[held], **said)
        return (published[0] if published else None), answer

    enough = {held for held in datasets if holds(held)[0] is not None}
    assert frozenset() in enough
    refused_ = datasets.keys() - enough
    assert len(refused_) == 6
    for held in sorted(refused_, key=sorted):
        for ends in subsets(held):
            release, answer = holds(held, ends)
            stays = held - ends
            case = (sorted(held), sorted(ends))
            assert (release is not None) == (stays in enough), case
            if release is not None:
                for identifier, pointer in {*stays, ("people.name", "/fields/identifier")}:
                    entry = release[identifier].curation[pointer]
                    assert entry.status == "asserted", case
                continue
            asks = answer.json()["refusals"]
            named: dict[bool, set[tuple[str, str]]] = {True: set(), False: set()}
            for each in asks:
                assert each["code"] == "CURATION_MOVED", case
                says = answers(each)
                assert "keeps" not in says, case
                identifier = each["path"].removeprefix("/descriptors/")
                for sure, member in ((True, "gives_up.settings"), (False, ANY_OF)):
                    named[sure] |= {(identifier, at) for at in says.get(member, ())}
                known = {at for at in named[True] if at[0] == identifier} - ends
                assert ("does not hold" in words(each)) == bool(known), case
            for each in named[True] - ends:
                assert frozenset([each]) not in enough, (case, each)
            assert any(
                {*more} & (named[True] | named[False]) and stays - more in enough
                for more in subsets(stays)
            ), case


class Units(FileImporter):
    """An importer that comes to declare units, which a column of text has none of."""

    on = False

    def import_source(self, source: Any, options: Any) -> Any:
        result = super().import_source(source, options)
        found = []
        for each in result.descriptors:
            if each.id == "t.code" and self.on:
                made: Any = each.model_dump(mode="json", exclude_unset=True)
                made["fields"]["units"] = "kg"
                said = {**made["curation"]["/label"], "inferred": "kg"}
                made["curation"]["/fields/units"] = said
                each = type(each).model_validate(made)
            found.append(each)
        return replace(result, descriptors=found)


def test_of_two_settings_on_one_column_each_is_tried_alone(make_server: Any) -> None:
    importer = Units()
    server = make_server(registry=pack(importer=importer))
    file = File(server)
    body = {**file.write(code=ZIPS, email=AREAS), "pack": "own"}
    assert server.post("/operator/datasets/d/import", body).status_code == 200
    server.curate("d", set_("t.code", "datatype", "string"), hide_("t.code"), hide_("t.email"))
    importer.on = True
    answer = server.post("/operator/datasets/d/reimport", body)
    assert codes(answer) == moved("t.code")
    [asked] = answer.json()["refusals"]
    assert answers(asked) == {ANY_OF: ["/fields/datatype", "/fields/identifier"]}
    tried = {
        name: server.post(
            "/operator/datasets/d/reimport",
            {**body, **gives(server, "d", {"t.code": [f"/fields/{name}"]})},
        )
        for name in ("identifier", "datatype")
    }
    assert codes(tried["identifier"]) == moved("t.code")
    [asked] = tried["identifier"].json()["refusals"]
    assert answers(asked) == {
        "gives_up.settings": ["/fields/identifier"],
        ANY_OF: ["/fields/datatype"],
    }
    assert "does not hold" not in words(asked), "it was given up, which is not said to be a cause"
    assert "What else is set on it is kept" not in words(asked)
    assert codes(tried["datatype"]) == []
    assert descriptors(server)["t.code"].fields.identifier is True
    assert "sec1" not in served(server)
