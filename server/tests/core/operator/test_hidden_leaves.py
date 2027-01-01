"""Nothing that hides a column's values leaves with its id unless the request says so (SPEC D476):
over an enumerated domain of where the values are in the next source, held to what the public tools
serve.

**The domain.** A release has two files, ``p.csv`` with a hidden column ``code`` and one that is not
hidden, ``zip``, and ``q.csv``. In the next source the hidden values are at each of ``PLACES``:
nowhere, where they were, under a header that is new or that was there, in ``p.csv``, in ``q.csv``,
in a new file, in ``p.csv`` under another name, or at two of these; as they were or edited, each
cell another; with another column under the old header or none; and with the cells beside them as
they were or not. So each way in which the values, the rows or a header could tell where the column
went is there, and each in which nothing does. ``HIDDEN`` has ways to hide them; every field that
could is ``test_every_field``'s.

**The oracle** is a mark in each cell, which nothing but the test reads, and which
``describe_column`` serves or does not. The request says ``same`` to all that it is asked, whether
it is true or not, and never ``gives_up.settings``. Then no hidden mark is served, but where the
column is there still under its id, which D476 states and ``STILL_THERE`` counts.

Mutants: a setting that hides asked for only where something is new, or where the values or the rows
are found; only in its own table; not where another column has its header; a table that is gone left
out; a relationship, a coverage and a removal hiding nothing."""

import itertools
import zipfile
from collections import Counter
from functools import partial
from typing import Any

import pytest
from tests.core.importers.asking import sent

from aibi.core.catalog.service import Catalog
from aibi.core.schema.catalog import DescribeColumn, DescribeDataset

Server = Any
Json = dict[str, Any]
Column = tuple[str, str]
"""A header and the mark of its cells."""
Files = dict[str, list[Column]]
SECRET = "sec"
BASE: Files = {
    "p.csv": [("key", "pat"), ("code", SECRET), ("zip", "old")],
    "q.csv": [("id", "own"), ("area", "bay")],
}
PLACES: dict[str, list[tuple[str, str]]] = {
    "nowhere": [],
    "where it was": [("p.csv", "code")],
    "under a new header": [("p.csv", "post")],
    "under a header that was there": [("p.csv", "zip")],
    "in another file, under its header": [("q.csv", "code")],
    "in another file, under a header that was there": [("q.csv", "area")],
    "in a new file": [("n.csv", "code")],
    "with its file, under another name": [("r.csv", "code")],
    "with its file and its header, under other names": [("r.csv", "post")],
    "where it was, and a copy": [("p.csv", "code"), ("p.csv", "post")],
    "where it was, and a copy in a new file": [("p.csv", "code"), ("n.csv", "code")],
}
"""Where the hidden values are, by file and header."""


def source(place: str, *, edited: bool, taken: bool, rest: bool) -> Files:
    """The next source: the secret at ``place``, each cell another where it is ``edited``, another
    column under its old header where that is ``taken``, and other cells beside it for ``rest``."""
    at = PLACES[place]
    main = next((path for path, _ in at if path == "r.csv"), "p.csv")
    headers = {
        main: {
            "key": "pat",
            "zip": "old+" if rest else "old",
            **({"code": "new"} if taken else {}),
        },
        "q.csv": {"id": "own", "area": "bay"},
    }
    for path, header in at:
        headers.setdefault(path, {"key": "pat"})[header] = SECRET + "+" * edited
    return {path: [*columns.items()] for path, columns in headers.items()}


def table(columns: list[Column]) -> str:
    """Eighteen rows: a first column of keys, and each other cell one of three values of its mark,
    each six times, above the floor. A mark with ``+`` has another value in each cell."""

    def cell(place: int, mark: str, row: int) -> str:
        plain = mark.rstrip("+")
        return f"{plain}{row if place == 0 else (row + mark.count('+')) % 3}"

    rows = [
        ",".join(cell(place, mark, row) for place, (_, mark) in enumerate(columns))
        for row in range(18)
    ]
    return "\n".join([",".join(header for header, _ in columns), *rows, ""])


