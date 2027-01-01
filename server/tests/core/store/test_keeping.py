"""What is asked for of what an operator set (``store.keeping``, SPEC D482): whatever is moved, on
every field that the models have, and nothing else; and what a kept one comes to.

**The domain** of ``test_what_is_moved``: each field of the models of each kind, whatever its type,
an extension's member and a field that no model has, by what the operator did (``DID``), by what
the importer inferred there before, and by what it infers now. **The oracle** is the rule in a
line: the inference is another, and what is set is not what is inferred now; only the fields that
``curated.ALIKE`` lists, the ``withhold_under_k`` of a table and the dataset are left out.

Mutants: any field, or a kind, left out; a removal, or a value that is not over an inference; what
agrees asked for as moved, or not named where a release does not hold; an inference that is gone, or
new, taken for the same; a kept inference not recorded, or that of another field."""

import itertools
from collections.abc import Iterator, Sequence
from dataclasses import replace
from types import SimpleNamespace
from typing import Any, cast

import pytest
from pydantic import TypeAdapter
from tests.core.store.test_carry import (
    AT,
    IMPORTER,
    OPERATOR,
    asserted,
    column,
    coverage,
    described,
    relationship,
    release,
    table,
)

from aibi.core.schema.descriptors import (
    ColumnFields,
    CoverageFields,
    Descriptor,
    EndpointFields,
    RelationshipFields,
    TableFields,
)
from aibi.core.schema.output import DataSegment, TextSegment, text
from aibi.core.schema.pack_api import ImportResult
from aibi.core.schema.refusals import Refusal
from aibi.core.store.build import Layout
from aibi.core.store.carry import carry_forward
from aibi.core.store.curated import ALIKE, followed
from aibi.core.store.keeping import Settings, asked, read_digest
from aibi.core.store.sources import RawSource, TextSource
from aibi.core.store.tombstones import Tombstone

MODELS: dict[str, tuple[str, type[Any]]] = {
    "table": ("p", TableFields),
    "column": ("p.age", ColumnFields),
    "relationship": ("rel:c.p_id", RelationshipFields),
    "coverage": ("cov:c.p_id", CoverageFields),
    "endpoint": ("ep:os", EndpointFields),
}
OF = [
    *(
        (kind, f"/fields/{name}")
        for kind, (_, model) in MODELS.items()
        for name in model.model_fields
        if name != "withhold_under_k"
    ),
    *((kind, at) for kind in MODELS for at in ("/extensions/x/y", "/fields/new", "/definition")),
]
DID = ("set", "removed", "nothing")
LINKED = {"table": "listed", "parent_columns": {"id": "p_id"}}
VALUES: dict[str, list[Any]] = {
    "table.grain": ["One.", "Two.", "Three."],
    "table.role": ["entity", "event", "link"],
    "table.primary_key": [["id"], ["age"], ["age", "id"]],
    "table.maps_to": [{"concept": f"x:{each}"} for each in "abc"],
    "table.time_origin": ["x:a", "x:b", "x:c"],
    "table.source": [{"kind": "file", "name": n, "original_name": f"{n}.csv"} for n in "abc"],
    "column.datatype": ["integer", "string", "category"],
    "column.units": ["d", "a", "1"],
    "column.range": [{"min": 0, "max": each} for each in (1, 2, 3)],
    "column.permissible_values": [{"values": [{"value": each}]} for each in "abc"],
    "column.missing_codes": [{"NA": "UNKNOWN"}, {"NA": "NOT_APPLICABLE"}, {"-": "UNKNOWN"}],
    "column.identifier": [True, False, True],
    "column.concepts": [
        [{"system": "S", "code": each, "label": "L", "relation": "exact"}] for each in "abc"
    ],
    "column.maps_to": [{"concept": f"x:{each}"} for each in "abc"],
    "column.derived": [{"op": "value_map", "input": "id", "map": {"a": each}} for each in "abc"],
    "column.list_syntax": [{"format": "delimited", "delimiter": each} for each in ";|/"],
    "column.completeness": ["complete", "partial", "unknown"],
    "column.source": [{"original_name": each} for each in "abc"],
    "column.absent": [["a"], ["b"], ["c"]],
    "column.assumed": [{"value": "x", "tokens": [each]} for each in "abc"],
    "relationship.child_table": ["c", "p", "q"],
    "relationship.child_columns": [["p_id"], ["id"], ["other"]],
    "relationship.parent_table": ["p", "c", "q"],
    "relationship.parent_columns": [["id"], ["age"], ["other"]],
    "relationship.cardinality": ["many-to-one", "one-to-one", "many-to-one"],
    "relationship.role": ["a", "b", "c"],
    "coverage.relationship": ["rel:c.p_id", "rel:c.id", "rel:p.id"],
    "coverage.parents": ["all", LINKED, {**LINKED, "table": "other"}],
    "coverage.record_filter": [{"kind": [each]} for each in "abc"],
    "coverage.parent_scope": [
        {"kind": "value", "column": "p.age", "op": ">", "value": each} for each in (1, 2, 3)
    ],
    "endpoint.table": ["p", "c", "q"],
    "endpoint.time_column": ["age", "id", "other"],
    "endpoint.status_column": ["age", "id", "other"],
    "endpoint.event_coding": [{"event": [each], "censored": ["0"]} for each in "abc"],
    "endpoint.time_origin": ["x:a", "x:b", "x:c"],
    "endpoint.entry": ["at_origin", {"column": "age"}, {"column": "id"}],
    "endpoint.maps_to": [{"concept": f"x:{each}"} for each in "abc"],
}
"""Three values of each field that a model has: a field that is new fails until it is here."""
ENDPOINT = described("endpoint", "ep:os", {"table": "p", "time_column": "age"})
RELEASE = release(coverage("rel:c.p_id"), ENDPOINT)


