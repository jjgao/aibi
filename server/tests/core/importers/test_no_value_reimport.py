"""A re-import refuses to make a plain value, through the merge, of a spelling that the stored
release and the importer both read as no value (SPEC D241, D450), through the real
``reimport_dataset``: the ledger's test-only pack (``tests.core.ledger``, without permissible
values or a record filter), and the core's own CSV importer.

Each case is a first import, the sessions between, and a re-import; its outcome is the refusal
(the path and the number of spellings the message gives, never a spelling) or what the re-import
published for ``invoices.paid``: how each spelling reads, after the fields that it asked for and
that were given up (D482), where the spelling would be a value by something an operator set. The
remedies the refusal states are pinned with it: the session that works, and the ones that loop.
"""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from pydantic import JsonValue, TypeAdapter
from tests.core.catalog.world import World, ticking_clock
from tests.core.importers.asking import given_up, keeping
from tests.core.importers.test_assumed_reimport import reimport
from tests.core.ledger import PAID, REGISTRY, Ledger

from aibi.core.importers.errors import ImportRefused
from aibi.core.schema.descriptors import ColumnDescriptor, Descriptor
from aibi.core.schema.output import TextSegment, plain_text
from aibi.core.store.carry import CarryRefused, carry_forward
from aibi.core.store.cells import ColumnCells
from aibi.core.store.edits import EditRefused
from aibi.core.store.store import Store
from aibi.core.store.tombstones import Tombstone

COLUMN = "invoices.paid"
AT_ASSUMED = "/descriptors/invoices.paid/fields/assumed"
U = "UNKNOWN"
OPEN = Ledger(record_filter=None, permissible=None)
NEXT = replace(OPEN, paid=(*PAID[:-1], "no"))
"""The next file: one cell other (``NA`` is gone from the cells, and stays a spelling)."""
BOTH: dict[str, JsonValue] = {"NA": U, "n.a.": U}
ONE: dict[str, JsonValue] = {"NA": U}
OPERATOR: dict[str, JsonValue] = {"value": "no", "tokens": [""]}
SHOWN = ("", "NA", "n.a.", "unknown", "zz")


def _set(field: str, value: JsonValue, column: str = COLUMN) -> dict[str, JsonValue]:
    return {"op": "set", "descriptor": column, "pointer": f"/fields/{field}", "value": value}


def _remove(field: str, column: str = COLUMN) -> dict[str, JsonValue]:
    return {"op": "remove", "descriptor": column, "pointer": f"/fields/{field}"}


def _assumed(*tokens: str, value: str = "no") -> dict[str, JsonValue]:
    spellings: list[JsonValue] = [*sorted(tokens)]
    return {"value": value, "tokens": spellings}


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    (tmp_path / "imports").mkdir()
    found = World(tmp_path, Store(tmp_path / "data", clock=ticking_clock()))
    yield found
    found.store.close()


def _reading(world: World, dataset: str, column: str) -> dict[str, str]:
    latest = world.store.latest(dataset)
    assert latest is not None
    [found] = [d for d in world.store.descriptors(latest.manifest) if d.id == column]
    assert isinstance(found, ColumnDescriptor)
    fields = found.fields
    cells = ColumnCells(fields.datatype, fields.missing_codes, None, fields.assumed)
    read: dict[str, str] = {}
    for spelling in SHOWN:
        cell = cells.cell(spelling)
        plain = str(cell.state) == "PRESENT" and cell.value == spelling
        read[spelling] = "plain" if plain else str(cell.state if cell.value is None else cell.value)
    return read


def _reads(
    blank: str, na: str, dotted: str, unknown: str = "plain", zz: str = "plain"
) -> dict[str, str]:
    """How ``""``, ``NA``, ``n.a.``, ``unknown`` and ``zz`` read: ``plain`` (itself, PRESENT), the
    assumed value, or the state."""
    return {"": blank, "NA": na, "n.a.": dotted, "unknown": unknown, "zz": zz}


def _refused(error: ImportRefused | CarryRefused) -> tuple[Any, ...]:
    found: list[tuple[str | None, str]] = []
    for refusal in error.refusals:
        if str(refusal.code) == "CURATION_MOVED":
            continue
        assert str(refusal.code) == "INVALID_VALUE"
        [segment] = refusal.message
        assert isinstance(segment, TextSegment)
        message = plain_text(refusal.message)
        for spelling in ("NA", "n.a.", "unknown", "zz", "maybe"):
            assert spelling not in message, message
        found.append((refusal.path, message.split(" of the spellings ")[0].split()[-1]))
    return ("refused", found)


