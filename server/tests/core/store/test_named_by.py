"""What names a descriptor of a draft (``DraftDescriptorShown.named_by``, SPEC D487), held to what a
change says that takes it out.

**The oracle** is the change: ``removal`` asks ``edits_preview`` and then ``sessions.change`` to
remove a descriptor, and reads which descriptors each refuses; neither is asked what names what.
``agrees`` holds ``named_by`` to it over **every descriptor of a draft**: of the lending library, of
an orchard with a coverage that a relationship's scope walks, a grouped one, an endpoint, and
derived columns of derived ones and in a key, and (``tests/packs/onco/test_named_by.py``) of a
study as the oncology pack imports it. What is shared with the rule: ``check_release``, which
both the change and ``named_by`` run.

Mutants: the positions read of the list with the descriptor; no list, or one for a table or a
source's column; ``more`` never said, or at exactly ``MAX_NAMED_BY``; one fewer or all listed;
the release's order in place of the list's; ``columns`` of every table, or of another kind, or
in the release's order, of a table whose id the other's begins with, or no more than a key can
have. Two live on, since nothing here tells them apart: the
refusals cut at 1,000 first (they come in the list's order, and the first 100 ids have fewer),
and ``UNKNOWN_DESCRIPTOR`` alone counted (no removal of these drafts is refused otherwise).
"""

from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
from tests.core.catalog.world import ADA, ticking_clock
from tests.core.engine.read_out import publish
from tests.core.store.desk import REGISTRY, Json, desks, imported_by_a_file

from aibi.core.engine import build
from aibi.core.schema.curation import ChangeRequest
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.limits import MAX_COLUMNS, MAX_NAMED_BY, MAX_REFUSALS
from aibi.core.schema.operator import EditsPreviewRequest
from aibi.core.schema.pack_api import PackRegistry
from aibi.core.schema.refusals import Refusal
from aibi.core.store import sessions
from aibi.core.store.changes import draft_descriptor, draft_descriptors, edits_preview
from aibi.core.store.edits import EditRefused
from aibi.core.store.store import Store

KEPT = ("dataset", "table", "column")
"""The kinds of which a session removes none, but a derived column."""


def removal(
    store: Store,
    dataset: str,
    opened: sessions.Opened,
    descriptor: str,
    registry: PackRegistry | None,
) -> Sequence[Refusal]:
    """What the preview of a removal says against it, and then the change, which says the same."""
    edits = [{"op": "remove_descriptor", "descriptor": descriptor}]
    asked = ChangeRequest.model_validate({"edits": edits})
    shown = EditsPreviewRequest.model_validate({"draft": opened.draft, "edits": edits})
    given = (store, dataset, opened.draft)
    try:
        edits_preview(*given, shown.edits, ADA, registry=registry)
    except EditRefused as error:
        refusals = error.refusals
    else:
        return []
    with pytest.raises(EditRefused) as refused:
        sessions.change(store, dataset, opened.handle, opened.draft, asked, ADA, registry=registry)
    assert [(one.code, one.path) for one in refused.value.refusals] == [
        (one.code, one.path) for one in refusals
    ]
    return refusals


def agrees(
    store: Store, dataset: str, opened: sessions.Opened, registry: PackRegistry | None = None
) -> dict[str, list[str]]:
    """Asserts of every descriptor of a draft that what names it is what its removal is refused at,
    and gives the lists that are not empty."""
    page = draft_descriptors(store, dataset, opened.draft)
    assert page.next is None
    derived = {
        one.id
        for one in store.descriptors(opened.draft)
        if one.kind == "column" and one.fields.derived is not None
    }
    found: dict[str, list[str]] = {}
    columns: dict[str, list[str]] = {}
    for one in page.descriptors:
        if one.kind == "column":
            table, _, name = one.descriptor.partition(".")
            columns.setdefault(table, []).append(name)
    for listed in page.descriptors:
        shown = draft_descriptor(store, dataset, opened.draft, listed.descriptor)
        # What the key of a table can be made of (D489), in the order of the list.
        assert (None if shown.columns is None else [one.name for one in shown.columns]) == (
            columns.get(listed.descriptor, []) if listed.kind == "table" else None
        )
        named = shown.named_by
        refusals = removal(store, dataset, opened, listed.descriptor, registry)
        at = [one.path or "" for one in refusals]
        if listed.kind in KEPT and listed.descriptor not in derived:
            assert named is None, listed.descriptor
            assert [*at] == ["/edits/0/descriptor"], listed.descriptor
            continue
        assert named is not None, listed.descriptor
        assert all(path.startswith("/draft/") for path in at), at
        refused = {path.split("/")[2] for path in at}
        assert named.descriptors == [one for one in page.descriptors if one.descriptor in refused]
        assert not named.more
        if refused:
            found[listed.descriptor] = [one.descriptor for one in named.descriptors]
    return found


def mapped(source: str) -> Json:
    return {"op": "value_map", "input": source, "map": {"v0": "v0"}}


