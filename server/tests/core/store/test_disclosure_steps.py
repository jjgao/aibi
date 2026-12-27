"""``DisclosureChange.memberships`` asks of every relationship at once (SPEC D468) what the analyses
ask of one at a time: with the same answers, and at a cost that grows with the release.

``ORACLE`` is that question as it was written before D468 asked it of all: it scans every
relationship for each unique set and each column. It shares with the rule what it is about
(``FREE_DATATYPES``, ``derived_inputs`` and the lookups of a release by id) and none of its
helpers. The domain is every release of two tables with no relationship, one or two of them, from
either table to either (to itself too), over the key or another column, of either cardinality; each
table without a key, keyed by one column or by both; the other column free, bounded by its datatype,
or derived from the key; and the first relationship with a record filter or without. ``DOMAIN`` is
its size. ``PAIRED`` of the releases, drawn by a seed, are each one side of two pairs, once before
and once after, and the pairs declare each count or none: a count, the server's floor included,
decides whether anything is withheld and never over which relationships.

The cost is a count: function starts, jumps and branches (``sys.monitoring``), for each function of
``aibi`` by itself, so that a small quadratic part is not hidden by a large linear one. A release
twice as large may take each twice as many, on every shape. Not seen: a scan that C code makes, such
as ``in`` on a tuple.

Mutants: every relationship scanned for each table; a child table asked once for each of its
relationships; the restricted columns read for each unique set, or for each column; ``open_step``
asked of a table's relationship to itself; the parent asked instead of the child; a manifest's
tables scanned for each table.
"""

import itertools
import random
import sys
import threading
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from types import CodeType

import pytest
from tests.core.catalog.world import ticking_clock
from tests.core.store.desk import ADA, Desk, set_

import aibi
from aibi.core.engine import build
from aibi.core.engine.data import Release
from aibi.core.engine.graph import Step
from aibi.core.engine.resolve import FREE_DATATYPES, bounded_steps, open_path
from aibi.core.schema import descriptors
from aibi.core.schema.descriptors import Descriptor, RelationshipDescriptor, derived_inputs
from aibi.core.store import sessions
from aibi.core.store.build import Layout
from aibi.core.store.changes import disclosure_between
from aibi.core.store.sources import TextSource
from aibi.core.store.store import Store

# --- The oracle -----------------------------------------------------------------------------------


def unique_sets(release: Release, table: str) -> Iterator[Sequence[str]]:
    described = release.table(table)
    if described is not None and described.fields.primary_key:
        yield described.fields.primary_key
    for other in release.relationships:
        if other.fields.parent_table == table:
            yield other.fields.parent_columns
        if other.fields.child_table == table and other.fields.cardinality == "one-to-one":
            yield other.fields.child_columns


def restricted(release: Release, table: str) -> set[str]:
    found: set[str] = set()
    for other in release.relationships:
        if other.fields.child_table == table:
            found |= {*other.fields.child_columns}
            coverage = release.coverage(other.id)
            found |= set() if coverage is None else {*(coverage.fields.record_filter or {})}
    checked = found.union(*unique_sets(release, table))
    # No column here is derived from a derived one, so that one pass reaches every input.
    for name in checked:
        described = release.column(table, name)
        if described is not None and described.fields.derived is not None:
            found |= {column for _, column in derived_inputs(described.fields.derived)}
    return found


def free(release: Release, table: str, name: str) -> bool:
    described = release.column(table, name)
    return (
        described is not None
        and described.fields.derived is None
        and described.fields.datatype in FREE_DATATYPES
        and name not in restricted(release, table)
    )


def oracle(release: Release, found: RelationshipDescriptor) -> bool:
    """Whether memberships over the relationship are withheld: its down step is no open path."""
    child = found.fields.child_table
    return child == found.fields.parent_table or not all(
        any(free(release, child, name) for name in unique) for unique in unique_sets(release, child)
    )


# --- The domain -----------------------------------------------------------------------------------

TABLES = ("a", "b")
KEYS: tuple[tuple[str, ...] | None, ...] = (None, ("k",), ("k", "c"))
OTHER_COLUMN = ("string", "boolean", "derived")
COUNTS = (None, 2, 5)
LINKS = [
    (child, column, parent, one_to_one)
    for child, column, parent, one_to_one in itertools.product(
        TABLES, ("k", "c"), TABLES, (False, True)
    )
]
GRAPHS: list[tuple[tuple[str, str, str, bool], ...]] = [
    (),
    *((link,) for link in LINKS),
    *itertools.combinations(LINKS, 2),
]
DOMAIN = (1 + 2 * (16 + 120)) * (3 * 3) ** 2
PAIRED = 6000


