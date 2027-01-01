"""An answer to a re-import is of the source that was asked about (SPEC D488): with the ``read`` of
another source, or none, nothing of it is taken (``same``, ``keeps``, and ``gives_up`` with its
``settings``, ``tables`` and ``disclosure``), and what this source does is asked about.

What is expected is read from the questions, asked of the same source without an answer, and from
what the public tools list; nothing here reads how an answer is held to its source. Two questions
that differ in any word have two ``read``s."""

import itertools
import json
import shutil
import zipfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any

import pytest
from tests.core.importers.asking import OTHER, STALE, answers, questions, reading, unsaid
from tests.core.importers.builders import build_xlsx
from tests.core.operator.conftest import Cli
from tests.core.operator.test_curation_moved import (
    codes,
    command,
    descriptors,
    hide,
    moved,
    set_,
    words,
)
from tests.core.operator.test_keep_hiding_shown import KEYS
from tests.core.operator.test_keep_hiding_ways import (
    AREAS,
    ROWS,
    TEXT,
    ZIPS,
    Cells,
    File,
    lists,
    marks,
)
from tests.core.operator.test_protection import Ledger, registry

from aibi.core.catalog.service import Catalog
from aibi.core.schema.catalog import DescribeColumn

Json = dict[str, Any]
Server = Any
Place = tuple[str | None, str | None]

PLAIN = marks("ok0", "ok1")
AT = "/operator/datasets/{}/reimport"

HEADERS = (None, "code", "code!", "code?", "area")
"""Where a column may be in the next source: nowhere, under the header that it had, under two that
an id is made of alike, and under another."""
FILES = (None, "t", "t!", "seen")
"""Where a table may be, alike."""


def places(names: Sequence[str | None]) -> list[Place]:
    """Each place of what was hidden and of another column or table."""
    return [(s, p) for s, p in itertools.product(names, names) if s is None or s != p]


SOURCES = {"column": places(HEADERS), "table": places(FILES)}


@pytest.fixture
def file(server: Server) -> File:
    return File(server)


def source(server: Server, place: Place, kind: str = "column") -> Json:
    """The source of ``place``, written over the last one at the path that the operator gives."""
    found = {at: cells for at, cells in zip(place, (AREAS, PLAIN), strict=True) if at is not None}
    if kind == "column":
        return put(server, id=KEYS, **found)
    tables = {at: {"id": KEYS, "code": cells} for at, cells in found.items()}
    return put_all(server, {"rest": {"id": KEYS}, **tables})


def put(server: Server, **columns: Cells) -> Json:
    return put_all(server, {"t": columns})


def put_all(server: Server, tables: dict[str, dict[str, Cells]]) -> Json:
    at = server.imports / "next"
    shutil.rmtree(at, ignore_errors=True)
    for name, columns in tables.items():
        (at / name).parent.mkdir(parents=True, exist_ok=True)
        rows = [",".join(row) for row in zip(*columns.values(), strict=True)]
        (at / f"{name}.csv").write_text("\n".join([",".join(columns), *rows, ""]))
    if any("/" in name for name in tables):
        return {"source": {"path": shutil.make_archive(str(at), "zip", at)}}
    return {"source": {"path": str(at)}}


def latest(server: Server, dataset: str = "d") -> str:
    found: str = server.store.latest(dataset).manifest
    return found


def answer(server: Server, refusals: list[Json], dataset: str = "d") -> Json:
    """All that ``refusals`` ask about, answered as they say: kept or the same where that is an
    answer, and given up where nothing else is."""
    asked = questions(refusals)
    lost = [each["path"] for each in refusals if each["code"] == "PROTECTION_LOST"]
    tables = [at.split("/")[2] for at in lost if at.endswith("/withhold_under_k")]
    gives = {
        "settings": {at: ["all"] for at, each in asked.items() if not {"same", "keeps"} & {*each}},
        "tables": tables,
        "disclosure": len(lost) > len(tables),
    }
    given = {
        "same": [at for at, each in asked.items() if "same" in each],
        "keeps": {at: each["keeps"] for at, each in asked.items() if "keeps" in each},
        "gives_up": {name: each for name, each in gives.items() if each},
    }
    return {
        "expected": latest(server, dataset),
        "read": reading(refusals),
        **{name: each for name, each in given.items() if each},
    }


