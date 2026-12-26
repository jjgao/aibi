"""The public curation queue serves no note a withheld table's rows decide, and numbers what it
serves by rank (SPEC D453, D451, D272, D277).

- ``NOTE_READS`` is total over ``NoteKind`` (a kind added to the core fails here until it is
  classed), and ``omits`` follows its table for every kind, every subject form and every set of
  withheld tables, an unresolvable subject included; with no table withheld (*k* None) it omits
  nothing.
- **The class test.** Over a ledger whose flagged invoices are the only rows that vary
  (``tests.core.notes_ledger``: an off-coverage invoice, a channel the plan does not list, an
  amount that does not parse, a negative time of an endpoint, and a pack's note whose existence
  the rows decide), every whole surface (``tests.core.surfaces``) under *k* serves every world
  alike; the control (no flag), *k* None, each kind's filter switched off and the hole (original
  report positions kept) split the queue, so the test can see a leak. The core suite runs a
  small grid; the ``domain`` job the full one (``tests/core/domain/test_withheld_notes.py``).
- Named worlds, each the literal of a mutant it kills: ``dropped`` (a proposed key the flagged
  rows break at a re-import), ``flagcov`` (a flagged coverage table: ``cov:`` touches its
  coverage tables, not its child alone), ``unres`` (an operator removes a coverage after the
  import that wrote its gap: an unresolvable subject is omitted), ``np_multi`` (a flagged
  parent's rows decide which of the core importer's ``not_proposed`` notes exist: omitted by
  kind, not by message), and the hole.
- The operator's queue is the report as written, and an AST guard: the public path passes
  ``omit``, and ``curation_queue`` numbers no note but those it leaves.
"""

import ast
import itertools
import json
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any, get_args

import pytest
from tests.core import notes_ledger as nl
from tests.core.catalog.journal import flag_edit
from tests.core.catalog.world import ADA, World
from tests.core.surfaces import split, surfaces

import aibi
from aibi.core.catalog import notes, service
from aibi.core.catalog.notes import NOTE_READS, SERVED_ONLY, Lineage, omits, touched
from aibi.core.importers.run import reimport_dataset
from aibi.core.schema.descriptors import Descriptor, EndpointDescriptor
from aibi.core.schema.limits import ImportLimits
from aibi.core.schema.pack_api import ImportOptions, NoteKind, PackRegistry
from aibi.core.store import proposals
from aibi.core.store.build import read_report

SRC = Path(aibi.__file__).parent
CORE = PackRegistry([], core_version=aibi.__version__)


# --- The rule ---------------------------------------------------------------------------------


def test_the_note_reads_are_total_over_the_kinds() -> None:
    assert set(get_args(NoteKind)) == set(NOTE_READS)
    assert set(NOTE_READS.values()) == {"any", "subject", "none"}


def _descriptors() -> list[Descriptor]:
    """The notes ledger's descriptors: tables, columns, a relationship, a grouped coverage, an
    endpoint."""
    from tests.core.notes_ledger import NotesLedgerImporter

    class _Reader:
        def files(self, source: object) -> list[Any]:
            class _Entry:
                name = "ledger.json"
                path = "ledger.json"

            return [_Entry()]

        def read(self, path: object, limit: int) -> bytes:
            return nl.Ledger([nl.invoice(1)]).write()["ledger.json"]

    class _Options:
        reader = _Reader()
        limits = ImportLimits()
        at = "2026-01-01T00:00:00.000000Z"

    result = NotesLedgerImporter().import_source(None, _Options())  # type: ignore[arg-type]
    return list(result.descriptors)


