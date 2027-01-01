"""What an operator set on a table or a column stays with it, or the re-import asks (SPEC D476,
D238, D239), through the router.

The rule is walked over names, files and columns in ``tests/core/store/test_moves.py``, and what
counts as set in ``test_moves_set.py``. Here is one case for each kind of thing that is set, for
each way in which an id goes to another table or column, and for each thing that a refusal says to
do. Each table's cells begin with a mark, so that what the catalogue serves under a floor says
whose values it shows: ``SECRET`` is what an operator hid as an identifier, or a table withheld
whole, and it stays hidden until the request says that a table or column is what it is not.

Mutants: a renamed table's settings not asked for, its label or a removal asked for, or its
``withhold_under_k``; the refusal left out of the re-import; ``same`` not passed on, not kept in the
audit, or taken for ids that nobody asked about; a table's ``same`` not for its columns, or for
those whose headers tell nothing too; the setting that ``gives_up`` names answered with all else
that is set, or with the table that shows the rows."""

import itertools
import json
import re
import shlex
import zipfile
from collections.abc import Sequence
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from pydantic import JsonValue
from tests.core.importers.asking import reading, sent
from tests.core.importers.builders import build_xlsx
from tests.core.operator.harness import ADA, BASE_URL, Cli

from aibi.core.catalog.service import Catalog
from aibi.core.schema.catalog import DescribeColumn, DescribeDataset

Server = Any
Json = dict[str, Any]
Source = dict[str, str]
"""By path, a table: its mark, and its headers after a colon, where they are not ``HEADERS``."""
HEADERS = "key,kind"
SECRET = "sec"
FLAG = "/fields/withhold_under_k"


class Sources:
    """The sources of one test, each written anew with a table whose rows are new each time, so that
    none is what the release has."""

    def __init__(self, server: Server) -> None:
        self.server = server
        self.turns = itertools.count(1)

    def write(self, source: Source, *, archive: bool = True) -> Json:
        turn = next(self.turns)
        found = {path: self.table(each) for path, each in source.items()}
        found["zzother.csv"] = f"other_id,n\no1,{turn}\n"
        at = self.server.imports / f"source{turn}"
        if archive:
            at = at.with_suffix(".zip")
            with zipfile.ZipFile(at, "w") as written:
                for path, content in found.items():
                    written.writestr(path, content)
        else:
            at.mkdir()
            for path, content in found.items():
                (at / path).write_text(content, encoding="utf-8")
        return {"source": {"path": str(at)}}

    @staticmethod
    def table(each: str) -> str:
        """Eighteen rows whose values, but the key's, each come six times: above the floor. A mark
        with a star has one row more, and a column's mark is its table's or, after ``=``, its
        own."""
        mark, _, given = each.partition(":")
        columns = [column.partition("=")[::2] for column in (given or HEADERS).split(",")]
        rows = [
            ",".join(
                f"{own or mark.rstrip('*')}{n if place == 0 else n % 3}"
                for place, (_, own) in enumerate(columns)
            )
            for n in range(19 if mark.endswith("*") else 18)
        ]
        return "\n".join([",".join(header for header, _ in columns), *rows, ""])

    def import_(self, source: Source, *, archive: bool = True) -> None:
        answer = self.server.post(
            "/operator/datasets/d/import", self.write(source, archive=archive)
        )
        assert answer.status_code == 200, answer.text

    def send(self, source: Source, *, archive: bool = True, **given: Any) -> Any:
        """A re-import; an answer is of the release that asked, which is the latest here."""
        if "same" in given or "settings" in given.get("gives_up", {}):
            given = {"expected": self.server.store.latest("d").manifest, **given}
        body = {**self.write(source, archive=archive), **given}
        return sent(partial(self.server.post, "/operator/datasets/d/reimport"), body)


@pytest.fixture
def sources(server: Server) -> Sources:
    return Sources(server)


def codes(answer: Any) -> list[tuple[str, str]]:
    if answer.status_code == 200:
        return []
    return [(each["code"], each["path"]) for each in answer.json()["refusals"]]


OTHERS = ("CURATION_MOVED", None)
"""Of a release that does not hold: the one refusal that names all else that is set."""


def moved(*ids: str) -> list[tuple[str, str]]:
    return [("CURATION_MOVED", f"/descriptors/{each}") for each in ids]


def lost(*tables: str) -> list[tuple[str, str]]:
    return [("PROTECTION_LOST", f"/descriptors/{each}{FLAG}") for each in tables]


def words(refusal: Json) -> str:
    return "".join(part.get("text", f"[{part.get('data')}]") for part in refusal["message"])


def set_(descriptor: str, name: str, value: Any = True) -> Json:
    return {"op": "set", "descriptor": descriptor, "pointer": f"/fields/{name}", "value": value}


def hide(column: str) -> Json:
    return set_(column, "identifier")


def served(server: Server) -> str:
    """All that the catalogue's tools say of the tables and columns under a floor."""
    catalog = Catalog(server.store, registry=None, floor=5)
    found = catalog.describe_dataset(DescribeDataset(dataset="d"))
    ids = [column.id for table in found.tables for column in table.columns]
    asked = [catalog.describe_column(DescribeColumn(dataset="d", column=each)) for each in ids]
    return "".join(each.model_dump_json() for each in (found, *asked))


def shows(server: Server, mark: str) -> bool:
    return f'"{mark}0"' in served(server)


def descriptors(server: Server) -> dict[str, Any]:
    latest = server.store.latest("d")
    return {each.id: each for each in server.store.descriptors(latest.manifest)}


# --- Each kind of thing that is set --------------------------------------------------------------


def _put(kind: str, identifier: str, **fields: Any) -> Json:
    body = {"kind": kind, "id": identifier, "label": identifier, "fields": fields}
    return {"op": "put", "descriptor": body}


def _related(child: str, column: str, parent: str) -> Json:
    return _put(
        "relationship",
        f"rel:{child}.{column}",
        child_table=child,
        child_columns=[column],
        parent_table=parent,
        parent_columns=["key"],
        cardinality="many-to-one",
    )


KEYS = [set_(table, "primary_key", ["key"]) for table in ("visits", "people")]
SET: dict[str, list[Json]] = {
    "a table's field": [set_("visits", "grain", "one visit")],
    "a label": [{"op": "set", "descriptor": "visits", "pointer": "/label", "value": "Visits"}],
    "a column's field": [hide("visits.kind")],
    "a confirmed column": [{"op": "confirm", "descriptor": "visits.kind"}],
    "a field that is removed": [
        {"op": "remove", "descriptor": "visits.kind", "pointer": "/fields/datatype"}
    ],
    "a key": KEYS[:1],
    "a relationship from it": [KEYS[1], _related("visits", "who", "people")],
    "a relationship to it": [KEYS[0], _related("people", "who", "visits")],
    "a coverage": [
        KEYS[1],
        _related("visits", "who", "people"),
        _put("coverage", "cov:visits.who", relationship="rel:visits.who", parents="all"),
    ],
    "a derived column": [
        _put(
            "column",
            "visits.short",
            datatype="category",
            derived={"op": "value_map", "input": "kind", "map": {"sec0": "x"}},
        )
    ],
    "a withheld table": [set_("visits", "withhold_under_k")],
    "an endpoint": [
        set_("visits.days", "datatype", "time_offset"),
        set_("visits.days", "units", "day"),
        _put(
            "endpoint",
            "ep:death",
            table="visits",
            time_column="days",
            status_column="kind",
            event_coding={"event": ["sec0"], "censored": ["sec1", "sec2"]},
        ),
    ],
    "a confirmed table": [{"op": "confirm", "descriptor": "visits"}],
    "a confirmed relationship": [{"op": "confirm", "descriptor": "rel:visits.who"}],
    "a confirmed coverage": [{"op": "confirm", "descriptor": "cov:visits.who"}],
    "a relationship that is removed": [
        {"op": "remove_descriptor", "descriptor": each}
        for each in ("cov:visits.who", "rel:visits.who")
    ],
}
INFERRED = {"a confirmed relationship", "a confirmed coverage", "a relationship that is removed"}
"""What needs a relationship that the importer infers."""
PEOPLE = {"people.csv": "pat:key,who=sec,kind"}
VISITS = "sec:key,who=pat,kind,days=1"