def _with(item: Descriptor, at: str, value: Any, entry: dict[str, Any] | None) -> Descriptor:
    """The descriptor with a value at a field, and nothing else that its model wants with it."""
    [_, member, name, *rest] = [*at.split("/"), ""]
    curation = {each: one for each, one in item.curation.items() if each != at}
    if entry is not None:
        given = {"status": "asserted", "at": AT, **entry}
        by = OPERATOR if given["status"] == "asserted" else IMPORTER
        curation[at] = type(item.curation["/label"]).model_validate({"by": by, **given})
    said: dict[str, Any] = {"curation": curation}
    model = MODELS[item.kind][1]
    field = model.model_fields.get(name) if member == "fields" else None
    if field is not None and (value is not None or not field.is_required()):
        typed = TypeAdapter(field.annotation).validate_python(value)
        said["fields"] = item.fields.model_copy(update={name: typed})
    elif member == "extensions":
        said["extensions"] = {} if value is None else {name: {rest[0]: value}}
    elif member != "fields":
        said[member] = value
    return item.model_copy(update=said)


def _cases(kind: str) -> Iterator[tuple[str, str, Any, Any, Any]]:
    for of, at in OF:
        if of != kind:
            continue
        values = VALUES.get(f"{kind}.{at.removeprefix('/fields/')}", ["a", "b", "c"])
        says = (None, *values[:2])
        for did, before, now in itertools.product(DID, says, says):
            if did == "removed" and before is None:
                continue  # Nothing was there to remove.
            if did == "set" and at == "/fields/new":
                continue  # A field that no model has holds no value.
            for value in values if did == "set" else (None,):
                yield at, did, before, now, value


@pytest.mark.parametrize("kind", MODELS)
def test_what_is_moved(kind: str) -> None:
    identifier, _ = MODELS[kind]
    seen: set[bool] = set()
    for at, did, before, now, value in _cases(kind):
        [item] = [each for each in RELEASE if each.id == identifier]
        held = {} if before is None else {"inferred": before}
        was = _with(item, at, value, held if did == "set" else None)
        says = _with(
            item, at, now, None if now is None else {"inferred": now, "status": "proposed"}
        )
        tombstones = [Tombstone(identifier, at, before, 1)] if did == "removed" else []
        rest = [each for each in RELEASE if each.id != identifier]
        settings = Settings([was, *rest], tombstones, [says, *rest])
        # Of a removal there is nothing to ask where nothing is inferred: the field stays out.
        moved = did != "nothing" and at not in ALIKE[kind] and before != now
        moved &= now is not None if did == "removed" else value != now
        if at == "/fields/source" and did == "set":
            # What they left as it was follows the file.
            moved &= before is None or now is None or followed(at, value, before, now) != now
        place = identifier if kind == "relationship" else identifier + at
        assert settings.moved == ({place} if moved else set()), (at, did, before, now, value)
        assert settings.ends == settings.moved
        seen.add(moved)
    assert seen == {True, False}