SUBJECTS: dict[str, frozenset[str] | None] = {
    "invoices": frozenset({"invoices"}),
    "invoices.amount": frozenset({"invoices"}),
    "accounts.tier": frozenset({"accounts"}),
    "rel:invoices.account_id": frozenset({"invoices", "accounts"}),
    "cov:invoices.account_id": frozenset({"invoices", "accounts", "audits", "plans"}),
    "ep:settle": frozenset({"invoices"}),
    "dataset": None,
    "ghost.column": None,
    "ghost": None,
    "cov:ghost.id": None,
    "rel:ghost.id": None,
    "ep:ghost": None,
}
"""What each subject form touches in the notes ledger, written out (the oracle): ``rel:`` its
child and its parent, ``cov:`` those and the coverage's tables, ``ep:`` the endpoint's table, a
table or a column its table; a subject that names no table-bearing descriptor, none."""


def test_a_subject_touches_the_tables_its_form_reads() -> None:
    descriptors = _descriptors()
    for subject, expected in SUBJECTS.items():
        assert touched(subject, descriptors) == expected, subject
    assert touched(None, descriptors) is None
    without = [d for d in descriptors if d.id != "rel:invoices.account_id"]
    assert touched("cov:invoices.account_id", without) is None
    orphans = [d for d in descriptors if d.id != "invoices"]
    assert touched("invoices.amount", orphans) is None
    tableless = [
        d.model_copy(update={"fields": d.fields.model_copy(update={"table": None})})
        if isinstance(d, EndpointDescriptor)
        else d
        for d in descriptors
    ]
    assert touched("ep:settle", tableless) is None


WITHHELD = [
    frozenset[str](),
    frozenset({"invoices"}),
    frozenset({"accounts"}),
    frozenset({"plans"}),
    frozenset({"tier_free"}),
]


def test_omits_follows_its_table_for_every_kind_subject_and_withheld_set() -> None:
    """Every kind, every subject (``None`` included) and every withheld set, against an oracle
    written from the rule: nothing while none is withheld; ``any`` always; ``subject`` when its
    tables meet the withheld set or it touches none; ``none`` never."""
    descriptors = _descriptors()
    for kind, subject, withheld in itertools.product(
        get_args(NoteKind), [*SUBJECTS, None], WITHHELD
    ):
        note: dict[str, Any] = {"kind": kind, "message": [{"text": "x"}], "count": 3}
        if subject is not None:
            note["subject"] = subject
        tables = None if subject is None else SUBJECTS[subject]
        expected = bool(withheld) and (
            kind in {"not_proposed", "dropped"}
            or (kind in {"gap", "unparsed"} and (tables is None or bool(tables & withheld)))
        )
        assert omits(note, descriptors, withheld) is expected, (kind, subject, withheld)
    assert omits({"kind": "new_kind"}, descriptors, frozenset({"x"})) is True
    assert omits({"kind": "new_kind"}, descriptors, frozenset()) is False
    resolvable = {"kind": "new_kind", "subject": "accounts.tier"}
    assert omits(resolvable, descriptors, frozenset({"invoices"})) is True


def test_the_lineage_reaches_repointable_subjects_alone() -> None:
    """An earlier label's touches widen a ``rel:``, ``cov:`` or ``ep:`` subject alone (a table or
    a column subject names its table in its id, which no edit repoints), and an incomplete
    lineage leaves out every note on such a subject under *k* while a table or column subject
    (an ``unparsed`` note's) is judged by the served release alone; an unresolvable subject is
    left out either way."""
    descriptors = _descriptors()
    earlier = {
        "cov:invoices.account_id": frozenset({"books"}),
        "invoices.amount": frozenset({"books"}),
        "invoices": frozenset({"books"}),
    }
    widened = Lineage([earlier])
    books = frozenset({"books"})
    for kind in ("gap", "unparsed"):
        for subject, expected in (
            ("cov:invoices.account_id", True),
            ("invoices.amount", False),
            ("invoices", False),
            ("accounts.tier", False),
        ):
            note = {"kind": kind, "subject": subject}
            assert omits(note, descriptors, books, widened) is expected, (kind, subject)
    incomplete = Lineage(None)
    assert not incomplete.complete
    assert SERVED_ONLY.complete
    plans = frozenset({"plans_free"})
    for kind in ("gap", "unparsed"):
        for subject in ("rel:invoices.account_id", "cov:invoices.account_id", "ep:settle"):
            assert omits({"kind": kind, "subject": subject}, descriptors, plans, incomplete)
            assert not omits({"kind": kind, "subject": subject}, descriptors, plans)
        for subject in ("invoices.amount", "invoices", "accounts.tier"):
            assert not omits({"kind": kind, "subject": subject}, descriptors, plans, incomplete)
        for subject in ("ghost.column", "cov:ghost.id", "dataset"):
            assert omits({"kind": kind, "subject": subject}, descriptors, plans, incomplete)
    for kind in ("assumed", "renamed", "reshaped", "reimported", "skipped_source"):
        note = {"kind": kind, "subject": "cov:invoices.account_id"}
        assert not omits(note, descriptors, plans, incomplete), kind


