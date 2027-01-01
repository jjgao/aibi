"""A declared assumption across a re-import (SPEC D239, D241, D450), through the real
``reimport_dataset``, with the ledger's test-only pack, which infers ``assumed`` as a pack's
importer would (``tests.core.ledger``; the core's own importer never infers it, so the carry grid
reaches only an operator's).

Each case is a first import, an optional session, and a re-import; its outcome is what the
re-import reported for ``invoices.paid``'s ``assumed`` (value and status), after the fields that it
asked for and that were given up (D482), if any; or the refusal. The
cross-field cases change another field the admission reads (``datatype``, ``missing_codes``,
``identifier``, ``permissible_values``, the record filter) beside the assumption, so that the
refused combinations and their remedy (D241) are pinned, every refusal at ``/fields/assumed``; an
operator's assumption that the new data does not allow is asked for instead.
"""

from collections.abc import Iterator, Mapping
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from pydantic import JsonValue
from tests.core.catalog.world import World, ticking_clock
from tests.core.importers.asking import given_up
from tests.core.ledger import ASSUMED, PAID, REGISTRY, Ledger

from aibi.core.importers.errors import ImportRefused
from aibi.core.importers.run import reimport_dataset
from aibi.core.schema.limits import ImportLimits
from aibi.core.schema.pack_api import ImportOptions
from aibi.core.store.edits import EditRefused
from aibi.core.store.store import Store

COLUMN = "invoices.paid"
OPEN = Ledger(record_filter=None)
"""The ledger without the record filter, whose values an assumption's change would leave."""
NEXT = replace(OPEN, paid=(*PAID[:-1], "no"))
"""The next file: one cell other, so that no re-import is ``NO_CHANGE``."""


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    (tmp_path / "imports").mkdir()
    found = World(tmp_path, Store(tmp_path / "data", clock=ticking_clock()))
    yield found
    found.store.close()


def reimport(world: World, ledger: Ledger, **answer: Any) -> Any:
    source, confinement = world._source("ledger", ledger.write())
    options = ImportOptions(
        dataset="ledger", reader=confinement, limits=ImportLimits(), at=world.store.now()
    )
    return reimport_dataset(
        world.store, source, options, "operator:Ada", registry=REGISTRY, pack="ledger", **answer
    )


def paid(world: World) -> tuple[JsonValue, JsonValue]:
    latest = world.store.latest("ledger")
    assert latest is not None
    [column] = [d for d in world.store.descriptors(latest.manifest) if d.id == COLUMN]
    dumped = column.model_dump(mode="json")
    entry = dumped["curation"].get("/fields/assumed")
    return dumped["fields"].get("assumed"), None if entry is None else entry["status"]


def outcome(
    world: World,
    first: Ledger,
    second: Ledger,
    *edits: Mapping[str, JsonValue],
) -> Any:
    world.publish("ledger", first.write(), registry=REGISTRY, pack="ledger")
    if edits:
        try:
            world.curate("ledger", *edits)
        except EditRefused as refused:
            return ("refused", "curation", [(str(r.code), r.path) for r in refused.refusals])
    try:
        _, ended = given_up(world.store, "ledger", partial(reimport, world, second))
    except ImportRefused as refused:
        own = [r for r in refused.refusals if str(r.code) != "CURATION_MOVED"]
        return ("refused", "reimport", [(str(r.code), r.path) for r in own])
    asked = [("asked", ended[COLUMN])] if ended else []
    return (*asked, "published", *paid(world))


def _set(field: str, value: JsonValue) -> dict[str, JsonValue]:
    return {"op": "set", "descriptor": COLUMN, "pointer": f"/fields/{field}", "value": value}


AT_ASSUMED = "/descriptors/invoices.paid/fields/assumed"
IN_DRAFT = "/draft/invoices.paid/fields/assumed"
TOKENS = {"value": "no", "tokens": [""]}