def _others(kind: str) -> Source:
    """The other tables: two have each key where no importer is to infer a relationship."""
    return PEOPLE if kind in INFERRED else {**PEOPLE, "all.csv": "pat:key", "every.csv": "sec:key"}


@pytest.mark.parametrize("kind", SET)
def test_each_thing_that_is_set_is_asked_for_where_its_table_s_id_goes_to_another(
    server: Server, sources: Sources, kind: str
) -> None:
    """``visits`` is gone, and the id is free for a file whose name normalises to it. Nothing is
    asked for where nothing is set, nor where the table is there under its name. Each way on that
    the words have, to its end: the new file under a name of its own comes with nothing set, and
    ``same`` keeps all that is."""
    others = _others(kind)
    new = {**others, "visits!.csv": "new:key=sec,who=pat,kind,days=1"}
    sources.import_({**others, "visits.csv": VISITS})
    assert codes(sources.send({**others, "visits!.csv": VISITS + ",more"})) == []
    assert codes(sources.send({**others, "visits.csv": VISITS})) == []
    server.curate("d", *SET[kind])
    held = settings(server)
    assert held
    found = codes(sources.send(new))
    assert [each for each in found if each[0] == "CURATION_MOVED"] == moved("visits")
    own = {**others, "visits.csv": VISITS, "own.csv": "new"}
    assert codes(sources.send(own)) == []
    assert settings(server) == held
    said: Json = {"same": ["visits"], "gives_up": {"settings": {"visits": ["all"]}}}
    assert ("INVALID_VALUE", "/gives_up/settings/visits") in codes(sources.send(new, **said))
    if kind != "a withheld table":
        assert codes(sources.send(new, same=["visits"])) == []
        # Its file's name is another, and so is what the importer says of it (D239).
        named = {"visits/label", "visits/fields/source"}
        assert settings(server) == {at: each for at, each in held.items() if at not in named}


def settings(server: Server) -> Json:
    """All that an operator set in the latest release, with its value, and all that one removed."""
    manifest = server.store.latest("d").manifest
    found: Json = {}
    for name, each in descriptors(server).items():
        written = each.model_dump(mode="json")
        for pointer, entry in each.curation.items():
            if entry.status == "asserted":
                value = written
                for part in pointer.split("/")[1:]:
                    value = value[part]
                found[name + pointer] = value
    return found | {
        each.descriptor + each.pointer: None for each in server.store.tombstones(manifest)
    }


def test_a_provenance_that_an_operator_wrote_is_set(server: Server, sources: Sources) -> None:
    sources.import_({"visits.csv": SECRET})
    held = descriptors(server)["visits"].model_dump(mode="json", exclude_unset=True)
    body = {name: value for name, value in held.items() if name not in ("version", "curation")}
    server.curate(
        "d", {"op": "put", "descriptor": {**body, "provenance": {"source": "the ward's list"}}}
    )
    assert codes(sources.send({"visits!.csv": "new"})) == moved("visits")
    renamed = {"seen.csv": SECRET}
    assert codes(sources.send(renamed)) == moved("visits")
    server.curate("d", {"op": "put", "descriptor": body})
    assert codes(sources.send(renamed)) == []


# --- A table that is given another name ----------------------------------------------------------


def fields_(server: Server, dataset: str, table: str) -> Json:
    """What the latest release of a dataset says of a table, of its columns, and of what is named
    after it."""
    release = server.store.descriptors(server.store.latest(dataset).manifest)
    return {
        each.id: (each.label, each.fields.model_dump(mode="json"))
        for each in release
        if table in re.split("[:.]", each.id)
    }


SHOWN = {
    "the values of a column": r"visits\.",
    "the table's rows": "visits/",
    "counts over tables": "rel:",
    "a missing record": "cov:",
    "an endpoint": "ep:",
}
"""What the words say can be shown, by the place of what is set."""


def ways_on(server: Server, sources: Sources, asked: str, base: Source, new: Source) -> None:
    """Each way on that the words of a refusal at the id ``asked`` have, to its end: the old name
    keeps all that is set, and ``gives_up.settings`` leaves behind all that is set on the id, so
    that what comes is as the importer has it. ``same`` is no answer."""
    held = settings(server)
    answer = sources.send(new)
    assert codes(answer) == moved(asked)
    [refusal] = answer.json()["refusals"]
    then = words(refusal).partition("What can be shown then, ")[2]
    shown = {each: any(re.match(at, name) for name in held) for each, at in SHOWN.items()}
    # A key, a relationship and a coverage hide the columns that they name.
    named = [name for name, value in held.items() if value is not None]
    identifies = r"visits/fields/primary_key|(rel|cov):.*/fields/"
    shown["the values of a column"] |= any(re.match(identifies, name) for name in named)
    assert {each: each in then for each in SHOWN} == shown
    assert f"To publish without what is set, name [{asked}] in gives_up.settings" in words(refusal)
    assert [each.get("text", each.get("data")) for each in refusal["alternatives"]] == [
        "gives_up.settings",
        "all",
    ]
    assert "hidden" not in words(refusal)
    assert codes(sources.send(new, same=[asked])) == moved(asked), "same is no answer to it"
    assert codes(sources.send(base)) == []
    assert settings(server) == held
    assert codes(sources.send(new, gives_up={"settings": {asked: ["all"]}})) == []
    left = settings(server)
    assert left.items() <= held.items()
    kept = {each for each in held if each.partition("/")[0] in ("people", "people.key")}
    assert kept <= left.keys()


@pytest.mark.parametrize("kind", SET)
def test_what_is_set_on_a_table_whose_rows_come_under_another_name_is_asked_for(
    server: Server, sources: Sources, kind: str
) -> None:
    """The rows are as they were. A label hides nothing, and a withheld table is D472's to ask
    for."""
    others = _others(kind)
    base, new = {**others, "visits.csv": VISITS}, {**others, "seen.csv": VISITS}
    sources.import_(base)
    server.curate("d", *SET[kind])
    if kind == "a label":
        assert codes(sources.send(new)) == []
        return
    if kind == "a withheld table":
        assert codes(sources.send(new)) == lost("seen", "visits")
        return
    ways_on(server, sources, "visits", base, new)
    fresh = sources.write(new)
    assert server.post("/operator/datasets/fresh/import", fresh).status_code == 200
    assert fields_(server, "d", "seen") == fields_(server, "fresh", "seen")


OF_COLUMN = {
    "a column's field": "kind",
    "a confirmed column": "kind",
    "a field that is removed": "kind",
    "a key": "key",
    "a relationship from it": "who",
    "a relationship to it": "key",
    "a coverage": "who",
    "a derived column": "kind",
    "an endpoint": "days",
    "a confirmed relationship": "who",
    "a confirmed coverage": "who",
    "a confirmed table": "key",
    "a relationship that is removed": "who",
}
"""The kinds of ``SET`` that are about a column of ``visits``."""


@pytest.mark.parametrize(
    ("kind", "changed"), [*((kind, False) for kind in OF_COLUMN), ("a column's field", True)]
)
def test_what_is_set_on_a_column_whose_header_is_another_is_asked_for(
    server: Server, sources: Sources, kind: str, changed: bool
) -> None:
    column = OF_COLUMN[kind]
    others = _others(kind)
    visits = VISITS.replace("sec:", "sec*:") if changed else VISITS
    base, new = ({**others, "visits.csv": each} for each in (VISITS, visits))
    new["visits.csv"] = new["visits.csv"].replace(column, "other", 1)
    sources.import_(base)
    server.curate("d", *SET[kind])
    ways_on(server, sources, f"visits.{column}", base, new)
    assert "visits.other" in descriptors(server)


