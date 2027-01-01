"""What a re-import says of a release that does not hold (SPEC D482): its refusals as they are, and
every setting, of which any may be why. No rule says which is, since each one that did left one out;
so this holds it to runs.

**The domain**: for each of ``SCENARIOS``, a source and the next one, over files, a database and a
pack's importer; every set of its settings that a session takes, on each kind of descriptor, which
the importer proposes, declares, has none of, or gives another value for; and what is moved is kept
or given up (``MODES``). Among them: a coverage of the operator's on a relationship that is only
proposed, which the gate drops and refuses nothing; a key and a relationship of their own; a check
of a pack that needs a setting, one that refuses a confirmed ``source`` which the importer says too,
and one that crashes on a role; a table whose id another file has, of which ``same`` is asked.

**The oracle** is the runs: one setting is enough where a dataset that never had it, and has all
others, publishes with each of these as it was set. ``intact`` reads the release, and nothing here
reads ``keeping``. Each that is enough is named, and to add it to the command that was printed, as
the CLI says to, publishes with all else intact.

Mutants: a setting left out of the list by its kind, its value, its place, or as it is moved; what
only fell given up with its cause, or not asked for; a command with any option that the request
didn't have, and that the sentence above does not state; what was given up and is enough not tried,
or of a refusal alone; a refusal that is said otherwise."""

import csv
import io
import itertools
import shlex
import sqlite3
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import pytest
from tests.core.importers.asking import ADDS, TRIED, keeping, naming, others, questions, unsaid
from tests.core.operator.harness import Cli
from tests.core.operator.test_curation_moved import set_
from tests.core.operator.test_keep_hiding_shown import pack

from aibi.core.importers import run
from aibi.core.importers.errors import refused
from aibi.core.importers.files import FileImporter
from aibi.core.operator import cli
from aibi.core.schema.descriptors import CoverageDescriptor
from aibi.core.schema.output import text
from aibi.core.schema.refusals import Refusal, RefusalCode

Json = dict[str, Any]
Tables = Mapping[str, Mapping[str, Sequence[Any]]]
Place = tuple[str, str]
"""A descriptor's id and a field's pointer, or ``all``."""
ROWS = 36
N = range(ROWS)


def confirm(descriptor: str, *names: str) -> Json:
    pointers = {"pointers": [f"/fields/{name}" for name in names]} if names else {}
    return {"op": "confirm", "descriptor": descriptor, **pointers}


def put(kind: str, identifier: str, **fields: Any) -> Json:
    body = {"kind": kind, "id": identifier, "label": "mine", "fields": fields}
    return {"op": "put", "descriptor": body}


def remove(descriptor: str, name: str) -> Json:
    return {"op": "remove", "descriptor": descriptor, "pointer": f"/fields/{name}"}


@dataclass(frozen=True)
class Scenario:
    first: Tables
    then: Tables
    settings: Mapping[Place, Json]
    ddl: tuple[str, str] | None = None
    """Of a database: before, and after."""
    importer: Callable[[], Any] = FileImporter
    checks: Callable[[Mapping[str, Any]], str | None] | None = None
    """Of a pack: the path of what it refuses in the next release."""
    enough: int = 1
    """At least so many times one setting is enough: the scenario shows something."""


def people(prefix: str, count: int = ROWS, **more: Any) -> dict[str, Sequence[Any]]:
    return {"id": [f"{prefix}{100 + row}" for row in range(count)], **more}


def visits(cells: Sequence[Any], **more: Any) -> dict[str, Sequence[Any]]:
    return {"vid": [f"v{row}" for row in N], "who": cells, **more}


def of_nine(prefix: str) -> list[str]:
    return [f"{prefix}{100 + row % 9}" for row in N]


COVERED = put("coverage", "cov:visits.who", relationship="rel:visits.who", parents="all")
MRN = [f"m{row}" for row in N]
OWN = {
    "child_table": "visits",
    "child_columns": ["who"],
    "parent_table": "people",
    "parent_columns": ["mrn"],
    "cardinality": "many-to-one",
}
OLD = """CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE notes (nid TEXT PRIMARY KEY, person INTEGER);"""
TOKENS = """CREATE TABLE people (id TEXT PRIMARY KEY, x INTEGER);
CREATE TABLE notes (nid TEXT PRIMARY KEY, person TEXT REFERENCES people (id));"""