class Run:
    """Datasets of one server, each with ``BASE`` and something hidden in it."""

    def __init__(self, server: Server) -> None:
        self.server = server
        self.turns = itertools.count(1)

    def write(self, files: Files) -> Json:
        at = self.server.imports / f"s{next(self.turns)}.zip"
        with zipfile.ZipFile(at, "w") as written:
            for path, columns in files.items():
                written.writestr(path, table(columns))
        return {"source": {"path": str(at)}}

    def begin(self, *edits: Json, files: Files | None = None) -> str:
        dataset = f"d{next(self.turns)}"
        route = f"/operator/datasets/{dataset}/import"
        answer = self.server.post(route, self.write(files or BASE))
        assert answer.status_code == 200, answer.text
        if edits:
            self.server.curate(dataset, *edits)
        return dataset

    def ids(self, dataset: str) -> set[str]:
        latest = self.server.store.latest(dataset).manifest
        return {each.id for each in self.server.store.descriptors(latest)}

    def serves(self, dataset: str) -> set[str]:
        """The secret's values, as the public tools serve them under a floor and without one."""
        found: set[str] = set()
        for floor in (None, 5):
            catalog = Catalog(self.server.store, registry=None, floor=floor)
            tables = catalog.describe_dataset(DescribeDataset(dataset=dataset)).tables
            for column in (column.id for each in tables for column in each.columns):
                asked = DescribeColumn(dataset=dataset, column=column)
                said = catalog.describe_column(asked).statistics.model_dump_json()
                found |= {f"{SECRET}{n}" for n in range(3) if f'"{SECRET}{n}"' in said}
        return found

    def send(self, dataset: str, files: Files) -> set[str]:
        """The ids that are asked for once ``same`` is said of all that it is asked of; none where
        it is published."""
        body, said = self.write(files), list[str]()
        while True:
            given: Json = {"same": said, "expected": self.server.store.latest(dataset).manifest}
            route = f"/operator/datasets/{dataset}/reimport"
            answer = sent(partial(self.server.post, route), {**body, **(given if said else {})})
            if answer.status_code == 200:
                return set()
            refusals = answer.json()["refusals"]
            assert {each["code"] for each in refusals} == {"CURATION_MOVED"}, answer.text
            more = [
                each["path"].removeprefix("/descriptors/")
                for each in refusals
                if each["alternatives"][0]["text"] == "same"
            ]
            if not more:
                return {each["path"].removeprefix("/descriptors/") for each in refusals}
            said += more


@pytest.fixture
def run(server: Server) -> Run:
    return Run(server)


def set_(descriptor: str, name: str, value: Any) -> Json:
    return {"op": "set", "descriptor": descriptor, "pointer": f"/fields/{name}", "value": value}


HIDDEN: dict[str, list[Json]] = {
    "an identifier": [set_("p.code", "identifier", True)],
    "a removed datatype": [{"op": "remove", "descriptor": "p.code", "pointer": "/fields/datatype"}],
}


@pytest.mark.parametrize("place", PLACES)
@pytest.mark.parametrize("how", HIDDEN)
def test_no_hidden_value_is_served_unless_the_request_says_so(
    run: Run, how: str, place: str
) -> None:
    served = Counter[str]()
    for edited, taken, rest in itertools.product((False, True), repeat=3):
        new = source(place, edited=edited, taken=taken, rest=rest)
        dataset = run.begin(*HIDDEN[how])
        assert not run.serves(dataset)
        asked = run.send(dataset, new)
        there = "p.code" in run.ids(dataset)
        gone = "p.csv" not in new or "code" not in {header for header, _ in new["p.csv"]}
        # What is gone is asked for at its own id, whatever is known of where it went.
        assert asked == (({"p"} if "p.csv" not in new else {"p.code"}) if gone else set()), new
        shown = run.serves(dataset)
        assert there or not shown, (new, shown)
        served["shown" if shown else "asked" if asked else "kept"] += 1
    assert served["shown"] == STILL_THERE.get(place, 0)
    assert (served["asked"] > 0) is ("where it was" not in place)


STILL_THERE = {
    # With another column under its header, which keeps the setting.
    "under a new header": 4,
    "under a header that was there": 4,
    "in another file, under its header": 4,
    "in another file, under a header that was there": 4,
    "in a new file": 4,
    # And with itself.
    "where it was, and a copy": 8,
    "where it was, and a copy in a new file": 8,
}
"""D476's limit: of eight sources, those that show the values while the column is there under its
id. Where its file is there the header alone says that."""


# --- What goes with it ---------------------------------------------------------------------------