def test_every_kind_is_in_the_domain() -> None:
    assert MODELS.keys() == ALIKE.keys()


OTHER = {"rel:c.p_id": "q", "cov:c.p_id": "rel:c.id", "ep:os": "c"}
"""Another value of the first field of each."""


@pytest.mark.parametrize("identifier", ["rel:c.p_id", "cov:c.p_id", "ep:os"])
@pytest.mark.parametrize("did", ["set", "removed", "own"])
def test_what_the_importer_proposes_or_no_more_is_moved_whole(identifier: str, did: str) -> None:
    [item] = [each for each in RELEASE if each.id == identifier]
    rest = [each for each in RELEASE if each.id != identifier]
    inferred = {at: entry.inferred for at, entry in item.curation.items()}
    first = next(each for each in item.curation if each != "/label")
    if did == "set":
        was = asserted(item, first)
        assert Settings([was, *rest], [], [*rest, item]).moved == set()
        assert Settings([was, *rest], [], rest).moved == {identifier}
        return
    if did == "own":
        for each in (True, False):
            own = _with(item, first, OTHER[identifier], {}) if each else item
            entries = {at: e.model_copy() for at, e in own.curation.items()}
            for entry in entries.values():
                entry.model_fields_set.discard("inferred")
            own = own.model_copy(update={"curation": entries})
            moved = Settings([own, *rest], [], [*rest, item]).moved
            assert moved == {*([identifier] if each else [])}
            assert Settings([own, *rest], [], rest).moved == set(), "it is the operator's own"
        return
    for other, moved in (({}, False), ({first: "another"}, True), ({"/label": "x"}, False)):
        tombstone = Tombstone(identifier, "", {**inferred, **other}, 1)
        settings = Settings(rest, [tombstone], [*rest, item])
        assert settings.moved == ({identifier} if moved else set())
        assert Settings(rest, [tombstone], rest).moved == set()
    less = {at: value for at, value in inferred.items() if at != first}
    tombstone = Tombstone(identifier, "", less, 1)
    assert Settings(rest, [tombstone], [*rest, item]).moved == {identifier}, "a field came new"
    tombstone = Tombstone(identifier, "", {**inferred, "/fields/more": "x"}, 1)
    assert Settings(rest, [tombstone], [*rest, item]).moved == {identifier}, "and one went"
    tombstone = replace(tombstone, infers=False)
    assert Settings(rest, [tombstone], [*rest, item]).moved == {identifier}, "it came new"


def _kept(
    before: list[Descriptor], tombstones: list[Tombstone], imported: list[Descriptor], *at: str
) -> tuple[dict[str, Any], tuple[Tombstone, ...]]:
    """What a re-import has that keeps ``at``: held to ask nothing again of the same inference,
    and once more where the importer infers what it did before."""
    keeps = {each.partition("/")[0]: ["/" + each.partition("/")[2]] for each in at if "/" in each}
    keeps |= {each: ["all"] for each in at if "/" not in each}
    settings = Settings(before, tombstones, imported, keeps=keeps)
    assert settings.moved == settings.kept == {*at}
    carried = carry_forward(*settings.over(before, tombstones), imported, settings.ends)
    assert not settings.lost(carried.descriptors, carried.tombstones)
    again = Settings(carried.descriptors, carried.tombstones, imported)
    assert again.moved == set(), "asked of the same inference again"
    twice = carry_forward(*again.over(carried.descriptors, carried.tombstones), imported)
    assert (twice.descriptors, twice.tombstones, twice.changes) == (
        carried.descriptors,
        carried.tombstones,
        (),
    )
    return {each.id: each for each in carried.descriptors}, carried.tombstones


def test_a_kept_value_holds_the_new_inference() -> None:
    now = release(age="string")
    was = release(age="integer")
    held = [asserted(each, "/fields/datatype") if each.id == "p.age" else each for each in was]
    found, _ = _kept(held, [], now, "p.age/fields/datatype")
    entry = found["p.age"].curation["/fields/datatype"]
    assert (found["p.age"].fields.datatype, entry.status) == ("integer", "asserted")
    assert entry.inferred == "string"
    assert Settings([*found.values()], [], was).moved == set(), "it is what is inferred again"
    assert Settings([*found.values()], [], release(age="date")).moved == {"p.age/fields/datatype"}