HEADERS_OF = "tab:key,zip=old,code=sec"
NONE = "has none of that id. The source has no table or column that is new. What is set on it"
GONE = f"and the re-import {NONE}, or names it, would be left behind"
RENAMED: dict[str, tuple[str, str, str | None]] = {
    "the same rows": (
        HEADERS_OF,
        "tab:key,zip=old,post=sec",
        "The values that it had come under [post].",
    ),
    "beside another new one": (
        HEADERS_OF,
        "tab:key,zip=old,own=new,post=sec",
        "The values that it had come under [post].",
    ),
    "to two that are alike": (
        HEADERS_OF,
        "tab:key,zip=old,post=sec,area=sec",
        "come under [post], [area].",
    ),
    "to one whose id another had": (HEADERS_OF, "tab:key,Zip=sec", "come under [Zip]."),
    "to a header that is there twice now": (
        HEADERS_OF,
        "tab:key,zip=old,zip=sec",
        "The values that it had come under [zip].",
    ),
    "to none": (HEADERS_OF, "tab:key,zip=old,=sec", "come under one without a header."),
    "other rows": (
        HEADERS_OF,
        "tab*:key,zip=old,post=sec",
        "It may be there under what the latest release had not: [post].",
    ),
    "other rows, and several": (
        HEADERS_OF,
        "tab*:key,zip=old,a,b,c,d,e,f,g",
        "had not: [a], [b], [c], [d], [e] and [2] more.",
    ),
    "beside another column's edit": (HEADERS_OF, "tab:key,zip=new,post=sec", "come under [post]."),
    "both of them edited": (HEADERS_OF, "tab:key,zip=new,post=secs", "had not: [post]."),
    "no other header": ("tab:code=sec", "tab:post=sec", "come under [post]."),
    "onto a header that was there": (HEADERS_OF, "tab:key,zip=sec", "come under [zip]."),
    "gone, beside one with other values": (
        HEADERS_OF,
        "tab:key,zip=old,own=new",
        "It may be there under what the latest release had not: [own].",
    ),
    "gone": (HEADERS_OF, "tab:key,zip=old", GONE),
    "gone from other rows": (HEADERS_OF, "tab*:key,zip=old", GONE),
    "edited, onto a header that was there": (HEADERS_OF, "tab*:key,zip=sec", GONE),
    "edited, where nothing else is": (HEADERS_OF, "tab:key,zip=old,post=secs", "had not: [post]."),
    "in another order": (HEADERS_OF, "tab:code=sec,own=new,key,zip=old", None),
}
"""Of a table with ``code`` hidden: its headers and values, those of the re-import, and what the
refusal at the column that is gone says; ``None`` where nothing is asked for."""


@pytest.mark.parametrize("how", RENAMED)
def test_a_hidden_column_whose_header_is_another(
    server: Server, sources: Sources, how: str
) -> None:
    """It is asked for wherever its header is gone; the values only tell where it is."""
    base, new, said = RENAMED[how]
    sources.import_({"t.csv": base})
    server.curate("d", hide("t.code"))
    answer = sources.send({"t.csv": new})
    if said is None:
        assert codes(answer) == []
        return
    if how == "to one whose id another had":
        server.curate("d", hide("t.zip"))
        answer = sources.send({"t.csv": new})
        assert codes(answer) == moved("t.code", "t.zip")
    else:
        assert codes(answer) == moved("t.code")
    assert said in words(answer.json()["refusals"][0])
    assert not shows(server, SECRET)
    assert codes(sources.send({"t.csv": base})) == []
    assert not shows(server, SECRET)


def test_a_hidden_column_of_a_sheet_whose_header_is_another(
    server: Server, sources: Sources
) -> None:
    """Of two sheets of one workbook, whose cells are typed."""

    def book(name: str, header: str, *, mark: str = SECRET) -> Json:
        at = server.imports / f"{name}.xlsx"
        cells = [[str(n), f"{mark}{n % 3}", "1"] for n in range(18)]
        other = [[str(n), f"old{n % 3}", str(n)] for n in range(18)]
        sheets = [("a", [["id", "n", "m"], *other]), ("b", [["id", header, "own"], *cells])]
        at.write_bytes(build_xlsx(sheets))
        return {"source": {"path": str(at)}}

    del sources
    route = "/operator/datasets/d"
    assert server.post(f"{route}/import", book("one", "code")).status_code == 200
    server.curate("d", hide("b.code"))
    answer = server.post(f"{route}/reimport", book("one", "post"))
    assert codes(answer) == moved("b.code")
    assert "The values that it had come under [post]" in words(answer.json()["refusals"][0])
    answer = server.post(f"{route}/reimport", book("one", "post", mark="new"))
    assert codes(answer) == moved("b.code")
    said = words(answer.json()["refusals"][0])
    assert "It may be there under what the latest release had not: [post]. " in said


def test_a_hidden_column_whose_header_another_has_while_its_values_are_under_a_new_one(
    server: Server, sources: Sources
) -> None:
    """As a file that another replaced, whose rows come under a new name: the id is asked for."""
    sources.import_({"t.csv": HEADERS_OF})
    server.curate("d", hide("t.code"))
    new = {"t.csv": "tab:key,zip=old,code=new,code (old)=sec"}
    answer = sources.send(new)
    assert codes(answer) == moved("t.code")
    [refusal] = answer.json()["refusals"]
    assert (
        "is of the column [code], and here it would be of [code]. The values that it had come "
        "under [code (old)] here, so which of them is the column is not known. What is set on it "
        "would go with the id: [t.code/fields/identifier]. " in words(refusal)
    )
    # As the words have it: the column under its header, and the other under one of its own.
    assert codes(sources.send({"t.csv": "tab:key,zip=old,code=sec,own=new"})) == []
    assert not shows(server, SECRET)
    # Edited at its header its values are not elsewhere, and nothing is set on ``zip``.
    for each in ("tab:key,zip=old,code=secs,more=new", "tab:key,zip=own,code=sec,more=old"):
        assert codes(sources.send({"t.csv": each})) == []
    assert not shows(server, SECRET)


@pytest.mark.parametrize(
    "new",
    ["tab:key,zip=old,code=sec,copy=sec", "tab:key,zip=sec,code=new,own=old"],
    ids=["a copy of it beside it", "under a header that was there"],
)
def test_a_column_that_is_there_is_not_asked_for_unless_a_new_header_alone_has_its_values(
    server: Server, sources: Sources, new: str
) -> None:
    """Two limits that D476 states: columns whose values change are known by their headers."""
    sources.import_({"t.csv": HEADERS_OF})
    server.curate("d", hide("t.code"))
    assert codes(sources.send({"t.csv": new})) == []


def test_a_column_that_is_gone_is_asked_for_at_one_place(server: Server, sources: Sources) -> None:
    """Of what hides nothing, at the id of the one that has its header now, though another header
    is new as well; and of what hides, at its own."""
    sources.import_({"t.csv": "tab:key,code=old,code=sec"})
    server.curate("d", set_("t.code_2", "completeness", "partial"))
    new = {"t.csv": "tab:key,code=sec,own=new"}
    answer = sources.send(new)
    assert codes(answer) == moved("t.code")
    assert "is gone would be lost: [t.code_2/fields/completeness]" in words(
        answer.json()["refusals"][0]
    )
    server.curate("d", hide("t.code_2"))
    answer = sources.send(new)
    assert codes(answer) == moved("t.code_2")
    assert "[t.code_2/fields/completeness], [t.code_2/fields/identifier]" in words(
        answer.json()["refusals"][0]
    )


