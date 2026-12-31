"""What a release was refused for (SPEC D482): a refusal says that the release was refused, and not
by which setting. A database declares keys and relationships, which arrive as ``imported``: a check
refuses them rather than drop them, at descriptors on which nothing is set; and a key or a
relationship of files that an operator confirmed is refused for a token of its column's.

``test_any_answer_that_is_enough_publishes`` runs every set of settings against every change, and
``test_the_printed_commands_lead_to_the_least_that_is_enough`` follows the CLI by every order of its
options. Both have their oracle from the runs: a set of settings holds where a dataset that has it
and nothing else is re-imported and nothing is asked.

Mutants: what the request gives up tried after something was blamed, or of a pack's refusal not; an
id's ``all`` taken for all that is set on it; what was given up and was not enough left in the
answer or in the command, or not said; what is beside the descriptor left out, or everything asked
for at once."""

import itertools
import shlex
import sqlite3
from argparse import Namespace
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

import pytest
from tests.core.importers.asking import ANY_OF, TRIED, answers, keeping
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
    assert "cannot be kept" not in words(asked)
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
    assert codes(refused_) == moved("people.id"), "not the relationship"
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


Places = frozenset[tuple[str, str]]


@dataclass(frozen=True)
class Domain:
    """What is set, by what an answer names of it, and the source before and after."""

    settings: dict[tuple[str, str], Json]
    write: Callable[[Server, bool], None]
    source: Callable[[Server], Json]
    hidden: str = "people.name"


def files(server: Server, new: bool) -> None:
    """People, and visits that refer to them; of the new ones, one has the id ``p33``."""
    at = server.imports / "files"
    at.mkdir(exist_ok=True)
    count = ROWS if new else ROWS - 6
    people = "".join(f"p{row},Anna{row % 3}\n" for row in range(count))
    visits = "".join(f"v{row},p{count - 1 - row % 4}\n" for row in range(ROWS))
    (at / "people.csv").write_text(f"id,name\n{people}")
    (at / "visits.csv").write_text(f"vid,people_id\n{visits}")


LINK = "rel:visits.people_id"
FILES = Domain(
    {
        ("people", "/fields/primary_key"): {
            **{"op": "confirm", "descriptor": "people"},
            "pointers": ["/fields/primary_key"],
        },
        (LINK, "all"): {"op": "confirm", "descriptor": LINK},
        ("people.id", "/fields/missing_codes"): set_(
            "people.id", "missing_codes", {"p33": "UNKNOWN"}
        ),
        ("visits", "/fields/role"): set_("visits", "role", "event"),
    },
    files,
    lambda server: {"source": {"path": str(server.imports / "files")}},
)
DECLARED: dict[tuple[str, str], Json] = {
    ("people.id", "/fields/datatype"): set_("people.id", "datatype", "string"),
    ("notes.person", "/fields/datatype"): set_("notes.person", "datatype", "string"),
    ("notes.grade", "/fields/datatype"): set_("notes.grade", "datatype", "string"),
    ("notes.person", "/fields/identifier"): hide_("notes.person"),
}
"""By its place: either of the first two is at fault, and both together are not; the third is by
itself; and the last never is, beside the first."""


def declared(but: int) -> Domain:
    """A database, with all of ``DECLARED`` but one."""
    some = {at: edit for index, (at, edit) in enumerate(DECLARED.items()) if index != but}
    return Domain(some, lambda server, new: write(server, NEW if new else OLD), lambda _: BODY)


def subsets(of: Places) -> Iterator[Places]:
    some = sorted(of)
    for size in range(len(some) + 1):
        yield from map(frozenset, itertools.combinations(some, size))


class Runs:
    """A dataset for each set of settings, over the new source, by a re-import that stops where it
    would publish."""

    def __init__(self, server: Server, domain: Domain, monkeypatch: pytest.MonkeyPatch) -> None:
        self.server, self.domain, self.source = server, domain, domain.source(server)
        self.published: list[dict[str, Any]] = []
        domain.write(server, False)
        self.datasets: dict[Places, str] = {}
        for index, held in enumerate(subsets(frozenset(domain.settings))):
            self.datasets[held] = dataset = f"d{index}"
            answer = server.post(f"/operator/datasets/{dataset}/import", self.source)
            assert answer.status_code == 200, answer.text
            edits = (domain.settings[each] for each in sorted(held))
            server.curate(dataset, hide_(domain.hidden), *edits)
        domain.write(server, True)

        def publish(store: Any, dataset: str, built: Any, *_: Any) -> str:
            self.published.append({each.id: each for each in built.descriptors})
            raise refused(RefusalCode.NO_CHANGE, "It would be published")

        monkeypatch.setattr(run, "_publish", publish)
        self.enough = {held for held in self.datasets if self.holds(held)[0] is not None}
        assert frozenset() in self.enough

    def holds(self, held: Places, ends: Places = frozenset()) -> tuple[Any, Any]:
        """The release, or none, and the answer."""
        given: dict[str, list[str]] = {}
        for identifier, pointer in sorted(ends):
            given.setdefault(identifier, []).append(pointer)
        dataset = self.datasets[held]
        said = gives(self.server, dataset, given) if ends else {}
        self.published.clear()
        at = f"/operator/datasets/{dataset}/reimport"
        answer = self.server.post(at, {**self.source, **said})
        return (self.published[0] if self.published else None), answer

    def stays(self, release: Mapping[str, Any], held: Places) -> bool:
        """Whether a release has each of ``held`` as it was set, and what is hidden in all."""
        return all(
            entry.status == "asserted"
            for identifier, pointer in {*held, (self.domain.hidden, "/fields/identifier")}
            for at, entry in release[identifier].curation.items()
            if pointer in (at, "all") and at != "/label"
        )


