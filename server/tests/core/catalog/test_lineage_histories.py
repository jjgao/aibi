"""The public queue's lineage over label histories (SPEC D453): a ``gap`` note may have been
written against any earlier label's descriptors, so a note on a ``rel:``, ``cov:`` or ``ep:``
subject is judged by what the subject touches in the served label and in every label before it,
and the lineage is incomplete (every such note left out under *k*) once an earlier label is
withdrawn, judged from the label table alone, or its descriptors cannot be read.

- **The brute force** (``check_histories``): two worlds a history, ``ok`` and ``gap``, which
  differ only in the rows of the flagged ``books`` (``tests.core.repoint_ledger``, a direct
  coverage whose ``parents`` name ``books`` or ``books2``), each history in a store of its own. A
  history is an import naming one of the two, then up to three publishes drawn from ``STEPS``:
  ``R`` a re-import through the pack naming the other table than its last import did (naming
  ``books``, it writes the gap), ``P`` a repoint to the other table, ``A`` a change of an
  ``assumed`` declaration (a new report blob, ``build._followed``), ``L`` an edit naming no table,
  ``PA`` a repoint and a declaration in one change; and at most one ``DAMAGES`` of an earlier
  label: ``W`` withdrawn, ``X`` its descriptors' blob missing, ``C`` corrupt. Every label that can
  be served is served, by ``release=`` and the latest also without it, and under each *k* of the run
  no whole surface (``tests.core.surfaces``) splits a history's two worlds. The run counts the
  labels *k* None tells apart, and each of ``MUTANTS`` must split the queue of some label
  (``release=`` given) in the core suite's grid: ``served_only`` (no lineage), ``skip_import``,
  ``first_only``, ``prev_only``, ``prev_skipped`` (N05: the label just before the served one
  left out), ``same_blob`` (N06: the labels whose report blob is the served one's), ``corrupt_
  skipped`` (N01), ``missing_skipped``, ``withdrawn_skipped`` and ``release_ignored`` (N10: the
  lineage only for a request without ``release=``). The core suite runs ``CORE`` at *k* 2 and
  5; the ``histories`` job every history of ``full_grid`` at *k* 2 to 5
  (``tests/core/histories``).
- **The oracle** (``test_the_lineage_is_every_earlier_label_in_order``): over a history of ten
  labels, for every label given as ``release=``, cold and warm and after a withdrawal
  (warm and cold),
  ``Catalog._lineage``'s states are the touches of every earlier label, in order; any cap,
  subset, offset or order of the selection fails it, whatever the history's length. The named
  world κ (the writer at label 1, a repoint, three edits naming no table) is the end-to-end
  instance: ``cap_2`` and ``cap_3`` (the last two or three earlier labels alone) split it.
- Named worlds: P2 (a withdrawal drops for good a gap note whose subject touches no withheld
  table, whether the process caches the withdrawn label or a pin keeps its blobs: killing
  ``withdrawn_read`` and ``by_presence``), the never-read check (no withdrawn manifest is read or
  cached by a public call), P3 (a redaction requested while a public queue call runs is not held
  by it: killing ``pin_withdrawn``), P6 (a repoint and a declaration in one change: a new report
  blob, so a lineage of the labels sharing the served one's report would serve the gap), P7
  (the writer just before the served label, queried with ``release=3``), the flag set and
  cleared between labels (each label's queue judged by its own flag), an earlier
  label unreadable in every way (fail closed), and no lineage computed where no table
  is withheld.
"""

import itertools
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from functools import partial
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError
from tests.core import repoint_ledger as rl
from tests.core.catalog.journal import flag_edit
from tests.core.catalog.world import ADA, World, ticking_clock
from tests.core.importers.asking import answering, ends
from tests.core.surfaces import mask, split, surfaces

from aibi.core.catalog import notes as notes_module
from aibi.core.catalog import service
from aibi.core.catalog.notes import SERVED_ONLY, TOUCHES, Lineage, Touched, touches
from aibi.core.engine.data import withheld_tables
from aibi.core.importers.errors import ImportRefused
from aibi.core.importers.run import reimport_dataset
from aibi.core.schema.limits import ImportLimits
from aibi.core.schema.operator import GivesUp
from aibi.core.schema.pack_api import ImportOptions
from aibi.core.schema.refusals import RefusalCode
from aibi.core.store import proposals
from aibi.core.store.blobs import CorruptBlobError, MissingBlobError
from aibi.core.store.manifest import Manifest, hex_of
from aibi.core.store.redaction import Terms
from aibi.core.store.store import Pin, Store, StoreRefused

STEPS = ("R", "P", "A", "L", "PA")
DAMAGES = ("W", "X", "C")
COVERAGE = "cov:invoices.account_id"

History = tuple[str, tuple[str, ...], tuple[int, str] | None]
"""The table the import's coverage names, the steps after it, and the damage: the label and
which of ``DAMAGES``."""


def assume(n: int) -> dict[str, Any]:
    """An ``assumed`` declaration of the accounts' tier, a different value each time."""
    value = ("gold", "silver")[n % 2]
    return {
        "op": "set",
        "descriptor": "accounts.tier",
        "pointer": "/fields/assumed",
        "value": {"value": value, "tokens": ["NA"]},
    }


