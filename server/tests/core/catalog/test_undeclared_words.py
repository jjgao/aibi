"""What the browser's screens of a draft say of what is hidden, held to the server (SPEC D480).

A descriptor's screen lists what the draft holds of it, and says of each kind that can declare a
setting of disclosure what holds where the setting is not declared, or what a declared one needs to
hide anything. The sentences are ``web/tests/fixtures/undeclared-words.json``: the page's own test
holds the page to it, word for word, and that no other sentence of the two screens speaks of it;
this file holds each to the public tools.

Each sentence is, whole, the claims of ``CLAIMS``, and each claim is a function of a **cell** that
says what the tools must answer there: over every count that can apply (none, the dataset's own, the
server's floor, the latest release's), row ids undeclared, allowed and not allowed, a table's flag
undeclared, false and true, and the two ways to declare a coverage. The columns are all of the
orchard's: a table's key, a foreign key and the column it names, a coverage's parent column of
either way, its group and scope columns, one declared an identifier, a foreign key declared not to
be one, and plain ones. The oracle of which is which is ``identifying``, written from the files and
the edits. The cells ask a draft; the dataset's sentence of a published release is asked of one too,
while it is the latest and again once a later release declares a count.

Mutants: the readings of ``FALSE``, each a sentence turned round, which some cell refutes; a claim
left out of its sentence or added to it.
"""

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from typing import Any, Literal

import pytest
from tests.core.catalog.test_disclosure_fields import (
    BASE,
    DIRECT,
    GROUPED,
    REGISTRY,
    RUNS,
    SEASONS,
    VARIETIES,
    Json,
    Kept,
    covered,
    curated,
    dist,
    files,
    set_,
)
from tests.core.catalog.world import ADA, World, ticking_clock

from aibi.core.catalog.service import Catalog
from aibi.core.catalog.tools import BY_NAME, call
from aibi.core.schema.curation import ChangeRequest
from aibi.core.schema.descriptors import ColumnDescriptor
from aibi.core.store import sessions
from aibi.core.store.changes import draft_descriptor
from aibi.core.store.store import Store

FIXTURE = Path(__file__).parents[4] / "web" / "tests" / "fixtures" / "undeclared-words.json"
WORDS: dict[str, str] = json.loads(FIXTURE.read_text(encoding="utf-8"))
K = 3

Count = Literal["none", "own", "floor", "latest"]
Way = Literal["direct", "grouped"]
KEYS = {"trees.tree_id", "harvests.harvest_id", "plans.plot", "twins.tree_id"}
FOREIGN = {"harvests.tree_id"}
DECLARED = "trees.bark"
NAMES_PARENTS: dict[Way, str] = {"direct": "audits.of", "grouped": "plots.of"}


def identifying(way: Way) -> set[str]:
    """The columns that count as identifiers, by what the files and the edits make of them."""
    return KEYS | FOREIGN | {DECLARED, NAMES_PARENTS[way]}


PLAIN = ("trees.variety", "harvests.first", "harvests.grade")
"""Columns that are in no key, relationship or coverage: one of a table with no flag, and two of the
harvests, of which the grades alone have a count under ``K`` that a smallest count hides."""


@dataclass(frozen=True)
class Cell:
    count: Count
    rows: bool | None
    """``allow_row_ids``; ``None``, undeclared."""
    flag: bool | None
    """The harvests' ``withhold_under_k``; ``None``, undeclared."""
    way: Way

    @property
    def applies(self) -> bool:
        return self.count != "none"


CELLS = [
    Cell(count, rows, flag, way)
    for count, rows, flag, way in product(
        ("none", "own", "floor", "latest"),
        (None, True, False),
        (None, False, True),
        ("direct", "grouped"),
    )
    # §8.4: a dataset without row ids declares a count of its own.
    if rows is not False or count == "own"
]


@dataclass(frozen=True)
class Seen:
    """What the tools answer of the draft of one cell."""

    listed: dict[str, set[str]]
    """The pointers listed of ``dataset``, ``harvests`` and a plain column."""
    identifier: dict[str, bool]
    spread: dict[str, str]
    """Of each column, why its values are not listed, or that they are."""
    harvests: Any
    """All that the catalogue says of the harvests: its rows and its columns' statistics."""
    picked: dict[str, bool]
    """Whether a cohort is counted by each: the units' keys and columns."""
    keys: bool
    """Whether an answer lists units' keys."""
    named: bool
    """Whether an analysis shows the values of the column declared an identifier."""
    small: bool
    """Whether the count of one tree is shown."""


def asked(catalog: Catalog, tool: str, body: Json) -> Any:
    """The answer, or the codes of what it refuses."""
    answer = call(catalog, BY_NAME[tool], json.dumps(body).encode())
    if isinstance(answer, list):
        return [str(refusal.code) for refusal in answer]
    return json.loads(answer.model_dump_json(exclude_none=True))


