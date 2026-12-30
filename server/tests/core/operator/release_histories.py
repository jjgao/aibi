"""Random histories of a dataset, by which a re-import is held to what a plain import of the same
files shows (SPEC D482).

**A history** (``Histories.run``): two tables in a relationship, by names that are words of ids as
well (``NAMES``); one to six edits of random fields, which a session takes or refuses; and then
three files after one another, in each of which some columns have other cells (``CELLS``), or stand
in another order, with an edit or two between. What a re-import asks for is given up, as an operator
does. ``Histories.follow`` is one that is written out.

**The oracle** knows no field, no inference by name and nothing of ``keeping``. It reads what the
tools serve (``shown``), without a floor and at 2, 3 and 5: of each column ``describe_column`` and
``summary.distribution``; of each table, whether its rows are counted; and of ``describe_dataset``,
which tables join and what is covered. Where the release serves more than the plain import does,
something set on what it is about (the column, its table, or what relates that) was in the
operator's view: the plain import of the file that was the latest when they set it infers there
what the plain import of this one does. And what was not asked for still stands."""

import csv
import io
import itertools
import json
import random
import re
import zipfile
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from tests.core.operator.test_every_field import WORKERS

from aibi.core.catalog.analyses import run_analysis
from aibi.core.catalog.service import Catalog, ToolRefused
from aibi.core.schema.catalog import DescribeColumn, DescribeDataset
from aibi.core.schema.cohorts import RunAnalysis

Json = dict[str, Any]
Server = Any
ROWS = 40
FLOORS = (None, 2, 3, 5)
NAMES = (
    ("people", "visits"),
    ("dataset", "dataset_2"),
    ("datasets", "rel"),
    ("cov", "ep"),
    ("rel.x", "dataset.code"),
)
CELLS: dict[str, Callable[[int], str]] = {
    "few": lambda row: f"w{row % 4}",
    "words": lambda row: f"u{row}x{row % 9}",
    "twice": lambda row: f"u{row or 1}",
    "whole": lambda row: str(10 + row % 6),
    "numbered": lambda row: str(40_000 + 7 * row),
    "halves": lambda row: f"{row % 7}.5",
    "days": lambda row: f"2001-0{row % 9 + 1}-1{row % 4}",
    "yes": lambda row: "yes" if row % 3 else "no",
    "a name": lambda row: "John Smith" if row == 17 else "yes" if row % 3 else "no",
    "Yes": lambda row: ("yes" if row % 2 else "Yes") if row % 3 else "no",
    "list": lambda row: f"a{row % 4};b{row % 3}",
    "NA": lambda row: "NA" if row % 9 == 0 else f"w{row % 4}",
    "N/A": lambda row: "N/A" if row % 9 == 0 else f"w{row % 4}",
    "whole NA": lambda row: "NA" if row % 9 == 0 else str(10 + row % 6),
    "dashes": lambda row: f"{100 + row}-45-{6000 + row}",
    "empty": lambda _: "",
}
KEY: dict[str, Callable[[int], str]] = {
    "key": lambda row: f"p{row}",
    "digits": lambda row: str(700 + 3 * row),
    "twice": lambda row: f"p{row or 1}",
}
OF: dict[str, Callable[[int], str]] = {
    "key": lambda row: f"p{row % 9}",
    "digits": lambda row: str(700 + 3 * (row % 9)),
    "twice": lambda row: f"p{row % 9 or 1}",
}
"""A child's cells that name the parent's, by the parent's."""
PARENT, CHILD = ("pid", "kind", "zip"), ("vid", "pid", "code", "note")
FIELDS: list[tuple[str, Any]] = [
    *(("datatype", each) for each in ("string", "category", "number", "integer")),
    *(("identifier", each) for each in (True, False)),
    ("missing_codes", {"w1": "UNKNOWN"}),
    ("missing_codes", {"NA": "UNKNOWN", "11": "UNKNOWN"}),
    ("range", {"min": 0, "max": 50}),
    ("permissible_values", {"values": [{"value": "w0"}]}),
]
WORD = r"\b{}\b"
KEYS = [["pid"], ["vid"], ["pid", "vid"], ["pid", "code"], ["code"]]
RANKS = ("none", "histogram", "categories")
Tables = dict[str, dict[str, list[str]]]
Shown = dict[tuple[str, ...], Any]