def later(n: int) -> dict[str, Any]:
    """An edit that names no table."""
    return {"op": "set", "descriptor": "dataset", "pointer": "/label", "value": f"Later {n}"}


def _parents(world: World, dataset: str) -> str:
    latest = world.store.latest(dataset)
    assert latest is not None
    [found] = [d for d in world.store.descriptors(latest.manifest) if d.id == COVERAGE]
    return found.model_dump(mode="json")["fields"]["parents"]["table"]


def _repoint(world: World, dataset: str) -> dict[str, Any]:
    other = OTHER[_parents(world, dataset)]
    return rl.repointed("direct", {**rl.Repoint().pointed(), "parents": other}, "parents")


OTHER = {"books": "books2", "books2": "books"}
PACK = "repointledger"


def reimport(world: World, dataset: str, variant: str, title: str, parents: str) -> None:
    """A re-import through the pack whose coverage names ``parents``. What an operator pointed
    elsewhere it asks for (D482), and is given up."""
    given = rl.Repoint(
        point={"parents": parents}, flags=["books"], rows={"books": variant}, name=title
    )
    source, confinement = world._source(dataset, given.write())  # pyright: ignore[reportPrivateUsage]
    options = ImportOptions(
        dataset=dataset, reader=confinement, limits=ImportLimits(), at=world.store.now()
    )
    again = partial(
        answering(reimport_dataset),
        world.store,
        source,
        options,
        ADA,
        registry=rl.REGISTRY,
        pack=PACK,
    )
    try:
        again()
    except ImportRefused as refused:
        asked = [(each.code, each.path) for each in refused.refusals]
        if asked != [(RefusalCode.CURATION_MOVED, f"/descriptors/{COVERAGE}")]:
            raise
        shown = world.store.resolve(dataset).manifest
        [question] = refused.refusals
        again(gives_up=GivesUp(settings={COVERAGE: ends(question)}), expected=shown)


def step(
    world: World, dataset: str, variant: str, title: str, name: str, n: int, pack: dict[str, str]
) -> None:
    """Publish one of ``STEPS``; ``pack`` holds the table the last import through the pack
    named, which a re-import toggles (the same source again would change nothing)."""
    if name == "R":
        pack["parents"] = OTHER[pack["parents"]]
        try:
            reimport(world, dataset, variant, title, pack["parents"])
        except ImportRefused as refused:
            # The pack says now what the operator had said: another name makes it a release.
            if [each.code for each in refused.refusals] != [RefusalCode.NO_CHANGE]:
                raise
            reimport(world, dataset, variant, f"{title} {n}", pack["parents"])
    elif name == "P":
        world.curate(dataset, _repoint(world, dataset))
    elif name == "A":
        world.curate(dataset, assume(n))
    elif name == "L":
        world.curate(dataset, later(n))
    else:
        assert name == "PA", name
        world.curate(dataset, _repoint(world, dataset), assume(n))


def publish(world: World, prefix: str, first: str, steps: Sequence[str]) -> list[str] | None:
    """The history's two worlds, or ``None`` when a step is refused (alike in both)."""
    members: list[str] = []
    trails: list[list[str]] = []
    for variant in ("ok", "gap"):
        dataset = f"{prefix}{variant}"
        given = rl.Repoint(
            point={"parents": first}, flags=["books"], rows={"books": variant}, name=prefix
        )
        world.publish(dataset, given.write(), registry=rl.REGISTRY, pack="repointledger")
        pack = {"parents": first}
        trail: list[str] = []
        for n, name in enumerate(steps):
            try:
                step(world, dataset, variant, prefix, name, n, pack)
            except (ImportRefused, StoreRefused) as refused:
                trail.append(f"{name}: {type(refused).__name__}")
                break
            trail.append(name)
        members.append(dataset)
        trails.append(trail)
    assert trails[0] == trails[1], trails
    return members if trails[0] == list(steps) else None


def forget(world: World) -> None:
    """Drop every cache of descriptors and touches, as a restart does."""
    world.store._manifests.clear()  # pyright: ignore[reportPrivateUsage]
    world.store._descriptors.clear()  # pyright: ignore[reportPrivateUsage]
    TOUCHES.clear()


def damage(world: World, members: Sequence[str], label: int, how: str) -> Callable[[], None]:
    """Withdraw the label (``W``), or delete (``X``) or corrupt (``C``) the blob of its
    descriptors (its manifest's blob the store's sweep reads, so a missing one is a broken store,
    not a state a call meets); returns what restores the blobs once the history is checked."""
    kept: dict[str, tuple[bytes, int]] = {}
    for dataset in members:
        manifest = world.store.resolve(dataset, label).manifest
        if how == "W":
            world.store.withdraw(dataset, label, ADA)
            continue
        digest = world.store.manifest(manifest).descriptors
        path = world.store.blobs.path(digest)
        if digest not in kept and path.exists():
            kept[digest] = (path.read_bytes(), path.stat().st_mode)
        if how == "X":
            world.store.blobs.delete(digest)
        else:
            assert how == "C", how
            path.chmod(0o644)
            path.write_bytes(b"[]")
    forget(world)

    def restore() -> None:
        for digest, (data, mode) in kept.items():
            path = world.store.blobs.path(digest)
            if path.exists():
                path.chmod(0o644)
            path.write_bytes(data)
            path.chmod(mode)
        forget(world)

    return restore