def parts(given: Json) -> Iterator[Json]:
    """Each member of an answer alone, with the source and the release that it names."""
    of = {name: given[name] for name in ("expected", "read")}
    yield from ({**of, name: given[name]} for name in ("same", "keeps") if name in given)
    yield from ({**of, "gives_up": {k: v}} for k, v in given.get("gives_up", {}).items())


def plain(refusals: list[Json]) -> list[Json]:
    """The refusals without the sentence that says that the source is another."""
    return [
        {**each, "message": [part for part in each["message"] if part.get("text") != STALE]}
        for each in refusals
    ]


def stale(refusals: list[Json]) -> list[str]:
    """The paths of those that say so first."""
    return [each["path"] for each in refusals if words(each).startswith(STALE)]


def last(server: Server) -> Json:
    [(detail,)] = server.store.db.connection.execute(
        "SELECT detail FROM audit WHERE action = 'reimport' ORDER BY id DESC LIMIT 1"
    ).fetchall()
    return json.loads(detail)


def test_what_was_said_of_a_file_is_not_taken_once_the_file_is_another(
    server: Server, file: File
) -> None:
    """The fault: ``code!`` was the hidden column, and is then another, with the hidden values under
    a header of their own, where the answer would have shown them."""
    file.import_(code=AREAS)
    server.curate("d", hide("t.code"))
    body = source(server, ("code!", None))
    asked = file.send(body).json()["refusals"]
    assert codes(file.send(body)) == moved("t.code")
    source(server, ("area", "code?"))
    refused = file.send(body, **answer(server, asked))
    assert codes(refused) == moved("t.code")
    [said] = refused.json()["refusals"]
    assert "[area]" in words(said)
    assert "[area]" not in words(asked[0])
    assert stale([said]) == ["/descriptors/t.code"]
    assert not lists(server, "sec1")
    # Of the file as it is now, it is taken, and shows what its question says.
    assert codes(file.send(body, **answer(server, [said]))) == []
    assert lists(server, "sec1")
    assert last(server)["same"] == ["t.code"]


@pytest.mark.parametrize(("kind", "now"), [(k, at) for k, some in SOURCES.items() for at in some])
def test_the_same_of_a_source_is_taken_for_that_source_alone(
    server: Server, kind: str, now: Place
) -> None:
    """Every pair of sources: what one asks, and its answer for the other."""
    names = (f"d{turn}" for turn in itertools.count())

    def fresh() -> Iterator[str]:
        for name in names:
            first = {
                **source(server, ("code" if kind == "column" else "t", None), kind),
                "name": name,
            }
            assert server.post(f"/operator/datasets/{name}/import", first).status_code == 200
            server.curate(name, hide("t.code"))
            yield name

    def release(name: str) -> list[Any]:
        found = server.store.descriptors(server.store.latest(name).manifest)
        return [(each.id, each.fields) for each in found if each.id != "dataset"]

    datasets = fresh()
    dataset = next(datasets)
    own = server.post(AT.format(dataset), source(server, now, kind))
    mine = own.json().get("refusals", [])
    unchanged = [each["code"] for each in mine] == ["NO_CHANGE"]
    alone, turns = release(dataset), 0
    probe = next(datasets)
    for was in SOURCES[kind]:
        refusals = server.post(AT.format(probe), source(server, was, kind)).json().get("refusals")
        if refusals is None:
            probe = next(datasets)
            continue
        given = answer(server, refusals, probe)
        if [*given] == ["expected", "read"]:
            continue
        turns += 1
        before = server.store.latest(probe).manifest
        found = server.post(AT.format(probe), {**source(server, now, kind), **given})
        if was == now:  # Written and read again.
            assert found.status_code == 200, found.text
            assert last(server).get("same") == given.get("same")
        elif own.status_code == 200:
            # Nothing is asked of it, so it is published as it is without an answer.
            assert found.status_code == 200, found.text
            assert release(probe) == alone
            assert not {"same", "gives_up"} & last(server).keys()
        else:
            assert found.status_code == own.status_code, was
            there = found.json()["refusals"]
            if unchanged:
                assert codes(found) == codes(own)
            else:
                there_ = json.loads(json.dumps(plain(there)).replace(before, "?"))
                latest = server.store.latest(dataset).manifest
                assert there_ == json.loads(json.dumps(mine).replace(latest, "?")), was
                assert stale(there) == [each["path"] for each in there], was
        if found.status_code == 200:
            probe = next(datasets)
        else:
            assert server.store.latest(probe).manifest == before
    assert turns >= (8 if kind == "column" else 4), "the sources that ask"


