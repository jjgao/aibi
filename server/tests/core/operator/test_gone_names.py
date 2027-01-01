"""What names a table or a column that is gone, where the refusal says that may be, what that costs,
and what the CLI says once it is published (SPEC D476).

Mutants: a key, or another field that names what is gone, carried still, or ended where nobody is
asked; a relationship of which one field is the operator's and another the importer's; the source of
a table read for each column, or read where no other table is new; what the request says is the same
left out of the words; a line of the CLI's left out, or printed of nothing."""

import itertools
import zipfile
from collections import Counter
from collections.abc import Mapping
from functools import partial
from typing import Any

import pytest
from tests.core.importers.asking import others, sent
from tests.core.operator.harness import AIBI, Cli
from tests.core.operator.test_curation_moved import (
    OTHERS,
    codes,
    descriptors,
    hide,
    moved,
    set_,
    words,
)

Json = dict[str, Any]
Server = Any
Files = Mapping[str, Mapping[str, tuple[str, int]]]
"""By path and header, a column's mark, and how many values it has."""
ROWS = 18


class Archives:
    """The sources of one test, each an archive of files."""

    def __init__(self, server: Server) -> None:
        self.server = server
        self.turns = itertools.count(1)

    def write(self, files: Files, *, edited: str = "") -> Json:
        """``edited``, the path of a file that has one row more."""
        at = self.server.imports / f"source{next(self.turns)}.zip"
        found: dict[str, str] = {}
        for path, columns in files.items():
            rows = [
                ",".join(f"{mark}{row % count}" for mark, count in columns.values())
                for row in range(ROWS + (path == edited))
            ]
            found[path] = "\n".join([",".join(columns), *rows, ""])
        with zipfile.ZipFile(at, "w") as written:
            for path, content in found.items():
                written.writestr(path, content)
        return {"source": {"path": str(at)}}

    def import_(self, files: Files) -> None:
        answer = self.server.post("/operator/datasets/d/import", self.write(files))
        assert answer.status_code == 200, answer.text

    def send(self, files: Files, *, edited: str = "", **given: Any) -> Any:
        if given:
            given["expected"] = self.server.store.latest("d").manifest
        body = {**self.write(files, edited=edited), **given}
        return sent(partial(self.server.post, "/operator/datasets/d/reimport"), body)


@pytest.fixture
def archives(server: Server) -> Archives:
    return Archives(server)


# --- What names something that is gone -----------------------------------------------------------

PEOPLE = {"pid": ("p", 40), "mrn": ("p", 40), "kind": ("k", 3)}
"""``mrn`` has the values of ``pid``, so that each can be the key."""
VISITS = {"vid": ("v", 40), "pid": ("p", 9)}
NAMING: dict[str, tuple[str, str, list[Json]]] = {
    "a key": ("people", "primary_key", [set_("people", "primary_key", ["mrn"])]),
    "a key of two": ("people", "primary_key", [set_("people", "primary_key", ["pid", "mrn"])]),
    "a relationship's end": (
        "rel:visits.pid",
        "parent_columns",
        [
            set_("people", "primary_key", ["mrn"]),
            set_("rel:visits.pid", "parent_columns", ["mrn"]),
        ],
    ),
}


@pytest.mark.parametrize("what", NAMING)
@pytest.mark.parametrize("header", ["number", None])
def test_what_names_a_column_that_is_gone_is_given_up_with_it(
    server: Server, archives: Archives, what: str, header: str | None
) -> None:
    """A key of an operator's, and what else the importer infers too, is asked for at the column
    that it names, and is then as the importer has it."""
    who, field, edits = NAMING[what]

    def value() -> Any:
        return getattr(descriptors(server)[who].fields, field)

    # A relationship leads to the key, and would have to go with it.
    visits = {"visits.csv": VISITS} if who.startswith("rel:") else {}
    archives.import_({"people.csv": PEOPLE, **visits})
    had = value()
    assert had == ["pid"]
    server.curate("d", *edits)
    assert value() != had
    left = {name: each for name, each in PEOPLE.items() if name != "mrn"}
    left |= {} if header is None else {header: PEOPLE["mrn"]}
    new = {"people.csv": left, **visits}
    answer = archives.send(new)
    assert codes(answer) == moved("people.mrn")
    said = words(answer.json()["refusals"][0])
    assert (f"[{who}]" if who.startswith("rel:") else f"[{who}/fields/{field}]") in said
    assert value() != had
    assert codes(archives.send(new, gives_up={"settings": {"people.mrn": ["all"]}})) == []
    assert value() == had


