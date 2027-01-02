"""A withheld table's rows that come under another id, through the router (SPEC D472, D226, D238,
D239, D451): the flag goes by the id, so where another table takes it, or a second copy comes, the
rows it hid are published only where the request names that table.

The class of names and of what became of the rows is walked in
``tests/core/store/test_identity.py``, over the rule alone. ``CASES`` has one case for each way in
which the importer makes such a source, and for each thing that a refusal says to do, with what has
to be named by hand. Each table has columns of its own, by which its rows are found in what the
catalogue's tools serve under a floor, never by an id. Of each case: what is refused, that the rows
stay hidden, that they are shown where the table is named (so that the oracle has something to tell
apart), and that a source made as the refusal says is published with the rows hidden.

Mutants: the places that the importer says left out, or without the folder; a sheet's name taken
for its place; the release's names read from its labels.
"""

import itertools
import sqlite3
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import pytest
from tests.core.importers.asking import OF_SOURCE
from tests.core.importers.builders import build_xlsx

from aibi.core.catalog.service import Catalog
from aibi.core.importers import files
from aibi.core.importers.worker import Reader
from aibi.core.schema.catalog import DescribeColumn, DescribeDataset, ListAnalyses

Server = Any
MakeServer = Any
Json = dict[str, Any]
Source = Mapping[str, str]
"""Whose rows each table has, by its place: a file's path, or a workbook's and its sheet's name
after ``#``. A mark is a letter, ``a`` the withheld table's; ``a*`` has one cell changed, and
``a0`` the header alone."""
FLAG = "/fields/withhold_under_k"
REIMPORT = "/operator/datasets/d/reimport"
IMPORT = "/operator/datasets/d/import"


def rows(mark: str) -> list[list[str]]:
    own = mark[0]
    if mark.endswith("0"):
        return [[f"key{own}", f"mark{own}"]]
    first = "changed" if mark.endswith("*") else "x"
    return [
        [f"key{own}", f"mark{own}"],
        *([f"r{own}{n}", "xy"[n % 2] if n else first] for n in range(8)),
    ]


