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
from pathlib import Path
from typing import Any

import pytest
from tests.core.importers.asking import keeping
from tests.core.operator.test_curation_moved import codes, descriptors, moved, set_, words
from tests.core.operator.test_keep_hiding_enough import Covering
from tests.core.operator.test_keep_hiding_shown import pack
from tests.core.operator.test_keep_hiding_ways import AREAS, File

from aibi.core.importers import run
from aibi.core.importers.errors import refused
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


class Says(Covering):
    """A pack's, which says what stands in no file that a release records: of a field, its value
    and its status; and which columns it reads."""

    says: tuple[str, str, Any, str] | None = None
    turned = False
    odd = False

    def import_source(self, source: Any, options: Any) -> Any:
        result = super().import_source(source, options)
        layouts = {
            at: replace(
                each, columns=tuple(zip(ids, names[:: -1 if self.turned else 1], strict=True))
            )
            for at, each in result.layouts.items()
            for ids, names in [[*zip(*each.columns, strict=True)]]
        }
        if self.odd:
            layouts = {
                at: replace(each, columns=tuple((one, "\ud800") for one, _ in each.columns))
                for at, each in layouts.items()
            }
        return replace(result, layouts=layouts, descriptors=[*self.found(result.descriptors)])

    def found(self, descriptors_: Sequence[Any]) -> Iterator[Any]:
        for each in descriptors_:
            if each.kind == "dataset":
                by = each.curation["/label"].model_copy(update={"inferred": ["own"]})
                fields = each.fields.model_copy(update={"packs": ["own"]})
                curation = {**each.curation, "/fields/packs": by}
                each = each.model_copy(update={"fields": fields, "curation": curation})
            if self.says is not None and each.id == self.says[0]:
                _, pointer, value, status = self.says
                made: Any = each.model_dump(mode="json", exclude_unset=True)
                [*within, name] = pointer.split("/")[1:]
                at = made
                for one in within:
                    at = at.setdefault(one, {})
                at[name] = value
                entry = {**made["curation"]["/label"], "inferred": value, "status": status}
                made["curation"][pointer] = entry
                each = type(each).model_validate(made)
            yield each


LINKED = {"parent_columns": {"up": "id"}}
SAYS: list[tuple[str, str, Any, str] | None] = [
    None,
    *(
        (at, pointer, value, status)
        for (at, pointer), values in {
            ("t.code", "/fields/datatype"): ("string",),
            ("t.code", "/fields/identifier"): (False,),
            ("t.code", "/fields/missing_codes"): ({"sec8": "UNKNOWN"}, {"sec9": "UNKNOWN"}),
            ("t.code", "/fields/permissible_values"): tuple(
                {"values": [{"value": f"sec{at}"} for at in range(count)]} for count in (4, 5)
            ),
            ("t.code", "/extensions/own/shelf"): ("low", "high"),
            ("t", "/fields/role"): ("event", "link"),
            ("cov:u.up", "/fields/parents"): tuple(
                {"table": table, **LINKED} for table in ("u", "w")
            ),
        }.items()
        for value in values
        for status in ("imported", "proposed")
    ),
]


def test_of_a_pack_two_questions_never_have_one_read(
    make_server: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same files throughout: also what differs in its status alone, or in what no question
    shows, has a ``read`` of its own. Of a column, an extension, a table and a coverage."""
    importer = Says()
    shelf = {"column": {"type": "object"}}
    server = make_server(registry=pack(importer=importer, extension_schemas=shelf))
    body = {**File(server).write(code=AREAS), "pack": "own"}
    at = Path(body["source"]["path"])
    for name in ("u", "w"):
        rows = [f"{name}{row},r{row % 9}" for row in N]
        (at / f"{name}.csv").write_text("\n".join([f"{name}id,up", *rows, ""]))
    assert server.post("/operator/datasets/d/import", body).status_code == 200
    server.curate(
        "d",
        {"op": "confirm", "descriptor": "t.code"},
        set_("t.code", "identifier", True),
        set_("t.code", "missing_codes", {"zz": "UNKNOWN"}),
        set_("t.code", "permissible_values", {"values": [{"value": f"sec{n}"} for n in range(3)]}),
        {**set_("t.code", "", "mine"), "pointer": "/extensions/own/shelf"},
        set_("t", "role", "measurement"),
        {"op": "confirm", "descriptor": "cov:u.up", "pointers": ["/fields/parents"]},
    )
    unpublished(monkeypatch)
    asked: list[tuple[str, str, str]] = []
    for says, _ in itertools.product(SAYS, range(2)):
        importer.says = says
        read, questions = asks(server.post("/operator/datasets/d/reimport", body))
        if read is not None:
            asked.append((str(says), read, questions))
    held_to_its_questions(asked)
    assert len({read for _, read, _ in asked}) == len({says for says, _, _ in asked})
    assert {says for says, _, _ in asked} == {*map(str, SAYS[1:])}
    assert len({questions for _, _, questions in asked}) > 2
    importer.turned = True
    read, _ = asks(server.post("/operator/datasets/d/reimport", body))
    assert read not in {None, *(read for _, read, _ in asked)}, "it reads other columns"
    importer.odd = True
    found = codes(server.post("/operator/datasets/d/reimport", body))
    assert {code for code, _ in found} == {"COLUMNS_CHANGED"}, "what has no digest is refused"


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
    assert (
        "No read was given, or it is of another source, so nothing of the answer was taken" in said
    )
    assert "the importer infers [z] now" in said
    given |= keeping(again.json()["refusals"])
    assert codes(server.post("/operator/datasets/d/reimport", {**BODY, **given})) == []
    assert descriptors(server)["p"].curation["/fields/primary_key"].inferred == ["z"]