def _ledger(
    world: World, first: Ledger, second: Ledger, *sessions: Sequence[Mapping[str, JsonValue]]
) -> Any:
    world.publish("ledger", first.write(), registry=REGISTRY, pack="ledger")
    return _after(world, "ledger", COLUMN, partial(reimport, world, second), sessions)


def _after(world: World, dataset: str, column: str, again: Any, sessions: Sequence[Any]) -> Any:
    for edits in sessions:
        try:
            world.curate(dataset, *edits)
        except EditRefused as error:
            return ("session refused", [(str(r.code), r.path) for r in error.refusals])
    try:
        _, ended = given_up(world.store, dataset, again)
    except ImportRefused as error:
        if any(str(r.code) == "NO_CHANGE" for r in error.refusals):
            return ("NO_CHANGE",)
        return _refused(error)
    asked = [("asked", ended[column])] if ended else []
    return (*asked, "published", _reading(world, dataset, column))


L1 = (replace(OPEN, assumed=None, missing_codes=BOTH), replace(NEXT, missing_codes=ONE))
"""The operator's ``assumed {no, [""]}`` over the importer's codes ``{NA, n.a.}``; the importer
moves ``n.a.`` from its codes into its tokens (``{"", n.a.}``)."""
L7 = (
    replace(OPEN, assumed=None, missing_codes=BOTH, status="proposed"),
    replace(
        NEXT, assumed=_assumed("", "n.a.", value="maybe"), missing_codes=ONE, status="proposed"
    ),
)
"""The importer's ``proposed`` assumption, which the operator's permissible values refuse, while
its codes shrink to ``{NA}``."""
P2 = (
    replace(OPEN, status="proposed", missing_codes=ONE),
    replace(
        NEXT,
        status="proposed",
        missing_codes=None,
        assumed=_assumed("", "NA", "n.a."),
        identifier=True,
    ),
)
"""The importer's ``proposed`` assumption, dropped because it newly declares the column an
identifier, while it moves ``NA`` from its codes into the tokens."""
P3 = (replace(OPEN, missing_codes=None), replace(NEXT, missing_codes={"n.a.": U}, assumed=OPERATOR))
"""The stored token ``n.a.`` (the importer's), which the importer moves into its codes while the
operator's codes ``{NA}``, set where the importer had none, are carried."""
PERMISSIBLE: dict[str, JsonValue] = {"values": [{"value": "no"}, {"value": "yes"}]}

