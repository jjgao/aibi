"""A note judged by every descriptor state its writer could have read (SPEC D453): the gate wrote
an import's ``gap`` notes against that release's descriptors, a curation change carries the
report as written (``build._followed``), and an operator may then repoint any table-bearing field
of the note's subject. The public queue judges a ``subject`` note by the union of what its subject
touches in the served label and every label before it (``notes.Lineage``, ``Catalog._lineage``),
and fails closed when an earlier label is withdrawn or cannot be read (the label histories:
``test_lineage_histories.py``).

- The brute force (``check_repoints``): every table-bearing field of a direct and a grouped
  coverage, of a relationship and of an endpoint (``repoint_ledger.POINTED``), repointed after
  the import from its first table to its second and back, with the flag on each table the
  scenario names, and then an edit that names no table (``LATER``); two worlds a group, which
  differ only in the flagged table's rows (``ok`` and ``gap``). Under *k* no surface splits a
  group; the groups whose flagged table decided a gap before it was repointed away are told
  apart by the operator's queue, by *k* None and by each of ``MUTANTS``: ``served_only`` (the
  served label alone, the code before D453's lineage) and ``skip_import`` (every earlier label
  but the one that wrote the report); ``withdrawn_skipped`` (a withdrawn earlier label is
  skipped, not failed closed) is killed by ``test_a_withdrawn_earlier_label_fails_closed``.
  ``decided`` (the flagged table's rows decide some note of the import) is held to the
  operator's queue; every group it names is served alike under each *k* of the run, and *k*
  None tells it apart. The core suite runs the flag on the repointed field's two tables at *k*
  2; the ``domain`` job every role, at *k* 2 to 5 wherever the flagged table decided a note.
- The reviewer's probe, a named world: the ``flagcov`` orchard whose coverage the operator
  points from the flagged ``books`` to an unflagged ``books2``.
"""

import copy
import itertools
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

import pytest
from tests.core import repoint_ledger as rl
from tests.core.catalog.journal import flag_edit
from tests.core.catalog.test_withheld_notes import (
    BOOKS_ROLE,
    CORE,
    COVERAGE,
    RELATIONSHIP,
    _all_split,  # pyright: ignore[reportPrivateUsage]
    _notes,  # pyright: ignore[reportPrivateUsage]
    _orchard,  # pyright: ignore[reportPrivateUsage]
)
from tests.core.catalog.world import World
from tests.core.surfaces import split, surfaces

from aibi.core.catalog import service
from aibi.core.catalog.notes import SERVED_ONLY, TOUCHES, Lineage, Touched, touches
from aibi.core.store import proposals

Scenario = tuple[str, str, str, str]
"""A field of ``POINTED``, the table it names at the import, the one the operator points it to,
and the coverage's form."""

SCENARIOS: list[Scenario] = [
    (name, first, second, form)
    for name, (a, b) in rl.POINTED.items()
    for first, second in ((a, b), (b, a))
    for form in (("grouped",) if name in ("assignment", "groups") else ("direct",))
    + (("grouped",) if name in ("parent", "endpoint") else ())
]


def roles(scenario: Scenario) -> list[str]:
    """Every table the scenario names: the field's two, the coverage's child and the tables the
    import's descriptors name."""
    name, first, second, form = scenario
    point = rl.Repoint(form=form, point={name: first}).pointed()
    named = {"invoices", point["parent"], point["endpoint"], first, second}
    if form == "direct":
        named.add(point["parents"])
    else:
        named |= {point["assignment"], point["groups"]}
    return sorted(named)


def decided(scenario: Scenario, flagged: str) -> bool:
    """Whether the flagged table's rows decide any note the import wrote: the table the
    endpoint names (an invalid endpoint row), the coverage's tables, and the invoices, the
    coverage's child, in a grouped coverage (an invoice whose channel its plan does not list);
    a parent's rows decide no note. ``check_repoints`` holds it to the operator's queue."""
    name, first, _, form = scenario
    point = rl.Repoint(form=form, point={name: first}).pointed()
    tables = {point["endpoint"]}
    if form == "direct":
        tables.add(point["parents"])
    else:
        tables |= {point["assignment"], point["groups"], "invoices"}
    return flagged in tables


