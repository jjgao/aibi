"""``withhold_under_k`` at a re-import (SPEC D451, D239, D240, D241): a narrowing field.

Once the stored release holds ``true``, a re-import never clears or relaxes it: not when the
importer no longer infers the field, not when it infers ``false``; the base's value and entry are
kept verbatim (the entry's ``inferred`` the import's that set it) and the change is reported
``kept``. Only an operator's edit clears it: ``remove`` (a tombstone, D240, which keeps the
importer's next ``true`` out) or ``set false``. A ``true`` newly proposed where none is stored is
taken as any new proposal. An agent's proposal to clear it changes nothing until an operator
accepts it. A re-import whose bytes are unchanged is refused ``NO_CHANGE`` even when the importer
dropped the flag, so nothing reports the ``kept`` then (D451).

Every outcome runs through the real import, curation sessions and re-imports of the plots
(``tests.core.catalog.test_grouped_sources``, whose importer infers the flag the source names),
and is held as a literal. Every sequence of a first inference, an operator's edit and
re-imports is held to an exact model of D239, D240, D241 and the narrowing rule (``expected``).
The class-level test runs ``carry_forward`` for every member of ``TableFields``: only a narrowing
field's narrowing value deviates from D239.
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from tests.core.catalog.test_grouped_sources import REGISTRY, plots
from tests.core.catalog.world import World, ticking_clock

from aibi.core.importers import reshaped
from aibi.core.importers.errors import ImportRefused
from aibi.core.importers.run import (  # pyright: ignore[reportPrivateUsage]
    _HAPPENED,
    reimport_dataset,
)
from aibi.core.schema.catalog import ProposeDescriptor
from aibi.core.schema.descriptors import TableDescriptor, TableFields
from aibi.core.schema.limits import ImportLimits
from aibi.core.schema.operator import ChangeNote
from aibi.core.schema.pack_api import ImportOptions
from aibi.core.store.carry import NARROWING_FIELDS, Change, Happened, carry_forward
from aibi.core.store.store import Store

FLAG = "/fields/withhold_under_k"
SET_T = {"op": "set", "descriptor": "notes", "pointer": FLAG, "value": True}
SET_F = {"op": "set", "descriptor": "notes", "pointer": FLAG, "value": False}
CONFIRM = {"op": "confirm", "descriptor": "notes", "pointers": [FLAG]}
REMOVE = {"op": "remove", "descriptor": "notes", "pointer": FLAG}


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    (tmp_path / "imports").mkdir()
    found = World(tmp_path, Store(tmp_path / "data", clock=ticking_clock()))
    yield found
    found.store.close()


def files(flag: bool | None, sites: int) -> dict[str, bytes]:
    flagged = {} if flag is None else {"notes": flag}
    return {"plots.json": json.dumps({**plots(sites, 5, 5), "flagged": flagged}).encode()}


def reimport(world: World, flag: bool | None, sites: int) -> Any:
    source, confinement = world._source("p", files(flag, sites))  # pyright: ignore[reportPrivateUsage]
    options = ImportOptions(
        dataset="p", reader=confinement, limits=ImportLimits(), at=world.store.now()
    )
    try:
        published = reimport_dataset(
            world.store, source, options, "operator:Ada", registry=REGISTRY, pack="plots"
        )
    except ImportRefused as error:
        return "refused " + ",".join(str(r.code) for r in error.refusals)
    return [(c.pointer, c.happened) for c in published.changes if c.descriptor == "notes"]


def state(world: World) -> Any:
    """The notes table's flag in the latest release: its value, and its entry's status and
    ``inferred`` (``"-"`` when the entry has none), or ``None`` without one."""
    latest = world.store.latest("p")
    assert latest is not None
    for descriptor in world.store.descriptors(latest.manifest):
        if descriptor.id == "notes":
            assert isinstance(descriptor, TableDescriptor)
            entry = descriptor.curation.get(FLAG)
            if entry is None:
                return (descriptor.fields.withhold_under_k, None)
            dumped = entry.model_dump(mode="json")
            return (descriptor.fields.withhold_under_k, (entry.status, dumped.get("inferred", "-")))
    raise AssertionError("no notes table")


def tombstones(world: World) -> list[Any]:
    latest = world.store.latest("p")
    assert latest is not None
    return [(t.descriptor, t.pointer, t.inferred) for t in world.store.tombstones(latest.manifest)]


IMPORTED_T = (True, ("imported", True))
ASSERTED_T = (True, ("asserted", True))
NONE = (None, None)
TOMB = [("notes", FLAG, True)]
KEPT = [(FLAG, "kept")]
PROPOSED = [(FLAG, "proposed")]

# (name, first inference, edits, steps): a step is (inference, sites) for a re-import, or
# "REMOVE" for an operator's removal; each trace line is what the step left, as a literal
CASES: list[tuple[str, bool | None, list[Any], list[Any], list[Any]]] = [
    ("still inferred, unchanged", True, [], [(True, 5)], [("refused NO_CHANGE", IMPORTED_T, [])]),
    ("still inferred, data changed", True, [], [(True, 6)], [([], IMPORTED_T, [])]),
    (
        "dropped, unchanged bytes: NO_CHANGE swallows the kept",
        True,
        [],
        [(None, 5)],
        [("refused NO_CHANGE", IMPORTED_T, [])],
    ),
    ("dropped, data changed", True, [], [(None, 6)], [(KEPT, IMPORTED_T, [])]),
    (
        "dropped again and again",
        True,
        [],
        [(None, 6), (None, 7), (True, 8), (None, 9)],
        [
            (KEPT, IMPORTED_T, []),
            (KEPT, IMPORTED_T, []),
            ([], IMPORTED_T, []),
            (KEPT, IMPORTED_T, []),
        ],
    ),
    (
        "inferred false",
        True,
        [],
        [(False, 6), (False, 7)],
        [(KEPT, IMPORTED_T, []), (KEPT, IMPORTED_T, [])],
    ),
    ("confirmed, then dropped", True, [CONFIRM], [(None, 6)], [(KEPT, ASSERTED_T, [])]),
    ("set, then dropped", True, [SET_T], [(None, 6)], [(KEPT, ASSERTED_T, [])]),
    ("removed and set, then dropped", True, [REMOVE, SET_T], [(None, 6)], [(KEPT, ASSERTED_T, [])]),
    (
        "removed, then inferred true",
        True,
        [REMOVE],
        [(True, 6), (True, 7)],
        [([], NONE, TOMB), ([], NONE, TOMB)],
    ),
    (
        "removed, then absent, then true",
        True,
        [REMOVE],
        [(None, 6), (True, 7)],
        [([], NONE, []), (PROPOSED, IMPORTED_T, [])],
    ),
    (
        "set false, then inferred true",
        True,
        [SET_F],
        [(True, 6)],
        [([], (False, ("asserted", True)), [])],
    ),
    (
        "set false, then absent: removed, as any field",
        True,
        [SET_F],
        [(None, 6), (True, 7)],
        [([(FLAG, "removed")], NONE, []), (PROPOSED, IMPORTED_T, [])],
    ),
    ("none, then true: taken as new", None, [], [(True, 6)], [(PROPOSED, IMPORTED_T, [])]),
    ("false, then true", False, [], [(True, 6)], [(PROPOSED, IMPORTED_T, [])]),
    (
        "an operator's true never inferred",
        None,
        [SET_T],
        [(False, 6), (None, 7)],
        [([], (True, ("asserted", "-")), []), ([], (True, ("asserted", "-")), [])],
    ),
    (
        "false inferred, the operator's true, false re-inferred: carried",
        False,
        [SET_T],
        [(False, 6)],
        [([], (True, ("asserted", False)), [])],
    ),
    (
        "false inferred, the operator's true, then dropped: kept",
        False,
        [SET_T],
        [(None, 6)],
        [(KEPT, (True, ("asserted", False)), [])],
    ),
    (
        "dropped, then the operator removes it",
        True,
        [],
        [(None, 6), "REMOVE", (True, 7), (None, 8)],
        [
            (KEPT, IMPORTED_T, []),
            ("operator", NONE, TOMB),
            ([], NONE, TOMB),
            ([], NONE, []),
        ],
    ),
]


@pytest.mark.parametrize(
    ("name", "first", "edits", "steps", "expected"), CASES, ids=[c[0] for c in CASES]
)
def test_each_outcome_of_the_flag_at_a_re_import(
    world: World, name: str, first: bool | None, edits: list[Any], steps: list[Any], expected: Any
) -> None:
    world.publish("p", files(first, 5), registry=REGISTRY, pack="plots")
    if edits:
        world.curate("p", *edits)
    trace: list[Any] = []
    for step in steps:
        if step == "REMOVE":
            world.curate("p", REMOVE)
            trace.append(("operator", state(world), tombstones(world)))
            continue
        trace.append((reimport(world, *step), state(world), tombstones(world)))
    assert trace == expected, name


# --- The class of sequences: an exact model of each re-import ---------------------------------

INFER: tuple[bool | None, ...] = (None, False, True)
EDITS: dict[str, list[Any]] = {
    "none": [],
    "confirm": [CONFIRM],
    "set true": [SET_T],
    "set false": [SET_F],
    "remove": [REMOVE],
    "remove, set true": [REMOVE, SET_T],
    "set false, set true": [SET_F, SET_T],
}
NEEDS_FIELD = {"confirm", "remove", "remove, set true"}
TAIL: tuple[bool | None, ...] = (None, True)
"""The re-imports after the first (``start``, each of ``INFER``): one that drops the flag, then
one that infers ``true`` (each re-import changes the data, so none is refused ``NO_CHANGE``)."""
SEQUENCES = [
    (first, edit, start)
    for first in INFER
    for edit in EDITS
    if first is not None or edit not in NEEDS_FIELD
    for start in INFER
]


def expected(before: Any, tomb: Any, proposal: bool | None) -> tuple[Any, Any, Any]:
    """What a re-import whose importer proposes ``proposal`` (``None``: no flag) makes of the
    flag stored as ``before`` (``state``) with the tombstone ``tomb`` (its ``inferred``, or
    ``None``): the change reported, the state and the tombstone after, by D239, D240 and D241
    with D451's narrowing exception (a stored ``true`` is ``kept``, value and entry, when the
    inference differs and the proposal is not ``true``)."""
    value, entry = before
    new = (proposal, ("imported", proposal))
    previous = None
    if value is not None and entry is not None and entry[1] != "-":
        previous = (entry[1], False)
    elif value is None and tomb is not None:
        previous = (tomb, True)
    if previous is None:
        if value is not None:
            return [], before, tomb
        if proposal is not None:
            return PROPOSED, new, tomb
        return [], NONE, tomb
    inference, from_tomb = previous
    if proposal is not None and inference is proposal:
        return [], before, tomb
    if not from_tomb and value is True and proposal is not True:
        return KEPT, before, tomb
    if from_tomb:
        return ([(FLAG, "returned")], new, None) if proposal is not None else ([], NONE, None)
    if proposal is not None:
        return PROPOSED, new, tomb
    return [(FLAG, "removed")], NONE, tomb


def tombstone(world: World) -> Any:
    found = [inferred for _, pointer, inferred in tombstones(world) if pointer == FLAG]
    return found[0] if found else None


@pytest.mark.parametrize(("first", "edit", "start"), SEQUENCES, ids=str)
def test_every_sequence_of_re_imports_follows_the_model(
    world: World, first: bool | None, edit: str, start: bool | None
) -> None:
    """Every first inference, every operator's edit and every re-import from there (``start``,
    then ``TAIL``): each re-import's report, state and tombstone are ``expected``'s. So a stored
    ``true`` survives any re-import, ``kept`` comes only of a stored ``true`` the proposal would
    clear or change, and a ``kept`` keeps the base's value and entry verbatim."""
    world.publish("p", files(first, 5), registry=REGISTRY, pack="plots")
    if EDITS[edit]:
        world.curate("p", *EDITS[edit])
    before, tomb = state(world), tombstone(world)
    for step, proposal in enumerate((start, *TAIL)):
        changes = reimport(world, proposal, 6 + step)
        after = (changes, state(world), tombstone(world))
        assert after == expected(before, tomb, proposal), (first, edit, step, before, tomb)
        if before[0] is True:
            assert after[1][0] is True
        _, before, tomb = after


