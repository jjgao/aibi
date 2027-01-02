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
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from tests.core.importers.asking import (
    OTHER,
    STALE,
    UNASKED,
    answering,
    answers,
    questions,
    reading,
    unsaid,
)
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
from aibi.core.importers import run
from aibi.core.importers.confine import Confinement
from aibi.core.importers.errors import ImportRefused
from aibi.core.importers.run import reimport_dataset
from aibi.core.schema.catalog import DescribeColumn
from aibi.core.schema.descriptors import (
    ColumnDescriptor,
    DatasetDescriptor,
    Descriptor,
    Disclosure,
)
from aibi.core.schema.limits import ImportLimits
from aibi.core.schema.pack_api import ImportOptions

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


def answer(refusals: list[Json]) -> Json:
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
        **{name: reading(refusals, name) for name in ("expected", "read")},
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
    refused = file.send(body, **answer(asked))
    assert codes(refused) == moved("t.code")
    [said] = refused.json()["refusals"]
    assert "[area]" in words(said)
    assert "[area]" not in words(asked[0])
    assert stale([said]) == ["/descriptors/t.code"]
    assert not lists(server, "sec1")
    # Of the file as it is now, it is taken, and shows what its question says.
    assert codes(file.send(body, **answer([said]))) == []
    assert lists(server, "sec1")
    assert last(server)["same"] == ["t.code"]


@pytest.mark.parametrize(("kind", "now"), [(k, at) for k, some in SOURCES.items() for at in some])
def test_the_same_of_a_source_is_taken_for_that_source_alone(
    server: Server, kind: str, now: Place
) -> None:
    """Every pair of sources: what one asks, and its answer for the other, which is never published:
    what is asked of the other is, or else the answer is refused."""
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

    datasets = fresh()
    dataset = next(datasets)
    own = server.post(AT.format(dataset), source(server, now, kind))
    mine = own.json().get("refusals", [])
    unchanged = [each["code"] for each in mine] == ["NO_CHANGE"]
    turns = 0
    probe = next(datasets)
    for was in SOURCES[kind]:
        refusals = server.post(AT.format(probe), source(server, was, kind)).json().get("refusals")
        if refusals is None:
            probe = next(datasets)
            continue
        given = answer(refusals)
        if [*given] == ["expected", "read"]:
            continue
        turns += 1
        before = server.store.latest(probe).manifest
        found = server.post(AT.format(probe), {**source(server, now, kind), **given})
        if was == now:  # Written and read again.
            assert found.status_code == 200, found.text
            assert last(server).get("same") == given.get("same")
        elif own.status_code == 200:
            # Nothing is asked of it, and without the answer it is published.
            assert codes(found) == [("CONFLICT", "/read")]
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
    given = answer(asked)
    assert asked[0]["alternatives"] == [
        {"text": "same"},
        *(
            {"text": "expected"},
            {"data": latest(server)},
            {"text": "read"},
            {"data": given["read"]},
        ),
    ]
    for read in ({"read": None}, {"read": OTHER}):
        refused = file.send(body, **{**given, **read})
        assert plain(refused.json()["refusals"]) == asked
        assert stale(refused.json()["refusals"]) == ["/descriptors/t.code"]
    nothing = {"tables": [], "disclosure": False}
    assert file.send(body, gives_up=nothing).json()["refusals"] == asked, "no answer, of no source"
    alone = {"expected": given["expected"], "read": given["read"]}
    for none in ({}, {"gives_up": None}, *({"gives_up": each} for each in ({}, nothing))):
        assert codes(file.send(body, **alone, **none)) == [("INVALID_VALUE", "/read")]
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
    given = {**source(server, ("area", None)), **answer(asked)}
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
    assert "  the same still, as said: t.code\n" in done.out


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
        held.append((now, refusals, given := answer(refusals)))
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
    given = up(answer(asked.json()["refusals"]))
    flags = options(given)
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
    done = server.post(AT.format("d"), {**body, **up(answer(own))})
    assert done.status_code == 200, done.text
    assert listed(server, case.shows, floor), "the question of it said so"