def test_the_touches_of_a_label_are_its_repointable_subjects_in_a_bounded_cache() -> None:
    """``touches`` maps each resolvable ``rel:``, ``cov:`` and ``ep:`` id to its tables, and
    nothing else; ``Touches`` keeps at most ``TOUCHES_BOUND`` labels, dropping the least
    recently used."""
    descriptors = _descriptors()
    found = notes.touches(descriptors)
    assert dict(found) == {
        subject: tables
        for subject, tables in SUBJECTS.items()
        if subject.startswith(notes.REPOINTABLE) and tables is not None
    }
    without = [d for d in descriptors if d.id != "rel:invoices.account_id"]
    assert set(notes.touches(without)) == {"ep:settle"}
    assert notes.TOUCHES_BOUND == 1024
    cache = notes.Touches(bound=3)
    for index in range(4):
        cache.put(f"m{index}", {"cov:x": frozenset({str(index)})})
        if index == 2:
            assert cache.get("m0") is not None
    assert len(cache) == 3
    assert cache.get("m1") is None
    assert cache.get("m0") is not None
    assert cache.get("m3") is not None
    cache.clear()
    assert len(cache) == 0
    assert cache.get("m0") is None


# --- Mutants of the rule, for the tests' power ------------------------------------------------


@contextmanager
def mutant(monkeypatch: pytest.MonkeyPatch, name: str | None) -> Iterator[None]:
    """The served code with one mutant in place: ``off:<kind>`` (that kind's filter off),
    ``hole`` (each note keeps its report position), ``cov_child`` (``cov:`` touches its child
    alone), ``unres_keep`` (an unresolvable subject is kept, judged by the served label alone:
    the earlier labels, where the coverage still named its tables, would leave it out too),
    ``message`` (round 2's rule: a ``not_proposed`` or ``dropped`` note is left out only when
    its subject or a table its message names is withheld). The earlier labels' cached touches
    (``notes.TOUCHES``) are dropped on entering and on leaving, since a mutant of ``_touched``
    changes them."""
    notes.TOUCHES.clear()
    with monkeypatch.context() as patched:
        if name is None:
            pass
        elif name.startswith("off:"):
            patched.setattr(notes, "NOTE_READS", {**NOTE_READS, name[4:]: "none"})
        elif name == "hole":
            patched.setattr(service, "store_queue", _holed)
        elif name == "cov_child":
            patched.setattr(notes, "_touched", _child_only)
        elif name == "unres_keep":
            patched.setattr(notes, "_touched", _kept_unresolved)
            patched.setattr(service.Catalog, "_lineage", lambda self, release: SERVED_ONLY)
        elif name == "message":
            patched.setattr(service, "omits", _by_message)
        else:
            raise AssertionError(name)
        try:
            yield
        finally:
            notes.TOUCHES.clear()


_TOUCHED = touched
_ONE_STATE = notes._touched  # pyright: ignore[reportPrivateUsage]
_QUEUE = proposals.curation_queue