def test_a_value_that_is_kept_over_nothing_is_the_operator_s_own() -> None:
    [age] = [each for each in release() if each.id == "p.age"]
    rest = [each for each in release() if each.id != "p.age"]
    now = [*rest, described("column", "p.age", {})]
    found, _ = _kept([*rest, asserted(age, "/fields/datatype")], [], now, "p.age/fields/datatype")
    entry = found["p.age"].curation["/fields/datatype"]
    assert found["p.age"].fields.datatype == "integer"
    assert "inferred" not in entry.model_fields_set
    assert Settings([*found.values()], [], release(age="date")).moved == {"p.age/fields/datatype"}


def test_a_kept_removal_holds_the_new_inference() -> None:
    was = [described("column", "p.age", {}), *(e for e in release() if e.id != "p.age")]
    tombstone = Tombstone("p.age", "/fields/datatype", "integer", 1)
    found, [stands] = _kept(was, [tombstone], release(age="string"), "p.age/fields/datatype")
    assert found["p.age"].fields.datatype is None
    assert stands.inferred == "string"


def test_a_relationship_is_kept_whole() -> None:
    """With what the importer says of it now where it says anything, and without what is new: a
    field that they did not have there is none that they kept."""
    was = release()
    [link] = [each for each in was if each.id == "rel:c.p_id"]
    rest = [each for each in was if each.id != "rel:c.p_id"]
    other = described(
        "relationship",
        link.id,
        {**link.fields.model_dump(exclude_unset=True), "cardinality": "one-to-one"},
    )
    other = _with(other, "/definition", "x", {"status": "proposed", "inferred": "x"})
    held = asserted(link, "/fields/cardinality")
    found, [tombstone] = _kept([*rest, held], [], [*rest, other], link.id)
    assert found[link.id].fields.model_dump() == link.fields.model_dump()
    assert found[link.id].curation["/fields/cardinality"].inferred == "one-to-one"
    assert (tombstone.key, tombstone.inferred, tombstone.infers) == (
        (link.id, "/definition"),
        "x",
        True,
    )
    mine = Tombstone(link.id, "/definition", "w", 7)
    _, [stands] = _kept([*rest, held], [mine], [*rest, other], link.id)
    assert (stands.inferred, stands.version) == ("x", 7), "a field that they removed before"
    found, _ = _kept([*rest, held], [], rest, link.id)
    assert found[link.id].fields == link.fields
    assert all("inferred" not in e.model_fields_set for e in found[link.id].curation.values())
    removed = Tombstone(link.id, "", {"/fields/cardinality": "many-to-one"}, 1)
    found, [stands] = _kept(rest, [removed], [*rest, other], link.id)
    assert link.id not in found
    assert isinstance(stands.inferred, dict)
    assert stands.inferred["/fields/cardinality"] == "one-to-one"


def test_what_is_kept_of_a_source_follows_the_file() -> None:
    def of(name: str = "Age", says: str = "x") -> list[Descriptor]:
        source = {"original_name": name, "metadata": {"m": says}}
        own = described("column", "p.age", {"datatype": "integer", "source": source})
        return [own if each.id == "p.age" else each for each in release()]

    mine = {"original_name": "Years", "metadata": {"m": "x"}}
    held = [asserted(e, "/fields/source", mine) if e.id == "p.age" else e for e in of()]
    assert Settings(held, [], of(says="y")).moved == set(), "they did not say another there"
    found, _ = _kept(held, [], of("AGE", "y"), "p.age/fields/source")
    source = found["p.age"].fields.source
    assert (source.original_name, source.metadata) == ("Years", {"m": "y"})


def test_what_the_importer_owns_is_not_kept() -> None:
    held = [asserted(e, "/fields/primary_key", ["age"]) if e.id == "p" else e for e in release()]
    imported = [table("p", ["id", "age"]) if e.id == "p" else e for e in release()]
    at = "p/fields/primary_key"
    keeps = {"p": ["/fields/primary_key"]}
    assert Settings(held, [], imported, keeps=keeps).ends == set()
    settings = Settings(held, [], imported, [at], keeps)
    assert (settings.moved, settings.ends, settings.names) == (set(), set(), set())
    assert settings.falls(settings.set[at])


def _named(refusal: Refusal) -> dict[str, list[str]]:
    """What the ``alternatives`` name, by the text before it."""
    found: dict[str, list[str]] = {}
    for each in refusal.alternatives:
        if isinstance(each, TextSegment):
            found[each.text] = []
        else:
            found[[*found][-1]].append(each.data)
    return found


