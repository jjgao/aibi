"""The public queue's class test at full width (SPEC D453, D451), on a runner of its own.

- ``check_grid`` (``tests/core/catalog/test_withheld_notes.py``) over every size of 1 to 4, 6
  and 9 invoices with 1 to 3 invoices of each row-decided flavour and one of every flavour,
  under *k* 2 to 5, with its control, *k* None and every mutant at *k* 2 and 5; the core suite
  runs a small grid.
- A brute force over the core importer's containment outcomes (``importers.infer``): tables
  ``child``, ``p1`` and ``p2``, one flagged at a time, whose rows alone vary over keys contained,
  disjoint, partly contained, repeated and numeric, at a first import and at a re-import after
  the flag. Under *k* 2 to 5 no two worlds of a group are served different queue notes unless
  they differ only by ``reimported`` notes, each of which another surface implies: the field it
  names (``<descriptor>/fields/<name>``) is served differently by ``read_resource`` of that
  descriptor in the two worlds (D451's stated residual of fields inferred from rows, which the
  descriptors serve): no note the queue alone would tell.

The ``domain`` marker deselects them from the default run: CI's ``domain`` job runs them."""

import itertools
import json
from typing import Any

import pytest
from tests.core.catalog.journal import flag_edit
from tests.core.catalog.test_withheld_notes import CORE, check_grid, grid
from tests.core.catalog.world import World
from tests.core.surfaces import surfaces

from aibi.core.importers.errors import ImportRefused
from aibi.core.schema.refusals import RefusalCode

pytestmark = pytest.mark.domain

FULL = grid((1, 2, 3, 4, 6, 9), (1, 2, 3))


def test_the_class_full_grid(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    check_grid(world, monkeypatch, FULL, (2, 3, 4, 5), (2, 5))


PARENT = {
    "all": [f"k{i}" for i in range(1, 9)],
    "none": [f"z{i}" for i in range(1, 9)],
    "half": ["k1", "k2"] + [f"z{i}" for i in range(3, 9)],
    "dup": ["k1", "k1"] + [f"k{i}" for i in range(2, 8)],
    "num": [str(i) for i in range(1, 9)],
}
CHILD = {
    "k": ["k1", "k2", "k3", "k4"],
    "dupk": ["k1", "k1", "k2", "k3"],
    "y": ["y1", "y2", "y3", "y4"],
    "mixed": ["k1", "k2", "y3", "y4"],
}
"""Each table's variants, of the same number of rows: the containment outcomes of D229's
relationship inference (every value in a parent's keys, none, some), a repeated key and keys
that parse as numbers."""


def _files(child: str, p1: str, p2: str) -> dict[str, bytes]:
    return {
        "child.csv": (
            "ref_id,amount\n" + "".join(f"{value},{i}\n" for i, value in enumerate(CHILD[child]))
        ).encode(),
        "p1.csv": ("p1_id,label\n" + "".join(f"{value},x\n" for value in PARENT[p1])).encode(),
        "p2.csv": (
            "p2_id,name\n" + "".join(f"{value},n{i}\n" for i, value in enumerate(PARENT[p2]))
        ).encode(),
    }


def _field(served: dict[str, str], subject: str) -> Any:
    """The value ``read_resource`` serves at a ``reimported`` note's subject,
    ``<descriptor>/<pointer>`` (``None`` when the descriptor or the field is not served), or the
    whole descriptor for a subject without a pointer (one the re-import added or removed)."""
    descriptor, _, pointer = subject.partition("/")
    found = served.get(f"resource {descriptor}")
    if found is None or not pointer:
        return found
    read: Any = json.loads(found)
    value: Any = _described(json.loads(read) if isinstance(read, str) else read, descriptor)
    for part in pointer.split("/"):
        value = value.get(part) if isinstance(value, dict) else None
    return value


def _described(value: Any, descriptor: str) -> Any:
    """The descriptor ``descriptor`` within a served resource."""
    if isinstance(value, dict):
        if value.get("id") == descriptor and "fields" in value:
            return value
        for each in value.values():
            found = _described(each, descriptor)
            if found is not None:
                return found
    if isinstance(value, list):
        for each in value:
            found = _described(each, descriptor)
            if found is not None:
                return found
    return None


def _notes(served: dict[str, str]) -> list[tuple[str, Any]]:
    queue = json.loads(served["curation_queue"])["queue"]["notes"]
    return [(note["kind"], note.get("subject")) for note in queue]


def test_containment_outcomes_decide_no_served_note(world: World) -> None:
    groups: dict[tuple[Any, ...], list[str]] = {}
    count = itertools.count()
    for flagged in ("child", "p1", "p2"):
        variants = list(CHILD) if flagged == "child" else list(PARENT)
        if flagged == "child":
            fixed = [(None, a, b) for a in ("all", "none") for b in ("all", "none")]
        elif flagged == "p1":
            fixed = [(c, None, b) for c in ("k", "dupk") for b in ("all", "none")]
        else:
            fixed = [(c, a, None) for c in ("k", "dupk") for a in ("all", "none")]
        for given, phase in itertools.product(fixed, ("first", "reimport")):
            for variant in variants:
                name = f"cb{next(count):04d}"
                trio = [variant if value is None else value for value in given]
                if phase == "first":
                    world.publish(name, _files(*trio))
                    world.curate(name, flag_edit(flagged, True))
                else:
                    world.publish(name, _files("k", "all", "all"))
                    world.curate(name, flag_edit(flagged, True))
                    if _files(*trio) == _files("k", "all", "all"):
                        with pytest.raises(ImportRefused, match=RefusalCode.NO_CHANGE.value):
                            world.reimport(name, _files(*trio))
                    else:
                        world.reimport(name, _files(*trio))
                groups.setdefault((flagged, given, phase), []).append(name)
    residual = 0
    for members in groups.values():
        for k in (2, 3, 4, 5):
            served = {name: surfaces(world.store, CORE, name, k) for name in members}
            for first, second in itertools.combinations(members, 2):
                a, b = served[first], served[second]
                notes_a, notes_b = _notes(a), _notes(b)
                if notes_a == notes_b:
                    continue
                differing = set(notes_a) ^ set(notes_b)
                assert {kind for kind, _ in differing} == {"reimported"}, (first, second, k)
                for _, subject in differing:
                    implied = _field(a, subject) != _field(b, subject)
                    assert implied, (first, second, k, subject)
                residual += 1
    assert sum(len(members) for members in groups.values()) == 112
    assert residual > 0