def rank(shown: Json) -> int:
    """How much a distribution shows; an empty list of values shows none."""
    return 0 if shown.get("categories") == [] else RANKS.index(shown["kind"])


def values(shown: Json) -> set[str]:
    return {json.dumps(each["value"]) for each in shown.get("categories") or () if "value" in each}


def shows_more(mine: Any, theirs: Any) -> bool:
    if isinstance(mine, bool):
        return mine and not theirs
    if mine is None or theirs is None:
        return theirs is None and mine is not None and rank(mine) > 0
    return rank(mine) > rank(theirs) or bool(values(mine) - values(theirs))


class Histories:
    def __init__(self, server: Server, analyses: Sequence[int | None] = (None,)) -> None:
        self.server = server
        self.analyses = analyses
        """The floors at which analyses are run as well, which take most of the time."""
        self.turns = itertools.count(1)
        self.asked = self.steps = self.excused = 0

    def descriptors(self, dataset: str) -> dict[str, Any]:
        latest = self.server.store.latest(dataset).manifest
        return {each.id: each for each in self.server.store.descriptors(latest)}

    def write(self, tables: Mapping[str, Mapping[str, Sequence[str]]]) -> Json:
        """A file of each table, by its name, of its columns in their order."""
        path = self.server.imports / f"h{next(self.turns)}.zip"
        with zipfile.ZipFile(path, "w") as written:
            for table, columns in tables.items():
                lines = io.StringIO()
                out = csv.writer(lines, lineterminator="\n")
                out.writerow(columns)
                out.writerows(zip(*columns.values(), strict=True))
                written.writestr(f"{table}.csv", lines.getvalue())
        return {"source": {"path": str(path)}}

    @staticmethod
    def files(state: Mapping[tuple[int, str], str], names: Sequence[str], back: bool) -> Tables:
        """The two tables of a history, whose columns are in the reversed order with ``back``."""
        key = state[0, "pid"]
        found: Tables = {}
        for table, columns in enumerate((PARENT, CHILD)):
            found[names[table]] = {
                name: [
                    (
                        KEY[key]
                        if (table, name) == (0, "pid")
                        else OF[key]
                        if (table, name, state[table, name]) == (1, "pid", "key")
                        else CELLS[state[table, name]]
                    )(row)
                    for row in range(ROWS)
                ]
                for name in (columns[::-1] if back else columns)
            }
        return found

    def shown(self, dataset: str) -> Shown:
        """What the tools serve, by the tool, the floor, and the ids that it is about."""
        found: Shown = {}
        release = self.descriptors(dataset)
        tables = [each.id for each in release.values() if each.kind == "table"]
        columns = [each.id for each in release.values() if each.kind == "column"]
        filled: set[str] = set()
        for floor in FLOORS:
            catalog = Catalog(self.server.store, registry=None, floor=floor, workers=WORKERS)
            at = str(floor)
            for column in columns:
                asked = DescribeColumn(dataset=dataset, column=column)
                said = catalog.describe_column(asked).statistics.distribution
                found["describe_column", at, column] = json.loads(said.model_dump_json())
            of = catalog.describe_dataset(DescribeDataset(dataset=dataset))
            if floor is None:
                filled = {each.id for each in of.tables if each.rows.count}
            for edge in of.graph.edges:
                if not {edge.child, edge.parent} <= filled:
                    continue
                found["joins", at, edge.relationship, edge.child, edge.parent] = True
            for table in tables:
                mine = [each for each in columns if each.partition(".")[0] == table]
                said = (
                    self.analysed(catalog, dataset, table, mine) if floor in self.analyses else None
                )
                if said is not None:
                    found["counted", at, table] = said[0] and table in filled
                    for column, distribution in said[1].items():
                        found["summary.distribution", at, column] = distribution
        return found

    @staticmethod
    def analysed(
        catalog: Catalog, dataset: str, table: str, columns: list[str]
    ) -> tuple[bool, dict[str, Json]]:
        """Whether a table's rows are counted, and what ``summary.distribution`` gives of each
        column that it does not refuse."""
        left = list(columns)
        while left:
            document = {
                "aibi": "1",
                "dataset": dataset,
                "unit": table,
                "cohorts": {"every": {"all": []}},
                "views": [
                    {
                        "analysis": "summary.distribution",
                        "cohorts": ["every"],
                        "params": {"columns": [{"column": each}]},
                    }
                    for each in left
                ],
            }
            try:
                results = run_analysis(catalog, RunAnalysis(document=document)).results
            except ToolRefused as error:
                parts = [(each.path or "").split("/") for each in error.refusals]
                named = {int(part[2]) for part in parts if len(part) > 2 and part[1] == "views"}
                if not named:
                    return False, {}
                left = [each for at, each in enumerate(left) if at not in named]
                continue
            found: dict[str, Json] = {}
            for name, result in zip(left, results, strict=True):
                [said] = json.loads(result.values.model_dump_json())["positions"][0]["columns"]
                shares = [
                    one for share in said.get("categories") or () for one in share["values"] or ()
                ]
                found[name] = {
                    "kind": "histogram" if said["kind"] == "numbers" else "categories",
                    "categories": [{"value": one} for each in shares for one in each],
                }
            return True, found
        return True, {}

    # --- One history -----------------------------------------------------------------------------

    def edit(self, chance: random.Random, release: Mapping[str, Any]) -> Json:
        item = chance.choice([each for each in release.values() if each.kind != "dataset"])
        inferred = [each for each in item.curation if each.startswith("/fields/")]
        turn = chance.random()
        if turn < 0.35:
            return {"op": "confirm", "descriptor": item.id, "pointers": [chance.choice(inferred)]}
        if turn < 0.45:
            return {"op": "confirm", "descriptor": item.id}
        if turn < 0.6:
            return {"op": "remove", "descriptor": item.id, "pointer": chance.choice(inferred)}
        if item.kind == "relationship":
            return {"op": "remove_descriptor", "descriptor": item.id}
        name, value = (
            ("primary_key", chance.choice(KEYS)) if item.kind == "table" else chance.choice(FIELDS)
        )
        return {
            "op": "set",
            "descriptor": item.id,
            "pointer": f"/fields/{name}",
            "value": value,
        }

    def curate(self, dataset: str, edit: Json) -> bool:
        opened = self.server.open(dataset)
        changed = self.server.change(dataset, opened, edit)
        done = changed.status_code == 200 and changed.json()["draft"] != opened["draft"]
        draft = changed.json()["draft"] if done else opened["draft"]
        ended = self.server.end(dataset, opened, draft, "publish" if done else "discard")
        assert ended.status_code == 200, ended.text
        return done

    def run(self, seed: int) -> None:
        chance = random.Random(seed)
        names = NAMES[seed % len(NAMES)]
        dataset, state = f"d{seed}", {(0, "pid"): "key", (1, "pid"): "key"}
        for table, columns in enumerate((PARENT, CHILD)):
            state |= {(table, n): chance.choice([*CELLS]) for n in columns if n != "pid"}
        body = self.write(self.files(state, names, False))
        self.import_(dataset, body)
        self.import_(f"{dataset}x", body)
        plain = self.descriptors(f"{dataset}x")
        in_view: dict[tuple[str, str], Any] = {}
        """What is set, by its place, with what the importer inferred there then."""
        for step in range(3):
            for _ in range(chance.choice((1, 2, 4, 6) if step == 0 else (0, 0, 1, 2))):
                release = self.descriptors(dataset)
                edit = self.edit(chance, release)
                if self.curate(dataset, edit):
                    self.note(edit, release, plain, in_view)
            for place in chance.sample(sorted(state), chance.choice((1, 1, 2, 3))):
                state[place] = chance.choice([*KEY] if place == (0, "pid") else [*CELLS])
            if chance.random() < 0.8:
                state[1, "pid"] = "key"
            body = self.write(self.files(state, names, chance.random() < 0.2))
            alone = f"{dataset}x{step}"
            self.import_(alone, body)
            plain = self.descriptors(alone)
            if self.send(dataset, body, in_view):
                self.judge((seed, step), dataset, alone, plain, in_view)

    def follow(
        self, dataset: str, called: Mapping[str, str], edits: Sequence[Json], *files: Tables
    ) -> list[bool]:
        """The history of those edits over the first of the files, and then the others; whether each
        was asked about. A table's file is ``called`` by another name than the edits have for it,
        and its id is what the import makes of that."""
        bodies = [
            self.write({called[table]: columns for table, columns in each.items()})
            for each in files
        ]
        body, in_view = bodies[0], dict[tuple[str, str], Any]()
        self.import_(dataset, body)
        self.import_(f"{dataset}x", body)
        plain = self.descriptors(f"{dataset}x")
        ids = {
            each.fields.source.original_name: each.id
            for each in plain.values()
            if each.kind == "table"
        }
        for edit in edits:
            release = self.descriptors(dataset)
            for table, name in called.items():
                if (identifier := ids.get(f"{name}.csv")) is not None:
                    at = WORD.format(table)
                    edit = {**edit, "descriptor": re.sub(at, identifier, edit["descriptor"])}
            assert self.curate(dataset, edit), edit
            self.note(edit, release, plain, in_view)
        found: list[bool] = []
        for step, body in enumerate(bodies[1:]):
            alone, asked = f"{dataset}x{step}", self.asked
            self.import_(alone, body)
            if self.send(dataset, body, in_view):
                self.judge((dataset, step), dataset, alone, self.descriptors(alone), in_view)
            found.append(self.asked > asked)
        return found

    def import_(self, dataset: str, body: Json) -> None:
        answer = self.server.post(f"/operator/datasets/{dataset}/import", body)
        assert answer.status_code == 200, answer.text

    @staticmethod
    def inferred(release: Mapping[str, Any], place: tuple[str, str]) -> Any:
        """What a plain import has at a place; ``None`` where it has nothing."""
        if place[0] not in release:
            return None
        found: Any = release[place[0]].model_dump(mode="json", exclude_unset=True)
        for token in place[1].split("/")[1:]:
            found = (found or {}).get(token)
        return found["fields"] if not place[1] else found

    def note(
        self,
        edit: Json,
        release: Mapping[str, Any],
        plain: Mapping[str, Any],
        in_view: dict[tuple[str, str], Any],
    ) -> None:
        item = edit["descriptor"]
        pointers = [edit["pointer"]] if "pointer" in edit else edit.get("pointers")
        if edit["op"] == "remove_descriptor":
            pointers = [""]
        for each in pointers or [*release[item].curation]:
            in_view[item, each] = self.inferred(plain, (item, each))

    def send(self, dataset: str, body: Json, in_view: dict[tuple[str, str], Any]) -> bool:
        """Whether the re-import published, once what it asked for was given up."""
        at = f"/operator/datasets/{dataset}/reimport"
        answer = self.server.post(at, body)
        self.steps += 1
        if answer.status_code == 200:
            return True
        refusals = answer.json()["refusals"]
        found = {each["code"] for each in refusals}
        if found == {"NO_CHANGE"}:
            return False
        assert found == {"CURATION_MOVED"}, answer.text
        self.asked += 1
        given = {
            each["path"].split("/")[2]: [one["data"] for one in each["alternatives"][1:]]
            for each in refusals
        }
        gives = {
            "expected": self.server.store.latest(dataset).manifest,
            "gives_up": {"settings": given},
        }
        answer = self.server.post(at, {**body, **gives})
        assert answer.status_code == 200, answer.text
        for item, pointers in given.items():
            for place in [each for each in in_view if each[0] == item]:
                if "all" in pointers or place[1] in pointers:
                    del in_view[place]
        return True

    def judge(
        self,
        case: tuple[int | str, int],
        dataset: str,
        alone: str,
        plain: Mapping[str, Any],
        in_view: Mapping[tuple[str, str], Any],
    ) -> None:
        mine, theirs = self.shown(dataset), self.shown(alone)
        same = {place[0] for place, was in in_view.items() if self.inferred(plain, place) == was}
        for at, found in mine.items():
            if not shows_more(found, theirs.get(at)):
                continue
            tables = {each.partition(".")[0] for each in at[2:] if ":" not in each}
            about = {*at[2:], *tables}
            for each in {**self.descriptors(dataset), **plain}.values():
                if (
                    each.kind == "relationship"
                    and {
                        each.fields.child_table,
                        each.fields.parent_table,
                    }
                    & tables
                ):
                    about |= {each.id, *({each.fields.parent_table} if at[0] != "joins" else ())}
            if at[0] == "summary.distribution" and at[1] != "None":
                # What names a row is said by all that is set on the table and its parents (D484).
                about |= {place for place in same if place.partition(".")[0] in tables | about}
            assert same & about, (*case, at, found, theirs.get(at), sorted(in_view))
            self.excused += 1