def columns_of(store: Store, manifest: str) -> list[str]:
    return [one.id for one in store.descriptors(manifest) if isinstance(one, ColumnDescriptor)]


def seen(store: Store, workers: Kept, cell: Cell, dataset: str, draft: str) -> Seen:
    floor = K if cell.count == "floor" else None
    catalog = Catalog(store, workers=workers, registry=REGISTRY, floor=floor)
    of: Json = {"dataset": dataset, "release": "draft"}

    def cohort(clause: Json) -> Any:
        document = {"aibi": "1", "dataset": f"{dataset}@draft", "unit": "trees"}
        given = {**document, "cohorts": {"c": {"all": [clause]}}}
        return asked(catalog, "count_cohort", {"document": given})

    def run(question: tuple[str, Json], cohorts: Json) -> Any:
        unit, view = question
        document = {"aibi": "1", "dataset": f"{dataset}@draft", "unit": unit}
        given = {**document, "cohorts": cohorts, "views": [view]}
        return asked(catalog, "run_analysis", {"document": given})

    described = {
        column: asked(catalog, "describe_column", {**of, "column": column})
        for column in columns_of(store, draft)
    }
    tables = asked(catalog, "describe_dataset", of)["tables"]
    every: Json = {"every": {"all": []}}
    ids = {"kind": "ids", "ids": [f"{dataset}:tree{n}" for n in range(1, 6)]}

    def is_(column: str, *given: str) -> Json:
        return {"kind": "value", "column": column, "values": list(given)}

    exists = {"kind": "exists", "table": "harvests"}
    clauses: dict[str, Json] = {
        "keys": ids,
        "trees.tree_id": is_("trees.tree_id", *(f"tree{n}" for n in range(1, 6))),
        "harvests.tree_id": {**exists, "where": [is_("harvests.tree_id", "tree1", "tree2")]},
        DECLARED: is_(DECLARED, "smooth"),
        "trees.variety": is_("trees.variety", "apple"),
    }
    picked: dict[str, bool] = {}
    for name, clause in clauses.items():
        answer = cohort(clause)
        assert isinstance(answer, dict) or set(answer) == {"ROW_IDS_NOT_ALLOWED"}, (name, answer)
        picked[name] = isinstance(answer, dict)
    members, named = (
        run(RUNS["members"], every | {"apple": {"all": [clauses["trees.variety"]]}}),
        run(dist(DECLARED), every),
    )
    quince = cohort(is_("trees.variety", VARIETIES[-1]))["counts"][0]["count"]["population"]
    return Seen(
        listed={
            name: {field.pointer for field in draft_descriptor(store, dataset, draft, name).fields}
            for name in ("dataset", "harvests", PLAIN[0])
        },
        identifier={column: found["identifier"] for column, found in described.items()},
        spread={
            column: found["statistics"]["distribution"].get("reason", "listed")
            for column, found in described.items()
        },
        harvests=(
            [table["rows"].get("count") for table in tables if table["id"] == "harvests"],
            {
                column: {
                    "states": [one.get("count") for one in found["statistics"]["states"].values()],
                    "reason": found["statistics"]["distribution"].get("reason", "listed"),
                }
                for column, found in described.items()
                if column.startswith("harvests.")
            },
        ),
        picked=picked,
        keys=isinstance(members, dict)
        and any(one.get("keys") for one in members["results"][0]["values"]["positions"]),
        named=isinstance(named, dict)
        and any(
            category["values"][0]["data"] == "smooth"
            for position in named["results"][0]["values"]["positions"]
            for column in position["columns"]
            for category in column.get("categories", ())
            if not category.get("other_values")
        ),
        small=quince.get("n_true") == 1,
    )


def uncounted() -> list[Json]:
    """The edits that make the orchard of these tests, but for any smallest count."""
    first = [one for one in (*BASE, *SEASONS) if one.get("pointer") != "/fields/disclosure"]
    keyed = [set_(name, "datatype", "category") for name in ("trees.tree_id", "harvests.tree_id")]
    return [*first, *keyed]


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Store, Kept]]:
    root = tmp_path_factory.mktemp("undeclared")
    (root / "imports").mkdir()
    store = Store(root / "data", clock=ticking_clock())
    made, workers = World(root, store), Kept()
    try:
        for dataset, k in (("open", None), ("counted", K)):
            made.publish(dataset, files())
            count = [] if k is None else [set_("dataset", "disclosure", {"min_cell_count": k})]
            curated(store, dataset, [*uncounted(), *count])
        yield store, workers
    finally:
        workers.stop()
        store.close()