def test_an_agent_s_proposal_to_clear_it_changes_nothing(world: World) -> None:
    """An agent proposes the flag's removal and ``false``: each is a proposal, the published
    flag stays, and a re-import that no longer infers it keeps it."""
    world.publish("p", files(True, 5), registry=REGISTRY, pack="plots")
    catalog = world.catalog(registry=REGISTRY)
    for body in ({"remove": True}, {"value": False}):
        given = {"dataset": "p", "agent": "bot", "descriptor": "notes", "pointer": FLAG, **body}
        catalog.propose_descriptor(ProposeDescriptor.model_validate(given))
        assert state(world) == IMPORTED_T
    assert reimport(world, None, 6) == KEPT
    assert state(world) == IMPORTED_T


def test_a_draft_toggle_keeps_the_statistics_blob(world: World) -> None:
    """Setting and clearing the flag in a curation session changes the descriptors, never the
    statistics blob: the flag is no input of the statistics (D270), only of what is served."""
    world.publish("p", files(None, 5), registry=REGISTRY, pack="plots")
    blobs = []
    for edit in (SET_T, SET_F, REMOVE):
        latest = world.store.latest("p")
        assert latest is not None
        blobs.append(world.store.manifest(latest.manifest).statistics)
        world.curate("p", edit)
    latest = world.store.latest("p")
    assert latest is not None
    blobs.append(world.store.manifest(latest.manifest).statistics)
    assert len(set(blobs)) == 1
    assert blobs[0] is not None