def test_without_read_it_is_asked_again_and_read_needs_something_to_be_of(
    server: Server, file: File
) -> None:
    file.import_(code=AREAS)
    server.curate("d", hide("t.code"))
    body = source(server, ("code!", None))
    asked = file.send(body).json()["refusals"]
    given = answer(server, asked)
    assert asked[0]["alternatives"] == [{"text": "same"}, {"text": "read"}, {"data": given["read"]}]
    for read in ({"read": None}, {"read": OTHER}):
        refused = file.send(body, **{**given, **read})
        assert plain(refused.json()["refusals"]) == asked
        assert stale(refused.json()["refusals"]) == ["/descriptors/t.code"]
    nothing = {"tables": [], "disclosure": False}
    assert file.send(body, gives_up=nothing).json()["refusals"] == asked, "no answer, of no source"
    alone = {"expected": given["expected"], "read": given["read"]}
    assert codes(file.send(body, **alone)) == [("INVALID_VALUE", "/read")]
    # Of the source that was asked about, an id that was not asked for is refused as before.
    more = {**given, "same": ["t.code", "t"]}
    assert codes(file.send(body, **more)) == [("INVALID_VALUE", "/same/1")]
    assert codes(file.send(body, **given)) == []


def test_what_is_gone_is_asked_about_of_the_source_as_it_is_now(
    server: Server, run_cli: Cli
) -> None:
    """Also where ``same`` was said of a column that the changed file has no more."""
    first = put(server, id=KEYS, code=AREAS)
    assert server.post("/operator/datasets/d/import", first).status_code == 200
    server.curate("d", hide("t.code"))
    asked = server.post(AT.format("d"), source(server, ("code!", None))).json()["refusals"]
    given = {**source(server, ("area", None)), **answer(server, asked)}
    refused = server.post(AT.format("d"), given)
    assert codes(refused) == moved("t.code")
    [said] = refused.json()["refusals"]
    assert said["alternatives"][0] == {"text": "gives_up.settings"}
    assert stale([said]) == ["/descriptors/t.code"]
    # No command repeats what was said of the other source.
    says = [f"--{name}={given[name]}" for name in ("expected", "read")]
    again = run_cli("reimport", *says, "--same=t.code", "d", given["source"]["path"])
    assert again.code != 0
    assert not [each for each in command(again.err) if each.startswith("--same")]
    assert f"--read={reading([said])}" in command(again.err)
    assert "--gives-up-settings=t.code" in command(again.err)


def test_the_cli_answers_for_the_source_that_it_was_asked_about(
    server: Server, file: File, run_cli: Cli
) -> None:
    """Each command as it was printed, over a file that is changed once in between."""
    file.import_(code=AREAS)
    server.curate("d", hide("t.code"))
    body = source(server, ("code!", None))
    ran = ["reimport", "d", body["source"]["path"]]
    first = run_cli(*ran)
    assert unsaid(ran, first.err) == []
    said = command(first.err)
    source(server, ("area", "code?"))
    second = run_cli(*said)
    assert second.code != 0
    assert STALE in second.err
    assert unsaid(said, second.err) == []
    again = command(second.err)
    reads = [[each for each in one if each.startswith("--read=")] for one in (said, again)]
    assert [len(each) for each in reads] == [1, 1]
    assert reads[0] != reads[1]
    assert [each for each in again if each.startswith("--same=")] == ["--same=t.code"]
    done = run_cli(*again)
    assert done.code == 0, done.err
    assert "same" not in done.out, "the server's answer does not say that it was taken"


# --- Every answer, and each part of it -----------------------------------------------------------

HALVES = [f"{row}.5" for row in range(ROWS)]
SHARE = marks("1", "2")
OWN, GONE, VISITS, CREWS = (marks(f"{of}0", f"{of}1") for of in ("rest", "gone", "visit", "crew"))


@dataclass(frozen=True)
class Next:
    """A source: its tables, and the ``min_cell_count`` that a pack's importer infers, where one
    reads it."""

    tables: dict[str, dict[str, Cells]]
    k: int | None = None