def _child_only(subject: str, by_id: Mapping[str, Descriptor]) -> frozenset[str] | None:
    found = _ONE_STATE(subject, by_id)
    if found is not None and subject.startswith("cov:"):
        return frozenset({subject[4:].split(".", 1)[0]})
    return found


def _kept_unresolved(subject: str, by_id: Mapping[str, Descriptor]) -> frozenset[str] | None:
    found = _ONE_STATE(subject, by_id)
    return frozenset() if found is None else found


def _by_message(
    note: Mapping[str, Any],
    descriptors: Sequence[Descriptor],
    withheld: frozenset[str],
    lineage: Lineage = SERVED_ONLY,
) -> bool:
    if note.get("kind") in {"not_proposed", "dropped"}:
        named = {segment.get("data") for segment in note.get("message") or [] if "data" in segment}
        tables = _TOUCHED(note.get("subject"), descriptors) or frozenset()
        return bool(withheld & (tables | named))
    return omits(note, descriptors, withheld, lineage)


def _holed(store: Any, dataset: str, **given: Any) -> Any:
    omit = given.pop("omit")
    full = _QUEUE(store, dataset, **given)
    descriptors = store.descriptors(full.release)
    kept = [
        note
        for note in full.notes
        if not omit({"kind": note.kind, "subject": note.subject}, descriptors)
    ]
    return full.model_copy(update={"notes": kept})


# --- The class test ---------------------------------------------------------------------------

Grid = dict[str, list[nl.Invoice]]

FLAVOURS: dict[str, Callable[[int], nl.Invoice]] = {
    "gap": lambda n: nl.invoice(n, account="a5"),
    "scope": lambda n: nl.invoice(n, account="a4", channel="post"),
    "unparsed": lambda n: nl.invoice(n, amount="heavy"),
    "invalid": lambda n: nl.invoice(n, days="-3"),
}
"""An invoice of each row-decided note: an account no plan audits and a channel its plan does
not list (``outside_coverage``), an amount that does not parse (``unparsed``, and the pack's row
note), a negative time (``invalid_endpoint_rows``)."""


def grid(sizes: Sequence[int], bad: Sequence[int]) -> Grid:
    """Worlds of each size: clean, ``j`` invoices of one flavour for each ``j`` of ``bad``, and
    one of every flavour (sizes of four or more)."""
    found: Grid = {}
    for size in sizes:
        clean = [nl.invoice(n) for n in range(1, size + 1)]
        found[f"s{size}clean"] = clean
        for flavour, made in FLAVOURS.items():
            for j in bad:
                if j <= size:
                    found[f"s{size}{flavour}{j}"] = clean[: size - j] + [
                        made(n) for n in range(size - j + 1, size + 1)
                    ]
        if size >= 4:
            found[f"s{size}mixed"] = clean[: size - 4] + [
                made(size - 3 + index) for index, made in enumerate(FLAVOURS.values())
            ]
    return found


def published(world: World, prefix: str, worlds: Grid, **given: Any) -> list[str]:
    names = []
    for index, rows in enumerate(worlds.values()):
        name = f"{prefix}{index:03d}"
        ledger = nl.Ledger(rows, noisy=True, **given)
        world.publish(name, ledger.write(), registry=nl.REGISTRY, pack="notesledger")
        names.append(name)
    return names


def queue_of(world: World, dataset: str, k: int | None) -> str:
    """The public queue's whole answer, masked as ``surfaces`` masks it."""
    return surfaces_queue(world.store, nl.REGISTRY, dataset, k)


def surfaces_queue(store: Any, registry: PackRegistry, dataset: str, k: int | None) -> str:
    from tests.core.surfaces import mask

    from aibi.core.catalog.service import Catalog
    from aibi.core.schema.catalog import QueueRequest

    catalog = Catalog(store, floor=k, registry=registry)
    queue = catalog.curation_queue(QueueRequest.model_validate({"dataset": dataset}))
    return mask(json.dumps(json.loads(queue.model_dump_json()), sort_keys=True), dataset)