def _notes(person: Sequence[Any]) -> dict[str, Sequence[Any]]:
    return {"nid": [f"n{row}" for row in N], "person": person}


class Covering(FileImporter):
    """Of each relationship a coverage, whose relationship the format declares and whose parents
    are a guess."""

    def import_source(self, source: Any, options: Any) -> Any:
        result = super().import_source(source, options)
        found = [*result.descriptors]
        for each in result.descriptors:
            if not each.id.startswith("rel:"):
                continue
            entry = each.curation["/fields/child_table"].model_dump(mode="json", exclude_unset=True)
            made = {
                "kind": "coverage",
                "id": f"cov:{each.id[4:]}",
                "version": 1,
                "label": "c",
                "fields": {"relationship": each.id, "parents": "all"},
                "curation": {
                    "/label": {**entry, "status": "imported", "inferred": "c"},
                    "/fields/relationship": {**entry, "status": "imported", "inferred": each.id},
                    "/fields/parents": {**entry, "status": "proposed", "inferred": "all"},
                },
            }
            found.append(CoverageDescriptor.model_validate(made))
        return replace(result, descriptors=found)


def needs_text(release: Mapping[str, Any]) -> str | None:
    """A check that needs what an operator set."""
    kept = release["t.code"].fields.datatype == "string"
    return None if kept else "/t.code/fields/datatype"


def takes_no_word(release: Mapping[str, Any]) -> str | None:
    """A check that crashes on a role, and else refuses a source that somebody confirmed."""
    if release["t"].fields.role == "event":
        raise RuntimeError("x")
    entry = release["t.code"].curation["/fields/source"]
    return "/t.code/fields/source" if entry.status == "asserted" else None