PINNED: dict[str, tuple[Ledger, Ledger, tuple[tuple[dict[str, JsonValue], ...], ...], Any]] = {
    "L1 the operator's assumption over shrunk importer codes": (
        *L1,
        ((_set("assumed", OPERATOR),),),
        (("asked", {"assumed"}), "published", _reads("no", "UNKNOWN", "no")),
    ),
    "L1 with a value of spaces, which is a value like any other (D450)": (
        replace(OPEN, assumed=None, missing_codes={" ": U}),
        replace(NEXT, assumed=_assumed("", " "), missing_codes=ONE),
        ((_set("assumed", OPERATOR),),),
        (("asked", {"assumed"}), "published", _reads("no", "UNKNOWN", "plain")),
    ),
    "S1 a stored token, the importer's proposed assumption over a string column drops it": (
        replace(OPEN, status="proposed", missing_codes=ONE),
        replace(NEXT, status="proposed", missing_codes=ONE, datatype="string"),
        (),
        ("refused", [(AT_ASSUMED, "1")]),
    ),
    "L1, moved into the assumption's tokens by hand (L4)": (
        *L1,
        (
            (_set("assumed", OPERATOR),),
            (_set("assumed", _assumed("", "n.a.")), _set("missing_codes", ONE)),
        ),
        ("published", _reads("no", "UNKNOWN", "no")),
    ),
    "L1, the operator's assumption removed (L3)": (
        *L1,
        ((_set("assumed", OPERATOR),), (_remove("assumed"),)),
        ("published", _reads("no", "UNKNOWN", "no")),
    ),
    "L2 L1, the codes asserted again: both are asked for": (
        *L1,
        ((_set("assumed", OPERATOR),), (_set("missing_codes", BOTH),)),
        (("asked", {"assumed", "missing_codes"}), "published", _reads("no", "UNKNOWN", "no")),
    ),
    "L1, re-tokened on the stored release: its spellings are codes there": (
        *L1,
        ((_set("assumed", OPERATOR),), (_set("assumed", _assumed("", "n.a.")),)),
        ("session refused", [("INVALID_VALUE", "/draft/invoices.paid/fields/assumed/tokens/1")]),
    ),
    "L5 an importer code no longer given, no importer assumption": (
        replace(OPEN, paid=(*PAID, "unknown"), assumed=None, missing_codes={"NA": U, "unknown": U}),
        replace(NEXT, assumed=None, missing_codes=ONE),
        ((_set("assumed", OPERATOR),),),
        ("published", _reads("no", "UNKNOWN", "plain")),
    ),
    "L6 the operator had made the spelling a value": (
        replace(OPEN, assumed=None, missing_codes=BOTH),
        replace(NEXT, assumed=None, missing_codes=ONE),
        ((_set("missing_codes", ONE), _set("assumed", OPERATOR)),),
        ("published", _reads("no", "UNKNOWN", "plain")),
    ),
    "L7 the importer's proposed assumption dropped while its codes shrink": (
        *L7,
        ((_set("permissible_values", PERMISSIBLE),),),
        (
            ("asked", {"permissible_values"}),
            "published",
            _reads("maybe", "UNKNOWN", "maybe"),
        ),
    ),
    "L7, the curation it fails against removed": (
        *L7,
        ((_set("permissible_values", PERMISSIBLE),), (_remove("permissible_values"),)),
        ("published", _reads("maybe", "UNKNOWN", "maybe")),
    ),
    "P2 the importer's proposed assumption dropped by its own identifier": (
        *P2,
        (),
        ("refused", [(AT_ASSUMED, "2")]),
    ),
    "P2, the importer's assumption removed: the importer proposes it again": (
        *P2,
        ((_remove("assumed"),),),
        ("refused", [(AT_ASSUMED, "1")]),
    ),
    "P3 a stored token the importer moves into its codes, against the operator's codes": (
        *P3,
        ((_set("missing_codes", ONE),),),
        (("asked", {"missing_codes"}), "published", _reads("no", "plain", "UNKNOWN")),
    ),
    "P3, moved into the operator's codes by hand": (
        *P3,
        ((_set("missing_codes", ONE),), (_set("missing_codes", BOTH), _set("assumed", OPERATOR))),
        (("asked", {"missing_codes"}), "published", _reads("no", "plain", "UNKNOWN")),
    ),
    "the operator's codes, which the importer moves into its tokens (D241(b))": (
        replace(OPEN, assumed=None, missing_codes=ONE),
        replace(NEXT, assumed=_assumed("", "NA", "n.a."), missing_codes=None),
        ((_set("missing_codes", BOTH),),),
        (("asked", {"missing_codes"}), "published", _reads("no", "no", "no")),
    ),
    "the importer simply stops giving a code": (
        replace(OPEN, assumed=None, missing_codes=ONE),
        replace(NEXT, assumed=None, missing_codes=None),
        ((_set("assumed", OPERATOR),),),
        ("published", _reads("no", "plain", "plain")),
    ),
    "the importer drops the blank from its tokens into empty": (
        replace(OPEN, status="proposed"),
        replace(NEXT, status="proposed", missing_codes=BOTH),
        (),
        ("published", _reads("UNKNOWN", "UNKNOWN", "UNKNOWN")),
    ),
    "L1 under a record filter: the rule refuses before the gate": (
        replace(L1[0], record_filter=("no", "yes")),
        replace(L1[1], record_filter=("no", "yes")),
        ((_set("assumed", OPERATOR),),),
        (("asked", {"assumed"}), "published", _reads("no", "UNKNOWN", "no")),
    ),
    "NO_CHANGE cannot reach the rule": (
        *L1[:1],
        L1[0],
        ((_set("assumed", OPERATOR),),),
        ("NO_CHANGE",),
    ),
}
"""Each case: the first import, the second, the sessions between them, and the outcome."""


@pytest.mark.parametrize("case", sorted(PINNED))
def test_a_re_import_keeps_a_no_value_spelling_no_value(world: World, case: str) -> None:
    first, second, sessions, expected = PINNED[case]
    assert _ledger(world, first, second, *sessions) == expected