FACTORS: dict[str, tuple[dict[str, Cells], dict[str, Cells], dict[str, Cells]]] = {
    "code": ({"code": AREAS}, {"code!": AREAS}, {"area": AREAS, "code?": PLAIN}),
    "share": ({"share": SHARE}, {"share": HALVES}, {"share": ZIPS}),
    "gone": ({"gone": GONE}, {}, {"new": GONE}),
    "visits": ({"visits": VISITS}, {"seen": CREWS}, {"seen": VISITS}),
}
"""Of what is set on each, a source in which it stays, and two in which it moves: a column that is
another or the same, one whose cells are read otherwise, one that is gone, and a table that is
withheld, whose rows may have come under another name, or have."""


def made(**by: int) -> Next:
    """The source with each factor as numbered, and as it was where it isn't."""
    columns = [FACTORS[name][by.get(name, 0)] for name in ("code", "share", "gone")]
    [visits] = FACTORS["visits"][by.get("visits", 0)].items()
    return Next(
        {
            "t": {"id": KEYS, **{at: cells for some in columns for at, cells in some.items()}},
            "rest": {"id": KEYS, "code": OWN},
            visits[0]: {"id": [f"v{row}" for row in range(ROWS)], "code": visits[1]},
        },
        5 - by.get("k", 0),
    )


NAMES = (*FACTORS, "k")
ALL = [
    *(made(**dict.fromkeys(NAMES, turn)) for turn in (1, 2)),
    *(made(**{**dict.fromkeys(NAMES, 1), name: 2}) for name in NAMES),
    *(made(**{name: turn}) for name, turn in zip(NAMES, (2, 1, 2, 1, 2), strict=True)),
]
"""Every factor moved in one way or the other, each in the other way beside the rest, and alone."""


@pytest.fixture
def ledger() -> Ledger:
    return Ledger()


@pytest.fixture
def server(make_server: Any, ledger: Ledger) -> Server:
    """With a pack, whose importer infers the dataset's limit where a test says so."""
    return make_server(registry=registry(ledger))


def written(server: Server, ledger: Ledger, now: Next) -> Json:
    if now.k is None:
        return put_all(server, now.tables)
    ledger.settings = {"min_cell_count": now.k}
    return {**put_all(server, now.tables), "pack": "ledger"}


def first(server: Server, ledger: Ledger, dataset: str = "d") -> None:
    body = {**written(server, ledger, made()), "name": "d"}
    assert server.post(f"/operator/datasets/{dataset}/import", body).status_code == 200
    server.curate(
        dataset,
        *(hide("t.code"), hide("t.gone"), set_("t.share", "datatype", "string")),
        set_("visits", "withhold_under_k"),
    )


def test_an_answer_and_each_part_of_it_is_taken_for_its_source_alone(
    server: Server, ledger: Ledger
) -> None:
    """Every pair of sources that ask, and the whole answer of one, and each member alone, over the
    other: it is asked what it asks without an answer, in the same words but the first sentence, and
    nothing is published. Over its own source, a part leaves the rest to be asked about, and the
    whole is taken."""
    first(server, ledger)
    of, reads, held = latest(server), set[str](), list[tuple[Next, list[Json], Json]]()
    for now in ALL:
        refused = server.post(AT.format("d"), written(server, ledger, now))
        refusals = refused.json()["refusals"]
        held.append((now, refusals, given := answer(server, refusals)))
        reads.add(given["read"])
    assert len(reads) == len(ALL)
    members = {at for _, _, given in held for at in (*given, *given.get("gives_up", ()))}
    assert members >= {"same", "keeps", "settings", "tables", "disclosure"}
    for now, own, whole in held:
        body = written(server, ledger, now)
        for _, _, given in held:
            some = [*parts(given)]
            for part in (given, *(some if len(some) > 1 else ())):
                if part is whole:
                    continue
                found = server.post(AT.format("d"), {**body, **part})
                assert found.status_code == 409, found.text
                there = found.json()["refusals"]
                if given is whole:
                    assert stale(there) == []
                    assert len(there) < len(own)
                    assert all(each in own for each in there)
                else:
                    assert plain(there) == own
                    assert stale(there) == [each["path"] for each in own]
        assert latest(server) == of
    for turn, (now, _, whole) in enumerate(held):
        first(server, ledger, name := f"d{turn}")
        given = {**written(server, ledger, now), **whole, "expected": latest(server, name)}
        taken = server.post(AT.format(name), given)
        assert taken.status_code == 200, taken.text
        said = {each: last(server).get(each) for each in ("same", "keeps")}
        assert said == {each: whole.get(each) for each in said}