def releases() -> Iterator[tuple[Descriptor, ...]]:
    """The domain, without its dataset; a descriptor is made once."""
    sides = {
        name: [
            (
                build.table(name, key),
                build.column(f"{name}.k", "string"),
                build.column(f"{name}.c", "string", derived=upper)
                if other == "derived"
                else build.column(f"{name}.c", other),
            )
            for key, other in itertools.product(KEYS, OTHER_COLUMN)
        ]
        for name in TABLES
    }
    links = {
        (link, role): build.relationship(
            link[0], [link[1]], link[2], ["k"], role=role, one_to_one=link[3]
        )
        for link in LINKS
        for role in ("one", "two")
    }
    filters = {
        name: build.coverage(f"rel:{name}.one", "all", record_filter={"c": ["v"]})
        for name in TABLES
    }
    for (left, right), graph in itertools.product(itertools.product(*sides.values()), GRAPHS):
        described = [links[link, role] for link, role in zip(graph, ("one", "two"), strict=False)]
        yield (*left, *right, *described)
        if graph:
            yield (*left, *right, *described, filters[graph[0][0]])


upper = {"op": "value_map", "input": "k", "map": {"v": "w"}}


def test_every_relationship_is_answered_as_the_analyses_answer_one() -> None:
    every = list(releases())
    assert len(every) == DOMAIN == 22113
    datasets = [
        build.dataset(**({} if k is None else {"disclosure": {"min_cell_count": k}}))
        for k in COUNTS
    ]
    expected: list[frozenset[str]] = []
    met: Counter[tuple[bool, bool]] = Counter()
    for described in every:
        release = Release(dataset="", manifest="", descriptors=described, tables={})
        told = [(found, oracle(release, found)) for found in release.relationships]
        expected.append(frozenset(found.id for found, bounded in told if bounded))
        assert bounded_steps(release) == expected[-1], [found.fields for found, _ in told]
        for found, bounded in told:
            itself = found.fields.child_table == found.fields.parent_table
            assert open_path(release, (Step(found.id, "down"),)) == (not bounded)
            met[itself, bounded] += 1
    # A relationship of a table to itself is never open; of the others, both are met often.
    assert met[True, False] == 0
    assert min(met[True, True], met[False, True], met[False, False]) > 2000, met
    order = random.Random(468).sample(range(DOMAIN), PAIRED)
    counts = itertools.cycle(itertools.product(range(len(COUNTS)), repeat=2))
    moved = 0
    for one, other, (was, now) in zip(order, [*order[1:], order[0]], counts, strict=False):
        before = (datasets[was], *every[one])
        after = (datasets[now], *every[other])
        found = disclosure_between(before, after).memberships
        assert found.on == sorted(expected[other] - expected[one])
        assert found.off == sorted(expected[one] - expected[other])
        moved += bool(found.on) + bool(found.off)
    assert moved > PAIRED / 2


# --- The cost -------------------------------------------------------------------------------------

HOME = str(Path(aibi.__file__).parent)
ONE_BY_ONE = str(descriptors.__file__)
"""Its functions read one descriptor each, which is what a dump costs: their calls are counted."""
MONITORING = sys.monitoring
EVENTS = MONITORING.events.PY_START | MONITORING.events.JUMP | MONITORING.events.BRANCH
Work = dict[str, int]


def work(run: Callable[[], object]) -> Work:
    """What ``run`` does, for each function of ``aibi`` that it runs in this thread: a store has
    one of its own."""
    seen: Counter[CodeType] = Counter()
    here = threading.get_ident()

    def start(code: CodeType, *_: object) -> object:
        if not code.co_filename.startswith(HOME):
            return MONITORING.DISABLE
        seen[code] += threading.get_ident() == here
        return None

    def inside(code: CodeType, *_: object) -> object:
        return MONITORING.DISABLE if code.co_filename == ONE_BY_ONE else start(code)

    tool = next(n for n in range(6) if MONITORING.get_tool(n) is None)
    MONITORING.use_tool_id(tool, "work")
    try:
        MONITORING.register_callback(tool, MONITORING.events.PY_START, start)
        MONITORING.register_callback(tool, MONITORING.events.JUMP, inside)
        MONITORING.register_callback(tool, MONITORING.events.BRANCH, inside)
        MONITORING.restart_events()
        MONITORING.set_events(tool, EVENTS)
        run()
    finally:
        MONITORING.set_events(tool, 0)
        MONITORING.free_tool_id(tool)
    found: Work = {}
    for code, count in seen.items():
        name = f"{Path(code.co_filename).stem}:{code.co_qualname}:{code.co_firstlineno}"
        found[name] = found.get(name, 0) + count
    return found


def steeper(small: Work, large: Work) -> dict[str, tuple[int, int]]:
    """The functions that a release twice as large makes work more than twice as much, and a
    tenth: of 20 or more, where a fixed part no longer decides."""
    return {
        name: (small.get(name, 0), count)
        for name, count in large.items()
        if count > 20 and count > 2.2 * small.get(name, 0)
    }


def hub(size: int, one_to_one: bool = False) -> list[Descriptor]:
    """One table with ``size`` relationships from it and as many to it."""
    names = [f"c{n}" for n in range(size)]
    return [
        *(build.table("top", ["k"]), build.column("top.k", "string")),
        *(build.table("hub", ["k", "free"]), build.column("hub.free", "string")),
        *(build.column(f"hub.{name}", "string") for name in ("k", *names)),
        *(build.relationship("hub", [n], "top", ["k"], one_to_one=one_to_one) for n in names),
        *(build.coverage(f"rel:hub.{n}", "all", record_filter={n: ["v"]}) for n in names),
        *(build.table(f"t{n}") for n in range(size)),
        *(build.column(f"t{n}.of", "string") for n in range(size)),
        *(build.relationship(f"t{n}", ["of"], "hub", ["k"]) for n in range(size)),
    ]