def away(scenario: Scenario, flagged: str) -> bool:
    """Whether the note the flagged table decided is on the subject the operator then points
    away from it, so that the served label alone would serve it."""
    name, first, _, _ = scenario
    return flagged == first and name != "parent"


@contextmanager
def mutant(monkeypatch: pytest.MonkeyPatch, name: str | None) -> Iterator[None]:
    """The served code with one mutant of the lineage in place (module docstring)."""
    with monkeypatch.context() as patched:
        if name == "served_only":
            patched.setattr(service.Catalog, "_lineage", lambda self, release: SERVED_ONLY)
        elif name == "skip_import":

            def _skipped(self: service.Catalog, release: Any) -> Lineage:
                labels = self.store.labels(release.dataset)[1:]
                return Lineage(
                    [
                        touches(self.store.descriptors(label.manifest))
                        for label in labels
                        if label.label < release.label
                    ]
                )

            patched.setattr(service.Catalog, "_lineage", _skipped)
        elif name == "withdrawn_skipped":

            def _kept(self: service.Catalog, release: Any) -> Lineage:
                earlier: list[Touched] = []
                for label in self.store.labels(release.dataset):
                    if label.label < release.label and not label.withdrawn:
                        earlier.append(touches(self.store.descriptors(label.manifest)))
                return Lineage(earlier)

            patched.setattr(service.Catalog, "_lineage", _kept)
        else:
            assert name is None, name
        TOUCHES.clear()
        try:
            yield
        finally:
            TOUCHES.clear()


MUTANTS = ("served_only", "skip_import")

LATER = {"op": "set", "descriptor": "dataset", "pointer": "/label", "value": "Repointed"}
"""An edit after the repointing that names no table, so that the label served is not the one
after the import, nor the one the repointing published: a lineage of the label before the served
one alone, or of the last earlier state alone, serves the gap."""

Group = tuple[Scenario, str, list[str]]


def publish_groups(
    world: World, scenarios: Sequence[Scenario], flags: str = "field"
) -> list[Group]:
    """Each scenario's groups: for each flagged table (the field's two, or every role with
    ``flags="all"``), the ``ok`` and ``gap`` worlds, imported and then repointed."""
    groups: list[Group] = []
    count = itertools.count()
    for scenario in scenarios:
        name, first, second, form = scenario
        tables = roles(scenario) if flags == "all" else sorted({first, second})
        for flagged in tables:
            members = []
            for variant in ("ok", "gap"):
                dataset = f"rp{next(count):04d}"
                given = rl.Repoint(
                    form=form, point={name: first}, flags=[flagged], rows={flagged: variant}
                )
                world.publish(dataset, given.write(), registry=rl.REGISTRY, pack="repointledger")
                world.curate(dataset, rl.repointed(form, {**given.pointed(), name: second}, name))
                world.curate(dataset, LATER)
                members.append(dataset)
            groups.append((scenario, flagged, members))
    return groups


def _queues(world: World, members: Sequence[str], k: int | None) -> dict[str, dict[str, str]]:
    served = {}
    for member in members:
        listed, caveats = _notes(world, member, k, rl.REGISTRY)
        served[member] = {"q": repr((listed, caveats))}
    return served


def check_repoints(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    groups: Sequence[Group],
    ks: Sequence[int],
    mutant_ks: Sequence[int],
    other_ks: Sequence[int] | None = None,
) -> None:
    """The brute force over ``groups`` (module docstring): every surface alike under each of
    ``ks`` for a group whose flagged table decided a note, and under each of ``other_ks`` (``ks``
    unless given) for the rest, whose notes no row decides."""
    told = 0
    for scenario, flagged, members in groups:
        chosen = ks if decided(scenario, flagged) or other_ks is None else other_ks
        for k in chosen:
            served = {member: surfaces(world.store, rl.REGISTRY, member, k) for member in members}
            assert split([members], served) == {}, (scenario, flagged, k)
        operator = [
            [(note.kind, note.subject) for note in proposals.curation_queue(world.store, m).notes]
            for m in members
        ]
        assert (operator[0] != operator[1]) is decided(scenario, flagged), (scenario, flagged)
        if not decided(scenario, flagged):
            continue
        assert "q" in split([members], _queues(world, members, None)), (scenario, flagged)
        if not away(scenario, flagged):
            continue
        told += 1
        for k in mutant_ks:
            for name in MUTANTS:
                with mutant(monkeypatch, name):
                    mutated = _queues(world, members, k)
                assert "q" in split([members], mutated), (scenario, flagged, name, k)
    assert told >= 8, told


