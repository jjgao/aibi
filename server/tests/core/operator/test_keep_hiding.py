"""What an operator set on a column that is there still is in the next release too, or the re-import
asks (SPEC D482), over every field that the models have.

**The domain.** A column of each type that the file importer infers, with few values and with many,
and one with a token that is read as missing (``WAS``). On each: every value of every field
(``test_every_field.COLUMN``: a field that is new to a model fails there until it has one), whatever
the importer inferred confirmed, and each inference removed. Then, under the same header, each other
column's cells, the same cells with odd ones among them, with another missing token, or none at all
(``NOW``); so that the inference under what is set is the same, another, gone, or new. And after
that the first cells again: what ended in one re-import shows in the next. The default run has four
columns and six changes (``HEADERS``, ``CHANGES``), which each mutant fails; the ``flagsweep`` job
has the rest of every change of eight columns, each question answered in one of the two ways
(``tests/core/flagsweep/test_keep_hiding_wide.py``).

**The oracle** knows neither ``curated.ALIKE``, nor ``carry``, nor what ends. It reads what the
tools serve (``test_every_field.served``: ``describe_column`` without a floor and under one, and in
one case ``summary.distribution`` and ``count_cohort`` too) of two datasets with the same cells: the
one that was curated and then re-imported, and one where the operator makes by hand, over the new
cells, the settings that nobody was asked about. They serve the same, or something ended in silence,
or was said to be kept and was not. A setting that a session refuses over the new cells cannot have
been kept.

**No more than the importer.** The second oracle is that plain import, of the same cells with
nothing set. Where the importer infers another value of a field than it did when that was set, what
is kept there shows no more of the column than the plain import does, without a floor and at 2, 3
and 5 (``more``): no list of values where that has a histogram or nothing, no histogram where it has
nothing, and no more values in a list.

**Not asked for nothing.** Each question has a ground: the importer infers another value of a field
that is asked for than it did when that was set; or, with all the settings of the column made by
hand over the new cells, the session refuses them.

Mutants: what is confirmed left out; a setting that ends in silence, by field; a removal consumed;
a move that is not asked for; only the first re-import judged."""

import csv
import io
import json
import zipfile
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import pytest
from tests.core.importers.asking import keeping, naming, questions
from tests.core.operator.test_every_field import (
    COLUMN,
    COLUMNS,
    NO_LIST,
    ROWS,
    TOOLS,
    WORKERS,
    Sources,
    served,
)

from aibi.core.catalog.service import Catalog
from aibi.core.schema.catalog import DescribeColumn

Server = Any
Json = dict[str, Any]
Cells = Callable[[int], str]


def token(of: Cells, code: str) -> Cells:
    return lambda row: code if row % 9 == 0 else of(row)


FEW = COLUMNS["text_few"]
WAS: dict[str, Cells] = {**COLUMNS, "text_coded": token(FEW, "NA")}
"""By header, the cells of each column of the first release."""


def odd(header: str) -> Cells:
    return lambda row: f"?{row % 3}" if row % 40 == 7 else WAS[header](row)


NOW: dict[str, Callable[[str], Cells]] = {
    **{name: lambda _, name=name: COLUMNS[name] for name in COLUMNS},
    "as it was, in another order": lambda header: lambda row: WAS[header](ROWS - 1 - row),
    "odd cells": odd,
    "another token": lambda header: token(WAS[header], "N/A"),
    "no cell": lambda _: lambda _row: "",
}
"""By name, the cells that each column has next, by the header."""
INFERRED = ("datatype", "identifier", "list_syntax", "missing_codes")


def settings(header: str) -> dict[str, list[Json]]:
    """By a name, the edits of each setting of a column."""
    found: dict[str, list[Json]] = {}
    text = header if header in COLUMNS else "text_few"
    for field, values in COLUMN.items():
        if field in ("derived", "absent", "source"):
            continue  # No session takes the first two of a column of a source.
        first = [NO_LIST] if field == "datatype" and header.startswith("list_") else []
        for at, value in enumerate(values(text)):
            edit = {"op": "set", "pointer": f"/fields/{field}", "value": value}
            found[f"{field}{at}"] = [*first, edit]
    for field in INFERRED:
        found[f"confirmed{field}"] = [{"op": "confirm", "pointers": [f"/fields/{field}"]}]
        gone = {"op": "remove", "pointer": f"/fields/{field}"}
        found[f"removed{field}"] = [
            *([NO_LIST] if field == "datatype" and header.startswith("list_") else []),
            gone,
        ]
    return found