def _said(refusal: Refusal) -> str:
    return "".join(e.text if isinstance(e, TextSegment) else e.data for e in refusal.message)


OWN = {
    "p.age": {"/fields/units": "year", "/fields/range": {"min": 0, "max": 1}},
    "p": {"/fields/role": "event"},
    "rel:c.p_id": {"/fields/cardinality": "one-to-one"},
}


def _own(imported: Sequence[Descriptor]) -> list[Descriptor]:
    """``imported`` with ``OWN`` set in it."""
    held = [*imported]
    for of, fields in OWN.items():
        for at, value in fields.items():
            held = [asserted(e, at, value) if e.id == of else e for e in held]
    return held


def test_what_a_request_gives_up_is_taken_out_once_and_by_its_name() -> None:
    """All of what ends whole; of another id ``all`` is no name, so nothing of it is lost."""
    given = {"p.age": ["all"], "rel:c.p_id": ["all"], "p": ["/fields/role"]}
    settings = Settings(_own(release()), [], release(), ["p/fields/role"], gives=given)
    assert settings.take_out()
    assert settings.ends == settings.given == {"rel:c.p_id"}, "nor is there any of the importer's"
    assert not settings.take_out()
    assert settings.given == {"rel:c.p_id"}, "and what was, still is"
    assert not Settings(_own(release()), [], release()).take_out()


def test_a_release_does_not_hold_where_something_fell_that_nobody_gave_up() -> None:
    """Not where that is moved, or the importer's own; the relationship by its whole name."""
    held, now = _own(release()), release()
    left = {"p.age": ["/fields/units", "/fields/range"], "rel:c.p_id": ["all"]}

    def fell(owned: Sequence[str] = (), **gives: list[str]) -> bool:
        named = {{"rel": "rel:c.p_id", "age": "p.age"}[at]: of for at, of in gives.items()}
        settings = Settings(held, [], now, owned, gives=named)
        found = settings.fell(settings.lost(now, []))
        assert found in (None, []), "it says no reason"
        return found is not None

    mine = ("p/fields/role",)
    ages, rel = left["p.age"], left["rel:c.p_id"]
    assert not fell(mine, age=ages, rel=rel)
    assert fell((), age=ages, rel=rel)
    assert fell(mine, age=ages[:1], rel=rel)
    assert fell(mine, age=["all"], rel=rel), "it is no name of what ends by field"
    assert fell(mine, age=ages)
    other = [described("table", "p", {"role": "link"}) if e.id == "p" else e for e in now]
    settings = Settings(held, [], other, gives=left)
    assert settings.moved == {"p/fields/role"}
    assert settings.fell(settings.lost(other, [])) is None


def test_all_else_that_is_set_is_named_whatever_it_is_and_no_cause() -> None:
    """Also what the importer says too, a removal, and what is on another table: what a refusal is
    at, or what that is about in either release, is first. Neither what is moved, which its own
    question names, nor what is the importer's own; and what was given up is last."""
    [age] = [each for each in release() if each.id == "p.age"]
    held = [asserted(e, "/fields/datatype") if e.id == "p.age" else e for e in _own(release())]
    removed = Tombstone("c.p_id", "/fields/units", "x", 1)
    moved = [asserted(e, "/fields/identifier", True) if e.id == "c.p_id" else e for e in held]
    other = {"datatype": "string", "identifier": False}
    now = [described("column", "c.p_id", other) if e.id == "c.p_id" else e for e in release()]
    path = "/descriptors/rel:c.p_id/fields/child_columns"
    refusal = Refusal(code="DANGLING_REFERENCE", path=path, message=[text("no")])
    settings = Settings(moved, [removed], now, ["p.age/fields/range"], gives={age.id: ["x"]})
    assert settings.moved == {"c.p_id/fields/identifier"}
    [first, last] = asked(settings, [], settings.out(), now, "sha256:x", "sha256:y", [refusal])
    assert (first.path, last.path) == ("/descriptors/c.p_id", None)
    every = [
        *("c.p_id/fields/units", "p/fields/role", "rel:c.p_id"),
        *("p.age/fields/datatype", "p.age/fields/units"),
    ]
    assert _named(last) == {"gives_up.settings, any one of": every}
    assert "Keeping what the other refusals ask about can be enough as well." in _said(last)
    assert "What was given up already" not in _said(last)
    assert [each.data for each in last.message if isinstance(each, DataSegment)] == ["sha256:x"]
    gives = {"p": ["/fields/role"], "c.p_id": ["/fields/identifier"]}
    settings = Settings(moved, [removed], now, gives=gives)
    assert settings.take_out()
    [first, last] = asked(settings, [], settings.out(), now, "sha256:x", "sha256:y", [refusal])
    assert _named(first) == {
        **{"keeps": ["/fields/identifier"], "read": ["sha256:y"]},
        "gives_up.settings": ["/fields/identifier"],
    }, "keeping it may be what is missing"
    assert _named(last) == {
        "gives_up.settings, any one of": [
            *("c.p_id/fields/units", "rel:c.p_id"),
            *("p.age/fields/datatype", "p.age/fields/range", "p.age/fields/units"),
        ],
        "given up already, and not enough": ["p/fields/role"],
    }
    assert "What was given up already was not enough, and is named last" in _said(last)
    assert asked(Settings(now, [], now), [], {}, now, "sha256:x", "", [refusal]) == []