REL = "rel:visits.pid"
CONFIRM: Json = {"op": "confirm", "descriptor": REL}
TO_MRN = [set_("people", "primary_key", ["mrn"]), set_(REL, "parent_columns", ["mrn"])]
SAID: dict[str, list[Json]] = {
    "confirmed": [CONFIRM],
    "pointed at another key": TO_MRN,
    "pointed at another key and confirmed": [*TO_MRN, CONFIRM, {**CONFIRM, "descriptor": "people"}],
    "covered": [
        CONFIRM,
        {
            "op": "put",
            "descriptor": {
                "kind": "coverage",
                "id": "cov:visits.pid",
                "label": "x",
                "fields": {"relationship": REL, "parents": "all"},
            },
        },
    ],
}
"""What an operator says of a relationship of two files."""
ENDS: dict[str, tuple[str, Files]] = {
    "the parent's file": ("people", {"xpeople.csv": PEOPLE, "visits.csv": VISITS}),
    "the child's file": ("visits", {"people.csv": PEOPLE, "xvisits.csv": VISITS}),
    "both files": ("people visits", {"xpeople.csv": PEOPLE, "xvisits.csv": VISITS}),
    "a new parent's file, and the old one's key gone": (
        "people",
        {"xpeople.csv": {**PEOPLE, "area": ("a", 3)}, "visits.csv": VISITS},
    ),
}
"""By which end has another name, the tables that are gone, and the files."""


@pytest.mark.parametrize("end", ENDS)
@pytest.mark.parametrize("said", SAID)
def test_a_relationship_is_never_of_two_tables_at_once(
    server: Server, archives: Archives, said: str, end: str
) -> None:
    """Where a table at either end is gone, what an operator said of the relationship is asked for
    at the table, and told as left behind; it is then, whole, what a first import of the same
    source has."""
    archives.import_({"people.csv": PEOPLE, "visits.csv": VISITS})
    server.curate("d", *SAID[said])
    gone, new = ENDS[end]
    answer = archives.send(new)
    assert codes(answer) == moved(*gone.split())
    for refusal in answer.json()["refusals"]:
        assert f"[{REL}]" in words(refusal).partition("would be left behind: ")[2]
    held = descriptors(server)[REL].curation
    said_of = {pointer for pointer, entry in held.items() if entry.status == "asserted"}
    assert said_of
    given = archives.send(new, gives_up={"settings": {each: ["all"] for each in gone.split()}})
    assert codes(given) == []
    found = descriptors(server)

    body = archives.write(new)
    assert server.post("/operator/datasets/fresh/import", body).status_code == 200
    first = {
        each.id: each
        for each in server.store.descriptors(server.store.latest("fresh").manifest)
        if each.kind != "dataset"
    }
    # The importer's to a key that is another by the operator's word, which stands, does not hold.
    stands = "people" in found and found["people"].fields.primary_key == ["mrn"]
    linked = [] if stands else [name for name in first if name.startswith(("rel:", "cov:"))]
    assert stands or linked
    assert [name for name in found if name.startswith(("rel:", "cov:"))] == linked
    for name in linked:
        ours, theirs = found[name], first[name]
        assert (ours.label, ours.fields) == (theirs.label, theirs.fields)
        states = [{at: each.status for at, each in of.curation.items()} for of in (ours, theirs)]
        assert states[0] == states[1]
    if REL in linked:
        told = {each["pointer"] for each in given.json()["changes"] if each["descriptor"] == REL}
        assert said_of <= told


def test_a_provenance_that_goes_with_a_table_that_is_gone_is_told(
    server: Server, archives: Archives
) -> None:
    """An operator's words on a relationship, which nothing asks of where the parent's file has
    another name and a row more: the answer's changes tell that they are gone."""
    archives.import_({"people.csv": PEOPLE, "visits.csv": VISITS})
    held = descriptors(server)[REL].model_dump(mode="json", exclude={"version", "curation"})
    server.curate("d", {"op": "put", "descriptor": {**held, "provenance": {"source": "Checked"}}})
    assert descriptors(server)[REL].provenance is not None
    answer = archives.send({"xpeople.csv": PEOPLE, "visits.csv": VISITS}, edited="xpeople.csv")
    assert codes(answer) == []
    told = {"descriptor": REL, "pointer": "/provenance", "happened": "removed"}
    assert told in answer.json()["changes"]
    assert descriptors(server)[REL].provenance is None