CODES = {"id": [f"r{row}" for row in N], "code": [f"{10115 + row % 3}" for row in N]}
TURNED = {**CODES, "code": [f"x{row % 3}" for row in N]}
DAYS = {
    "id": [f"r{row}" for row in N],
    "days": [row % 7 for row in N],
    "dead": [row % 2 for row in N],
}
SCENARIOS: dict[str, Scenario] = {
    "ids that become numbers": Scenario(
        {"people": people("p"), "visits": visits(of_nine("p"))},
        {"people": people(""), "visits": visits(of_nine(""))},
        {
            ("rel:visits.who", "all"): confirm("rel:visits.who"),
            ("people.id", "/fields/datatype"): confirm("people.id", "datatype"),
            ("visits.who", "/fields/datatype"): confirm("visits.who", "datatype"),
            ("cov:visits.who", "all"): COVERED,
            ("visits", "/fields/role"): set_("visits", "role", "event"),
        },
        enough=8,
    ),
    "a key and a relationship of their own": Scenario(
        {
            "people": people("p", 33, mrn=MRN[:33], x=[row % 3 for row in range(33)]),
            "visits": visits([f"m{32 - row % 4}" for row in N]),
        },
        {
            "people": people("p", mrn=MRN, x=[row % 3 for row in N]),
            "visits": visits([f"m{35 - row % 4}" for row in N]),
        },
        {
            ("people", "/fields/primary_key"): set_("people", "primary_key", ["mrn"]),
            ("rel:visits.who", "all"): put("relationship", "rel:visits.who", **OWN),
            ("people.mrn", "/fields/missing_codes"): set_(
                "people.mrn", "missing_codes", {"m33": "UNKNOWN"}
            ),
            ("people.x", "/fields/datatype"): set_("people.x", "datatype", "category"),
        },
        enough=5,
    ),
    "a key that repeats": Scenario(
        {"people": people("p"), "visits": visits(of_nine("p"))},
        {
            "people": {"id": [*people("p")["id"][:-1], "p100"]},
            "visits": visits(of_nine("p")),
        },
        {
            ("people", "/fields/primary_key"): confirm("people", "primary_key"),
            ("rel:visits.who", "all"): confirm("rel:visits.who"),
            ("visits", "/fields/primary_key"): remove("visits", "primary_key"),
            ("people.id", "/fields/units"): set_("people.id", "units", "1"),
        },
        enough=4,
    ),
    "a reference that a database comes to declare": Scenario(
        {"people": people("", name=["Anna"] * ROWS), "notes": _notes(of_nine(""))},
        {"people": people("", name=["Anna"] * ROWS), "notes": _notes(of_nine(""))},
        {
            ("people.id", "/fields/datatype"): set_("people.id", "datatype", "string"),
            ("notes.person", "/fields/datatype"): set_("notes.person", "datatype", "string"),
            ("notes.person", "/fields/identifier"): set_("notes.person", "identifier", True),
            ("people", "/fields/source"): confirm("people", "source"),
        },
        (OLD, OLD.replace("person INTEGER", "person INTEGER REFERENCES people (id)")),
        enough=8,
    ),
    "tokens of a declared reference": Scenario(
        {"people": people("p", x=N), "notes": _notes([*["NA"] * 6, *of_nine("p")[6:]])},
        {"people": people("p", x=N), "notes": _notes([*["zz"] * 6, *of_nine("p")[6:]])},
        {
            ("notes.person", "/fields/missing_codes"): set_(
                "notes.person", "missing_codes", {"NA": "UNKNOWN", "zz": "UNKNOWN"}
            ),
            ("people", "/fields/role"): set_("people", "role", "entity"),
            ("rel:notes.person", "all"): confirm("rel:notes.person"),
        },
        (TOKENS, TOKENS),
        enough=0,
    ),
    "an endpoint and a derived column": Scenario(
        {"t": DAYS},
        {"t": {**DAYS, "days": [f"w{row % 7}" for row in N]}},
        {
            ("t.days", "/fields/datatype"): set_("t.days", "datatype", "time_offset"),
            ("t.days", "/fields/units"): set_("t.days", "units", "d"),
            ("ep:last", "all"): put(
                "endpoint", "ep:last", table="t", time_column="days", status_column="dead"
            ),
            ("t.later", "all"): put(
                "column", "t.later", derived={"op": "arith", "operator": "+", "args": ["days", 1]}
            ),
        },
    ),
    "a check that needs a setting": Scenario(
        {"t": CODES},
        {"t": {**CODES, "code": CODES["code"][::-1]}},
        {
            ("t.code", "/fields/datatype"): set_("t.code", "datatype", "string"),
            ("t.code", "/fields/identifier"): set_("t.code", "identifier", True),
            ("t", "/fields/role"): set_("t", "role", "event"),
        },
        checks=needs_text,
        enough=0,
    ),
    "a check that takes no word": Scenario(
        {"t": CODES},
        {"t": TURNED},
        {
            ("t.code", "/fields/datatype"): confirm("t.code", "datatype"),
            ("t.code", "/fields/source"): confirm("t.code", "source"),
            ("t.code", "/fields/identifier"): set_("t.code", "identifier", True),
            ("t", "/fields/role"): set_("t", "role", "event"),
        },
        checks=takes_no_word,
        enough=6,
    ),
    "a code over which only a coverage falls": Scenario(
        {"people": people("p", 33), "visits": visits([f"p{132 - row % 4}" for row in N])},
        {"people": people("p"), "visits": visits([f"p{135 - row % 4}" for row in N])},
        {
            ("people.id", "/fields/missing_codes"): set_(
                "people.id", "missing_codes", {"p133": "UNKNOWN"}
            ),
            ("cov:visits.who", "all"): COVERED,
            ("visits.who", "/fields/datatype"): confirm("visits.who", "datatype"),
        },
        enough=4,
    ),
    "a table whose id another file has now, and a code": Scenario(
        {
            "people": people("p", 33),
            "visits": visits([f"p{132 - row % 4}" for row in N]),
            "site": {"code": [f"c{row}" for row in N], "zip": [f"z{row % 4}" for row in N]},
        },
        {
            "people": people("p"),
            "visits": visits([f"p{135 - row % 4}" for row in N]),
            "place": {"code": [f"c{row}" for row in N], "zip": [f"z{row % 4}" for row in N]},
            "site!": {"code": [f"k{row}" for row in N], "zip": [f"y{row % 4}" for row in N]},
        },
        {
            ("people.id", "/fields/missing_codes"): set_(
                "people.id", "missing_codes", {"p133": "UNKNOWN"}
            ),
            ("cov:visits.who", "all"): COVERED,
            ("site.zip", "/fields/identifier"): set_("site.zip", "identifier", True),
        },
        enough=4,
    ),
    "a coverage that is declared in part": Scenario(
        {"people": people("p"), "visits": visits(of_nine("p"))},
        {"people": people(""), "visits": visits(of_nine(""))},
        {
            ("cov:visits.who", "/fields/relationship"): confirm("cov:visits.who", "relationship"),
            ("cov:visits.who", "/fields/parents"): confirm("cov:visits.who", "parents"),
            ("people.id", "/fields/datatype"): confirm("people.id", "datatype"),
            ("rel:visits.who", "all"): confirm("rel:visits.who"),
        },
        importer=Covering,
        enough=4,
    ),
}
MODES = ("kept", "given up")