@pytest.mark.parametrize("domain", [declared(3), FILES], ids=["a database", "files"])
def test_any_answer_that_is_enough_publishes(
    server: Server, monkeypatch: pytest.MonkeyPatch, domain: Domain
) -> None:
    """Whatever was asked; what is not named stays as it was set; and no question says that
    something cannot be kept, or that what is named is at fault."""
    runs = Runs(server, domain, monkeypatch)
    refused_ = runs.datasets.keys() - runs.enough
    assert len(refused_) >= 4
    for held in sorted(refused_, key=sorted):
        for ends in subsets(held):
            release, answer = runs.holds(held, ends)
            stays = held - ends
            case = (sorted(held), sorted(ends))
            if release is not None:
                assert stays in runs.enough, case
                assert runs.stays(release, stays), case
                continue
            asks = answer.json()["refusals"]
            assert {each["code"] for each in asks} == {"CURATION_MOVED"}, (case, answer.text)
            named: dict[str, set[tuple[str, str]]] = {ANY_OF: set(), TRIED: set()}
            for each in asks:
                assert answers(each).keys() <= named.keys(), case
                assert "cannot be kept" not in words(each), case
                identifier = each["path"].removeprefix("/descriptors/")
                for label, some in named.items():
                    some |= {(identifier, at) for at in answers(each).get(label, ())}
                tried = TRIED in answers(each)
                assert ("was given up already, and that was not enough" in words(each)) == tried
            assert named[TRIED] == ends, case
            assert named[ANY_OF], case
            assert not named[ANY_OF] & ends, case
            if stays in runs.enough:
                pytest.fail(f"{case}: it is enough: {answer.text}")


@pytest.mark.parametrize("domain", [declared(1), FILES], ids=["a database", "files"])
def test_the_printed_commands_lead_to_the_least_that_is_enough(
    server: Server, monkeypatch: pytest.MonkeyPatch, run_cli: Cli, domain: Domain
) -> None:
    """By whoever does as it says, in whatever order: adds one of what is listed at a time to the
    command that was printed last, and two only once none was enough alone."""
    runs = Runs(server, domain, monkeypatch)
    source = runs.source["source"]
    first = [*(["--connection"] if "connection" in source else []), "{}", *source.values()]
    ran: dict[tuple[str, ...], tuple[Any, str]] = {}

    def sent(words_: Sequence[str]) -> tuple[Any, str]:
        if (key := tuple(words_)) not in ran:
            runs.published.clear()
            err = run_cli(*key).err
            ran[key] = (runs.published[0] if runs.published else None), err
        return ran[key]

    steps = set[int]()
    for held in sorted(runs.datasets.keys() - runs.enough, key=sorted):
        least = min(len(ends) for ends in subsets(held) if held - ends in runs.enough)
        for order in itertools.permutations(sorted(held)):
            tries_: list[Places] = []
            command = ["reimport", *(each.format(runs.datasets[held]) for each in first)]
            release, err = sent(command)
            while release is None:
                lines = err.splitlines()
                [line] = [each for each in lines if each.startswith("    aibi")]
                listed = [each.strip() for each in lines if each.startswith("    --gives-up-set")]
                assert "--gives-up" not in line, "of what may be why, nothing is in it"
                flags = {
                    (at, slash + rest or "all"): each
                    for each in listed
                    for at, slash, rest in [each.partition("=")[2].partition("/")]
                }
                again = "Add it again beside another only where neither is enough alone" in err
                assert again == bool(tries_), "what was tried is listed as that"
                size = 1
                while not (
                    left := [
                        frozenset(some)
                        for some in itertools.combinations([o for o in order if o in flags], size)
                        if frozenset(some) not in tries_
                    ]
                ):
                    size += 1
                    assert size <= len(flags), (sorted(held), err)
                tries_.append(left[0])
                words_ = shlex.split(line)
                at = words_.index("reimport") + 1
                add = [flags[each] for each in sorted(left[0])]
                release, err = sent(["reimport", *add, *words_[at:]])
            assert len(tries_[-1]) == least, (sorted(held), tries_)
            assert runs.stays(release, held - tries_[-1]), (sorted(held), tries_)
            steps.add(len(tries_))
    assert max(steps) > 1


def test_the_cli_says_that_a_relationship_which_the_gate_dropped_was_given_up(
    server: Server, run_cli: Cli
) -> None:
    """The importer proposes it again, and it doesn't hold, so the answer has it as dropped."""
    files(server, False)
    assert run_cli("import", "d", str(server.imports / "files")).code == 0
    own = [FILES.settings[at] for at in ((LINK, "all"), ("people.id", "/fields/missing_codes"))]
    server.curate("d", *own)
    files(server, True)
    refused_ = run_cli("reimport", "d", str(server.imports / "files"))
    flag = f"--gives-up-settings={LINK}"
    assert f"\n    {flag}\n" in refused_.err
    [line] = [each for each in refused_.err.splitlines() if each.startswith("    aibi")]
    words_ = shlex.split(line)
    at = words_.index("reimport") + 1
    done = run_cli("reimport", flag, *words_[at:])
    assert done.code == 0, done.err
    assert f"given up, as asked: what was set, on {LINK}\n" in done.out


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
    assert answers(asked) == {ANY_OF: ["/fields/datatype"], TRIED: ["/fields/identifier"]}
    assert "was given up already, and that was not enough: [t.code/fields/identifier]" in words(
        asked
    )
    assert "Try another in its place" in words(asked)
    assert "What else is set on it is kept" not in words(asked)
    assert codes(tried["datatype"]) == []
    assert descriptors(server)["t.code"].fields.identifier is True
    assert "sec1" not in served(server)