MUTANTS = ("off:gap", "off:unparsed", "off:not_proposed", "hole")


def check_grid(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    worlds: Grid,
    ks: Sequence[int],
    mutant_ks: Sequence[int],
) -> None:
    """The class test over ``worlds``: under each of ``ks`` every whole surface serves every
    world alike; the control (no flag) splits a column of the invoices and the queue at the
    first of ``ks``; *k* None splits the queue; under each of ``mutant_ks``, each of
    ``MUTANTS`` splits the queue (the queue alone is served under a mutant, the one surface it
    changes)."""
    flagged = published(world, "n", worlds)
    control = published(world, "c", worlds, flag=False)
    group = [flagged]
    for k in ks:
        served = {name: surfaces(world.store, nl.REGISTRY, name, k) for name in flagged}
        assert split(group, served) == {}, k
        notes_served = json.loads(served[flagged[0]]["curation_queue"])
        assert {"SUPPRESSED"} <= {c["code"] for c in notes_served["caveats"]}, k
        assert {n["kind"] for n in notes_served["queue"]["notes"]} == {
            "assumed",
            "renamed",
            "skipped_source",
        }, k
    k = ks[0]
    controlled = {name: surfaces(world.store, nl.REGISTRY, name, k) for name in control}
    broken = split([control], controlled)
    assert "curation_queue" in broken, broken
    assert any(key.startswith("column invoices.") for key in broken), broken
    unset = {name: {"q": queue_of(world, name, None)} for name in flagged}
    assert "q" in split(group, unset)
    for k in mutant_ks:
        for name in MUTANTS:
            with mutant(monkeypatch, name):
                mutated = {each: {"q": queue_of(world, each, k)} for each in flagged}
            assert "q" in split(group, mutated), (name, k)


SMALL = grid((1, 3, 5), (1, 2))


