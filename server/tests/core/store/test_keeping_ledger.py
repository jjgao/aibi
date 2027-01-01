"""What an edit has in view is what the latest import inferred, wherever it stands between the
re-imports (SPEC D482): every history of four files and of an edit after each of the first two, of
a field and of a relationship.

**The oracle** (``Ledger``) keeps its own account, and reads no entry, no tombstone and nothing of
``keeping``: what the operator set or removed there, and what the last file had. A re-import asks
where the file has another thing than the last one, and than what is set; where something was
removed, only if the file has any. What a removal is of that no file had is nobody's (D240).

**The invariant**: after every re-import, the entry of what is set, and the tombstone of what was
removed, hold what this file has, or that it has nothing, agreed with, kept and unchanged alike.

Mutants: an entry that keeps an older inference, where the importer agrees, where it infers nothing
or where it began to; a tombstone that does; an edit that takes one that says nothing was inferred
for an inference; a relationship of which one field is set, moved by that field alone."""

import itertools
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import pytest
from pydantic import TypeAdapter
from tests.core.store.test_carry import (
    AT,
    column,
    coverage,
    dataset,
    described,
    relationship,
    table,
)

from aibi.core.schema.curation import Edit
from aibi.core.schema.descriptors import Descriptor
from aibi.core.store.carry import carry_forward
from aibi.core.store.edits import EditRefused, apply
from aibi.core.store.keeping import Settings
from aibi.core.store.tombstones import Tombstone

EDIT: TypeAdapter[Edit] = TypeAdapter(Edit)
Json = dict[str, Any]
FILES = (None, "p", "q")
"""What a file has of the field or of the relationship: the unit, or the parent."""


@dataclass
class Ledger:
    seen: str | None
    mine: str | None = None
    """What is set, or ``removed``."""

    @property
    def value(self) -> str | None:
        return None if self.mine == "removed" else self.mine or self.seen

    def edit(self, did: str) -> bool:
        """Whether a session takes it: what is not there is neither confirmed nor removed."""
        if did in ("confirm", "confirm a part", "remove"):
            if self.value is None:
                return False
            nobody = did == "remove" and self.seen is None
            self.mine = None if nobody else "removed" if did == "remove" else self.value
        elif did.startswith("put") and self.value == did.removeprefix("put "):
            return True  # What is put as it is changes nothing.
        elif did != "nothing":
            self.mine = did.removeprefix("put ")
        return did != "nothing"

    def asks(self, now: str | None) -> bool:
        if self.mine is None or now == self.seen:
            return False
        return now is not None if self.mine == "removed" else now != self.mine


def field(name: str, has: str | None) -> list[Descriptor]:
    return [column(f"p.{name}", "integer", **({"units": has} if has else {}))]


def edit_field(name: str, did: str) -> Json:
    of = {"descriptor": f"p.{name}"}
    if did == "confirm":
        return {"op": "confirm", **of, "pointers": ["/fields/units"]}
    if did == "remove":
        return {"op": "remove", **of, "pointer": "/fields/units"}
    return {"op": "set", **of, "pointer": "/fields/units", "value": did}


def related(name: str, has: str | None) -> list[Descriptor]:
    child = [table(name, ["id"], role="event"), column(f"{name}.id"), column(f"{name}.of")]
    return [*child, *([relationship(name, "of", has)] if has else [])]


def edit_relationship(name: str, did: str) -> Json:
    of = {"descriptor": f"rel:{name}.of"}
    if did == "remove":
        return {"op": "remove_descriptor", **of}
    if did == "confirm a part":
        return {"op": "confirm", **of, "pointers": ["/fields/child_columns"]}
    if did == "confirm":
        return {"op": "confirm", **of}
    link = relationship(name, "of", did.removeprefix("put "))
    written = link.model_dump(mode="json", exclude={"version", "curation"})
    return {"op": "put", "descriptor": written}


def read(kind: str, descriptors: Sequence[Descriptor]) -> dict[str, tuple[str | None, Json]]:
    """By name, what the release has, and the entry that says what was inferred."""
    found: dict[str, tuple[str | None, Json]] = {}
    for each in descriptors:
        written = each.model_dump(mode="json", exclude_unset=True)
        if kind == "field" and each.kind == "column":
            entry = written["curation"].get("/fields/units", {})
            found[each.id.removeprefix("p.")] = (written["fields"].get("units"), entry)
        elif kind == "relationship" and each.kind == "relationship":
            entry = written["curation"]["/fields/parent_table"]
            found[written["fields"]["child_table"]] = (written["fields"]["parent_table"], entry)
    return found


KINDS: dict[str, tuple[Callable[..., Any], Callable[..., Any], tuple[str, ...], str]] = {
    "field": (field, edit_field, ("nothing", "p", "z", "confirm", "remove"), "p.{}/fields/units"),
    "relationship": (
        related,
        edit_relationship,
        ("nothing", "put p", "confirm", "confirm a part", "remove"),
        "rel:{}.of",
    ),
}