def write(sources: Sources, made: Mapping[str, Cells]) -> Json:
    at = sources.server.imports / f"k{next(sources.turns)}.zip"
    lines = io.StringIO()
    out = csv.writer(lines, lineterminator="\n")
    out.writerow(["key", *made])
    out.writerows([f"k{row}", *(cell(row) for cell in made.values())] for row in range(ROWS))
    with zipfile.ZipFile(at, "w") as written:
        written.writestr("p.csv", lines.getvalue())
    return {"source": {"path": str(at)}}


def curate(sources: Sources, dataset: str, edits: Mapping[str, Sequence[Json]]) -> set[str]:
    """``Sources.curate``, a part at a time: a session takes 256 edits at once."""
    names = [*edits]
    parts = [names[start : start + 100] for start in range(0, len(names), 100)]
    return {
        taken
        for part in parts
        for taken in sources.curate(dataset, {name: edits[name] for name in part})
    }


def fields(server: Server, dataset: str) -> dict[str, Json]:
    """By header, the fields of each column of the latest release."""
    latest = server.store.latest(dataset).manifest
    return {
        each.id.partition(".")[2]: each.fields.model_dump(mode="json", exclude_unset=True)
        for each in server.store.descriptors(latest)
        if each.kind == "column"
    }


def forms(server: Server, dataset: str, headers: Sequence[str]) -> dict[str, list[Json]]:
    """By header, the distribution that is served without a floor and with each."""
    found: dict[str, list[Json]] = {header: [] for header in headers}
    for floor in (None, 2, 3, 5):
        catalog = Catalog(server.store, registry=None, floor=floor, workers=WORKERS)
        for header in headers:
            asked = DescribeColumn(dataset=dataset, column=f"p.{header}")
            said = catalog.describe_column(asked).statistics.distribution
            found[header].append(json.loads(said.model_dump_json()))
    return found


KINDS = ("none", "histogram", "categories")


def more(mine: Sequence[Json], theirs: Sequence[Json]) -> bool:
    """Whether the distributions of a column show more than others of the same cells."""
    kinds = (
        [KINDS.index(each["kind"]) if each.get("categories") != [] else 0 for each in side]
        for side in (mine, theirs)
    )
    if any(a > b for a, b in zip(*kinds, strict=True)):
        return True
    a, b = mine[0], theirs[0]
    return a["kind"] == b["kind"] == "categories" and len(a["categories"]) > len(b["categories"])


def of(edit: Json) -> str:
    """The field that an edit is of."""
    return (edit.get("pointer") or edit["pointers"][0]).removeprefix("/fields/")


def by_hand(edits: Sequence[Json], were: Json, now: Json) -> list[Json]:
    """The same settings made over other cells: what was confirmed is set, and what the importer
    does not infer there is not removed. A datatype that is no list's has no ``list_syntax``."""
    found: list[Json] = []
    for each in edits:
        name = of(each)
        if each["op"] == "confirm":
            each = {"op": "set", "pointer": f"/fields/{name}", "value": were[name]}
        if each["op"] == "remove" and name not in now:
            continue
        bare = "list_syntax" in now and NO_LIST not in found
        if name == "datatype" and bare and each.get("value") != "list<category>":
            found.append(NO_LIST)
        found.append(each)
    return found