# --- Where nothing is asked of the source as it is ------------------------------------------------

BACK = {
    "a table that is back": Case(
        Next({"visits": rows("s"), "crews": rows("c"), "rest": rows("o")}),
        (set_("visits", "withhold_under_k"), set_("crews", "withhold_under_k")),
        Next({"crews": rows("c"), "rest": rows("o")}),
        Next({"visits": rows("s"), "crews": rows("c"), "rest": rows("o")}),
        "s1",
    ),
    "a column that is back, beside a copy of it": Case(
        Next(t(code=AREAS)),
        (hide("t.code"),),
        Next(t(**{"code!": AREAS})),
        Next(t(code=AREAS, zip=AREAS, new=PLAIN)),
        "sec1",
    ),
    "a limit that is back": Case(
        Next(t(code=FEW), 5), (), Next(t(code=FEW), 4), Next(t(code=FEW, new=PLAIN), 5), "few"
    ),
}


def options(given: Json) -> list[str]:
    """An answer as the CLI takes it."""
    flags = [f"--{each}={given[each]}" for each in ("expected", "read") if given.get(each)]
    flags += [f"--same={at}" for at in given.get("same", ())]
    gives = given.get("gives_up", {})
    for name, some in (("keeps", given.get("keeps", {})), ("gives-up-settings", gives)):
        some = some.get("settings", {}) if some is gives else some
        flags += [f"--{name}={at}{one}".removesuffix("all") for at in some for one in some[at]]
    flags += [f"--gives-up={at}" for at in gives.get("tables", ())]
    return flags + ["--gives-up-disclosure"] * ("disclosure" in gives)


@pytest.mark.parametrize("name", BACK)
def test_an_answer_to_what_is_not_asked_any_more_is_refused_and_not_left_out(
    server: Server, ledger: Ledger, run_cli: Cli, name: str
) -> None:
    """The file was put right after the question, and asks nothing: what was answered is untrue of
    it, and to publish as if it had been taken would show what the operator was not told of."""
    case = BACK[name]
    body = {**written(server, ledger, case.first), "name": "d"}
    assert server.post("/operator/datasets/d/import", body).status_code == 200
    if case.sets:
        server.curate("d", *case.sets)
    asked = server.post(AT.format("d"), written(server, ledger, case.asked)).json()["refusals"]
    given, of = answer(asked), latest(server)
    body = written(server, ledger, case.changed)
    for read in (given["read"], None, OTHER):
        refused = server.post(AT.format("d"), {**body, **given, "read": read})
        assert codes(refused) == [("CONFLICT", "/read")]
        [said] = refused.json()["refusals"]
        assert words(said) == STALE + UNASKED
    flags = options(given)
    pack = ["--pack=ledger"] if "pack" in body else []
    ran = ["reimport", *flags, *pack, "d", body["source"]["path"]]
    again = run_cli(*ran)
    assert (again.code, again.out) == (1, "")
    assert STALE + UNASKED in again.err
    assert latest(server) == of
    without = command(again.err)
    assert not {*flags[1:]} & {*without}
    assert f"--expected={of}" in without
    assert unsaid(ran, again.err) == []
    done = run_cli(*without)
    assert done.code == 0, done.err
    assert "as asked" not in done.out
    assert "as said" not in done.out
    assert not {"same", "keeps", "gives_up"} & last(server).keys()


