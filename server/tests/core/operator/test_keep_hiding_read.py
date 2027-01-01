"""What a keep is bound to (SPEC D482): ``read`` is of all that a question is made of, not of the
rows alone. A database says things that are in no row, a declared key or a reference, and so does a
pack's importer that reads what no release records.

The domain is every source of ``ROWS`` by ``DECLARED``, and every one of ``SAYS`` of a pack, over
the same settings; the oracle is the refusals themselves. Two requests whose questions differ never
have the same ``read``; and the same source, written and read again, has the same.

Mutants: what an importer infers, its status, its version or an id left out of the digest; a time or
a path in it."""

import itertools
import json
import sqlite3
from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from typing import Any

import pytest
from tests.core.importers.asking import keeping
from tests.core.operator.test_curation_moved import codes, descriptors, moved, set_, words
from tests.core.operator.test_keep_hiding_shown import pack
from tests.core.operator.test_keep_hiding_ways import AREAS, File

from aibi.core.importers import run
from aibi.core.importers.errors import refused
from aibi.core.importers.files import FileImporter
from aibi.core.schema.refusals import RefusalCode

Json = dict[str, Any]
Server = Any
BODY = {"source": {"connection": "db"}}
FILE = "x.sqlite"
N = range(30)
# Each in the order of every key that may be declared, by which a snapshot is read.
ROWS: dict[str, Callable[[int], tuple[Any, ...]]] = {
    "as it was": lambda row: (row, 100 + row, 200 + row, 5000 + row),
    "a key that repeats": lambda row: (min(row, 28), 100 + row, 200 + row, 5000 + row),
    "two that repeat": lambda row: (min(row, 28), 100 + min(row, 27), 200 + row, 5000 + row),
    "text": lambda row: (row, f"b{row}", 200 + row, 5000 + row),
}
COLUMNS = ("a INTEGER", "b", "c INTEGER", "z INTEGER")
DECLARED: dict[str, tuple[tuple[str, ...], str]] = {
    "nothing": (COLUMNS, "a INTEGER"),
    "a key": (("a INTEGER PRIMARY KEY", *COLUMNS[1:]), "a INTEGER"),
    "another key": ((*COLUMNS[:3], "z INTEGER PRIMARY KEY"), "a INTEGER"),
    "a key of two": ((*COLUMNS, "PRIMARY KEY (b, z)"), "a INTEGER"),
    "a reference": ((*COLUMNS[:3], "z INTEGER UNIQUE"), "a INTEGER REFERENCES p (z)"),
    "a type": (("a INTEGER", "b TEXT", *COLUMNS[2:]), "a INTEGER"),
}


def write(server: Server, rows: str, declared: str) -> bool:
    """The database; whether it takes the rows."""
    path = server.imports / FILE
    path.unlink(missing_ok=True)
    columns, refers = DECLARED[declared]
    made = sqlite3.connect(path)
    try:
        made.execute(f"CREATE TABLE p ({', '.join(columns)})")
        made.execute(f"CREATE TABLE q (k TEXT PRIMARY KEY, {refers})")
        made.executemany("INSERT INTO p VALUES (?, ?, ?, ?)", map(ROWS[rows], N))
        made.executemany("INSERT INTO q VALUES (?, ?)", ((f"k{row}", 5000 + row % 9) for row in N))
        made.commit()
    except sqlite3.IntegrityError:
        return False
    finally:
        made.close()
    return True


@pytest.fixture
def server(make_server: Any) -> Server:
    return make_server(databases={"db": {"kind": "sqlite", "path": f"imports/{FILE}"}})


def asks(answer: Any) -> tuple[str | None, str]:
    """The ``read`` of an answer, if any, and its questions without it."""
    refusals = answer.json()["refusals"]
    read = keeping(refusals).get("read")
    return read, json.dumps(refusals).replace(read or "-", "")


def held_to_its_questions(asked: Sequence[tuple[str, str, str]]) -> None:
    """Of each request: its source, which two may have, its ``read`` and its questions."""
    for (one, read, says), (other, again, said) in itertools.combinations(asked, 2):
        assert one != other or (read, says) == (again, said), one
        assert read != again or says == said, (one, other)


def unpublished(monkeypatch: pytest.MonkeyPatch) -> None:
    """So that each source is read over the same release."""

    def publish(*_: Any) -> str:
        raise refused(RefusalCode.NO_CHANGE, "It would be published")

    monkeypatch.setattr(run, "_publish", publish)