def up(given: Json) -> Json:
    """The answer, with what it keeps given up, so that it shows something."""
    settings = {**given.get("gives_up", {}).get("settings", {}), **given.get("keeps", {})}
    gives = {**given.get("gives_up", {}), **({"settings": settings} if settings else {})}
    return {name: each for name, each in given.items() if name != "keeps"} | {"gives_up": gives}


def listed(server: Server, value: str, floor: int | None) -> bool:
    """Whether a tool lists the value, under the dataset's limit and the server's."""
    found = Catalog(server.store, registry=None, floor=floor).describe_column
    columns = [at for at, each in descriptors(server).items() if each.kind == "column"]
    said = (found(DescribeColumn(dataset="d", column=at)).model_dump_json() for at in columns)
    return any(f'"value":{{"data":"{value}"}}' in each for each in said)


@dataclass(frozen=True)
class Case:
    """A file that is changed once between the question and the answer."""

    first: Next
    sets: tuple[Json, ...]
    asked: Next
    changed: Next
    shows: str
    """What no tool lists of ``changed`` but by an answer to its own question."""


def t(**columns: Cells) -> dict[str, dict[str, Cells]]:
    return {"t": {"id": KEYS, **columns}}


def rows(of: str) -> dict[str, Cells]:
    return {"id": [f"{of}{row}" for row in range(ROWS)], "code": marks(f"{of}0", f"{of}1")}


FEW = [*marks("com0", "com1")[3:], *["few"] * 3]
CASES = {
    "what is gone, and comes under another name": Case(
        Next(t(code=PLAIN, gone=AREAS)),
        (hide("t.gone"),),
        Next(t(code=PLAIN)),
        Next(t(code=PLAIN, area=AREAS)),
        "sec1",
    ),
    "beside one that is the same": Case(
        Next(t(code=PLAIN, gone=AREAS)),
        (hide("t.code"), hide("t.gone")),
        Next(t(**{"code!": PLAIN})),
        Next(t(**{"code?": PLAIN, "area": AREAS})),
        "sec1",
    ),
    "beside one that is put right": Case(
        Next(t(code=PLAIN, gone=AREAS)),
        (hide("t.code"), hide("t.gone")),
        Next(t(**{"code!": PLAIN})),
        Next(t(code=PLAIN, area=AREAS)),
        "sec1",
    ),
    "a type": Case(
        Next(t(code=TEXT)),
        (set_("t.code", "datatype", "string"),),
        Next(t(code=[str(1000 + row) for row in range(ROWS)])),
        Next(t(code=AREAS)),
        "sec1",
    ),
    "the folders of an archive": Case(
        Next({"berlin/visits": rows("b1"), "paris/visits": rows("p1")}),
        (hide("visits.code"),),
        Next({"berlin/visits": rows("a2"), "paris/visits": rows("b2")}),
        Next({"amsterdam/visits": rows("a2"), "berlin/visits": rows("b2")}),
        "b20",
    ),
    "a table that is withheld": Case(
        Next({"visits": rows("s"), "rest": rows("o")}),
        (set_("visits", "withhold_under_k"),),
        Next({"rest": rows("o"), "seen": rows("e")}),
        Next({"rest": rows("o"), "seen": rows("s")}),
        "s1",
    ),
    "the dataset's limit": Case(
        Next(t(code=FEW), 5), (), Next(t(code=FEW), 4), Next(t(code=FEW), 2), "few"
    ),
}