def servable(world: World, dataset: str) -> list[int]:
    """The labels that can be served: published, with a manifest and descriptors to read; none
    when the latest cannot be (the catalogue's search reads it)."""
    found: list[int] = []
    for label in world.store.labels(dataset):
        if label.withdrawn:
            continue
        try:
            world.store.descriptors(label.manifest)
        except (MissingBlobError, CorruptBlobError):
            continue
        found.append(label.label)
    latest = world.store.latest(dataset)
    return found if latest is not None and latest.label in found else []


def queue(world: World, dataset: str, k: int | None, release: int | None) -> str:
    from aibi.core.catalog.service import Catalog
    from aibi.core.schema.catalog import QueueRequest

    catalog = Catalog(world.store, floor=k, registry=rl.REGISTRY)
    pinned: dict[str, Any] = {} if release is None else {"release": release}
    answer = catalog.curation_queue(QueueRequest.model_validate({"dataset": dataset, **pinned}))
    return mask(answer.model_dump_json(), dataset)


# --- Mutants of the lineage, for the tests' power ----------------------------------------------


def _variant(
    choose: Callable[[service.Catalog, Any, list[Any]], list[Any]] = lambda c, r, e: e,
    errors: str = "closed",
    withdrawn: str = "closed",
) -> Callable[[service.Catalog, Any], Lineage]:
    """A lineage of the labels ``choose`` keeps of the earlier ones; a withdrawn one makes it
    incomplete (``closed``), is skipped (``skip``) or read (``read``), and one that cannot be read
    makes it incomplete (``closed``) or is skipped (``skip``)."""

    def _lineage(self: service.Catalog, release: Any) -> Lineage:
        earlier = [x for x in self.store.labels(release.dataset) if x.label < release.label]
        if withdrawn == "closed" and any(label.withdrawn for label in earlier):
            return Lineage(None)
        if withdrawn == "presence" and any(
            label.withdrawn and not self.store.blobs.exists(hex_of(label.manifest))
            for label in earlier
        ):
            return Lineage(None)
        states: list[Touched] = []
        for label in choose(self, release, earlier):
            if label.withdrawn and withdrawn == "skip":
                continue
            try:
                states.append(touches(self.store.descriptors(label.manifest)))
            except MissingBlobError:
                if errors in ("skip", "missing"):
                    continue
                return Lineage(None)
            except CorruptBlobError:
                if errors in ("skip", "corrupt"):
                    continue
                return Lineage(None)
        return Lineage(states)

    return _lineage


def _same_blob(self: service.Catalog, release: Any, earlier: list[Any]) -> list[Any]:
    served = self.store.manifest(release.manifest).report
    return [x for x in earlier if self.store.manifest(x.manifest).report == served]


LINEAGES: dict[str, Callable[[service.Catalog, Any], Lineage]] = {
    "served_only": lambda self, release: SERVED_ONLY,
    "skip_import": _variant(lambda c, r, e: e[1:]),
    "first_only": _variant(lambda c, r, e: e[:1]),
    "prev_only": _variant(lambda c, r, e: e[-1:]),
    "prev_skipped": _variant(lambda c, r, e: [x for x in e if x.label != r.label - 1]),
    "same_blob": _variant(_same_blob),
    "corrupt_skipped": _variant(errors="corrupt"),
    "missing_skipped": _variant(errors="missing"),
    "withdrawn_skipped": _variant(withdrawn="skip"),
    "withdrawn_read": _variant(withdrawn="read"),
    "by_presence": _variant(withdrawn="presence"),
    "cap_2": _variant(lambda c, r, e: e[-2:]),
    "cap_3": _variant(lambda c, r, e: e[-3:]),
}


@contextmanager
def mutant(monkeypatch: pytest.MonkeyPatch, name: str | None) -> Iterator[None]:
    """The served code with one mutant in place (module docstring): one of ``LINEAGES``,
    ``release_ignored`` (no lineage for a request with ``release=``), or ``pin_withdrawn`` (the
    earlier labels, the withdrawn ones too, pinned while the label table is judged)."""
    forget_touches = TOUCHES.clear
    with monkeypatch.context() as patched:
        if name in LINEAGES:
            patched.setattr(service.Catalog, "_lineage", LINEAGES[name])
        elif name == "release_ignored":
            real = service.Catalog.curation_queue

            def _queue(self: service.Catalog, request: Any, **given: Any) -> Any:
                if request.release is None:
                    return real(self, request, **given)
                with pytest.MonkeyPatch.context() as inner:
                    inner.setattr(service.Catalog, "_lineage", LINEAGES["served_only"])
                    return real(self, request, **given)

            patched.setattr(service.Catalog, "curation_queue", _queue)
        elif name == "pin_withdrawn":
            real_lineage = service.Catalog._lineage  # pyright: ignore[reportPrivateUsage]

            def _pinned(self: service.Catalog, release: Any) -> Lineage:
                with self.store.pin() as pin:
                    for label in self.store.labels(release.dataset):
                        if label.label < release.label:
                            pin.add(hex_of(label.manifest))
                    return real_lineage(self, release)

            patched.setattr(service.Catalog, "_lineage", _pinned)
        else:
            assert name is None, name
        forget_touches()
        try:
            yield
        finally:
            forget_touches()