@pytest.fixture(scope="module")
def cells(world: tuple[Store, Kept]) -> dict[Cell, Seen]:
    store, workers = world
    found: dict[Cell, Seen] = {}
    for cell in CELLS:
        dataset = "counted" if cell.count == "latest" else "open"
        opened = sessions.open_session(store, dataset, ADA)
        given: Json = {} if cell.rows is None else {"allow_row_ids": cell.rows}
        if cell.count == "own":
            given["min_cell_count"] = K
        edits = [
            covered(parents=GROUPED if cell.way == "grouped" else DIRECT),
            set_(DECLARED, "identifier", True),
            set_("harvests.tree_id", "identifier", False),
        ]
        if given:
            edits.append(set_("dataset", "disclosure", given))
        elif dataset == "counted":
            # The draft declares none: the count is the latest release's.
            edits.append({"op": "remove", "descriptor": "dataset", "pointer": "/fields/disclosure"})
        if cell.flag is not None:
            edits.append(set_("harvests", "withhold_under_k", cell.flag))
        request = ChangeRequest.model_validate({"edits": edits})
        handle = (store, dataset, opened.handle)
        draft = sessions.change(*handle, opened.draft, request, ADA, registry=REGISTRY)
        try:
            found[cell] = seen(store, workers, cell, dataset, draft)
        finally:
            sessions.discard(*handle, draft, ADA)
    return found


# --- What is said ---------------------------------------------------------------------------------

Cells = dict[Cell, Seen]


def not_listed(kind: str, name: str, declared: Callable[[Cell], bool]) -> Callable[[Cells], bool]:
    """A setting is listed exactly where it is declared."""
    return lambda cells: all(
        (name in it.listed[kind]) is declared(cell) for cell, it in cells.items()
    )


def no_count(cells: Cells) -> bool:
    return all(it.small is not cell.applies for cell, it in cells.items())


def rows(cells: Cells) -> bool:
    """Units are picked by keys and identifiers wherever row ids are not refused, whatever counts;
    both are shown somewhere there; and where they are refused, neither is."""
    asks = {"keys", "trees.tree_id", "harvests.tree_id", DECLARED}
    for cell, it in cells.items():
        allowed = cell.rows is not False
        if {it.picked[one] for one in asks} != {allowed} or not it.picked["trees.variety"]:
            return False
        if not allowed and (it.keys or it.named):
            return False
    undeclared = [it for cell, it in cells.items() if cell.rows is None]
    return any(it.keys for it in undeclared) and any(it.named for it in undeclared)


def withheld(when: Callable[[Cell], bool]) -> Callable[[Cells], bool]:
    """The flag changes what is said of the table exactly there: elsewhere it is, to the number,
    what is said without a flag."""

    def check(cells: Cells) -> bool:
        return all(
            (it.harvests != cells[Cell(cell.count, cell.rows, None, cell.way)].harvests)
            is when(cell)
            for cell, it in cells.items()
        )

    return check


def identifiers(of: Callable[[Cell], set[str]]) -> Callable[[Cells], bool]:
    """These columns and no other are identifiers, and no value of one is listed."""
    return lambda cells: all(
        {column for column, is_ in it.identifier.items() if is_} == of(cell)
        and (cell.flag is True or {it.spread[column] for column in of(cell)} == {"identifier"})
        for cell, it in cells.items()
    )


def plain(cells: Cells) -> bool:
    """The values of each are listed but where a setting stands against it: the dataset's count, of
    a count under it, and the table's flag, of all of them."""
    trees, harvests, small = PLAIN
    return all(
        it.spread[trees] == "listed"
        and (it.spread[harvests] == "listed") is not (cell.applies and cell.flag is True)
        and (it.spread[small] == "listed") is not cell.applies
        for cell, it in cells.items()
    )