def test_a_release_without_the_flag_holds_no_member_of_it(world: World) -> None:
    """A table that declares no flag dumps without it, so a release without the flag has the
    bytes it had before the member existed."""
    world.publish("p", files(None, 5), registry=REGISTRY, pack="plots")
    latest = world.store.latest("p")
    assert latest is not None
    for descriptor in world.store.descriptors(latest.manifest):
        dumped = descriptor.model_dump(mode="json", exclude_unset=True)
        assert "withhold_under_k" not in json.dumps(dumped), descriptor.id


# --- The class: only a narrowing field deviates from D239 ------------------------------------

AT = "2026-01-01T00:00:00Z"
SOURCE: dict[str, Any] = {
    "kind": "file",
    "name": "t",
    "original_name": "t.csv",
    "parse": {
        "format": "csv",
        "delimiter": ",",
        "quote": '"',
        "header_row": 0,
        "skip_rows": 0,
        "encoding": "utf-8",
    },
}
VALUES: dict[str, list[Any]] = {
    "grain": ["One row per id"],
    "role": ["entity"],
    "primary_key": [["id"]],
    "maps_to": [{"concept": "core:person"}],
    "time_origin": ["core:person"],
    "source": [SOURCE],
    "withhold_under_k": [True, False],
}
"""A value of each member of ``TableFields``, both of the flag's."""