def check(
    server: Server,
    next_: str,
    headers: Sequence[str],
    floors: Sequence[int | None],
    tools: Sequence[tuple[str, int]] = (),
    keeps: Callable[[str], bool] = lambda _: False,
) -> None:
    """What is asked for is kept, where it can be, of the columns that ``keeps`` names, and of the
    others given up."""
    sources = Sources(server)
    all_ = {
        f"{header}_{name}": (header, edits)
        for header in headers
        for name, edits in settings(header).items()
    }
    first = {name: WAS[header] for name, (header, _) in all_.items()}
    then = {name: NOW[next_](header) for name, (header, _) in all_.items()}

    def begin(dataset: str, made: Mapping[str, Cells]) -> dict[str, Json]:
        body = write(sources, made)
        answer = server.post(f"/operator/datasets/{dataset}/import", body)
        assert answer.status_code == 200, answer.text
        return fields(server, dataset)

    def make(dataset: str, edits: Mapping[str, Sequence[Json]]) -> set[str]:
        """The names whose edits a session takes, all of each; what has none is taken."""
        written = {
            name: [{**each, "descriptor": f"p.{name}"} for each in some]
            for name, some in edits.items()
            if some
        }
        return (edits.keys() - written.keys()) | curate(sources, dataset, written)

    were = begin("d", first)
    held = {
        name: list(edits)
        for name, (_, edits) in all_.items()
        if all(each["op"] == "set" or of(each) in were[name] for each in edits)
    }
    taken = make("d", held)
    held = {name: held[name] for name in sorted(taken)}
    assert len({name.rpartition("_")[2] for name in taken}) > 20
    seen = were
    for turn, made in enumerate((then, first)):
        body = write(sources, made)
        answer = server.post("/operator/datasets/d/reimport", body)
        ends: dict[str, set[str]] = {}
        stays: dict[str, set[str]] = {}
        given: Json = {}
        if answer.status_code == 409:
            refusals = answer.json()["refusals"]
            wanted = [each for each in refusals if keeps((each["path"] or "").rpartition("/p.")[2])]
            if given := keeping(wanted):
                stays = {
                    at.removeprefix("p."): {each.removeprefix("/fields/") for each in fields_}
                    for at, fields_ in given["keeps"].items()
                }
                given["expected"] = server.store.latest("d").manifest
                answer = server.post("/operator/datasets/d/reimport", {**body, **given})
        settings_: Json = {}
        while answer.status_code != 200:
            refusals = answer.json()["refusals"]
            if [each["code"] for each in refusals] == ["NO_CHANGE"]:
                break
            assert refusals[0]["code"] == "CURATION_MOVED", answer.text
            # Where the release is refused, all that is set on what is refused, whichever is why.
            refused = {
                (each["path"] or "").split("/")[2]
                for each in refusals
                if each["code"] != "CURATION_MOVED"
            }
            named = naming(refusals)
            more_ = {
                at: {*named[at]} - {*settings_.get(at, ())}
                for at in named
                if at in questions(refusals) or at in refused
            }
            assert any(more_.values()), answer.text
            for at, some in more_.items():
                name = at.removeprefix("p.")
                settings_[at] = sorted({*settings_.get(at, ()), *some})
                ends[name] = {each.removeprefix("/fields/") for each in settings_[at]}
                assert ends[name] <= {of(edit) for edit in held[name]}, "asked for what is not set"
                kept = {*questions(refusals).get(at, {}).get("keeps", [])}
                if given:
                    given["keeps"].pop(at, None)
                if keeps(name) and (left := kept - {*settings_[at]}):
                    given["keeps"][at] = sorted(left)
            answer = server.post(
                "/operator/datasets/d/reimport",
                {
                    **body,
                    **(given if given.get("keeps") else {}),
                    "gives_up": {"settings": settings_},
                    "expected": server.store.latest("d").manifest,
                },
            )
        if answer.status_code != 200:
            continue
        assert answer.status_code == 200, answer.text
        plain, whole = f"plain{turn}", f"whole{turn}"
        now = begin(plain, made)
        if ends:
            begin(whole, {name: made[name] for name in ends})
            fit = make(whole, {name: by_hand(held[name], were[name], now[name]) for name in ends})
            for name, ended in ends.items():
                news = any(seen[name].get(each) != now[name].get(each) for each in ended)
                assert news or name not in fit, f"asked for nothing: {name}, {ended}"
        seen = now
        held = {
            name: [each for each in some if of(each) not in ends.get(name, ())]
            for name, some in held.items()
        }
        read_so = {
            name
            for name, some in held.items()
            if {of(each) for each in some if were[name].get(of(each)) != now[name].get(of(each))}
            if name not in stays
        }
        ours, plainly = (forms(server, each, sorted(read_so)) for each in ("d", plain))
        for name in sorted(read_so):
            assert not more(ours[name], plainly[name]), (turn, name, ours[name], plainly[name])
        # The plain import, which was read, is curated now: it is an import of the same file.
        fits = make(
            plain, {name: by_hand(some, were[name], now[name]) for name, some in held.items()}
        )
        assert taken <= fits, f"kept what no session takes: {sorted(taken - fits)}"
        kept, wants = (served(server, each, sorted(taken), floors, tools) for each in ("d", plain))
        after = fields(server, "d")
        for name in sorted(taken):
            assert kept[name] == wants[name], (turn, name, now[name], after[name])


HEADERS = ("integer_few", "text_few", "text_coded", "list_few")
CHANGES = ("integer_many", "text_few", "text_many", "list_few", "odd cells", "another token")


@pytest.mark.parametrize("next_", CHANGES)
def test_what_is_set_is_kept_or_asked_for(server: Server, next_: str) -> None:
    check(server, next_, HEADERS, (None, 3))


@pytest.mark.parametrize("next_", CHANGES)
def test_what_is_kept_as_the_request_says_is_kept_or_refused(server: Server, next_: str) -> None:
    check(server, next_, HEADERS, (None, 3), keeps=lambda _: True)


def test_so_do_the_analyses_and_the_counts(server: Server) -> None:
    check(server, "odd cells", ["text_few"], (None, 3), TOOLS)