NAMED = ("withdrawn_read", "by_presence", "cap_2", "cap_3")
"""The mutants the named worlds and the oracle kill, not the grid."""
MUTANTS = (*[name for name in LINEAGES if name not in NAMED], "release_ignored")
"""The mutants the brute force must kill (the named worlds kill the rest)."""


# --- The brute force --------------------------------------------------------------------------


def full_grid() -> list[History]:
    """The ``histories`` job's grid, from each table: every undamaged history of up to three
    publishes (the import and up to two of ``STEPS``); every one of four whose steps are one
    re-import and two of ``P`` and ``L``, at each position; and each of ``DAMAGES`` on each of
    the first two labels of the histories of three whose steps are ``P L``, ``R P``, ``P R`` and
    ``PA L`` (the writer damaged, and a label after it). Pruned: a history whose import names
    ``books2`` and that holds no re-import, since no publish of it ever names ``books`` while
    the gate writes, so its two worlds hold the same notes and can never split (32 of 132)."""
    return [h for h in _unpruned() if h[0] == "books" or "R" in h[1]]


def _unpruned() -> list[History]:
    found: list[History] = []
    for first in ("books", "books2"):
        for length in (1, 2):
            for steps in itertools.product(STEPS, repeat=length):
                found.append((first, steps, None))
        for position in range(3):
            for others in itertools.product(("P", "L"), repeat=2):
                steps = (*others[:position], "R", *others[position:])
                found.append((first, steps, None))
        for steps in (("P", "L"), ("R", "P"), ("P", "R"), ("PA", "L")):
            for label, how in itertools.product((1, 2), DAMAGES):
                found.append((first, steps, (label, how)))
    return found


CORE: list[History] = [
    ("books", ("P", "L"), None),
    ("books", ("PA",), None),
    ("books", ("A", "P"), None),
    ("books2", ("R", "P"), None),
    ("books2", ("R", "P", "L"), None),
    ("books2", ("R", "L", "P"), None),
    ("books", ("P", "L"), (1, "W")),
    ("books", ("P", "L"), (1, "X")),
    ("books", ("P", "L"), (1, "C")),
    ("books2", ("R", "P"), (2, "C")),
    ("books2", ("R", "P"), (2, "X")),
    ("books", ("P", "R"), (2, "W")),
]
"""The core suite's grid: a writer at each position (the import, a re-import second and third),
the label just before the served one decisive, a new report blob (``PA``, ``A``), and each damage
of the writer's label and of a later one."""


def check_histories(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    histories: Sequence[History],
    ks: Sequence[int],
    mutants: Sequence[str] = (),
    prefix: str = "lh",
) -> dict[str, int]:
    """The brute force (module docstring) over ``histories``: no split under each of ``ks``;
    how many labels *k* None and each of ``mutants`` (at *k* 2) tell apart."""
    told = dict.fromkeys(["histories", "refused", "labels", "k None", *mutants], 0)
    for index, history in enumerate(histories):
        with fresh(world, f"{prefix}{index:04d}") as each:
            check_history(each, monkeypatch, history, f"{prefix}{index:04d}", ks, mutants, told)
    return told


@contextmanager
def fresh(world: World, name: str) -> Iterator[World]:
    """A store of its own for one history, so that the catalogue's search and page, which read
    every dataset, cost the same for each."""
    root = world.root / name
    (root / "imports").mkdir(parents=True)
    found = World(root, Store(root / "data", clock=ticking_clock()))
    try:
        yield found
    finally:
        forget(found)
        found.store.close()


def check_history(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    history: History,
    prefix: str,
    ks: Sequence[int],
    mutants: Sequence[str],
    told: dict[str, int],
) -> None:
    first, steps, damaged = history
    members = publish(world, prefix, first, steps)
    if members is None:
        told["refused"] += 1
        return
    told["histories"] += 1
    restore = damage(world, members, *damaged) if damaged is not None else lambda: None
    labels = servable(world, members[0])
    assert labels == servable(world, members[1])
    forget(world)
    latest = labels[-1] if labels else None
    told["labels"] += len(labels)
    for label in labels:
        for release in (label, None) if label == latest else (label,):
            for k in ks:
                served = {m: surfaces(world.store, rl.REGISTRY, m, k, release) for m in members}
                assert split([members], served) == {}, (first, steps, damaged, label, k)
        told["k None"] += len({queue(world, m, None, label) for m in members}) > 1
        for name in mutants:
            with mutant(monkeypatch, name):
                told[name] += len({queue(world, m, 2, label) for m in members}) > 1
    restore()