def orchard() -> list[Descriptor]:
    """Trees on plots, their harvests and the grades that were asked of some plots: a scope that
    walks a relationship and reads a derived column, a grouped coverage, a key and an endpoint of
    derived columns, and a derived column of another."""
    walked = [{"rel": "rel:trunks.plot", "dir": "up"}]
    scope = {"kind": "value", "column": "plots.sort", "values": ["v0"], "via": walked}
    grouped = {
        "assignment": {
            "table": "asked",
            "parent_columns": {"tree": "id"},
            "group_column": "sheet",
        },
        "groups": {"table": "sheets", "group_column": "sheet", "scope_columns": {"grade": "grade"}},
    }
    coding = {"event": ["v0"], "censored": ["v1"]}
    return [
        build.dataset(),
        build.table("plots", ["id"]),
        build.column("plots.id", "string"),
        build.column("plots.soil", "category"),
        build.column("plots.sort", "category", derived=mapped("soil")),
        build.table("trees", ["id", "class"]),
        build.column("trees.id", "string"),
        build.column("trees.plot", "string"),
        build.column("trees.kind", "category"),
        build.column("trees.class", "category", derived=mapped("kind")),
        build.column("trees.month", "integer"),
        build.column(
            "trees.felled",
            "time_offset",
            units="mo",
            derived={"op": "arith", "operator": "+", "args": ["month", 1]},
        ),
        build.column("trees.alone", "category", derived=mapped("class")),
        build.relationship("trees", ["plot"], "plots", ["id"]),
        build.coverage("rel:trees.plot", "all"),
        build.descriptor(
            "endpoint",
            "ep:felled",
            {
                "table": "trees",
                "time_column": "felled",
                "status_column": "class",
                "event_coding": coding,
            },
        ),
        build.table("trunks", ["id"]),
        build.column("trunks.id", "string"),
        build.column("trunks.plot", "string"),
        build.relationship("trunks", ["plot"], "plots", ["id"]),
        build.table("harvests", ["id"]),
        build.column("harvests.id", "string"),
        build.column("harvests.trunk", "string"),
        build.column("harvests.grade", "category"),
        build.relationship("harvests", ["trunk"], "trunks", ["id"]),
        build.coverage(
            "rel:harvests.trunk",
            grouped,
            parent_scope=scope,
        ),
        build.table("asked", ["tree"], role="coverage"),
        build.column("asked.tree", "string"),
        build.column("asked.sheet", "string"),
        build.table("sheets", ["sheet", "grade"], role="coverage"),
        build.column("sheets.sheet", "string"),
        build.column("sheets.grade", "category"),
    ]


@pytest.fixture
def store(tmp_path: Path) -> Iterator[Store]:
    made = Store(tmp_path / "data", clock=ticking_clock())
    try:
        yield made
    finally:
        made.close()


def test_what_names_a_descriptor_of_an_orchard_is_what_its_removal_is_refused_at(
    store: Store,
) -> None:
    publish(store, "orchard", orchard())
    found = agrees(store, "orchard", sessions.open_session(store, "orchard", ADA))
    assert found == {
        "plots.sort": ["cov:harvests.trunk"],
        "trees.class": ["trees", "trees.alone", "ep:felled"],
        "trees.felled": ["ep:felled"],
        "rel:trees.plot": ["cov:trees.plot"],
        "rel:trunks.plot": ["cov:harvests.trunk"],
        "rel:harvests.trunk": ["cov:harvests.trunk"],
    }


def test_a_table_s_columns_are_its_own_and_all_of_them(store: Store) -> None:
    """Beside a table whose id begins with its own, and past the columns that one key can have."""
    names = [f"c{n:02}" for n in range(MAX_COLUMNS + 4)]
    tables = {"trees": names, "trees_old": ["id", "old"], "tree": ["id"]}
    given: list[Descriptor] = [build.dataset()]
    for table, columns in tables.items():
        given += [build.table(table, columns[:1])]
        given += [build.column(f"{table}.{name}", "string") for name in columns]
    publish(store, "orchard", given)
    draft = sessions.open_session(store, "orchard", ADA).draft
    for table, columns in tables.items():
        shown = draft_descriptor(store, "orchard", draft, table).columns
        assert shown is not None
        assert [one.name for one in shown] == columns


def test_what_names_a_descriptor_of_the_library_is_what_its_removal_is_refused_at(
    tmp_path: Path, library: Any
) -> None:
    def covered(given: list[Descriptor]) -> list[Descriptor]:
        links = [one.id for one in given if one.kind == "relationship"]
        return [*given, *(imported_by_a_file(build.coverage(one, "all")) for one in links)]

    with desks(tmp_path, library) as make:
        desk = make(revise=covered)
        found = agrees(desk.store, "lib", desk.opened, REGISTRY)
    assert found == {
        "rel:loans.book": ["cov:loans.book"],
        "rel:loans.member": ["cov:loans.member"],
    }


@pytest.mark.parametrize("dependants", [MAX_NAMED_BY, MAX_NAMED_BY + 1, MAX_REFUSALS + 50])
def test_a_column_that_many_read_names_the_first_and_says_that_there_are_more(
    store: Store, dependants: int
) -> None:
    readers = [f"trees.d{n:04}" for n in range(dependants)]
    given = [
        build.dataset(),
        build.table("trees", ["id"]),
        build.column("trees.id", "string"),
        build.column("trees.kind", "category"),
        build.column("trees.class", "category", derived=mapped("kind")),
        *(build.column(one, "category", derived=mapped("class")) for one in reversed(readers)),
    ]
    publish(store, "orchard", given)
    opened = sessions.open_session(store, "orchard", ADA)
    named = draft_descriptor(store, "orchard", opened.draft, "trees.class").named_by
    assert named is not None
    found = [one.descriptor for one in named.descriptors]
    assert (found, named.more) == (readers[:MAX_NAMED_BY], dependants > MAX_NAMED_BY)
    refused = removal(store, "orchard", opened, "trees.class", None)
    assert len(refused) == min(dependants, MAX_REFUSALS) + (dependants > MAX_REFUSALS)