def test_the_codes_that_are_asserted_again_hold_once_they_are_kept(world: World) -> None:
    """As the refusal says, for a field that the importer infers otherwise (D241, D482)."""
    first, second = L1
    world.publish("ledger", first.write(), registry=REGISTRY, pack="ledger")
    world.curate("ledger", _set("assumed", OPERATOR), _set("missing_codes", BOTH))
    with pytest.raises(ImportRefused) as asked:
        reimport(world, second)
    latest = world.store.latest("ledger")
    assert latest is not None
    kept = keeping([each.model_dump(mode="json") for each in asked.value.refusals])
    assert kept["keeps"] == {COLUMN: ["/fields/assumed", "/fields/missing_codes"]}
    reimport(world, second, **kept, expected=latest.manifest)
    assert _reading(world, "ledger", COLUMN) == _reads("no", "UNKNOWN", "UNKNOWN")


def test_a_first_import_of_the_dropped_proposal_refuses(world: World) -> None:
    """P2's file, imported first, refuses its proposed assumption as the re-import does (a first
    import's path names the descriptor by its position)."""
    with pytest.raises(ImportRefused) as refused:
        world.publish("ledger", P2[1].write(), registry=REGISTRY, pack="ledger")
    assert {(str(r.code), r.path) for r in refused.value.refusals} == {
        ("INVALID_VALUE", "/8/fields/assumed")
    }


def _csv(cells: Sequence[str]) -> dict[str, bytes]:
    lines = ["id,v", *(f"{n},{cell}" for n, cell in enumerate(cells))]
    return {"t.csv": ("\n".join(lines) + "\n").encode()}


CELLS = ["a", "b", "a", "b", "", "NA", "unknown", "a", "b", "a"]
CORE: dict[str, tuple[list[str], list[str], tuple[tuple[dict[str, JsonValue], ...], ...], Any]] = {
    "K1 a conventional code no longer occurs, under the operator's assumption": (
        CELLS,
        [cell if cell != "unknown" else "a" for cell in CELLS],
        (
            (
                _set("datatype", "category", "t.v"),
                _set("assumed", {"value": "a", "tokens": [""]}, "t.v"),
            ),
        ),
        ("published", _reads("a", "UNKNOWN", "plain")),
    ),
    "K2 an operator's codes over which the importer reads a new one (D241(b))": (
        ["a", "b", "zz", "NA", "a", "b"],
        ["a", "b", "zz", "NA", "unknown", "a"],
        ((_set("missing_codes", {"NA": U, "zz": U}, "t.v"),),),
        (
            ("asked", {"missing_codes"}),
            "published",
            _reads("UNKNOWN", "UNKNOWN", "plain", unknown="UNKNOWN"),
        ),
    ),
}
"""The core's own CSV importer, which declares a code only where it occurs and never an
assumption: it reaches the rule only on a dataset a pack imported, so these carry."""


@pytest.mark.parametrize("case", sorted(CORE))
def test_the_core_importer_carries(world: World, case: str) -> None:
    first, second, sessions, expected = CORE[case]
    world.publish("d", _csv(first))
    got = _after(world, "d", "t.v", partial(world.reimport, "d", _csv(second)), sessions)
    assert got == expected


# --- A column new to the release, straight through ``carry_forward`` --------------------------

AT = "2026-01-01T00:00:00Z"
_ADAPTER: TypeAdapter[Descriptor] = TypeAdapter(Descriptor)


def _described(kind: str, id: str, fields: dict[str, Any], **statuses: str) -> Descriptor:
    entry = {"status": "imported", "by": "importer:test@1", "at": AT}
    curation: dict[str, Any] = {"/label": dict(entry, inferred=id)}
    curation.update(
        {
            f"/fields/{key}": dict(entry, status=statuses.get(key, "imported"), inferred=value)
            for key, value in fields.items()
        }
    )
    written = {"kind": kind, "id": id, "version": 1, "label": id, "fields": fields}
    return _ADAPTER.validate_python({**written, "curation": curation})


RELEASE = [
    _described("dataset", "dataset", {"name": "Test"}),
    _described("table", "t", {"role": "entity", "primary_key": ["id"]}),
    _described("column", "t.id", {"datatype": "string"}),
]
NEW = _described(
    "column",
    "t.v",
    {
        "datatype": "category",
        "identifier": True,
        "missing_codes": {"NA": U},
        "assumed": {"value": "no", "tokens": ["", "n.a."]},
    },
    assumed="proposed",
)
"""A column new to the release whose proposed assumption fails (an identifier carries none)."""


def test_a_new_column_s_dropped_assumption_refuses() -> None:
    with pytest.raises(CarryRefused) as refused:
        carry_forward(RELEASE, [], [*RELEASE, NEW])
    assert _refused(refused.value) == ("refused", [("/descriptors/t.v/fields/assumed", "1")])