def test_a_key_and_a_relationship_of_what_is_gone_are_given_up_with_it(
    server: Server, archives: Archives
) -> None:
    """Both name a derived column whose input is gone: one answer asks for each and for the input,
    and the request that names them all publishes (D482)."""
    archives.import_({"people.csv": PEOPLE, "visits.csv": VISITS})
    derived = {"op": "value_map", "input": "mrn", "map": {f"p{n}": f"p{n}" for n in range(ROWS)}}
    body = {"kind": "column", "id": "people.own", "label": "own", "fields": {"derived": derived}}
    server.curate("d", {"op": "put", "descriptor": body})
    server.curate("d", set_("people", "primary_key", ["own"]), set_(REL, "parent_columns", ["own"]))
    new = {"people.csv": {n: PEOPLE[n] for n in ("pid", "kind")}, "visits.csv": VISITS}
    answer = archives.send(new)
    refusals = answer.json()["refusals"]
    assert codes(answer)[0] == OTHERS
    assert {each["path"].split("/")[2] for each in refusals[1:]} == {"people", REL}
    own = [("people", "/fields/primary_key"), (REL, "all")]
    assert others(refusals) == own
    ends = {at: [one] for at, one in own}
    answer = archives.send(new, gives_up={"settings": ends})
    assert codes(answer) == moved("people.mrn"), "asked once a release can be built"
    ends |= {"people.mrn": ["all"]}
    assert codes(archives.send(new, gives_up={"settings": ends})) == []
    found = descriptors(server)
    assert "people.own" not in found
    assert found["people"].fields.primary_key == found[REL].fields.parent_columns == ["pid"]


def test_a_session_is_a_way_on_from_what_the_release_holds(
    server: Server, archives: Archives
) -> None:
    """A key that names a derived column whose input is gone: changed in a session, it is not asked
    for any more, and the input still is."""
    archives.import_({"people.csv": PEOPLE})
    derived = {"op": "value_map", "input": "mrn", "map": {f"p{n}": f"q{n}" for n in range(ROWS)}}
    server.curate(
        "d",
        {
            "op": "put",
            "descriptor": {
                "kind": "column",
                "id": "people.own",
                "label": "own",
                "fields": {"derived": derived},
            },
        },
    )
    server.curate("d", set_("people", "primary_key", ["own"]))
    new = {"people.csv": {name: PEOPLE[name] for name in ("pid", "kind")}}
    answer = archives.send(new)
    [listed, refusal] = answer.json()["refusals"]
    assert codes(answer)[0] == OTHERS
    assert refusal["path"] == "/descriptors/people/fields/primary_key/0"
    assert others([listed]) == [("people", "/fields/primary_key")]
    server.curate("d", set_("people", "primary_key", ["pid"]))
    assert codes(archives.send(new)) == moved("people.mrn")
    assert codes(archives.send(new, gives_up={"settings": {"people.mrn": ["all"]}})) == []


# --- Where it may be -----------------------------------------------------------------------------


def test_the_words_name_nothing_that_the_request_says_was_there(
    server: Server, archives: Archives
) -> None:
    """Two files of one name, of which one has a row more and another header."""
    old = {"id": ("a", 40), "postcode": ("s", 3)}
    other = {"id": ("b", 40), "postcode": ("t", 3)}
    base = {"2024/visits.csv": old, "2025/visits.csv": other}
    archives.import_(base)
    server.curate("d", hide("visits_2.postcode"))
    new = {"2024/visits.csv": old, "2025/visits.csv": {"id": other["id"], "zip": ("t", 3)}}
    given: Json = {}
    answer = archives.send(new, edited="2025/visits.csv")
    asked = [path.rpartition("/")[2] for _, path in codes(answer)]
    while "visits_2.postcode" not in asked:
        given["same"] = [*given.get("same", []), *asked]
        answer = archives.send(new, edited="2025/visits.csv", **given)
        asked = [path.rpartition("/")[2] for _, path in codes(answer)]
    assert asked == ["visits_2.postcode"]
    said = words(answer.json()["refusals"][0])
    assert "It may be there under what the latest release had not: [zip]. " in said


def test_the_words_name_the_column_s_own_table_first(server: Server, archives: Archives) -> None:
    """Whatever the other files that are new are called."""
    archives.import_({"people.csv": PEOPLE})
    server.curate("d", hide("people.kind"))
    renamed = {"pid": PEOPLE["pid"], "mrn": PEOPLE["mrn"], "sort": PEOPLE["kind"]}
    places = {"area": ("a", 40), "size": ("z", 3)}
    new = {"area.csv": places, "people.csv": renamed, "zones.csv": places}
    answer = archives.send(new, edited="people.csv")
    assert codes(answer) == moved("people.kind")
    said = words(answer.json()["refusals"][0])
    assert "had not: [sort], [area.csv], [zones.csv]. " in said