def test_what_bears_on_what_fell_is_first_where_nothing_is_refused() -> None:
    """A key that fell, whose column is before another's; and nothing moved that could be kept."""
    built = [
        asserted(e, "/fields/datatype") if e.id in ("p.age", "c.p_id") else e for e in release()
    ]
    held = [asserted(e, "/fields/primary_key", ["age"]) if e.id == "p" else e for e in built]
    settings = Settings(held, [], release())
    lost = settings.lost(built, [])
    assert ([*lost], settings.fell(lost)) == (["p"], [])
    [first, last] = asked(settings, lost, lost, built, "sha256:x", "sha256:y", [])
    assert first.path == "/descriptors/p"
    every = ["p.age/fields/datatype", "c.p_id/fields/datatype"]
    assert _named(last) == {"gives_up.settings, any one of": every}
    settings = Settings(held, [], release(), gives={"p.age": ["/fields/datatype"]})
    assert settings.take_out()
    [first, last] = asked(settings, lost, lost, built, "sha256:x", "sha256:y", [])
    assert "given up already, and not enough" in _named(last)
    assert "Keeping what the other refusals ask about" not in _said(last)


def test_what_was_tried_is_not_among_what_ends_of_the_same_id() -> None:
    """A question of an id where one field is moved and another was given up and not enough."""
    held = [
        asserted(asserted(e, "/fields/datatype"), "/fields/units", "a") if e.id == "p.age" else e
        for e in release()
    ]
    now = release(age="string")
    settings = Settings(held, [], now, gives={"p.age": ["/fields/units"]})
    assert settings.take_out()
    [first, last] = asked(settings, [], settings.out(), now, "sha256:x", "sha256:y", [])
    assert _named(first)["gives_up.settings"] == ["/fields/datatype"]
    assert _named(last) == {"given up already, and not enough": ["p.age/fields/units"]}


def test_a_removal_that_falls_is_back_and_cannot_be_kept() -> None:
    settings = Settings(release(), [Tombstone("p.age", "/fields/units", "a", 1)], release())
    lost = settings.lost(release(), [])
    [refusal] = asked(settings, lost, lost, release(), "sha256:x", "sha256:y", None)
    assert _named(refusal) == {"gives_up.settings": ["/fields/units"]}
    assert "What was removed is in the release again then" in _said(refusal)
    assert "stays out" not in _said(refusal)
    assert "Each answer is of the release that is replaced: name as expected sha256:x" in _said(
        refusal
    )


def test_what_moves_names_the_columns_that_it_makes_no_identifiers() -> None:
    """A relationship and a key, whose columns are listed once they are given up."""
    link = relationship("c", "p_id", "p")
    held = [asserted(e, "/fields/cardinality") if e.id == link.id else e for e in release()]
    now = [each for each in release() if each.id != link.id]
    settings = Settings(held, [], now)
    [refusal] = asked(settings, [], settings.out(), now, "sha256:x", "sha256:y", None)
    says = "These columns can be identifiers no more then, and their values can be listed: "
    assert refusal.path == f"/descriptors/{link.id}"
    assert f"{says}c.p_id." in _said(refusal)
    held = [asserted(e, "/fields/primary_key", ["id"]) if e.id == "p" else e for e in now]
    now = [table("p", ["age"]) if e.id == "p" else e for e in now]
    settings = Settings(held, [], now)
    [refusal] = asked(settings, [], settings.out(), now, "sha256:x", "sha256:y", None)
    assert refusal.path == "/descriptors/p"
    assert f"{says}p.id." in _said(refusal)
    held = [asserted(e, "/fields/identifier", True) if e.id == "p.age" else e for e in release()]
    other = described("column", "p.age", {"datatype": "integer", "identifier": False})
    now = [other if e.id == "p.age" else e for e in release()]
    settings = Settings(held, [], now)
    [refusal] = asked(settings, [], settings.out(), now, "sha256:x", "sha256:y", None)
    assert refusal.path == "/descriptors/p.age"
    assert says not in _said(refusal), "the question is of this column itself"