def test_every_scenario_is_enumerated() -> None:
    assert {name for name, _, _, _ in SCENARIOS} == set(rl.POINTED)
    assert len(SCENARIOS) == 14
    assert {form for _, _, _, form in SCENARIOS} == {"direct", "grouped"}


def test_repointing_decides_no_served_note(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """The brute force (module docstring), the flag on the repointed field's two tables, *k* 2;
    the ``domain`` job runs every role at *k* 2 to 5."""
    groups = publish_groups(world, SCENARIOS)
    check_repoints(world, monkeypatch, groups, (2,), (2,))


def test_a_withdrawn_earlier_label_fails_closed(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The import's label withdrawn: the lineage is incomplete, so the carried gap note is left
    out in both worlds under *k* 2 to 5, whether or not the process still caches the label (its
    descriptors, its touches), where ``withdrawn_skipped`` serves it in the ``gap`` world
    alone."""
    scenario: Scenario = ("parents", "books", "books2", "direct")
    [(_, _, members)] = [g for g in publish_groups(world, [scenario]) if g[1] == "books"]
    for k in (2, 3, 4, 5):
        _queues(world, members, k)
    assert len(TOUCHES)
    for member in members:
        world.store.withdraw(member, 1, "operator:Ada")
    for k in (2, 3, 4, 5):
        assert split([members], _queues(world, members, k)) == {}, k
    world.store._manifests.clear()  # pyright: ignore[reportPrivateUsage]
    world.store._descriptors.clear()  # pyright: ignore[reportPrivateUsage]
    TOUCHES.clear()
    for k in (2, 3, 4, 5):
        assert split([members], _queues(world, members, k)) == {}, k
        with mutant(monkeypatch, "withdrawn_skipped"):
            assert "q" in split([members], _queues(world, members, k)), k


def _books2(files: dict[str, bytes]) -> dict[str, bytes]:
    listed = "tree_ref,note\n" + "".join(f"t{i},x\n" for i in range(1, 7))
    return {**files, "books2.csv": listed.encode()}


def test_the_reviewers_probe_a_coverage_repointed_away_from_a_flagged_table(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The ``flagcov`` orchard with an unflagged ``books2`` that lists every tree: a re-import's
    gap note exists iff the flagged ``books`` leave a tree unlisted; then the operator points the
    coverage at ``books2``. Under *k* 2 to 5 no surface splits; with ``served_only`` the queue
    does (a gap whose coverage now names unflagged tables alone)."""
    full = ["t1", "t2", "t3", "t4", "t5", "t6", "t1"]
    listed = {"rpfull": full[::-1], "rpgap": ["t1", "t2", "t3", "t4", "t5", "t1", "t2"]}
    repoint = copy.deepcopy(COVERAGE)
    repoint["descriptor"]["fields"]["parents"]["table"] = "books2"
    for name, books in listed.items():
        world.publish(name, _books2(_orchard(full)))
        latest = world.store.latest(name)
        assert latest is not None
        inferred = [
            {"op": "remove_descriptor", "descriptor": d.id}
            for d in world.store.descriptors(latest.manifest)
            if d.id.startswith("rel:books")
        ]
        books2_role = {**BOOKS_ROLE, "descriptor": "books2"}
        world.curate(
            name,
            BOOKS_ROLE,
            RELATIONSHIP,
            COVERAGE,
            flag_edit("books", True),
            *inferred,
            books2_role,
        )
        world.reimport(name, _books2(_orchard(books)))
        world.curate(name, repoint)
    operator = proposals.curation_queue(world.store, "rpgap")
    assert "gap" in {note.kind for note in operator.notes}
    for k in (2, 3, 4, 5):
        assert _all_split(world, "rpfull", "rpgap", k) == [], k
        with mutant(monkeypatch, "served_only"):
            assert _all_split(world, "rpfull", "rpgap", k) == ["curation_queue"], k
    assert _notes(world, "rpgap", None, CORE)[0] != _notes(world, "rpfull", None, CORE)[0]
