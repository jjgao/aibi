"""A curation session on the lending library, for the tests of what a draft changes and of what an
accept would change (SPEC D463, D466): each entry of its import has its inference, as an importer
writes it, and a pack ``shelf`` takes any extension."""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter
from tests.core.catalog.world import ticking_clock
from tests.core.store import changes_oracle as oracle

import aibi
from aibi.core.schema.curation import ChangeRequest, ProposalInput
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.operator import AcceptPreview, DraftChanges, DraftNext
from aibi.core.schema.pack_api import Pack, PackManifest, PackRegistry
from aibi.core.store import sessions, statistics
from aibi.core.store.changes import accept_preview, draft_changes
from aibi.core.store.proposals import propose_descriptor
from aibi.core.store.sessions import Opened
from aibi.core.store.store import Pin, Store

Library = Any
Json = dict[str, Any]
ADA = "operator:ada"
AT = "2026-01-01T00:00:00Z"
ADAPTER: TypeAdapter[Descriptor] = TypeAdapter(Descriptor)
ANY: Json = {"type": "object"}
SHELF = Pack(
    manifest=PackManifest(id="shelf", version="1.0.0", results_version=1, requires_core=">=0.0.1"),
    extension_schemas=dict.fromkeys(("dataset", "table", "column"), ANY),
)
REGISTRY = PackRegistry([SHELF], core_version=aibi.__version__)


def imported_by_a_file(descriptor: Descriptor, **given: Any) -> Descriptor:
    """The descriptor as an importer writes it: every entry with its inference."""
    written = {**descriptor.model_dump(mode="json"), "definition": "As imported", **given}
    values = {"/label": written["label"], "/definition": written["definition"]}
    values |= {f"/fields/{name}": value for name, value in written["fields"].items()}
    for pack, extension in written.get("extensions", {}).items():
        values |= {f"/extensions/{pack}/{name}": value for name, value in extension.items()}
    entry = {"status": "imported", "by": "importer:files@1", "at": AT}
    written["curation"] = {key: {**entry, "inferred": value} for key, value in values.items()}
    return ADAPTER.validate_json(json.dumps(written))


@dataclass
class Desk:
    """The library with an open session, and its draft."""

    store: Store
    opened: Opened
    draft: str
    seen: list[str] = field(default_factory=list[str])

    def change(self, *edits: Json, state: str | None = None) -> str:
        request = ChangeRequest.model_validate({"edits": list(edits)})
        given = (self.store, "lib", self.opened.handle, self.draft, request, ADA)
        self.draft = sessions.change(*given, state=state, registry=REGISTRY)
        return self.draft

    def publish(self, state: str | None = None) -> None:
        given = (self.store, "lib", self.opened.handle, self.draft, ADA)
        sessions.publish(*given, state=state, registry=REGISTRY)

    def discard(self, state: str | None = None) -> None:
        sessions.discard(self.store, "lib", self.opened.handle, self.draft, ADA, state=state)

    def page(self, start: int | None = None) -> DraftChanges:
        """The page from ``start`` on, at the session's state now."""
        state = None if start is None else self.page().state
        return draft_changes(self.store, "lib", self.draft, state=state, start=start)

    def after(self, following: DraftNext) -> DraftChanges:
        given = (self.store, "lib", self.draft)
        return draft_changes(*given, state=following.state, start=following.start)

    def pages(self) -> list[DraftChanges]:
        found = [self.page()]
        while (last := found[-1].next) is not None:
            assert len(found) < 1000
            found.append(self.after(last))
        return found

    def propose(self, descriptor: str, pointer: str = "/definition", **given: Any) -> int:
        fields = given or {"value": "Proposed"}
        proposal = ProposalInput.model_validate(
            {"descriptor": descriptor, "pointer": pointer, "evidence": "Why", **fields}
        )
        return propose_descriptor(self.store, "lib", proposal, "agent:helper", registry=REGISTRY)

    def preview(self, proposal: int, draft: str | None = None) -> AcceptPreview:
        given = (self.store, "lib", draft or self.draft, proposal, ADA)
        return accept_preview(*given, registry=REGISTRY)

    def body(self, descriptor: str, **given: Any) -> Json:
        [found] = [d for d in self.store.descriptors(self.draft) if d.id == descriptor]
        written = found.model_dump(mode="json")
        return {k: v for k, v in {**written, **given}.items() if k not in ("version", "curation")}


Opens = Callable[..., Desk]


