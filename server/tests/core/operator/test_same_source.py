"""A re-import's ``same`` is of the source that was asked about (SPEC D488): with the ``read`` of
another source, or none, it is taken for nothing, and what moved in this one is asked about."""

import itertools
import json
import shutil
from collections.abc import Iterator, Sequence
from typing import Any

import pytest
from tests.core.importers.asking import OTHER, keeping, questions, reading, unsaid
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
from tests.core.operator.test_keep_hiding_shown import KEYS, table
from tests.core.operator.test_keep_hiding_ways import AREAS, ROWS, Cells, File, lists, marks

from aibi.core.schema.operator import STALE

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
    at.mkdir()
    for name, columns in tables.items():
        rows = [",".join(row) for row in zip(*columns.values(), strict=True)]
        (at / f"{name}.csv").write_text("\n".join([",".join(columns), *rows, ""]))
    return {"source": {"path": str(at)}}


def answer(server: Server, refusals: list[Json], dataset: str = "d") -> Json:
    """All that ``refusals`` ask about by ``same``, as they say to answer it."""
    ids = [at for at, each in questions(refusals).items() if "same" in each]
    return {
        "expected": server.store.latest(dataset).manifest,
        "same": ids,
        "read": reading(refusals),
    }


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
        if not given["same"]:
            continue
        turns += 1
        before = server.store.latest(probe).manifest
        found = server.post(AT.format(probe), {**source(server, now, kind), **given})
        if was == now:  # Written and read again.
            assert found.status_code == 200, found.text
            assert last(server)["same"] == given["same"]
        elif own.status_code == 200:
            # Nothing is asked of it, so it is published as it is without an answer.
            assert found.status_code == 200, found.text
            assert release(probe) == alone
            assert "same" not in last(server)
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
    for read in ({}, {"read": OTHER}):
        refused = file.send(body, **{k: v for k, v in given.items() if k != "read"}, **read)
        assert plain(refused.json()["refusals"]) == asked
        assert stale(refused.json()["refusals"]) == ["/descriptors/t.code"]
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
    assert not [each for each in command(again.err) if each.startswith(("--same", "--read"))]
    assert "--gives-up-settings=t.code" in command(again.err)


def test_same_beside_keeps_and_beside_what_is_given_up(server: Server, file: File) -> None:
    """One ``read`` for both, and of another source neither is taken; what is given up is not bound
    to one."""
    halves = [f"{row}.5" for row in range(ROWS)]
    columns = {"id": KEYS, "code": AREAS, "zip": marks("1", "2"), "gone": AREAS}
    first = table(server, file, **columns)
    assert server.post("/operator/datasets/d/import", first).status_code == 200
    server.curate("d", hide("t.code"), set_("t.zip", "datatype", "string"), hide("t.gone"))
    now: dict[str, Cells] = {"id": KEYS, "code!": AREAS, "zip": halves, "new": PLAIN}
    body = put(server, **now)
    refused = file.send(body)
    assert sorted(codes(refused)) == moved("t.code", "t.gone", "t.zip")
    asked = refused.json()["refusals"]
    given = {
        **answer(server, asked),
        **keeping(asked),
        "gives_up": {"settings": {"t.gone": ["all"]}},
    }
    assert given["keeps"].keys() == {"t.zip"}
    for columns, read in (({**now, "code!": PLAIN, "new": AREAS}, {}), (now, {"read": OTHER})):
        refused = file.send(put(server, **columns), **{**given, **read})
        assert sorted(codes(refused)) == moved("t.code", "t.zip")
        assert sorted(stale(refused.json()["refusals"])) == [
            "/descriptors/t.code",
            "/descriptors/t.zip",
        ]
    assert codes(file.send(body, **{**given, "same": []})) == moved("t.code")
    assert codes(file.send(body, **{**given, "keeps": {}})) == moved("t.zip")
    assert codes(file.send(body, **given)) == []
    assert descriptors(server)["t.code"].fields.identifier is True
    assert {"same", "keeps"} <= last(server).keys()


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
    assert "said to be the same still, of the source that --read names: t.code" in done.out