CASES: dict[str, tuple[Ledger, Ledger, tuple[dict[str, JsonValue], ...], Any]] = {
    "equal": (OPEN, NEXT, (), ("published", ASSUMED, "imported")),
    "different": (
        OPEN, replace(OPEN, assumed=TOKENS), (), ("published", TOKENS, "imported"),
    ),
    "new": (replace(OPEN, assumed=None), OPEN, (), ("published", ASSUMED, "imported")),
    "gone": (OPEN, replace(OPEN, assumed=None), (), ("published", None, None)),
    "asserted over an inference, different": (
        OPEN, replace(NEXT, assumed=TOKENS), (_set("assumed", {"value": "yes", "tokens": [""]}),),
        (("asked", {"assumed"}), "published", TOKENS, "imported"),
    ),
    "asserted, no inference": (
        replace(OPEN, assumed=None), replace(NEXT, assumed=None), (_set("assumed", TOKENS),),
        ("published", TOKENS, "asserted"),
    ),
    "imported, and a new missing code that is a token": (
        OPEN, replace(OPEN, missing_codes={"NA": "UNKNOWN", "n.a.": "UNKNOWN"}), (),
        ("refused", "reimport", [("INVALID_VALUE", f"{AT_ASSUMED}/tokens/1")]),
    ),
    "asserted, and a new missing code that is a token": (
        replace(OPEN, assumed=None),
        replace(OPEN, assumed=None, missing_codes={"NA": "UNKNOWN", "n.a.": "UNKNOWN"}),
        (_set("assumed", dict(ASSUMED)),),
        (("asked", {"assumed"}), "published", None, None),
    ),
    "asserted, and a new datatype": (
        replace(OPEN, assumed=None),
        replace(OPEN, assumed=None, datatype="string", permissible=None),
        (_set("assumed", TOKENS),),
        (("asked", {"assumed"}), "published", None, None),
    ),
    "imported, and a new identifier": (
        OPEN, replace(OPEN, identifier=True), (),
        ("refused", "reimport", [("INVALID_VALUE", AT_ASSUMED)]),
    ),
    "proposed, and a new missing code that is a token": (
        replace(OPEN, status="proposed"),
        replace(OPEN, status="proposed", missing_codes={"NA": "UNKNOWN", "n.a.": "UNKNOWN"}),
        (), ("published", None, None),
    ),
    "imported, and an operator's missing code that is a token": (
        OPEN, OPEN, (_set("missing_codes", {"NA": "UNKNOWN", "n.a.": "UNKNOWN"}),),
        ("refused", "curation", [("INVALID_VALUE", f"{IN_DRAFT}/tokens/1")]),
    ),
    "imported, and an operator's permissible values without the value": (
        OPEN, OPEN, (_set("permissible_values", {"values": [{"value": "yes"}]}),),
        ("refused", "curation", [("INVALID_VALUE", f"{IN_DRAFT}/value")]),
    ),
    "imported, and the record filter without the value": (
        Ledger(), Ledger(record_filter=("yes",)), (),
        ("refused", "reimport", [("INVALID_VALUE", f"{AT_ASSUMED}/value")]),
    ),
}  # fmt: skip
"""Each case: the first import, the second, the session's edits between them, and the outcome."""


def test_an_identifier_is_asked_for_where_an_assumption_comes(world: World) -> None:
    """The two do not go together (D450), so the refusal does not say to set one."""
    world.publish("ledger", replace(OPEN, assumed=None).write(), registry=REGISTRY, pack="ledger")
    world.curate("ledger", _set("identifier", True))
    with pytest.raises(ImportRefused) as raised:
        reimport(world, OPEN)
    [listed, refusal] = raised.value.refusals
    said = "".join(getattr(part, "text", "") for part in listed.message)
    assert (listed.code, listed.path) == ("CURATION_MOVED", None)
    assert (refusal.code, refusal.path) == ("INVALID_VALUE", AT_ASSUMED)
    assert "set identifier" not in said


@pytest.mark.parametrize("case", sorted(CASES))
def test_an_assumption_across_a_re_import(world: World, case: str) -> None:
    first, second, edits, expected = CASES[case]
    assert outcome(world, first, second, *edits) == expected