@contextmanager
def desks(tmp_path: Path, library: Library) -> Iterator[Opens]:
    """Makes a desk on the library as imported, after a release of ``edits`` if any are given."""
    made: list[Store] = []

    def make(
        *edits: Json, revise: Callable[[list[Descriptor]], list[Descriptor]] | None = None
    ) -> Desk:
        store = Store(tmp_path / f"data{len(made)}", clock=ticking_clock())
        made.append(store)
        descriptors = [imported_by_a_file(found) for found in library.descriptors()]
        if revise is not None:
            descriptors = revise(descriptors)
        with store.pin() as pin:
            built = store.import_release(
                pin, "lib", descriptors, library.sources(), library.layouts
            )
            store.publish("lib", built.manifest.hash, ADA)
        opened = sessions.open_session(store, "lib", ADA)
        desk = Desk(store, opened, opened.draft)
        if edits:
            desk.change(*edits)
            desk.publish()
            opened = sessions.open_session(store, "lib", ADA)
            desk = Desk(store, opened, opened.draft)
        return desk

    try:
        yield make
    finally:
        for store in made:
            store.close()


def set_(descriptor: str, pointer: str, value: Any) -> Json:
    return {"op": "set", "descriptor": descriptor, "pointer": pointer, "value": value}


def remove(descriptor: str, pointer: str | None = None) -> Json:
    if pointer is None:
        return {"op": "remove_descriptor", "descriptor": descriptor}
    return {"op": "remove", "descriptor": descriptor, "pointer": pointer}


def accept(proposal: int) -> Json:
    return {"op": "accept", "proposal": proposal}


def items(page: DraftChanges | AcceptPreview) -> list[Json]:
    found: list[Json] = json.loads(page.model_dump_json())["changes"]
    return found


def held(store: Store, release: str) -> oracle.Stored:
    return oracle.stored(store.descriptors(release), store.tombstones(release))


@dataclass(frozen=True)
class Moved:
    """What of two releases' manifests differs, but the descriptors and the tombstones, told by
    reading them here and not by what the server compares them with."""

    cells: set[str]
    """The tables whose cells are not what they were."""
    statistics: set[str]
    report: bool
    other: bool


def moved(store: Store, before: str, after: str) -> Moved:
    def read(digest: str | None) -> Any:
        return {} if digest is None else json.loads(store.blobs.read(digest))

    one, two = (store.manifest(release).model_dump(mode="json") for release in (before, after))
    for given in (one, two):
        del given["descriptors"], given["tombstones"]
        given["hashes"] = {table["id"]: table.pop("hash") for table in given["tables"]}
        given["report"] = read(given["report"]).get("notes", [])
        blob = given.pop("statistics")
        given["counted"] = {} if blob is None else statistics.decode(store.blobs.read(blob))
    assert one["hashes"].keys() == two["hashes"].keys()
    left, right = ({**given["counted"]} for given in (one, two))
    return Moved(
        {table for table, digest in one["hashes"].items() if digest != two["hashes"][table]},
        {table for table in left.keys() | right.keys() if left.get(table) != right.get(table)},
        one["report"] != two["report"],
        any(
            one[name] != two[name]
            for name in one.keys() | two.keys()
            if name not in ("hashes", "counted", "report")
        ),
    )


PEOPLE = ("m-90", "m-91", "m-92")
"""Members the library has not, each without a loan, for a test to erase."""


@dataclass
class Read:
    """A person whom an erasure would leave waiting: ``query`` still reads ``release``, the last
    that holds them."""

    person: str
    release: str
    query: Pin


def peopled(opens: Opens, library: Library, *edits: Json) -> tuple[Desk, list[Read]]:
    """A desk on the library after one release for each of ``PEOPLE``, each without the one the
    release before had first, and then one of ``edits``. Each earlier one is read by a query."""
    desk = opens()
    store = desk.store
    desk.discard()
    read: list[Read] = []
    for first in range(len(PEOPLE) + 1):
        rows = "".join(f"{name},Eve,2022-01-01,5,\n" for name in PEOPLE[first:]).encode()
        with store.pin() as pin:
            descriptors = [imported_by_a_file(found) for found in library.descriptors()]
            sources = library.sources(members=library.members + rows)
            built = store.import_release(pin, "lib", descriptors, sources, library.layouts)
            store.publish("lib", built.manifest.hash, ADA)
        if first < len(PEOPLE):
            query = store.pin()
            query.manifest(built.manifest.hash)
            read.append(Read(PEOPLE[first], built.manifest.hash, query))
    opened = sessions.open_session(store, "lib", ADA)
    desk = Desk(store, opened, opened.draft)
    if edits:
        desk.change(*edits)
        desk.publish()
        desk = reopened(desk)
    return desk, read


def reopened(desk: Desk) -> Desk:
    opened = sessions.open_session(desk.store, "lib", ADA)
    return Desk(desk.store, opened, opened.draft)


def said(name: str) -> str:
    return f"as {name} said"