@pytest.mark.parametrize("kept", [True, False], ids=["kept", "given up"])
@pytest.mark.parametrize("kind", KINDS)
def test_an_edit_has_what_the_latest_import_inferred_in_view(kind: str, kept: bool) -> None:
    make, edit, dids, where = KINDS[kind]
    histories = {
        f"n{index}": each
        for index, each in enumerate(
            itertools.product(itertools.product(FILES, repeat=4), itertools.product(dids, repeat=2))
        )
    }
    ledgers = {name: Ledger(files[0]) for name, (files, _) in histories.items()}

    def imported(step: int) -> list[Descriptor]:
        parents = [d for t in ("p", "q") for d in (table(t, ["id"]), column(f"{t}.id"))]
        made = (make(name, files[step]) for name, (files, _) in histories.items())
        return [dataset(), *parents, *itertools.chain(*made)]

    descriptors: Sequence[Descriptor] = imported(0)
    tombstones: Sequence[Tombstone] = ()
    asked = 0
    for step in range(3):
        taken = {
            name: edits[step]
            for name, (_, edits) in histories.items()
            if step < len(edits) and ledgers[name].edit(edits[step])
        }
        done = apply(
            descriptors,
            tombstones,
            [EDIT.validate_python(edit(name, did)) for name, did in taken.items()],
            by="operator:ada",
            at=AT,
            proposals={},
        )
        new = imported(step + 1)
        files = {name: files[step + 1] for name, (files, _) in histories.items()}
        asks = {where.format(name) for name, each in ledgers.items() if each.asks(files[name])}
        asked += len(asks)
        keeps = {at.partition("/")[0]: ["/fields/units", "all"] for at in asks if kept}
        settings = Settings(done.descriptors, done.tombstones, new, keeps=keeps)
        assert settings.moved == asks, step
        carried = carry_forward(
            *settings.over(done.descriptors, done.tombstones), new, settings.ends
        )
        descriptors, tombstones = carried.descriptors, carried.tombstones
        has = read(kind, descriptors)
        out = {each.descriptor + each.pointer: each for each in tombstones}
        for name, each in ledgers.items():
            if not kept and where.format(name) in asks:
                each.mine = None
            each.seen = files[name]
            value, entry = has.get(name, (None, {}))
            assert value == each.value, (histories[name], step)
            if each.mine == "removed":
                gone = out[where.format(name)]
                of = gone.inferred
                parent = of["/fields/parent_table"] if isinstance(of, dict) and of else of
                assert (parent if gone.infers else None) == each.seen, (histories[name], step)
            elif each.mine is not None:
                assert entry.get("inferred") == each.seen, (histories[name], step)
        assert not Settings(descriptors, tombstones, new).moved, "the same file asks nothing"
    assert asked > len(histories) // 3


OF = {
    "its own": "cov:c.p_id",
    "a field of the importer's": "cov:c.p_id/fields/parents",
    "a removal": "cov:c.p_id",
}
"""What an operator did with a coverage, and where that is asked about."""


@pytest.mark.parametrize("held", ["the importer's", "confirmed", "confirmed as it is now"])
@pytest.mark.parametrize("did", OF)
def test_a_coverage_is_moved_where_its_relationship_has_another_parent(did: str, held: str) -> None:
    """Whoever's the relationship is; and not where it changes in another field, or is the same, or
    where the release has the parent already that the importer has now."""

    def files(parent: str, **changed: Any) -> list[Descriptor]:
        rel = relationship("c", "p_id", parent)
        for name, value in changed.items():
            dumped = rel.model_dump(mode="json")
            dumped["fields"][name] = dumped["curation"][f"/fields/{name}"]["inferred"] = value
            rel = type(rel).model_validate(dumped)
        tables = [each for t in ("p", "q", "c") for each in (table(t, ["id"]), column(f"{t}.id"))]
        return [dataset(), *tables, column("c.p_id"), rel]

    cov, rel = coverage("rel:c.p_id"), "rel:c.p_id"
    put = cov.model_dump(mode="json", exclude={"version", "curation"})
    edits: list[Json] = {
        "its own": [{"op": "put", "descriptor": put}],
        "a field of the importer's": [
            {"op": "set", "descriptor": cov.id, "pointer": "/fields/parents", "value": "all"}
        ],
        "a removal": [{"op": "remove_descriptor", "descriptor": cov.id}],
    }[did]
    if held != "the importer's":
        edits.append({"op": "confirm", "descriptor": rel})
    if held == "confirmed as it is now":
        edits.append(
            {"op": "set", "descriptor": rel, "pointer": "/fields/parent_table", "value": "q"}
        )
    given = [] if did == "its own" else [cov]
    if did == "a field of the importer's":
        given = [described("coverage", cov.id, {"relationship": rel})]
    made = [EDIT.validate_python(each) for each in edits]
    done = apply([*files("p"), *given], [], made, by="operator:ada", at=AT, proposals={})

    def moved(new: list[Descriptor]) -> set[str]:
        return Settings(done.descriptors, done.tombstones, [*new, *given]).moved

    at = OF[did]
    assert moved(files("p")) == set()
    assert at not in moved(files("p", cardinality="one-to-one"))
    assert at in moved(files("p", parent_columns=["code"])), "another key of the same table"
    assert (at in moved(files("q"))) == (held != "confirmed as it is now")


def test_what_a_session_takes_is_what_the_ledger_takes() -> None:
    """A field that is not there is neither confirmed nor removed."""
    for did in ("confirm", "remove"):
        made = [EDIT.validate_python(edit_field("x", did))]
        with pytest.raises(EditRefused):
            apply(field("x", None), [], made, by="operator:ada", at=AT, proposals={})