def test_a_script_that_gave_a_table_up_does_not_give_the_next_file_s_up(
    server: Server, ledger: Ledger, run_cli: Cli
) -> None:
    """The command that an operator keeps and runs each month, as it was and for the release that it
    made: the next file has the table again, whose rows nothing hides any more."""
    case = BACK["a table that is back"]
    body = written(server, ledger, case.first)
    assert server.post("/operator/datasets/d/import", body).status_code == 200
    server.curate("d", *case.sets)
    asked = server.post(AT.format("d"), written(server, ledger, case.asked)).json()["refusals"]
    of, path = latest(server), body["source"]["path"]
    script = ["reimport", *options(answer(asked)), "d", path]
    first_ = run_cli(*script)
    assert first_.code == 0, first_.err
    made = latest(server)
    written(server, ledger, case.changed)
    again = run_cli(*script)
    assert again.code == 1
    assert "The latest published release is not the one named" in again.err
    again = run_cli(*(each.replace(of, made) for each in script))
    assert again.code == 1
    assert STALE + UNASKED in again.err
    assert latest(server) == made
    assert not listed(server, case.shows, 5)


# --- The release, and what is said once it is published ------------------------------------------


def test_every_member_of_an_answer_is_of_the_release_that_was_asked_about(
    server: Server, ledger: Ledger
) -> None:
    """Each alone and all of them: without ``expected``, and with that of a release that another
    has come after, nothing is published (``gives_up.disclosure`` was said of a limit of 5, which an
    operator has made 20 since)."""
    first(server, ledger)
    body = written(server, ledger, ALL[0])
    given = answer(server.post(AT.format("d"), body).json()["refusals"])
    every = [given, *parts(given)]
    assert len(every) == 6
    of = latest(server)
    assert given["expected"] == of
    for part in every:
        refused = server.post(AT.format("d"), {**body, **part, "expected": None})
        assert codes(refused) == [("INVALID_VALUE", "/expected")], part
        assert f"[{of}]" in words(refused.json()["refusals"][0])
    server.curate("d", set_("dataset", "disclosure", {"min_cell_count": 20}))
    now = latest(server)
    for part in every:
        refused = server.post(AT.format("d"), {**body, **part})
        assert [code for code, _ in codes(refused)] == ["CONFLICT"], part
        assert "is not the one named" in words(refused.json()["refusals"][0])
    assert latest(server) == now


def test_the_helpers_fill_in_nothing_that_has_changed_since_it_was_asked_about(
    server: Server, file: File
) -> None:
    """A test that publishes, or changes the file, between the question and the answer says which
    of them its answer is of, or fails: what is filled in would be of what nobody was asked."""
    file.import_(code=AREAS)
    server.curate("d", hide("t.code"))
    of: Any = SimpleNamespace(dataset="d")
    send = answering(reimport_by(server))
    body = source(server, ("code!", None))
    path = Path(body["source"]["path"])

    def ask() -> None:
        assert codes(file.send(body)) == moved("t.code")
        with pytest.raises(ImportRefused):
            send(server.store, path, of)

    def answered(says: str) -> None:
        with pytest.raises(AssertionError, match=says):
            file.send(body, same=["t.code"])
        with pytest.raises(AssertionError, match=says):
            send(server.store, path, of, same=["t.code"])

    ask()
    source(server, ("area", None))
    answered("give read")
    ask()
    server.curate("d", hide("t.id"))
    answered("give expected")
    ask()
    assert codes(file.send(body, gives_up={"settings": {"t.code": ["all"]}})) == []


def reimport_by(server: Server) -> Any:
    """``reimport_dataset`` of a path, as the server's import directories confine it."""

    def sent(store: Any, path: Path, of: Any, **given: Any) -> Any:
        reader = Confinement.of(server.imports)
        options = ImportOptions(
            dataset=of.dataset, reader=reader, limits=ImportLimits(), at=store.now()
        )
        by = "operator:ada"
        return reimport_dataset(store, reader.confine(path), options, by, **given)

    return sent