def test_the_class_small_grid(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """The class test (module docstring) over ``SMALL``, *k* 2 and 5, the mutants at 2; the
    ``domain`` job runs the full grid at *k* 2 to 5."""
    check_grid(world, monkeypatch, SMALL, (2, 5), (2,))


# --- Named worlds -----------------------------------------------------------------------------


def _reimport(world: World, dataset: str, files: Mapping[str, bytes]) -> None:
    source, confinement = world._source(dataset, files)  # pyright: ignore[reportPrivateUsage]
    options = ImportOptions(
        dataset=dataset, reader=confinement, limits=ImportLimits(), at=world.store.now()
    )
    reimport_dataset(world.store, source, options, ADA, registry=nl.REGISTRY, pack="notesledger")


def _notes(
    world: World, dataset: str, k: int | None, registry: PackRegistry = nl.REGISTRY
) -> tuple[list[tuple[str, str | None, str]], list[str]]:
    """The public queue's notes, as (kind, subject, the reference's index and floor), and its
    caveats' codes."""
    from aibi.core.catalog.service import Catalog
    from aibi.core.schema.catalog import QueueRequest

    catalog = Catalog(world.store, floor=k, registry=registry)
    queue = catalog.curation_queue(QueueRequest.model_validate({"dataset": dataset}))
    listed = [
        (note.kind, note.subject, (note.reference or "").partition("/report/")[2])
        for note in queue.queue.notes
    ]
    return listed, sorted(str(caveat.code) for caveat in queue.caveats)


def test_a_dropped_note_is_not_served_under_k(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``dropped``: the pack proposes the invoices' key; a re-import whose flagged rows repeat
    an id drops it (a ``dropped`` note), one whose rows do not keeps it. Under *k* 2 to 5 the two
    serve the same notes (the descriptors differ: the key itself, D451's stated residual of a
    field the rows decide); at *k* None and with ``off:dropped`` the note is served."""
    base = [nl.invoice(n) for n in range(1, 7)]
    worlds = {
        "kept": [*base[:5], nl.invoice(6, amount="7")],
        "broken": [*base[:5], nl.invoice(6, id="i01")],
    }
    for name, rows in worlds.items():
        world.publish(
            name,
            nl.Ledger(base, key_status="proposed").write(),
            registry=nl.REGISTRY,
            pack="notesledger",
        )
        _reimport(world, name, nl.Ledger(rows, key_status="proposed").write())
    operator = proposals.curation_queue(world.store, "broken")
    assert "dropped" in {note.kind for note in operator.notes}
    for k in (2, 3, 4, 5):
        assert _notes(world, "kept", k) == _notes(world, "broken", k), k
        with mutant(monkeypatch, "off:dropped"):
            assert _notes(world, "kept", k) != _notes(world, "broken", k), k
    assert "dropped" in {kind for kind, _, _ in _notes(world, "broken", None)[0]}


TREES = "tree_id,variety\n" + "".join(f"t{i},apple\n" for i in range(1, 7))
HARVESTS = "h_id,tree_id,kg\n" + "".join(f"h{i},t{(i % 6) + 1},{i}\n" for i in range(1, 13))
RELATIONSHIP = {
    "op": "put",
    "descriptor": {
        "kind": "relationship",
        "id": "rel:harvests.tree_id",
        "label": "r",
        "fields": {
            "child_table": "harvests",
            "child_columns": ["tree_id"],
            "parent_table": "trees",
            "parent_columns": ["tree_id"],
            "cardinality": "many-to-one",
        },
    },
}
COVERAGE = {
    "op": "put",
    "descriptor": {
        "kind": "coverage",
        "id": "cov:harvests.tree_id",
        "label": "c",
        "fields": {
            "relationship": "rel:harvests.tree_id",
            "parents": {"table": "books", "parent_columns": {"tree_ref": "tree_id"}},
        },
    },
}
BOOKS_ROLE = {"op": "set", "descriptor": "books", "pointer": "/fields/role", "value": "coverage"}


def _orchard(books: Sequence[str], harvests: str = HARVESTS) -> dict[str, bytes]:
    listed = "tree_ref,note\n" + "".join(f"{tree},x\n" for tree in books)
    return {
        "trees.csv": TREES.encode(),
        "harvests.csv": harvests.encode(),
        "books.csv": listed.encode(),
    }


def _all_split(world: World, first: str, second: str, k: int) -> list[str]:
    a, b = (surfaces(world.store, CORE, name, k) for name in (first, second))
    return sorted(key for key in set(a) | set(b) if a.get(key) != b.get(key))


def test_flagcov_a_flagged_coverage_table_decides_no_note(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``flagcov``: a direct coverage whose table ``books`` is flagged, over an unflagged
    ``harvests``; a re-import's gap note exists iff books' rows leave a tree unlisted (the same
    number of rows either way). Under *k* 2 to 5 no surface splits; with ``cov_child`` (``cov:``
    touching its child alone) the queue does."""
    full = ["t1", "t2", "t3", "t4", "t5", "t6", "t1"]
    listed = {"fcfull": full[::-1], "fcgap": ["t1", "t2", "t3", "t4", "t5", "t1", "t2"]}
    edits = [
        {"op": "remove_descriptor", "descriptor": "rel:books.tree_ref"},
        BOOKS_ROLE,
        RELATIONSHIP,
        COVERAGE,
        flag_edit("books", True),
    ]
    for name, books in listed.items():
        world.publish(name, _orchard(full))
        world.curate(name, *edits)
        world.reimport(name, _orchard(books))
    operator = proposals.curation_queue(world.store, "fcgap")
    assert "gap" in {note.kind for note in operator.notes}
    for k in (2, 3, 4, 5):
        assert _all_split(world, "fcfull", "fcgap", k) == [], k
        with mutant(monkeypatch, "cov_child"):
            assert _all_split(world, "fcfull", "fcgap", k) == ["curation_queue"], k


def test_unres_a_gap_whose_coverage_is_gone_is_not_served(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``unres``: a re-import writes a gap note iff a harvest names a tree books does not list
    (the harvests' rows decide); then the operator removes the coverage and flags the harvests,
    so the gap's subject names no descriptor. Under *k* 2 to 5 it is not served; with
    ``unres_keep`` it is."""
    books = "tree_ref,note\n" + "".join(f"t{i},x\n" for i in range(1, 6))

    def files(trees: Sequence[int]) -> dict[str, bytes]:
        rows = "h_id,tree_id,kg\n" + "".join(f"h{i},t{t},{i}0\n" for i, t in enumerate(trees))
        return {
            "trees.csv": TREES.encode(),
            "harvests.csv": rows.encode(),
            "books.csv": books.encode(),
        }

    world.publish("ur", files([1, 2, 3, 4, 5, 1, 2, 3]))
    latest = world.store.latest("ur")
    assert latest is not None
    inferred = [
        {"op": "remove_descriptor", "descriptor": d.id}
        for d in world.store.descriptors(latest.manifest)
        if d.id.startswith("rel:books")
    ]
    world.curate(
        "ur",
        *inferred,
        RELATIONSHIP,
        BOOKS_ROLE,
        COVERAGE,
    )
    world.reimport("ur", files([1, 2, 3, 4, 5, 1, 2, 6]))
    world.curate(
        "ur",
        {"op": "remove_descriptor", "descriptor": "cov:harvests.tree_id"},
        flag_edit("harvests", True),
    )
    assert "gap" in {note.kind for note in proposals.curation_queue(world.store, "ur").notes}
    for k in (2, 3, 4, 5):
        assert "gap" not in {kind for kind, _, _ in _notes(world, "ur", k, CORE)[0]}, k
        with mutant(monkeypatch, "unres_keep"):
            assert "gap" in {kind for kind, _, _ in _notes(world, "ur", k, CORE)[0]}, k
    assert "gap" in {kind for kind, _, _ in _notes(world, "ur", None, CORE)[0]}


def _np_files(contained: bool) -> dict[str, bytes]:
    child = "ref_id,amount\nk1,1\nk2,2\nk3,3\nk4,4\n"
    p2 = "p2_id,name\n" + "".join(f"k{i},n{i}\n" for i in range(1, 9))
    keys = [f"k{i}" if contained else f"z{i}" for i in range(1, 9)]
    p1 = "p1_id,label\n" + "".join(f"{key},x\n" for key in keys)
    return {"child.csv": child.encode(), "p1.csv": p1.encode(), "p2.csv": p2.encode()}


def test_np_multi_a_flagged_parent_decides_no_not_proposed_note(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``np_multi``: the core importer's ``not_proposed`` notes over an unflagged ``child``
    follow whether a flagged parent ``p1``'s keys contain its values (the same number of rows
    either way). Under *k* 2 to 5 no surface splits; with round 2's rule by message the queue
    does (which note exists is the bit, whatever it names)."""
    for name, contained in (("npone", True), ("nptwo", False)):
        world.publish(name, _np_files(contained))
        world.curate(name, flag_edit("p1", True))
    one, two = (proposals.curation_queue(world.store, n).notes for n in ("npone", "nptwo"))
    assert [n.subject for n in one] != [n.subject for n in two]
    for k in (2, 3, 4, 5):
        assert _all_split(world, "npone", "nptwo", k) == [], k
        with mutant(monkeypatch, "message"):
            assert _all_split(world, "npone", "nptwo", k) == ["curation_queue"], k


def test_hole_a_note_left_out_shifts_no_reference(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The hole: two worlds, one with an off-coverage invoice. Under *k* the counted notes after
    the gap are numbered by rank, alike in both; keeping each note's report position (``hole``)
    numbers them apart, which is what makes rank numbering necessary (D453)."""
    worlds = {"clean": [nl.invoice(n) for n in range(1, 5)]}
    worlds["gap"] = [*worlds["clean"][:3], nl.invoice(4, account="a5")]
    first, second = published(world, "h", worlds)
    for k in (2, 3, 4, 5):
        assert _notes(world, first, k) == _notes(world, second, k), k
        references = [ref for _, _, ref in _notes(world, first, k)[0]]
        assert references == [f"{index}?floor={k}" for index in range(3)], k
        with mutant(monkeypatch, "hole"):
            assert _notes(world, first, k) != _notes(world, second, k), k


def test_the_operator_queue_is_the_report_as_written(world: World) -> None:
    """The operator's queue (``store.proposals.curation_queue`` without ``omit``, as the
    operator router calls it) lists every note of the report, in its order, whatever is
    flagged."""
    worlds = {"mixed": [nl.invoice(1), *(made(n) for n, made in enumerate(FLAVOURS.values(), 2))]}
    [name] = published(world, "op", worlds)
    latest = world.store.latest(name)
    assert latest is not None
    report = world.store.manifest(latest.manifest).report
    assert report is not None
    written = read_report(world.store.blobs.read(report))
    listed = proposals.curation_queue(world.store, name).notes
    assert [(n.kind, n.subject, n.count) for n in listed] == [
        (n["kind"], n.get("subject"), n.get("count")) for n in written
    ]
    assert {"gap", "unparsed", "not_proposed"} <= {n.kind for n in listed}


# --- The guard --------------------------------------------------------------------------------


def _function(path: Path, name: str) -> ast.FunctionDef:
    tree = ast.parse(path.read_text())
    [found] = [
        node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == name
    ]
    return found


def _queue_calls() -> dict[str, list[ast.Call]]:
    """Every call of the store's ``curation_queue`` in the core, by file: called by that name or
    by the name the service imports it under."""
    found: dict[str, list[ast.Call]] = {}
    for path in sorted((SRC / "core").rglob("*.py")):
        tree = ast.parse(path.read_text())
        names = {
            alias.asname or alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module == "aibi.core.store.proposals"
            for alias in node.names
            if alias.name == "curation_queue"
        }
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in names
            ):
                relative = path.relative_to(SRC / "core").as_posix()
                found.setdefault(relative, []).append(node)
    return found


def test_the_public_queue_always_passes_omit_and_numbers_only_what_it_lists() -> None:
    """The store's queue is called by the public service, always with ``omit``, and by the
    operator router (trusted, without); ``read_report`` is read by the queue, the build and the
    comparison of a draft with its base (the operator's, which gives whether the notes differ and
    none of them, D463) alone; in the queue the one loop that adds notes enumerates the notes
    ``omit`` left."""
    calls = _queue_calls()
    assert set(calls) == {"catalog/service.py", "operator/router.py"}
    assert all(
        any(keyword.arg == "omit" for keyword in call.keywords)
        for call in calls["catalog/service.py"]
    )
    readers = set()
    for path in sorted((SRC / "core").rglob("*.py")):
        if "read_report(" in path.read_text():
            readers.add(path.relative_to(SRC / "core").as_posix())
    assert readers == {"store/build.py", "store/changes.py", "store/proposals.py"}
    queue = _function(SRC / "core/store/proposals.py", "curation_queue")
    adds = [
        node
        for node in ast.walk(queue)
        if isinstance(node, ast.For)
        and any(
            isinstance(call, ast.Call)
            and isinstance(call.func, ast.Attribute)
            and call.func.attr == "add"
            and call.args
            and isinstance(call.args[0], ast.Constant)
            and call.args[0].value == "notes"
            for call in ast.walk(node)
        )
    ]
    [loop] = adds
    assert isinstance(loop.iter, ast.Call)
    assert isinstance(loop.iter.func, ast.Name)
    assert loop.iter.func.id == "enumerate"
    [iterated] = loop.iter.args
    assert isinstance(iterated, ast.Name)
    [assigned] = [
        node
        for node in ast.walk(queue)
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == iterated.id for t in node.targets)
    ]
    text = ast.unparse(assigned.value)
    assert "if not omit(note, descriptors)" in text, text