def test_a_hidden_column_without_a_value_may_be_any_that_is_new(server: Server) -> None:
    """What it is to hide comes later, so that its values tell nothing."""

    def send(route: str, header: str, mood: str = "calm") -> Any:
        at = server.imports / "t.csv"
        at.write_text(f"key,{header},mood\n" + "".join(f"{n},,{mood}\n" for n in range(18)))
        return server.post(f"/operator/datasets/d/{route}", {"source": {"path": str(at)}})

    assert send("import", "code").status_code == 200
    server.curate("d", hide("t.code"))
    answer = send("reimport", "post")
    assert codes(answer) == moved("t.code")
    assert "what the latest release had not: [post]." in words(answer.json()["refusals"][0])
    assert codes(send("reimport", "code", "glad")) == []


def test_a_column_of_a_table_that_has_moved_is_asked_for_once_that_is_said_to_be_the_same(
    server: Server, sources: Sources
) -> None:
    sources.import_({"visits.csv": HEADERS_OF})
    server.curate("d", hide("visits.code"))
    new = {"visits!.csv": "tab*:key,zip=old,post=sec"}
    assert codes(sources.send(new)) == moved("visits")
    assert codes(sources.send(new, same=["visits"])) == moved("visits.code")
    settings_: Json = {"settings": {"visits.code": ["all"]}}
    assert codes(sources.send(new, gives_up=settings_)) == moved("visits")
    assert not shows(server, SECRET)
    assert codes(sources.send(new, same=["visits"], gives_up=settings_)) == []
    assert shows(server, SECRET)


def test_a_hidden_column_stays_hidden_when_its_file_is_renamed(
    server: Server, sources: Sources
) -> None:
    """To a name that another file has, to one that none has, and with another file in its place."""
    base = {"1/Patients.csv": "old", "2/patients.csv": SECRET}
    sources.import_({"2/patients.csv": SECRET})
    server.curate("d", hide("patients.kind"))
    assert codes(sources.send(base)) == []
    for new in (
        {"1/Patients.csv": "old", "2/Patients.csv": SECRET},
        {"1/Patients.csv": "old*", "2/Patients.csv": SECRET},
        {"1/Patients.csv": "old", "2/people.csv": SECRET},
        {"1/Patients.csv": "old", "2/patients.csv": "new", "people.csv": SECRET},
    ):
        answer = sources.send(new)
        assert codes(answer) == moved("patients"), new
        assert not shows(server, SECRET)
    # Its name and its rows both others, nothing tells where it is, and it is asked for all the
    # same, as where it is left out.
    for new, there in (
        ({"1/Patients.csv": "old", "2/people.csv": f"{SECRET}*"}, "had not: [2/people.csv]. "),
        ({"1/Patients.csv": "old"}, f"{NONE} or its columns"),
    ):
        answer = sources.send(new)
        assert codes(answer) == moved("patients"), new
        assert there in words(answer.json()["refusals"][0])
        assert not shows(server, SECRET)


KEEP = (
    "To keep it where it is, send the tables that the latest release has, each under the name and "
    "at the place it had, and change no more than one of a name in one re-import. Give every other "
    "table a name of its own, whose id the latest release does not have: it comes without anything "
    "set here. "
)


THEN = (
    "What can be shown then, wherever it is now or comes back later, under any name: the values "
    "of a column that were not listed, or were read in another way. Nothing was published"
)
IN_SAME = " in same, with read as alternatives does, since it is of this source alone"
ALONE = (
    "What is set stays with that id alone then: the same values, where they come under another id "
    "too, are shown as the importer reads them. Nothing was published"
)


def test_the_words_for_a_table_or_a_column_that_has_another_name(
    server: Server, sources: Sources
) -> None:
    sources.import_({"visits.csv": VISITS, **PEOPLE})
    server.curate("d", hide("visits.kind"), {"op": "confirm", "descriptor": "rel:visits.who"})
    latest = server.store.latest("d").manifest
    [refusal] = sources.send({"in/seen.csv": VISITS, **PEOPLE}).json()["refusals"]
    assert words(refusal) == (
        "The release this replaces has the table [visits], from [visits.csv], and the re-import "
        "has none of that id. The same rows come from [in/seen.csv], which would have the id "
        "[seen]. What is set on it or its columns, or names them, would be left behind: "
        f"[rel:visits.who], [visits.kind/fields/identifier]. {KEEP}To publish without what is set, "
        f"name [visits] in gives_up.settings with all, and as expected [{latest}]. What can be "
        "shown then, wherever it is now or comes back later, under any name: the values of a "
        "column that were not listed, or were read in another way; counts over tables "
        "that were not joined, or were joined in another way. Nothing was published"
    )
    renamed = VISITS.replace("kind", "sort")
    [refusal] = sources.send({"visits.csv": renamed, **PEOPLE}).json()["refusals"]
    assert words(refusal) == (
        "In the release this replaces, the id [visits.kind] is of the column [kind], and the "
        "re-import has none of that id. The values that it had come under [sort]. What is set on "
        "it, or names it, would be left behind: [visits.kind/fields/identifier]. To keep it where "
        "it is, send the columns that the latest release has, each under the header it had. To "
        "publish without what is set, name [visits.kind] in gives_up.settings with all, and as "
        f"expected [{latest}]. {THEN}"
    )
    gone = VISITS.replace(",kind", "")
    [refusal] = sources.send({"visits.csv": gone, **PEOPLE}).json()["refusals"]
    assert words(refusal) == (
        "In the release this replaces, the id [visits.kind] is of the column [kind], and the "
        f"re-import {NONE}, or names it, would be left behind: "
        "[visits.kind/fields/identifier]. To keep it where it is, send the columns that the latest "
        "release has, each under the header it had. To publish without what is set, name "
        f"[visits.kind] in gives_up.settings with all, and as expected [{latest}]. {THEN}"
    )


# --- Each way in which an id goes to another -----------------------------------------------------