def ring(size: int, each: int) -> list[Descriptor]:
    """``size`` tables of ``each`` relationships, each to another of the tables."""
    found: list[Descriptor] = []
    for n in range(size):
        name, columns = f"t{n}", [f"f{i}" for i in range(each)]
        found += [build.table(name, ["k"]), build.column(f"{name}.k", "string")]
        found += [build.column(f"{name}.{column}", "string") for column in columns]
        found += [
            build.relationship(name, [column], f"t{(n + 1 + i) % size}", ["k"])
            for i, column in enumerate(columns)
        ]
    return found


def selves(size: int) -> list[Descriptor]:
    """One table with ``size`` relationships to itself."""
    names = [f"c{n}" for n in range(size)]
    return [
        *(build.table("t", ["k"]), build.column("t.k", "string")),
        *(build.column(f"t.{name}", "string") for name in names),
        *(build.relationship("t", [name], "t", ["k"]) for name in names),
    ]


def derived(size: int) -> list[Descriptor]:
    """A table keyed by the last of ``size`` columns, each derived from the one before it."""
    names = [f"c{n}" for n in range(size)]
    return [
        *(build.table("top", ["k"]), build.column("top.k", "string")),
        *(build.table("t", [names[-1]]), build.column("t.k", "string")),
        *(
            build.column(f"t.{name}", "string", derived={**upper, "input": before})
            for before, name in itertools.pairwise(["k", *names])
        ),
        build.relationship("t", ["k"], "top", ["k"]),
    ]


SHAPES: Mapping[str, tuple[int, Callable[[int], list[Descriptor]]]] = {
    "hub": (100, hub),
    "hub, one to one": (100, lambda size: hub(size, one_to_one=True)),
    "tables of five keys": (500, lambda size: ring(size, 5)),
    "chain": (500, lambda size: ring(size, 1)),
    "to itself": (200, selves),
    "derived key": (500, derived),
}


@pytest.mark.parametrize("shape", SHAPES)
def test_the_work_grows_with_the_release_whatever_its_shape(shape: str) -> None:
    """The larger is up to 1,000 tables of 5 keys. Both sides are read: one has a label else."""
    size, made = SHAPES[shape]
    found: list[Work] = []
    for count in (size, 2 * size):
        described = [build.dataset(), *made(count)]
        other = [build.dataset(name="Another"), *described[1:]]
        found.append(work(lambda one=described, two=other: disclosure_between(one, two)))
    small, large = found
    assert steeper(small, large) == {}
    # What is counted is there: each side has a table and a relationship to be asked of.
    asked = [name for name in large if ":_open_table:" in name or ":_open_alone:" in name]
    assert len(asked) == (1 if shape == "to itself" else 2)


PARSE = {
    "format": "csv",
    "encoding": "utf-8",
    "delimiter": ",",
    "quote": '"',
    "header_row": 0,
    "skip_rows": 0,
}


def listed(root: Path, size: int) -> Iterator[Work]:
    """A listing, and the previews of a definition and of a datatype, of ``size`` tables of which
    each has a label that the draft changes."""
    names = ("k", "f0", "f1")
    source = {
        f"t{n}": TextSource((",".join(names) + "\n" + ",".join("a" * 3) + "\n").encode())
        for n in range(size)
    }
    layouts = {table: Layout(table, tuple(zip(names, names, strict=True))) for table in source}
    described = [
        found
        if found.kind != "table"
        else build.table(
            found.id,
            ["k"],
            source={
                "kind": "file",
                "name": found.id,
                "original_name": f"{found.id}.csv",
                "parse": PARSE,
            },
        )
        for found in ring(size, 2)
    ]
    store = Store(root / f"data{size}", clock=ticking_clock())
    try:
        with store.pin() as pin:
            built = store.import_release(pin, "lib", [build.dataset(), *described], source, layouts)
            store.publish("lib", built.manifest.hash, ADA)
        opened = sessions.open_session(store, "lib", ADA)
        desk = Desk(store, opened, opened.draft)
        desk.change(*(set_(f"t{n}.f0", "/label", "Another") for n in range(size)))
        yield work(desk.page)
        for given in ({"descriptor": "t1.f0"}, {"descriptor": "t1.f1", "value": "category"}):
            pointer = {"pointer": "/fields/datatype"} if "value" in given else {}
            proposal = desk.propose(**given, **pointer)
            yield work(lambda proposal=proposal: desk.preview(proposal))
    finally:
        store.close()


def test_a_listing_and_a_preview_walk_a_release_once_and_not_once_for_each_descriptor(
    tmp_path: Path,
) -> None:
    for small, large in zip(listed(tmp_path, 15), listed(tmp_path, 30), strict=True):
        assert steeper(small, large) == {}
        assert sum(large.values()) > 10_000