class Checks:
    def __init__(self, scenario: Scenario) -> None:
        self.of, self.on = scenario.checks, False

    def validate_source(self, source: Any, result: Any) -> list[Refusal]:
        return []

    def validate_descriptors(self, release: Any) -> list[Refusal]:
        path = self.of(release.descriptors) if self.of and self.on else None
        return [] if path is None else [Refusal(code="own.NO", path=path, message=[text("no")])]


@dataclass
class Result:
    """What one command came to: the release, or its refusals and what the CLI printed."""

    release: Mapping[str, Any] | None
    refusals: list[Json]
    err: str
    moved: set[Place] = field(default_factory=set[Place])
    """What was moved, and is given up."""

    def commands(self) -> list[list[str]]:
        lines = [each for each in self.err.splitlines() if each.startswith("    aibi ")]
        return [shlex.split(each)[1:] for each in lines]

    def adds(self) -> list[str]:
        """The command that an option is added to."""
        lines = self.err.splitlines()
        at = lines.index(ADDS)
        return shlex.split(lines[at + 1])[1:]

    def options(self) -> list[str]:
        return [
            each.split()[0].partition("=")[2]
            for each in self.err.splitlines()
            if each.startswith("    --gives-up-settings=")
        ]


class Runs:
    """A dataset for each set of settings, over the next source, by a re-import that stops where
    it would publish."""

    def __init__(
        self, scenario: Scenario, make_server: Any, run_cli: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self.scenario, checks, self.same = scenario, Checks(scenario), 0
        packed = scenario.checks is not None or scenario.importer is not FileImporter
        named: Json = {"registry": pack(importer=scenario.importer(), validator=checks)}
        if scenario.ddl:
            named = {"databases": {"db": {"kind": "sqlite", "path": "imports/x.sqlite"}}}
        elif not packed:
            named = {}
        self.server = server = make_server(**named)
        self.cli = Cli(server, run_cli)
        self.at = server.imports / ("x.sqlite" if scenario.ddl else "files")
        source = {"connection": "db"} if scenario.ddl else {"path": str(self.at)}
        body = {"source": source, **({"pack": "own"} if packed else {})}
        self.words = ["--connection"] if scenario.ddl else ["--pack=own"] if packed else []
        self.named = "db" if scenario.ddl else str(self.at)
        self.write(scenario.first, 0)
        self.datasets: dict[frozenset[Place], str] = {}
        self.were: dict[str, Mapping[str, Any]] = {}
        places, turns = [*scenario.settings], itertools.count()
        for size in range(len(places) + 1):
            for some in itertools.combinations(places, size):
                dataset = f"d{next(turns)}"
                answer = server.post(f"/operator/datasets/{dataset}/import", body)
                assert answer.status_code == 200, answer.text
                if self.takes(dataset, [scenario.settings[each] for each in some]):
                    self.datasets[frozenset(some)] = dataset
                    latest = server.store.latest(dataset).manifest
                    items = server.store.descriptors(latest)
                    self.were[dataset] = {each.id: each for each in items}
        self.write(scenario.then, 1)
        checks.on = True
        self.published: list[Mapping[str, Any]] = []
        self.said: list[Sequence[Refusal]] = []
        self.unheld: list[Sequence[Refusal]] = []
        self.ran: dict[tuple[str, ...], Result] = {}

        def publish(store: Any, dataset: str, built: Any, *_: Any) -> str:
            self.published.append({each.id: each for each in built.descriptors})
            self.unheld.append(())
            raise refused(RefusalCode.NO_CHANGE, "It would be published")

        builds, real, unheld = self.unheld, cli._answering, run._Unheld  # pyright: ignore[reportPrivateUsage]

        def answering(args: Any, refusals: Sequence[Refusal]) -> list[str]:
            self.said.append(refusals)
            return real(args, refusals)

        class Unheld(unheld):
            def __init__(self, refusals: Sequence[Refusal]) -> None:
                builds.append(refusals)
                super().__init__(refusals)

        monkeypatch.setattr(run, "_publish", publish)
        monkeypatch.setattr(run, "_Unheld", Unheld)
        monkeypatch.setattr(cli, "_answering", answering)

    def write(self, tables: Tables, turn: int) -> None:
        if self.scenario.ddl:
            Path(self.at).unlink(missing_ok=True)
            with sqlite3.connect(self.at) as made:
                made.executescript(self.scenario.ddl[turn])
                for name, columns in tables.items():
                    rows = [*zip(*columns.values(), strict=True)]
                    places = ", ".join("?" * len(columns))
                    made.executemany(f"INSERT INTO {name} VALUES ({places})", rows)
            made.close()
            return
        self.at.mkdir(exist_ok=True)
        for old in self.at.iterdir():
            old.unlink()
        for name, columns in tables.items():
            lines = io.StringIO()
            csv.writer(lines).writerows([[*columns], *zip(*columns.values(), strict=True)])
            (self.at / f"{name}.csv").write_text(lines.getvalue())

    def takes(self, dataset: str, edits: Sequence[Json]) -> bool:
        """Whether a session takes the edits, and publishes them."""
        if not edits:
            return True
        opened = self.server.open(dataset)
        changed = self.server.change(dataset, opened, *edits)
        draft = changed.json().get("draft", opened["draft"])
        if changed.status_code == 200:
            changed = self.server.end(dataset, opened, draft, "publish")
            if changed.status_code == 200:
                return True
        self.server.end(dataset, opened, draft, "discard")
        return False

    def runs(self, words: Sequence[str]) -> Result:
        if (key := tuple(words)) not in self.ran:
            for each in (self.published, self.said, self.unheld):
                each.clear()
            err = self.cli(*words).err
            assert not unsaid(words, err), (words, err)
            refusals = [each.model_dump(mode="json") for each in self.said[-1]] if self.said else []
            self.ran[key] = Result(self.published[0] if self.published else None, refusals, err)
            if self.published:
                self.ran[key].refusals = []
            assert len(self.unheld) <= 2, "it is built once more, and no more"
            own = [each.model_dump(mode="json") for each in (self.unheld or [()])[-1]]
            theirs = [each for each in refusals if each["code"] != "CURATION_MOVED"]
            assert not own or theirs == own, "a refusal is as it always was"
        return self.ran[key]

    def comes_to(self, dataset: str, mode: str) -> Result:
        """What a dataset comes to once what is moved is kept, as was printed, or given up: as was
        printed where a release was built, and else by who names it."""
        found = self.runs(["reimport", *self.words, dataset, self.named])
        if any("same" in each for each in questions(found.refusals).values()):
            # Who says that it is the same is asked for the rest then.
            assert not found.options(), "there is no command to add one to yet"
            found = self.runs(found.commands()[0])
            self.same += 1
        refusals, asked = found.refusals, questions(found.refusals)
        if mode == "kept" and any("keeps" in each for each in asked.values()):
            return self.runs(found.commands()[0])
        moved = {(at, one) for at, each in asked.items() for one in each.get("keeps", ())}
        commands = found.commands()
        if moved and (others(found.refusals) or len(commands) == 1):
            assert not found.options(), "there is no command to add one to yet"
            [end] = [each for each in commands[0] if each.startswith("--expected=")]
            ups = [f"--gives-up-settings={at}{one.removeprefix('all')}" for at, one in moved]
            found = self.runs(["reimport", *self.words, end, *sorted(ups), dataset, self.named])
        elif moved:
            found = self.runs(commands[-1])
            moved = {(at, one) for at, some in naming(refusals).items() for one in some}
        return replace(found, moved=moved)

    def intact(self, dataset: str, release: Mapping[str, Any], places: frozenset[Place]) -> bool:
        """Whether each setting is in the release as it was set."""
        were = self.were[dataset]
        for identifier, pointer in places:
            was, now = were.get(identifier), release.get(identifier)
            if was is None or now is None:
                return False
            if pointer != "all" and pointer not in was.curation:  # It was removed.
                if pointer in now.curation:
                    return False
                continue
            for at, entry in was.curation.items():
                if entry.status != "asserted" or pointer not in ("all", at):
                    continue
                name = at.rpartition("/")[2]
                if at not in now.curation or now.curation[at].status != "asserted":
                    return False
                if at != "/label" and getattr(was.fields, name) != getattr(now.fields, name):
                    return False
        return True


def less_(held: frozenset[Place], ended: set[Place]) -> frozenset[Place]:
    return frozenset(each for each in held if not {each, (each[0], "all")} & ended)


def without_its_keep(words: Sequence[str], option: str) -> list[str]:
    """The command with an option in the place of its ``--keeps``, as its line says to."""
    at = option.partition("/")[0]
    left = [each for each in words if each not in (f"--keeps={option}", f"--keeps={at}")]
    if not any(each.startswith(("--keeps=", "--same=")) for each in left):
        left = [each for each in left if not each.startswith("--read=")]
    before = left.index("reimport") + 1
    return [*left[:before], f"--gives-up-settings={option}", *left[before:]]


@pytest.mark.parametrize("name", SCENARIOS)
def test_each_setting_that_is_enough_is_named_and_publishes_with_all_else_intact(
    name: str, make_server: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = Runs(SCENARIOS[name], make_server, tmp_path / "state", monkeypatch)
    assert len(runs.datasets) > len(SCENARIOS[name].settings)
    found = {
        (held, mode): runs.comes_to(dataset, mode)
        for held, dataset in runs.datasets.items()
        for mode in MODES
    }
    enough = refusing = 0
    for (held, mode), one in found.items():
        dataset, case = runs.datasets[held], (sorted(held), mode)
        if one.release is not None:
            assert runs.intact(dataset, one.release, less_(held, one.moved)), (case, "unsaid")
            continue
        refusing += 1
        asked, every = questions(one.refusals), naming(one.refusals)
        named = {(at, each) for at, some in every.items() for each in some}
        unnamed = {each for each in held if not {each, (each[0], "all")} & named}
        assert not unnamed, (case, "it is not named")
        assert not others(one.refusals, TRIED), case
        kept = found[held, "kept"].release
        if mode == "given up" and kept is not None:
            assert {*keeping(one.refusals)["keeps"]} == {at for at, _ in one.moved}, case
        for each in held:
            less = found.get((held - {each}, mode))
            if less is None or less.release is None:
                continue
            rest = less_(held - {each}, less.moved)
            if not runs.intact(runs.datasets[held - {each}], less.release, rest):
                continue
            enough += 1
            places = [each, (each[0], "all")]
            if any(one_ in asked.get(at, {}).get("gives_up.settings", ()) for at, one_ in places):
                # It fell, and is asked for by its id: the command that gives up what ends.
                again = runs.runs(one.commands()[-1])
            else:
                names = [at + pointer.removeprefix("all") for at, pointer in places]
                [option] = [at for at in one.options() if at in names]
                again = runs.runs(without_its_keep(one.adds(), option))
            assert again.release is not None, (case, each, again.err[-900:])
            assert runs.intact(dataset, again.release, less_(held - {each}, one.moved)), (
                case,
                each,
            )
    print(name, len(runs.datasets), refusing, enough)
    assert refusing
    assert bool(runs.same) == ("id another file has" in name)
    assert enough >= SCENARIOS[name].enough, enough