def _table(fields: dict[str, Any], status: str = "imported") -> Any:
    entry = {"status": status, "by": "importer:test@1", "at": AT}
    curation: dict[str, Any] = {"/label": dict(entry, inferred="t")}
    for key, value in fields.items():
        curation[f"/fields/{key}"] = dict(entry, inferred=value)
    written = {"kind": "table", "id": "t", "version": 1, "label": "t", "fields": fields}
    return TableDescriptor.model_validate({**written, "curation": curation})


def _dataset() -> Any:
    from aibi.core.schema.descriptors import DatasetDescriptor

    entry = {"status": "imported", "by": "importer:test@1", "at": AT}
    return DatasetDescriptor.model_validate(
        {
            "kind": "dataset",
            "id": "dataset",
            "version": 1,
            "label": "dataset",
            "fields": {"name": "T"},
            "curation": {
                "/label": dict(entry, inferred="dataset"),
                "/fields/name": dict(entry, inferred="T"),
            },
        }
    )


def _column() -> Any:
    from aibi.core.schema.descriptors import ColumnDescriptor

    entry = {"status": "imported", "by": "importer:test@1", "at": AT}
    return ColumnDescriptor.model_validate(
        {
            "kind": "column",
            "id": "t.id",
            "version": 1,
            "label": "t.id",
            "fields": {"datatype": "string"},
            "curation": {
                "/label": dict(entry, inferred="t.id"),
                "/fields/datatype": dict(entry, inferred="string"),
            },
        }
    )