@pytest.mark.parametrize("turn", range(len(ALL)))
def test_the_cli_says_all_that_it_answered_once_it_is_published(
    server: Server, ledger: Ledger, run_cli: Cli, turn: int
) -> None:
    """An answer is taken whole or refused, so that each part of it is so of what is published."""
    first(server, ledger)
    body = written(server, ledger, ALL[turn])
    given = answer(server.post(AT.format("d"), body).json()["refusals"])
    done = run_cli("reimport", *options(given), "--pack=ledger", "d", body["source"]["path"])
    assert done.code == 0, done.err
    gives = given.get("gives_up", {})

    def ids(some: dict[str, list[str]]) -> list[str]:
        return [(at + one).removesuffix("all") for at, each in some.items() for one in each]

    says = {
        "given up, as asked: withhold_under_k of": gives.get("tables"),
        "given up, as asked: what was set, on": ids(gives.get("settings", {})),
        "kept, as asked: what was set, on": ids(given.get("keeps", {})),
        "the same still, as said:": given.get("same"),
    }
    lines = [f"  {says_} {', '.join(some)}" for says_, some in says.items() if some]
    lines += ["  given up, as asked: the dataset's disclosure setting"] * ("disclosure" in gives)
    assert lines, "the source asks"
    published, *rest = done.out.splitlines()
    assert published.startswith("Published d @3 ")
    assert rest[: len(lines)] == lines
    assert not [each for each in rest[len(lines) :] if "as asked" in each or "as said" in each]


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
    assert reading(of, "expected") == before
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


def test_an_answer_whose_source_is_too_large_to_hash_names_the_limit(
    server: Server, file: File, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As the same source does without an answer, where it is hashed to be built."""

    def large(*_: Any) -> str:
        raise MemoryError

    file.import_(code=AREAS)
    monkeypatch.setattr(run, "read_digest", large)
    refused = file.send(source(server, ("code!", None)), same=["t.code"], read=OTHER)
    assert [code for code, _ in codes(refused)] == ["LIMIT_EXCEEDED"]
    assert refused.json()["refusals"][0]["limit"]["name"] == "import_bytes"


class Apart(Ledger):
    """An importer that gives another limit than it infers, and infers another type than it gives
    where one is ``inferred``."""

    gives: int = 5
    inferred: str | None = None

    def told(self, descriptor: Descriptor, at: str) -> Descriptor:
        found = super().told(descriptor, at)
        if isinstance(found, ColumnDescriptor) and found.id == "t.code" and self.inferred:
            entry = found.curation["/fields/datatype"].model_copy(
                update={"inferred": self.inferred}
            )
            return found.model_copy(
                update={"curation": {**found.curation, "/fields/datatype": entry}}
            )
        if not isinstance(found, DatasetDescriptor):
            return found
        disclosure = Disclosure(min_cell_count=self.gives)
        fields = found.fields.model_copy(update={"disclosure": disclosure})
        return found.model_copy(update={"fields": fields})


def test_no_two_questions_of_what_a_pack_gives_and_infers_have_one_read(make_server: Any) -> None:
    """The question is of what the release would have, which is the value, and not of what is
    inferred beside it."""
    apart = Apart(settings={"min_cell_count": 5})
    server = make_server(registry=registry(apart))
    body = {**put(server, id=KEYS, code=PLAIN), "pack": "ledger"}
    assert server.post("/operator/datasets/d/import", body).status_code == 200
    asked: list[tuple[str | None, str]] = []
    for apart.gives, inferred in itertools.product((2, 3, 4), (4, 5, 6)):
        apart.settings = {"min_cell_count": inferred}
        asked.append(asks(server, body))
    told_apart(asked)
    assert len({question for read, question in asked if read}) == 3
    # What is inferred is what the question says of a field that an operator set.
    apart.gives, apart.settings = 5, {"min_cell_count": 5}
    server.curate("d", set_("t.code", "datatype", "string"))
    asked = []
    for apart.inferred in ("number", "date", "boolean"):
        asked.append(asks(server, body))
    told_apart(asked)
    assert len({question for read, question in asked if read}) == 3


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
