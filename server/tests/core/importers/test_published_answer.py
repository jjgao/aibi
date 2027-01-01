"""What an import and a re-import really publish, made into the operator's answer (SPEC D470, D231,
D239, D266): a note of every kind and a change of every sort, each as the importers, the build and
the carry write it. The answer is made once the release is committed, so a model that refused one of
them would answer that the server failed, of a release that readers have.

The kinds are read from ``NoteKind`` and the sorts from ``Happened``, so that one added later fails
here until a real import or re-import below makes it.
"""

import json
from pathlib import Path
from typing import Any, get_args

from tests.core import notes_ledger as ledger
from tests.core.catalog import test_grouped_sources as grouped

from aibi.core.importers.run import Published
from aibi.core.operator import router
from aibi.core.schema.curation import ChangeRequest
from aibi.core.schema.operator import GivesUp
from aibi.core.schema.pack_api import NoteKind
from aibi.core.store import sessions
from aibi.core.store.carry import Happened
from aibi.core.store.store import Store

Lifecycle = Any
Variant = Any
Roots = Any
Grid = Any
ADA = "operator:ada"


def curate(store: Store, dataset: str, *edits: dict[str, Any]) -> None:
    opened = sessions.open_session(store, dataset, ADA)
    request = ChangeRequest.model_validate({"edits": list(edits)})
    draft = sessions.change(store, dataset, opened.handle, opened.draft, request, ADA)
    sessions.publish(store, dataset, opened.handle, draft, ADA)


def libraries(lifecycle: Lifecycle, library_variant: Variant, store: Store) -> list[Published]:
    """The library, curated, then as its next export and without its copies."""
    found = [lifecycle.import_(library_variant(), dataset="lib")]
    removed = [
        {"op": "remove_descriptor", "descriptor": f"{kind}:{name}.book_id"}
        for name in ("copies", "shelvings")
        for kind in ("cov", "rel")
    ]
    key = ["book_id", "title"]
    curate(
        store,
        "lib",
        {"op": "set", "descriptor": "books", "pointer": "/fields/primary_key", "value": key},
        *removed,
    )
    found.append(lifecycle.reimport(library_variant(source="library_next"), dataset="lib"))
    without = library_variant(without=["copies.csv"])
    # What was removed on the copies is left behind with them, which has to be said (D476).
    gone = GivesUp(settings={"copies": ["all"]})
    return [*found, lifecycle.reimport(without, dataset="lib", gives_up=gone)]


def tokens(lifecycle: Lifecycle, roots: Roots, store: Store) -> list[Published]:
    """A column whose missing codes were removed, and then has a new one, which has to be said:
    the removal is given up, and the codes return (D482)."""

    def written(*cells: str) -> Path:
        rows = "".join(f"{n},{cell}\n" for n, cell in enumerate(cells))
        return roots.write("tokens/t.csv", f"id,v\n{rows}".encode())

    found = [lifecycle.import_(written("a", "b", "a", "NA"), dataset="tokens")]
    codes = {"op": "remove", "descriptor": "t.v", "pointer": "/fields/missing_codes"}
    curate(store, "tokens", codes)
    again = written("a", "b", "a", "NA", "N/A")
    given = GivesUp(settings={"t.v": ["/fields/missing_codes"]})
    return [*found, lifecycle.reimport(again, dataset="tokens", gives_up=given)]


def ledgers(lifecycle: Lifecycle, roots: Roots) -> list[Published]:
    """A pack's ledger whose importer writes a note of each kind that an importer may, and then
    with an amount that does not parse, a channel no plan audits and a key that repeats."""
    given: dict[str, Any] = {"registry": ledger.REGISTRY, "pack": "notesledger", "dataset": "led"}
    invoices = [ledger.invoice(n) for n in range(1, 6)]
    broken = [
        *invoices,
        ledger.invoice(6, id="i01"),
        ledger.invoice(7, amount="many"),
        ledger.invoice(8, channel="none"),
    ]

    def written(rows: Any) -> Path:
        [(name, content)] = ledger.Ledger(rows, key_status="proposed").write().items()
        file: Path = roots.write(f"ledger/{name}", content)
        return file.parent

    return [
        lifecycle.import_(written(invoices), **given),
        lifecycle.reimport(written(broken), **given),
    ]


def plots(lifecycle: Lifecycle, roots: Roots) -> list[Published]:
    """A table that its importer flags, and then does not: the flag is kept (D451)."""
    given: dict[str, Any] = {"registry": grouped.REGISTRY, "pack": "plots", "dataset": "plots"}

    def written(sites: int, **flagged: bool) -> Path:
        content = json.dumps({**grouped.plots(sites, 5, 5), "flagged": flagged}).encode()
        file: Path = roots.write("plots/plots.json", content)
        return file.parent

    return [
        lifecycle.import_(written(5, notes=True), **given),
        lifecycle.reimport(written(6), **given),
    ]


def test_a_note_of_every_kind_and_a_change_of_every_sort_is_answered(
    lifecycle: Lifecycle, library_variant: Variant, roots: Roots, grid: Grid, store: Store
) -> None:
    orchard = grid.write(
        trees=(("t_a", "apple"), ("t_b", "pear")),
        header=("t_a", "t_b"),
        grades=(("autumn", "", "0"), ("spring", "A", "B")),
        pickings=(("t_a", "ann", "bob"),),
    )
    published = [
        *libraries(lifecycle, library_variant, store),
        *tokens(lifecycle, roots, store),
        *ledgers(lifecycle, roots),
        *plots(lifecycle, roots),
        lifecycle.import_(orchard, registry=grid.registry, pack="grid", dataset="orchard"),
    ]
    kinds: set[str] = set()
    sorts: set[str] = set()
    for given in published:
        answer = router._published("d", given)  # pyright: ignore[reportPrivateUsage]
        body = json.loads(answer.model_dump_json())
        assert (len(body["notes"]), len(body["changes"])) == (len(given.notes), len(given.changes))
        assert not {"notes_truncated", "changes_truncated"} & body.keys()
        for note, said in zip(given.notes, body["notes"], strict=True):
            assert (said["kind"], said.get("subject")) == (note.kind, note.subject)
            assert (said.get("count"), said["rows"]) == (note.count, list(note.rows))
        for change, said in zip(given.changes, body["changes"], strict=True):
            assert said == {
                "descriptor": change.descriptor,
                "pointer": change.pointer,
                "happened": change.happened,
            }
        kinds |= {note.kind for note in given.notes}
        sorts |= {change.happened for change in given.changes}
    assert kinds == set(get_args(NoteKind))
    assert sorts == set(get_args(Happened))