class InProcess(Reader):
    """The importer's reader of workbooks without its worker process, which a source each needs a
    second for: what is read is the same, and one case has the worker."""

    def start(self) -> None:
        pass

    def run[**P, T](self, function: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
        return function(*args, **kwargs)


class Sources:
    """The sources of one test, each written anew, in a folder or an archive."""

    def __init__(self, server: Server) -> None:
        self.server = server
        self.turns = itertools.count(1)

    def write(self, source: Source, *, archive: bool, alone: bool = False) -> Json:
        """With a table of another name whose rows are new each time, so that no two re-imports
        give one release; ``alone``, the one file that ``source`` has is the whole of it."""
        turn = next(self.turns)
        books: dict[str, list[tuple[str, list[list[str]]]]] = {}
        found: dict[str, bytes] = {}
        for place, mark in source.items():
            path, _, sheet = place.partition("#")
            if sheet:
                books.setdefault(path, []).append((sheet, rows(mark)))
            else:
                by = "\t" if path.endswith(".tsv") else ","
                found[path] = "".join(by.join(row) + "\n" for row in rows(mark)).encode()
        found |= {path: build_xlsx(sheets) for path, sheets in books.items()}
        if not alone:
            found["zzother.csv"] = f"other_id,n\no1,{turn}\n".encode()
        at = self.server.imports / f"source{turn}"
        if archive:
            at = at.with_suffix(".zip")
            with zipfile.ZipFile(at, "w") as written:
                for path, content in found.items():
                    written.writestr(path, content)
        else:
            at.mkdir()
            for path, content in found.items():
                (at / path).write_bytes(content)
        return {"source": {"path": str(at / next(iter(found)) if alone else at)}}


def served(server: Server) -> dict[str, tuple[str, bool]]:
    """By mark: the id its rows have, and whether the catalogue's tools hold back their count, the
    columns' values and their use as a unit."""
    catalog = Catalog(server.store, registry=None, floor=5)
    found: dict[str, tuple[str, bool]] = {}
    for table in catalog.describe_dataset(DescribeDataset(dataset="d")).tables:
        columns = [column.id for column in table.columns]
        marks = [column.split(".mark")[1] for column in columns if ".mark" in column]
        if not marks:
            continue
        asked = [DescribeColumn(dataset="d", column=column) for column in columns]
        shown = [catalog.describe_column(each).statistics.distribution.kind for each in asked]
        listed = catalog.list_analyses(ListAnalyses(dataset="d", unit=table.id)).applicable
        assert listed
        held = {
            table.rows.count is None,
            all(kind == "none" for kind in shown),
            all("unit" in each.missing for each in listed),
        }
        assert len(held) == 1, (table, shown)
        found[marks[0]] = (table.id, held.pop())
    return found


def codes(response: Any) -> list[tuple[str, str]]:
    return [(each["code"], each["path"]) for each in response.json()["refusals"]]


def words(refusal: Json) -> str:
    return "".join(part.get("text", f"[{part.get('data')}]") for part in refusal["message"])


def lost(*tables: str) -> list[tuple[str, str]]:
    return [("PROTECTION_LOST", f"/descriptors/{table}{FLAG}") for table in tables]


def asked(shown: Sequence[str], moved: Sequence[str]) -> list[tuple[str, str]]:
    """What is asked for, in the order of the places: the tables of ``shown`` by D472, and the ids
    of ``moved``, whose setting goes to another table, by D476."""
    ids = [("CURATION_MOVED", f"/descriptors/{table}") for table in moved]
    return sorted([*lost(*shown), *ids], key=lambda each: each[1])


def withhold(server: Server, *tables: str) -> None:
    server.curate(
        "d",
        *({"op": "set", "descriptor": table, "pointer": FLAG, "value": True} for table in tables),
    )


# --- One case for each way -----------------------------------------------------------------------

FILE = "which is that of its file, "
WHERE = "each where it was, and give any other one a name of its own. "
OUT = "To keep them hidden, leave this one out"
COPIED = "the re-import reads the rows that it would have now from another place too, "
FIRST = "set it in a curation session on the other tables of that name in the latest release too"


@dataclass(frozen=True)
class Case:
    base: Source
    new: Source
    named: tuple[str, ...]
    """The ids that have to be named, in their order; none where nothing is refused."""
    says: str = ""
    kept: Source | None = None
    """A source made as the refusals say."""
    archive: bool = False
    moved: tuple[str, ...] = ()
    """The ids whose setting would go to another table (D476)."""


CASES: dict[str, Case] = {
    # Another name takes the id.
    "another case": Case(
        {"Patients.csv": "a"},
        {"patients.csv": "b", "Patients (1).csv": "a"},
        ("patients_1",),
        FILE,
        {"patients.csv": "b", "Patients.csv": "a"},
        moved=("patients",),
    ),
    "another separator": Case(
        {"patients 2024.csv": "a"},
        {"patients-2024.csv": "b", "patients 2024 (1).csv": "a"},
        ("patients_2024_1",),
        FILE,
        {"patients-2024.csv": "b", "patients 2024.csv": "a"},
        moved=("patients_2024",),
    ),
    "a browser's second copy": Case(
        {"patients (1).csv": "a"},
        {"patients 1.csv": "b", "patients (2).csv": "a"},
        ("patients_2",),
        FILE,
        {"patients 1.csv": "b", "patients (1).csv": "a"},
        moved=("patients_1",),
    ),
    "a name with a suffix": Case(
        {"visits.csv": "b", "visits 2.csv": "a"},
        {"a/visits.csv": "b", "b/visits.csv": "c", "visits 2 (1).csv": "a"},
        ("visits_2_1",),
        FILE,
        {"a/visits.csv": "b", "b/visits.csv": "c", "visits 2.csv": "a"},
        archive=True,
        moved=("visits_2",),
    ),
    "no Latin letter": Case(
        {"\u4f1a\u54e1.csv": "b", "\u60a3\u8005.csv": "a"},
        {
            "\u4f1a\u54e1.csv": "b",
            "\u60a3\u8005\u30c7\u30fc\u30bf.csv": "c",
            "\u60a3\u8005\u4e00\u89a72025.csv": "a",
        },
        ("t_2025",),
        FILE,
        {
            "\u4f1a\u54e1.csv": "b",
            "\u60a3\u8005\u30c7\u30fc\u30bf.csv": "c",
            "\u60a3\u8005.csv": "a",
        },
        moved=("t_3",),
    ),
    "no Latin letter, the rows changed": Case(
        {"\u60a3\u8005.csv": "a"},
        {"\u533b\u9662.csv": "b", "\u60a3\u8005\u540d.csv": "a*"},
        ("t_3",),
        FILE,
        {"\u533b\u9662.csv": "b", "\u60a3\u8005.csv": "a*"},
        moved=("t_2",),
    ),
    "another normal form": Case(
        {"Caf\u00e9.csv": "a"},
        {"Cafe\u0301.csv": "b", "Caf\u00e9 (1).csv": "a"},
        ("caf_1",),
        FILE,
        {"Cafe\u0301.csv": "b", "Caf\u00e9.csv": "a"},
        moved=("caf",),
    ),
    "the name of a second one": Case(
        {"patients_2.csv": "a", "x/patients.csv": "b"},
        {"old.csv": "a*", "x/patients.csv": "b", "y/patients.csv": "c"},
        ("old",),
        FILE,
        {"patients_2.csv": "a*", "x/patients.csv": "b", "y/patients.csv": "c"},
        archive=True,
        moved=("patients_2",),
    ),
    "a file for a sheet": Case(
        {"study.xlsx#patients": "a", "study.xlsx#more": "b"},
        {"study.xlsx#patients": "a*", "study.xlsx#more": "b", "study patients.csv": "c"},
        ("study_patients_2",),
        "give both the names they had, and send the workbook with another file, ",
        {"study.xlsx#patients": "a*", "study.xlsx#more": "b", "own.csv": "c"},
    ),
    "a workbook of another name": Case(
        {"study.xlsx#patients": "a"},
        {"trial.xlsx#patients": "a"},
        ("study_patients", "trial_patients"),
        "give both the names they had, and send the workbook with another file, ",
        {"study.xlsx#patients": "a"},
    ),
    # The withheld rows come twice, or under the name of a table that was shown.
    "a second copy": Case(
        {"patients.csv": "a"},
        {"patients.csv": "a", "patients (1).csv": "a"},
        ("patients_1",),
        OUT,
        {"patients.csv": "a"},
    ),
    "a second copy of the changed rows": Case(
        {"patients.csv": "a"},
        {"patients.csv": "a*", "patients (1).csv": "a*"},
        ("patients_1",),
        COPIED,
        {"patients.csv": "a*"},
    ),
    "a copy of the changed rows in another folder": Case(
        {"in/patients.csv": "a"},
        {"in/patients.csv": "a*", "backup/saved.csv": "a*"},
        ("saved",),
        COPIED,
        {"in/patients.csv": "a*"},
        archive=True,
    ),
    "another extension, and a copy": Case(
        {"t.csv": "a"}, {"t.tsv": "b", "t (1).csv": "a"}, ("t_1",), OUT, {"t.tsv": "b"}
    ),
    "another folder, and a copy": Case(
        {"a/t.csv": "a"},
        {"b/t.csv": "b", "a/t2.csv": "a"},
        ("t2",),
        OUT,
        {"b/t.csv": "b"},
        archive=True,
    ),
    "the names exchanged": Case(
        {"p.csv": "a", "q.csv": "b"}, {"p.csv": "b", "q.csv": "a"}, ("q",), OUT, {"p.csv": "b"}
    ),
    # Tables of one name.
    "one more before it": Case(
        {"b/t.csv": "a"},
        {"a/t.csv": "b", "b/t.csv": "a*"},
        ("t_2",),
        "give the file that name to keep the table and its setting. Give any other table of that "
        "name in the source another one. ",
        {"a/own.csv": "b", "b/t.csv": "a*"},
        archive=True,
    ),
    "one of two gone": Case(
        {"a/t.csv": "b", "b/t.csv": "a"},
        {"b/t.csv": "a*"},
        ("t", "t_2"),
        WHERE,
        {"a/t.csv": "b", "b/t.csv": "a", "own.csv": "c"},
        archive=True,
    ),
    "one of two gone from a folder, the rows changed": Case(
        {"t.csv": "b", "t.tsv": "a"},
        {"t.tsv": "a*"},
        ("t", "t_2"),
        WHERE,
        {"t.csv": "b*", "t.tsv": "a*", "own.csv": "c"},
    ),
    # An ordinary new table, where the withheld one is not accounted for.
    "renamed, and a new one": Case(
        {"patients.csv": "a", "sites.csv": "b"},
        {"patients (1).csv": "a*", "sites.csv": "b*", "visits.csv": "c"},
        ("patients", "patients_1", "visits"),
        FILE,
        {"patients.csv": "a*", "sites.csv": "b*", "visits.csv": "c"},
    ),
    # An archive's release does not say where its table was, so one that is plainly another file is
    # asked for as well, and naming it is true. In a folder it is not.
    "one more before it, the rows as they were": Case(
        {"b/t.csv": "a"},
        {"a/t.csv": "b", "b/t.csv": "a"},
        ("t_2",),
        "If it is, leave that copy out",
        {"a/t.csv": "a*"},
        archive=True,
    ),
    # Nothing to refuse.
    "one more beside it in a folder, the rows as they were": Case(
        {"t.csv": "a"}, {"t.csv": "a", "t.tsv": "b"}, ()
    ),
    "the same names, a new one beside": Case(
        {"patients.csv": "a", "sites.csv": "b"},
        {"patients.csv": "a*", "sites.csv": "b*", "patients (1).csv": "c"},
        (),
    ),
    "the same names in an archive": Case(
        {"in/patients.csv": "a", "sites.csv": "b"},
        {"on/patients.csv": "a*", "sites.csv": "b*", "visits.csv": "c"},
        (),
        archive=True,
    ),
    "the places exchanged": Case({"t.csv": "a", "t.txt": "b"}, {"t.csv": "b", "t.txt": "a"}, ()),
    "one of two gone, the rows as they were": Case(
        {"a/t.csv": "b", "b/t.csv": "a"}, {"b/t.csv": "a"}, (), archive=True
    ),
    "two of a name in a folder": Case(
        {"t.csv": "a", "t.tsv": "b"}, {"t.csv": "a*", "t.tsv": "b*", "u.csv": "c"}, ()
    ),
    # Nothing is shown, and the setting is on a table that is not known to be the one that had it.
    "renamed alone": Case(
        {"patients.csv": "a"},
        {"Patients.csv": "a*"},
        (),
        kept={"patients.csv": "a*"},
        moved=("patients",),
    ),
}


@pytest.mark.parametrize("case", CASES)
def test_rows_that_a_flag_hid_are_shown_only_where_their_table_is_named(
    server: Server, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    given = CASES[case]
    monkeypatch.setattr(files, "Reader", InProcess)
    sources = Sources(server)
    first = server.post(IMPORT, sources.write(given.base, archive=given.archive))
    assert first.status_code == 200, first.text
    flagged, _ = served(server)["a"]
    withhold(server, flagged)
    assert {mark: held for mark, (_, held) in served(server).items()} == {
        mark: mark == "a" for mark in given.base.values()
    }
    body = sources.write(given.new, archive=given.archive)
    answer = server.post(REIMPORT, body)
    refused = bool(given.named or given.moved)
    if refused:
        assert (answer.status_code, codes(answer)) == (409, asked(given.named, given.moved))
        for refusal in answer.json()["refusals"]:
            if refusal["code"] == "PROTECTION_LOST":
                assert given.says in words(refusal), words(refusal)
        assert given.kept is not None
        # As the refusal says: published, and the rows, where they are there, stay hidden.
        answer = server.post(REIMPORT, sources.write(given.kept, archive=given.archive))
    assert answer.status_code == 200, answer.text
    assert served(server).get("a", ("", True))[1] is True
    if refused:
        withdrawal = {"release": answer.json()["label"]}
        assert server.post("/operator/datasets/d/withdraw", withdrawal).status_code == 200
        # Neither of the two answers for the other (D476).
        halves = (given.named, asked((), given.moved)), (given.moved, lost(*given.named))
        for tables, left in halves:
            if left:
                part = server.post(REIMPORT, {**body, "gives_up": {"tables": list(tables)}})
                assert codes(part) == left, part.text
        given_up = server.post(
            REIMPORT, {**body, "gives_up": {"tables": [*given.named, *given.moved]}}
        )
        assert given_up.status_code == 200, given_up.text
        table, held = served(server)["a"]
        assert (table in given.named) is not held


def test_a_workbook_alone_and_then_beside_a_file_of_its_sheet_s_name(server: Server) -> None:
    """With the reader's own worker process."""
    sources = Sources(server)
    book = {"study.xlsx#patients": "a"}
    assert server.post(IMPORT, sources.write(book, archive=False, alone=True)).status_code == 200
    withhold(server, "patients")
    beside = server.post(REIMPORT, sources.write({**book, "patients.csv": "b"}, archive=False))
    assert codes(beside) == lost("study_patients", "zzother")
    copied, new = (words(refusal) for refusal in beside.json()["refusals"])
    assert "the same rows from [study.xlsx], sheet [patients], which would have the id " in copied
    assert "[patients.csv] would have that id, which is not known to be the same table. " in new
    assert "may have its rows, here [zzother.csv], which would have the id [zzother] " in new
    alone = "send the workbook alone, with that name for the sheet, to keep the table"
    assert alone in copied
    assert alone in new
    kept = {"study.xlsx#patients": "a*"}
    answer = server.post(REIMPORT, sources.write(kept, archive=False, alone=True))
    assert answer.status_code == 200, answer.text
    assert served(server) == {"a": ("patients", True)}


def test_a_table_of_a_database_that_takes_the_id(make_server: MakeServer) -> None:
    server = make_server(databases={"lib": {"kind": "sqlite", "path": "imports/lib.sqlite"}})
    body = {"source": {"connection": "lib"}}

    def write(tables: Source) -> None:
        (server.imports / "lib.sqlite").unlink(missing_ok=True)
        with sqlite3.connect(server.imports / "lib.sqlite") as made:
            for name, mark in tables.items():
                header, *held = rows(mark)
                made.execute(f'create table "{name}" ({", ".join(header)})')
                made.executemany(f'insert into "{name}" values (?, ?)', held)
        made.close()

    write({"patients": "a", "o": "b"})
    assert server.post(IMPORT, body).status_code == 200
    withhold(server, "patients")
    write({"Patients!": "c", "patients_old": "a", "o": "b"})
    answer = server.post(REIMPORT, body)
    assert codes(answer) == asked(["patients_old"], ["patients"])
    assert "which it has in the database: give it that name there" in words(
        answer.json()["refusals"][1]
    )
    write({"Patients!": "c", "patients": "a*", "o": "b"})
    assert server.post(REIMPORT, body).status_code == 200
    assert served(server)["a"] == ("patients", True)


# --- Tables of one name, whose place an archive's release does not record ------------------------


@pytest.mark.parametrize("uploaded", [False, True])
def test_the_setting_on_each_of_a_name_keeps_it_where_no_place_is_recorded(
    server: Server, uploaded: bool
) -> None:
    """Each table is where it was, and the rows of both changed: nothing says so, wherever the
    archive was read, and the refusal does not ask for what was sent. The setting on the other one
    first, and what is new after that, as it says, ask for nothing."""
    sources = Sources(server)
    held = {"a/t.csv": "a", "b/t.csv": "b"}
    body = sources.write(held, archive=True)
    if uploaded:
        with open(body["source"]["path"], "rb") as content:
            sent = server.post(
                "/operator/datasets/d/uploads?extension=zip",
                content=content.read(),
                headers={"Content-Type": "application/octet-stream"},
            )
        body = {"source": {"upload": sent.json()["upload"]}, "original_name": "study.zip"}
    assert server.post(IMPORT, body).status_code == 200
    withhold(server, "t")
    changed = {"a/t.csv": "a*", "b/t.csv": "b*"}
    answer = server.post(REIMPORT, sources.write(changed, archive=True))
    assert codes(answer) == asked(["t_2"], ["t"])
    said = words(answer.json()["refusals"][1])
    assert "does not record which folder of an archive" in said
    assert FIRST in said
    assert WHERE not in said
    withhold(server, "t_2")
    assert server.post(REIMPORT, sources.write(changed, archive=True)).status_code == 200
    after = server.post(REIMPORT, sources.write({**changed, "own.csv": "c"}, archive=True))
    assert after.status_code == 200, after.text
    assert {mark: held for mark, (_, held) in served(server).items()} == {
        "a": True,
        "b": True,
        "c": False,
    }


YEARS = {
    "2023/patients.csv": "a",
    "2024/patients.csv": "b",
    "2023/visits.csv": "c",
    "2024/visits.csv": "e",
}


@pytest.mark.parametrize(("more", "withheld"), [(False, False), (True, True)])
def test_two_shared_names_in_an_archive(server: Server, more: bool, withheld: bool) -> None:
    """An archive with a folder for each year, whose rows have all changed: the words are done as
    they are said, of the flagged table's name and of the other one, which the latest release
    showed. That is withheld too, or named; and one more of it comes under its own name after."""
    sources = Sources(server)
    assert server.post(IMPORT, sources.write(YEARS, archive=True)).status_code == 200
    assert served(server)["a"] == ("patients", False)
    withhold(server, "patients")
    changed = {place: f"{mark}*" for place, mark in YEARS.items()}
    new = {**changed, "2025/visits.csv": "f"} if more else changed
    answer = server.post(REIMPORT, sources.write(new, archive=True))
    visits = ["visits", "visits_2", "visits_3"][: 3 if more else 2]
    assert codes(answer) == asked(["patients_2", *visits], ["patients"])
    _, first, *others = (words(refusal) for refusal in answer.json()["refusals"])
    assert FIRST in first
    assert "[visits]" not in first
    assert "that name as well" not in first
    assert ("had, and what is new in a re-import after. " in first) is more
    assert ("Then send the source again. " in first) is not more
    for said in others:
        assert FIRST in said
        assert ("another number of tables of the name [visits], so" in said) is more
        assert ("set the setting on each table of that name as well; or" in said) is not more
        assert "where this one has none of the withheld rows, publish it without" in said
        assert WHERE not in said
    withhold(server, "patients_2")
    answer = server.post(REIMPORT, sources.write(changed, archive=True))
    assert codes(answer) == lost("visits", "visits_2")
    for refusal in answer.json()["refusals"]:
        said = words(refusal)
        assert "set the setting on each table of that name as well; or" in said
        assert FIRST not in said
        assert "end the source again" not in said
        assert "Send the tables" not in said
    if withheld:
        withhold(server, "visits", "visits_2")
    given = {} if withheld else {"gives_up": {"tables": ["visits", "visits_2"]}}
    answer = server.post(REIMPORT, {**sources.write(changed, archive=True), **given})
    assert answer.status_code == 200, answer.text
    hidden = {"a": True, "b": True, "c": withheld, "e": withheld}
    assert {mark: held for mark, (_, held) in served(server).items()} == hidden
    after = {**changed, "visits 2025.csv": "f"}
    assert server.post(REIMPORT, sources.write(after, archive=True)).status_code == 200
    assert {mark: held for mark, (_, held) in served(server).items()} == {**hidden, "f": False}


PAIR = {"2023/patients.csv": "a", "2024/patients.csv": "b"}
BOOK = {"study.xlsx#patients": "a", "study.xlsx#more": "b"}
PLACED: dict[str, tuple[Source, Source, str, tuple[str, ...]]] = {
    "a file renamed": (
        {"patients.csv": "a"},
        {"patients (1).csv": "a"},
        FILE,
        ("patients", "patients_1"),
    ),
    "one of a pair renamed": (
        PAIR,
        {"2023/patients (1).csv": "a"},
        WHERE,
        ("patients", "patients_1"),
    ),
    "a file for a sheet": (
        BOOK,
        {"study patients.csv": "c", "study.xlsx#more": "b"},
        "give both the names they had, ",
        (),
    ),
}


@pytest.mark.parametrize("case", PLACED)
def test_the_setting_on_another_name_is_not_said_where_the_name_is_enough(
    server: Server, case: str
) -> None:
    """The withheld table is not where it was, and is known again once it is: the tables of another
    shared name, which were shown and have changed, need nothing then."""
    held, moved, says, named = PLACED[case]
    sources = Sources(server)
    base = {**held, "2023/visits.csv": "d", "2024/visits.csv": "e"}
    assert server.post(IMPORT, sources.write(base, archive=True)).status_code == 200
    flagged, _ = served(server)["a"]
    withhold(server, flagged)
    visits = {"2023/visits.csv": "d*", "2024/visits.csv": "e*"}
    answer = server.post(REIMPORT, sources.write({**moved, **visits}, archive=True))
    assert codes(answer) == lost(*named, "visits", "visits_2")
    for refusal in answer.json()["refusals"]:
        assert says in words(refusal)
        assert "that name as well" not in words(refusal)
    kept = server.post(REIMPORT, sources.write({**held, **visits}, archive=True))
    assert kept.status_code == 200, kept.text
    assert served(server)["a"] == (flagged, True)


@pytest.mark.parametrize("shown", [False, True])
def test_a_copy_where_nothing_records_a_place_is_left_out_first(
    server: Server, shown: bool
) -> None:
    """Two withheld tables of one name in an archive, and the rows that one comes to have in
    another file too, a new one or one of a second shared name that was shown. What the words say
    first is enough: without that file nothing is asked for."""
    sources = Sources(server)
    base = {"a/p.csv": "a", "b/p.csv": "b"}
    other = {"a/v.csv": "c", "b/v.csv": "d"} if shown else {}
    assert server.post(IMPORT, sources.write({**base, **other}, archive=True)).status_code == 200
    withhold(server, "p", "p_2")
    new = {**base, "a/p.csv": "a*"}
    copied = {**other, "b/v.csv": "a*"} if shown else {"own.csv": "a*"}
    answer = server.post(REIMPORT, sources.write({**new, **copied}, archive=True))
    assert codes(answer) == lost("v_2" if shown else "own")
    said = words(answer.json()["refusals"][0])
    assert f"is not withheld. {OUT}. Tables of one name" in said
    assert "none of the withheld rows" not in said
    assert ("of the name [v]" in said) is shown
    assert "of the name [own]" not in said
    assert ("set the setting on each table of that name as well. A table" in said) is shown
    kept = {**new, "a/v.csv": "c"} if shown else new
    answer = server.post(REIMPORT, sources.write(kept, archive=True))
    assert answer.status_code == 200, answer.text
    assert served(server)["a"] == ("p", True)
    assert [held for _, held in served(server).values()] == [
        True,
        True,
        *([False] if shown else ()),
    ]


def test_one_table_fewer_of_a_name_and_a_new_one(server: Server) -> None:
    """As many tables as before, and not of each name as many: the words ask for those that the
    latest release had, of either name, and for the new one after them."""
    sources = Sources(server)
    base = {"a/p.csv": "a", "b/p.csv": "b", "a/v.csv": "c", "b/v.csv": "d"}
    assert server.post(IMPORT, sources.write(base, archive=True)).status_code == 200
    withhold(server, "p", "p_2")
    new = {**base, "a/p.csv": "a*", "a/v.csv": "c*", "own.csv": "e"}
    del new["b/v.csv"]
    answer = server.post(REIMPORT, sources.write(new, archive=True))
    assert codes(answer) == lost("own", "v")
    own, fewer = (words(refusal) for refusal in answer.json()["refusals"])
    for said in (own, fewer):
        assert "had, and what is new in a re-import after. " in said
    assert "of the name [" not in own
    assert "another number of tables of the name [v], so this one" in fewer
    kept = {**base, "a/p.csv": "a*"}
    assert server.post(REIMPORT, sources.write(kept, archive=True)).status_code == 200
    answer = server.post(REIMPORT, sources.write({**kept, "own.csv": "e"}, archive=True))
    assert answer.status_code == 200, answer.text
    hidden = {"a": True, "b": True, "c": False, "d": False, "e": False}
    assert {mark: held for mark, (_, held) in served(server).items()} == hidden


@pytest.mark.parametrize("filled", [False, True])
def test_two_tables_without_a_row_are_no_copies(server: Server, filled: bool) -> None:
    """Of two files with the same bytes one is withheld, and both change alike: the other one has
    shown such rows before, unless there were none."""
    sources = Sources(server)
    before = "a" if filled else "a0"
    base = {"p.csv": before, "q.csv": before}
    assert server.post(IMPORT, sources.write(base, archive=False)).status_code == 200
    withhold(server, "p")
    answer = server.post(REIMPORT, sources.write({"p.csv": "a*", "q.csv": "a*"}, archive=False))
    if filled:
        assert answer.status_code == 200, answer.text
    else:
        assert codes(answer) == lost("q")
        assert COPIED in words(answer.json()["refusals"][0])


def test_where_it_was_is_said_of_a_place_that_nobody_has(server: Server) -> None:
    """The other table of the name is where it was, and the withheld one is not, its rows changed:
    the words ask for each where it was, and that is enough."""
    sources = Sources(server)
    base = {"t.csv": "b", "t.tsv": "a"}
    assert server.post(IMPORT, sources.write(base, archive=False)).status_code == 200
    withhold(server, "t_2")
    new = {"t.csv": "b*", "t.txt": "a*", "own.csv": "c"}
    answer = server.post(REIMPORT, sources.write(new, archive=False))
    assert codes(answer) == asked(["own"], ["t_2"])
    said = words(answer.json()["refusals"][0])
    assert WHERE in said
    assert FIRST not in said
    kept = {"t.csv": "b*", "t.tsv": "a*", "own.csv": "c"}
    assert server.post(REIMPORT, sources.write(kept, archive=False)).status_code == 200
    assert served(server)["a"] == ("t_2", True)


def test_what_a_table_came_from_is_what_the_importer_read(server: Server) -> None:
    """An operator's text for a table's source, another file's name or one that no file has, tells
    nothing: the place is the file's, and the words name the file."""
    sources = Sources(server)
    base = {"t.csv": "a", "t.tsv": "b", "p.csv": "c"}
    assert server.post(IMPORT, sources.write(base, archive=False)).status_code == 200
    withhold(server, "t", "p")
    [latest] = [server.store.latest("d")]
    for table, name in (("t", "t.tsv"), ("p", "Patients of the ward.csv")):
        [held] = [each for each in server.store.descriptors(latest.manifest) if each.id == table]
        value = held.model_dump(mode="json", exclude_unset=True)["fields"]["source"]
        value["original_name"] = name
        edit = {"op": "set", "descriptor": table, "pointer": "/fields/source", "value": value}
        server.curate("d", edit)
    read = server.get("/operator/datasets/d/replaces").json()["tables"]
    assert {each["id"]: (each["kind"], each["original_name"]) for each in read[:3]} == {
        "p": ("file", "p.csv"),
        "t": ("file", "t.csv"),
        "t_2": ("file", "t.tsv"),
    }
    changed = {"t.csv": "a*", "t.tsv": "b*", "p.csv": "c*"}
    answer = server.post(REIMPORT, sources.write(changed, archive=False))
    assert answer.status_code == 200, answer.text
    moved = {"t.csv": "a*", "t.tsv": "b*", "p (1).csv": "c"}
    answer = server.post(REIMPORT, sources.write(moved, archive=False))
    # What was set on the source goes with its table too, which D476 asks for.
    assert codes(answer) == [("CURATION_MOVED", "/descriptors/p"), *lost("p", "p_1")]
    for refusal in answer.json()["refusals"][1:]:
        assert f"{FILE}[p.csv], without" in words(refusal)


def test_the_same_files_again_whose_ids_are_out_of_order(server: Server) -> None:
    """``a/x.csv`` keeps the id that it got after ``X.csv``, and the same files again keep theirs by
    their rows (D238): the setting stays, and nothing is asked for."""
    sources = Sources(server)
    first = sources.write({"X.csv": "c", "a/x.csv": "a"}, archive=True)
    assert server.post(IMPORT, first).status_code == 200
    again = {"a/x.csv": "a", "b/x.csv": "b"}
    assert server.post(REIMPORT, sources.write(again, archive=True)).status_code == 200
    flagged, held = served(server)["a"]
    assert (flagged, held) == ("x_2", False)
    withhold(server, flagged)
    answer = server.post(REIMPORT, sources.write(again, archive=True))
    assert answer.status_code == 200, answer.text
    assert served(server)["a"] == (flagged, True)


def test_the_words_of_each_kind_of_refusal(server: Server) -> None:
    sources = Sources(server)
    base = {"patients.csv": "a", "sites.csv": "b"}
    assert server.post(IMPORT, sources.write(base, archive=False)).status_code == 200
    withhold(server, "patients")
    new = {"Patients.csv": "b", "patients (1).csv": "a", "visits.csv": "c"}
    answer = server.post(REIMPORT, sources.write(new, archive=False))
    assert codes(answer) == asked(["patients_1", "visits"], ["patients"])
    _, copied, other = (words(refusal) for refusal in answer.json()["refusals"])
    held = "The release this replaces withholds the table [patients] whole under a disclosure "
    keep = (
        "A table is found again by its name, here [patients], which is that of its file, "
        "[patients.csv], without the extension: give the file that name to keep the table and its "
        "setting. A table that comes under a new name is not withheld. To publish "
    )
    lose = " without the setting, name it in gives_up.tables. Nothing was published" + OF_SOURCE
    assert copied == (
        f"{held}setting, and the re-import reads the same rows from [patients (1).csv], which "
        f"would have the id [patients_1] and is not withheld. {OUT}. {keep}[patients_1]{lose}"
    )
    assert other == (
        f"{held}setting, and [Patients.csv] would have that id, which is not known to be the same "
        "table. So any table that was not shown before may have its rows, here [visits.csv], "
        f"which would have the id [visits] and is not withheld. {keep}[visits]{lose}"
    )


def test_a_name_is_what_the_source_gave_and_never_a_curated_label(server: Server) -> None:
    """Two tables that an operator gave one label are still each the one of its file's name."""
    sources = Sources(server)
    base = {"in/t.csv": "a", "u.csv": "b"}
    assert server.post(IMPORT, sources.write(base, archive=True)).status_code == 200
    labels = [
        {"op": "set", "descriptor": table, "pointer": "/label", "value": label}
        for table, label in (("t", "Patients"), ("u", "Patients"))
    ]
    server.curate("d", *labels)
    withhold(server, "t")
    new = {"in/t.csv": "a*", "u.csv": "b*", "v.csv": "c"}
    kept = server.post(REIMPORT, sources.write(new, archive=True))
    assert kept.status_code == 200, kept.text
    assert served(server)["a"] == ("t", True)