def test_what_falls_is_asked_for_by_its_id_with_the_columns_that_it_makes_no_identifiers() -> None:
    """A key, whose refusal is none here; and beside what falls something that was given up."""
    held = [asserted(e, "/fields/primary_key", ["age"]) if e.id == "p" else e for e in release()]
    held = [asserted(e, "/fields/role", "event") if e.id == "p" else e for e in held]
    settings = Settings(held, [], release())
    lost = settings.lost(release(), [])
    [refusal] = asked(settings, lost, lost, release(), "sha256:x", "sha256:y", None)
    assert _named(refusal) == {"gives_up.settings": ["/fields/primary_key", "/fields/role"]}
    reason = "the release cannot hold it with what else is in it now"
    fields = "p/fields/primary_key, p/fields/role"
    assert f"What is set or removed on p would end: {fields} ({reason})." in _said(refusal)
    said = "These columns can be identifiers no more then, and their values can be listed: p.age."
    assert said in _said(refusal)
    settings = Settings(held, [], release(), gives={"p": ["/fields/role"]})
    assert settings.take_out()
    [refusal] = asked(settings, lost, lost, release(), "sha256:x", "sha256:y", None)
    ends = ["/fields/primary_key", "/fields/role"]
    assert _named(refusal) == {"gives_up.settings": ends}, "the whole answer for it"
    assert f"would end: p/fields/primary_key ({reason})." in _said(refusal)


def test_an_id_and_its_field_are_not_another_id() -> None:
    """``p.x`` with ``all`` is not ``p.xall``, which is what is asked about."""
    for at, wrong in (("p.x", True), ("p.xall", False)):
        of: Any = {"set": {"p.xall": None}, "moved": {"p.xall"}, "whole": str}
        of |= {"gives": {}, "keeps": {at: ["all"]}, "before": {}, "known": set()}
        found = asked(cast(Settings, SimpleNamespace(**of)), [], {}, [], "", "", None)
        assert [each.path for each in found] == ([f"/keeps/{at}/0"] if wrong else [])


def test_a_coverage_of_another_parent_that_is_what_the_importer_says_is_not_moved() -> None:
    """The relationship has another parent, so what is set on its coverage is asked about, but
    where the importer says the same of it now."""
    link, cover = relationship("c", "p_id", "p"), coverage("rel:c.p_id")
    rest = [each for each in release() if each.id != link.id]
    held = [*rest, link, asserted(cover, "/fields/parents")]
    other = relationship("c", "p_id", "c")
    at = "cov:c.p_id/fields/parents"
    assert Settings(held, [], [*rest, other, cover]).moved == set()
    lacks = described("coverage", cover.id, {"relationship": link.id})
    assert Settings(held, [], [*rest, other, lacks]).moved == {at}


def test_what_only_the_importer_says_is_lost_whatever_its_value() -> None:
    """The next re-import would follow the importer there, and nobody would be asked."""
    [age] = [each for each in release() if each.id == "p.age"]
    held = asserted(age, "/fields/datatype")
    settings = Settings([held], [], [age])
    assert settings.lost([held], []) == {}
    [lost] = settings.lost([age], [])["p.age"]
    assert lost.at == "p.age/fields/datatype"


def test_what_was_kept_and_went_with_something_else_is_asked_for() -> None:
    """It can be kept once that is given up."""
    held = [asserted(e, "/fields/datatype") if e.id == "p.age" else e for e in release()]
    now = release(age="string")
    settings = Settings(held, [], now, keeps={"p.age": ["/fields/datatype"]})
    lost = settings.lost(now, [])
    assert [*lost] == ["p.age"]
    [refusal] = asked(settings, lost, lost, now, "sha256:x", "sha256:y", settings.fell(lost))
    assert [*_named(refusal)] == ["keeps", "read", "gives_up.settings"]
    assert "the release cannot hold it" in _said(refusal)