P = "\u60a3"
LONG = "p" * 64
WAYS: dict[str, tuple[Source, list[str], Source, list[str], Source]] = {
    # The release, what is hidden there, a source, what is asked for, and a source made as the
    # refusal says. A table whose name another has too is told by its rows.
    "one more of a name": (
        {"patients.csv": SECRET},
        ["patients.kind"],
        {"backup/patients.csv": "new", "patients.csv": f"{SECRET}*"},
        ["patients"],
        {"new.csv": "new", "patients.csv": f"{SECRET}*"},
    ),
    "one fewer of a name": (
        {"a/visits.csv": "old", "b/visits.csv": SECRET},
        ["visits_2.kind"],
        {"b/visits.csv": f"{SECRET}*"},
        ["visits_2"],
        {"a/visits.csv": "old", "b/visits.csv": f"{SECRET}"},
    ),
    "another case, and the old one under another name": (
        {"Patients.csv": SECRET},
        ["patients.kind"],
        {"patients.csv": "new", "Patients (1).csv": SECRET},
        ["patients"],
        {"patients.csv": "new", "Patients.csv": f"{SECRET}*"},
    ),
    "a real suffix that a second one takes": (
        {"patients_2.csv": SECRET, "x/patients.csv": "old"},
        ["patients_2.kind"],
        {"x/patients.csv": "old", "y/patients.csv": "new", "saved.csv": SECRET},
        ["patients_2"],
        {"x/patients.csv": "old", "y/patients.csv": "new", "patients_2.csv": f"{SECRET}*"},
    ),
    "a name that is a real suffix of another": (
        {"A 2.csv": SECRET},
        ["a_2.kind"],
        {"a_2.csv": "new", "b.csv": SECRET},
        ["a_2"],
        {"a_2.csv": "new", "A 2.csv": SECRET},
    ),
    "no Latin letter": (
        {"\u60a3\u8005.csv": SECRET},
        ["t_2.kind"],
        {"\u533b\u9662.csv": "new", "\u60a3\u8005\u540d.csv": SECRET},
        ["t_2"],
        {"\u533b\u9662.csv": "new", "\u60a3\u8005.csv": SECRET},
    ),
    "a file that another replaced, its rows under a new name": (
        {"a.csv": SECRET},
        ["a.kind"],
        {"a.csv": "new", "b.csv": SECRET},
        ["a"],
        {"a.csv": f"{SECRET}*", "b.csv": "new"},
    ),
    "a full refresh under the same headers": (
        {f"1/{P}.csv": "old", f"2/{P}.csv": SECRET},
        ["t_2.kind"],
        {f"1/{P}.csv": f"{SECRET}*", f"2/{P}.csv": "old*"},
        ["t_2"],
        {f"1/{P}.csv": "old*", f"2/{P}.csv": SECRET},
    ),
    "every file gains a column": (
        {"1/a.csv": f"{SECRET}:key,kind", "2/a.csv": "old:key,kind,ward"},
        ["a.kind"],
        {"1/a.csv": f"{SECRET}:key,kind,ward", "2/a.csv": "old:key,kind,ward,visit"},
        ["a"],
        {"1/a.csv": f"{SECRET}:key,kind", "2/a.csv": "old:key,kind,ward,visit"},
    ),
    "one gone and one with a new header": (
        {"1/a.csv": f"{SECRET}:key,kind", "2/a.csv": "old:key,kind,ward"},
        ["a.kind"],
        {"1/a.csv": f"{SECRET}:key,kind,ward"},
        ["a"],
        {"1/a.csv": f"{SECRET}:key,kind", "2/a.csv": "old:key,kind,ward,visit"},
    ),
    "equal files, and one fewer of them": (
        {"1/a.csv": "bay", "2/a.csv": SECRET, "3/a.csv": SECRET, "4/a.csv": "oak"},
        ["a_2.kind", "a_3.kind"],
        {"0/a.csv": "oak", "2/a.csv": SECRET},
        ["a_2", "a_3"],
        {"1/a.csv": "bay", "2/a.csv": SECRET, "3/a.csv": SECRET, "4/a.csv": "oak*"},
    ),
    "one more column of a header": (
        {"t.csv": f"tab:key,code={SECRET}"},
        ["t.code"],
        {"t.csv": f"tab:key,code=new,code={SECRET}"},
        ["t.code"],
        {"t.csv": f"tab:key,code={SECRET},other=new"},
    ),
    "another column in its place": (
        {"t.csv": f"tab:key,\u0438\u043d\u0434\u0435\u043a\u0441={SECRET}"},
        ["t.c_2"],
        {
            "t.csv": "tab:key,\u0433\u043e\u0440\u043e\u0434=new,\u043f\u043e\u0447\u0442"
            f"\u0430={SECRET}"
        },
        ["t.c_2"],
        {
            "t.csv": f"tab:key,\u0438\u043d\u0434\u0435\u043a\u0441={SECRET},"
            "\u0433\u043e\u0440\u043e\u0434=new"
        },
    ),
    "a header that is cut": (
        {"t.csv": f"tab:key,{LONG}a={SECRET}"},
        [f"t.{LONG}"],
        {"t.csv": f"tab:key,{LONG}b=new,{LONG}c={SECRET}"},
        [f"t.{LONG}"],
        {"t.csv": f"tab:key,{LONG}a={SECRET},own=new"},
    ),
}


SAID = {
    "a full refresh under the same headers",
    "every file gains a column",
    "one gone and one with a new header",
    "equal files, and one fewer of them",
}
"""Where one of several of a name has changed in an archive."""


@pytest.mark.parametrize("way", WAYS)
def test_what_is_hidden_stays_hidden_or_the_re_import_asks(
    server: Server, sources: Sources, way: str
) -> None:
    base, hidden, new, ids, kept = WAYS[way]
    sources.import_(base)
    assert shows(server, SECRET)
    server.curate("d", *map(hide, hidden))
    assert not shows(server, SECRET)
    label = server.store.latest("d").label
    asked = codes(sources.send(new))
    assert asked == moved(*ids)
    assert server.store.latest("d").label == label
    # The source as the words have it: what was hidden stays so. In an archive no place tells which
    # of a name is which, so that where one has changed, the others that are set on are asked for
    # still, and they are the same: it is what they are here.
    asked = codes(answer := sources.send(kept))
    if asked:
        names = [path.removeprefix("/descriptors/") for _, path in asked]
        assert way in SAID
        assert {*names} <= {each.partition(".")[0] for each in hidden}
        answer = sources.send(kept, same=names)
    assert answer.status_code == 200, answer.text
    assert not shows(server, SECRET)


def test_files_that_go_one_at_a_time_leave_what_is_hidden(server: Server, sources: Sources) -> None:
    """The way on where both are to go: "no more than one of a name in one re-import"."""
    files = {"1/a.csv": "bay", "2/a.csv": SECRET, "3/a.csv": SECRET, "4/a.csv": "oak"}
    sources.import_(files)
    server.curate("d", hide("a_2.kind"), hide("a_3.kind"))
    del files["3/a.csv"]
    assert codes(sources.send(files)) == moved("a_2", "a_3")
    given: Json = {"same": ["a_2"], "gives_up": {"settings": {"a_3": ["all"]}}}
    assert codes(sources.send(files, **given)) == []
    del files["1/a.csv"]
    assert codes(sources.send(files)) == []
    assert not shows(server, SECRET)


@pytest.mark.parametrize("archive", [True, False], ids=["an archive", "a folder"])
@pytest.mark.parametrize("setting", ["identifier", "withhold_under_k"])
def test_an_update_beside_a_copy_of_the_old_rows(
    server: Server, sources: Sources, setting: str, archive: bool
) -> None:
    """The id goes with the old rows, which are a copy now, and the update comes under a further id.
    Both kinds of setting ask, and with the copy left out, as the words say, what was hidden stays
    hidden; where the release records the place, nothing more is asked for then."""
    at, other, copy = ("1/a.csv", "2/a.csv", "3/a.csv") if archive else ("a.csv", "a.tsv", "a.txt")
    base = {at: f"key:key,kind={SECRET}", other: "old"}
    # The key's cells are the update's own, so that the two files differ.
    update = {at: f"key*:key,kind={SECRET}", other: "old"}
    sources.import_(base, archive=archive)
    hidden = "a" if setting == "withhold_under_k" else "a.kind"
    server.curate("d", set_(hidden, setting))
    assert not shows(server, SECRET)
    answer = sources.send({**update, copy: base[at]}, archive=archive)
    if setting == "identifier":
        assert codes(answer) == moved("a")
        said = words(answer.json()["refusals"][0])
        assert f"[{at}] has that name and other rows" in said
        assert "leave that copy out" in said
    else:
        assert codes(answer) == lost("a_3")
        said = words(answer.json()["refusals"][0])
        assert f"has its rows as they were, from [{copy}], and another table of its name" in said
        assert ("The withheld table is not where it was" in said) is not archive
        assert "leave that copy out" in said
        assert "name it in gives_up.tables" in said
    answer = sources.send(update, archive=archive)
    if archive:
        assert codes(answer) == moved("a")
        answer = sources.send(update, archive=archive, same=["a"])
    assert answer.status_code == 200, answer.text
    assert not shows(server, SECRET)


# --- What a request says --------------------------------------------------------------------------