def test_the_lineage_over_the_core_histories(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """The brute force over ``CORE`` at *k* 2 and 5; *k* None and every mutant of ``MUTANTS``
    tell some label apart."""
    told = check_histories(world, monkeypatch, CORE, (2, 5), MUTANTS)
    assert told.pop("refused") == 0, told
    assert told["histories"] == len(CORE), told
    assert all(told.values()), told


def test_the_full_grid_holds_the_core_grid() -> None:
    grid = full_grid()
    assert len(_unpruned()) == 2 * (5 + 25 + 12 + 4 * 6)
    assert len(grid) == len(set(grid)) == len(_unpruned()) - 32
    assert all(damaged is None or damaged[0] <= len(steps) for _, steps, damaged in grid)
    assert set(CORE) <= set(grid)


# --- Named worlds -----------------------------------------------------------------------------


def _unflagged_gap(world: World, dataset: str) -> None:
    """A gap the books decide, on a coverage that touches no withheld table (the plans are
    flagged), then two edits that name no table: labels 1 to 3."""
    given = rl.Repoint(point={"parents": "books"}, flags=["plans"], rows={"books": "gap"})
    world.publish(dataset, given.write(), registry=rl.REGISTRY, pack="repointledger")
    world.curate(dataset, later(0))
    world.curate(dataset, later(1))


def _gaps(
    world: World, dataset: str, k: int | None, release: int | None = None
) -> list[str | None]:
    """The gap notes' subjects the public queue serves; and ``SUPPRESSED`` wherever a table of the
    served label is withheld, whether the lineage is complete or not."""
    from aibi.core.catalog.service import Catalog
    from aibi.core.schema.catalog import QueueRequest

    catalog = Catalog(world.store, floor=k, registry=rl.REGISTRY)
    pinned: dict[str, Any] = {} if release is None else {"release": release}
    answer = catalog.curation_queue(QueueRequest.model_validate({"dataset": dataset, **pinned}))
    served = world.store.resolve(dataset, release).manifest
    flagged = bool(withheld_tables(world.store.descriptors(served), under_k=k is not None))
    suppressed = "SUPPRESSED" in {str(caveat.code) for caveat in answer.caveats}
    assert suppressed or not flagged, "a table is withheld: SUPPRESSED, lineage or none"
    return [note.subject for note in answer.queue.notes if note.kind == "gap"]


@pytest.mark.parametrize("name", [None, "withdrawn_read", "withdrawn_skipped", "by_presence"])
def test_a_withdrawal_drops_the_gap_for_good(
    world: World, monkeypatch: pytest.MonkeyPatch, name: str | None
) -> None:
    """P2: the gap is served under *k* 2 until label 2 is withdrawn, and then left out, whether
    the process still caches label 2 (its descriptors and its touches), a pin keeps its blobs, or
    neither; each named mutant serves it in one of those."""
    dataset = "lhp2"
    _unflagged_gap(world, dataset)
    second = world.store.resolve(dataset, 2).manifest
    seen: list[list[str | None]] = []
    with mutant(monkeypatch, name):
        assert _gaps(world, dataset, 2) == [COVERAGE]
        assert name is not None or TOUCHES.get(second) is not None
        held = world.store.pin()
        held.manifest(second)
        world.store.descriptors(second)
        world.store.withdraw(dataset, 2, ADA)
        world.store.descriptors(second)
        seen.append(_gaps(world, dataset, 2))
        TOUCHES.clear()
        seen.append(_gaps(world, dataset, 2))
        held.release()
        forget(world)
        seen.append(_gaps(world, dataset, 2))
    if name is None:
        assert seen == [[], [], []]
        assert _gaps(world, dataset, None) == [COVERAGE]
    else:
        assert [COVERAGE] in seen, seen


def test_no_public_call_reads_a_withdrawn_label(world: World) -> None:
    """With label 2 withdrawn and its blobs kept by a pin, a public queue call reads neither its
    manifest nor its descriptors and caches nothing of it."""
    dataset = "lhread"
    _unflagged_gap(world, dataset)
    second = world.store.resolve(dataset, 2).manifest
    with world.store.pin() as held:
        held.manifest(second)
        world.store.withdraw(dataset, 2, ADA)
        forget(world)
        asked: list[str] = []
        store = world.store
        real = (store.manifest, store.descriptors, store.blobs.read)

        def manifest(found: str) -> Any:
            asked.append(found)
            return real[0](found)

        def descriptors(found: str) -> Any:
            asked.append(found)
            return real[1](found)

        def read(digest: str, **given: Any) -> bytes:
            asked.append(digest)
            return real[2](digest, **given)

        with pytest.MonkeyPatch.context() as spied:
            spied.setattr(store, "manifest", manifest)
            spied.setattr(store, "descriptors", descriptors)
            spied.setattr(store.blobs, "read", read)
            assert _gaps(world, dataset, 2) == []
        assert second not in asked
        assert hex_of(second) not in asked
        assert TOUCHES.get(second) is None


def test_a_warm_call_reads_no_earlier_label(world: World) -> None:
    """A second public queue call reads no earlier label's descriptors: their touches are kept
    by manifest (``notes.TOUCHES``)."""
    dataset = "lhwarm"
    _unflagged_gap(world, dataset)
    forget(world)
    earlier = [
        world.store.manifest(label.manifest).descriptors
        for label in world.store.labels(dataset)[:2]
    ]
    assert _gaps(world, dataset, 2) == [COVERAGE]
    read: list[str] = []
    real = world.store.blobs.read

    def spy(digest: str, **given: Any) -> bytes:
        read.append(digest)
        return real(digest, **given)

    with pytest.MonkeyPatch.context() as spied:
        spied.setattr(world.store.blobs, "read", spy)
        assert _gaps(world, dataset, 2) == [COVERAGE]
    assert not set(earlier) & set(read), read


@pytest.mark.parametrize("name", [None, "pin_withdrawn"])
def test_a_public_queue_call_does_not_hold_a_redaction(
    world: World, monkeypatch: pytest.MonkeyPatch, name: str | None
) -> None:
    """P3: a redaction of label 1's terms, requested while a public queue call runs (from within
    the call: at each pin it adds and at each note it judges), is held by no pin of the call and
    runs at once; ``pin_withdrawn`` holds it."""
    dataset = "lhp3"
    _unflagged_gap(world, dataset)
    first = world.store.resolve(dataset, 1).manifest
    world.store.withdraw(dataset, 1, ADA)
    store = world.store
    held: list[bool] = []
    requested: list[int] = []

    def check() -> None:
        held.append(store._holds(first, store.referenced()))  # pyright: ignore[reportPrivateUsage]
        if not requested:
            with store.db.transaction() as db:
                requested.append(store.request_redaction(db, dataset, Terms(["a5"]), [first]))
            store.run_pending_redactions()

    from aibi.core.store.store import Pin

    real_add = Pin.add
    real_omits = service.omits

    def add(self: Pin, digest: str) -> None:
        real_add(self, digest)
        check()

    def omits(*given: Any, **named: Any) -> bool:
        check()
        return real_omits(*given, **named)

    with mutant(monkeypatch, name):
        monkeypatch.setattr(Pin, "add", add)
        monkeypatch.setattr(service, "omits", omits)
        _gaps(world, dataset, 2)
        monkeypatch.undo()
    if name is None:
        assert requested
        assert held
        assert not any(held), held
        assert store.pending_redactions(dataset) == {}
    else:
        assert any(held), held


def test_p6_a_repoint_and_a_declaration_in_one_change(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P6: the import writes the gap the books decide; one change repoints the coverage to
    ``books2`` and declares an assumption, so its report is a new blob (``build._followed``): a
    lineage of the labels whose report is the served one's would serve the gap, which the label
    table's lineage does not."""
    members = publish(world, "lhp6", "books", ["PA"])
    assert members is not None
    reports = [
        world.store.manifest(label.manifest).report for label in world.store.labels(members[1])
    ]
    assert len(reports) == 2
    assert reports[0] != reports[1]
    operator = [
        {
            note.subject
            for note in proposals.curation_queue(world.store, m).notes
            if note.kind == "gap"
        }
        for m in members
    ]
    assert operator == [set(), {COVERAGE}]
    for k in (2, 3, 4, 5):
        served = {m: surfaces(world.store, rl.REGISTRY, m, k, 2) for m in members}
        assert split([members], served) == {}, k
    with mutant(monkeypatch, "same_blob"):
        assert len({queue(world, m, 2, 2) for m in members}) == 2


def test_p7_the_writer_just_before_the_served_label(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P7: imported naming ``books2``; a re-import names ``books`` and writes the gap; the
    operator points the coverage back to ``books2``. Label 3, the latest, queried with
    ``release=3`` and without, serves both worlds alike under *k* 2 to 5; ``prev_skipped`` and
    ``release_ignored`` (with ``release=3``) split it."""
    members = publish(world, "lhp7", "books2", ["R", "P"])
    assert members is not None
    for k in (2, 3, 4, 5):
        for release in (3, None):
            served = {m: surfaces(world.store, rl.REGISTRY, m, k, release) for m in members}
            assert split([members], served) == {}, (k, release)
    for name in ("prev_skipped", "release_ignored"):
        with mutant(monkeypatch, name):
            assert len({queue(world, m, 2, 3) for m in members}) == 2, name
    with mutant(monkeypatch, "release_ignored"):
        assert len({queue(world, m, 2, None) for m in members}) == 1


# --- The selection, whatever the history's length ---------------------------------------------

LONG = ("P", "A", "L", "R", "PA", "L", "P", "A", "L")
"""Ten labels: repoints both ways, declarations, edits naming no table and a re-import."""


def lineage_of(world: World, dataset: str, label: int) -> Lineage:
    catalog = service.Catalog(world.store, floor=2, registry=rl.REGISTRY)
    return catalog._lineage(catalog._release(dataset, label))  # pyright: ignore[reportPrivateUsage]


def oracle(world: World, dataset: str, label: int) -> list[dict[str, frozenset[str]]]:
    """What the lineage of ``label`` must hold: the touches of every earlier label, in order."""
    return [
        dict(touches(world.store.descriptors(each.manifest)))
        for each in world.store.labels(dataset)
        if each.label < label
    ]


def states(lineage: Lineage) -> list[dict[str, frozenset[str]]]:
    return [dict(state) for state in lineage._states]  # pyright: ignore[reportPrivateUsage]


def test_the_lineage_is_every_earlier_label_in_order(world: World) -> None:
    """The oracle (module docstring): every label of a ten-label history given as ``release=``,
    each cold, then all warm; then label 5 withdrawn, warm and then cold: the labels before it
    complete and as before, every label after it incomplete."""
    members = publish(world, "lhor", "books", LONG)
    assert members is not None
    dataset = members[1]
    labels = [each.label for each in world.store.labels(dataset)]
    assert labels == list(range(1, 11))
    expected = {label: oracle(world, dataset, label) for label in labels}
    assert len({repr(sorted(state.items())) for state in expected[10]}) == 2
    for cold in (True, False):
        for label in labels:
            if cold:
                forget(world)
            found = lineage_of(world, dataset, label)
            assert found.complete, (cold, label)
            assert states(found) == expected[label], (cold, label)
    world.store.withdraw(dataset, 5, ADA)
    for cold in (False, True):
        for label in labels:
            if label == 5:
                continue
            if cold:
                forget(world)
            found = lineage_of(world, dataset, label)
            if label < 5:
                assert found.complete, (cold, label)
                assert states(found) == expected[label], (cold, label)
            else:
                assert not found.complete, (cold, label)


def test_no_call_reads_or_pins_a_withdrawn_label_of_a_long_history(world: World) -> None:
    """With label 5 of ten withdrawn, no lineage, warm or cold, for any label's request, reads its
    manifest, reads its descriptors' blob (unless another label's manifest holds it too), or pins
    either: the withdrawal is judged from the label table over every earlier label."""
    members = publish(world, "lhnr", "books", LONG)
    assert members is not None
    dataset = members[1]
    labels = world.store.labels(dataset)
    fifth = labels[4]
    others = {
        blob
        for each in labels
        if each.label != 5
        for blob in (hex_of(each.manifest), world.store.manifest(each.manifest).descriptors)
    }
    forbidden = {hex_of(fifth.manifest), world.store.manifest(fifth.manifest).descriptors} - others
    assert hex_of(fifth.manifest) in forbidden
    world.store.withdraw(dataset, 5, ADA)
    asked: list[str] = []
    store = world.store
    real = (store.manifest, store.descriptors, store.blobs.read, Pin.add)

    def manifest(found: str) -> Any:
        asked.append(found)
        return real[0](found)

    def descriptors(found: str) -> Any:
        asked.append(found)
        return real[1](found)

    def read(digest: str, **given: Any) -> bytes:
        asked.append(digest)
        return real[2](digest, **given)

    def add(self: Pin, digest: str) -> None:
        asked.append(digest)
        real[3](self, digest)

    with pytest.MonkeyPatch.context() as spied:
        spied.setattr(store, "manifest", manifest)
        spied.setattr(store, "descriptors", descriptors)
        spied.setattr(store.blobs, "read", read)
        spied.setattr(Pin, "add", add)
        for cold in (False, True):
            for each in labels:
                if each.label == 5:
                    continue
                if cold:
                    forget(world)
                assert lineage_of(world, dataset, each.label).complete == (each.label < 5)
    assert asked, "the spy saw no read"
    assert fifth.manifest not in asked
    assert not forbidden & set(asked)
    assert TOUCHES.get(fifth.manifest) is None


@pytest.mark.parametrize("name", [None, "cap_2", "cap_3"])
def test_kappa_the_writer_four_labels_back(
    world: World, monkeypatch: pytest.MonkeyPatch, name: str | None
) -> None:
    """κ: the import names the flagged ``books`` and writes the gap; the operator points the
    coverage to ``books2``; three edits name no table. Label 5, with ``release=5`` and without,
    serves both worlds alike under *k* 2 to 5 and *k* None tells them apart; ``cap_2`` and
    ``cap_3`` split its queue at every *k*."""
    members = publish(world, "lhkap", "books", ["P", "L", "L", "L"])
    assert members is not None
    if name is None:
        for k in (2, 3, 4, 5):
            for release in (5, None):
                served = {m: surfaces(world.store, rl.REGISTRY, m, k, release) for m in members}
                assert split([members], served) == {}, (k, release)
        assert len({queue(world, m, None, 5) for m in members}) == 2
        return
    with mutant(monkeypatch, name):
        for k in (2, 3, 4, 5):
            assert len({queue(world, m, k, 5) for m in members}) == 2, k
            assert len({queue(world, m, k, None) for m in members}) == 2, k


# --- Each label's own flag --------------------------------------------------------------------


def test_each_label_is_judged_by_its_own_flag(world: World) -> None:
    """The flag set between labels: ``books2``, unflagged at the import that writes its gap, is
    flagged at label 2, and the coverage repointed to ``books`` at label 3. Under *k* 2 to 5
    label 1 serves the gap (``books2`` is any table there) and labels 2 to 4 serve both worlds
    alike. The flag cleared: ``books`` flagged at the import that writes its gap, cleared at
    label 2; label 1 serves both worlds alike, and label 3 serves the gap."""
    set_members: list[str] = []
    cleared: list[str] = []
    for variant in ("ok", "gap"):
        dataset = f"lhset{variant}"
        given = rl.Repoint(
            point={"parents": "books2"}, flags=["books"], rows={"books2": variant}, name="lhset"
        )
        world.publish(dataset, given.write(), registry=rl.REGISTRY, pack="repointledger")
        world.curate(dataset, flag_edit("books2", True))
        world.curate(dataset, _repoint(world, dataset))
        world.curate(dataset, later(9))
        set_members.append(dataset)
        dataset = f"lhclr{variant}"
        given = rl.Repoint(
            point={"parents": "books"}, flags=["books"], rows={"books": variant}, name="lhclr"
        )
        world.publish(dataset, given.write(), registry=rl.REGISTRY, pack="repointledger")
        world.curate(dataset, flag_edit("books", False))
        world.curate(dataset, later(1))
        cleared.append(dataset)
    for k in (2, 3, 4, 5):
        assert [_gaps(world, m, k, 1) for m in set_members] == [[], [COVERAGE]], k
        for label in (2, 3, 4):
            served = {m: surfaces(world.store, rl.REGISTRY, m, k, label) for m in set_members}
            assert split([set_members], served) == {}, (k, label)
        served = {m: surfaces(world.store, rl.REGISTRY, m, k, 1) for m in cleared}
        assert split([cleared], served) == {}, k
        assert [_gaps(world, m, k, 3) for m in cleared] == [[], [COVERAGE]], k


# --- Failing closed, and computing nothing where nothing is withheld ---------------------------


@pytest.mark.parametrize("kind", ["validation", "manifest", "directory", "missing", "corrupt"])
def test_an_unreadable_earlier_label_fails_closed(
    world: World, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    """An earlier label that cannot be read makes the lineage incomplete in every way it can fail
    (the store's own reads catch the same): its descriptors refused by today's models (a
    ``ValidationError``), its manifest refused (a ``ValueError`` of ``Manifest.from_bytes``,
    a form other than the canonical one), its descriptors' blob a directory (an ``OSError``), or
    missing or corrupt. The gap is left out, and nothing escapes the public call; with the label
    readable again it is served."""
    dataset = f"lhunread{kind}"
    _unflagged_gap(world, dataset)
    first, *_, served = world.store.labels(dataset)
    blob = world.store.manifest(first.manifest).descriptors
    assert blob != world.store.manifest(served.manifest).descriptors
    forget(world)
    undo: list[Callable[[], None]] = []
    refusals: list[str] = []  # the manifest refused, once: the store's own sweep reads it again
    with monkeypatch.context() as patched:
        if kind == "validation":
            try:
                TypeAdapter(int).validate_python("not a number")
            except ValidationError as error:
                refused = error
            else:
                raise AssertionError("the adapter accepted a string")

            def read(data: bytes) -> Any:
                raise refused

            patched.setattr(service, "read_descriptors", read)
        elif kind == "manifest":
            real = Manifest.from_bytes.__func__  # pyright: ignore[reportFunctionMemberAccess]
            lineage = service.Catalog._lineage  # pyright: ignore[reportPrivateUsage]
            inside: list[bool] = []

            def from_bytes(cls: Any, data: bytes) -> Manifest:
                found = real(cls, data)
                if inside and not refusals and found.hash != served.manifest:
                    refusals.append(found.hash)
                    raise ValueError("a manifest is stored in RFC 8785 form")
                return found

            def within(self: service.Catalog, release: Any) -> Lineage:
                forget(world)  # the sweep before it has read every manifest into the store's map
                inside.append(True)
                try:
                    return lineage(self, release)
                finally:
                    inside.pop()

            patched.setattr(Manifest, "from_bytes", classmethod(from_bytes))
            patched.setattr(service.Catalog, "_lineage", within)
        elif kind == "directory":
            path = world.store.blobs.path(blob)
            data = path.read_bytes()
            mode = path.stat().st_mode
            path.unlink()
            path.mkdir()

            def unblock() -> None:
                path.rmdir()
                path.write_bytes(data)
                path.chmod(mode)

            undo.append(unblock)
        else:
            undo.append(damage(world, [dataset], 1, "X" if kind == "missing" else "C"))
        try:
            assert _gaps(world, dataset, 2) == []
            assert bool(refusals) == (kind == "manifest"), refusals
        finally:
            for restore in undo:
                restore()
    forget(world)
    assert _gaps(world, dataset, 2) == [COVERAGE]


def test_no_lineage_is_computed_where_no_table_is_withheld(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no flagged table under *k* 2, and with a flagged one at *k* None, the public queue
    never computes the lineage; with a flagged one under *k* 2 it does, once."""
    called: list[str] = []
    real = service.Catalog._lineage  # pyright: ignore[reportPrivateUsage]

    def spy(self: service.Catalog, release: Any) -> Lineage:
        called.append(release.dataset)
        return real(self, release)

    monkeypatch.setattr(service.Catalog, "_lineage", spy)
    for flags, k in (((), 2), (("books",), None), (("books",), 2)):
        dataset = f"lhcalled{len(flags)}{str(k).lower()}"
        given = rl.Repoint(point={"parents": "books"}, flags=list(flags), rows={"books": "gap"})
        world.publish(dataset, given.write(), registry=rl.REGISTRY, pack="repointledger")
        world.curate(dataset, later(0))
        queue(world, dataset, k, None)
    assert called == ["lhcalled12"]


def test_the_touches_cache_takes_its_lock() -> None:
    """``Touches`` reads and writes its map under its lock: while the lock is held, another
    thread's ``put`` and ``get`` wait (a no-op lock lets them through)."""
    cache = notes_module.Touches(bound=2)
    done = threading.Event()

    def work() -> None:
        cache.put("m", touches(()))
        cache.get("m")
        done.set()

    with cache._lock:  # pyright: ignore[reportPrivateUsage]
        worker = threading.Thread(target=work)
        worker.start()
        assert not done.wait(0.3)
    assert done.wait(10)
    worker.join()