def test_a_new_column_s_tombstoned_codes_stay_out() -> None:
    """The operator's tombstone keeps the codes out of a column new to the release: a spelling the
    merge reads as a plain value by the operator's removal is no hazard (the release before read
    it as one), and the carry publishes."""
    column = _described(
        "column", "t.v", {"datatype": "category", "missing_codes": {"NA": U, "n.a.": U}}
    )
    removed = Tombstone("t.v", "/fields/missing_codes", {"NA": U, "n.a.": U}, 1)
    carried = carry_forward(RELEASE, [removed], [*RELEASE, column])
    [merged] = [d for d in carried.descriptors if d.id == "t.v"]
    assert isinstance(merged, ColumnDescriptor)
    assert merged.fields.missing_codes is None


def test_each_column_is_refused() -> None:
    """Two columns new to the release, each with a dropped assumption: a refusal for each."""
    other = NEW.model_copy(update={"id": "t.w"})
    with pytest.raises(CarryRefused) as refused:
        carry_forward(RELEASE, [], [*RELEASE, NEW, other])
    assert _refused(refused.value) == (
        "refused",
        [("/descriptors/t.v/fields/assumed", "1"), ("/descriptors/t.w/fields/assumed", "1")],
    )


def _column(fields: dict[str, Any], **statuses: str) -> Descriptor:
    return _described("column", "t.v", {"datatype": "category", **fields}, **statuses)


TOKEN_A: dict[str, Any] = {"value": "v", "tokens": ["a"]}
CODE_A: dict[str, Any] = {"missing_codes": {"a": U}}
FIELD_TOMBSTONES: dict[str, tuple[Descriptor | None, Descriptor, Tombstone, tuple[Any, ...]]] = {
    "a tombstone keeps the importer's tokens out while its code goes": (
        _column(CODE_A),
        _column({"assumed": TOKEN_A}, assumed="proposed"),
        Tombstone("t.v", "/fields/assumed", TOKEN_A, 1),
        ("refused", [("/descriptors/t.v/fields/assumed", "1")]),
    ),
    "a tombstone of another inference stands too, and keeps the tokens out (D482)": (
        _column(CODE_A),
        _column({"assumed": TOKEN_A}, assumed="proposed"),
        Tombstone("t.v", "/fields/assumed", {"value": "v", "tokens": ["q"]}, 1),
        ("refused", [("/descriptors/t.v/fields/assumed", "1")]),
    ),
    "a tombstone keeps the importer's codes out while its token goes": (
        _column({"assumed": TOKEN_A}, assumed="proposed"),
        _column(CODE_A),
        Tombstone("t.v", "/fields/missing_codes", {"a": U}, 1),
        ("refused", [("/descriptors/t.v/fields/assumed", "1")]),
    ),
    "a standing tombstone of a column new to the release publishes nothing of it": (
        None,
        _column({"assumed": TOKEN_A}, assumed="proposed"),
        Tombstone(
            "t.v",
            "",
            {"/label": "t.v", "/fields/datatype": "category", "/fields/assumed": TOKEN_A},
            1,
        ),
        ("published", None, None),
    ),
}
"""Where a field tombstone keeps one field's inference out, the other field's move of a spelling
into it is refused (the operator removed the field, the importer's change is what moves the
spelling), whatever inference the tombstone holds, and a re-import asks for the removal; a column
tombstoned whole publishes nothing, so there is nothing to read (the column is new to the
release)."""


@pytest.mark.parametrize("case", sorted(FIELD_TOMBSTONES))
def test_a_field_tombstone_is_read(case: str) -> None:
    before, after, tombstone, expected = FIELD_TOMBSTONES[case]
    before_all = [*RELEASE, *([] if before is None else [before])]
    if expected[0] == "refused":
        with pytest.raises(CarryRefused) as refused:
            carry_forward(before_all, [tombstone], [*RELEASE, after])
        assert _refused(refused.value) == expected
        return
    carried = carry_forward(before_all, [tombstone], [*RELEASE, after])
    found = [d for d in carried.descriptors if d.id == "t.v"]
    if not found:
        assert expected == ("published", None, None)
        return
    [merged] = found
    assert isinstance(merged, ColumnDescriptor)
    tokens = None if merged.fields.assumed is None else merged.fields.assumed.tokens
    assert (
        "published",
        sorted(merged.fields.missing_codes or {}),
        tokens,
    ) == expected