KEYED: Files = {
    "p.csv": [("key", "pat"), ("who", SECRET), ("zip", "old")],
    "q.csv": [("ref", SECRET), ("area", "bay")],
}
LEFT_OUT: dict[str, tuple[Files, str]] = {
    "the table that it names": ({"p.csv": KEYED["p.csv"]}, "q"),
    "its key": ({**KEYED, "q.csv": KEYED["q.csv"][1:]}, "q.ref"),
    "its own column": ({**KEYED, "p.csv": [("key", "pat"), ("zip", "old")]}, "p.who"),
}


@pytest.mark.parametrize("what", LEFT_OUT)
def test_a_relationship_hides_both_its_ends_and_goes_with_either(run: Run, what: str) -> None:
    """Nothing is new in the source, and the column at the other end is there under its id."""
    new, asked = LEFT_OUT[what]
    dataset = run.begin(
        set_("q", "primary_key", ["ref"]),
        {"op": "confirm", "descriptor": "rel:p.who"},
        files=KEYED,
    )
    assert not run.serves(dataset)
    assert asked in run.send(dataset, new)
    body = {**run.write(new), "expected": run.server.store.latest(dataset).manifest}
    route = f"/operator/datasets/{dataset}/reimport"
    said = {
        each["path"].removeprefix("/descriptors/"): "".join(
            str(part.get("text", part.get("data"))) for part in each["message"]
        )
        for each in run.server.post(route, body).json()["refusals"]
    }
    alone = "By that alone these columns, which are there, are identifiers, and not listed: p.who. "
    assert (alone in said[asked]) is (asked != "p.who")
    given: Json = {"gives_up": {"settings": {each: ["all"] for each in said}}}
    assert run.server.post(route, {**body, **given}).status_code == 200
    assert bool(run.serves(dataset)) is (asked != "p.who")


def test_a_table_that_is_gone_is_named_alone_for_all_its_columns(run: Run) -> None:
    """Forty hidden columns, and one answer."""
    headers = [f"c{n}" for n in range(40)]
    base: Files = {**BASE, "w.csv": [("key", "pat"), *((each, SECRET) for each in headers)]}
    dataset = run.begin(*(set_(f"w.{each}", "identifier", True) for each in headers), files=base)
    assert run.send(dataset, BASE) == {"w"}
    body = {**run.write(BASE), "expected": run.server.store.latest(dataset).manifest}
    route = f"/operator/datasets/{dataset}/reimport"
    [refusal] = run.server.post(route, body).json()["refusals"]
    said = "".join(str(part.get("text", part.get("data"))) for part in refusal["message"])
    assert "What is set on it or its columns, or names them, would be left behind: " in said
    assert "w.c12/fields/identifier and 35 more. " in said
    assert (
        run.server.post(route, {**body, "gives_up": {"settings": {"w": ["all"]}}}).status_code
        == 200
    )


@pytest.mark.parametrize(
    ("place", "edited", "said"),
    [
        (
            "in another file, under its header",
            False,
            "values that it had come under [code] of [q.csv].",
        ),
        ("in a new file", False, "The values that it had come under [code] of [n.csv]."),
        ("in a new file", True, "It may be there under what the latest release had not: [n.csv]."),
    ],
)
def test_the_refusal_says_in_which_other_table_the_values_are(
    run: Run, place: str, edited: bool, said: str
) -> None:
    dataset = run.begin(*HIDDEN["an identifier"])
    new = source(place, edited=edited, taken=False, rest=False)
    answer = run.server.post(f"/operator/datasets/{dataset}/reimport", run.write(new))
    [refusal] = answer.json()["refusals"]
    words = "".join(part.get("text", f"[{part.get('data')}]") for part in refusal["message"])
    assert said in words


def test_the_new_columns_of_its_own_table_are_named_before_new_tables(run: Run) -> None:
    dataset = run.begin(*HIDDEN["an identifier"])
    new = source("under a new header", edited=True, taken=False, rest=False)
    new["n.csv"] = [("key", "pat"), ("other", "own")]
    answer = run.server.post(f"/operator/datasets/{dataset}/reimport", run.write(new))
    [refusal] = answer.json()["refusals"]
    parts = "".join(part.get("text", f"[{part.get('data')}]") for part in refusal["message"])
    assert "what the latest release had not: [post], [n.csv]." in parts