LINK, COVER = relationship("c", "p_id", "p"), coverage("rel:c.p_id")
ROLE = _with(LINK, "/fields/role", "by", {"status": "proposed", "inferred": "by"})
END = described("endpoint", "ep:os", {"table": "p", "time_column": "age"})
REMOVED: dict[str, tuple[Descriptor, Descriptor | None, str, str]] = {
    "a relationship": (LINK, None, "", "says otherwise now"),
    "a coverage": (COVER, None, "", "says otherwise now"),
    "an endpoint": (END, None, "", "says otherwise now"),
    "a relationship's role": (ROLE, LINK, "/fields/role", "says otherwise now"),
    "a coverage's parents": (
        COVER,
        described("coverage", COVER.id, {"relationship": LINK.id}),
        "/fields/parents",
        "infers something else there now",
    ),
    "a column's type": (
        column("p.age"),
        described("column", "p.age", {}),
        "/fields/datatype",
        "infers string now",
    ),
}
"""What the importer proposes, what the release has of it, the field that was removed where it is
one, and what is said of the importer."""


def _asked(held: list[Descriptor], tombstones: list[Tombstone], imported: list[Descriptor]) -> str:
    """What the one question of a re-import says."""
    settings = Settings(held, tombstones, imported)
    built = carry_forward(*settings.over(held, tombstones), imported, settings.ends)
    lost = settings.lost(built.descriptors, built.tombstones)
    [refusal] = asked(settings, lost, lost, built.descriptors, "sha256:x", "sha256:y", None)
    return "".join(
        each.text if isinstance(each, TextSegment) else each.data for each in refusal.message
    )


@pytest.mark.parametrize("name", REMOVED)
def test_a_question_about_a_removal_says_so(name: str) -> None:
    """And what is in the release after each answer. One about a value that is set does not."""
    item, left, at, says = REMOVED[name]
    rest = [each for each in release() if each.id != item.id]
    held, now = [*rest, *([left] if left else [])], [*rest, item]
    tombstone = Tombstone(item.id, at, "another" if at else {"/label": "x"}, 1)
    said = _asked(held, [tombstone], now)
    assert f"{item.id}{at}, which was removed (the importer {says})" in said
    assert "What was removed stays out of the release then." in said
    assert "What was removed is in the release again then, as the importer proposes it." in said
    if not at:
        assert "all of it" not in said


def test_a_question_about_what_is_set_says_what_the_importer_has() -> None:
    [link] = [each for each in release() if each.id == "rel:c.p_id"]
    rest = [each for each in release() if each.id != link.id]
    other = relationship("c", "p_id", "c")
    held = [*rest, asserted(link, "/fields/cardinality")]
    for now, says in (
        ([*rest, other], "the importer says otherwise now"),
        (rest, "the importer has none now"),
    ):
        said = _asked(held, [], now)
        assert f"on {link.id}: all of it ({says})" in said
        assert "What was removed" not in said


def test_the_digest_of_a_source_is_of_its_bytes_and_of_who_read_it() -> None:
    def digest(
        content: str = "0",
        by: str = "importer:core.csv@1",
        name: str = "p",
        columns: tuple[tuple[str, str], ...] = (("age", "a"), ("sex", "s")),
        of: str = "p",
        table: str = "p",
    ) -> str:
        read: dict[str, RawSource] = {name: TextSource(content.encode())}
        item = column("p.age")
        entries = {at: each.model_copy(update={"by": by}) for at, each in item.curation.items()}
        laid = {table: Layout(of, columns)}
        return read_digest(
            ImportResult(read, laid, [item.model_copy(update={"curation": entries})])
        )

    assert digest() == digest()
    assert digest().startswith("sha256:")
    assert len({digest(), digest("1"), digest(by="importer:core.csv@2"), digest(name="q")}) == 4
    assert digest(columns=(("age", "s"), ("sex", "a"))) != digest(), "other columns of the file"
    assert digest(columns=(("sex", "a"), ("age", "s"))) != digest(), "the same, read as others"
    assert digest(of="q") != digest(), "of another file, with the same columns"
    assert digest(table="q") != digest(), "as another table"