ONLY_LISTED = "A setting that is not listed is not declared."
CLAIMS: dict[str, dict[str, Callable[[Cells], bool]]] = {
    "dataset": {
        ONLY_LISTED: not_listed(
            "dataset",
            "/fields/disclosure",
            lambda cell: cell.count == "own" or cell.rows is not None,
        ),
        "Without a min_cell_count, a published release hides nothing for a small count, unless the "
        "server has a floor of its own.": no_count,
        "Without an allow_row_ids, row ids are allowed: units' keys and the values of identifier "
        "columns may be shown, and used to pick units.": rows,
    },
    "table": {
        ONLY_LISTED: not_listed(
            "harvests", "/fields/withhold_under_k", lambda cell: cell.flag is not None
        ),
        "A withhold_under_k hides nothing of the table unless it is true and a smallest count "
        "applies: the dataset's min_cell_count, a floor of the server's or, for a draft, the "
        "min_cell_count of the latest published release.": withheld(
            lambda cell: cell.applies and cell.flag is True
        ),
    },
    "column": {
        ONLY_LISTED: not_listed(PLAIN[0], "/fields/identifier", lambda _: False),
        "Unless its identifier is true, the column counts as an identifier only where it is in the "
        "key of its table, in a relationship, on either side, or in a coverage, as a column that "
        "names the parent rows.": identifiers(lambda cell: identifying(cell.way)),
        "Where it is in none of these, its values may be shown, as far as the settings of its "
        "table and of the dataset let them.": plain,
    },
}
FALSE: dict[str, Callable[[Cells], bool]] = {
    "a column is an identifier only where it is declared one": identifiers(lambda _: {DECLARED}),
    "or in a key": identifiers(lambda _: {DECLARED} | KEYS),
    "or in a relationship too, but in no coverage": identifiers(
        lambda _: {DECLARED} | KEYS | FOREIGN
    ),
    "or in a coverage as any of its columns": identifiers(
        lambda cell: (
            identifying(cell.way) | ({"audits.season"} if cell.way == "direct" else {"plots.plot"})
        )
    ),
    "the values of a column that declares nothing are always shown": lambda cells: all(
        it.spread[column] == "listed" for it in cells.values() for column in PLAIN
    ),
    "or never": lambda cells: all(
        it.spread[column] != "listed" for it in cells.values() for column in PLAIN
    ),
    "a table that declares nothing is withheld": withheld(lambda cell: cell.flag is not False),
    "a flag hides without a count": withheld(lambda cell: cell.flag is True),
    "the dataset's own count alone makes it hide": withheld(
        lambda cell: cell.count == "own" and cell.flag is True
    ),
    "a flag that is false hides": withheld(lambda cell: cell.applies and cell.flag is not None),
    "without an allow_row_ids, none are allowed": lambda cells: all(
        it.picked["keys"] is (cell.rows is True) for cell, it in cells.items()
    ),
}


@pytest.mark.parametrize("kind", CLAIMS)
def test_each_sentence_is_what_the_server_does(cells: Cells, kind: str) -> None:
    assert WORDS[kind] == " ".join(CLAIMS[kind])
    for claim, check in CLAIMS[kind].items():
        assert check(cells), claim


def test_a_sentence_turned_round_is_refuted(cells: Cells) -> None:
    for claim, check in FALSE.items():
        assert not check(cells), claim


def test_what_is_said_of_a_draft_is_so(world: tuple[Store, Kept]) -> None:
    """A reader who names no release is served the release, and who asks for the draft, that."""
    assert WORDS["draft"] == (
        "This is a draft, not a release: a reader reads it only by asking for the draft."
    )
    store, workers = world
    opened = sessions.open_session(store, "open", ADA)
    request = ChangeRequest.model_validate({"edits": [set_("trees", "/label", "Only a draft's")]})
    draft = sessions.change(store, "open", opened.handle, opened.draft, request, ADA)
    catalog = Catalog(store, workers=workers, registry=REGISTRY)
    try:
        for release, shows in (({}, False), ({"release": "draft"}, True), ({"release": 2}, False)):
            answer = asked(catalog, "describe_dataset", {"dataset": "open", **release})
            assert ("Only a draft's" in json.dumps(answer)) is shows, release
    finally:
        sessions.discard(store, "open", opened.handle, draft, ADA)


def test_a_published_release_without_a_count_hides_nothing_of_it(world: tuple[Store, Kept]) -> None:
    """What the dataset's sentence says of a published release: of the latest one, and of the same
    one once a later release declares a count, which puts it under none."""
    assert (
        "Without a min_cell_count, a published release hides nothing for a small count, unless the "
        "server has a floor of its own."
    ) in WORDS["dataset"]
    store, workers = world
    World(store.root.parent, store).publish("later", files())
    curated(store, "later", uncounted())

    def told(release: int, floor: int | None) -> tuple[Any, Any]:
        """The count of one tree, and what is said of the harvests' grades."""
        catalog = Catalog(store, workers=workers, registry=REGISTRY, floor=floor)
        clause = {"kind": "value", "column": "trees.variety", "values": [VARIETIES[-1]]}
        document = {"aibi": "1", "dataset": f"later@{release}", "unit": "trees"}
        given = {**document, "cohorts": {"c": {"all": [clause]}}}
        counted = asked(catalog, "count_cohort", {"document": given})
        of = {"dataset": "later", "release": release, "column": PLAIN[2]}
        described = asked(catalog, "describe_column", of)
        return counted["counts"][0]["count"]["population"].get("n_true"), described["statistics"]

    alone = told(2, None)
    assert alone[0] == 1
    assert alone[1]["distribution"].get("reason", "listed") == "listed"
    curated(store, "later", [set_("dataset", "disclosure", {"min_cell_count": K})])
    assert told(2, None) == alone
    # The later release's count is in force, and a floor is over the older one too.
    for release, floor in ((3, None), (2, K)):
        small, grades = told(release, floor)
        assert small != 1, (release, floor)
        assert grades != alone[1], (release, floor)