@pytest.mark.parametrize("name", CASES)
def test_a_file_that_is_changed_before_the_answer_is_asked_about_again(
    server: Server, ledger: Ledger, run_cli: Cli, name: str
) -> None:
    """By the API and by the CLI: what the question did not say is shown by no answer to it."""
    case = CASES[name]
    floor = 5 if case.changed.k is None else None
    body = {**written(server, ledger, case.first), "name": "d"}
    assert server.post("/operator/datasets/d/import", body).status_code == 200
    if case.sets:
        server.curate("d", *case.sets)
    asked = server.post(AT.format("d"), body := written(server, ledger, case.asked))
    given = up(answer(server, asked.json()["refusals"]))
    flags = [f"--{each}={given[each]}" for each in ("expected", "read")]
    flags += [f"--same={at}" for at in given.get("same", ())]
    gives = given.get("gives_up", {})
    settings = gives.get("settings", {}).items()
    flags += [f"--gives-up-settings={at}{one}" for at, some in settings for one in some]
    flags = [each.removesuffix("all") for each in flags]
    flags += [f"--gives-up={at}" for at in gives.get("tables", ())]
    flags += ["--gives-up-disclosure"] * ("disclosure" in gives)
    own = server.post(AT.format("d"), written(server, ledger, case.changed)).json()["refusals"]
    of = latest(server)
    for read in (given["read"], None, OTHER):
        found = server.post(AT.format("d"), {**body, **given, "read": read})
        assert plain(found.json()["refusals"]) == own
        assert len(stale(found.json()["refusals"])) == len(own)
    pack = ["--pack=ledger"] if "pack" in body else []
    ran = ["reimport", *flags, *pack, "d", body["source"]["path"]]
    again = run_cli(*ran)
    assert again.code == 1
    plain_ = run_cli(*(each for each in ran if each not in flags))
    assert again.err.replace(STALE, "") == plain_.err, "no command repeats what was answered"
    assert again.err.count(STALE) == len(own)
    assert unsaid(ran, again.err) == []
    assert latest(server) == of
    assert not listed(server, case.shows, floor)
    done = server.post(AT.format("d"), {**body, **up(answer(server, own))})
    assert done.status_code == 200, done.text
    assert listed(server, case.shows, floor), "the question of it said so"


# --- What the digest is of -----------------------------------------------------------------------


def told_apart(asked: Sequence[tuple[str | None, str]]) -> None:
    """No two questions have one ``read``."""
    by = dict[str, set[str]]()
    for read, question in asked:
        if read is not None:
            by.setdefault(read, set()).add(question)
    assert {read: some for read, some in by.items() if len(some) > 1} == {}


def asks(server: Server, body: Json) -> tuple[str | None, str]:
    """The ``read`` of what a source asks, and all else that it says."""
    before, found = latest(server), server.post(AT.format("d"), body)
    refusals = found.json().get("refusals", [])
    of = [each for each in refusals if each["code"] in ("CURATION_MOVED", "PROTECTION_LOST")]
    if not of:
        return None, ""
    said = [[each["path"], each["message"], answers(each) | {"read": []}] for each in of]
    return reading(of), json.dumps(said).replace(before, "?")


@pytest.mark.parametrize("kind", [*SOURCES, "every factor"])
def test_no_two_questions_of_the_sources_above_have_one_read(
    server: Server, ledger: Ledger, kind: str
) -> None:
    first(server, ledger)
    if kind == "every factor":
        bodies = (written(server, ledger, now) for now in ALL)
    else:
        bodies = ({**source(server, at, kind), "pack": "ledger"} for at in SOURCES[kind])
    told_apart(asked := [asks(server, body) for body in bodies])
    assert len({question for _, question in asked}) > 6


FOLDERS = ("", "amsterdam/", "berlin/", "paris/berlin/")


@pytest.mark.parametrize("withheld", [False, True])
@pytest.mark.parametrize("workbook", [False, True])
def test_no_two_questions_of_an_archive_have_one_read(
    server: Server, workbook: bool, withheld: bool
) -> None:
    """Its folders are in the questions, and in no row: two files of one name, or a workbook of two
    sheets, at every place, with the rows that each had and with others."""

    def body(at: Sequence[str], *of: str, sheet: str = "seen") -> Json:
        tables = [rows(each) for each in of]
        file = server.imports / "next.zip"
        with zipfile.ZipFile(file, "w") as archive:
            if workbook:
                sheets: Any = [
                    (name, [[*each], *map(list, zip(*each.values(), strict=True))])
                    for name, each in zip((sheet, "crews"), tables, strict=True)
                ]
                archive.writestr(f"{at[0]}book.xlsx", build_xlsx(sheets))
            else:
                for folder, each in zip(at, tables, strict=True):
                    lines = [",".join(each), *map(",".join, zip(*each.values(), strict=True))]
                    archive.writestr(f"{folder}visits.csv", "\n".join([*lines, ""]))
        return {"source": {"path": str(file)}}

    first_ = body(("berlin/", "paris/"), "b", "p", sheet="visits")
    assert server.post("/operator/datasets/d/import", first_).status_code == 200
    edit = set_("visits", "withhold_under_k") if withheld else hide("visits.code")
    server.curate("d", edit)
    both = [(at, at) for at in FOLDERS] if workbook else itertools.permutations(FOLDERS, 2)
    asked = [asks(server, body(at, *of)) for at in both for of in (("B", "P"), ("b", "P"))]
    told_apart(asked)
    assert len({question for read, question in asked if read}) > 3