def test_same_names_exactly_what_is_asked_for(server: Server, sources: Sources) -> None:
    sources.import_({"visits.csv": SECRET, "seen.csv": "own"})
    server.curate("d", hide("visits.kind"))
    new = {"visits!.csv": f"{SECRET}*", "seen.csv": "own*"}
    first = server.store.latest("d")
    wrong = {
        ("seen",): ["/same/0"],
        ("visits", "seen", "gone.kind"): ["/same/1", "/same/2"],
        # What is on a column of it is asked for by the table, which has moved.
        ("visits.kind",): ["/same/0"],
    }
    for given, places in wrong.items():
        found = codes(sources.send(new, same=[*given]))
        expected = [("INVALID_VALUE", place) for place in places]
        assert found == (moved("visits") if "visits" not in given else []) + expected
    twice = codes(sources.send(new, same=["visits", "visits"]))
    assert [path for _, path in twice] == ["/same/1"]
    assert [path for _, path in codes(sources.send(new, same=["a b"]))] == ["/same/0"]
    refused = server.post("/operator/datasets/e/import", {**sources.write(new), "same": []})
    assert codes(refused) == [("UNKNOWN_MEMBER", "/same")]
    assert server.store.latest("d") == first
    body, post = sources.write(new), partial(server.post, "/operator/datasets/d/reimport")
    said: Json = {"same": ["visits"], "read": reading(post(body).json()["refusals"])}
    answer = post({**body, **said, "expected": first.manifest})
    assert answer.status_code == 200, answer.text
    assert not shows(server, SECRET)
    # The word is of that re-import alone: once more it changes nothing.
    again = post({**body, **said, "expected": server.store.latest("d").manifest})
    assert codes(again) == [("NO_CHANGE", None)]
    rows = server.store.db.connection.execute(
        "SELECT detail FROM audit WHERE action = 'reimport' ORDER BY id"
    ).fetchall()
    assert [json.loads(detail).get("same") for (detail,) in rows] == [["visits"]]


def test_gives_up_names_no_id_for_what_is_not_a_withheld_table_s_setting(
    server: Server, sources: Sources
) -> None:
    """An ``identifier`` cannot be given up, though another table is withheld."""
    sources.import_({"visits.csv": SECRET, "seen.csv": "own"})
    server.curate("d", hide("visits.kind"), set_("seen", "withhold_under_k"))
    new = {"visits!.csv": f"{SECRET}*", "seen.csv": "own*"}
    given_up = codes(sources.send(new, gives_up={"tables": ["visits"]}))
    assert given_up == [*moved("visits"), ("INVALID_VALUE", "/gives_up/tables/0")]


def test_same_of_a_table_covers_the_columns_whose_headers_tell_them(
    server: Server, sources: Sources
) -> None:
    """The table is said to be the same: a column of one header needs no word of its own, and one
    whose header came twice does."""
    sources.import_({"visits.csv": "tab:key,kind=sec,code=cod"})
    server.curate("d", hide("visits.kind"), hide("visits.code"))
    new = {"visits!.csv": "tab*:key,code=new,kind=sec,code=cod"}
    assert codes(sources.send(new)) == moved("visits", "visits.code")
    assert codes(sources.send(new, same=["visits"])) == moved("visits.code")
    assert codes(sources.send(new, same=["visits.code"])) == moved("visits")
    # ``code`` is the new column's id now, and the old one's values would be shown: one word of the
    # operator's more, and it is not true.
    kept = {"visits.csv": "tab*:key,kind=sec,code=cod,more=new"}
    assert codes(sources.send(kept)) == []
    assert not shows(server, SECRET)
    assert not shows(server, "cod")


def test_a_setting_that_is_given_up_answers_for_nothing_else_on_the_id(
    server: Server, sources: Sources
) -> None:
    """The table is withheld and has an identifier; another takes its id, and its rows come under a
    further one. Each of the two answers for its own, in one answer or in two, and the identifier is
    given to no other table without the operator's word."""
    base = {"visits.csv": SECRET, "seen.csv": "own"}
    new = {"visits!.csv": "new", "visits (1).csv": SECRET, "seen.csv": "own*"}
    sources.import_(base)
    server.curate("d", set_("visits", "withhold_under_k"))

    def send(*tables: str, **given: Any) -> list[tuple[str, str]]:
        return codes(sources.send(new, gives_up={"tables": [*tables]}, **given))

    assert send() == moved("visits") + lost("visits_1")
    assert send("visits_1") == moved("visits")
    assert send("visits") == lost("visits_1")
    assert send("seen", "visits", "visits_1") == [("INVALID_VALUE", "/gives_up/tables/0")]
    server.curate("d", hide("visits.kind"))
    assert send("visits", "visits_1") == moved("visits")
    assert send("visits") == moved("visits") + lost("visits_1")
    given_up: Json = {"gives_up": {"tables": ["visits", "visits_1"]}}
    cases: list[tuple[Json, bool]] = [({}, True), (given_up, False)]
    for given, listed in cases:
        said = words(sources.send(new, **given).json()["refusals"][0])
        assert "[visits.kind/fields/identifier]" in said
        assert ("[visits/fields/withhold_under_k]" in said) is listed
    # Said to be the same, it keeps its setting, which is not given up then.
    assert ("INVALID_VALUE", "/gives_up/tables/0") in send("visits", "visits_1", same=["visits"])
    assert not shows(server, SECRET)
    # Without the identifier, which a session takes off, no word is needed that is not true.
    latest = {"visits.csv": f"{SECRET}*", "seen.csv": "own*", "own.csv": "new"}
    assert codes(sources.send(latest)) == []
    assert not shows(server, SECRET)


def test_a_setting_given_up_shows_the_rows_of_the_tables_named_and_of_no_other(
    server: Server, sources: Sources
) -> None:
    sources.import_({"visits.csv": SECRET, "seen.csv": "own"})
    server.curate("d", set_("visits", "withhold_under_k"))
    new = {"visits!.csv": "new", "visits (1).csv": SECRET, "seen.csv": "own*"}
    answer = sources.send(new, gives_up={"tables": ["visits", "visits_1"]})
    assert answer.status_code == 200, answer.text
    assert descriptors(server)["visits"].fields.withhold_under_k is True
    assert (shows(server, SECRET), shows(server, "new"), shows(server, "own")) == (
        True,
        False,
        True,
    )


@pytest.mark.parametrize("word", ["visits", "same"])
def test_an_erased_word_leaves_the_ids_that_were_said_to_be_the_same(
    server: Server, sources: Sources, word: str
) -> None:
    """Ids of a release's tables and columns hold no person's data, as the tables given up do not;
    nor does the member's name go, where a person's key is that word."""

    def send(route: str, source: Source, people: Sequence[str], **said: JsonValue) -> None:
        body = sources.write(source)
        if "same" in said:
            body["expected"] = server.store.latest("d").manifest
        with zipfile.ZipFile(body["source"]["path"], "a") as archive:
            archive.writestr("people.csv", "\n".join(["pat,town", *people, ""]))
        answer = sent(partial(server.post, f"/operator/datasets/d/{route}"), {**body, **said})
        assert answer.status_code == 200, answer.text

    everybody = [f"{pat},{town}" for pat, town in (("visits", "x"), ("same", "y"), ("elm", "x"))]
    send("import", {"visits.csv": SECRET}, everybody)
    server.curate("d", hide("visits.kind"))
    send("reimport", {"visits!.csv": f"{SECRET}*"}, everybody, same=["visits"])
    send("reimport", {"visits!.csv": f"{SECRET}*"}, everybody[2:])
    erased = server.post("/operator/datasets/d/erase", {"table": "people", "key": [word]})
    assert erased.status_code == 200, erased.text
    rows = server.store.db.connection.execute(
        "SELECT detail FROM audit WHERE action = 'reimport' ORDER BY id DESC LIMIT 2"
    ).fetchall()
    assert [json.loads(detail).get("same") for (detail,) in rows] == [None, ["visits"]]