def test_the_words_find_no_values_in_a_column_that_was_there(
    server: Server, archives: Archives
) -> None:
    """A column of another table that had the same values already is not where they went, though
    another of its table is new."""
    sites = {"site": ("s", 40), "class": PEOPLE["kind"]}
    archives.import_({"people.csv": PEOPLE, "sites.csv": sites})
    server.curate("d", hide("people.kind"))
    left = {"pid": PEOPLE["pid"], "mrn": PEOPLE["mrn"]}
    answer = archives.send({"people.csv": left, "sites.csv": {**sites, "area": ("a", 3)}})
    assert codes(answer) == moved("people.kind")
    said = words(answer.json()["refusals"][0])
    assert "The values that it had" not in said
    assert "had not: [area] of [sites.csv]. " in said


def test_the_words_name_each_table_that_has_the_values(server: Server, archives: Archives) -> None:
    archives.import_({"people.csv": PEOPLE})
    server.curate("d", hide("people.kind"))
    left = {"pid": PEOPLE["pid"], "mrn": PEOPLE["mrn"]}
    one = {"site": ("s", 40), "area": PEOPLE["kind"]}
    two = {"town": ("t", 40), "sort": PEOPLE["kind"]}
    answer = archives.send({"people.csv": left, "sites.csv": one, "towns.csv": two})
    assert codes(answer) == moved("people.kind")
    said = words(answer.json()["refusals"][0])
    assert "come under [area] of [sites.csv], [sort] of [towns.csv]. " in said


# --- What it costs -------------------------------------------------------------------------------


@pytest.mark.parametrize("others", [0, 3])
def test_each_table_is_read_once_for_all_its_columns(
    server: Server, archives: Archives, monkeypatch: pytest.MonkeyPatch, others: int
) -> None:
    """Forty hidden columns gone: their own table is read once on each side, and each other table
    that is new once; one that both have as it was, never."""
    wide = {f"c{n}": (f"m{n}x", 3) for n in range(40)}
    key = {"id": ("p", 40)}
    still = {"id": ("q", 40), "area": ("a", 3)}
    archives.import_({"p.csv": {**key, **wide}, "q.csv": still})
    server.curate("d", *(hide(f"p.{name}") for name in wide))
    read: Counter[tuple[str, str]] = Counter()
    rows = server.store.rows

    def counted(manifest: str, table: str) -> Any:
        read[(manifest, table)] += 1
        return rows(manifest, table)

    monkeypatch.setattr(server.store, "rows", counted)
    fresh = {f"n{n}.csv": {"id": (f"n{n}x", 40), "area": ("b", 3)} for n in range(others)}
    answer = archives.send({"p.csv": {**key, "z": ("z", 3)}, "q.csv": still, **fresh})
    assert codes(answer) == moved(*sorted(f"p.{name}" for name in wide))
    latest = server.store.latest("d").manifest
    assert {*read.values()} == {1}
    assert Counter(table for _, table in read) == {"p": 2, **{f"n{n}": 1 for n in range(others)}}
    assert (latest, "p") in read


# --- What the CLI says ---------------------------------------------------------------------------


def test_the_cli_says_what_ended_and_what_is_new_beside_what_is_set(
    server: Server, archives: Archives, run_cli: Cli
) -> None:
    archives.import_({"people.csv": PEOPLE, "visits.csv": VISITS})
    server.curate("d", hide("people.kind"), {"op": "confirm", "descriptor": "people"})
    # A copy of the hidden column, and a visit of nobody, by which the relationship is inferred no
    # more.
    new = {"people.csv": {**PEOPLE, "sort": ("k", 3)}, "visits.csv": {**VISITS, "pid": ("p", 40)}}
    source = archives.write(new, edited="visits.csv")["source"]["path"]
    ran = run_cli("reimport", "d", source)
    assert (ran.code, ran.err) == (0, "")
    [_, _, ended, beside, *_] = ran.out.splitlines()
    assert ended == (
        "  2 ended or read anew by the importer, whatever was set on them: rel:visits.pid, "
        f"visits/fields/role (`{AIBI} queue d --release 3`)"
    )
    assert beside == (
        "  1 new column in tables that were there, with nothing set on it: people.sort "
        f"(`{AIBI} queue d --release 3`)"
    )
    queue = run_cli("queue", "d", "--release", "3").out
    assert "rel:visits.pid" in queue
    assert "people.sort" in queue
    # Nothing ended, and what is new is in a table of its own.
    more = {**new, "sites.csv": {"site": ("s", 40), "area": ("a", 3)}}
    again = archives.write(more, edited="visits.csv")["source"]["path"]
    same = run_cli("reimport", "d", again)
    assert same.code == 0, same.err
    assert "whatever was set" not in same.out
    assert "nothing set" not in same.out