def test_of_a_database_two_questions_never_have_one_read(
    server: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(server, "as it was", "nothing")
    assert server.post("/operator/datasets/d/import", BODY).status_code == 200
    server.curate(
        "d",
        set_("p", "primary_key", ["c"]),
        set_("p.b", "datatype", "category"),
        set_("p.z", "identifier", True),
        set_("q.a", "identifier", True),
    )
    unpublished(monkeypatch)
    asked: list[tuple[str, str, str]] = []
    rows_of: dict[str, set[str]] = {}
    for (rows, declared), _ in itertools.product(itertools.product(ROWS, DECLARED), range(2)):
        if write(server, rows, declared):
            read, says = asks(server.post("/operator/datasets/d/reimport", BODY))
            if read is not None:
                asked.append((f"{rows}, {declared}", read, says))
                rows_of.setdefault(rows, set()).add(says)
    held_to_its_questions(asked)
    assert max(map(len, rows_of.values())) > 2, "by what is declared alone"


class Says(FileImporter):
    """A pack's, which says of a column what stands in no file that a release records."""

    says: tuple[str, Any, str] | None = None

    def import_source(self, source: Any, options: Any) -> Any:
        result = super().import_source(source, options)
        return replace(result, descriptors=[*self.found(result.descriptors)])

    def found(self, descriptors_: Sequence[Any]) -> Iterator[Any]:
        for each in descriptors_:
            if each.id == "t.code" and self.says is not None:
                name, value, status = self.says
                made: Any = each.model_dump(mode="json", exclude_unset=True)
                made["fields"][name] = value
                entry = {**made["curation"]["/label"], "inferred": value, "status": status}
                made["curation"][f"/fields/{name}"] = entry
                each = type(each).model_validate(made)
            yield each


SAYS: list[tuple[str, Any, str] | None] = [
    None,
    *(
        (name, value, status)
        for name, values in {
            "datatype": ("string",),
            "identifier": (False,),
            "missing_codes": ({"sec8": "UNKNOWN"}, {"sec9": "UNKNOWN"}),
            "permissible_values": tuple(
                {"values": [{"value": f"sec{at}"} for at in range(count)]} for count in (4, 5)
            ),
        }.items()
        for value in values
        for status in ("imported", "proposed")
    ),
]


def test_of_a_pack_two_questions_never_have_one_read(
    make_server: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One file throughout: also what differs in its status alone has a ``read`` of its own."""
    importer = Says()
    server = make_server(registry=pack(importer=importer))
    body = {**File(server).write(code=AREAS), "pack": "own"}
    assert server.post("/operator/datasets/d/import", body).status_code == 200
    server.curate(
        "d",
        {"op": "confirm", "descriptor": "t.code"},
        set_("t.code", "identifier", True),
        set_("t.code", "missing_codes", {"zz": "UNKNOWN"}),
        set_("t.code", "permissible_values", {"values": [{"value": f"sec{n}"} for n in range(3)]}),
    )
    unpublished(monkeypatch)
    asked: list[tuple[str, str, str]] = []
    for says, _ in itertools.product(SAYS, range(2)):
        importer.says = says
        read, questions = asks(server.post("/operator/datasets/d/reimport", body))
        if read is not None:
            asked.append((str(says), read, questions))
    held_to_its_questions(asked)
    assert len({read for _, read, _ in asked}) == len({says for says, _, _ in asked}) == 12
    assert len({questions for _, _, questions in asked}) > 2


def test_a_key_that_is_declared_after_the_question_is_asked_about(server: Server) -> None:
    """The rows are the same, and what was kept was kept over another reading."""
    write(server, "as it was", "nothing")
    assert server.post("/operator/datasets/d/import", BODY).status_code == 200
    server.curate("d", set_("p", "primary_key", ["c"]))
    write(server, "a key that repeats", "nothing")
    asked = server.post("/operator/datasets/d/reimport", BODY)
    assert codes(asked) == moved("p")
    assert "the importer infers [b] now" in words(asked.json()["refusals"][0])
    given = {**keeping(asked.json()["refusals"]), "expected": server.store.latest("d").manifest}
    write(server, "a key that repeats", "another key")
    again = server.post("/operator/datasets/d/reimport", {**BODY, **given})
    assert codes(again) == moved("p")
    said = words(again.json()["refusals"][0])
    assert "The source is not the one that was asked about, so nothing was kept" in said
    assert "the importer infers [z] now" in said
    given |= keeping(again.json()["refusals"])
    assert codes(server.post("/operator/datasets/d/reimport", {**BODY, **given})) == []
    assert descriptors(server)["p"].curation["/fields/primary_key"].inferred == ["z"]