def test_every_member_of_table_fields_is_listed() -> None:
    assert set(VALUES) == set(TableFields.model_fields)


CHANGES = [(m, v, "absent") for m, vs in VALUES.items() for v in vs] + [
    ("withhold_under_k", v, "other") for v in VALUES["withhold_under_k"]
]
"""Each member's value re-imported with its inference absent, and the flag's with the other."""


@pytest.mark.parametrize(("member", "value", "change"), CHANGES, ids=str)
def test_only_a_narrowing_value_deviates_from_d239(member: str, value: Any, change: str) -> None:
    """For every member of ``TableFields``: a base that holds it as the importer inferred it,
    re-imported with the inference absent (or, for the flag, the other value), is ``removed``
    (``proposed``) by D239, but for a narrowing field's narrowing value, which is ``kept``,
    value and entry verbatim."""
    others = {"primary_key": ["id"]} if member != "primary_key" else {}
    base = [_dataset(), _table({**others, member: value}), _column()]
    after: dict[str, Any] = dict(others)
    if change == "other":
        after[member] = not value
    new = [_dataset(), _table(after), _column()]
    carried = carry_forward(base, [], new)
    [table] = [d for d in carried.descriptors if d.id == "t"]
    narrowing = NARROWING_FIELDS.get(("table", f"/fields/{member}"), object())
    pointer = f"/fields/{member}"
    if value == narrowing:
        assert carried.changes == (Change("t", pointer, "kept"),)
        assert table.model_dump(mode="json")["fields"][member] == value
        assert table.curation[pointer] == base[1].curation[pointer]
    else:
        happened: Happened = "removed" if change == "absent" else "proposed"
        assert carried.changes == (Change("t", pointer, happened),)


def test_the_narrowing_fields_are_the_flag_alone() -> None:
    assert dict(NARROWING_FIELDS) == {("table", FLAG): True}


def test_a_reshaped_table_s_fields_never_hold_the_flag() -> None:
    """The core overwrites a reshaped table's ``TABLE_FIELDS`` before the carry (``owned``):
    the flag among them would be cleared there, past the narrowing rule."""
    assert "withhold_under_k" not in reshaped.TABLE_FIELDS


def test_kept_is_a_change_the_report_and_the_operator_s_note_name() -> None:
    assert "kept" in _HAPPENED
    assert (
        ChangeNote.model_validate(
            {"descriptor": "notes", "pointer": FLAG, "happened": "kept"}
        ).happened
        == "kept"
    )


# --- The field ---------------------------------------------------------------------------------


@pytest.mark.parametrize("value", [1, 0, "true", None, [True]])
def test_the_flag_is_a_strict_boolean(value: Any) -> None:
    """Only ``true`` and ``false`` are a flag: no number, string, list or ``null``."""
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        _table({"primary_key": ["id"], "withhold_under_k": value})


def test_a_flag_needs_its_curation_entry() -> None:
    from pydantic import ValidationError

    table = _table({"primary_key": ["id"], "withhold_under_k": True})
    written = table.model_dump(mode="json")
    del written["curation"][FLAG]
    with pytest.raises(ValidationError):
        TableDescriptor.model_validate(written)
    assert (
        _table({"primary_key": ["id"], "withhold_under_k": False}).fields.withhold_under_k is False
    )


def test_d239_and_d241_state_the_exception() -> None:
    """D241's intro (before its parts, which ``test_carry_outcomes`` holds) and D239 name the one
    exception by field, D451's narrowing field, and what is reported."""
    spec = (Path(__file__).parents[4] / "SPEC.md").read_text()
    rows = {
        line.split(" | ", 2)[0][2:]: line for line in spec.splitlines() if line.startswith("| D")
    }
    intro = rows["D241"].split("**(", 1)[0]
    assert "the one exception is a table's narrowing field, D451" in intro
    assert "`kept`" in intro
    assert "`carry.NARROWING_FIELDS`" in rows["D239"]
    assert "| D451 |" in rows["D451"]