def test_the_words_of_a_refusal(server: Server, sources: Sources) -> None:
    sources.import_({"visits.csv": "tab:key,kind=sec,code=cod"})
    server.curate("d", hide("visits.kind"), set_("visits", "withhold_under_k"))
    server.curate("d", {"op": "remove", "descriptor": "visits.code", "pointer": "/fields/datatype"})
    answer = sources.send({"visits!.csv": "new:key,kind,code"})
    [table] = [each for each in answer.json()["refusals"] if each["code"] == "CURATION_MOVED"]
    latest = server.store.latest("d").manifest
    assert words(table) == (
        "In the release this replaces, the id [visits] is of the table [visits.csv], and here it "
        "would be of [visits!.csv]. Nothing tells that it is the same table. What is set on it "
        "would go with the id: [visits/fields/withhold_under_k], [visits.kind/fields/identifier], "
        f"[visits.code/fields/datatype] (removed). {KEEP}To let the setting withhold_under_k alone "
        "go to the other table, name [visits] in gives_up.tables. If it is the same table, name "
        f"[visits]{IN_SAME}, and as expected [{latest}]. {ALONE}"
    )
    answer = sources.send({"visits.csv": "tab*:key,kind=new,kind=sec,code=cod"})
    [column] = answer.json()["refusals"]
    assert words(column) == (
        "In the release this replaces, the id [visits.kind] is of the column [kind], and here it "
        "would be of [kind]. Columns of one header are told apart by their order alone, and their "
        "number or their order among the columns that both have is another. What is set on it "
        "would go with the id: [visits.kind/fields/identifier]. To keep it where it is, send the "
        "columns that the latest release has, each under the header and in the order it had, with "
        "an empty one for one that is gone, and give every other column a header of its own, whose"
        " id the latest release does not have: it comes without anything set here. If it is the "
        f"same column, name [visits.kind]{IN_SAME}, and as expected [{latest}]. {ALONE}"
    )


WHY = {
    "a month's file that the next one replaces": (
        {"current.csv": SECRET, "previous.csv": "old"},
        "current.kind",
        {"current.csv": "new", "previous.csv": SECRET},
        "the id [current] is of the table [current.csv], and here it would be of other rows from "
        "there. The rows that it had come from [previous.csv] here, which would have the id "
        "[previous], so which of the two is the table is not known. ",
    ),
    "and one that had these rows before too": (
        {"a.csv": SECRET, "b.csv": SECRET},
        "b.kind",
        {"a.csv": SECRET, "b.csv": "new", "c.csv": SECRET},
        "The rows that it had come from [c.csv] here, which would have the id [c], ",
    ),
    "equal files, and one fewer": (
        {"1/a.csv": SECRET, "2/a.csv": SECRET},
        "a.kind",
        {"1/a.csv": SECRET},
        "Other tables of that name had the same rows, and fewer have them now, so it is not known "
        "which of them this is. ",
    ),
    "one of several of a name": (
        {"1/a.csv": "old", "2/a.csv": SECRET},
        "a_2.kind",
        {"1/a.csv": "old", "2/a.csv": "new", "3/a.csv": "own"},
        "That release has [2] of the name [a] and this source [3], and neither the rows nor the "
        "place tells that it is the same one. ",
    ),
    "one more column without a header": (
        {"t.csv": f"tab:key,={SECRET}"},
        "t.c_2",
        {"t.csv": f"tab:key,=new,={SECRET}"},
        "the id [t.c_2] is of the column without a header, and here it would be of one without a "
        "header. The values that it had come under one without a header here, so which of them is "
        "the column is not known. ",
    ),
    "one more column of a header, and its own edited": (
        {"t.csv": f"tab:key,code={SECRET}"},
        "t.code",
        {"t.csv": "tab:key,code=new,code=more"},
        "and here it would be of [code]. Columns of one header are told apart by their order alone",
    ),
}


@pytest.mark.parametrize("why", WHY)
def test_the_words_say_why_an_id_is_not_known(server: Server, sources: Sources, why: str) -> None:
    base, column, new, said = WHY[why]
    sources.import_(base)
    server.curate("d", hide(column))
    found = {each["path"]: words(each) for each in sources.send(new).json()["refusals"]}
    asked = {f"/descriptors/{column}", f"/descriptors/{column.partition('.')[0]}"} & found.keys()
    assert said in found[asked.pop()]


def test_what_names_both_the_id_that_is_gone_and_the_one_that_moved_is_listed_at_each(
    server: Server, sources: Sources
) -> None:
    """Once at each: ``same`` for the one says nothing of the other."""
    sources.import_({"1/visits.csv": VISITS, "2/visits.csv": "pat:key"})
    server.curate(
        "d",
        set_("visits_2", "primary_key", ["key"]),
        {"op": "confirm", "descriptor": "rel:visits.who"},
    )
    answer = sources.send({"2/visits.csv": "pat*:key"})
    assert codes(answer) == moved("visits", "visits_2")
    here, gone = map(words, answer.json()["refusals"])
    assert here.count("[rel:visits.who]") == gone.count("[rel:visits.who]") == 1
    assert "would go with the id: [rel:visits.who]. " in here
    assert "left behind: [rel:visits.who], [visits_2/fields/primary_key]. " in gone


def test_a_refusal_lists_the_first_of_what_is_set_and_how_many_more(
    server: Server, sources: Sources
) -> None:
    headers = [f"c{n}" for n in range(8)]
    sources.import_({"visits.csv": f"tab:key,{','.join(headers)}"})
    server.curate("d", *(hide(f"visits.{each}") for each in headers))
    [refusal] = sources.send({"visits!.csv": "new"}).json()["refusals"]
    said = words(refusal)
    assert "[visits.c4/fields/identifier] and [3] more. " in said
    assert "visits.c5" not in said


def test_what_was_set_on_a_table_that_is_gone_is_asked_for_at_the_id_it_may_have(
    server: Server, sources: Sources
) -> None:
    """Of two of a name the second has something set and the first is gone: the second's id is gone,
    and the first's is of a table that may be the second. Of what hides, the second's own id is
    asked for."""
    sources.import_({"a/visits.csv": "old", "b/visits.csv": SECRET})
    server.curate("d", set_("visits_2", "grain", "one visit"))
    new = {"b/visits.csv": f"{SECRET}*"}
    answer = sources.send(new)
    assert codes(answer) == moved("visits")
    said = words(answer.json()["refusals"][0])
    assert (
        "What is set on what had this one's name and is gone would be lost: "
        "[visits_2/fields/grain]. " in said
    )
    assert "would go with the id" not in said
    server.curate("d", hide("visits_2.kind"))
    answer = sources.send(new)
    assert codes(answer) == moved("visits_2")
    said = words(answer.json()["refusals"][0])
    assert "[visits_2/fields/grain], [visits_2.kind/fields/identifier]. " in said
    assert "what the latest release had not: [b/visits.csv]. " in said


def test_an_answer_is_of_the_release_that_asked(server: Server, sources: Sources) -> None:
    """Of an archive one of whose files is hidden, the same ids are asked about each time, so the
    same words would fit another source: they are refused once anything was published, and without a
    release, before the source is read."""
    sources.import_({"1/visits.csv": SECRET, "2/visits.csv": "old", "t.csv": HEADERS_OF})
    server.curate("d", hide("visits.kind"), hide("t.code"))
    asked = server.store.latest("d").manifest
    new = {"1/visits.csv": f"{SECRET}*", "2/visits.csv": "old", "t.csv": HEADERS_OF}
    said: Json = {"same": ["visits"]}
    left: Json = {"gives_up": {"settings": {"t.code": ["all"]}}}
    for given in (said, left):
        answer = sources.send(new, **given, expected=None)
        assert codes(answer) == [("INVALID_VALUE", "/expected")]
        assert f"The latest is now [{asked}]" in words(answer.json()["refusals"][0])
        damaged = server.imports / "damaged.zip"
        damaged.write_bytes(b"no archive")
        unread = {"source": {"path": str(damaged)}, **given}
        answer = server.post("/operator/datasets/d/reimport", unread)
        assert codes(answer) == [("INVALID_VALUE", "/expected")]
    assert codes(sources.send(new, **said, expected=asked)) == []
    exchanged = {"1/visits.csv": "own", "2/visits.csv": f"{SECRET}**", "t.csv": HEADERS_OF}
    assert codes(sources.send(exchanged, **said, expected=asked)) == [("CONFLICT", None)]
    assert codes(sources.send(exchanged)) == moved("visits")
    assert not shows(server, SECRET)


def test_settings_names_exactly_what_is_asked_for(server: Server, sources: Sources) -> None:
    sources.import_({"visits.csv": SECRET, "t.csv": HEADERS_OF})
    server.curate("d", hide("visits.kind"), hide("t.code"))
    new = {"seen.csv": SECRET, "t.csv": "tab:key,zip=old,post=sec"}

    def send(*ids: str) -> list[tuple[str, str]]:
        return codes(sources.send(new, gives_up={"settings": {each: ["all"] for each in ids}}))

    def unasked(*places: str) -> list[tuple[str, str]]:
        return [("INVALID_VALUE", f"/gives_up/settings/{place}") for place in places]

    assert send() == moved("t.code", "visits")
    assert send("visits") == moved("t.code")
    assert send("t.code") == moved("visits")
    # What is on a column of it is asked for by the table that is gone.
    assert send("t", "visits", "visits.kind", "seen", "t.code") == unasked(
        "seen", "t", "visits.kind"
    )
    assert [path for _, path in send("a b")] == ["/gives_up/settings/a b"]
    for ended, code in ((["all", "all"], "DUPLICATE_ENTRY"), (["fields"], "INVALID_VALUE")):
        twice = codes(sources.send(new, gives_up={"settings": {"visits": ended}}))
        assert twice == [(code, f"/gives_up/settings/visits/{len(ended) - 1}")]
    assert codes(sources.send(new, gives_up={"settings": {"visits": []}})) != []
    # Of an id that is gone all is given up, and no field of it alone.
    fields = {"visits": ["/fields/primary_key"], "t.code": ["/fields/datatype"]}
    assert codes(sources.send(new, gives_up={"settings": fields})) == moved("t.code", "visits")
    assert send("visits", "t.code") == []
    assert send("visits", "t.code") == unasked("t.code", "visits")
    rows = server.store.db.connection.execute(
        "SELECT detail FROM audit WHERE action = 'reimport' ORDER BY id"
    ).fetchall()
    given_up = {
        "tables": [],
        "disclosure": False,
        "settings": {"visits": ["all"], "t.code": ["all"]},
    }
    assert [json.loads(detail).get("gives_up") for (detail,) in rows] == [given_up]


def test_settings_give_up_no_table_that_is_withheld(server: Server, sources: Sources) -> None:
    """Of a table that is withheld and has an identifier each is asked for, and neither answers for
    the other: its rows are shown for ``gives_up.tables`` alone (D472)."""
    sources.import_({"visits.csv": SECRET, "t.csv": "tab"})
    server.curate("d", hide("visits.kind"), set_("visits", "withhold_under_k"))
    new = {"seen.csv": SECRET, "t.csv": "tab"}
    tables, settings_ = {"tables": ["seen", "visits"]}, {"settings": {"visits": ["all"]}}
    asked = sources.send(new)
    assert codes(asked) == [*lost("seen"), *moved("visits"), *lost("visits")]
    assert "withhold_under_k" not in words(asked.json()["refusals"][1])
    assert codes(sources.send(new, gives_up=settings_)) == lost("seen", "visits")
    assert codes(sources.send(new, gives_up=tables)) == moved("visits")
    assert not shows(server, SECRET)
    assert codes(sources.send(new, gives_up={**tables, **settings_})) == []


# --- The CLI --------------------------------------------------------------------------------------


def command(err: str, *, keeps: bool = False) -> list[str]:
    """The command that a refusal prints and that gives up what is asked for, or, with ``keeps``,
    the one that keeps what can be, as a shell reads it, without ``aibi`` itself."""
    lines = [each for each in err.splitlines() if each.startswith("    aibi ")]
    assert len(lines) in ((2,) if keeps else (1, 2))
    return shlex.split(lines[0 if keeps else -1])[1:]


def test_the_cli_prints_the_whole_command_that_answers_and_it_runs_once(
    server: Server, sources: Sources, run_cli: Cli
) -> None:
    sources.import_({"visits.csv": "tab:key,kind=sec,code=cod", "t.csv": HEADERS_OF})
    server.curate("d", hide("visits.kind"), hide("visits.code"), hide("t.code"))
    source = {"visits!.csv": "tab*:key,code=new,kind=sec,code=cod", "t.csv": HEADERS_OF}
    source["t.csv"] = source["t.csv"].replace("code", "post")
    path = sources.write(source)["source"]["path"]
    latest = server.store.latest("d").manifest
    refused = run_cli("reimport", "d", path)
    assert refused.code != 0
    asked = server.post("/operator/datasets/d/reimport", {"source": {"path": path}})
    read = reading(asked.json()["refusals"])
    assert read is not None
    assert command(refused.err) == [
        *("--server", BASE_URL, "--operator", ADA),
        *("reimport", f"--expected={latest}", f"--read={read}", "--same=visits"),
        *("--same=visits.code", "--gives-up-settings=t.code", "--", "d", path),
    ]
    assert (
        "This says that every id after --same is of the same table or column still, of the source "
        "that was asked about alone (its values are shown where they come under another id too), "
        "and gives up every field after --gives-up-settings, and all of an id that stands alone, "
        "so that what it hid can be shown, now or in a later release, for the release that "
        "--expected names alone:\n" in refused.err
    )
    assert "it does not give up" not in refused.err
    # What was given and is asked for stays in it, and what is not goes.
    some = run_cli(
        *("reimport", "d", path, "--expected", latest, "--same", "seen", "--same", "visits.code"),
        *("--gives-up-settings", "t.code", "--gives-up-settings", "t.zip"),
    )
    assert sorted(command(some.err)) == sorted(command(refused.err))
    done = run_cli(*command(refused.err))
    assert done.code == 0, done.err
    assert (
        "said to be the same still, of the source that --read names: visits, visits.code"
        in done.out
    )
    assert "given up, as asked: what was set, on t.code" in done.out
    again = run_cli(*command(refused.err))
    assert again.code != 0
    assert "CONFLICT" in again.err
    assert "    aibi " not in again.err


def test_the_command_keeps_what_was_given_and_quotes_it(
    server: Server, sources: Sources, run_cli: Cli, tmp_path: Path
) -> None:
    sources.import_({"visits.csv": SECRET, "seen.csv": "own"})
    server.curate("d", hide("visits.kind"), set_("seen", "withhold_under_k"))
    written = Path(sources.write({"p.csv": SECRET, "q.csv": "own"})["source"]["path"])
    file = tmp_path / "a b;c.zip"
    file.write_bytes(written.read_bytes())
    by = ("--operator", "Grace Hopper")
    refused = run_cli(*by, "reimport", "d", str(file), "--upload", "--gives-up", "seen")
    assert "This gives up every field after --gives-up-settings, and all of an id" in refused.err
    found = command(refused.err)
    assert found[:7] == ["--server", BASE_URL, *by, "reimport", "--upload", "--gives-up=seen"]
    assert found[-3:] == ["--", "d", str(file)]
    assert "What else is refused above it does not give up." in refused.err
    assert run_cli(*found[:5], "--gives-up", "q", *found[5:]).code == 0
    odd = tmp_path / "a\u202e\x9b'\\.zip"
    odd.write_bytes(written.read_bytes())
    server.curate("d", hide("p.kind"))
    file.write_bytes(Path(sources.write({"visits.csv": SECRET})["source"]["path"]).read_bytes())
    odd.write_bytes(file.read_bytes())
    given = ("reimport", "d", str(odd), "--upload")
    refused = run_cli(*given)
    # A path that no terminal shows as it is: no command, but what to add to the one that was run.
    assert "    aibi " not in refused.err
    assert "\u202e" not in refused.err
    assert "\x9b" not in refused.err
    same = "    the same command, with "
    [line] = [each for each in refused.err.splitlines() if each.startswith(same)]
    assert run_cli(*given, *line.removeprefix(same).split()).code == 0
